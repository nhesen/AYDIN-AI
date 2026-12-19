@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "AYDIN_PROVIDER=qwen"
set "OPENAI_API_KEY="
call "%~dp0..\..\BASLA.cmd" %*
exit /b %errorlevel%
