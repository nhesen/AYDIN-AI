@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "AYDIN_PROVIDER=openai"
call "%~dp0BASLA.cmd" --openai %*
exit /b %errorlevel%
