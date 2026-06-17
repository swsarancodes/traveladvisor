"""Shared request schemas for agent endpoints."""

from pydantic import BaseModel, Field


class TripRequest(BaseModel):
    destination: str = Field(..., min_length=1, examples=["Mumbai", "Paris for 4 days in July"])
    budget: str | None = Field(default=None, examples=["mid-range", "$2000"])
    interests: str | None = Field(default=None, examples=["food, history, nightlife"])
    dates: str | None = Field(default=None, examples=["July 2026", "4 days in December"])