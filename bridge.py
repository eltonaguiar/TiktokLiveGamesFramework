"""Web overlay bridge for Gift Boss Battle.

Serves overlay/index.html over HTTP and pushes game state/events over WebSocket,
so the browser overlay is a pure view of the same Game handlers as the terminal UI.

    python bridge.py --user @your_username   # connect to your live
    python bridge.py --demo           # simulated gifts/likes
    # then open http://localhost:8000/  (OBS: Browser Source, transparent bg)
    # add ?bg=1 to the URL for a dark background while testing locally
"""
from __future__ import annotations

import argparse
import asyncio
import functools
import http.server
import json
import random
import threading
from pathlib import Path

import websockets

from game import DEMO_GIFTS, DEMO_USERS, GAMES, ROSE_STORM_EVERY, USER, Game, make_game, live
import games_extra
from games_extra import set_host

ROOT = Path(__file__).resolve().parent
CLIENTS: set = set()


class BridgeGame(Game):
    """Boss game with overlay events; same rules as the terminal game."""

    def __init__(self) -> None:
        super().__init__()
        self.events: list[dict] = []
        self.leader_gifter: str | None = None

    def on_gift(self, user: str, name: str, diamonds: int, repeat: int = 1) -> None:
        lvl0 = self.level
        storms0 = self.storms
        super().on_gift(user, name, diamonds, repeat)
        self.events.append({"type": "gift", "user": user, "name": name,
                            "diamonds": max(1, diamonds) * max(1, repeat)})
        if self.storms > storms0:
            self.events.append({"type": "storm", "count": self.storms - storms0})
        if self.level > lvl0:
            self.events.append({"type": "levelup", "level": self.level})
        top = self.gifters.most_common(1)
        if top and top[0][0] != self.leader_gifter:
            self.leader_gifter = top[0][0]
            self.events.append({"type": "lead", "user": top[0][0], "score": top[0][1]})
        del self.events[:-200]  # no client connected? don't grow without bound

    def on_like(self, user: str, count: int = 1) -> None:
        fever0 = self.fever
        drops0 = self.diamond_drops
        super().on_like(user, count)
        if self.diamond_drops > drops0:
            self.events.append({"type": "diamond", "count": self.diamond_drops - drops0})
        if self.fever and not fever0:
            self.events.append({"type": "fever"})

    def on_chat(self, user: str, text: str) -> str | None:
        hp0 = self.boss_hp
        msg = super().on_chat(user, text)
        if msg and (self.boss_hp > hp0 or text.strip() == "123"):
            self.events.append({"type": "heal", "user": user, "hp": self.boss_hp - hp0})
        return msg

    def snapshot(self) -> dict:
        recent = self.recent_likes()
        return {"type": "state", "game": "boss",
                "hp": max(0, self.boss_hp), "max": self.boss_max,
                "level": self.level, "boss": self.boss_name, "emoji": self.boss_emoji,
                "hype": self.hype, "hype_max": self.hype_max, "fever": self.fever,
                "gifters": self.gifters.most_common(10),
                "likers": [[u, tot, recent.get(u, 0)] for u, tot in self.likers.most_common(10)],
                "viewers": self.viewers, "roses": self.rose_petals, "rose_need": ROSE_STORM_EVERY,
                "power": round(self.power, 3),
                "diamonds": self.total_diamonds,
                "status": self.status}


class Active:
    """Game switcher: every event is forwarded to the currently selected game."""

    def __init__(self, name: str = "trivia", rounds: int = 20, mode: str = "speed") -> None:
        self._game = None
        self.rounds = rounds
        self.mode = mode
        self.switch(name)

    def switch(self, name: str) -> bool:
        name = (name or "").strip().lower()
        prev_status = getattr(self._game, "status", None) if self._game is not None else None
        if name == "boss":
            self.name = name
            self._game = BridgeGame()
        else:
            g = make_game(name, rounds=getattr(self, "rounds", 20), mode=getattr(self, "mode", "speed"))
            if g is None:
                return False
            self.name = name
            self._game = g
        # keep the live connection status - the new game starts as "connecting..."
        if prev_status and prev_status != "connecting...":
            self._game.status = prev_status
        return True

    def __getattr__(self, attr):
        return getattr(self._game, attr)

    def __setattr__(self, attr, value):
        # forward state writes (status, ...) to the active game, not the proxy -
        # otherwise a write shadows __getattr__ and snapshot() never sees it
        if attr in ("_game", "name", "rounds", "mode"):
            object.__setattr__(self, attr, value)
        else:
            setattr(self._game, attr, value)

    def on_chat(self, user: str, text: str) -> str | None:
        t = text.strip().lower()
        if t == "!game" or t.startswith("!game "):
            parts = t.split()
            if len(parts) == 1:
                return "games: " + ", ".join(GAMES) + f" (current: {self.name})"
            if user.strip().lower().lstrip("@") != games_extra.HOST_ID:
                return "only the host can switch the game"
            if self.switch(parts[1]):
                return f"switched to {self.name}"
            return "unknown game - choose: " + ", ".join(GAMES)
        msg = self._game.on_chat(user, text)
        try:  # debug trail: every chat line the bridge sees
            with open("chatlog.txt", "a", encoding="utf-8") as f:
                f.write(f"[{self.name}] {user}\t{text[:200]!r}\n")
        except OSError:
            pass
        return msg


ACTIVE = Active()


