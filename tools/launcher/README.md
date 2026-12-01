# Native launcher (issue #22)

The English-language V2 launcher: the player checks a local game ISO, sets the Player 1 keyboard, saves it and starts the game with a startup screen that follows the runner's real output. It follows ADR-0007, with the amendment of 2026-11-30: for now it is a Python/tkinter script, so edits need no rebuild; the standalone `.exe` comes after the owner approves it, and a webview would need an ADR. The design is `opendesign/handoffs/kof-xi-launcher-v2/` (open `reference/v2.html` to compare).

Run from the repo root: `python -m tools.launcher` or `run_launcher.bat`. Options: `--runtime-dir <folder>` (folder with `ps2EntryRunner.exe` and its `game.ini`), `--keep-open` (stay open after the game is ready). It needs Python 3.9+ and Pillow (`python -m pip install pillow`); the window is tkinter.
Tests: `python -m unittest tests.test_launcher tests.test_launcher_state tests.test_launcher_iso tests.test_launcher_boot tests.test_launcher_music tests.test_launcher_motion tests.test_launcher_ui`.

## Screens

- **Home**: `PLAY OFFLINE`, `OPTIONS`, and `ONLINE` / `COLOR EDIT+` (visibly unavailable, with a "Coming soon" tip). Bottom right: the ISO check and the launcher-music switch. The disc behind it can be dragged (tilt and spin) and goes back to its idle motion on release.
- **Options**: the video choices and the game switches are shown as "Coming soon" (nothing reads them yet); `Configure controls` and `Show game logs` work. `Save` and `EXIT` are in the footer.
- **Configure Controls**: the keyboard for Player 1, two slots per button, around the controller diagram. Click a slot and press a key (Esc cancels; Backspace on a focused second slot clears it). `Restore defaults`, `Save`, `BACK`.
- **Starting the game**: the disc seats at the centre, spins faster and zooms as the progress grows; `CANCEL` stops the runner.
- Mouse, wheel (Options and Controls scroll), and keyboard (Tab, Shift+Tab, Enter or Space, Esc to go back) all work. Windows "animations off" turns the disc travel, spin and zoom off.

## What it does

- Finds the runner: `--runtime-dir` if given, else the launcher's own folder (the layout of a packaged game), else the development layout under `private/tools/PS2Recomp-Fixer/build` (play build first, then diagnostic, like `tools/runtime/run_native.py`). No runner, or no `game.ini` beside it, turns Play and Options off and says why on Home.
- Reads the `key_*` lines of the `game.ini` next to the runner (up to two GLFW key codes per button). A missing or unusable line falls back to the default and is shown with its line number.
- Refuses a key that is unknown or already used by another button while you pick it, and refuses to save when a button has no key; the message names the buttons.
- Saving rewrites only the `key_*` lines. Other lines, comments and the line-ending style stay as they were; the previous file is kept as `game.ini.bak`. `PLAY OFFLINE` saves pending valid changes first.
- **ISO check** (the indicator on Home opens a file picker): reads only the needed ranges on a worker thread (ISO 9660 structure, the `BOOT2` line of `SYSTEM.CNF` for `SLUS_216.87`, and the SHA-1 of that executable from `tools/setup/extract_iso.py`, ADR-0003). It is marked OK only after all of it passes. A result for an older selection is dropped. It checks the file you pick; it does not say whether the runner is installed.
- **Launcher music**: off by default; plays a quiet loop while on, pauses while the game starts and resumes on cancel. It plays the short loop made in `music.py` unless there is a 16-bit PCM WAV at `private/launcher-music/loop.wav` (not in git, so no song ships with the repo); convert other formats with `ffmpeg -i track.ogg -ac 2 -ar 44100 private/launcher-music/loop.wav`. It never touches the game's own audio.
- **Startup**: the runner starts with its output going to log files (like `run_game.bat`), so the game keeps logging after the launcher closes. The launcher reads those files and maps lines to a stage and percentage: raylib 8, `[vu1]` 15, `[pcsx2-gs] renderer` 21, `[display]` 25, `[gamepad]` 29, `[ps2xIOP] ... loaded IRX id=1..7` 34 to 58, `[cd] EE read` 72 up to 90. If the runner exits early the launcher stays on the screen and shows the exit code. `CANCEL`, or closing the window while the game is still starting, stops the runner and its child processes; a game that reached ready is never touched. `--keep-open` keeps the launcher after ready. `Show game logs` in Options shows the last lines of the most recent start. A refused Play (for example `game.ini` cannot be saved) shows its reason on Home.

## Open items (honest list)

