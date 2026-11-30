# Research: open-source online architecture options for rollback netplay

Ticket: #32 (online architecture: lobby/matchmaking, transport/NAT traversal, rollback session layer, hosting model)  Researched: 2026-11-30. Every claim below is tied to a source in the **Sources** list. Where a statement is this note's own inference, it says so.

Context only (not re-read for this note, because it lives in the project repo and was not reachable from the research sandbox): `docs/wayfinder/base-to-playable-fight/research/rollback-on-static-recomp.md` (2026-11-11). Every status and licence fact below was re-checked today against the repos themselves. No game data is involved anywhere in this note.

## Resumo em português

- **O que é preciso, em 4 camadas.** Um jogo de luta com rollback precisa de (1) uma "sala de espera" para os jogadores se acharem (lobby/matchmaking), (2) um jeito de atravessar roteadores domésticos (NAT) para os dois PCs conversarem direto, (3) um caminho de reserva (relay) quando a conexão direta falha, e (4) a biblioteca de rollback que decide quando voltar no tempo e re-simular. Cada camada tem opções de código aberto; a escolha em uma camada quase não obriga a escolha em outra, desde que a biblioteca de rollback aceite um transporte próprio.
- **Biblioteca de rollback.** O GGPO original abre o seu próprio socket de rede e não deixa trocar [28][29]; ele está parado desde 2019-11-07 [49]. O GekkoNet (BSD-2, C/C++, ativo, último commit 2026-11-24) aceita um "adaptador" de rede feito por nós [32][33][49]; o GGRS (Rust, MIT ou Apache-2.0) também [36][38]. Consequência: GekkoNet é o encaixe natural se o port for em C/C++; ele é jovem e parece ter um único autor (inferência a partir do copyright [33]), então o risco é "projeto pequeno", não "licença ruim".
- **Atravessar roteadores.** O padrão da internet para isso é o ICE (RFC 8445): tenta caminho direto e só usa o relay se nada mais funcionar [45]. A biblioteca da Valve (GameNetworkingSockets, BSD-3) já traz ICE embutido e aceita nossa própria sinalização, mas o relay da Valve (SDR) só existe para jogos na Steam e não é código aberto [10][11]. Consequência: sem Steam, quem paga o relay somos nós (ou a comunidade).
- **Relay (TURN) custa dinheiro, mas pouco.** Todo pacote relayado passa pelo servidor [47]. Para uma luta (pacotes pequenos), a conta estimada nesta nota (premissas marcadas na seção 6) dá cerca de 43 MB por hora por partida relayada. É barato, mas não é zero, e cresce com o número de partidas que precisam de relay. O servidor coturn (BSD-3) permite limitar banda e cota por usuário [24][25].
- **Lobby/matchmaking.** O Nakama (Apache-2.0) já tem matchmaker, grupos ("parties") e funções RPC, mas exige um banco de dados Postgres/CockroachDB [1][2][4][5][6]. Para começar, um servidor de sinalização mínimo (salas por código) basta e é muito mais barato de manter; o Nakama entra se houver ranking, contas e fila automática. O Colyseus (MIT) é feito para servidor autoritativo, que é o paradigma errado para rollback [7][9] (inferência).
- **Licenças.** Quase tudo é permissivo (MIT, BSD, Apache). Duas exceções a observar: libdatachannel e libjuice são MPL-2.0 (copyleft por arquivo: se modificarmos esses arquivos, temos de publicar as modificações; nosso código ao redor não é afetado) [16][18]; o servidor Violet é GPL-2.0+ [26], mas roda no servidor e não seria ligado ao jogo (inferência).
- **Recomendação (inferência desta nota).** GekkoNet + libjuice (ICE direto, sem criptografia própria ainda) + servidor de sinalização mínimo + coturn com credenciais temporárias; Nakama como evolução opcional; GameNetworkingSockets como plano B se quisermos criptografia pronta. Todos os endereços de servidor configuráveis no jogo, para a comunidade poder hospedar o seu.
- **O que não consegui confirmar** está listado em "Open questions" (seção 8) e no fim da seção 9.

