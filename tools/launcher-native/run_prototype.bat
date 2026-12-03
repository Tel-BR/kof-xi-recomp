@echo off
rem SPDX-License-Identifier: GPL-3.0-only
rem Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
rem Additional terms under GPLv3 section 7 apply: see NOTICE.
rem Disc prototype of the native launcher (ADR-0007). Build first (see README.md), then run this from anywhere.
rem Keys: B start (fake startup), Enter finish, O settings position, V vsync, F11 fullscreen, Esc back/quit. Drag the disc.
setlocal
set "ROOT=%~dp0..\.."
set "EXE=%ROOT%\private\launcher-native-build\launcher_native.exe"
if not exist "%EXE%" (
  echo Build the prototype first: see tools\launcher-native\README.md
  exit /b 1
)
if not exist "%ROOT%\private\launcher-native-assets\face0.png" (
  python "%ROOT%\tools\launcher-native\bake_disc.py" "%ROOT%\private\launcher-native-assets"
)
"%EXE%" --assets "%ROOT%\private\launcher-native-assets" %*
