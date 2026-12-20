@echo off
title Launch Starbase Attendance System
cd /d "%~dp0"

echo ==========================================================
echo   Starting Starbase Vision Attendance System
echo ==========================================================
echo.

echo 1. Launching Backend API (Port 8000)...
start "Starbase Backend API" cmd /k "%~dp0run_backend.bat"

timeout /t 3 /nobreak >nul

echo 2. Launching Admin Dashboard (Port 5173)...
start "Starbase Admin Dashboard" cmd /k "%~dp0run_dashboard.bat"

timeout /t 2 /nobreak >nul

echo 3. Opening Dashboard in Browser...
start http://localhost:5173

echo.
echo ==========================================================
echo   System is UP and RUNNING!
echo   - Admin Dashboard : http://localhost:5173
echo   - Backend API Docs: http://localhost:8000/docs
echo.
echo   To start face recognition camera on your webcam, run:
echo     run_vision_worker.bat
echo ==========================================================
echo.
pause