- **There is no validated "main menu is up" line yet** (`MENU_READY` in `boot.py` is `None`). Progress holds at 90% and the launcher does not close by itself; `CANCEL` still stops the game. Finding the line needs cold and warm boot traces with `runtime.lock`.
- Joystick and Player 2: the runner reads only Player 1 keyboard keys from `game.ini` today (issue #10). With NumLock off, Windows reports the numpad as arrow/Home/End keys, so pick numpad keys with NumLock on.
- Video, window mode, memory-card and unlock-all options are shown but disabled; command-line overrides (ADR-0007, point 3) and the other options are issues #23 to #28.
- Not yet observed in play: a changed key reaching gameplay and surviving a restart (needs `runtime.lock`).
- Differences from the browser design, on purpose: the window has a minimum of 861 x 610 and uses only the desktop layouts (the stacked layouts below 861 px are not built); the disc is redrawn in Pillow from the numbers of `launcher-disc.svg` (the file is kept in `assets/` as the source), at a resolution that follows the speed of the computer; the rolling beads sit inside the disc, under the sheen, by the owner's request (the reference draws them over it); the background drift is still; Windows display scaling above 100% makes the window picture soft (the launcher is not DPI aware yet); text uses the system Arial Black, Arial and Segoe UI.

Files: `ini.py` (lossless game.ini), `controls.py` (buttons, keys, validation, key translation), `runtime.py` (find, save, start), `state.py` (what the window does), `iso_check.py`, `boot.py` (start and progress), `music.py`, `app.py` (the tkinter window), `ui/` (`layout`, `draw`, `screens`, `scene`, `disc`, `motion`, `svgmini`, `fonts`), `assets/` (the original vector files).

---

# Launcher nativo (issue #22)

O launcher V2 em inglês: o jogador confere uma imagem de disco local, define o teclado do Jogador 1, salva e inicia o jogo com uma tela de abertura que acompanha a saída real do runner. Segue a ADR-0007, com a emenda de 30/11/2026: por enquanto é um script Python/tkinter, então editar não exige recompilar; o `.exe` independente vem depois da aprovação do dono, e um webview exigiria uma ADR. O design está em `opendesign/handoffs/kof-xi-launcher-v2/` (abra `reference/v2.html` para comparar).

Rode na raiz do repositório: `python -m tools.launcher` ou `run_launcher.bat`. Opções: `--runtime-dir <pasta>` (pasta com `ps2EntryRunner.exe` e o `game.ini`), `--keep-open` (continua aberto depois que o jogo fica pronto). Precisa de Python 3.9+ e do Pillow (`python -m pip install pillow`); a janela é tkinter.
Testes: `python -m unittest tests.test_launcher tests.test_launcher_state tests.test_launcher_iso tests.test_launcher_boot tests.test_launcher_music tests.test_launcher_motion tests.test_launcher_ui`.

## Telas

- **Home**: `PLAY OFFLINE`, `OPTIONS`, e `ONLINE` / `COLOR EDIT+` (visivelmente indisponíveis, com a dica "Coming soon"). Embaixo à direita: a conferência da ISO e a chave da música do launcher. O disco ao fundo pode ser arrastado (inclina e gira) e volta ao movimento normal ao soltar.
- **Options**: as opções de vídeo e os interruptores do jogo aparecem como "Coming soon" (nada lê isso ainda); `Configure controls` e `Show game logs` funcionam. `Save` e `EXIT` ficam no rodapé.
- **Configure Controls**: o teclado do Jogador 1, dois espaços por botão, em volta do desenho do controle. Clique num espaço e aperte uma tecla (Esc cancela; Backspace num segundo espaço com foco o limpa). `Restore defaults`, `Save`, `BACK`.
- **Starting the game**: o disco se encaixa no centro, gira mais rápido e dá zoom conforme o progresso cresce; `CANCEL` para o runner.
- Mouse, roda (Options e Controls rolam) e teclado (Tab, Shift+Tab, Enter ou Espaço, Esc para voltar) funcionam. Com as animações do Windows desligadas, o disco não viaja, não gira e não dá zoom.

## O que faz

- Procura o runner: `--runtime-dir` se informado, senão a própria pasta (estrutura do jogo empacotado), senão a estrutura de desenvolvimento em `private/tools/PS2Recomp-Fixer/build` (build "play" primeiro, depois o de diagnóstico, como `tools/runtime/run_native.py`). Sem runner, ou sem `game.ini` ao lado dele, desliga Play e Options e explica o motivo na Home.
- Lê as linhas `key_*` do `game.ini` ao lado do runner (até dois códigos de tecla GLFW por botão). Linha ausente ou inválida volta ao padrão e aparece com o número da linha.
- Recusa na hora uma tecla desconhecida ou já usada por outro botão, e recusa salvar quando um botão fica sem tecla; a mensagem cita os botões.
- Salvar reescreve só as linhas `key_*`. As demais linhas, os comentários e o estilo de quebra de linha ficam como estavam; o arquivo anterior fica em `game.ini.bak`. `PLAY OFFLINE` salva antes as mudanças válidas pendentes.
- **Conferência da ISO** (o indicador da Home abre o seletor de arquivo): lê só os trechos necessários, em outra thread (estrutura ISO 9660, a linha `BOOT2` do `SYSTEM.CNF` para `SLUS_216.87` e o SHA-1 desse executável, de `tools/setup/extract_iso.py`, ADR-0003). Só aparece OK depois de tudo passar. O resultado de uma seleção antiga é descartado. Ela confere o arquivo escolhido; não diz se o runner está instalado.
- **Música do launcher**: desligada por padrão; toca um loop baixo enquanto está ligada, pausa enquanto o jogo inicia e volta se você cancelar. Toca o loop curto feito em `music.py`, a menos que exista um WAV PCM de 16 bits em `private/launcher-music/loop.wav` (fora do git, então nenhuma música vai junto com o repositório); converta outros formatos com `ffmpeg -i faixa.ogg -ac 2 -ar 44100 private/launcher-music/loop.wav`. Nunca mexe no áudio do próprio jogo.
- **Abertura**: o runner inicia com a saída indo para arquivos de log (como o `run_game.bat`), então o jogo continua registrando depois que o launcher fecha. O launcher lê esses arquivos e traduz as linhas em etapa e porcentagem: raylib 8, `[vu1]` 15, `[pcsx2-gs] renderer` 21, `[display]` 25, `[gamepad]` 29, `[ps2xIOP] ... loaded IRX id=1..7` de 34 a 58, `[cd] EE read` de 72 até 90. Se o runner encerrar cedo, o launcher fica na tela e mostra o código de saída. `CANCEL`, ou fechar a janela enquanto o jogo ainda está abrindo, para o runner e os processos filhos; um jogo que chegou ao estado pronto nunca é tocado. `--keep-open` mantém o launcher depois de pronto. `Show game logs` em Options mostra as últimas linhas da abertura mais recente. Um Play recusado (por exemplo, o `game.ini` não pôde ser salvo) mostra o motivo na Home.

## Pendências (lista honesta)

- **Ainda não há uma linha validada de "menu principal no ar"** (`MENU_READY` em `boot.py` é `None`). O progresso fica em 90% e o launcher não fecha sozinho; `CANCEL` ainda encerra o jogo. Achar a linha exige registros de boot a frio e a quente com o `runtime.lock`.
- Joystick e Jogador 2: hoje o runner lê do `game.ini` só as teclas do Jogador 1 (issue #10). Com o NumLock desligado, o Windows reporta o teclado numérico como setas/Home/End; escolha as teclas do numérico com o NumLock ligado.
- Vídeo, modo de janela, cartão de memória e liberar personagens aparecem desligados; sobreposição por linha de comando (ADR-0007, ponto 3) e as demais opções são as issues #23 a #28.
- Ainda não observado em jogo: uma tecla alterada chegando à partida e sobrevivendo a um reinício (exige o `runtime.lock`).
- Diferenças do design no navegador, de propósito: a janela tem mínimo de 861 x 610 e usa só os layouts de desktop (os layouts empilhados abaixo de 861 px não foram feitos); o disco é redesenhado no Pillow a partir dos números do `launcher-disc.svg` (o arquivo fica em `assets/` como fonte), numa resolução que acompanha a velocidade do computador; as bolinhas que rolam ficam dentro do disco, sob o brilho, a pedido do dono (a referência as desenha por cima); o movimento do fundo é parado; escala de tela do Windows acima de 100% deixa a imagem da janela macia (o launcher ainda não é DPI aware); o texto usa o Arial Black, Arial e Segoe UI do sistema.

Arquivos: `ini.py` (game.ini sem perdas), `controls.py` (botões, teclas, validação, tradução de teclas), `runtime.py` (achar, salvar, iniciar), `state.py` (o que a janela faz), `iso_check.py`, `boot.py` (início e progresso), `music.py`, `app.py` (a janela tkinter), `ui/` (`layout`, `draw`, `screens`, `scene`, `disc`, `motion`, `svgmini`, `fonts`), `assets/` (os arquivos vetoriais originais).
