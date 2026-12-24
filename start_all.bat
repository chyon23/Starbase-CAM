@echo off
title Launch Starbase Attendance System
cd /d "%~dp0"

echo ==========================================================
echo   Starting Starbase Vision Attendance System
echo ==========================================================
echo.

echo 1. Starting database, Redis, backend API and dashboard (Docker)...
docker compose up -d
if errorlevel 1 (
    echo.
    echo   Docker is not running. Start Docker Desktop and run this again.
    pause
    exit /b 1
)

echo.
echo 2. Opening Dashboard in Browser...
start http://localhost:5173

echo.
echo ==========================================================
echo   System is UP. The containers restart by themselves after a reboot
echo   as long as Docker Desktop starts with Windows.
echo   - Admin Dashboard : http://localhost:5173
echo   (first start can take a few minutes while models download)
echo.
echo   To start face recognition on your webcam, run:
echo     run_vision_worker.bat
echo ==========================================================
echo.
pause
