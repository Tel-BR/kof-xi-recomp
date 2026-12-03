# Third-party notices

_PT-BR: Avisos de terceiros. Versão em português depois da versão em inglês._

KOF XI Recomp is distributed under the **GNU General Public License v3.0** (`LICENSE`). The GPU runtime it builds is made of GPL-3.0 code from the projects below, so the whole is a GPL-3.0 work, and each component keeps its own license file next to its source. This file lists what the runtime is built from, under which license, and at which revision. It is a record of where the code comes from, not legal advice.

Last reviewed: **2026-11-30** (issue #8), against the license files in the pinned PS2Recomp-Fixer tree and that tree's own `THIRD_PARTY.md`. Revisions are the ones the installed build uses; update this file when a pin moves (`tools/setup/manifest.py`).

## What the runtime is built from

| Component | What we use it for | Origin and revision | License |
| --- | --- | --- | --- |
| **PS2Recomp-Fixer** | The base of the runtime: runner, EE/IOP runtime, SPU2, tests. We keep it under `private/tools/` and apply our changes as the patches in `tools/runtime/patches/`; this repository holds only our patches against it, not the Fixer's tree. | [w1284603830/PS2Recomp-Fixer](https://github.com/w1284603830/PS2Recomp-Fixer) commit `c5a71482dd99f1351bd1ac9d9549098645ddf12c` (2026-11-12) | GPL-3.0 (`LICENSE` in the Fixer) |
| **PS2Recomp** | Static recompiler and runtime inside the Fixer, modified there | [ran-j/PS2Recomp](https://github.com/ran-j/PS2Recomp) commit `eb8688b2fd191129f103a39543002c005b33409c`, as the Fixer records it | GPL-3.0 (`third_party/src/PS2Recomp/LICENSE` in the Fixer) |
| **PCSX2** (hardware GS, DX11/DX12) | Draws the PS2 Graphics Synthesizer: the files the build uses are built into `pcsx2gs.dll`, with some Fixer changes marked `[DoD]` | [PCSX2/pcsx2](https://github.com/PCSX2/pcsx2) commit `2954ebe` (the GS files) | GPL-3.0-or-later (`pcsx2/COPYING.GPLv3` in the Fixer) |
| **kzvu** (PCSX2 microVU) | Runs the VU1 and VU0 microprograms; `vu1 = microvu` in `game.ini`. Built unmodified | [drakolordx7/KillzoneRecomp](https://github.com/drakolordx7/KillzoneRecomp) `ext/kzvu`, verified against PCSX2 commit `646df006a4` | GPL-3.0-or-later (`third_party/src/kzvu/LICENSE` in the Fixer) |
| **Urban Reign wrapper** (`dod_pcsx2_gs.cpp` and the `pcsx2-gs` layout) | Runtime side of the PCSX2 GS bridge and the C interface that builds PCSX2's GS into a DLL | Adapted by the Fixer from [thiagordsfx/urban-reign-recomp](https://github.com/thiagordsfx/urban-reign-recomp) `gs_pcsx2_backend.cpp` and its `thirdparty/pcsx2` layout | GPL-3.0, as the Fixer declares |
| **DirectX-Headers** | `include/` needed by PCSX2's DX12 code | [microsoft/DirectX-Headers](https://github.com/microsoft/DirectX-Headers) commit `461ef51` | MIT (`directx-headers/LICENSE` in the Fixer) |

Our own code (the launcher, `tools/` and the runtime patches) is GPL-3.0 as well, with the additional terms under section 7 stated in `NOTICE` (attribution and marking of modified versions). Those terms cover only our own material. A runtime patch is a derivative of the file it changes and keeps that file's license. Our documentation (Markdown under `docs/`, `GLOSSARY.md` and `README.md`) is CC BY-SA 4.0. See ADR-0009.

## Also built into the runtime or shipped next to it

These come from the Fixer's own list and are fetched by its `fetch_deps.ps1`; none is stored in this repository. Check them against the real release package before a release (`docs/agents/release-readiness-review.md`).

| Component | License |
| --- | --- |
| raylib 5.5, SDL 2.30.9 | Zlib |
| ELFIO, fmt, rabbitizer, toml11, nlohmann/json | MIT |
| libdwarf 2.2.0 | LGPL-2.1 |
| FFmpeg n7.1 (shared, prebuilt by System233/ffmpeg-msvc-prebuilt) | LGPL-2.1-or-later |
| IPU (MPEG) code from AC5-Recomp, via urban-reign-recomp | Apache-2.0 (GPL-3.0 compatible) |
| PCSX2 libraries used by the GS: fmt, imgui, cpuinfo, D3D12MA, xbyak, fast_float, WIL, xxhash | each library's own license, kept in its folder |

## No game content

This repository holds no PlayStation 2 game data: no executable, assets, textures, audio or video. The recompiler profile and the symbol map hold addresses and symbol names only. The user brings their own disc. PlayStation 2 is a trademark of Sony Interactive Entertainment; this project is not affiliated with Sony, SNK or the PCSX2 team.

---

# Avisos de terceiros (português)

O KOF XI Recomp é distribuído sob a **GNU General Public License v3.0** (`LICENSE`). O runtime GPU que ele monta é feito de código GPL-3.0 dos projetos abaixo, então o conjunto é uma obra GPL-3.0, e cada componente mantém o arquivo de licença dele ao lado do código. Este arquivo lista do que o runtime é feito, sob qual licença e em qual revisão. É um registro de onde o código vem, não aconselhamento jurídico.

Última revisão: **30/11/2026** (issue #8), contra os arquivos de licença da árvore fixada do PS2Recomp-Fixer e o `THIRD_PARTY.md` dela. As revisões são as do build instalado; atualize este arquivo quando um pino mudar (`tools/setup/manifest.py`).

## Do que o runtime é feito

| Componente | Para que usamos | Origem e revisão | Licença |
| --- | --- | --- | --- |
| **PS2Recomp-Fixer** | A base do runtime: runner, runtime do EE/IOP, SPU2, testes. Fica em `private/tools/` e recebe nossas mudanças como os patches de `tools/runtime/patches/`; este repositório guarda só os nossos patches contra ele, não a árvore do Fixer. | [w1284603830/PS2Recomp-Fixer](https://github.com/w1284603830/PS2Recomp-Fixer) commit `c5a71482dd99f1351bd1ac9d9549098645ddf12c` (12/11/2026) | GPL-3.0 (`LICENSE` do Fixer) |
| **PS2Recomp** | Recompilador estático e runtime dentro do Fixer, modificados lá | [ran-j/PS2Recomp](https://github.com/ran-j/PS2Recomp) commit `eb8688b2fd191129f103a39543002c005b33409c`, como o Fixer registra | GPL-3.0 (`third_party/src/PS2Recomp/LICENSE` no Fixer) |
| **PCSX2** (GS por hardware, DX11/DX12) | Desenha o Graphics Synthesizer do PS2: os arquivos que o build usa viram a `pcsx2gs.dll`, com algumas mudanças do Fixer marcadas `[DoD]` | [PCSX2/pcsx2](https://github.com/PCSX2/pcsx2) commit `2954ebe` (arquivos do GS) | GPL-3.0 ou posterior (`pcsx2/COPYING.GPLv3` no Fixer) |
| **kzvu** (microVU do PCSX2) | Executa os microprogramas da VU1 e da VU0; `vu1 = microvu` no `game.ini`. Usado sem modificação | [drakolordx7/KillzoneRecomp](https://github.com/drakolordx7/KillzoneRecomp) `ext/kzvu`, verificado com o commit `646df006a4` do PCSX2 | GPL-3.0 ou posterior (`third_party/src/kzvu/LICENSE` no Fixer) |
| **Wrapper do Urban Reign** (`dod_pcsx2_gs.cpp` e a organização `pcsx2-gs`) | Lado do runtime da ponte com o GS do PCSX2 e a interface em C que compila o GS do PCSX2 numa DLL | Adaptado pelo Fixer do [thiagordsfx/urban-reign-recomp](https://github.com/thiagordsfx/urban-reign-recomp) `gs_pcsx2_backend.cpp` e da organização `thirdparty/pcsx2` dele | GPL-3.0, como o Fixer declara |
| **DirectX-Headers** | `include/` exigido pelo código DX12 do PCSX2 | [microsoft/DirectX-Headers](https://github.com/microsoft/DirectX-Headers) commit `461ef51` | MIT (`directx-headers/LICENSE` no Fixer) |

O nosso código (o launcher, `tools/` e os patches do runtime) também é GPL-3.0, com os termos adicionais pela seção 7 escritos no `NOTICE` (atribuição e identificação de versões modificadas). Esses termos cobrem só o nosso material. Um patch do runtime é derivado do arquivo que altera e mantém a licença desse arquivo. A nossa documentação (Markdown em `docs/`, `GLOSSARY.md` e `README.md`) é CC BY-SA 4.0. Veja a ADR-0009.

## Também dentro do runtime ou junto dele

Vêm da lista do próprio Fixer e são baixados pelo `fetch_deps.ps1` dele; nenhum está guardado neste repositório. Confira com o pacote real de lançamento antes de publicar (`docs/agents/release-readiness-review.md`).

| Componente | Licença |
| --- | --- |
| raylib 5.5, SDL 2.30.9 | Zlib |
| ELFIO, fmt, rabbitizer, toml11, nlohmann/json | MIT |
| libdwarf 2.2.0 | LGPL-2.1 |
| FFmpeg n7.1 (compartilhado, pré-compilado por System233/ffmpeg-msvc-prebuilt) | LGPL-2.1 ou posterior |
| Código de IPU (MPEG) do AC5-Recomp, via urban-reign-recomp | Apache-2.0 (compatível com GPL-3.0) |
| Bibliotecas do PCSX2 usadas pelo GS: fmt, imgui, cpuinfo, D3D12MA, xbyak, fast_float, WIL, xxhash | licença de cada biblioteca, mantida na pasta dela |

## Sem conteúdo de jogo

Este repositório não guarda dados de jogo do PlayStation 2: nenhum executável, asset, textura, áudio ou vídeo. O perfil do recompilador e o mapa de símbolos têm só endereços e nomes de símbolos. O usuário traz o próprio disco. PlayStation 2 é marca da Sony Interactive Entertainment; este projeto não tem ligação com a Sony, a SNK ou a equipe do PCSX2.
