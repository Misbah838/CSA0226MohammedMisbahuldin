@echo off
title Smart Parking C Engine - Local & Public Launcher
cd /d "%~dp0"
echo Starting FastAPI + Compiled C Engine on http://127.0.0.1:8000 ...
start "SmartPark Server" cmd /k "C:\Users\misba\AppData\Local\Programs\Python\Python311\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
timeout /t 3 /nobreak >nul
echo Starting Cloudflare Quick Tunnel for public HTTPS access...
cloudflared tunnel --url http://127.0.0.1:8000 --no-autoupdate
