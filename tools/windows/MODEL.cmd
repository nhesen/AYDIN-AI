@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "AYDIN_PROVIDER=qwen"
set "OPENAI_API_KEY="
chcp 65001 >nul
set "OLLAMA_HOST=127.0.0.1:11434"
set "AYDIN_OLLAMA=auto"
set "AYDIN_WARMUP=1"
set "OLLAMA_MODEL=qwen3:4b-instruct"
set "AYDIN_EMBED_MODEL="
where ollama >nul 2>&1
if errorlevel 1 goto needollama
ollama list >nul
if errorlevel 1 goto needollama
echo Qwen3 4B hazırlanır. İlk yükləmə təxminən 2,5 GB-dır.
ollama pull qwen3:4b-instruct
if errorlevel 1 goto fail
choice /C YN /N /M "Semantik axtarış üçün bge-m3 də yüklənsin? Təxminən 1,2 GB. [Y/N] "
if errorlevel 2 goto start
if not errorlevel 1 exit /b 1
ollama pull bge-m3
if errorlevel 1 goto fail
set "AYDIN_EMBED_MODEL=bge-m3"

:start
call "%~dp0..\..\BASLA.cmd" %*
exit /b %errorlevel%

:needollama
echo Ollama-nı quraşdırıb açın. https://ollama.com/download/windows
:fail
echo Model hazır deyil. Model yükləmədən işləmək üçün LOCAL.cmd faylını açın.
pause
exit /b 1
