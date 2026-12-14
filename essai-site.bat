@echo off
rem COQORIKO - essai du "moteur pour votre site" (a lancer pendant que essai.bat tourne).
rem Cree un espace de demonstration sur un site deja indexe et ouvre sa page de resultats.
rem Autre site : essai-site.bat --domaine www.insee.fr
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [COQORIKO] Lancez d abord essai.bat, laissez sa fenetre ouverte, puis relancez essai-site.bat.
  goto fin
)
".venv\Scripts\python.exe" -m coqoriko espace demo --essai %*
:fin
pause
