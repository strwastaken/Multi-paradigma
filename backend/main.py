import logging
import os
from contextlib import asynccontextmanager
from uuid import uuid4
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from backend.database import Base, engine, get_db
from backend.schemas import ProductIn, ProductOut, Reorder, StockIn
from backend.service import InventoryService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Készletkezelő", lifespan=lifespan)


def get_service(db: Session = Depends(get_db)) -> InventoryService:
    return InventoryService(db)


def writable() -> None:
    if os.getenv("MAINTENANCE") == "1":
        raise HTTPException(503, "Karbantartás: az írás átmenetileg tiltva")


def find(product_id: int, service: InventoryService):
    product = service.get(product_id)
    if not product:
        raise HTTPException(404, "Nincs ilyen termék")
    return product


@app.exception_handler(IntegrityError)
def duplicate(request, error):
    return JSONResponse({"detail": "Ilyen nevű termék már van"}, 409)


@app.exception_handler(SQLAlchemyError)
def db_error(request, error):
    log.error("Adatbázishiba: %s", type(error).__name__)
    return JSONResponse({"detail": "Adatbázishiba"}, 503)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/products", response_model=list[ProductOut])
def list_products(service: InventoryService = Depends(get_service)):
    return service.all()


@app.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, service: InventoryService = Depends(get_service)):
    return find(product_id, service)


@app.post("/products", response_model=ProductOut, status_code=201, dependencies=[Depends(writable)])
def add_product(data: ProductIn, service: InventoryService = Depends(get_service)):
    return service.add(data)


@app.put("/products/{product_id}/stock", response_model=ProductOut, dependencies=[Depends(writable)])
def set_stock(product_id: int, data: StockIn, service: InventoryService = Depends(get_service)):
    return service.set_stock(find(product_id, service), data.stock)


@app.get("/reorders", response_model=list[Reorder])
def reorders(service: InventoryService = Depends(get_service)):
    return service.reorders()


@app.post("/admin/test-write")
def test_write(x_admin_token: str = Header(""), service: InventoryService = Depends(get_service)):
    token = os.getenv("ADMIN_TOKEN")
    if not token or x_admin_token != token:
        raise HTTPException(401, "Hibás token")
    product = service.add(ProductIn(name=f"test-{uuid4()}", stock=0, min_stock=0, daily_usage=0, lead_days=0))
    new_id = product.id
    service.delete(product)
    return {"id": new_id}
