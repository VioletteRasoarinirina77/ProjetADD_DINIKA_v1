@echo off
rem Sauvegarde la base Quant du conteneur dinika-base-quant dans sauvegardes\ (hors Git).
rem Usage : scripts\sauvegarder_base.cmd [fichier]
setlocal
cd /d "%~dp0..\.."
if not exist sauvegardes mkdir sauvegardes
set "FICHIER=%~1"
if "%FICHIER%"=="" (
  for /f %%d in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "FICHIER=sauvegardes\dinika_quant_%%d.dump"
)
docker exec dinika-base-quant pg_dump -U dinika -d dinika_quant -Fc -f /tmp/sauvegarde.dump
if errorlevel 1 exit /b 1
docker cp dinika-base-quant:/tmp/sauvegarde.dump "%FICHIER%"
if errorlevel 1 exit /b 1
echo Sauvegarde ecrite : %FICHIER%
endlocal
