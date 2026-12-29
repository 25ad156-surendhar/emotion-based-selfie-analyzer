@echo off
title Fix MySQL 8.0 Connection - Emotion-Based Selfie Analyzer

:: Auto-elevate to Administrator if needed
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Requesting Administrator permission...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0database\reset_mysql.ps1"
