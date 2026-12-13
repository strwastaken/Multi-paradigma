from pydantic import BaseModel, ConfigDict, Field


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    stock: int = Field(ge=0)
    min_stock: int = Field(ge=0)
    daily_usage: int = Field(ge=0)
    lead_days: int = Field(ge=0)


class ProductOut(ProductIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class StockIn(BaseModel):
    stock: int = Field(ge=0)


class Reorder(BaseModel):
    name: str
    quantity: int
