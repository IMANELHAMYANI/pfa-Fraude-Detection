@echo off
rem ============================================================
rem  FraudDetection : lancement en un clic
rem  1. Docker Desktop et la base PostgreSQL
rem  2. l'API FastAPI (fenetre "FraudDetection - API")
rem  3. l'interface React (fenetre "FraudDetection - Interface")
rem  4. le navigateur sur http://localhost:5173
rem  Pour tout arreter : double-cliquer sur arreter.bat
rem ============================================================
chcp 65001 >nul
cd /d "%~dp0"
title FraudDetection - lancement

if not exist ".venv\Scripts\python.exe" (
  echo [ERREUR] Environnement Python introuvable : .venv\Scripts\python.exe
  echo Creez-le une fois avec :  python -m venv .venv  puis  .venv\Scripts\pip install -e .
  pause
  exit /b 1
)
if not exist ".env" (
  echo [ERREUR] Fichier .env introuvable a la racine du projet.
  pause
  exit /b 1
)

echo [1/4] Docker Desktop...
docker info >nul 2>&1
if errorlevel 1 (
  start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"
  echo       Demarrage de Docker Desktop, patientez...
)
:attente_docker
docker info >nul 2>&1
if errorlevel 1 (
  timeout /t 3 /nobreak >nul
  goto attente_docker
)

echo [2/4] Base de donnees PostgreSQL...
docker compose up -d --wait postgres
if errorlevel 1 (
  echo [ERREUR] La base de donnees n'a pas demarre. Ouvrez Docker Desktop pour voir le detail.
  pause
  exit /b 1
)

echo [3/4] API (port 8000) et interface (port 5173)...
start "FraudDetection - API" cmd /k ".venv\Scripts\python.exe -m uvicorn fraudsense.api.main:app --port 8000 --app-dir src"
start "FraudDetection - Interface" cmd /k "cd frontend && npm run dev"

echo [4/4] Attente de l'API...
set /a essais=0
:attente_api
timeout /t 2 /nobreak >nul
curl -s -o nul http://localhost:8000/api/sante
if errorlevel 1 (
  set /a essais+=1
  if %essais% lss 60 goto attente_api
  echo [ATTENTION] L'API ne repond pas encore : regardez la fenetre "FraudDetection - API".
)

start "" http://localhost:5173
echo.
echo FraudDetection est lance : http://localhost:5173
echo Pour tout arreter : arreter.bat
timeout /t 5 >nul
