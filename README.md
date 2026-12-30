# TikTok LIVE Games Framework

A free, local set of chat-and-gift games for TikTok LIVE, playable either in the terminal or
as an HTML overlay for OBS. It uses an anonymous, read-only LIVE connection (no login, no
API keys, no paid services); everything is rendered on your own machine.

Games included:

- **Trivia** - math questions (`a + b`). Viewers type the answer in chat.
- **Trivia+** - Trivia with streaks: 3 correct answers in a row earn bonus points.
- **Guess Word** - guess the hidden word; gifts reveal letters.
- **Chess** - find the mate in 1 and type the chess move in chat.
- **Shell Game** - 3D cup-shuffle: watch the prize, follow the shuffle, then type 1, 2 or 3 in chat.
- **Boss** - Gift Boss Battle: gifts damage the boss, likes charge the hype bar.

---

## 1. Install

Requires Python 3.10+ (tested on Windows with Python 3.14).

```
python -m venv .venv
# Windows:
.venv\Scripts\python.exe -m pip install -r requirements.txt
# macOS / Linux:
# .venv/bin/python -m pip install -r requirements.txt
```

`requirements.txt` installs:

- `TikTokLive` - anonymous TikTok LIVE event listener
- `rich` - terminal UI
- `websockets` - bridge between the game and the browser overlay

---

## 2. Plug in YOUR TikTok username

No username is hard-coded in this repo. Use whichever of these you prefer:

1. **Command line flag (recommended)**

   ```
   .venv\Scripts\python.exe bridge.py --user @your_username
   .venv\Scripts\python.exe game.py   --user @your_username
   ```

2. **Environment variable**

   Windows (cmd / PowerShell):
   ```
   set TIKTOK_USER=@your_username
   .venv\Scripts\python.exe bridge.py
   ```
   PowerShell:
   ```
   $env:TIKTOK_USER = "@your_username"
   ```
   macOS / Linux:
   ```
   TIKTOK_USER=@your_username .venv/bin/python bridge.py
   ```

3. **Edit the default** in `game.py`:
   ```python
   USER = os.environ.get("TIKTOK_USER", "@your_username")
   ```

The account you pass with `--user` is the account whose LIVE chat, likes and gifts are read.
It is also treated as the **host** account: host-only chat commands (`!game`, `!mode`,
`!rounds`, `!skip`, `!solution`) only work from that username.

Usernames work with or without the leading `@`.

---

## 3. What to launch first: TikTok LIVE Studio or the bridge?

Either order works, but this is the smoothest sequence:

1. **Start the bridge first** (this starts the game + overlay server):

   ```
   .venv\Scripts\python.exe bridge.py --user @your_username --game chess
   ```

   It prints:
   ```
   overlay: http://localhost:8000/   websocket: ws://localhost:8765   game: chess
   ```
   While you are not live it prints `@your_username is not live - retrying in 60s` and keeps
   retrying every 60 seconds. Nothing crashes or exits - this is expected.

2. **Load the overlay in OBS** (Browser Source: `http://localhost:8000/`) and check the layout.
   The page is already live on localhost, even before your TikTok stream starts.

3. **Start your LIVE** in TikTok LIVE Studio (or the TikTok app). Within about 60 seconds the
   bridge connects and the overlay status changes to `LIVE connected (room ...)`.

Starting TikTok LIVE Studio first also works: the bridge will connect as soon as it starts.
If the live ends, the bridge stays alive (`disconnected - retrying in 10s`) and reconnects
automatically when you go live again. You can switch games live from the overlay's
**🎮 Games** menu; no restart needed.

---

## 4. Run it

### Overlay mode (OBS) - `bridge.py`

```
# live (connect to your TikTok LIVE)
.venv\Scripts\python.exe bridge.py --user @your_username

# pick a starting game / round count / round mode
.venv\Scripts\python.exe bridge.py --user @your_username --game chess --rounds 20 --mode speed
.venv\Scripts\python.exe bridge.py --user @your_username --game shellgame

# demo - simulated viewers/gifts/likes, no live needed
.venv\Scripts\python.exe bridge.py --demo
```

Options:

- `--user @your_username` - TikTok account to watch (default from `TIKTOK_USER`, else `@your_username`)
- `--game trivia|triviaplus|guessword|chess|shellgame|boss` - starting game (default `trivia`)
- `--rounds N` - rounds per match for the chat games (default `20`)
- `--mode speed|timed` - `speed` = first correct answer ends the round; `timed` = round runs to 0
- `--http-port 8000` - overlay HTTP port
- `--ws-port 8765` - overlay WebSocket port
- `--demo` - simulate events instead of connecting to a live

### OBS setup

Add a **Browser Source** with:

- URL: `http://localhost:8000/`
- Width/Height: `1080 x 1920` (portrait) or `1920 x 1080` (landscape)

