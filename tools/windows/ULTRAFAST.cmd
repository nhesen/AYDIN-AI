@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "AYDIN_PROVIDER=openai"
set "AYDIN_OPENAI_MODE=ultrafast"
call "%~dp0..\..\BASLA.cmd" --openai %*
exit /b %errorlevel%
