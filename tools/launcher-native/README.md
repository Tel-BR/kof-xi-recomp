# Native launcher, disc prototype (issue #22)

A C++ window (SDL2 + OpenGL 3.3, one self-contained `.exe` of about 3 MB, no Python at run time) that draws the V2
launcher disc on the graphics card. It exists to judge the technology the owner questioned after the Python/tkinter
launcher ran the disc at 15-20 fps: here the card combines the layers (colour cycle, beads, diffraction sheen, etched
lines), tilts, spins and zooms the disc in perspective every frame, with mipmaps and 16x anisotropic filtering, so the
disc stays sharp at any size. On the development PC (RTX 3070, 144 Hz screen) it holds 144 fps with vsync and about
2000 fps without it, in Home, the settings position and the startup zoom.

It is a prototype of the disc only: no buttons, text, `game.ini`, ISO check or music yet. The motion numbers are ported
from `tools/launcher/ui/motion.py` and `disc.py`, so it moves like the Python launcher. The fake startup progress stands
in for the runner's log lines.

## Build and run (Windows)

```
python tools/launcher-native/bake_disc.py private/launcher-native-assets   # once: 7 PNG layers, 2048 px, about 4 MB
cmake -S tools/launcher-native -B private/launcher-native-build -G Ninja -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++
cmake --build private/launcher-native-build
tools\launcher-native\run_prototype.bat
```

The first configure downloads SDL2 and `stb_image` from GitHub (a few minutes). Keys: `B` start the fake startup, `Enter`
finish it, `O` move the disc to the settings position and back, `V` toggle vsync, `F11` fullscreen, `Esc` back or quit.
Drag the disc with the mouse. Measuring: `--bench` (scripted run that prints frame times per phase), `--novsync`,
`--shot file.bmp@seconds`, `--size 1920x1080`.

## Not done yet

Everything except the disc: the V2 screens (Home buttons, Options, Configure Controls, startup panel), the `game.ini`
logic (the Python tests are the specification), the ISO check, music, the menu-ready signal for the startup progress,
and the build of a release `.exe` with the layers inside it. The Python launcher stays the working one until then.

---

# Launcher nativo, protótipo do disco (issue #22)

Uma janela em C++ (SDL2 + OpenGL 3.3, um `.exe` independente de cerca de 3 MB, sem Python na execução) que desenha o
disco do launcher V2 na placa de vídeo. Ela existe para avaliar a tecnologia que o dono questionou depois que o launcher
Python/tkinter rodou o disco a 15-20 fps: aqui a placa combina as camadas (ciclo de cor, bolinhas, brilho de difração,
linhas gravadas), inclina, gira e dá zoom no disco em perspectiva a cada quadro, com mipmaps e filtro anisotrópico 16x,
então o disco continua nítido em qualquer tamanho. No PC de desenvolvimento (RTX 3070, tela de 144 Hz) ela mantém 144 fps
com vsync e cerca de 2000 fps sem ele, na Home, na posição das configurações e no zoom da abertura.

É um protótipo só do disco: ainda sem botões, texto, `game.ini`, conferência da ISO nem música. Os números de movimento
vêm de `tools/launcher/ui/motion.py` e `disc.py`, então ele se move como o launcher em Python. O progresso falso da
abertura faz as vezes das linhas de log do runner.

## Compilar e rodar (Windows)

Os comandos são os mesmos da seção em inglês. A primeira configuração baixa o SDL2 e o `stb_image` do GitHub (alguns
minutos). Teclas: `B` inicia a abertura de mentira, `Enter` a conclui, `O` leva o disco à posição das configurações e
de volta, `V` liga ou desliga o vsync, `F11` tela cheia, `Esc` volta ou sai. Arraste o disco com o mouse. Para medir:
`--bench` (execução roteirizada que imprime os tempos por fase), `--novsync`, `--shot arquivo.bmp@segundos`,
`--size 1920x1080`.

## Ainda não feito

Tudo que não é o disco: as telas V2 (botões da Home, Options, Configure Controls, painel da abertura), a lógica do
`game.ini` (os testes em Python são a especificação), a conferência da ISO, a música, o sinal de "menu no ar" para o
progresso da abertura e a geração do `.exe` final com as camadas embutidas. O launcher em Python continua sendo o que
funciona até lá.
