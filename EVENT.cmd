@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "AYDIN_PROVIDER=openai"
set "AYDIN_OPENAI_MODE=fast"
call "%~dp0BASLA.cmd" --event --openai %*
exit /b %errorlevel%
