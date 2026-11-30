@echo off
setlocal
cd /d "%~dp0"
python -m tools.launcher %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo O launcher encerrou com codigo %RESULT%. Confira se o Python esta instalado e no PATH.
    pause
)
exit /b %RESULT%
