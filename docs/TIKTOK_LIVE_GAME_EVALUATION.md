# TikTok LIVE Game Direction - Evaluation & Recommendation

Date: 2026-12-29 EST
Repo: `tiktok-live-game` (overlay bridge at `http://localhost:8000/`, WS `ws://localhost:8765`)

## 1. Bottom line

- **Do NOT use the existing FPS prototypes as-is for a TikTok LIVE game.** They are
  mouse + keyboard, pointer-lock, first-person shooters built for a single local player.
  TikTok LIVE viewers can only send comments, likes, and gifts - they cannot WASD or aim.
  Three of the four are also one-player combat demos with no audience-participation surface.
- **The reusable part of those prototypes is the rendering/feel layer**, especially the
  Three.js 0.170 code in `prototype-krunker.html` / `prototype-realistic.html` (ES-module
  importmap, bloom + FXAA composer, procedural PBR materials, shadows, Web Audio SFX from
  `fpsv4-audio.js`).
- **Best prototype path for LIVE: a new 3D "Shell Game" (Find the Prize) overlay game** -
  the "dealer shuffles 3 cups, one hides the prize, viewers guess" idea. This is a proven
  format already sold by multiple TikTok LIVE game platforms (see Section 4) and it maps
  perfectly onto chat/likes/gifts.
- **Unity: not for the first version.** Unity is not installed on this machine, the overlay
  stack is HTML/JS served by a Python bridge, and a Unity WebGL build adds size/startup cost
  plus a JS bridge for no gameplay benefit on a 3-cup game. Use Three.js now. Revisit Unity
  only if you later want heavy 3D assets/physics (a Unity WebGL build can still run inside
  the same OBS Browser Source and talk to the bridge over WebSocket).

## 2. Audit of the existing game prototypes

Source: live pages at
`https://findtorontoevents.ca/vr/game-arena/fps-v5/` and the archive at
`https://github.com/eltonaguiar/findtorontoevents.ca` (paths `vr/game-arena/...` and
`FIGHTGAME/`).

| Game | Source (archived) | What it is | LIVE fit | What is reusable |
|---|---|---|---|---|
| FPS Arena v1 | `vr/game-arena/fps-arena.html` (~244 KB, 5,996 lines) | Three.js r128, 6 weapons, bots, Socket.io multiplayer, 12 ranks, loadouts | **Low** - 18+ FavCreators login gate (verified in browser: "You must be logged in with a verified FavCreators account to access this content"), solo pointer-lock controls | Weapon/rank data, bot state machine, sound synthesis ideas |
| FPS V5 - Krunker Style | `vr/game-arena/fps-v5/prototype-krunker.html` (~49 KB, 1,415 lines) | Three.js 0.170 ESM, PointerLockControls, voxel box characters/weapons, 3 weapons, bots | **Low as a game**, **high as a rendering base** | Importmap + 0.170 ES modules, procedural box models, fast load, zero errors in browser |
| FPS V5 - Tactical | `vr/game-arena/fps-v5/prototype-tactical.html` (~55 KB, 993 lines) | Three.js 0.160, 4 weapons, waves, HUD, `window.G` debug handles | **Low** - solo wave shooter; no post-processing despite the card text (no bloom/FXAA code found) | Wave state machine, weapon definitions |
| FPS V5 - "Realistic" | `vr/game-arena/fps-v5/prototype-realistic.html` (~81 KB, 1,979 lines) | Three.js 0.170 + EffectComposer/UnrealBloomPass/FXAAShader, instant replay, killcam, radar | **Low as a game**; visuals are still box soldiers | **Best visual base**: bloom/FXAA compositor, PBR `mat()`/`noiseTex()`, damage numbers, radar drawing. Note: the index card says it loads the `Soldier.glb` GLTF model, but the code has `createBoxSoldier()` and a comment "Loading complete immediately (no GLTF)" - no GLTFLoader is imported. |
| FPSV4 - Zombie Survival | `vr/game-arena/fpsv4/fpsv4.html` + 6 JS modules (~90 KB total) | Three.js r128, wave zombies, perks, points, headshots | **Low** - solo pointer-lock | Modular JS split, `fpsv4-audio.js` procedural Web Audio SFX |
| Shadow Arena (FIGHTGAME) | `FIGHTGAME/index.html` + `js/*.js` (~240 KB JS) | 2D canvas fighting game, 6 fighters, combos, PHP signaling (`api/presence.php`, `api/signal.php`) | **Medium-low** - 1v1 local/online; needs two human players, not chat | 2D animation loop, audio module, PHP presence/signaling |
| Soccer Shootout / Tic-Tac-Toe VR | `vr/game-arena/soccer-shootout.html`, `tic-tac-toe.html` | A-Frame 1.6 VR prototypes | **Low** - VR/pointer input | A-Frame scene setup |
| FPSV5 index | `vr/game-arena/fps-v5/index.html` | Landing page | n/a | - |

