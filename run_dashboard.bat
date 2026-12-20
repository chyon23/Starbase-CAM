@echo off
title Starbase Admin Dashboard (Port 5173)
cd /d "%~dp0admin-dashboard"
echo Starting Admin Dashboard UI...
npm run dev
pause

