"""Summarize movement data before sending to LLM agents."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from schemas.movement import MovementRecord

GOLDEN_ZONE_PREFIXES = ("A-01", "A-02", "B-01")
BULK_ZONE_PREFIXES = ("Z-",)
COLD_ZONE_PREFIXES = ("C-",)


def _slot_prefix(slot: str) -> str:
    parts = slot.split("-")
    if len(parts) >= 2:
        return f"{parts[0]}-{parts[1]}"
    return slot


def _is_golden_slot(slot: str) -> bool:
    prefix = _slot_prefix(slot)
    return any(prefix.startswith(golden) for golden in GOLDEN_ZONE_PREFIXES)


def _is_bulk_slot(slot: str) -> bool:
    return any(slot.startswith(prefix) for prefix in BULK_ZONE_PREFIXES)


def _days_until(expiry_date: str | None, today: datetime) -> int | None:
    if not expiry_date:
        return None
    try:
        expiry = datetime.strptime(expiry_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return (expiry - today).days


def _abc_class(rank: int, total: int) -> str:
    if total == 0:
        return "C"
    ratio = rank / total
    if ratio <= 0.2:
        return "A"
    if ratio <= 0.5:
        return "B"
    return "C"


def build_analysis_context(
    warehouse_id: str,
    period: str,
    records: list[MovementRecord],
) -> dict[str, Any]:
    today = datetime.now(timezone.utc)
    sorted_records = sorted(records, key=lambda item: item.picks, reverse=True)
    total_picks = sum(item.picks for item in records)

    velocity_rows: list[dict[str, Any]] = []
    misplaced_rows: list[dict[str, Any]] = []
    expiry_rows: list[dict[str, Any]] = []
    dead_stock_rows: list[dict[str, Any]] = []

    for idx, record in enumerate(sorted_records, start=1):
        abc = _abc_class(idx, len(sorted_records))
        golden = _is_golden_slot(record.current_slot)
        bulk = _is_bulk_slot(record.current_slot)
        days_to_expiry = _days_until(record.expiry_date, today)

        row = {
            "sku": record.sku,
            "product_name": record.product_name,
            "current_slot": record.current_slot,
            "zone": record.zone,
            "picks": record.picks,
            "putaways": record.putaways,
            "units_on_hand": record.units_on_hand,
            "avg_pick_distance_m": record.avg_pick_distance_m,
            "abc_class": abc,
            "in_golden_zone": golden,
            "in_bulk_zone": bulk,
            "days_to_expiry": days_to_expiry,
        }
        velocity_rows.append(row)

        if abc == "A" and not golden:
            misplaced_rows.append({**row, "issue": "fast_mover_outside_golden_zone"})
        if abc == "C" and golden:
            misplaced_rows.append({**row, "issue": "slow_mover_in_golden_zone"})
        if record.zone.lower() == "cold" and "frozen" not in record.product_name.lower():
            misplaced_rows.append({**row, "issue": "ambient_item_in_cold_zone"})
        if record.picks == 0:
            dead_stock_rows.append(row)
        if days_to_expiry is not None and days_to_expiry <= 30:
            expiry_rows.append({**row, "urgency": "high" if days_to_expiry <= 7 else "medium"})

    avg_distance = (
        round(sum(item.avg_pick_distance_m for item in records) / len(records), 2)
        if records
        else 0.0
    )
    golden_utilization = round(
        sum(1 for item in records if _is_golden_slot(item.current_slot)) / len(records) * 100,
        1,
    )

    return {
        "warehouse_id": warehouse_id,
        "period": period,
        "generated_at": today.isoformat(),
        "stats": {
            "total_skus": len(records),
            "total_picks": total_picks,
            "avg_pick_distance_m": avg_distance,
            "golden_zone_utilization_pct": golden_utilization,
            "misplaced_count": len(misplaced_rows),
            "expiry_risk_count": len(expiry_rows),
            "dead_stock_count": len(dead_stock_rows),
        },
        "velocity_top": velocity_rows[:25],
        "velocity_bottom": velocity_rows[-15:],
        "misplaced_samples": misplaced_rows[:20],
        "expiry_risks": sorted(
            expiry_rows,
            key=lambda item: item.get("days_to_expiry") if item.get("days_to_expiry") is not None else 999,
        )[:20],
        "dead_stock_samples": dead_stock_rows[:15],
        "pick_distance_outliers": sorted(
            velocity_rows,
            key=lambda item: item["avg_pick_distance_m"],
            reverse=True,
        )[:15],
    }