Browser check via BrowserOS neo (2026-12-29): all six URLs loaded with **0 page errors and 0
console errors**; `prototype-krunker.html`, `prototype-tactical.html` and
`prototype-realistic.html` create a full 1280x720 WebGL canvas. FPS Arena shows the
FavCreators login gate.

Existing roadmap (`vr/game-arena/FPS_ROADMAP.md`) already says v3 needs PlayCanvas/Babylon.js
+ Mixamo GLTF models + Ammo.js - i.e. the current Three.js FPS prototypes are far from
"visually impressive" without a large asset/engine effort. For a LIVE audience game, the same
effort buys much more in a focused 3D scene (e.g. the Shell Game) than in an FPS.

## 3. Three.js vs Unity for a TikTok LIVE overlay

| Criterion | Three.js in the overlay (current stack) | Unity (WebGL or native) |
|---|---|---|
| Pipeline now | `bridge.py` serves `overlay/*.html` on :8000 and pushes state over WS :8765; OBS Browser Source | Unity not installed on this host (checked `C:/Program Files/Unity*` - missing); needs Unity project, build step, WebGL template, JS bridge to the bridge |
| Event wiring | Game state is already Python (`ShellGame` snapshot -> WS -> DOM/iframe) | Unity would need a `[DllImport("__Internal")]` JS bridge or WebSocket client in C#; more moving parts |
| Visual ceiling | Very good for stylized 3D (bloom, PBR, shadows, particles, GLTF) | Higher (asset store, animation, physics, lighting) |
| Load/performance | Single HTML + CDN three (~700 KB); instant reload; works in OBS | WebGL build tens of MB+; slower first load; more GPU/CPU |
| Iteration speed | Edit file -> refresh overlay; bridge restart only for Python changes | Editor/build cycle; cannot patch live easily |
| User request | "better graphics would be ideal and more impressive" | Could be added later for a "premium" game |

**Recommendation: Three.js now, Unity optional later.** The delivered Shell Game uses Three.js
0.170 with `EffectComposer` + `UnrealBloomPass` + `OutputPass`, physical materials, shadows,
particle dust/confetti, and procedural geometry only (no external assets).

## 4. What is already popular on TikTok LIVE (research)

Research was done with BrowserOS neo on x.com and old.reddit plus web search. Search-engine access to TikTok itself is restricted; the sources below are
public pages that loaded.

### Shell game / cup shuffle is an established paid format
- **TikRig - "Cups & Ball"** (`https://tikrig.com/features/games/cups-ball`): "Auction,
  shuffle, vote - the audience guesses where the ball is." Likes/gifts run an auction, the
  auction winner hides under a cup, the cups shuffle, viewers vote in chat, correct voters
  get leaderboard points, wrong voters' points go to the auction winner. Supports 3/4/5 cups,
  5 visual themes, auto/manual mode. This is almost exactly the idea in the request, and it
  confirms the gift hooks (auction + vote points + penalties).
- **RUNLIVE - "Pearl Hunt"** (`https://runlive.net/en/games/pearl-hunt`): a pearl hides in a
  shell, shells slide faster each round, players type the number; wrong/no answer = out; last
  player standing wins. RUNLIVE also sells "Marble race 3D with real lighting and
  reflections" (`https://runlive.net/en/games`).
- **Open-source reference**: `https://github.com/OkoyaUsman/live-cup-game` - Python
  `TikTokLive` + websockets + HTML cup game with elimination rounds and chat votes. Good
  sanity check that the bridge architecture here matches the ecosystem.
- The good news for this repo: the format needs no new dependency - chat guesses
  are comments, likes are likes, gifts are gifts - all already handled by the existing
  `TikTokLiveClient` handlers.

