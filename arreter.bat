@echo off
rem FraudDetection : arret de l'API, de l'interface et de la base de donnees
chcp 65001 >nul
cd /d "%~dp0"
taskkill /FI "WINDOWTITLE eq FraudDetection - API*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq FraudDetection - Interface*" /T /F >nul 2>&1
docker compose stop
echo FraudDetection est arrete.
timeout /t 3 >nul
