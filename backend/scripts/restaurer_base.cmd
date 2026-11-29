@echo off
rem Restaure une sauvegarde dans une base du conteneur dinika-base-quant.
rem Usage : scripts\restaurer_base.cmd fichier.dump [base_cible]
rem Par defaut, la cible est dinika_quant_restauree : la base de travail n'est pas touchee.
setlocal
cd /d "%~dp0..\.."
if "%~1"=="" (
  echo Usage : scripts\restaurer_base.cmd fichier.dump [base_cible]
  exit /b 1
)
set "CIBLE=%~2"
if "%CIBLE%"=="" set "CIBLE=dinika_quant_restauree"
docker cp "%~1" dinika-base-quant:/tmp/restauration.dump
if errorlevel 1 exit /b 1
docker exec dinika-base-quant psql -U dinika -d postgres -c "DROP DATABASE IF EXISTS %CIBLE%"
docker exec dinika-base-quant psql -U dinika -d postgres -c "CREATE DATABASE %CIBLE%"
if errorlevel 1 exit /b 1
docker exec dinika-base-quant pg_restore -U dinika -d %CIBLE% --no-owner /tmp/restauration.dump
if errorlevel 1 exit /b 1
echo Restauration terminee dans la base %CIBLE%.
endlocal
