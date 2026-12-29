@echo off
cd /d "%~dp0frontend" || exit /b 1
where node >nul 2>nul
if errorlevel 1 (
  echo Install Node.js 22.12 or newer with npm.
  pause
  exit /b 1
)
if not exist node_modules\.bin\vite.cmd (
  call npm ci
  if errorlevel 1 (
    pause
    exit /b 1
  )
)
call npm run dev -- --open
if errorlevel 1 pause
