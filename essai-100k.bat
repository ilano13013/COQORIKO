@echo off
chcp 65001 >nul
rem Essai « grand index » : environ 100 000 pages (grands sites français + pages variées de FineWeb-2).
rem Prévoir 6 à 8 Go de disque et plusieurs heures ; le moteur est utilisable pendant l'import.
cd /d "%~dp0"
echo.
echo [COQORIKO] Essai grand index : environ 100 000 pages.
echo   - environ 6 à 8 Go de disque, plusieurs heures d'import (le moteur est utilisable pendant ce temps)
echo   - vous pouvez arrêter avec Ctrl+C et relancer plus tard : les pages déjà importées sont conservées
echo.
call "%~dp0essai.bat" --sites essai\sites-etendu.txt --grand-index %*