class OverlayHandler(http.server.SimpleHTTPRequestHandler):
    """Static overlay + /control?game=<name> endpoint for the switcher."""

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/control"):
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            name = (q.get("game") or [""])[0]
            ok = ACTIVE.switch(name) if name else False
            body = json.dumps({"ok": ok, "game": ACTIVE.name if ok else None}).encode()
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, fmt, *args):  # quieter console
        pass


def serve_http(port: int) -> http.server.ThreadingHTTPServer:
    handler = functools.partial(OverlayHandler, directory=str(ROOT / "overlay"))
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


async def ws_handler(ws) -> None:
    CLIENTS.add(ws)
    try:
        await ws.send(json.dumps(ACTIVE.snapshot()))
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            if msg.get("cmd") == "switch":
                ACTIVE.switch(msg.get("game", ""))
            elif msg.get("cmd") == "move":
                move = str(msg.get("uci") or msg.get("san") or "").strip()
                if move:
                    ACTIVE.on_chat(games_extra.HOST_ID, move)
            elif msg.get("cmd") == "guess":
                pos = msg.get("pos")
                if isinstance(pos, int) and 0 <= pos <= 2:
                    ACTIVE.on_chat(games_extra.HOST_ID, str(pos + 1))
            elif msg.get("cmd") in ("scoreboard", "notation"):
                ACTIVE.on_chat(games_extra.HOST_ID, "!" + msg["cmd"])
    except websockets.ConnectionClosed:
        pass
    finally:
        CLIENTS.discard(ws)


async def broadcast() -> None:
    last = ""
    while True:
        await asyncio.sleep(0.2)
        ACTIVE.tick()
        while ACTIVE.events:
            msg = json.dumps(ACTIVE.events.pop(0))
            if CLIENTS:
                await asyncio.gather(*(c.send(msg) for c in list(CLIENTS)), return_exceptions=True)
        snap = ACTIVE.snapshot()
        blob = json.dumps(snap)
        if blob != last and CLIENTS:
            last = blob
            await asyncio.gather(*(c.send(blob) for c in list(CLIENTS)), return_exceptions=True)


async def demo_forever(seconds: float) -> None:
    ACTIVE.status = "DEMO (simulated events)"
    end = asyncio.get_event_loop().time() + seconds if seconds else None
    while end is None or asyncio.get_event_loop().time() < end:
        await asyncio.sleep(random.uniform(0.2, 0.8))
        ACTIVE.set_viewers(random.randint(120, 480))
        u = random.choice(DEMO_USERS)
        if hasattr(ACTIVE, "prize_cup"):
            if random.random() < 0.55:
                ACTIVE.on_chat(u, str(random.randint(1, 3)))
            elif random.random() < 0.7:
                ACTIVE.on_like(u, random.randint(1, 8))
            else:
                name, d = random.choice(DEMO_GIFTS)
                ACTIVE.on_gift(u, name, d, random.choice([1, 1, 3]))
            continue
        if hasattr(ACTIVE, "answer") or hasattr(ACTIVE, "masked"):
            if random.random() < 0.4:
                ACTIVE.on_like(u, random.randint(1, 8))
            else:
                if hasattr(ACTIVE, "answer"):
                    guess = str(ACTIVE.answer) if random.random() < 0.6 else str(ACTIVE.answer + random.choice([-2, -1, 1, 2]))
                else:
                    guess = ACTIVE.secret if random.random() < 0.5 else random.choice(["cat", "dog", "star"])
                msg = ACTIVE.on_chat(u, guess)
                if msg: ACTIVE.add_log(msg)
        elif random.random() < 0.15:
            msg = ACTIVE.on_chat(u, "123")
            if msg: ACTIVE.add_log(msg)
        elif random.random() < 0.75:
            name, d = random.choice(DEMO_GIFTS)
            ACTIVE.on_gift(u, name, d, random.choice([1, 1, 1, 3]))
        else:
            ACTIVE.on_like(u, random.randint(5, 60))
    ACTIVE.status = "demo finished"


async def main(args: argparse.Namespace) -> None:
    set_host(args.user)
    ACTIVE.rounds = args.rounds
    ACTIVE.mode = args.mode
    ACTIVE.switch(args.game)
    serve_http(args.http_port)
    print(f"overlay: http://localhost:{args.http_port}/   websocket: ws://localhost:{args.ws_port}   game: {args.game}")
    async with websockets.serve(ws_handler, None, args.ws_port):
        game_task = asyncio.create_task(demo_forever(args.demo_seconds) if args.demo
                                        else live(ACTIVE, args.user))
        bcast = asyncio.create_task(broadcast())
        try:
            await game_task
        finally:
            bcast.cancel()
            if args.demo and args.demo_seconds:
                await asyncio.sleep(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="TikTok LIVE game overlay bridge")
    ap.add_argument("--user", default=USER, help=f"TikTok account to watch, e.g. @your_username (default {USER})")
    ap.add_argument("--game", choices=list(GAMES), default="trivia")
    ap.add_argument("--rounds", type=int, default=20, help="rounds per match for the chat games (default 20)")
    ap.add_argument("--mode", choices=["speed", "timed"], default="speed",
                    help="round mode: speed = first correct answer ends the round; timed = round runs to 0")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--demo-seconds", type=float, default=0, help="0 = run until Ctrl-C")
    ap.add_argument("--http-port", type=int, default=8000)
    ap.add_argument("--ws-port", type=int, default=8765)
    a = ap.parse_args()
    asyncio.run(main(a))
