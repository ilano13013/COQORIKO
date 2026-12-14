@echo off
rem Essai "grand index" : environ 100 000 pages (grands sites francais, presse, pages variees de FineWeb-2).
rem Fichier volontairement sans accents (l'invite de commandes Windows lit mal les accents).
cd /d "%~dp0"
echo.
echo [COQORIKO] Essai grand index : environ 100 000 pages.
echo   - environ 8 Go de disque, plusieurs heures d'import
echo   - le moteur s'ouvre tout de suite : vous pouvez chercher pendant l'import
echo   - Ctrl+C pour arreter ; au prochain lancement, les pages deja importees sont conservees
echo.
call "%~dp0essai.bat" --sites essai\sites-etendu.txt --grand-index %*
