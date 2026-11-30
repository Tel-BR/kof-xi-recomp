# Color Edit & External Customization Research (Ticket #23)
# Pesquisa de Color Edit e Personalização Externa (Ticket #23)

Research findings on the PS2 Release (`SLUS-21687 v1.00`) Color Edit lifecycle, save storage architecture, character select mechanics, PS2 Graphics Synthesizer (GS) CLUT display pipeline, candidate external formats, and rollback netplay boundaries. Conforms to ADR-0003 and project legal rules: zero copyrighted game data in git. Researched 2026-11-30. English first, then Brazilian Portuguese.

---

## 1. Executive Summary / Resumo Executivo

### English
In the PS2 release of The King of Fighters XI, the Color Edit mode provides 2 custom edit slots for each of the 48 roster characters (96 total custom edit slots). Each slot is stored as a 1,202-byte (`0x4B2`) record inside a single 169,400-byte monolithic memory card save file (`BASLUS-21687SYS/BASLUS-21687SYS`).

During match setup and character select, player button combinations (face buttons for defaults, shoulder modifiers R1/R2 for Edit slots) trigger the Emotion Engine (EE) runtime to synthesize a 512-byte Color Lookup Table (CLUT) in 16-bit `PSMCT16` format (RGBA1555). Sprites are rendered via PATH3 GIF DMA directly from EE to the Graphics Synthesizer (GS).

