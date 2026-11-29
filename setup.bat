@echo off
setlocal
cd /d "%~dp0"
echo KOF XI - Setup do runtime GPU a partir do seu disco
echo Uso: setup.bat [--iso "caminho\para\KOF XI.iso"]
echo Logs em private\setup-logs\
python -m tools.setup.setup_runtime %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo O setup falhou com codigo %RESULT%.
    pause
)
exit /b %RESULT%
