@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0..\.." || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
echo AYDIN AI - OpenAI API
echo 1. Qısa sınaq - ən çox 48 ödənişli sorğu
echo 2. Tam sınaq - ən çox 384 ödənişli sorğu
echo 3. Əvvəlki canlı sınağın qalibi ilə Ayla-nı başlat
echo 4. Çıx
choice /c 1234 /n /m "Seçim [1-4] "
if errorlevel 4 goto done
if errorlevel 3 goto best
if errorlevel 2 goto full
if not errorlevel 1 goto done
set "opts=--live"
goto compare
:full
set "opts=--live --full"
:compare
if exist ".venv\Scripts\python.exe" goto local
where py >nul 2>&1
if errorlevel 1 goto systempython
py -3 tools\compare_openai.py %opts%
goto finish
:systempython
python tools\compare_openai.py %opts%
goto finish
:local
".venv\Scripts\python.exe" tools\compare_openai.py %opts%
goto finish
:best
call "%~dp0..\..\BASLA.cmd" --best-measured
:finish
set "code=%errorlevel%"
pause
popd
exit /b %code%
:done
popd
exit /b 0
