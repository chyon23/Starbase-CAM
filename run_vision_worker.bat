@echo off
title Starbase Vision Worker (Live Camera)
cd /d "%~dp0vision-worker"
echo Starting Starbase Vision Worker (Camera Face Recognition)...
"..\.venv\Scripts\python.exe" worker.py
pause