## 1. Scope and method

- Two players now, "possibly more" later (ticket). Rollback sends small input packets at frame rate; it is latency-sensitive, so the transport should deliver datagrams without waiting for retransmissions of old data. That last point is the note's own reasoning about the workload, not a claim from a source.
- Sources are repo files (LICENSE, README, headers), registry metadata (crates.io), vendor docs and IETF RFCs. Release and commit dates come from cloning each public repo and reading its tags and last commit [49]. GitHub's API, Atom feeds and releases pages were not reachable from the sandbox, so "latest release" means "latest tag" where noted.
- The licence column gives what the LICENSE file or README states; mapping to SPDX names where the file has no identifier is this note's identification. This is not legal advice.

## 2. Lobby, matchmaking and signalling layer

### 2.1 Nakama (Heroic Labs)

| Item | Finding | Source |
|---|---|---|
| Licence | Apache-2.0 (LICENSE file is the Apache text; README says "Apache-2 License") | [1][2] |
| Status | Latest tag v3.42.0 (2026-11-03); last commit 2026-11-27 | [49] |
| Matchmaker | Tickets with string/numeric properties and a query; evaluated every `interval_sec` (default 15 s); min/max count and "count multiple"; needs an open socket; matched event delivers a match token or ID | [4] |
| Skill/latency matching | Not built-in per the page read; you supply properties (e.g. region, rank) and the query. Page was read only to character 100000 of 179191 | [4] |
| Parties | Up to 256 members, open/closed, leader, join requests; matchmaker accepts a party ID so a group stays together. Message section not read (page truncated at 100000 of 114972 characters) | [5] |
| RPC | Server code in Go, TypeScript/JavaScript or Lua; register an RPC by name; clients call over HTTP `/v2/rpc/<id>`, sockets, gRPC or SDKs | [6] |
| Relayed vs authoritative | Relayed matches route data between participants without inspecting it; authoritative ones run rules on the server | [3] |
| Realtime transport | README: WebSockets or rUDP to the client | [1] |
| Self-hosting | Docker or native binaries; any cloud or private cloud; needs CockroachDB or another Postgres-wire database | [1] |
| Paid option | Heroic Cloud is optional managed hosting (pricing not checked) | [1] |

Reading for this project (inference): Nakama does not do NAT traversal itself; it would be the lobby, accounts, matchmaker and a signalling side-channel (relayed match messages could carry ICE descriptions; this specific use is not documented in the pages read). Cost: you operate a Go service plus a SQL database.

### 2.2 Colyseus

- MIT licence (LICENSE file, copyright 2015-2026) [8]; README markets it as "free forever" and describes room-based matchmaking with filtering, queuing and reconnection [7].
- Its model is an authoritative server whose state synchronises to clients [7]. The matchmaking docs list join/joinOrCreate/joinById, filterBy/sortBy, lobby and queue rooms, a standalone matchmaker, self-hosting guides and a paid Colyseus Cloud [9]. The docs page read does not describe P2P or rollback [9]. Last tag activity 2026-11-27 [49].
- Fit (inference): good for server-authoritative games, a mismatch for P2P rollback where the two game clients simulate in lockstep-with-rollback. Its matchmaking could still be used standalone, but Nakama offers more of the lobby features and a clearer licence story for this use.

### 2.3 Minimal custom lobby/signalling server

- The ICE standard needs "a signaling channel" to swap candidate addresses between peers [45]; Valve's P2P notes say the same thing and list the requirements as small best-effort messages, with tolerance for loss, duplication and reordering [11].
- Valve ships a deliberately trivial example signalling server and client (Python server, C++ client) as a template [11].
- matchbox (MIT OR Apache-2.0) provides a ready full-mesh WebRTC signalling server (`matchbox_server`) and library (`matchbox_signaling`), with a GGRS-compatible socket [43][44]. Its protocol is built around WebRTC offers/answers; whether it suits a non-WebRTC ICE client such as libjuice was not verified.
- Fit (inference): for the first online milestone, a server with "create room / join room by code / forward blobs between the two members" is a few hundred lines in any language, has no database, and is easy for a community to self-host. It is not a matchmaker.