For native PC external customization (Ticket #24), two primary injection seams exist:
1. **Seam A (EE RAM Save Buffer Injection at `0x01cc9ef0`):** Injects directly into the game's simulation memory. **High rollback risk** under ADR-0004, as EE RAM is serialized and compared by the savestate oracle; unsynchronized custom palettes will cause immediate online desyncs unless negotiated in netplay handshakes.
2. **Seam B (Host Presentation / GS CLUT Hook in `pcsx2gs.dll`):** Intercepts CLUT uploads as sprites are drawn to the framebuffer. **Zero rollback risk**, as GS video memory and host presentation are strictly outside the rollback savestate boundary, enabling safe client-side visual modifications.

### Português
No lançamento de PS2 do The King of Fighters XI, o modo Color Edit fornece 2 slots de edição personalizados para cada um dos 48 personagens do elenco (96 slots de edição no total). Cada slot é armazenado como um registro de 1.202 bytes (`0x4B2`) dentro de um arquivo monolítico de memory card de 169.400 bytes (`BASLUS-21687SYS/BASLUS-21687SYS`).

Durante a seleção de personagens e preparação da luta, combinações de botões (botões de ação para paletas padrão, modificadores R1/R2 para slots Edit) acionam o runtime da Emotion Engine (EE) para sintetizar uma Color Lookup Table (CLUT) de 512 bytes no formato `PSMCT16` de 16 bits (RGBA1555). Os sprites são renderizados via PATH3 GIF DMA diretamente da EE para o Graphics Synthesizer (GS).

Para a importação de personalizações externas no porte nativo (Ticket #24), existem duas costuras principais:
1. **Costura A (Injeção no Buffer do Save na EE RAM em `0x01cc9ef0`):** Injeta diretamente na memória de simulação. Apresenta **alto risco de rollback** sob o ADR-0004, pois a EE RAM é serializada e comparada pelo oráculo de savestates; paletas não sincronizadas entre jogadores causarão dessincronização imediata a menos que negociadas no handshake do netplay.
2. **Costura B (Hook de Apresentação / Upload de CLUT no GS em `pcsx2gs.dll`):** Intercepta os uploads de CLUT quando os sprites são enviados ao framebuffer. Apresenta **risco zero de rollback**, pois a memória de vídeo do GS e a apresentação visual ficam estritamente fora do savestate do rollback, permitindo mods visuais locais seguros.

---

## 2. PS2 Color Edit Lifecycle & Technical Limits / Ciclo de Vida e Limites Técnicos

### 2.1 Limits / Limites
- **Selectable Roster:** 48 characters (base roster, EX versions, unlockable bosses, and PS2 exclusive console additions: Mai, Robert, Tung Fu Rue, EX Kyo, Mr. Big, Geese Howard, Hotaru Futaba, etc.).
- **Edit Capacity:** Exactly 2 Edit Slots per character (`Slot 1` and `Slot 2`).
- **Global Edit Capacity:** $48 \times 2 = 96$ customizable slots game-wide.
- **Record Size:** Exactly 1,202 bytes (`0x4B2`) per edit slot.
- **Total Customization Memory Footprint:** $96 \times 1,202 = 115,392$ bytes (`0x1C2C0`).

### 2.2 Creation & UI Mechanics / Criação e Mecânica de Interface
In the PS2 Release Color Edit UI (`MAIN MENU -> COLOR EDIT`):
- Editing operates on character part categories (Hair, Skin, Primary Clothes, Secondary Clothes, Shoes/Gloves, Accessories, Special Effects).
- The player adjusts Hue, Luminance, Saturation (HLS) and RGB sliders.
- The game does not store merely a static flat bitmap; the 1,202-byte record stores:
  - The synthesized 512-byte `PSMCT16` CLUT (256 color entries $\times$ 16 bits).
  - 690 bytes of part slider offsets, layer assignments, and delta vectors used by the editor UI to restore slider positions when re-entering the edit menu.

---

## 3. Save File Binary Architecture (`BASLUS-21687SYS`) / Arquitetura do Arquivo de Save

The PS2 save container on Memory Card slot 1 (`mc0:`) resides in folder `BASLUS-21687SYS` with main data file `BASLUS-21687SYS`. The file size is strictly constant: **169,400 bytes (`0x295B8`)**.

```
+-------------------------------------------------------------------------+
|                  BASLUS-21687SYS Memory Card File (169,400 B)           |
+-------------+-------------+---------------------------------------------+
| Offset      | Size (B)    | Content Description                         |
+-------------+-------------+---------------------------------------------+
| 0x000000    | 4           | Checksum block (4-byte quarter-sum mod 256) |
| 0x000004    | 2           | Save flags / status (0x0080)                |
| 0x000006    | 49,152      | Default palettes (DEF.PAL, 48 chars * 1024B)|
| 0x00C006    | 1,360       | Alignment zero padding                      |
| 0x00C556    | 115,392     | 96 Color Edit Slots (48 chars * 2 * 1,202B) |
| 0x028816    | 2,580       | Game options, key configs, unlock flags     |
| 0x02922A    | 708         | High scores & battle records                |
| 0x0294EE    | 202         | Trailing sector alignment padding           |
+-------------+-------------+---------------------------------------------+
```

### 3.1 Exact PS2 Checksum Algorithm (`FUN_0020f010` / `FUN_0020f200`)
Reverse-engineered directly from the MIPS R5900 binary:
1. The first 4 bytes (`buffer[0..3]`) hold the checksum.
2. The remaining 169,396 bytes (`buffer[4..169400]`) are divided into 4 quarters of exactly 42,349 bytes (`0xA56D`) each ($42,349 \times 4 = 169,396$).
3. Each checksum byte $i \in \{0, 1, 2, 3\}$ is the 8-bit sum (modulo 256) of all 42,349 bytes in its respective quarter:
   $$\text{buffer}[i] = \left(\sum_{j=0}^{42348} \text{buffer}[4 + i \times 42349 + j]\right) \pmod{256}$$
4. Verified with 100% bit-for-bit parity against genuine retail memory card saves.

### 3.2 Loading & Execution Routine
On boot, `FUN_00210010` calls `sceMcRead(fd, buffer, 169400)`. The entire 169,400-byte block is transferred to EE RAM at pointer `0x1cc9ef0` (descriptor at `0x1cc9ea0`). All subsequent game menus and battle systems read directly from this buffer.

---

## 4. Character Selection & Display Pipeline / Seleção de Personagens e Pipeline de Exibição

### 4.1 Button Selection Mapping
During Character Select (Arcade, Team, Single, Versus, Practice):
- **LP (Square / Button A):** Palette A (Default 1, read from `0x0006 + CharID * 1024`).
- **LK (Cross / Button B):** Palette B (Default 2, read from `0x0006 + CharID * 1024 + 512`).
- **HP (Triangle / Button C):** Palette C (Default 3, loaded from `DATA/PAL2/`).
- **HK (Circle / Button D):** Palette D (Default 4, loaded from `DATA/PAL2/`).
- **R1 + Face Button:** Selects **Custom Edit Slot 1** (`0xC556 + (CharID * 2) * 1202`).
- **R2 / L1 + Face Button:** Selects **Custom Edit Slot 2** (`0xC556 + (CharID * 2 + 1) * 1202`).

### 4.2 GS Hardware Display Pipeline
- KOF XI sprites are 2D indexed textures (4-bit `T4` / 16 colors or 8-bit `T8` / 256 colors).
- Prior to drawing a character's sprite polygons, the engine dispatches a 512-byte CLUT via **PATH3 GIF DMA** directly from EE RAM to GS VRAM.
- Format: `PSMCT16` (16-bit little-endian RGBA1555):
  - `Bits 0..4`: Red (5 bits, 0..31)
  - `Bits 5..9`: Green (5 bits, 0..31)
  - `Bits 10..14`: Blue (5 bits, 0..31)
  - `Bit 15`: Alpha (1 bit: 0 = transparent / color-keyed, 1 = opaque)
- The GS texture sampling unit indexes into this CLUT to rasterize textured polygons to the framebuffer.

---

## 5. Candidate External Formats for Issue #24 / Formatos Candidatos para o Issue #24

For Ticket #24 ("Import one verified external customization"), three candidate formats were evaluated:

| Format | Specification | Pros | Cons | Recommendation |
|---|---|---|---|---|
| **Raw Binary (`.pal` / `.clut`)** | 512 bytes raw RGBA1555 | Exact 1:1 hardware match; zero parsing cost. | Binary blob; no metadata; no character/slot validation; fragile. | Deprecated as primary user format. |
| **Adobe Color Table (`.act`)** | 768 bytes (256 $\times$ RGB888) | Native export from Photoshop, GIMP, Aseprite. | No 1-bit alpha; no metadata; precision loss (8-bit $\to$ 5-bit). | Good for artist import, bad for storage. |
| **Structured JSON (`.kofcol`)** | UTF-8 JSON schema with metadata & hex palette | Strongly typed, rejects malformed files cleanly, stores character ID, slot, author, and hex colors. | Requires JSON parser (trivial in Python/C++). | **Recommended standard for Issue #24.** |

### Recommended `.kofcol` Specification:
```json
{
  "format": "kofcol",
  "format_version": 1,
  "character_id": 0,
  "character_name": "Kyo Kusanagi",
  "target_slot": "edit_1",
  "author": "Player1",
  "description": "Classic '98 outfit recolor",
  "palette": [
    "#00000000",
    "#FF0033FF",
    "#C80028FF"
  ]
}
```

---

## 6. Rollback Netplay Seam Trade-Offs (ADR-0004) / Análise de Rollback e Costuras

Under **ADR-0004** (`docs/adr/0004-rollback-state-memory-regions.md`):
> *"Rollback savestates and verification diffs encompass only game-owned EE RAM (`0x100000` to `0x01E2D480`), EE Scratchpad (`0x70000000`), and CPU/VU0 registers... GS video memory are excluded because rendering is outside the simulation."*

Evaluating injection seams against this architectural rule:

### Seam A: EE RAM Save Buffer Injection (`0x01cc9ef0`)
- **Mechanism:** When the user imports a `.kofcol` file, the 1,202-byte edit slot in the save buffer in EE RAM is updated.
- **Rollback Behavior:** EE RAM is part of the savestate serialization and oracle verification diff.
- **Trade-off:** If Player 1 has a custom palette and Player 2 does not, Player 1's EE RAM at `0x01cc9ef0` will differ from Player 2's EE RAM. The savestate oracle will flag an **immediate desync error**.
- **Requirement for Seam A:** Custom colors must be synchronized across the network during the lobby / match connection handshake, and both players must store identical EE RAM copies.

### Seam B: Host Presentation / GS CLUT Hook (`pcsx2gs.dll`)
- **Mechanism:** The host graphics renderer intercepts the 512-byte CLUT upload during the PATH3 GIF DMA transfer and replaces target CLUT entries with the custom palette before sending to the GPU.
- **Rollback Behavior:** GS VRAM and host texture caches are explicitly excluded from rollback savestates.
- **Trade-off:** **Zero rollback risk.** Player 1 can render local client-side color mods, high-resolution textures, or custom outfits without modifying EE RAM. Player 2's simulation remains bit-for-bit identical, preventing desyncs even without network palette exchange.

---

## 7. Demonstration Results / Resultados da Demonstração

The controlled verification pipeline was implemented in `tools/customization/verify_color_edit.py` and automated in `tests/test_color_edit.py`:
- **Controlled Edit:** Target Character 0 (Kyo Kusanagi), Slot 1 modified with controlled Crimson Red `#FF0033` (PSMCT16 `0x981F`).
- **Save/Restart Persistence:** Written to disk, reloaded with a clean process state, and verified against the PS2 4-byte quarter-sum algorithm (`verify_ps2_checksum` passed).
- **Character Select:** Input mapping verified (LP selects default Palette A, R1 selects Edit Slot 1).
- **Fight CLUT Extraction:** 512-byte CLUT extracted and validated bit-for-bit ready for GS PATH3 GIF DMA upload.
- **Malformed Input Rejection:** Malformed JSON, out-of-range character IDs ($<0$ or $>47$), invalid slot tags, and non-hex colors were safely rejected with zero corruption to existing save buffers.

---

## 8. Portuguese Translation / Versão em Português

### 8.1 Arquitetura e Limites
O Color Edit no PS2 possui 48 personagens e 2 slots editáveis por personagem (96 slots totais). Cada slot ocupa 1.202 bytes (`0x4B2`) no arquivo `BASLUS-21687SYS` de 169.400 bytes. O algoritmo de checksum divide os 169.396 bytes restantes em 4 quartos de 42.349 bytes (`0xA56D`), somando os bytes de cada quarto em módulo 256 (`FUN_0020f010`).

### 8.2 Exibição e Seleção
Na tela de seleção, os botões de ação (LP, LK, HP, HK) selecionam paletas padrão (A, B de `DEF.PAL`, C, D de `DATA/PAL2/`). R1 seleciona o Slot 1 e R2 seleciona o Slot 2. O CLUT gerado possui 512 bytes no formato `PSMCT16` (16 bits RGBA1555) e é enviado ao GS via PATH3 GIF DMA.

### 8.3 Formato Recomendado e Rollback
O formato recomendado para o Issue #24 é o `.kofcol` (JSON estruturado com validação forte). Em relação ao rollback (ADR-0004), a **Costura B** (hook de upload de CLUT no GS do host) é recomendada para personalização visual local por ter **risco zero de dessincronização**, já que a VRAM do GS fica fora do savestate de rollback.
