# ARISE AI — One-Click Launcher (Windows PowerShell)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "   Booting ARISE AI Neural Core HUD     " -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

# Start FastAPI backend directly (no reloader overhead — boots under 10s with zero idle lag)
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root'; python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

# Wait briefly for backend socket
Start-Sleep -Seconds 2

# Start Vite React frontend
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\frontend'; npm.cmd run dev"

Start-Sleep -Seconds 3
Start-Process "http://localhost:5173"

Write-Host "ARISE AI is running at http://localhost:5173 (Backend: http://127.0.0.1:8000)" -ForegroundColor Green