### Market context (why LIVE games are worth building)
- **Livecade** (`https://livecade.io`) advertises "100+ live games", "Turn your TikTok LIVE
  into a game show", and binds viewers' comments, gifts, likes and shares to in-game actions.
  Examples from its library: *Guess the Picture*, *Mystery Box*, *Marble Race*, *Find the
  Pair*, *Would You Rather*, *Guess the Flag*, *Nations Derby*, *Tank Battle*, *Zombie Hill*.
  Its Marble Race page (`https://livecade.itch.io/marble-race`) describes 3D marbles with
  viewer profile photos and gifts that boost/sabotage.
- **X posts**:
  - `@JayDreamzzzz` (Dec 23): "Ive been seeing those weird games on tiktok live and I found
    the site people got these from. It's AI coded... People on those lives get tons of gifts."
    - https://x.com/JayDreamzzzz/status/2135711173295145382
  - `@livecadeio` (Dec 26): "Using TikTok LIVE Studio? Add source, window capture, pick your
    browser. Your game is on." - https://x.com/livecadeio/status/2136704073852174611
  - `@livecadeio` (Dec 28): "POV: you don't own a PC, but you want games on your TikTok LIVE.
    The full phone setup in 9 steps." - https://x.com/livecadeio/status/2137632648654668121
  - `@404_NaN` (Dec 26): "Building interactive overlays for TikTok LIVE game streamers in
    Japan: viewers send gifts and things happen on screen." -
    https://x.com/404_NaN/status/2136697302626791536
  - `@GeyzsoN` (Dec 29): "I built TikTok for your games and apps... swipe up to play the next
    game" (flingcade.com) - https://x.com/GeyzsoN/status/2137872063209885881
- **Reddit**:
  - r/TikTokGuide - "TikTok Keeps Flagging my Original Interactive LIVE game as unoriginal
    content + TikFinity gifts aren't working." (developer describes a chat-joined avatar game
    with voting and gift-triggered mechanics; built in HTML/CSS/JS for TikTok LIVE Studio) -
    https://old.reddit.com/r/TikTokGuide/comments/1ysuskh/tiktok_keeps_flagging_my_original_interactive/
  - r/TikTokGuide - "TikTok LIVE visibility restricted after exactly 3 minutes with custom
    interactive games, but regular..." -
    https://old.reddit.com/r/TikTokGuide/comments/1ywdt18/tiktok_live_visibility_restricted_after_exactly_3/
  - r/streaming - "Tik Tok LIVE Studio freezes everytime I try to..." (freezing/crash
    troubleshooting; also cited in the LIVE Studio crash advice) -
    https://www.reddit.com/r/streaming/comments/1ssbue8/tik_tok_live_studio_freezes_everytime_i_try_to/

**Regulation/flagtake-away:** creators are getting "unoriginal content" flags and visibility
restrictions for interactive overlay games, so the game should feel original/branded and should
not be a pure gift-begging loop. Prefer a real game with skill/guessing, not just a gift goal.

### Ranked ideas for "impressive graphics + LIVE interaction"

1. **Shell Game / Find the Prize (3D)** - watch, shuffle, guess in chat; gifts = hint flash &
   auction/boost, likes = bonus. *Implemented in this repo as `shellgame`.*
2. **Mystery Box / Lucky Box 3D unboxing** - every gift opens a box; rarity tiers, fake-out
   shakes, confetti. Very strong gift loop, medium difficulty.
3. **3D Marble Race** - every commenter gets a marble with their name/photo; gifts boost/slow;
   camera follows the leader. High wow, high effort (physics).
4. **Gift Auction** - gifts are bids for a prize/call/dares; outbid toasts and a timer.
   Low-medium effort, strong gift driver.
5. **Wheel Spin** - one gift = one spin, weighted segments, near-miss. Low effort, high polish.
6. **Claw Machine** - gift moves the claw; timing-based grab. High wow, higher effort.
7. **Guess the Picture / Guess the Flag** - image reveal grid; chat guesses. Low effort, good
   for slow chat.
8. **Team Battle / Tug-of-War** - join by comment, likes pull, gifts boost. Strong community
   feel.
9. **Trivia / Guess the Number** - already implemented; low wow but steady engagement.
10. **Find the Pair / Memory** - gift flips cards; easy to build with 3D cards.

