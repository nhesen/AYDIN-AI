@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "DIGICELL_PROVIDER=openai"
set "DIGICELL_OPENAI_MODE=ultrafast"
call "%~dp0..\..\BASLA.cmd" --openai %*
exit /b %errorlevel%
