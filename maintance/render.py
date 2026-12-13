import asyncio
import logging
import httpx

log = logging.getLogger("render")


class RenderClient:
    """Aszinkron kliens a Render API-hoz, korlátozott újrapróbálkozással."""

    def __init__(self, api_key: str, transport=None, delay: float = 5):
        self.http = httpx.AsyncClient(base_url="https://api.render.com/v1", timeout=30,
                                      headers={"Authorization": f"Bearer {api_key}"}, transport=transport)
        self.delay = delay

    async def request(self, method: str, path: str, **kwargs):
        attempts = 1 if method == "POST" else 4  # POST-ot nem ismétlünk: duplikálhatna
        for attempt in range(1, attempts + 1):
            try:
                response = await self.http.request(method, path, **kwargs)
                if response.status_code != 429 and response.status_code < 500:
                    break
                if attempt == attempts:
                    break
            except httpx.TransportError:
                if attempt == attempts:
                    raise
            log.warning("Átmeneti hiba, újrapróbálás: %s %s", method, path)
            await asyncio.sleep(self.delay * attempt)
        if response.status_code == 404 and method in ("GET", "DELETE"):
            return None
        response.raise_for_status()
        return response.json() if response.content else {}

    async def wait_for(self, path: str, done, tries: int = 60):
        for _ in range(tries):
            data = await self.request("GET", path)
            if done(data):
                return data
            await asyncio.sleep(self.delay * 2)
        raise TimeoutError(f"Időtúllépés: {path}")
