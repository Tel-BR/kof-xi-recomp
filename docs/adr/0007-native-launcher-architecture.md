# Native Launcher Architecture and Settings Conveyance

**Status: accepted, 2026-11-30.** The native port requires a dedicated launcher to configure display resolution, controls (keyboard and joystick), startup presentation, autosave behavior, and cheats before launching the game.

The launcher is designed with the following decisions:

1. **Shape and Technology**: A standalone, lightweight C++ executable (`Win32` / `SDL2` + `ImGui`), producing an independent binary (~2–5 MB) without external runtime dependencies (such as Python or webview runtimes). It will replace `run_game.bat` as the primary player entry point once mature. Because it is a separate application that only launches the runner process, it lives in the `launcher` track and can be developed without taking `runtime.lock`.
2. **Settings Storage**: The unified `game.ini` configuration file, located adjacent to the executable, serves as the single source of truth for all player preferences and runtime settings. The launcher reads and updates this file directly.
3. **Option Conveyance**: Hybrid declarative file persistence with CLI flag overrides. The launcher writes options to `game.ini` and spawns the runtime (`ps2EntryRunner.exe`). Automated tests, regression oracles, and developer scripts can supply CLI flags to override specific settings without modifying the player's saved `game.ini`.
4. **Process Lifecycle**: When the player clicks "Start Game", the launcher spawns the game process and exits automatically by default, freeing system resources and passing focus directly to the game window. A configuration option allows keeping the launcher open for debugging.
5. **Input Architecture and Rollback Determinism**: Controls are mapped using `SDL_GameController` (with community `gamecontrollerdb.txt` mappings and custom remapping UI) with fallback to raw `SDL_Joystick`. In the runtime, all inputs sample once per frame into a canonical 16-bit digital input bitmask per player, matching the rollback netplay input seam required by ADR 0002 and issue #10.
6. **Autosave Notice Bypass and Error Handling**: The option to skip the memory-card notice is enabled by default. The visual notice screen is suppressed only when the save check loads successfully; if a save is missing, unformatted, or corrupted, the skip aborts and displays the original PS2 notice/prompt so errors and save progression are never silently hidden.
7. **Widescreen Presentation**: The launcher provides four display presentations: soft gradient margins (default), plain black margins, local gallery art (extracted locally from the user's own disc without distributing game assets), and an explicit 16:9 stretch mode with an in-launcher warning about aspect ratio distortion.
8. **Color Edit Customization Scope**: External customization research for Milestone 3 is strictly scoped to the PS2 Release's native Color Edit palette data (palette structure, memory/save persistence, and rollback netplay compatibility). Arbitrary sprite and 3D texture replacements are out of scope.

---

## Arquitetura do Launcher Nativo e Transporte de Configurações

**Situação: aceita em 30/11/2026.** O port nativo requer um launcher dedicado para configurar resolução de vídeo, controles (teclado e joystick), apresentação inicial, comportamento de salvamento automático e trapaças antes de iniciar o jogo.

O launcher é concebido com as seguintes decisões:

1. **Forma e Tecnologia**: Um executável C++ leve e autocontido (`Win32` / `SDL2` + `ImGui`), gerando um binário independente (~2–5 MB) sem dependências externas de runtime (como interpretadores Python ou runtimes de webview). Ele substituirá o `run_game.bat` como ponto de entrada principal do jogador quando estiver maduro. Por ser uma aplicação separada que apenas dispara o processo do jogo, pertence à trilha `launcher` e pode ser desenvolvido sem competir pelo `runtime.lock`.
2. **Armazenamento de Configurações**: O arquivo unificado `game.ini`, localizado ao lado do executável, funciona como a fonte única da verdade para todas as preferências do jogador e parâmetros do runtime. O launcher lê e atualiza esse arquivo diretamente.
3. **Transporte de Opções**: Abordagem híbrida combinando persistência declarativa no `game.ini` com sobreposição via argumentos de linha de comando (CLI flags). O launcher grava as opções no `game.ini` e dispara o runtime (`ps2EntryRunner.exe`). Testes automatizados, oráculos de regressão e scripts de desenvolvimento podem passar flags de linha de comando para sobrepor opções pontuais sem alterar o `game.ini` gravado do jogador.
4. **Ciclo de Vida do Processo**: Ao clicar em "Iniciar Jogo", o launcher dispara o processo do executável do jogo e fecha-se automaticamente por padrão, liberando recursos do sistema e transferindo o foco diretamente para a janela do jogo. Uma opção de configuração permite mantê-lo aberto para depuração.
5. **Arquitetura de Controles e Determinismo no Rollback**: Os controles são mapeados usando `SDL_GameController` (com banco `gamecontrollerdb.txt` e interface de remapeamento visual no launcher) e fallback para `SDL_Joystick` genérico. No runtime, todas as entradas físicas são amostradas uma vez por quadro em uma máscara de bits digital canônica de 16 bits por jogador, alimentando diretamente o seam de entrada do rollback netplay exigido pela ADR 0002 e issue #10.
6. **Pulo da Notificação de Salvamento e Tratamento de Erros**: A opção de pular a notificação de Memory Card vem ativada por padrão. O aviso visual só é suprimido quando a checagem e o carregamento do save ocorrem com sucesso; em caso de save ausente, corrompido ou erro de leitura, o pulo é cancelado e a tela/prompt original do PS2 é reexibida, impedindo que falhas sejam ocultadas ou que dados sejam sobrescritos silenciosamente.
7. **Apresentação em Telas Widescreen**: O launcher oferece quatro modos de apresentação: margens com gradiente suave (padrão), barras pretas puras, arte da galeria local (extraída diretamente do disco do usuário sem distribuir assets no repositório) e esticar para 16:9 (com aviso visual no launcher sobre distorção da imagem 4:3 original).
8. **Escopo do Color Edit e Personalizações**: A investigação de personalizações externas para o Marco 3 fica estritamente delimitada aos dados de paleta nativos do Color Edit da versão de PS2 (estrutura de paleta, persistência em RAM/save e compatibilidade com rollback netplay). Substituição arbitrária de sprites ou texturas 3D permanece fora do escopo deste marco.

---

## Amendment, 2026-11-30 (owner decision)

While the launcher is being developed it runs as a Python/tkinter script (`python -m tools.launcher`, or `run_launcher.bat`), so every edit takes effect without a rebuild. The standalone `.exe` of point 1 is built only after the owner approves the launcher. The `game.ini` storage and the other points stand; the settings logic is written to be ported to C++ unchanged in behavior (`tests/test_launcher.py` is the specification to port).

## Emenda, 30/11/2026 (decisão do dono)

Enquanto o launcher está em desenvolvimento, ele roda como script Python/tkinter (`python -m tools.launcher`, ou `run_launcher.bat`), para que cada edição valha sem recompilar. O `.exe` independente do ponto 1 só é gerado depois que o dono aprovar o launcher. O armazenamento no `game.ini` e os demais pontos continuam valendo; a lógica de configurações foi escrita para ser portada para C++ sem mudar o comportamento (`tests/test_launcher.py` é a especificação a portar).

## Amendment, 2026-12-01 (owner decision)

The Python/tkinter launcher drew the disc on the CPU and ran it at 15-20 fps, and its startup bar never finished. The owner asked to reassess the technology. The C++ route of point 1 (SDL2 + OpenGL, ImGui for the settings screens) starts now, beginning with a disc prototype in `tools/launcher-native/` that the owner judges for smoothness and sharpness. The Python launcher stays the working one until the C++ one replaces it; `tests/test_launcher*.py` remain the specification of the settings behavior to port. A webview was considered and not chosen: point 1 excludes it and it would still need a native shell.

## Emenda, 01/12/2026 (decisão do dono)

O launcher Python/tkinter desenhava o disco na CPU e o rodava a 15-20 fps, e a barra de abertura nunca terminava. O dono pediu para reavaliar a tecnologia. O caminho C++ do ponto 1 (SDL2 + OpenGL, ImGui para as telas de configuração) começa agora, por um protótipo do disco em `tools/launcher-native/` que o dono avalia quanto à fluidez e à nitidez. O launcher Python continua sendo o que funciona até o C++ substituí-lo; `tests/test_launcher*.py` seguem como a especificação do comportamento das configurações a portar. Um webview foi considerado e não foi escolhido: o ponto 1 o exclui e ele ainda precisaria de uma casca nativa.