### 2.4 Lobby options compared (inference summary of the above)

| Option | What you get | What you run | Main risk |
|---|---|---|---|
| Minimal custom | Rooms by code, signalling | One small process | No ranking/accounts; you write and secure it |
| Nakama | Accounts, matchmaker, parties, RPC, leaderboards | Server + Postgres/Cockroach | Heavier ops; more surface to learn |
| Colyseus | Rooms, matchmaker | Node.js process (+ Redis to scale [7]) | Authoritative-server design; little P2P help |
| matchbox_server | WebRTC full-mesh signalling | One Rust binary | Tied to WebRTC protocol; mesh model, not 1v1 matchmaking |

## 3. Transport and NAT traversal

### 3.1 The standards, in plain terms

- STUN lets a device learn the public address its NAT gave it and can keep mappings alive; it is not a complete NAT solution on its own [46].
- ICE gathers candidates (local "host", NAT-reflected "server-reflexive", and "relayed" from TURN), swaps them via signalling, tests pairs with STUN checks, and ranks relayed candidates last [45].
- TURN relays all traffic through a public server when direct paths fail, requires authentication, may cap bandwidth/allocations, and is costly to operate [47]. Allocations expire after a default of 10 minutes unless refreshed [47].
- RFC 5128 explains why direct connection sometimes fails: some NAT behaviours (new public port per destination) break UDP hole punching, and relaying is the fallback that always works but costs bandwidth and latency [48]. Consequence (inference): some fraction of pairs will need a relay, and relayed pairs get higher round-trip time, which narrows the delay rollback can hide.

### 3.2 Libraries

| Library | Licence | Status (2026-11-30) | NAT traversal | Notes | Source |
|---|---|---|---|---|---|
| Valve GameNetworkingSockets | BSD-3-Clause (3-clause text) | v1.6.1 (2026-10-02); commit 2026-11-24 | Built-in ICE client (default build), optional Google WebRTC ICE; STUN and TURN servers configurable (config keys for STUN list, TURN list, user, password) | You supply signalling, STUN and TURN; Steam SDR relay, auth and signalling exist only in the Steamworks build and the SDR code is not open source. Encrypts packets (AES-GCM-256). Connection-oriented API plus `ISteamNetworkingMessages` for UDP-like use | [10][11][12][13][49] |
| libjuice | MPL-2.0 | v1.7.6 (2026-11-29) | Full-ish ICE agent (client and server side) over UDP, one component; STUN/TURN per RFC 8489/8656; also a small STUN/TURN server | C, no dependencies; gives a UDP stream, nothing more (no encryption, no reliability) | [17][18][49] |
| libdatachannel | MPL-2.0 since v0.18 (older: LGPL-2.1+) | v0.25.0 (2026-11-29) | ICE via libjuice (default) or libnice | WebRTC data channels with per-channel ordering/retransmit settings (unordered, unreliable options in the API); needs a TLS library and usrsctp; browser-compatible | [14][15][16][49] |
| Pion WebRTC | MIT | v4.2.29 (2026-11-22); v5.0.0-rc.5 (2026-11-27) | Full ICE agent, STUN, TURN | Pure Go; fits a Go server or tool, not a C/C++ game client | [19][20][49] |
| ENet | MIT | v1.3.18 (2024-04-14); last commit 2026-06-23 | None found: no NAT, STUN or hole-punch terms in its docs and headers (absence search, not a statement by the authors) | Reliable/unreliable channels over UDP; owns its UDP socket; has a raw-packet intercept callback | [21][22][49] |

