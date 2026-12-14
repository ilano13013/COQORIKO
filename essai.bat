@echo off
setlocal
rem Essai local de COQORIKO sous Windows : double-cliquez sur ce fichier.
rem Fichier volontairement sans accents (l'invite de commandes Windows lit mal les accents).
rem Si Python 3.11+ manque, il est telecharge depuis python.org (gratuit, signature verifiee)
rem et installe pour l'utilisateur courant seulement, sans droits administrateur.
cd /d "%~dp0"
title COQORIKO - essai local
set "PYV=3.12.10"
set "PYLOCAL=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"

if exist "%PYLOCAL%" goto avec_local
where py >nul 2>&1
if errorlevel 1 goto essai_python
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 goto avec_py
:essai_python
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 goto avec_python

echo.
echo [COQORIKO] Python n'est pas installe sur cet ordinateur : il va etre installe automatiquement.
echo   - source : python.org (site officiel, gratuit), version %PYV%, environ 25 Mo
echo   - pour votre compte seulement, sans droits administrateur
echo.
echo Appuyez sur une touche pour continuer, ou fermez cette fenetre pour annuler.
pause >nul
set "INST=%TEMP%\python-%PYV%-amd64.exe"
echo [COQORIKO] Telechargement de Python...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/%PYV%/python-%PYV%-amd64.exe' -OutFile $env:INST; $s = Get-AuthenticodeSignature $env:INST; if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'Python Software Foundation') { Remove-Item $env:INST; throw 'signature du fichier invalide' }"
if errorlevel 1 goto echec
echo [COQORIKO] Installation de Python (une a deux minutes)...
"%INST%" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_doc=0
if errorlevel 1 goto echec
del "%INST%" >nul 2>&1
if not exist "%PYLOCAL%" goto echec
echo [COQORIKO] Python est installe.

:avec_local
"%PYLOCAL%" essai.py %*
goto fin
:avec_py
py -3 essai.py %*
goto fin
:avec_python
python essai.py %*
goto fin

:echec
echo.
echo [COQORIKO] L'installation automatique de Python a echoue.
echo   Installez-le vous-meme : https://www.python.org/downloads/
echo   (cochez "Add python.exe to PATH"), puis double-cliquez de nouveau sur essai.bat.
echo.
:fin
pause