Overlay URL options:

- Default in OBS: transparent background.
- `?bg=dark` or `?bg=green` - solid background for previewing in a normal browser
  (in a normal browser the dark background is used automatically when not in OBS).
- `?bg=0` - force transparent background.
- `?switcher=0` - hide the game switcher (for the final stream view).
- `?ws=8765` - connect to a different WebSocket port.

Overlay layout (desktop):
- Left column: TOP GUESSERS (or boss stats), TOP GIFTERS, TOP LIKERS, HYPE bar, game switcher.
- Center: the current game (question, board, boss, etc.).
- Right column: recent guesses and event toasts.
- Under the game switcher, each menu entry has a short tooltip explaining the game.

On narrow screens / phones the overlay stacks into one scrollable column.

### Terminal mode - `game.py`

```
.venv\Scripts\python.exe game.py --user @your_username
.venv\Scripts\python.exe game.py --user @your_username --game boss
.venv\Scripts\python.exe game.py --demo --seconds 30
```

Options: `--user`, `--game`, `--rounds`, `--mode`, `--demo`, `--seconds N`.

---

## 5. How each game works

### Live demo archive (static page, works on GitHub Pages)

Open the arcade page to watch every game's overlay demo in your browser with simulated viewers -
no Python server or TikTok connection required:

- Local: `http://localhost:8000/arcade.html`
- GitHub Pages: `https://eltonaguiar.github.io/TiktokLiveGamesFramework/overlay/arcade.html`
  (root `index.html` redirects there)
- Single game demo: `http://localhost:8000/index.html?demo=<trivia|triviaplus|guessword|chess|shellgame|boss>`

The demos are driven by `overlay/demo.js`, a browser mirror of the Python game state machines.
Each game section on the arcade page also explains what differs when you host it for real on TikTok
LIVE (Python bridge, TikTokLive events, OBS / LIVE Studio source).


### Trivia (`trivia`)
- Overlay shows a math question (`a + b = ?`).
- Viewers type the number in chat. Correct answer scores; wrong guesses appear in RECENT GUESSES.
- Scoring: base points + speed bonus (up to 5, decreasing over 30s) + like bonus
  (+1 point per 5 likes in the round, capped at +10).
- `speed` mode: first correct answer ends the round. `timed` mode: everyone can keep guessing
  until the 30s timer runs out.
- A match is `--rounds` rounds (default 20); the leaderboard resets after a match.

### Trivia+ (`triviaplus`)
- Same as Trivia, plus streaks: a correct answer is worth `1 + floor(streak / 3)` base points.
- A wrong guess resets your streak.

### Guess Word (`guessword`)
- The secret word is shown masked (`a _ _ l e`). Type guesses in chat.
- Each gift reveals one hidden letter (3 hints per word).
- Host can use `!hint`, `!skip`, `!word`.

### Chess (`chess`)
- A mate-in-1 position is generated; type the mating move in chat.
- Accepted forms: `Nxf6#`, `Nxf6`, `nxf6`, `f6` (destination only), `Qxf1`, `O-O`, `e8=Q`,
  `e8Q`, `e2e4` (coordinates). Case-insensitive, `#` optional, `x` optional.
- After checkmate the winning position is held on screen for 8 seconds before the next puzzle.
- Gifts reveal which piece to move (hints); `!notation` shows a notation cheat sheet.

### Shell Game (`shellgame`)
- A 3D game-show stage with three metallic cups and a glowing prize gem.
- Round flow: **reveal** (the prize cup lifts for 2s) -> **shuffle** (10 swaps, 0.45s each) ->
  **guessing** (10s) -> **result** (4s) -> next round.
- Viewers type `1`, `2`, `3` (or `left` / `middle` / `right`, `a` / `b` / `c`) in chat to pick a
  cup. One guess per viewer per round.
- Scoring: 100 base points + speed bonus (up to +20, linear over the 10s window) + like bonus
  (+1 per 5 likes sent during the round, max +10).
- Gifts make the prize gem flash briefly as a hint for everyone (and count on TOP GIFTERS);
  likes count on TOP LIKERS.
- **Skins and role-play variants** (`overlay/shell_game.html`):
  - Skins: `neon` (bright arcade, default), `backalley` (dim, shady dealer with speech-synthesis
    voice + SFX), `noir` (near-monochrome detective), `ballpark` (dim night stadium) and
    `moonlight` (soft blue night).
  - Covers: `shells` and `gloves` (procedural 3D baseball gloves), or `auto` to rotate per round.
  - Prize: `coin`, `pearl`, `diamond`, or `auto` to rotate per round.
  - URL params (standalone or main overlay):
    `?skin=backalley&covers=gloves&prize=coin` (add `audio=0` to mute; add `shellopts=1` to the
    main overlay to show the skin/covers/prize/sound chooser on screen, e.g.
    `http://localhost:8000/?skin=backalley&shellopts=1`).
  - In the demo archive and main overlay, the chooser is shown automatically in `?demo=` mode.
    Audio uses WebAudio for SFX and `speechSynthesis` for the dealer's voice (browser autoplay
    rules may require one click; `M` toggles sound).
