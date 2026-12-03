# KOF XI Recomp

Static recompilation of The King of Fighters XI (PS2, US release SLUS-21687 v1.00) into a native Windows PC port, with rollback netcode as the long-term goal.

_Recompilação estática de The King of Fighters XI (PS2, versão americana SLUS-21687 v1.00) para um port nativo de PC Windows, com rollback netcode como meta de longo prazo. A versão em português vem depois da inglesa._

## You need your own disc

This repository contains nothing from the game. To build and play, you supply your own disc image of the US release. Setup, build and run instructions are in [docs/runtime.md](docs/runtime.md). Project status, issues and what can start now are in `ROADMAP.html`. Decisions are recorded in [docs/adr/](docs/adr/).

## License

- **Code:** GNU GPL version 3 ([LICENSE](LICENSE)), with additional terms under section 7 that require keeping the attribution below and marking modified versions ([NOTICE](NOTICE)).
- **Documentation** (Markdown under `docs/`, `GLOSSARY.md` and this README): [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- **Third-party components** keep their own licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Why: [ADR-0009](docs/adr/0009-licensing-and-attribution.md).

If you redistribute this project or a work based on it, keep this credit in its About or Credits screen, or in its README:

> Based on KOF XI Recomp by Tel Santana Leite and contributors
> https://github.com/Tel-BR/kof-xi-recomp

Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors.

## Credits

**Code this port is built on** (details and revisions in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)):

- [PS2Recomp](https://github.com/ran-j/PS2Recomp) by ran-j, and [PS2Recomp-Fixer](https://github.com/w1284603830/PS2Recomp-Fixer) by w1284603830
- [PCSX2](https://github.com/PCSX2/pcsx2) (hardware GS renderer and microVU), via [KillzoneRecomp](https://github.com/drakolordx7/KillzoneRecomp) (kzvu) and [urban-reign-recomp](https://github.com/thiagordsfx/urban-reign-recomp)

**Research this project learns from** (facts only; no code is copied):

- [KOFXI Mad Gear Edition](https://github.com/ATG213/KOFXI-Mad-Gear-Edition) by ATG, with Atomiswave research by Tortita (ez2torta)
- [kofxi-international](https://github.com/vans1belmont/kofxi-international) by Vans
- [kof-combo-hitboxes](https://github.com/odabugs/kof-combo-hitboxes) by odabugs
- [Flycast](https://github.com/flyinghead/flycast) and [Flycast Dojo](https://github.com/blueminder/flycast-dojo)

Not affiliated with or endorsed by SNK. THE KING OF FIGHTERS and KOF are trademarks of their owner.

---

## Português

### Você precisa do seu próprio disco

Este repositório não contém nada do jogo. Para compilar e jogar, você fornece a sua própria imagem de disco da versão americana. As instruções de instalação, build e execução estão em [docs/runtime.md](docs/runtime.md). O estado do projeto, as issues e o que pode começar agora estão no `ROADMAP.html`. As decisões ficam em [docs/adr/](docs/adr/).

### Licença

- **Código:** GNU GPL versão 3 ([LICENSE](LICENSE)), com termos adicionais pela seção 7 que exigem manter a atribuição abaixo e identificar versões modificadas ([NOTICE](NOTICE)).
- **Documentação** (Markdown em `docs/`, `GLOSSARY.md` e este README): [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.pt-br).
- **Componentes de terceiros** mantêm as próprias licenças: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Motivo: [ADR-0009](docs/adr/0009-licensing-and-attribution.md).

Se você redistribuir este projeto ou uma obra baseada nele, mantenha este crédito na tela Sobre ou Créditos, ou no README:

> Based on KOF XI Recomp by Tel Santana Leite and contributors
> https://github.com/Tel-BR/kof-xi-recomp

Copyright (C) 2026 Tel Santana Leite e colaboradores do KOF XI Recomp.

### Créditos

**Código sobre o qual o port é construído** (detalhes e revisões em [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)): PS2Recomp (ran-j), PS2Recomp-Fixer (w1284603830), PCSX2 (GS por hardware e microVU), via KillzoneRecomp (kzvu) e urban-reign-recomp. Os links estão na seção em inglês.

**Pesquisa de onde o projeto aprende** (só fatos; nenhum código é copiado): KOFXI Mad Gear Edition, de ATG, com pesquisa de Atomiswave de Tortita (ez2torta); kofxi-international, de Vans; kof-combo-hitboxes, de odabugs; Flycast e Flycast Dojo.

Sem afiliação ou endosso da SNK. THE KING OF FIGHTERS e KOF são marcas do respectivo titular.