## 5. What was built (new game: `shellgame`)

### Python game logic - `games_extra.py` `ShellGame`
- Phases: `reveal` (2.0 s) -> `shuffle` (10 swaps x 0.45 s = 4.5 s) -> `guessing` (10.0 s) ->
  `result` (4.0 s) -> next round.
- `prize_cup` is a random cup index (0-2); `cup_at` maps position -> cup id and is always a
  permutation of `[0,1,2]`; swap pairs are random, distinct, and never repeat consecutively.
- Chat guesses: `1`/`2`/`3`, `left`/`middle`/`right`, `a`/`b`/`c`, `cup 2`; one guess per
  viewer per round. Correct guess = 100 + speed bonus (up to +20, linear over the 10 s window)
  + like bonus (+1 per 5 round likes, cap +10). Likes and gifts tracked for the left panels.
- Gifts set a 1.6 s `hint` flag (the gem flashes under the prize cup) and count on TOP
  GIFTERS. Likes count on TOP LIKERS and feed the round like bonus.
- Host-only commands: `!skip` (jump to reveal), `!new` (new round), `!rounds N`. Viewer
  commands: `!top`, `!q`, `!likes`, `!scoreboard`, `!game` (bridge-level list/switcher).
- Registered in `GAME_FACTORIES` as `"shellgame"` and in `game.GAMES`.

### 3D overlay - `overlay/shell_game.html`
- Three.js 0.170 via CDN importmap (same pattern as `prototype-krunker.html`), `EffectComposer`
  -> `RenderPass` -> `UnrealBloomPass` -> `OutputPass`.
- Procedural assets only: lathe-geometry metallic cups with accent bands and knobs, glowing
  octahedron prize gem + radial-gradient glow sprite + point light, dark pedestal table with
  gold/cyan rim rings, hemisphere/key/spot/magenta/cyan lights, PCF soft shadows, ACES tone
  mapping, floating dust particles, confetti burst on a win.
- Flow mirrors the Python state: cup lift during `reveal`, lifted arc swaps during `shuffle`,
  countdown bar during `guessing`, chosen/prize cup lift and WIN/LOSE banner during `result`.
- Responds to average viewport sizes: tested at 1080x1920 (portrait standalone), 1280x720
  (demo), embedded inside the overlay at 1600x900 and 390x844.
- Modes: `?embed=1` (iframe in the main overlay, state via `postMessage`), `?ws=8777`
  (standalone page following a bridge WS), `?demo=1` (standalone loop with no bridge),
  `?bg=dark|green|0`, `?fast=1`.
- Exposes `window.ShellGame = { applyState, getState, guess, startDemo }` and sets
  `window.__shellGameState`; dispatches `shellgame:state` CustomEvent on every change.

### Main overlay integration - `overlay/index.html`
- New **Shell Game** entry in the `🎮 Games` switcher with a tooltip:
  "Shell Game - watch the prize, follow the shuffle, then type 1, 2 or 3 in chat."
- `renderState` shows `#shell` (`iframe` -> `shell_game.html?embed=1&bg=0` plus forwarded
  `skin`/`covers`/`prize`/`audio` params) when
  `s.game === 'shellgame'`, hides the other center blocks, and posts every snapshot to the
  iframe. A `#shellopts` chooser (Skin / Covers / Prize / Sound) is shown in demo mode or with
  `?shellopts=1`; changes are sent live via `ShellGame.setConfig()` / `shellconfig` postMessage.
  Left column keeps TOP GUESSERS / TOP GIFTERS / TOP LIKERS; right column keeps
  RECENT GUESSES and toasts.
