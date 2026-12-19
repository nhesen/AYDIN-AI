@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "VENV=.venv\Scripts\python.exe"
setlocal
set "OPENAI_API_KEY="
chcp 65001 >nul
echo AYDIN AI - GPT-6.2 Astra / Ultrafast / Medium
echo 80 dialoq, 195 mesaj. OpenAI API-yə ən çox 195 ödənişli sorğu göndərilə bilər.
choice /c 12 /n /m "1. Canlı sınağa başla    2. Çıx   "
if not errorlevel 1 goto done
if errorlevel 2 goto done
if exist "%VENV%" goto check
py -3 -c "import sys;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if errorlevel 1 goto systempython
py -3 -m venv .venv
if errorlevel 1 goto fail
goto check
:systempython
python -c "import sys;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if errorlevel 1 goto fail
python -m venv .venv
if errorlevel 1 goto fail
:check
"%VENV%" -c "import sys;sys.exit(sys.version_info[:2] < (3,10))"
if errorlevel 1 goto fail
"%VENV%" -c "import fastapi,uvicorn,redis;from pydantic import field_validator" >nul 2>&1
if not errorlevel 1 goto run
"%VENV%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto fail
:run
endlocal
"%VENV%" tools\dialogue_benchmark.py --live
set "code=%errorlevel%"
pause
popd
exit /b %code%
:fail
echo Python 3.10 və ya daha yeni versiya və requirements.txt paketləri tələb olunur.
pause
popd
exit /b 1
:done
popd
exit /b 0
