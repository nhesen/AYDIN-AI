@echo off
setlocal EnableExtensions DisableDelayedExpansion
if not defined AYDIN_PROVIDER set "AYDIN_PROVIDER=openai"
if not defined AYDIN_OPENAI_MODE set "AYDIN_OPENAI_MODE=ultrafast"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
pushd "%~dp0" || exit /b 1
set "VENV=.venv\Scripts\python.exe"
rem Keep the inherited API key out of Python setup, ensurepip and pip.
setlocal
set "OPENAI_API_KEY="
chcp 65001 >nul
if exist "%VENV%" goto check
py -3 -c "import sys;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if not errorlevel 1 goto pylauncher
python -c "import sys;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if errorlevel 1 goto needpython
python -m venv .venv
if errorlevel 1 goto fail
goto check

:pylauncher
py -3 -m venv .venv
if errorlevel 1 goto fail

:check
"%VENV%" -c "import sys;sys.exit(sys.version_info[:2] < (3,10))"
if errorlevel 1 goto needpython
"%VENV%" -m pip --version >nul 2>&1
if not errorlevel 1 goto dependencies
"%VENV%" -m ensurepip --upgrade
if errorlevel 1 goto fail

:dependencies
"%VENV%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto fail
endlocal
"%VENV%" run.py %*
if errorlevel 1 goto fail
popd
exit /b 0

:needpython
echo Python 3.10 və ya daha yeni versiya tələb olunur. https://www.python.org/downloads/windows/
echo Köhnə .venv varsa, adını dəyişib yenidən başladın.
:fail
echo Başlatma alınmadı. Yuxarıdakı xətanı yoxlayın.
popd
pause
exit /b 1
