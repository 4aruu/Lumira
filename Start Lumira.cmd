@echo off
title Lumira
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run.ps1"
if errorlevel 1 (
  echo.
  echo Lumira stopped. The reason is shown above.
  pause
)
