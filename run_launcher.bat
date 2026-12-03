@echo off
rem SPDX-License-Identifier: GPL-3.0-only
rem Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
rem Additional terms under GPLv3 section 7 apply: see NOTICE.
setlocal
cd /d "%~dp0"
python -m tools.launcher %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo O launcher encerrou com codigo %RESULT%. Confira se o Python esta instalado e no PATH.
    pause
)
exit /b %RESULT%