- The 3D view is `overlay/shell_game.html` (Three.js 0.170, procedural geometry only, no
  external images/models). Inside the main overlay it runs as an embedded view; it can also run
  standalone:
  - `http://localhost:8000/shell_game.html?ws=8765` - follows the bridge's Shell Game state
  - `http://localhost:8000/shell_game.html?demo=1&bg=dark` - standalone demo loop (no bridge)
  - `http://localhost:8000/shell_game.html?demo=1&bg=dark&skin=backalley&covers=gloves&prize=coin`
    - demo with a specific skin / cover / prize

### Boss (`boss`)
- Gifts deal damage: `damage = diamonds x combo x level` (x2 during FEVER).
- Likes fill the hype bar; a full bar triggers FEVER (x2 damage for 30s).
- First 30 likes from a viewer drop diamonds, each worth +2% gift power (max +100%).
- 25 roses trigger a ROSE STORM (bonus damage).
- Chat `123` heals the boss by 5% (anyone can do it - part of the game).
- Boss defeated -> next boss, level up, tougher boss.

---

## 6. Chat commands

Viewer commands (everyone):

| Command | Effect |
|---|---|
| `!top` | current leader |
| `!q` | repeat the current question / puzzle |
| `!likes` (Trivia) | your round likes and bonus points |
| `!word` / `!hints` (Guess Word) | masked word / hints left |
| `!hp` / `!fever` (Boss) | boss HP / hype bar |
| `!scoreboard` | toggle the Top Guessers board |
| `!notation` (Chess) | toggle the chess notation cheat sheet |
| `!game` | list games and the current one |

Host-only commands (only from the `--user` account):

| Command | Effect |
|---|---|
| `!game <name>` | switch game (`trivia`, `triviaplus`, `guessword`, `chess`, `boss`) |
| `!mode <speed\|timed>` | change round mode (Trivia / Chess) |
| `!rounds <N>` | change rounds per match |
| `!hint` (Guess Word) | reveal a letter |
| `!skip` | skip the current word / puzzle / round (Shell Game jumps to the reveal) |
| `!new` (Shell Game) | start a new round |
| `!solution` (Chess) | reveal the mating move |

Gifts in Guess Word / Chess reveal hints (letter / piece to move) and are also tracked on the
TOP GIFTERS leaderboard in every game.

---

## 7. Game switcher (overlay)

Click **🎮 Games ▾** at the bottom-left of the overlay (desktop layout) to switch games or toggle
the scoreboard / notation menu without restarting the bridge. Each item has a tooltip under it:

- **Trivia** - math questions, type the answer in chat; likes boost points.
- **Trivia+** - trivia with streaks, 3 in a row earns bonus points.
- **Guess Word** - guess the hidden word; each gift reveals a letter.
- **Chess** - find the mate in 1; type the move in chat (e.g. `Nf6#`).
- **Shell Game** - watch the prize under the cups, follow the shuffle, then type 1, 2 or 3 in chat.
- **Boss** - Gift Boss Battle: gifts damage the boss, likes add power.
- **🏆 Scoreboard** - show or hide the Top Guessers board.
- **📖 Notation** - show or hide the chess notation cheat sheet.

---

## 8. Project files

| File | Purpose |
|---|---|
| `game.py` | Boss game, TikTok LIVE event handlers, terminal UI, shared constants |
| `games_extra.py` | Trivia, Trivia+, Guess Word, Chess game classes |
| `bridge.py` | HTTP + WebSocket bridge that serves the overlay and switches games |
| `overlay/index.html` | OBS browser-source overlay (HTML/CSS/JS, no build step) |
| `overlay/shell_game.html` | 3D Three.js Shell Game view (standalone or embedded in the overlay) |
| `overlay/arcade.html` | Static archive page with live demos for all 6 games + hosting notes |
| `overlay/demo.js` | Browser-side demo simulator used by `?demo=<game>` |
| `index.html` | GitHub Pages landing redirect to `overlay/arcade.html` |
| `tests/test_shell_game.py` | Shell Game unit tests (`.venv/Scripts/python.exe tests/test_shell_game.py`) |
| `requirements.txt` | Python dependencies |

---

## 9. Notes / limits

- Your account must be LIVE for gifts/likes/comments to arrive; offline the bridge waits and
  retries every 60s.
- This listens to the LIVE only - it never sends messages or interacts with TikTok on your
  behalf.
- Not affiliated with TikTok. Use at your own risk and follow TikTok's rules.
- `--demo` simulates viewers, so you can test the overlay without going live.
