# Native launcher (keyboard slice, issue #22)

A small window where the player sets the Player 1 keyboard, saves it and starts the game. It follows ADR-0007, with the amendment of 2026-11-30: for now it is a Python/tkinter script, so edits need no rebuild; the standalone `.exe` comes after the owner approves it.

Run from the repo root: `python -m tools.launcher` or `run_launcher.bat`. Options: `--runtime-dir <folder>` (folder with `ps2EntryRunner.exe` and its `game.ini`), `--keep-open` (stay open after starting the game). Tests: `python -m unittest tests.test_launcher`.

## What it does

- Finds the runner: `--runtime-dir` if given, else the launcher's own folder (the layout of a packaged game), else the development layout under `private/tools/PS2Recomp-Fixer/build` (play build first, then diagnostic, like `tools/runtime/run_native.py`). No runner, or no `game.ini` beside it, shows a message pointing to `setup.bat`.
- Reads the `key_*` lines of the `game.ini` next to the runner (up to two GLFW key codes per button). A missing or unusable line falls back to the default and is shown with its line number.
- Refuses to save when a button has no key, a key is used by two buttons, or a code is not a supported key; the message names the buttons.
- Saving rewrites only the `key_*` lines (a button repeated in the file is collapsed to one line). Other lines, comments and the line-ending style stay as they were; the previous file is kept as `game.ini.bak`.
- "Jogar" saves if needed, then starts the runner like `run_game.bat` (same working folder and environment). If the runner exits within 2.5 seconds, the launcher stays open and shows the exit code. It closes after a successful start unless `--keep-open`.

## Not done here

- Joystick and Player 2: the runner reads only Player 1 keyboard keys from `game.ini` today (issue #10).
- With NumLock off, Windows reports the numpad as arrow/Home/End keys, so numpad keys are meant to be picked with NumLock on.
- Command-line overrides (ADR-0007, point 3) and the other launcher options (issues #23 to #28).
- Not yet observed in play: keys are written in the format the runner already reads, and the logic is tested against the shipped template, but nobody has started the game with a key changed here. That check needs `runtime.lock`.

Files: `ini.py` (lossless game.ini), `controls.py` (buttons, keys, validation, key translation), `runtime.py` (find, save, start), `state.py` (what the window does), `app.py` (the window).

---

# Launcher nativo (fatia do teclado, issue #22)

Uma janela pequena onde o jogador define o teclado do Jogador 1, salva e inicia o jogo. Segue a ADR-0007, com a emenda de 30/11/2026: por enquanto é um script Python/tkinter, então editar não exige recompilar; o `.exe` independente vem depois da aprovação do dono.

Rode na raiz do repositório: `python -m tools.launcher` ou `run_launcher.bat`. Opções: `--runtime-dir <pasta>` (pasta com `ps2EntryRunner.exe` e o `game.ini`), `--keep-open` (continua aberto depois de iniciar o jogo). Testes: `python -m unittest tests.test_launcher`.

## O que faz

- Procura o runner: `--runtime-dir` se informado, senão a própria pasta (estrutura do jogo empacotado), senão a estrutura de desenvolvimento em `private/tools/PS2Recomp-Fixer/build` (build "play" primeiro, depois o de diagnóstico, como `tools/runtime/run_native.py`). Sem runner, ou sem `game.ini` ao lado dele, mostra uma mensagem apontando para o `setup.bat`.
- Lê as linhas `key_*` do `game.ini` ao lado do runner (até dois códigos de tecla GLFW por botão). Linha ausente ou inválida volta ao padrão e aparece com o número da linha.
- Recusa salvar quando um botão fica sem tecla, uma tecla serve a dois botões ou um código não é de tecla suportada; a mensagem cita os botões.
- Salvar reescreve só as linhas `key_*` (um botão repetido no arquivo vira uma linha só). As demais linhas, os comentários e o estilo de quebra de linha ficam como estavam; o arquivo anterior fica em `game.ini.bak`.
- "Jogar" salva se preciso e inicia o runner como o `run_game.bat` (mesma pasta de trabalho e ambiente). Se o runner encerrar em até 2,5 s, o launcher continua aberto e mostra o código de saída. Fecha depois de iniciar com sucesso, a menos que use `--keep-open`.

## Fora desta entrega

- Joystick e Jogador 2: hoje o runner lê do `game.ini` só as teclas do Jogador 1 (issue #10).
- Com o NumLock desligado, o Windows reporta o teclado numérico como setas/Home/End; escolha as teclas do numérico com o NumLock ligado.
- Sobreposição por linha de comando (ADR-0007, ponto 3) e as demais opções do launcher (issues #23 a #28).
- Ainda não observado em jogo: as teclas são gravadas no formato que o runner já lê e a lógica é testada contra o template oficial, mas ninguém iniciou o jogo com uma tecla alterada aqui. Essa conferência exige o `runtime.lock`.
