@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "DIGICELL_PROVIDER=openai"
set "DIGICELL_OPENAI_MODE=fast"
call "%~dp0BASLA.cmd" --event --openai %*
exit /b %errorlevel%
