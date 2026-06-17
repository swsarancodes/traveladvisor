"""Generate synthetic warehouse movement data for demo and testing."""

from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

PRODUCTS = [
    ("SKU-1001", "Amul Butter 500g", "Ambient"),
    ("SKU-1002", "Britannia Bread", "Ambient"),
    ("SKU-1003", "Tata Salt 1kg", "Ambient"),
    ("SKU-1004", "Fortune Sunflower Oil 1L", "Ambient"),
    ("SKU-1005", "Maggi Noodles 12-pack", "Ambient"),
    ("SKU-1006", "Parle-G Biscuits", "Ambient"),
    ("SKU-1007", "Surf Excel 2kg", "Ambient"),
    ("SKU-1008", "Colgate Toothpaste", "Ambient"),
    ("SKU-1009", "Dettol Soap", "Ambient"),
    ("SKU-1010", "Basmati Rice 5kg", "Ambient"),
    ("SKU-2001", "Frozen Chicken 1kg", "Cold"),
    ("SKU-2002", "Frozen Peas 500g", "Cold"),
    ("SKU-2003", "Ice Cream Tub 1L", "Cold"),
    ("SKU-2004", "Frozen Paratha Pack", "Cold"),
    ("SKU-2005", "Frozen French Fries", "Cold"),
    ("SKU-3001", "Diwali LED Lights", "Ambient"),
    ("SKU-3002", "Garden Hose 20m", "Ambient"),
    ("SKU-3003", "Winter Jacket XL", "Ambient"),
    ("SKU-3004", "Camping Tent 4P", "Ambient"),
    ("SKU-3005", "Ski Goggles", "Ambient"),
]

GOLDEN_SLOTS = [f"A-01-{i:02d}" for i in range(1, 11)] + [f"A-02-{i:02d}" for i in range(1, 11)]
MID_SLOTS = [f"B-03-{i:02d}" for i in range(1, 11)] + [f"B-04-{i:02d}" for i in range(1, 11)]
DEEP_SLOTS = [f"C-05-{i:02d}" for i in range(1, 11)] + [f"D-06-{i:02d}" for i in range(1, 11)]
BULK_SLOTS = [f"Z-01-{i:02d}" for i in range(1, 11)]


def _random_date(days_back: int, rng: random.Random) -> str:
    day = datetime.now() - timedelta(days=rng.randint(0, days_back))
    return day.strftime("%Y-%m-%d")


def _build_rows(count: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows: list[dict] = []

    for idx in range(count):
        sku, name, zone = PRODUCTS[idx % len(PRODUCTS)]
        suffix = idx // len(PRODUCTS)
        sku_id = f"{sku}-{suffix + 1}" if suffix else sku

        if idx < 20:
            slot = rng.choice(GOLDEN_SLOTS if idx < 12 else DEEP_SLOTS)
            picks = rng.randint(500, 1200)
            distance = rng.uniform(8, 22)
        elif idx < 60:
            slot = rng.choice(MID_SLOTS + DEEP_SLOTS)
            picks = rng.randint(80, 450)
            distance = rng.uniform(25, 55)
        elif idx < 90:
            slot = rng.choice(BULK_SLOTS + DEEP_SLOTS)
            picks = rng.randint(0, 40)
            distance = rng.uniform(55, 95)
        else:
            slot = rng.choice(BULK_SLOTS)
            picks = 0
            distance = rng.uniform(70, 110)

        if idx % 17 == 0:
            slot = rng.choice(BULK_SLOTS)
            picks = rng.randint(700, 1000)
        if idx % 23 == 0:
            slot = rng.choice(GOLDEN_SLOTS)
            picks = rng.randint(0, 5)
        if zone == "Cold" and idx % 11 == 0:
            zone = "Ambient"

        expiry = None
        if idx % 3 == 0:
            expiry_days = rng.choice([3, 6, 12, 20, 45, 90])
            expiry = (datetime.now() + timedelta(days=expiry_days)).strftime("%Y-%m-%d")

        rows.append(
            {
                "SKU": sku_id,
                "Product Name": name,
                "Location": slot,
                "Zone": zone,
                "Picks": picks,
                "Putaways": rng.randint(0, max(5, picks // 20)),
                "Last Pick Date": _random_date(30, rng) if picks else _random_date(120, rng),
                "Expiry Date": expiry,
                "On Hand": rng.randint(20, 500),
                "Pick Distance (m)": round(distance, 1),
            }
        )

    return rows


def generate_files(
    *,
    count: int = 100,
    seed: int = 42,
    output_dir: Path = DATA_DIR,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = _build_rows(count, seed)
    frame = pd.DataFrame(rows)

    csv_path = output_dir / "sample_movement.csv"
    xlsx_path = output_dir / "sample_movement.xlsx"
    frame.to_csv(csv_path, index=False)
    frame.to_excel(xlsx_path, index=False)
    return csv_path, xlsx_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic warehouse movement files.")
    parser.add_argument("--count", type=int, default=100, help="Number of SKU rows to generate")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DATA_DIR,
        help="Directory for sample_movement.csv and sample_movement.xlsx",
    )
    args = parser.parse_args()

    csv_path, xlsx_path = generate_files(
        count=args.count,
        seed=args.seed,
        output_dir=args.output_dir,
    )
    print(f"Wrote {csv_path}")
    print(f"Wrote {xlsx_path}")


if __name__ == "__main__":
    main()