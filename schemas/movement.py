"""Inventory movement record models."""

from pydantic import BaseModel, Field


class MovementRecord(BaseModel):
    sku: str
    product_name: str
    current_slot: str
    zone: str
    picks: int = Field(ge=0)
    putaways: int = Field(ge=0)
    last_pick_date: str
    expiry_date: str | None = None
    units_on_hand: int = Field(ge=0)
    avg_pick_distance_m: float = Field(ge=0)