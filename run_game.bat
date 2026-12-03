@echo off
rem SPDX-License-Identifier: GPL-3.0-only
rem Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
rem Additional terms under GPLv3 section 7 apply: see NOTICE.
setlocal
cd /d "%~dp0"
set "DOD_MUTE="
echo KOF XI - Jogo interativo ^(GPU^)
echo Logs em private\fixer-port\play_out.txt e play_err.txt
python tools\runtime\run_native.py --stdout private\fixer-port\play_out.txt --stderr private\fixer-port\play_err.txt %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo O jogo encerrou com codigo %RESULT%.
    pause
)
exit /b %RESULT%
