#!/usr/bin/env bash
# Warehouse Slotting Optimizer – start FastAPI backend
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment with uv..."
  uv sync
fi

if [ ! -f "data/sample_movement.csv" ]; then
  echo "Generating synthetic movement data..."
  uv run python scripts/generate_synthetic_data.py
fi

echo "Starting API on http://localhost:${API_PORT:-8000} (docs at /docs)..."
uv run python serve.py