Notes (own inference unless cited):
- GameNetworkingSockets' README_P2P states ICE can fall back to relaying and that "any TURN server also doubles as a STUN server" [11], so coturn (3.3) can serve both roles.
- libjuice's limits (UDP only, one component, a single-gateway topology) are acceptable for one game stream per peer [17].
- libdatachannel adds DTLS and SCTP layers for browser compatibility [14]; unless browser play is a goal, that is extra weight for a game that only needs small datagrams (inference).
- ENet alone cannot solve NAT. It would need a separate ICE step to produce a usable address pair, and its reliable-ordered channel behaviour is not what rollback wants (inference).

### 3.3 STUN/TURN servers

| Server | Licence | Status | Notes | Source |
|---|---|---|---|---|
| coturn | BSD-3-Clause (3-clause text, Citrix copyright header) | 4.19.2 (2026-11-16); commit 2026-11-29 | Free open-source TURN and STUN server; Docker image; config has time-limited shared-secret auth (`use-auth-secret`), per-user and total quotas, bandwidth caps | [23][24][25][49] |
| Violet | GPL-2.0-or-later | v0.5.4 (2025-06-11) | Lightweight STUN/TURN in C on libjuice, RFC 8489/8656 | [26][49] |
| libjuice built-in server | MPL-2.0 | see 3.2 | Optional lightweight server in the same library | [17] |
| Public STUN | n/a | n/a | Valve's own P2P test uses publicly available Google STUN and no TURN; public STUN is low-bandwidth, TURN is costly so you "probably will need to run your own" [11] | [11] |

## 4. Rollback session layers

All four implement the same idea: each peer simulates immediately with predicted remote input, and rewinds and re-simulates when real input differs. Their differences are API shape, transport coupling and upkeep.

| | GGPO | GekkoNet | GGRS | backroll-rs |
|---|---|---|---|---|
| Language | C++ | C/C++ (C API header, C++20 build) | Rust (safe) | Rust |
| Licence | MIT | BSD-2-Clause | MIT OR Apache-2.0 | ISC |
| Latest release/tag | none found; last commit 2019-11-07 | tags dated 2026-11-24 (calendar-style tag names); last commit 2026-11-24 | 0.13.0 (2026-06-26); last commit 2026-11-30 with unreleased changes | 0.6.0 (2022-11-13); last commit 2022-11-14 |
| API style | Callbacks: save, load, advance, free, on_event | Events returned to you: advance, save, load; session events | Requests list you fulfil | Callback-style, "intended to be used as the original GGPO" |
| Transport | Own UDP socket bound to a port you give; no custom hook seen | `GekkoNetAdapter` with send/receive/free functions; built-in UDP adapter optional (ASIO build option) | `NonBlockingSocket` trait (send_to, receive_all_messages); built-in UDP socket provided | Abstracted transport crates; UDP and Steam transports shipped |
| Players / spectators | max 4 players, 32 spectators (header constants) | num_players and max_spectators in config; spectator sessions | multiple players and spectators | not checked |
| Extras | Windows-only build per README | Desync detection, replays, stress/sync-test session, runahead, late spectators | Desync detection, sync-test, spectators | Bevy plugin ("complete, untested") |
| Sources | [27][28][29][30][49] | [31][32][33][34][49] | [35][36][37][38][39][49] | [40][41][42][49] |

Findings and consequences:
- Transport coupling is the deciding technical difference. GGPO binds its own UDP socket [29] and so cannot take a socket produced by ICE or a TURN relay without modification (inference from reading `udp.h` and `ggponet.h`; a fork could change it). GekkoNet, GGRS and backroll accept external transport [32][36][40].
- In GekkoNet the peer address is an opaque pointer plus size [32]. That means an address can be a peer ID, not only an IP:port, which is the natural shape when the real network path is chosen by ICE (inference).
- GekkoNet's README says it was written in C++ to avoid Rust FFI after wrapping GGRS [31]; for a C/C++ recomp that is the lower-friction option (inference). GGRS is the more mature and widely used (README lists several projects [35]) but is Rust, so a C++ game needs an FFI wrapper.
- Upkeep: GekkoNet and GGRS were both active this month [49]. GGRS's changelog lists a breaking wire-format change in unreleased code ("peers must run the same version") [37], a reminder that both ends must run the same build; consequence (inference): the game needs a protocol/build version check in the lobby.
- backroll-rs: last activity 2022 and README still says "early beta" [40][49]; treat as inactive.
- GGPO: README says Windows-only build [27]; MIT [30]; maintenance stopped in 2019 [49]. Useful as a reference for the algorithm, not as the dependency.
- Determinism (state save/load and identical simulation on both PCs) is a game-side requirement for all four; that is covered in the existing repo note and is outside this ticket.

