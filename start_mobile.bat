@echo off
title EmotionAI - Android and Mobile Wi-Fi Launcher
cd /d "%~dp0"

echo ==============================================================
echo   Emotion-Based Selfie Analyzer - Android / Mobile Launcher
echo ==============================================================
echo.
echo Keep your Android phone and this PC on the SAME Wi-Fi network.
echo Open Chrome on your Android phone and visit:
echo.
powershell -NoProfile -Command "$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.InterfaceAlias -match 'Wi-Fi|Ethernet' } | Select-Object -First 1 -ExpandProperty IPAddress); if (-not $ip) { $ip = 'YOUR-PC-IP' }; Write-Host ('   http://' + $ip + ':5000') -ForegroundColor Cyan"
echo.
echo TIP: In Chrome on Android, tap the 3-dot menu ^> "Add to Home screen"
echo      (or "Install app" over HTTPS) to install EmotionAI as an app!
echo.
echo Press CTRL+C to stop the server.
echo ==============================================================
echo.

set FLASK_HOST=0.0.0.0
set FLASK_PORT=5000
.\.venv\Scripts\python.exe app.py
