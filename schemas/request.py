"""Shared request schemas for warehouse slotting endpoints."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

# Pre-filled Swagger / Try-it-out body — uses bundled data/sample_movement.csv.
MOCK_WAREHOUSE_REPORT_REQUEST: dict[str, object] = {
    "warehouse_id": "DM-WH-042",
    "period": "last_30_days",
    "use_sample_data": True,
}


class WarehouseReportRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": MOCK_WAREHOUSE_REPORT_REQUEST},
    )

    warehouse_id: str = Field(
        default="DM-WH-042",
        min_length=1,
        description="Warehouse identifier (any value works with sample data).",
        examples=["DM-WH-042"],
    )
    period: str = Field(
        default="last_30_days",
        description="Analysis window label passed to agents.",
        examples=["last_30_days", "last_7_days"],
    )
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