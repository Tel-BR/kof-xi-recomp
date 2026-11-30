# GPU runtime and reference replays / Runtime GPU e replays de referência

## Run on Windows

| Action | Command |
| --- | --- |
| Play with the installed GPU build | `run_game.bat` |
| Run the local Reference Scenario | `run_replay.bat` |
| Play a specific power-on recording | `run_replay.bat "path\to\recording.p2m2"` |
| Set up a fresh clone with your own disc | `setup.bat --iso "path\to\KOF XI.iso"` |
| Rebuild play runtime (logs off) | `build_runtime.bat play` (default) |
| Rebuild diagnostic runtime (logs on) | `build_runtime.bat diagnostic` |

The play runner builds into `private/tools/PS2Recomp-Fixer/build/ps2recomp-play/ps2xRuntime/Release` (with `PS2X_ENABLE_RUNTIME_LOGS=OFF`, `PS2X_ENABLE_IOP_RPC_TRACE=OFF` and `PS2X_ENABLE_AGRESSIVE_LOGS=OFF`), while the diagnostic runner builds into `private/tools/PS2Recomp-Fixer/build/ps2recomp/ps2xRuntime/Release`. Both keep adjacent `game.ini` and DLL dependencies staged. The user's disc, extracted boot ELF, recordings, and logs stay under `private/`. The no-argument replay uses the local `issue11_2026-11-26.p2m2`, the current-build recording from issue #11. Without it, the launcher falls back to the retired `ticket19.p2m2`, then to `ticket19_trunc1000.p2m2`.

The runtime reads both recorded controller packets at the emulated VSync, including analog axes and pressures. The runner closes at the file's declared length. Savestate-based recordings require emulator state and are rejected. The GPU port and the Reference Emulator start the game through different boot paths. The replay's timing follows the recording tables, and visual or game-state parity needs a separate comparison.

The two interactive batches clear the automated test mute before starting the runner. Their logs are in `private/fixer-port/`.

## Clean setup from a fresh clone