## 5. Licensing compatibility summary

Assumption (inference): the game executable is distributed to users, and engine code may be open source. Terms are summarised from the LICENSE files; confirm with counsel before release.

| Component | Licence | Used as | Obligation in short | Link-in-game friendly? |
|---|---|---|---|---|
| GekkoNet | BSD-2-Clause | library in game | keep copyright notice in source and binary docs [33] | Yes |
| GGRS | MIT OR Apache-2.0 | library in game (Rust) | notice (MIT) or notice + Apache terms [38] | Yes |
| GGPO | MIT | library in game | keep notice [30] | Yes |
| backroll-rs | ISC | library in game | keep notice [41] | Yes |
| GameNetworkingSockets | BSD-3-Clause | library in game | keep notice; no endorsement use of Valve name [12] | Yes |
| libjuice | MPL-2.0 | library in game | file-level copyleft: publish source of modified MPL files; larger work may use other terms [18] | Yes if unmodified or modifications published |
| libdatachannel | MPL-2.0 (>= 0.18) | library in game | same as above [14][16] | Yes, same condition |
| Pion WebRTC | MIT | server/tool | keep notice [20] | n/a (Go) |
| ENet | MIT | library in game | keep notice [21] | Yes |
| coturn | BSD-3-Clause | separate server | notice; runs as its own process [24] | n/a (server) |
| Violet | GPL-2.0-or-later | separate server | copyleft applies if you distribute it; it would not be linked into the game (inference) [26] | Avoid linking |
| Nakama | Apache-2.0 | separate server | notice, NOTICE and patent terms [2] | n/a (server) |
| Colyseus | MIT | separate server | keep notice [8] | n/a (server) |
| matchbox | MIT OR Apache-2.0 | library or server | notice [43] | Yes |

Consequence (inference): there is no copyleft conflict between the recommended pieces. The one attention point is MPL-2.0 for libjuice; it is manageable because it applies per file, and only if we modify libjuice itself. Server-side pieces (coturn, Nakama) are separate processes, so their licences do not touch the game binary.

## 6. Community hosting model: who pays, what can be self-hosted

| Piece | Cost driver | Who can run it | Source |
|---|---|---|---|
| Signalling/lobby | Tiny: small messages, only at connect time [11] | Project or any community member (open code for Nakama [1], coturn [23]; custom server is ours) | [1][11] |
| STUN | Low bandwidth; public servers exist [11]; any TURN server is also a STUN server [11] | Anyone | [11] |
| TURN relay | Every relayed packet crosses the server; operator pays bandwidth [47][11] | Anyone with a VPS; coturn has quotas and bandwidth caps [25] | [11][25][47] |
| Database (if Nakama) | Postgres/Cockroach node [1] | Anyone | [1] |
| Steam SDR relay | Not available outside Steam; code not open source [11] | Not applicable | [11] |

