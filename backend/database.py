import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

load_dotenv()
engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///local.db"), pool_pre_ping=True)
SessionLocal = sessionmaker(engine)


class Base(DeclarativeBase):
    pass


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    stock: Mapped[int]
    min_stock: Mapped[int]
    daily_usage: Mapped[int]
    lead_days: Mapped[int]


def get_db():
    with SessionLocal() as db:
        yield db
