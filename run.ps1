# Warehouse Slotting Optimizer – start FastAPI backend (Windows)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment with uv..."
    uv sync
}

if (-not (Test-Path "data\sample_movement.csv")) {
    Write-Host "Generating synthetic movement data..."
    uv run python scripts/generate_synthetic_data.py
}

$apiPort = if ($env:API_PORT) { $env:API_PORT } else { "8000" }

$pids = netstat -ano |
    Select-String ":$apiPort\s" |
    Select-String "LISTENING" |
    ForEach-Object { ($_ -split '\s+')[-1] } |
    Sort-Object -Unique
foreach ($procId in $pids) {
    if ($procId -and $procId -ne "0") {
        Write-Host "Stopping stale process on port $apiPort (PID $procId)..."
        taskkill /F /PID $procId 2>$null | Out-Null
    }
}
if ($pids) {
    Start-Sleep -Seconds 2
}

Write-Host "Starting API on http://localhost:$apiPort (docs at /docs)..."
uv run python serve.py