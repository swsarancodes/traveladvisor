#!/usr/bin/env bash
# Travel Advisor – start FastAPI backend
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment with uv..."
  uv sync
fi

echo "Starting API on http://localhost:${API_PORT:-8000} (docs at /docs)..."
uv run python serve.py