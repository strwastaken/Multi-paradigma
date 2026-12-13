# Készletkezelő

Termékek készletét tartja nyilván és utánrendelést javasol.

**Szabály** (`backend/logic.py`): `max(0, napi fogyás × szállítási nap + minimum − készlet)`.
Példa: készlet 5, minimum 10, fogyás 3, 4 nap → 17. Korlát: állandó fogyást feltételez, a már úton lévő rendelést nem ismeri.

**Adatút:** Streamlit → FastAPI → InventoryService → SQLAlchemy → adatbázis → vissza. Adatok: saját felvitel és fiktív minták (`backend/seed.py`).

**Paradigmák**

* Procedurális: `Replacer.replace` lépésenkénti folyamata.
* Funkcionális: `reorder\_quantity`, `reorder\_list`, `is\_due`, `checksum`.
* OOP: `InventoryService`, `RenderClient`, `Replacer`.

## Használat (Python 3.12, Windows/Linux)

&#x20;   python -m venv venv          # majd aktiválás
    python -m pip install -r requirements.txt
    # .env.example -> .env
    python -m backend.seed       # adatbázis + mintaadat
    python start.py              # leállítás: Ctrl+C
    python -m pytest             # SQLite tesztadatbázis, hamis Render API


Külön: `uvicorn backend.main:app --reload`, `streamlit run frontend/app.py`.

**Végpontok:** GET `/products`, GET `/products/{id}`, POST `/products`, PUT `/products/{id}/stock`, GET `/reorders`; infrastruktúra: GET `/health`, POST `/admin/test-write` (tokennel).

## Felhő

* Render Postgres 16 + Web Service. Build: `pip install -r requirements.txt`; Start: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`; változók: `DATABASE\_URL` (internal), `ADMIN\_TOKEN`, `MAINTENANCE=0`, `PYTHON\_VERSION=3.12.8`.
* Streamlit Community Cloud: `frontend/app.py`, secret: `BACKEND\_URL = "https://..."`.
* Korlátok: az ingyenes backend elalszik (lassú első kérés), az ingyenes adatbázis 30 nap után lejár.
* Linkek: *ide kerül*

## Karbantartás (helyi gépen fut)

Kell hozzá helyi PostgreSQL 16 egy üres `verify` adatbázissal (a tartalmát törli!). `CONTROLLER\_CIDR` a saját nyilvános IP-d.

* `python -m maintenance.controller check` – csak figyel
* `python -m maintenance.controller run` – időzítve cserél (`MAINTENANCE\_AT=2027-01-10T12:00:00+01:00` vagy 3 napon belüli lejárat)
* `python -m maintenance.controller replace` – azonnal cserél
* `python -m maintenance.controller recover backups/fajl.json` – elveszett forrás (`ALLOW\_RECOVERY=1`)

Engedélyezés: `ALLOW\_REPLACE\_ID` és `ALLOW\_DELETE\_ID` = a forrás azonosítója.
Sorrend: írástiltás → mentés → helyi próbavisszaállítás → törlés → új példány → visszaállítás → átállás és ellenőrzés → feloldás.
Megszakadás után ugyanaz a `run`/`replace` parancs a `state.json` alapján folytatja; hibánál az írástiltás megmarad.
Mentés: JSON (időpont, forrás, ellenőrzőösszeg, sorok) a `backups/` mappában. Napló: `maintenance.log`.
A cserepróba naplója: *a valódi futás után ide*.

## Tervezési döntések

1. **JSON export a pg\_dump helyett:** nem kell külső eszköz, olvasható; korlát: új táblánál bővíteni kell.
2. **Írástiltás környezeti változóval:** egy memóriabeli kapcsoló újratelepítéskor elveszne; ára egy plusz telepítés.
3. **Állapotfájl lépésenként:** nem a cserélendő adatbázisban van, így folytatható; korlát: egy gépen fut.

## CI hibajavítás

Sikertelen futás: *link* · Javított futás: *link*
Tünet: `test\_reorder\_quantity` elbukik. Ok: a `logic.py`-ban szándékosan `- min\_stock`. Javítás: `+ min\_stock`. Eredmény: *a futás után*.

