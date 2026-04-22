# NL-to-Code Compiler — One-Click Launch Scripts
# Usage: Right-click -> "Run with PowerShell"  OR  execute from terminal

# ── LAUNCH GUI (recommended) ──────────────────────────────────────────
Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Explainable Secure Self-Healing NL-to-Code Compiler" -ForegroundColor White
Write-Host "  Starting GUI Server at http://localhost:5000" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

$env:PYTHONUTF8 = "1"
$pythonExe = Join-Path $PSScriptRoot "venv\Scripts\python.exe"

if (-not (Test-Path $pythonExe)) {
    Write-Host "[ERROR] venv not found. Please create it first:" -ForegroundColor Red
    Write-Host "  python -m venv venv" -ForegroundColor Yellow
    Write-Host "  .\venv\Scripts\python.exe -m pip install lark flask flask-cors" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "  Opening browser in 3 seconds..." -ForegroundColor Gray
Start-Sleep -Seconds 3

# Open browser in background
Start-Process "http://localhost:5000"

# Start server (blocks until Ctrl+C)
& $pythonExe gui_server.py
