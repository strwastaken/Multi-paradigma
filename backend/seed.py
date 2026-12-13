from backend.database import Base, SessionLocal, engine
from backend.schemas import ProductIn
from backend.service import InventoryService

SAMPLE = [("Liszt", 5, 10, 3, 4), ("Cukor", 50, 10, 2, 3), ("Tej", 8, 5, 6, 2)]

Base.metadata.create_all(engine)
with SessionLocal() as db:
    service = InventoryService(db)
    if not service.all():
        for row in SAMPLE:
            service.add(ProductIn(**dict(zip(ProductIn.model_fields, row))))
