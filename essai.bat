@echo off
chcp 65001 >nul
rem Essai local de COQORIKO sous Windows : double-cliquez sur ce fichier.
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 essai.py %*
  goto fin
)
python -c "import sys" >nul 2>&1
if %errorlevel%==0 (
  python essai.py %*
  goto fin
)
echo.
echo [COQORIKO] Python n'est pas installé sur cet ordinateur.
echo   1. Téléchargez Python 3.12 ou plus récent (gratuit) : https://www.python.org/downloads/
echo   2. Pendant l'installation, cochez la case "Add python.exe to PATH".
echo   3. Installez aussi Node.js, version LTS (gratuit) : https://nodejs.org/
echo   4. Double-cliquez de nouveau sur essai.bat.
echo.
:fin
pause
