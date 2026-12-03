@echo off
rem SPDX-License-Identifier: GPL-3.0-only
rem Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
rem Additional terms under GPLv3 section 7 apply: see NOTICE.
setlocal
cd /d "%~dp0"

set "CONFIG=%~1"
if "%CONFIG%"=="" set "CONFIG=play"

if /i "%CONFIG%"=="play" (
    set "BUILD_DIR=private\tools\PS2Recomp-Fixer\build\ps2recomp-play"
) else if /i "%CONFIG%"=="diagnostic" (
    set "BUILD_DIR=private\tools\PS2Recomp-Fixer\build\ps2recomp"
) else (
    echo Configuracao desconhecida: %CONFIG%
    echo Uso: build_runtime.bat [play^|diagnostic]
    pause
    exit /b 1
)

if not exist "%BUILD_DIR%\ps2xRuntime\ps2EntryRunner.vcxproj" (
    echo Configurando o build GPU (%CONFIG%)...
    python -m tools.setup.setup_runtime --config %CONFIG%
    if errorlevel 1 (
        echo Falha ao configurar %BUILD_DIR%.
        pause
        exit /b 1
    )
)

echo Compilando ps2EntryRunner (%CONFIG%)...
cmake --build "%BUILD_DIR%" --config Release --target ps2EntryRunner
set "RESULT=%ERRORLEVEL%"
if "%RESULT%"=="0" (
    echo Use run_game.bat para jogar ou run_replay.bat para reproduzir um replay .p2m2.
) else (
    echo Falha ao compilar o runtime GPU (%CONFIG%).
    pause
)
exit /b %RESULT%
