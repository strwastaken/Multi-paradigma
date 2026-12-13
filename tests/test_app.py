import asyncio
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from backend.database import Base, Product, get_db
from backend.logic import reorder_quantity
from backend.main import app
from maintenance.backup import BackupError, load_backup
from maintenance.render import RenderClient
from maintenance.replacer import Replacer


@pytest.mark.parametrize("values, expected", [((5, 10, 3, 4), 17), ((22, 10, 3, 4), 0), ((50, 10, 2, 3), 0)])
def test_reorder_quantity(values, expected):
    assert reorder_quantity(*values) == expected
    with pytest.raises(ValueError):
        reorder_quantity(-1, 0, 0, 0)


def test_transient_error_is_retried():
    responses = [httpx.Response(503), httpx.Response(200, json={"status": "available"})]
    client = RenderClient("x", httpx.MockTransport(lambda r: responses.pop(0)), delay=0)
    assert asyncio.run(client.request("GET", "/postgres/a")) == {"status": "available"}


@pytest.mark.parametrize("content", [None, "nem json", '{"rows": [], "checksum": "rossz"}'])
def test_bad_backup(tmp_path, content):
    path = tmp_path / "backup.json"
    if content:
        path.write_text(content)
    with pytest.raises(BackupError):
        load_backup(str(path))


@pytest.mark.parametrize("exists", [True, False])
def test_interrupted_create(tmp_path, exists):
    methods = []

    def handler(request):
        methods.append(request.method)
        if request.url.path.endswith("/postgres"):
            item = {"postgres": {"id": "new", "name": "keszlet-db-1"}}
            return httpx.Response(200, json=[item] if exists else [])
        return httpx.Response(200, json={"status": "available"})

    worker = Replacer(RenderClient("x", httpx.MockTransport(handler), delay=0),
                      {"RENDER_OWNER_ID": "o"}, str(tmp_path / "state.json"))
    worker.save(run_id="1", create_sent=True)
    if exists:
        asyncio.run(worker.create())
        assert worker.state["new_id"] == "new"
    else:
        with pytest.raises(RuntimeError):
            asyncio.run(worker.create())
    assert "POST" not in methods


def test_api_integration(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/test.db")
    Base.metadata.create_all(engine)

    def test_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = test_db
    client = TestClient(app)
    body = {"name": "Liszt", "stock": 5, "min_stock": 10, "daily_usage": 3, "lead_days": 4}
    created = client.post("/products", json=body)
    assert created.status_code == 201
    assert client.get("/reorders").json() == [{"name": "Liszt", "quantity": 17}]
    with Session(engine) as db:
        assert db.scalar(select(Product)).name == "Liszt"
    assert client.post("/products", json=body).status_code == 409
    assert client.get("/products/999").status_code == 404
    assert client.post("/products", json={**body, "stock": -1}).status_code == 422
    app.dependency_overrides.clear()
