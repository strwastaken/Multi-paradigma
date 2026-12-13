import logging
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.database import Product
from backend.logic import reorder_list
from backend.schemas import ProductIn, ProductOut

log = logging.getLogger("service")


class InventoryService:
    """A készlet adatbázis-műveletei és feldolgozása."""

    def __init__(self, db: Session):
        self.db = db

    def all(self) -> list[Product]:
        return list(self.db.scalars(select(Product).order_by(Product.id)))

    def get(self, product_id: int) -> Product | None:
        return self.db.get(Product, product_id)

    def add(self, data: ProductIn) -> Product:
        product = Product(**data.model_dump())
        self.db.add(product)
        self._commit()
        log.info("Új termék: %s", product.name)
        return product

    def set_stock(self, product: Product, stock: int) -> Product:
        product.stock = stock
        self._commit()
        log.info("Készlet módosítva: %s -> %d", product.name, stock)
        return product

    def delete(self, product: Product) -> None:
        self.db.delete(product)
        self._commit()

    def reorders(self) -> list[dict]:
        return reorder_list([ProductOut.model_validate(p).model_dump() for p in self.all()])

    def _commit(self) -> None:
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
