"""Shared request schemas for warehouse slotting endpoints."""

from pathlib import Path

from pydantic import BaseModel, Field


class WarehouseReportRequest(BaseModel):
    warehouse_id: str = Field(..., min_length=1, examples=["DM-WH-042"])
    period: str = Field(default="last_30_days", examples=["last_30_days", "last_7_days"])
    use_sample_data: bool = Field(
        default=True,
        description="Use bundled synthetic CSV when no file_path is provided.",
    )
    file_path: str | None = Field(
        default=None,
        description="Optional path to a CSV or Excel movement file on the server.",
    )

    def resolved_file_path(self) -> Path | None:
        if self.file_path:
            return Path(self.file_path)
        if self.use_sample_data:
            from core.config import SAMPLE_CSV

            return SAMPLE_CSV
        return None