Back-of-envelope relay cost (all numbers below are this note's own assumptions and arithmetic, not from sources):
- Assume 60 input packets per second per direction at about 100 bytes on the wire, including headers (assumption; real size not measured).
- Per relayed match: 2 directions x 60 x 100 B = 12,000 B/s, which is 12,000 x 3,600 = 43.2 MB per hour.
- 100 simultaneous relayed matches: 100 x 12,000 B/s = 1.2 MB/s, about 9.6 Mbit/s of relay traffic (counted once; a relay receives and sends the data, so provider billing may count both directions: confirm the provider's rule).
- The share of matches needing relay is unknown here; it must be measured (RFC 5128 says only that some NAT combinations force it [48]). Therefore the bill scales with that fraction, which is an open question.

Governance consequence (inference): because every piece except Steam SDR is open and self-hostable, the client should take server URLs (signalling, STUN, TURN) from configuration so a community can run its own relay and the maintainers are not locked in as the only payer. Credentials: coturn supports time-limited shared-secret credentials [25], so the lobby can mint short-lived relay logins and the relay is not an open proxy for strangers (design suggestion, not a claim about operational outcome).

## 7. Recommendation (this note's own inference)

Layered plan; each layer can be swapped without rewriting the others.

1. **Session layer: GekkoNet.** Reasons: C API fits a C/C++ recomp; accepts a custom adapter; BSD-2; actively maintained; spectators and replay/desync tooling already in the library [31][32][33]. Fallback: GGRS through an FFI wrapper if GekkoNet's maintenance stalls [35]. Do not take GGPO as a dependency (own socket, last commit 2019) [29][49].
2. **Transport + NAT traversal: libjuice (ICE over UDP) feeding the GekkoNet adapter.** Reasons: no dependencies, ICE with STUN/TURN, small, MPL-2.0 file-level terms only [17][18]. Plan B: GameNetworkingSockets if the team wants built-in encryption, a mature connection layer and the symmetric-connect feature, at the cost of a larger dependency [10][11]. Plan C: libdatachannel only if browser play becomes a requirement [14].
3. **Relay: coturn** on a small VPS, time-limited credentials, bandwidth/quota caps set; document the config so a community can run its own [23][24][25].
4. **Lobby/signalling:** start with a minimal custom room-code server for the first playable online milestone. Introduce Nakama only when ranked queue, accounts or parties become requirements, because it brings a database to operate [1][4][5]. Do not use Colyseus for this game [7][9].
5. **Versioning:** put a build/protocol version in the lobby handshake so mismatched builds never start a match (motivated by GGRS's same-version requirement [37]).
6. **Config-driven endpoints:** signalling, STUN and TURN URLs in a config file or UI.

Trade-offs:
- libjuice gives no encryption or peer authentication on the game datagrams; GameNetworkingSockets does [10]. Choosing libjuice means we build or add that (open question 3).
- GekkoNet is young and appears to be single-maintainer (inference from the copyright line [33]); the BSD-2 licence mitigates it because the code can be forked.
- A custom lobby is cheap and under our control but means we own its security and abuse handling; Nakama shifts that to a mature product at the cost of a database and more moving parts.
- Relay fallback is what makes connectivity universal, and it is also the only recurring cost; its size depends on a measured relay fraction.

## 8. Open questions

1. What fraction of player pairs will need TURN? Measure with a prototype (STUN-only test first, then coturn). Drives monthly cost.
2. Packet size and rate of the actual GekkoNet traffic including ICE/TURN framing. The 100-byte, 60 pps figures in section 6 are assumptions.
3. Encryption/authentication for the datagrams if libjuice is chosen: which open library to use, and does the project want it for M2 or later? Not researched here.
4. Is GekkoNet's `GekkoNetAddress` (opaque pointer) enough to identify a peer when ICE hides the real address? Needs a spike (inference).
5. Does GekkoNet's maximum player count cover "later possibly more"? The header exposes `num_players` but the limit was not read from source.
6. Which language is the port's networking layer in? Affects GekkoNet vs GGRS.
7. Is there a need for a ranked/automatic matchmaker in M2, or are room codes and direct invites enough? Decides lobby choice.
8. Who runs the default relay and signalling server, and what is the acceptable monthly budget? Governance decision for the owner.
9. The repo's own licence and release plan, to confirm the MPL-2.0 handling for libjuice in section 5.
10. Does matchbox_server's protocol work with a non-WebRTC client? Not verified.

## 9. What could not be verified

- GGPO latest release and archived status: no release found and archive state not checked; only licence, README, headers and last commit were read.
- Nakama: parties page read to 100000 of 114972 characters; matchmaker page to 100000 of 179191; query syntax and party-message details not read. Heroic Cloud and Colyseus Cloud pricing not checked.
- Colyseus: WebRTC room plugin appears in the docs navigation but its content was not read [9].
- GitHub releases pages and API were unreachable, so "latest release" means latest tag from the git remote [49]; GekkoNet tags look calendar-based and may not equal formal releases.
- ENet NAT statement is an absence search over its docs and headers, not an author statement [22].
- GekkoNet's bundled ASIO licence and GameNetworkingSockets' third-party dependency licences (e.g. protobuf, OpenSSL) were not checked.
- The repo note `rollback-on-static-recomp.md` was not read (not reachable).

## Sources

All accessed 2026-11-30.

1. [Nakama README](https://raw.githubusercontent.com/heroiclabs/nakama/master/README.md)
2. [Nakama LICENSE](https://raw.githubusercontent.com/heroiclabs/nakama/master/LICENSE)
3. [Nakama docs: multiplayer concepts](https://heroiclabs.com/docs/nakama/concepts/multiplayer/)
4. [Nakama docs: matchmaker](https://heroiclabs.com/docs/nakama/concepts/multiplayer/matchmaker/)
5. [Nakama docs: parties](https://heroiclabs.com/docs/nakama/concepts/parties/)
6. [Nakama docs: server framework introduction](https://heroiclabs.com/docs/nakama/server-framework/introduction/)
7. [Colyseus README](https://raw.githubusercontent.com/colyseus/colyseus/master/README.md)
8. [Colyseus LICENSE](https://raw.githubusercontent.com/colyseus/colyseus/master/LICENSE)
9. [Colyseus docs: matchmaking](https://docs.colyseus.io/matchmaker)
10. [GameNetworkingSockets README](https://raw.githubusercontent.com/ValveSoftware/GameNetworkingSockets/master/README.md)
11. [GameNetworkingSockets README_P2P](https://raw.githubusercontent.com/ValveSoftware/GameNetworkingSockets/master/README_P2P.md)
12. [GameNetworkingSockets LICENSE](https://raw.githubusercontent.com/ValveSoftware/GameNetworkingSockets/master/LICENSE)
13. [GameNetworkingSockets steamnetworkingtypes.h](https://raw.githubusercontent.com/ValveSoftware/GameNetworkingSockets/master/include/steam/steamnetworkingtypes.h)
14. [libdatachannel README](https://raw.githubusercontent.com/paullouisageneau/libdatachannel/master/README.md)
15. [libdatachannel C API documentation (DOC.md)](https://raw.githubusercontent.com/paullouisageneau/libdatachannel/master/DOC.md)
16. [libdatachannel LICENSE (MPL-2.0)](https://raw.githubusercontent.com/paullouisageneau/libdatachannel/master/LICENSE)
17. [libjuice README](https://raw.githubusercontent.com/paullouisageneau/libjuice/master/README.md)
18. [libjuice LICENSE (MPL-2.0)](https://raw.githubusercontent.com/paullouisageneau/libjuice/master/LICENSE)
19. [Pion WebRTC README](https://raw.githubusercontent.com/pion/webrtc/master/README.md)
20. [Pion WebRTC LICENSE](https://raw.githubusercontent.com/pion/webrtc/master/LICENSE)
21. [ENet LICENSE](https://raw.githubusercontent.com/lsalzman/enet/master/LICENSE)
22. [ENet repository (docs/*.dox and include/enet/enet.h, searched locally)](https://github.com/lsalzman/enet)
23. [coturn README](https://raw.githubusercontent.com/coturn/coturn/master/README.md)
24. [coturn LICENSE](https://raw.githubusercontent.com/coturn/coturn/master/LICENSE)
25. [coturn example turnserver.conf](https://raw.githubusercontent.com/coturn/coturn/master/examples/etc/turnserver.conf)
26. [Violet README and LICENSE (GPL-2.0-or-later)](https://raw.githubusercontent.com/paullouisageneau/violet/master/README.md)
27. [GGPO README](https://raw.githubusercontent.com/pond3r/ggpo/master/README.md)
28. [GGPO ggponet.h](https://raw.githubusercontent.com/pond3r/ggpo/master/src/include/ggponet.h)
29. [GGPO udp.h](https://raw.githubusercontent.com/pond3r/ggpo/master/src/lib/ggpo/network/udp.h)
30. [GGPO LICENSE](https://raw.githubusercontent.com/pond3r/ggpo/master/LICENSE)
31. [GekkoNet README](https://raw.githubusercontent.com/HeatXD/GekkoNet/main/README.md)
32. [GekkoNet gekkonet.h](https://raw.githubusercontent.com/HeatXD/GekkoNet/main/GekkoLib/include/gekkonet.h)
33. [GekkoNet LICENSE](https://raw.githubusercontent.com/HeatXD/GekkoNet/main/LICENSE)
34. [GekkoNet CMakeLists.txt](https://raw.githubusercontent.com/HeatXD/GekkoNet/main/GekkoLib/CMakeLists.txt)
35. [GGRS README](https://raw.githubusercontent.com/gschup/ggrs/main/README.md)
36. [GGRS src/lib.rs (NonBlockingSocket trait)](https://raw.githubusercontent.com/gschup/ggrs/main/src/lib.rs)
37. [GGRS CHANGELOG](https://raw.githubusercontent.com/gschup/ggrs/main/CHANGELOG.md)
38. [GGRS LICENSE-MIT](https://raw.githubusercontent.com/gschup/ggrs/main/LICENSE-MIT)
39. [crates.io API: ggrs](https://crates.io/api/v1/crates/ggrs/versions)
40. [backroll-rs README](https://raw.githubusercontent.com/HouraiTeahouse/backroll-rs/master/README.md)
41. [backroll-rs LICENSE](https://raw.githubusercontent.com/HouraiTeahouse/backroll-rs/master/LICENSE)
42. [crates.io API: backroll](https://crates.io/api/v1/crates/backroll)
43. [matchbox README](https://raw.githubusercontent.com/johanhelsing/matchbox/main/README.md)
44. [crates.io API: matchbox_socket](https://crates.io/api/v1/crates/matchbox_socket)
45. [RFC 8445: Interactive Connectivity Establishment (ICE)](https://www.rfc-editor.org/rfc/rfc8445.html)
46. [RFC 8489: Session Traversal Utilities for NAT (STUN)](https://www.rfc-editor.org/rfc/rfc8489.html)
47. [RFC 8656: Traversal Using Relays around NAT (TURN)](https://www.rfc-editor.org/rfc/rfc8656.html)
48. [RFC 5128: State of P2P Communication across NATs](https://www.rfc-editor.org/rfc/rfc5128.html)
49. Git tag and last-commit dates, read by cloning each public repo: [nakama](https://github.com/heroiclabs/nakama), [colyseus](https://github.com/colyseus/colyseus), [GameNetworkingSockets](https://github.com/ValveSoftware/GameNetworkingSockets), [libdatachannel](https://github.com/paullouisageneau/libdatachannel), [libjuice](https://github.com/paullouisageneau/libjuice), [violet](https://github.com/paullouisageneau/violet), [pion/webrtc](https://github.com/pion/webrtc), [enet](https://github.com/lsalzman/enet), [coturn](https://github.com/coturn/coturn), [ggpo](https://github.com/pond3r/ggpo), [GekkoNet](https://github.com/HeatXD/GekkoNet), [ggrs](https://github.com/gschup/ggrs), [backroll-rs](https://github.com/HouraiTeahouse/backroll-rs), [matchbox](https://github.com/johanhelsing/matchbox)