[Issue #4](https://github.com/Tel-BR/kof-xi-recomp/issues/4) covers the Windows x64 GPU build. Install Visual Studio 2022 (Build Tools are enough) with the C++ workload, CMake 3.24+, Python 3.9+ and Git. Then, from a new clone, with your own KOF XI US disc image (SLUS-21687 v1.00):

```bat
git clone https://github.com/Tel-BR/kof-xi-recomp.git
cd kof-xi-recomp
setup.bat --iso "C:\path\to\your\KOF XI.iso"
build_runtime.bat
```

Without `--iso`, setup uses the only `.iso` in `private\ps2\`. `setup.bat` runs `tools/setup/setup_runtime.py`. Every step is skipped when it has already finished, so a failed setup can simply be run again. Everything it creates stays under `private/`, and each step's log is in `private/setup-logs/`.

1. Checks Windows, Python, Git, CMake and the Visual Studio C++ x64 tools.
2. Extracts the disc into `private/extracted/` and checks the SHA-1 of `SLUS_216.87`.
3. Clones PS2Recomp-Fixer at `c5a71482dd99f1351bd1ac9d9549098645ddf12c` into `private/tools/`, runs its `fetch_deps.ps1`, copies `examples/generic_runner/main.cpp` into the runner folder and applies the five patches from `tools/runtime/patches/` in one atomic `git apply`. The order is in `tools/setup/manifest.py`.
4. Builds the PCSX2 microVU library, the GS DLL and the recompiler, and configures the runtime build with the options of the installed GPU build (`PS2X_ENABLE_AGRESSIVE_LOGS=OFF`).
5. Copies the committed symbol map to `private/symbols.csv` and checks its SHA-256. It does not overwrite a different file there.
6. Renders the committed profile to `private/fixer-port/recomp_fixer.toml` and generates the runner sources. Generation must report `Unhandled instructions: 0`.
7. Puts the GS DLL, its resources, SDL2 and a new `game.ini` next to the runner. An existing `private/fixer-port/game.ini` is kept.

`build_runtime.bat` then builds `ps2EntryRunner`, and `run_game.bat` and `run_replay.bat` launch it as described above.

The recompiler profile and the symbol map are committed as `tools/setup/templates/recomp_fixer.toml.in` and `tools/setup/templates/symbols.csv` at the owner's decision. They hold only addresses and symbol names. The disc is still the only source of game code and assets. The symbol map is the one behind the installed runner: the 2026-11-21 Ghidra export plus the 66 code-tail entries from `0x280830` to `0x282000`. A fresh headless export from the same disc does not reproduce it (see the validation below). `tools.symbols.export_symbols` still needs Ghidra 12.2 with JDK 25 in `private/tools/`.

### Issue #4 fresh-clone validation on 2026-11-29

- A new clone of `fix/black-screen` ran `setup.bat` with the owner's disc in about 10 minutes. `build_runtime.bat` then built `ps2EntryRunner` in about 20 minutes, once `4048aa2` installed the generated headers. No step outside the two batch files was needed.
- The fresh runs exposed manual steps the installed checkout depended on. Runtime patches checked out as CRLF broke `git apply`. The `KOF_GS_DISPFIX` display rewrite and the `DOD_IMAGE_TRACE` diagnostics existed only as local edits; they are now `ps2recomp-fixer-gs-display-and-trace.patch`. The generated declaration headers had been copied by hand into `ps2xRuntime/include`. Headless Ghidra relied on a hand-edited `launch.properties` that selected JDK 25 and a private settings folder. Setup now covers the first three; the fourth matters only for `export_symbols`, which setup no longer runs.
- With the five patches, every patched Fixer source matches the installed tree, ignoring line endings.
- A fresh headless Ghidra export from the same disc does not reproduce the installed symbol map. It lacks 37 entries, including `0x1FB188`, adds 66 and differs in 91. Setup therefore uses the committed map.
- The first fresh-clone runner stayed on the boot screen with zero SIF RPC calls and 4 CD reads because of two missing profile entries that the installed tree had only from earlier manual repairs and older generator behavior:
  1. `0x00114290` (`sceCdLayerSearchFile`, called by `sceCdSearchFile` at `0x00114590`) was listed in `entry_points` instead of bound to `sceCdSearchFile` in `stubs`, so the guest implementation spun at `0x114328..0x1143b4` waiting for IOP server `0x80000597`.
  2. `0x001FC9D8` (a 96-byte leaf delay helper inside `FUN_001e8928`'s `0x001E8928..0x001FD258` span, materialized at `0x1fcef4` and called via `JALR` at `0x1f6200`) was omitted from `symbols.csv`; older generator output had exposed every instruction of `FUN_001e8928` because it contained a `JALR`, whereas `c5a7148` requires `"entry_001fc9d8@0x001FC9D8"` in `entry_points`.
- With both entries in `tools/setup/templates/recomp_fixer.toml.in`, `setup.bat` regenerated 25,309 functions (`Unhandled instructions: 0`, 237 stubs) and `build_runtime.bat` linked `ps2EntryRunner.exe` with zero errors. The rebuilt runner passed both the 1,000-field replay (75 SIF RPC calls, 13 CD reads) and the 12,365-frame issue #11 recording (75 SIF RPC calls, 64 CD reads, zero missing branch targets, zero `vfprintf`/`vsprintf` errors), reaching the title screen, main menu, character and order selection, and the Stage 01 fight.

## Clean build from a configured checkout (manual, 2026-11-26)

This was the manual procedure before `setup.bat`. It builds into a separate folder from inputs that are already configured.

[Issue #4](https://github.com/Tel-BR/kof-xi-recomp/issues/4) covers the Windows x64 GPU build. Start with Visual Studio 2022 Build Tools with the C++ workload, CMake 3.24+, Python 3, and the configured PS2Recomp-Fixer checkout under `private/tools/` at `c5a71482dd99f1351bd1ac9d9549098645ddf12c`. It must have the runtime patches, downloaded dependencies, the private generated runner sources and registration table, and a local `game.ini` with `renderer = pcsx2`, `vu1 = microvu`, and absolute paths to the owner's ELF and disc image. For validation, have both local replay recordings in `private/tools/pcsx2/`. See the [GPU runtime milestone](agents/gpu-runtime-milestone.md) for the patch order and local profile requirements.

Run from the repository root in a Visual Studio Developer PowerShell. The new directory holds the build products and logs. Use the pinned FFmpeg archive already cached by the configured checkout, or set `$ffmpeg` to the absolute path of the same archive elsewhere under `private/`.

```powershell
$fixer = (Resolve-Path 'private/tools/PS2Recomp-Fixer').Path
$src = Join-Path $fixer 'third_party/src'
$clean = Join-Path $fixer 'build-issue4-clean'
$ffmpeg = Join-Path $fixer 'build/ps2recomp/ThirdParty/ffmpeg-prefix/src/ffmpeg-n7.1-241205-lgpl-amd64-shared.zip'
if (Test-Path -LiteralPath $clean) { throw "Choose a new build directory: $clean" }
if (-not (Test-Path -LiteralPath $ffmpeg -PathType Leaf)) { throw "FFmpeg archive missing: $ffmpeg" }
New-Item -ItemType Directory -Path $clean | Out-Null
$vs = @('-G', 'Visual Studio 17 2022', '-A', 'x64')
$env:_CL_ = '/MP8'

cmake -S "$src/kzvu" -B "$clean/microvu" @vs `
    "-DKZVU_PCSX2_DIR=$fixer/third_party/_downloads/pcsx2_646df006a4" -DKZVU_BUILD_TEST=OFF *> "$clean/microvu.log"
if ($LASTEXITCODE) { throw 'See microvu.log' }
cmake --build "$clean/microvu" --config Release --target kzvu --parallel 1 -- /nodeReuse:false *>> "$clean/microvu.log"
if ($LASTEXITCODE) { throw 'See microvu.log' }

cmake -S "$src/pcsx2gs/pcsx2-gs" -B "$clean/gs" @vs *> "$clean/gs.log"
if ($LASTEXITCODE) { throw 'See gs.log' }
cmake --build "$clean/gs" --config Release --target pcsx2gs --parallel 2 -- /nodeReuse:false *>> "$clean/gs.log"
if ($LASTEXITCODE) { throw 'See gs.log' }

$deps = @('RAYLIB=raylib', 'ELFIO=elfio', 'TOML11=toml11', 'FMT=fmt',
          'LIBDWARF=libdwarf', 'RABBITIZER=rabbitizer', 'NLOHMANN_JSON=nlohmann_json') | ForEach-Object {
    $name, $folder = $_ -split '='
    "-DFETCHCONTENT_SOURCE_DIR_$name=$(Join-Path $src $folder)"
}
cmake -S "$src/PS2Recomp" -B "$clean/native" @vs @deps `
    -DFETCHCONTENT_FULLY_DISCONNECTED=ON -DPS2X_BUILD_STUDIO=OFF -DPS2X_ENABLE_SCCACHE=OFF `
    -DPS2X_ENABLE_DEBUG_UI=OFF -DPS2X_ENABLE_FFMPEG=ON "-DPS2X_FFMPEG_ARCHIVE=$ffmpeg" `
    -DPS2X_ENABLE_AGRESSIVE_LOGS=OFF -DPS2X_IOP_BUILD_TESTS=ON `
    "-DDOD_KZVU_LIB=$clean/microvu/Release/kzvu.lib" `
    '-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /MP /bigobj /utf-8' `
    '-DCMAKE_C_FLAGS=/DWIN32 /D_WINDOWS /MP /utf-8' *> "$clean/native-configure.log"
if ($LASTEXITCODE) { throw 'See native-configure.log' }
cmake --build "$clean/native" --config Release --target ps2EntryRunner ps2_recomp --parallel 2 -- /nodeReuse:false *> "$clean/native.log"
if ($LASTEXITCODE) { throw 'See native.log' }
```

Stage the new runner, GS DLL and their dependencies in an empty directory. Supply your own local `game.ini` if it lives at another path. The short replay checks GPU initialization and progress beyond the former stall at field 439. Use the full local Reference Scenario to check the title and menus.

```powershell
$release = Join-Path $clean 'native/ps2xRuntime/Release'
$gs = Join-Path $clean 'gs/Release'
$validation = (New-Item -ItemType Directory -Path "$clean/replay-check" -Force -ErrorAction Stop).FullName
$stage = (New-Item -ItemType Directory -Path "$validation/runner" -ErrorAction Stop).FullName
Copy-Item -LiteralPath "$release/ps2EntryRunner.exe" -Destination $stage -ErrorAction Stop
Get-ChildItem -LiteralPath $release -File -Filter '*.dll' |
    Where-Object Name -NotIn 'pcsx2gs.dll', 'SDL2.dll' |
    Copy-Item -Destination $stage -ErrorAction Stop
Copy-Item -LiteralPath "$gs/pcsx2gs.dll", "$gs/resources" -Destination $stage -Recurse -ErrorAction Stop
Copy-Item -LiteralPath "$src/SDL2-2.30.9/lib/x64/SDL2.dll", 'private/fixer-port/game.ini' -Destination $stage -ErrorAction Stop

Remove-Item Env:DOD_MUTE -ErrorAction SilentlyContinue
python -m tools.runtime.run_native --exe "$stage/ps2EntryRunner.exe" `
    --replay private/tools/pcsx2/ticket19_trunc1000.p2m2 --timeout 120 `
    --stdout "$validation/replay-out.log" --stderr "$validation/replay-err.log"
if ($LASTEXITCODE) { throw 'See replay-out.log and replay-err.log' }
foreach ($pattern in 'renderer: PCSX2 GS', '\[runner\] reached VSync 1000\b') {
    if (-not (Select-String -Path "$validation/replay-err.log" -Pattern $pattern -Quiet)) {
        throw "Missing short replay marker: $pattern"
    }
}
```

For the full Reference Scenario, use the same executable with the full local recording. The check passes when the run reaches VSync 11,782 and shows both the title screen and main menu. Verify both screens in the runtime window or in the private presentation captures.

```powershell
$env:DOD_FRAME_CAPTURE_DIR = (New-Item -ItemType Directory -Path "$validation/full-captures").FullName
$env:DOD_FRAME_CAPTURE_EVERY = '1'
python -m tools.runtime.run_native --exe "$stage/ps2EntryRunner.exe" `
    --replay private/tools/pcsx2/ticket19.p2m2 --timeout 420 `
    --stdout "$validation/full-out.log" --stderr "$validation/full-err.log"
$replayStatus = $LASTEXITCODE
Remove-Item Env:DOD_FRAME_CAPTURE_DIR, Env:DOD_FRAME_CAPTURE_EVERY
if ($replayStatus) { throw 'See full-out.log and full-err.log' }
if (-not (Select-String -Path "$validation/full-err.log" -Pattern '\[runner\] reached VSync 11782\b' -Quiet)) {
    throw 'Missing final VSync marker in full-err.log'
}
```

In the same terminal, `dumpbin /headers "$release/ps2EntryRunner.exe"` should show `8664 machine (x64)` and `20B magic # (PE32+)`.

The build above compiles the generated inputs already installed in the Fixer source tree. Check the existing symbol export and test generation separately. Use the same CSV that the private profile references via `ghidra_output`. The new sources and the generation report go into an empty private directory.

```powershell
python -m tools.symbols.export_symbols --verify-only
if ($LASTEXITCODE) { throw 'Symbol validation failed' }
$audit = Join-Path $clean 'generation-check'
New-Item -ItemType Directory -Path $audit -ErrorAction Stop | Out-Null
$generated = New-Item -ItemType Directory -Path "$audit/generated" -ErrorAction Stop
$output = $generated.FullName.Replace('\', '/')
$profile = Get-Content -LiteralPath 'private/fixer-port/recomp_fixer.toml' -Raw
$outputSetting = '(?m)^output\s*=[^\r\n]*'
if ([regex]::Matches($profile, $outputSetting).Count -ne 1) { throw 'Expected one output setting' }
$profile = $profile -replace $outputSetting, ('output = "' + $output + '/"')
[IO.File]::WriteAllText("$audit/recomp.toml", $profile)
& "$clean/native/ps2xRecomp/Release/ps2_recomp.exe" "$audit/recomp.toml" `
    1> "$audit/stdout.log" 2> "$audit/stderr.log"
if ($LASTEXITCODE -or -not (Select-String -Path "$audit/stdout.log" -Pattern '^Unhandled instructions: 0$' -Quiet)) {
    throw 'Check the generation report in generation-check/stdout.log'
}
```

### Issue #4 validation on 2026-11-26

- CMake 3.31.12 and MSVC 19.44 built the microVU library, GS DLL, runner and recompiler under `private/tools/PS2Recomp-Fixer/build-issue4-clean`. The corrected runner passed the PE32+ x64 header check. Its build log is `native-release.log`.
- The first build inherited `PS2X_ENABLE_AGRESSIVE_LOGS=ON` from the Fixer default and emitted per-transfer SIF logs during the replay. Pinning `OFF` matches the installed GPU configuration. At field 900 of the full replay, the measured rate rose from 11.8 to about 60 fields per second after correcting the build.
- The staged runner and GS DLL in `replay-check/runner` matched the build artifacts by SHA-256. The short replay used PCSX2 GS with DirectX 11 and ended at VSync 1,000. The full replay captures confirmed the title and main menu, and the runner exited with code 0 at VSync 11,782. The full log still contains guest `vfprintf` diagnostics.
- The local symbol export validated 25,243 records. The rebuilt recompiler processed 25,243 functions into a separate empty directory with zero unhandled instructions, zero decode failures and 135 warnings. The regenerated sources and registration table differ from the configured inputs linked into the new runner. See `generation-check/stdout.log`. All 52 repository Python tests passed using the existing fixtures.

### Issue #11 validation on 2026-11-26

- The owner's `ticket19.p2m2` is retired as the current-build verification recording. It and its short copy stay in `private/tools/pcsx2/`, with archived copies, SHA-256 sums and the last current-build logs in `private/replays/retired-2026-11-26/`. Do not delete them without a separate decision.
- A new Reference Scenario, `issue11_2026-11-26.p2m2`, was recorded from power-on in the Reference Emulator (PCSX2 v2.8.2) with cheats off: 12,365 frames from boot through ARCADE PLAY, character and order selection to the first fight. The per-game cheats used for ticket 14 were switched off for the recording and restored afterwards.
- The installed GPU runner reached VSync 12,365 with the new recording and logged 4,811 `vfprintf error` lines. Almost all came from the fight HUD's stage-number text, which the game builds with its own `vsprintf` at `0x122DD0`. That function formats through a string FILE on the guest stack, and the host `vfprintf` stub at `0x121580` rejects it. The text was missing from the native fight HUD, while the Reference Emulator showed it.
- `python -m tools.runtime.bind_host_stub <runner dir> 0x122dd0 vsprintf` binds that function to the existing host `vsprintf` handler. The private profile lists `vsprintf@0x00122DD0` among its stubs, so a new generation produces the same binding. After an incremental rebuild, the same recording reached VSync 12,365 with no `vfprintf` or `vsprintf` errors, and the stage text appeared in the native fight HUD. The previous runner is kept as `ps2EntryRunner.pre-issue11.exe`.
- The native run and the Reference Emulator reached different fights from the same recording: a different stage and opponent team. Both native runs matched each other. That divergence is outside this issue.

## Executar no Windows

| Ação | Comando |
| --- | --- |
| Jogar com o build GPU instalado | `run_game.bat` |
| Rodar o Cenário de referência local | `run_replay.bat` |
| Rodar uma gravação específica iniciada do boot | `run_replay.bat "caminho\para\gravacao.p2m2"` |
| Montar um clone novo com o seu próprio disco | `setup.bat --iso "caminho\para\KOF XI.iso"` |
| Recompilar um checkout GPU já configurado | `build_runtime.bat` |

Os dois launchers usam o runner Release em `private/tools/PS2Recomp-Fixer/build/ps2recomp/ps2xRuntime/Release` e leem o `game.ini` ao lado do executável. O disco do usuário, o ELF extraído, as gravações e os logs ficam em `private/`. O replay sem argumento usa o arquivo local `issue11_2026-11-26.p2m2`, a gravação do build atual feita na issue #11. Sem ele, o launcher recorre ao `ticket19.p2m2` aposentado e depois ao `ticket19_trunc1000.p2m2`.

O runtime lê os pacotes gravados dos dois controles no VSync emulado, incluindo os eixos analógicos e as pressões. O runner encerra na duração declarada no arquivo. Replays iniciados de savestate são rejeitados porque dependem do estado do emulador. O port GPU e o Emulador de referência iniciam o jogo por caminhos diferentes. O replay segue os campos gravados e a equivalência visual ou de estado exige uma comparação à parte.

Os dois batches interativos limpam o mudo dos testes automatizados ao iniciar o runner. Os logs ficam em `private/fixer-port/`.

## Setup limpo a partir de um clone novo

A [issue #4](https://github.com/Tel-BR/kof-xi-recomp/issues/4) cobre o build GPU para Windows x64. Instale o Visual Studio 2022 (o Build Tools basta) com a carga de trabalho de C++, CMake 3.24+, Python 3.9+ e Git. Depois, num clone novo e com a sua própria imagem do disco americano de KOF XI (SLUS-21687 v1.00):

```bat
git clone https://github.com/Tel-BR/kof-xi-recomp.git
cd kof-xi-recomp
setup.bat --iso "C:\caminho\para\o\seu\KOF XI.iso"
build_runtime.bat
```

Sem `--iso`, o setup usa o único `.iso` em `private\ps2\`. O `setup.bat` roda `tools/setup/setup_runtime.py`. Cada etapa já concluída é pulada, então um setup que falhou pode ser rodado de novo. Tudo o que ele cria fica em `private/`, e o log de cada etapa fica em `private/setup-logs/`.

1. Confere Windows, Python, Git, CMake e as ferramentas C++ x64 do Visual Studio.
2. Extrai o disco em `private/extracted/` e confere o SHA-1 do `SLUS_216.87`.
3. Clona o PS2Recomp-Fixer na revisão `c5a71482dd99f1351bd1ac9d9549098645ddf12c` em `private/tools/`, roda o `fetch_deps.ps1` dele, copia `examples/generic_runner/main.cpp` para a pasta do runner e aplica os cinco patches de `tools/runtime/patches/` num único `git apply` atômico. A ordem está em `tools/setup/manifest.py`.
4. Compila a biblioteca microVU do PCSX2, a DLL do GS e o recompilador, e configura o build do runtime com as opções do build GPU instalado (`PS2X_ENABLE_AGRESSIVE_LOGS=OFF`).
5. Copia o mapa de símbolos versionado para `private/symbols.csv` e confere o SHA-256. Não sobrescreve um arquivo diferente que já esteja lá.
6. Preenche o perfil versionado em `private/fixer-port/recomp_fixer.toml` e gera as fontes do runner. A geração precisa registrar `Unhandled instructions: 0`.
7. Coloca a DLL do GS, os recursos dela, o SDL2 e um `game.ini` novo ao lado do runner. Um `private/fixer-port/game.ini` existente é mantido.

Em seguida, o `build_runtime.bat` compila o `ps2EntryRunner`, e o `run_game.bat` e o `run_replay.bat` o executam como descrito acima.

O perfil do recompilador e o mapa de símbolos estão no git como `tools/setup/templates/recomp_fixer.toml.in` e `tools/setup/templates/symbols.csv`, por decisão do dono. Eles contêm só endereços e nomes de símbolos. O disco continua sendo a única fonte de código e assets do jogo. O mapa de símbolos é o que gerou o runner instalado: o export do Ghidra de 21/11/2026 mais as 66 entradas do final do código, de `0x280830` a `0x282000`. Um export headless novo a partir do mesmo disco não o reproduz (veja a validação abaixo). O `tools.symbols.export_symbols` continua exigindo o Ghidra 12.2 com o JDK 25 em `private/tools/`.

### Validação da issue #4 com clone novo em 29/11/2026

- Um clone novo do `fix/black-screen` rodou o `setup.bat` com o disco do dono em cerca de 10 minutos. Em seguida, o `build_runtime.bat` compilou o `ps2EntryRunner` em cerca de 20 minutos, depois que o `4048aa2` passou a instalar os headers gerados. Nenhum passo fora dos dois batches foi necessário.
- As execuções em clones novos revelaram passos manuais de que o checkout instalado dependia. Os patches do runtime baixados com CRLF quebravam o `git apply`. A correção de tela `KOF_GS_DISPFIX` e os diagnósticos `DOD_IMAGE_TRACE` existiam só como edições locais; agora são o `ps2recomp-fixer-gs-display-and-trace.patch`. Os headers de declarações gerados tinham sido copiados à mão para `ps2xRuntime/include`. O Ghidra headless dependia de um `launch.properties` editado à mão para escolher o JDK 25 e uma pasta de configurações privada. O setup agora cobre os três primeiros; o quarto só afeta o `export_symbols`, que o setup não roda mais.
- Com os cinco patches, todas as fontes do Fixer alteradas coincidem com a árvore instalada, ignorando as quebras de linha.
- Um export headless novo do Ghidra a partir do mesmo disco não reproduz o mapa de símbolos instalado. Faltam 37 entradas, entre elas `0x1FB188`, sobram 66 e 91 diferem. Por isso o setup usa o mapa versionado.
- Na primeira tentativa, o runner do clone novo ficava preso na tela de boot (zero chamadas SIF RPC e 4 leituras de CD) por causa de duas entradas ausentes no perfil que a árvore instalada só tinha por reparos manuais e pelo comportamento de um gerador anterior:
  1. `0x00114290` (`sceCdLayerSearchFile`, chamada por `sceCdSearchFile` em `0x00114590`) estava em `entry_points` em vez de ligada a `sceCdSearchFile` em `stubs`, fazendo a rotina do guest girar em `0x114328..0x1143b4` esperando o servidor IOP `0x80000597`.
  2. `0x001FC9D8` (uma função folha de atraso de 96 bytes dentro do intervalo `0x001E8928..0x001FD258` de `FUN_001e8928`, carregada em `0x1fcef4` e chamada via `JALR` em `0x1f6200`) não estava em `symbols.csv`; a geração antiga expunha cada instrução de `FUN_001e8928` por conter `JALR`, enquanto o `c5a7148` exige `"entry_001fc9d8@0x001FC9D8"` em `entry_points`.
- Com as duas entradas em `tools/setup/templates/recomp_fixer.toml.in`, o `setup.bat` regerou 25.309 funções (`Unhandled instructions: 0`, 237 stubs) e o `build_runtime.bat` linkou o `ps2EntryRunner.exe` sem erros. O runner recompilado passou no replay curto de 1.000 campos (75 chamadas SIF RPC, 13 leituras de CD) e na gravação de 12.365 quadros da issue #11 (75 chamadas SIF RPC, 64 leituras de CD, zero alvos de desvio ausentes, zero erros de `vfprintf`/`vsprintf`), chegando à tela inicial, ao menu principal, à seleção de personagens e ordem e à luta da Stage 01.

## Reconstrução limpa a partir de um checkout configurado (manual, 26/11/2026)

Este era o procedimento manual antes do `setup.bat`. Ele compila numa pasta separada a partir de entradas já configuradas.

A [issue #4](https://github.com/Tel-BR/kof-xi-recomp/issues/4) cobre o build GPU para Windows x64. Instale o Visual Studio 2022 Build Tools com a carga de trabalho de C++, CMake 3.24+ e Python 3. Use o PS2Recomp-Fixer na revisão `c5a71482dd99f1351bd1ac9d9549098645ddf12c`, com os patches, as dependências baixadas, as fontes geradas e a tabela de registro do runner já preparadas em `private/`. O `game.ini` local precisa de `renderer = pcsx2`, `vu1 = microvu` e caminhos absolutos para o ELF e a imagem de disco do usuário. Tenha as duas gravações locais de replay em `private/tools/pcsx2/` para a validação. A ordem dos patches e os requisitos do perfil estão no [registro do marco do runtime GPU](agents/gpu-runtime-milestone.md).

Execute os [blocos PowerShell acima](#clean-build-from-a-configured-checkout-manual-2026-11-26) na raiz do repositório em um PowerShell de desenvolvedor do Visual Studio. Eles compilam o microVU, a DLL do Graphics Synthesizer e o runner em um diretório novo, e preparam o executável para rodar com as DLLs e os recursos correspondentes. Se o ZIP do FFmpeg ou o `game.ini` estiverem em outros locais, ajuste `$ffmpeg` e o caminho de origem de `game.ini` nos comandos.

O replay curto deve sair com código zero e registrar `renderer: PCSX2 GS` e `reached VSync 1000`. Use o `--exe` do build novo com o Cenário de referência local completo para conferir a tela inicial e os menus. O replay completo termina no VSync 11.782 e salva as capturas em `private/`. No mesmo terminal, confira `8664 machine (x64)` e `20B magic # (PE32+)` com `dumpbin /headers`.

O build usa as fontes geradas já instaladas no checkout do Fixer. O último bloco PowerShell valida a tabela de símbolos existente e executa o recompilador com uma cópia de `private/fixer-port/recomp_fixer.toml` em uma pasta nova. Use o mesmo CSV indicado no campo `ghidra_output` do perfil local. A geração precisa sair com código zero e registrar `Unhandled instructions: 0` em `generation-check/stdout.log`.

### Validação da issue #4 em 26/11/2026

- O CMake 3.31.12 e o MSVC 19.44 compilaram a biblioteca microVU, a DLL do GS, o runner e o recompilador em `private/tools/PS2Recomp-Fixer/build-issue4-clean`. O runner corrigido passou na checagem de cabeçalho PE32+ x64. O log do build é `native-release.log`.
- O primeiro build herdou `PS2X_ENABLE_AGRESSIVE_LOGS=ON` do padrão do Fixer e registrou cada transferência SIF durante o replay. Fixar `OFF` reproduz a configuração GPU instalada. No campo 900 do replay completo, a taxa medida passou de 11,8 para cerca de 60 campos por segundo após a correção do build.
- O runner e a DLL do GS em `replay-check/runner` tiveram os hashes conferidos contra os artefatos recém-compilados. O replay curto usou PCSX2 GS com DirectX 11 e terminou no VSync 1.000. As capturas do replay completo confirmaram a tela inicial e o menu principal, e o runner saiu com código 0 no VSync 11.782. O log completo ainda contém diagnósticos de `vfprintf` do guest.
- A tabela de símbolos passou com 25.243 registros. O recompilador recém-compilado processou 25.243 funções em uma pasta vazia, com zero instruções não tratadas, zero falhas de decodificação e 135 avisos. As fontes e a tabela de registro recém-geradas diferem das entradas configuradas usadas na linkedição do runner novo. O relatório está em `generation-check/stdout.log`. Os 52 testes Python do repositório passaram com as entradas de teste existentes.

### Validação da issue #11 em 26/11/2026

- O `ticket19.p2m2` gravado pelo dono deixou de ser a gravação de verificação do build atual. Ele e a cópia curta continuam em `private/tools/pcsx2/`, com cópias arquivadas, somas SHA-256 e os últimos logs do build atual em `private/replays/retired-2026-11-26/`. Não apague esses arquivos sem uma decisão separada.
- Um novo Cenário de referência, `issue11_2026-11-26.p2m2`, foi gravado a partir do boot no Emulador de referência (PCSX2 v2.8.2) sem trapaças: 12.365 quadros do boot até a primeira luta, passando por ARCADE PLAY, seleção de personagens e ordem. As trapaças do jogo usadas no ticket 14 foram desligadas para a gravação e religadas depois.
- O runner GPU instalado chegou ao VSync 12.365 com a gravação nova e registrou 4.811 linhas `vfprintf error`. Quase todas vinham do texto com o número da fase no HUD da luta, que o jogo monta com o próprio `vsprintf` em `0x122DD0`. Essa função formata por um FILE de string na pilha do guest, e o stub de `vfprintf` do PC em `0x121580` o rejeita. O texto faltava no HUD da luta nativa, enquanto o Emulador de referência o mostrava.
- `python -m tools.runtime.bind_host_stub <pasta do runner> 0x122dd0 vsprintf` liga essa função ao handler `vsprintf` que já existe no PC. O perfil privado lista `vsprintf@0x00122DD0` entre os stubs, para que uma nova geração produza a mesma ligação. Depois de um build incremental, a mesma gravação chegou ao VSync 12.365 sem erros de `vfprintf` ou `vsprintf`, e o texto da fase apareceu no HUD da luta nativa. O runner anterior foi guardado como `ps2EntryRunner.pre-issue11.exe`.
- A execução nativa e o Emulador de referência chegaram a lutas diferentes com a mesma gravação: outra fase e outro time adversário. As duas execuções nativas coincidiram entre si. Essa divergência está fora do escopo desta issue.
