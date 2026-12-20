@echo off
title Starbase Backend API (Port 8000)
cd /d "%~dp0backend-api"
echo Starting Starbase Attendance Backend API on port 8000...
"..\.venv\Scripts\python.exe" -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
pause

