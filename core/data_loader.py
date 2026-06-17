"""Parse warehouse movement data from CSV or Excel files."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from schemas.movement import MovementRecord

COLUMN_ALIASES: dict[str, list[str]] = {
    "sku": ["sku", "item_code", "item code", "product_id", "product id"],
    "product_name": ["product_name", "product name", "description", "item_name", "item name"],
    "current_slot": ["current_slot", "current slot", "location", "bin", "slot", "rack"],
    "zone": ["zone", "area", "temperature_zone", "temperature zone"],
    "picks": ["picks", "pick_count", "pick count", "outbound_qty", "outbound qty"],
    "putaways": ["putaways", "putaway_count", "putaway count", "inbound_qty", "inbound qty"],
    "last_pick_date": ["last_pick_date", "last pick date", "last_pick", "last pick", "last_movement"],
    "expiry_date": ["expiry_date", "expiry date", "expiry", "best_before", "use_by"],
    "units_on_hand": ["units_on_hand", "units on hand", "qoh", "stock", "on_hand", "on hand", "on hand qty"],
    "avg_pick_distance_m": [
        "avg_pick_distance_m",
        "avg pick distance m",
        "avg pick distance",
        "pick_distance",
        "pick distance",
        "pick distance (m)",
        "distance_m",
        "distance (m)",
    ],
}


def _normalize_header(name: str) -> str:
    return " ".join(name.strip().lower().replace("_", " ").split())


def _resolve_column(columns: list[str], canonical: str) -> str | None:
    normalized = {_normalize_header(col): col for col in columns}
    for alias in COLUMN_ALIASES[canonical]:
        hit = normalized.get(_normalize_header(alias))
        if hit:
            return hit
    return None


def _read_dataframe(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    raise ValueError(f"Unsupported file type: {suffix}. Use .csv, .xlsx, or .xls")


def _coerce_int(value: object, default: int = 0) -> int:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _coerce_float(value: object, default: float = 0.0) -> float:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _coerce_date(value: object) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        return pd.to_datetime(value).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        text = str(value).strip()
        return text or None


def load_movement_records(path: Path) -> list[MovementRecord]:
    if not path.exists():
        raise FileNotFoundError(f"Movement file not found: {path}")

    frame = _read_dataframe(path)
    if frame.empty:
        raise ValueError("Movement file is empty")

    columns = [str(col) for col in frame.columns]
    mapping: dict[str, str] = {}
    missing: list[str] = []
    required = [
        "sku",
        "product_name",
        "current_slot",
        "zone",
        "picks",
        "putaways",
        "last_pick_date",
        "units_on_hand",
        "avg_pick_distance_m",
    ]
    for field in required:
        resolved = _resolve_column(columns, field)
        if resolved is None:
            missing.append(field)
        else:
            mapping[field] = resolved

    if missing:
        raise ValueError(
            "Missing required columns: "
            + ", ".join(missing)
            + ". Expected aliases like SKU, Location, Picks, Expiry."
        )

    expiry_col = _resolve_column(columns, "expiry_date")
    records: list[MovementRecord] = []
    for _, row in frame.iterrows():
        sku = str(row[mapping["sku"]]).strip()
        if not sku or sku.lower() == "nan":
            continue
        records.append(
            MovementRecord(
                sku=sku,
                product_name=str(row[mapping["product_name"]]).strip(),
                current_slot=str(row[mapping["current_slot"]]).strip(),
                zone=str(row[mapping["zone"]]).strip(),
                picks=_coerce_int(row[mapping["picks"]]),
                putaways=_coerce_int(row[mapping["putaways"]]),
                last_pick_date=_coerce_date(row[mapping["last_pick_date"]]) or "",
                expiry_date=_coerce_date(row[expiry_col]) if expiry_col else None,
                units_on_hand=_coerce_int(row[mapping["units_on_hand"]]),
                avg_pick_distance_m=_coerce_float(row[mapping["avg_pick_distance_m"]]),
            )
        )

    if not records:
        raise ValueError("No valid movement rows found after parsing")
    return records