- New toasts for `shell_correct`, `shell_reveal`, `shell_hint`.
- Shell skins/role-play (in `overlay/shell_game.html`, selectable in the overlay or via
  `?skin=neon|backalley|noir|ballpark|moonlight&covers=auto|shells|gloves&prize=auto|coin|pearl|diamond`):
  - `neon` (existing bright arcade, gold shells, diamond), `backalley` (dim, warm lamp, dark
    wood table, shady dealer voice + lines), `noir` (very dim monochrome detective),
    `ballpark` (dim night stadium, baseball glove covers), `moonlight` (soft blue night).
  - Covers: procedural shells (`makeCup`) or 3D baseball gloves (`makeGlove`); prize: diamond,
    coin (`coinGroup`), pearl (`pearlMat` with iridescence); `auto` rotates per round.
  - Audio: WebAudio `SoundFX` (reveal, shuffle ticks, guess, win, lose - all synthesized, no
    audio files) plus `speechSynthesis` dealer voice with per-skin pitch/rate and flavor lines
    (`FLAVOR`). `M` or the Sound button toggles; `audio=0` starts muted.
  - Exposes `window.ShellGame = { applyState, getState, guess, startDemo, setSkin, setCovers,
    setPrize, setAudio, setConfig, getConfig, getLook, unlockAudio }`; sets
    `window.__shellGameState`; dispatches `shellgame:state` CustomEvent on every change.

