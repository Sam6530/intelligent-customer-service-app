@echo off
setlocal
cd /d "%~dp0"
docker info >nul 2>&1 || (echo Start Docker Desktop first. & pause & exit /b 1)
if not exist .env (
  echo Configure .env using .env.compose.example first.
  pause
  exit /b 1
)
docker compose up -d --build --wait || (docker compose logs --tail 20 init & pause & exit /b 1)
docker compose port web 80
pause
