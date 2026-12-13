import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
import httpx
from sqlalchemy import create_engine
from backend.database import Base
from backend.logic import reorder_list
from maintenance.backup import load_backup, restore, save_backup

log = logging.getLogger("replacer")
STEPS = ["freeze", "backup", "verify", "delete", "create", "restore", "switch", "unfreeze", "done"]


def is_due(info: dict, planned: str, done_request: str, now: datetime, days: int = 3) -> str | None:
    """Visszaadja a csere okát (kérésazonosító), vagy None-t."""
    if planned and planned != done_request and datetime.fromisoformat(planned) <= now:
        return planned
    expires = info.get("expiresAt")
    if expires and datetime.fromisoformat(expires.replace("Z", "+00:00")) - now <= timedelta(days=days):
        return expires if expires != done_request else None
    return None


class Replacer:
    """A felhős adatbázis cseréje; minden lépés után menti az állapotot."""

    def __init__(self, client, env=os.environ, state_file: str = "state.json"):
        self.client, self.env, self.path = client, env, Path(state_file)
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {}

    def save(self, **values) -> None:
        self.state.update(values)
        self.path.write_text(json.dumps(self.state, indent=2))

    @property
    def active_id(self) -> str:
        return self.state.get("active_id") or self.env["RENDER_DB_ID"]

    async def check(self) -> str | None:
        info = await self.client.request("GET", f"/postgres/{self.active_id}")
        if info is None:
            raise RuntimeError("Az aktív adatbázis nem található (lásd: recover)")
        log.info("Adatbázis: %s, lejárat: %s", info["status"], info.get("expiresAt"))
        return is_due(info, self.env.get("MAINTENANCE_AT", ""), self.state.get("done_request", ""),
                      datetime.now(timezone.utc))

    async def replace(self, request: str) -> None:
        if self.state.get("step", "done") == "done":
            await self.precheck()
            self.save(step="freeze", request=request, source_id=self.active_id, new_id=None,
                      create_sent=False, backup=None, run_id=f"{datetime.now():%m%d%H%M%S}")
        for step in STEPS[STEPS.index(self.state["step"]):-1]:
            log.info("Lépés: %s", step)
            await getattr(self, step)()
            self.save(step=STEPS[STEPS.index(step) + 1])
        self.save(done_request=self.state["request"])
        log.info("A csere sikeres, új példány: %s", self.active_id)

    async def precheck(self) -> None:
        if self.env.get("ALLOW_REPLACE_ID") != self.active_id:
            raise PermissionError("Nincs csereengedély (ALLOW_REPLACE_ID)")
        owner = self.env["RENDER_OWNER_ID"]
        db = await self.client.request("GET", f"/postgres/{self.active_id}")
        service = await self.client.request("GET", f"/services/{self.env['RENDER_SERVICE_ID']}")
        if not db or not service or db["owner"]["id"] != owner or service["ownerId"] != owner:
            raise PermissionError("Az erőforrás nem a kijelölt munkaterületé")
        if self.env["DB_PLAN"] == "free":
            items = await self.client.request("GET", "/postgres", params={"ownerId": owner, "limit": 100})
            others = [i["postgres"] for i in items
                      if i["postgres"]["plan"] == "free" and i["postgres"]["id"] != self.active_id]
            if others:
                raise RuntimeError("Kvóta: van másik ingyenes adatbázis")
        create_engine(self.env["VERIFY_DATABASE_URL"]).connect().close()
        Path("backups").mkdir(exist_ok=True)

    async def url(self, db_id: str, kind: str = "external") -> str:
        info = await self.client.request("GET", f"/postgres/{db_id}/connection-info")
        value = info[f"{kind}ConnectionString"]
        return value + "?sslmode=require" if kind == "external" else value

    async def set_env(self, key: str, value: str) -> None:
        service = self.env["RENDER_SERVICE_ID"]
        await self.client.request("PUT", f"/services/{service}/env-vars/{key}", json={"value": value})

    async def deploy(self) -> None:
        base = f"/services/{self.env['RENDER_SERVICE_ID']}/deploys"
        deploy = await self.client.request("POST", base, json={})
        if not deploy.get("id"):
            deploy = (await self.client.request("GET", base, params={"limit": 1}))[0]["deploy"]
        failed = ("build_failed", "update_failed", "canceled", "pre_deploy_failed")
        result = await self.client.wait_for(f"{base}/{deploy['id']}",
                                            lambda d: d["status"] in ("live", *failed))
        if result["status"] != "live":
            raise RuntimeError("Sikertelen telepítés")
        await asyncio.sleep(int(self.env.get("DRAIN_SECONDS", "90")))  # régi példány kérései

    async def freeze(self) -> None:
        await self.set_env("MAINTENANCE", "1")
        await self.deploy()

    async def backup(self) -> None:
        source = self.state["source_id"]
        self.save(backup=save_backup(await self.url(source), source))
        log.info("Mentés: %s", self.state["backup"])

    async def verify(self) -> None:
        rows = load_backup(self.state["backup"])["rows"]
        url = self.env["VERIFY_DATABASE_URL"]
        if urlparse(self.env["VERIFY_DATABASE_URL"]).hostname not in ("localhost", "127.0.0.1"):
            raise RuntimeError("Az ellenőrző adatbázis csak helyi lehet")
        Base.metadata.drop_all(create_engine(url))
        restore(url, rows)

    async def delete(self) -> None:
        source = self.state["source_id"]
        load_backup(self.state["backup"])
        if not await self.client.request("GET", f"/postgres/{source}"):
            return
        if self.env.get("ALLOW_DELETE_ID") != source:
            raise PermissionError("Nincs törlési engedély (ALLOW_DELETE_ID)")
        await self.client.request("DELETE", f"/postgres/{source}")
        await self.client.wait_for(f"/postgres/{source}", lambda d: d is None)

    async def create(self) -> None:
        name = f"keszlet-db-{self.state['run_id']}"
        owner = self.env["RENDER_OWNER_ID"]
        items = await self.client.request("GET", "/postgres", params={"name": name, "ownerId": owner})
        found = [i["postgres"] for i in items if i["postgres"]["name"] == name]
        if not found and self.state.get("create_sent"):
            raise RuntimeError("Bizonytalan létrehozás: ellenőrizd a Render felületén")
        if len(found) > 1:
            raise RuntimeError("Több azonos nevű példány")
        if not found:
            self.save(create_sent=True)
            body = {"name": name, "ownerId": owner, "plan": self.env["DB_PLAN"],
                    "region": self.env["DB_REGION"], "version": self.env["DB_VERSION"],
                    "ipAllowList": [{"cidrBlock": self.env["CONTROLLER_CIDR"], "description": "controller"}]}
            try:
                found = [await self.client.request("POST", "/postgres", json=body)]
            except httpx.HTTPStatusError as error:
                if error.response.status_code < 500:  # biztosan nem jött létre
                    self.save(create_sent=False)
                raise
        self.save(new_id=found[0]["id"])
        await self.client.wait_for(f"/postgres/{found[0]['id']}", lambda d: d["status"] == "available")

    async def restore(self) -> None:
        restore(await self.url(self.state["new_id"]), load_backup(self.state["backup"])["rows"])

    async def switch(self) -> None:
        new_id = self.state["new_id"]
        await self.set_env("DATABASE_URL", await self.url(new_id, "internal"))
        await self.deploy()
        rows = load_backup(self.state["backup"])["rows"]
        async with httpx.AsyncClient(base_url=self.env["BACKEND_URL"], timeout=120) as api:
            products = (await api.get("/products")).raise_for_status().json()
            reorders = (await api.get("/reorders")).raise_for_status().json()
            if sorted(products, key=lambda p: p["id"]) != rows or reorders != reorder_list(rows):
                raise RuntimeError("Az utóellenőrzés eltérést talált")
            headers = {"X-Admin-Token": self.env["ADMIN_TOKEN"]}
            new = (await api.post("/admin/test-write", headers=headers)).raise_for_status().json()
            if new["id"] <= max((r["id"] for r in rows), default=0):
                raise RuntimeError("Hibás azonosítóképzés")
        self.save(active_id=new_id)

    async def unfreeze(self) -> None:
        await self.set_env("MAINTENANCE", "0")
        await self.deploy()