### Bridge - `bridge.py`
- Demo mode simulates 1/2/3 guesses, likes and gifts when the active game has `prize_cup`.
- WebSocket now accepts `{"cmd":"guess","pos":0|1|2}` (used by the standalone page's buttons)
  and forwards it to the host account's chat handler.
- The existing `--game` choices now include `shellgame`; `python bridge.py --game shellgame`
  or `!game shellgame` in chat switches to it.

## 6. Verification (real runs)

- Static demo archive: `overlay/arcade.html` embeds all 6 games via
  `overlay/index.html?demo=<game>&switcher=0&bg=dark`, powered by `overlay/demo.js` (browser
  mirror of the Python state machines). GitHub Pages:
  `https://eltonaguiar.github.io/TiktokLiveGamesFramework/overlay/arcade.html` (root
  `index.html` redirects there). Verified on 2026-12-29: root URL loads the arcade title with
  6 iframes, Trivia/Trivia+/Guess Word run immediately, Chess reaches `CHECKMATE: Qxf7#`,
  Shell Game reaches `result` (`CUP 1 WINS!`), Boss reaches `level 2` with `hp 649/675`; 0 page
  errors, 0 console errors.
- `.venv/Scripts/python.exe tests/test_arcade_assets.py` -> static asset checks for the
  archive/demo page (7 tests, including Shell Game skins/covers/prizes/audio hooks and overlay
  option forwarding).
- Shell Game skins/role-play verified in real browsers on 2026-12-29:
  - standalone `shell_game.html?demo=1&bg=dark&skin=backalley&covers=gloves&prize=coin`:
    Back Alley body class, 3D glove covers + coin prize, dealer lines per phase
    (`"Eyes on the prize, pal. Don't blink now."`), 0 page/console errors; switching to
    Noir + shells + pearl and Moonlight updates `getConfig()` / `getLook()` and persists
    through round transitions.
  - brightness check (screenshot mean luminance on 1280x720 dark preview): Neon ~107,
    Night Ballpark ~37, Back Alley ~21-22, Moonlight ~22, Midnight Noir ~17 - the
    alternative skins are substantially less bright than Neon.
  - overlay `index.html?demo=shellgame&switcher=0&bg=dark&skin=ballpark&covers=gloves&prize=coin&audio=0`:
    outer `#shellopts` visible, selects forward to iframe `src`, changes propagate live
    (skin ballpark -> backalley, covers gloves -> shells, prize coin -> pearl, audio off -> on),
    config survives switching to another game and back; inner controls/skinbar stay hidden in
    embed mode; iframe 689x627; 0 page/console errors.
- `python game.py --demo --seconds 2 --user @testuser` -> exit 0, terminal renders trivia /
  shell panels without errors.
- `python bridge.py --demo --demo-seconds 2 --http-port 8012 --ws-port 8776 --user @tfhost` ->
  exit 0, prints `overlay: http://localhost:8012/ websocket: ws://localhost:8776 game: trivia`.
- `.venv/Scripts/python.exe tests/test_shell_game.py` -> **10 tests OK** (prize distribution
  25-42% per cup over 1500 rounds, swap sequence validity, permutation invariant, phase flow
  reveal->shuffle->guessing->result, scoring 120 pts for correct guess with max speed, duplicate
  guess, likes/gift hint, host-only commands, match rollover, word aliases, factory signature).
- BrowserOS neo integration test against `bridge.py --demo --game shellgame` on :8013/:8777:
  - `http://localhost:8013/?ws=8777` -> switcher reads `🎮 Shell Game ▾`, status
    `DEMO (simulated events)`, shell iframe 787x666 at 1600x900, `window.__shellGameState`
    transitions `reveal` -> `shuffle` -> `guessing` (`time_left` counting down), TOP GUESSERS
    and RECENT GUESSES fill from simulated chat; **0 page errors, 0 console errors**.
  - Mobile 390x844: iframe 355x490 at y=60, RECENT GUESSES y=568, left column y=863,
    scrollWidth 375 <= 390, scrollHeight 1368 (single scrollable column, no overflow).
  - Standalone `http://localhost:8013/shell_game.html?ws=8777&bg=dark` at 1080x1920 ->
    canvas 1080x1920, state received over WS, banner `TYPE 1 · 2 · or 3 IN CHAT`, 0 errors.
- gx10 agy swarm also built an independent shell-game logic/HTML prototype (in
  `/home/eaguiar2015/hermes-offload/shellgame/out/`) whose Python test ran 1000 simulated
  rounds: cup distribution 34.2% / 32.2% / 33.6%, 0 consecutive-swap failures, 0 permutation
  failures, win rate 31.8% (expected ~33.3%).

## 7. Next steps (not done yet)

1. Run a live test with `--game shellgame` and tune timings (`SHELL_SWAPS`,
   `SHELL_GUESS_SECONDS`) for your audience size.
2. Add a "join/gift auction" variant like TikRig's Cups & Ball (gift leader picks the prize
   cup; wrong voters' points go to the winner).
3. Add a sound cue for shuffle/reveal/win using the existing Web Audio approach (no external
   audio files).
4. Optional: make `overlay/shell_game.html` load three.js from a local vendored copy so the
   overlay works with no internet/CDN dependency.
5. If you want the Unity route later: `https://github.com/absravdev/tiktok-live-arena` and
   `https://tik.tools/guides/tiktok-live-game` show Unity <-> TikTok LIVE event patterns; a
   Unity WebGL build can be embedded in the same OBS Browser Source and fed by the same
   Python bridge over WebSocket.

## 8. Sources used

- Existing prototypes: https://findtorontoevents.ca/vr/game-arena/fps-v5/ ,
  https://findtorontoevents.ca/vr/game-arena/fps-v5/prototype-krunker.html ,
  https://findtorontoevents.ca/vr/game-arena/fps-v5/prototype-tactical.html ,
  https://findtorontoevents.ca/vr/game-arena/fps-v5/prototype-realistic.html ,
  https://findtorontoevents.ca/vr/game-arena/fpsv4/fpsv4.html ,
  https://findtorontoevents.ca/FIGHTGAME/
- Archived source: https://github.com/eltonaguiar/findtorontoevents.ca
- TikTok LIVE game market / mechanics: https://livecade.io , https://tikrig.com/features/games/cups-ball ,
  https://runlive.net/en/games/pearl-hunt , https://runlive.net/en/games ,
  https://keycades.com/ , https://livecade.itch.io/marble-race ,
  https://github.com/OkoyaUsman/live-cup-game
- X posts: https://x.com/JayDreamzzzz/status/2135711173295145382 ,
  https://x.com/livecadeio/status/2136704073852174611 ,
  https://x.com/livecadeio/status/2137632648654668121 ,
  https://x.com/404_NaN/status/2136697302626791536 ,
  https://x.com/GeyzsoN/status/2137872063209885881
- Reddit: https://old.reddit.com/r/TikTokGuide/comments/1ysuskh/tiktok_keeps_flagging_my_original_interactive/ ,
  https://old.reddit.com/r/TikTokGuide/comments/1ywdt18/tiktok_live_visibility_restricted_after_exactly_3/ ,
  https://www.reddit.com/r/streaming/comments/1ssbue8/tik_tok_live_studio_freezes_everytime_i_try_to/
- Unity integration references: https://github.com/absravdev/tiktok-live-arena ,
  https://github.com/JasonGit7/TikTok-Live-Interactive-Program-Unity- ,
  https://github.com/omersariiyar/Unity-Tikfinity-TikTok-Integration-Entegrasyon ,
  https://tik.tools/guides/tiktok-live-game
- TikTok LIVE Studio troubleshooting: https://tiktok.com/live/studio/help/article/FAQ/Troubleshooting-guide
