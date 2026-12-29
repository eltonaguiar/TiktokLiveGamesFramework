"""TikTok LIVE gift game - "Gift Boss Battle".

Completely free: anonymous TikTok LIVE connection (no login, no paid APIs),
all rendering local. Viewers fight a boss with gifts and likes.

    python game.py --user @your_username   # connect to your live and play
    python game.py --demo          # simulate events locally (no live needed)
    python game.py --demo --seconds 6
"""
from __future__ import annotations

import argparse
import asyncio
import os
import random
import time
from collections import Counter, deque

from rich.align import Align
from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

USER = os.environ.get("TIKTOK_USER", "@your_username")
BOSSES = ["Cactus King", "Gift Goblin", "Hype Hydra", "Diamond Dragon", "Combo Kraken"]
BOSS_EMOJI = ["🌵", "🎁", "🐍", "🐉", "🦑"]
FEVER_SECONDS = 30
FEVER_MULT = 2
ROSE_STORM_EVERY = 25      # roses needed for one ROSE STORM
ROSE_STORM_DAMAGE = 200    # base bonus damage per storm (x level)
LIKE_DIAMOND_LIMIT = 30    # a viewer's first N likes drop a diamond...
POWER_PER_DIAMOND = 0.02   # ...each worth +2% gift damage
POWER_CAP = 1.0           # up to +100%
RECENT_LIKE_SECONDS = 60  # "recent likes" window shown next to each liker
CHUNK_WINDOW = 3.0        # likes closer than this form one answer chunk (trivia)
GAMES = ("trivia", "triviaplus", "guessword", "chess", "shellgame", "boss")
DEFAULT_ROUNDS = 20

from games_extra import GuessWord, TriviaGame, TriviaPlus, make_game, set_host  # noqa: E402


class Game:
    def __init__(self) -> None:
        self.level = 1
        self.boss_idx = 0
        self.boss_max = 500
        self.boss_hp = 500
        self.hype = 0
        self.hype_max = 1000
        self.fever_until = 0.0
        self.gifters: Counter[str] = Counter()
        self.likers: Counter[str] = Counter()
        self.viewers = 0
        self.rose_petals = 0
        self.storms = 0
        self.power = 0.0
        self.diamond_drops = 0
        self.like_events: deque[tuple[float, str, int]] = deque()
        self.total_diamonds = 0
        self.log: deque[str] = deque(maxlen=7)
        self.status = "connecting..."

    # -- state ---------------------------------------------------------
    @property
    def boss_name(self) -> str:
        return BOSSES[self.boss_idx % len(BOSSES)]

    @property
    def boss_emoji(self) -> str:
        return BOSS_EMOJI[self.boss_idx % len(BOSS_EMOJI)]

    @property
    def fever(self) -> bool:
        return time.time() < self.fever_until

    def add_log(self, s: str) -> None:
        self.log.appendleft(s)

    def _damage(self, amount: int) -> None:
        """Apply damage and handle the boss kill in one place."""
        self.boss_hp -= amount
        if self.boss_hp <= 0:
            self.add_log(f"[bold green]{self.boss_name} defeated! Level {self.level + 1}[/]")
            self.level += 1
            self.boss_idx += 1
            self.storms = 0
            self.rose_petals = 0
            self.power = 0.0
            self.boss_max = int(self.boss_max * 1.35)
            self.boss_hp = self.boss_max

    def on_gift(self, user: str, name: str, diamonds: int, repeat: int = 1) -> None:
        diamonds = max(1, diamonds)
        dmg = diamonds * max(1, repeat) * self.level
        if self.fever:
            dmg *= FEVER_MULT
        dmg = int(round(dmg * (1 + self.power)))
        self.gifters[user] += diamonds * max(1, repeat)
        self.total_diamonds += diamonds * max(1, repeat)
        self._damage(dmg)
        self.add_log(f"{user} sent {name} x{repeat} -> {dmg} dmg")
        if "rose" in name.lower():
            self.rose_petals += max(1, repeat)
            while self.rose_petals >= ROSE_STORM_EVERY:
                self.rose_petals -= ROSE_STORM_EVERY
                storm = ROSE_STORM_DAMAGE * self.level
                self._damage(storm)
                self.storms += 1
                self.add_log(f"[bold red]ROSE STORM![/] 🌹 {user} -{storm} dmg")

    def on_like(self, user: str, count: int = 1) -> None:
        n = max(1, count)
        self.likers[user] += n
        now = time.time()
        self.like_events.append((now, user, n))
        while self.like_events and self.like_events[0][0] < now - RECENT_LIKE_SECONDS:
            self.like_events.popleft()
        if self.likers[user] <= LIKE_DIAMOND_LIMIT:
            # a viewer's first 30 likes: a diamond falls and powers up the fight
            self.power = min(POWER_CAP, self.power + POWER_PER_DIAMOND)
            self.diamond_drops += 1
        self.hype += max(1, count)
        if self.hype >= self.hype_max:
            self.hype = 0
            self.hype_max = int(self.hype_max * 1.2)
            self.fever_until = time.time() + FEVER_SECONDS
            self.add_log(f"[bold magenta]FEVER! x2 damage for {FEVER_SECONDS}s[/]")

    def recent_likes(self) -> Counter[str]:
        cutoff = time.time() - RECENT_LIKE_SECONDS
        c: Counter[str] = Counter()
        for ts, u, n in self.like_events:
            if ts >= cutoff:
                c[u] += n
        return c

    def set_viewers(self, n: int) -> None:
        self.viewers = max(0, int(n))

    def tick(self) -> None:
        """Time-based updates; the boss game has none."""

    HEAL_FRACTION = 0.05

    def on_chat(self, user: str, text: str) -> str | None:
        """Handle one chat line. '123' heals the boss (anyone, creator included)."""
        if text.strip() == "123":
            heal = max(1, round(self.boss_max * self.HEAL_FRACTION))
            before = self.boss_hp
            self.boss_hp = min(self.boss_max, self.boss_hp + heal)
            return f"{user} said 123 -> +{self.boss_hp - before} hp"
        reply = self.command(text)
        return f"! {reply}" if reply else None

    def command(self, text: str) -> str | None:
        cmd = text.strip().lower()
        if cmd == "!hp":
            return f"boss {max(0, self.boss_hp)}/{self.boss_max} hp, level {self.level}"
        if cmd == "!top":
            if not self.gifters:
                return "no gifters yet"
            u, d = self.gifters.most_common(1)[0]
            return f"top gifter: {u} ({d} diamonds)"
        if cmd == "!fever":
            return "FEVER active" if self.fever else f"hype {self.hype}/{self.hype_max}"
        return None

    # -- render --------------------------------------------------------
    def render(self) -> Panel:
        hp = max(0, min(self.boss_hp, self.boss_max))
        boss_line = Text(f"🧔⚔️ {self.boss_emoji} LV {self.level}  {self.boss_name}", style="bold yellow")
        hp_bar = ProgressBar(total=self.boss_max, completed=hp, width=46,
                             complete_style="red", finished_style="green")
        hp_text = Text(f"{hp}/{self.boss_max} hp", style="dim")
        hype_line = Text.assemble(
            ("HYPE ", "bold magenta"),
            (f"{self.hype}/{self.hype_max}", ""),
            ("  FEVER x2!" if self.fever else "", "bold magenta"),
        )
        hype_bar = ProgressBar(total=self.hype_max, completed=min(self.hype, self.hype_max),
                               width=40, complete_style="magenta")
        top = Table.grid(padding=(0, 2))
        top.add_column(justify="left")
        top.add_column(justify="right")
        top.add_row(Text(f"status: {self.status}   viewers: {self.viewers}   power: +{int(self.power*100)}%", style="dim"),
                    Text(f"diamonds: {self.total_diamonds}", style="cyan"))
        lb = Table(title="top gifters", box=None, padding=(0, 1))
        lb.add_column("viewer", style="cyan")
        lb.add_column("diamonds", justify="right")
        for u, d in self.gifters.most_common(5):
            lb.add_row(u, str(d))
        lk = Table(title="top likers", box=None, padding=(0, 1))
        lk.add_column("viewer", style="magenta")
        lk.add_column("likes", justify="right")
        lk.add_column(f"last {RECENT_LIKE_SECONDS}s", justify="right", style="dim")
        recent = self.recent_likes()
        for u, d in self.likers.most_common(10):
            lk.add_row(u, str(d), f"+{recent[u]}" if recent.get(u) else "")
        logbox = Table.grid()
        for line in self.log:
            logbox.add_row(Text.from_markup(line))
        return Panel(
            Group(boss_line, hp_bar, hp_text, hype_line, hype_bar, top,
                  lb if self.gifters else Text(""), lk if self.likers else Text(""), logbox),
            title=f"GIFT BOSS BATTLE  {USER}", subtitle="gifts = damage, likes = hype",
            border_style="green" if self.fever else "cyan",
        )


# -- demo mode ---------------------------------------------------------
DEMO_USERS = ["maya_rose", "jd_plays", "lulu_x", "sam_gifts", "kai_99"]
DEMO_GIFTS = [("Rose", 1), ("TikTok", 1), ("Finger Heart", 5), ("Ice Cream Cone", 1),
              ("Donut", 30), ("Galaxy", 1000), ("Universe", 34999)]


async def demo(game, seconds: float) -> None:
    game.status = "DEMO (simulated events)"
    end = time.time() + seconds
    while time.time() < end:
        game.tick()
        await asyncio.sleep(random.uniform(0.15, 0.6))
        game.set_viewers(random.randint(120, 480))
        u = random.choice(DEMO_USERS)
        if hasattr(game, "answer") or hasattr(game, "masked"):
            # chat-answer games: sometimes like, sometimes guess
            if random.random() < 0.4:
                game.on_like(u, random.randint(1, 8))
            else:
                if hasattr(game, "answer"):
                    guess = str(game.answer) if random.random() < 0.6 else str(game.answer + random.choice([-2, -1, 1, 2]))
                else:
                    guess = game.secret if random.random() < 0.5 else random.choice(["cat", "dog", "star"])
                msg = game.on_chat(u, guess)
                if msg: game.add_log(msg)
        elif random.random() < 0.15:
            msg = game.on_chat(u, "123")
            if msg: game.add_log(msg)
        elif random.random() < 0.75:
            name, d = random.choice(DEMO_GIFTS)
            game.on_gift(u, name, d, random.choice([1, 1, 1, 3]))
        else:
            game.on_like(u, random.randint(5, 60))
    game.status = "demo finished"


# -- live mode ---------------------------------------------------------
async def live(game: Game, user: str) -> None:
    from TikTokLive import TikTokLiveClient
    from TikTokLive.events import (CommentEvent, ConnectEvent, DisconnectEvent,
                                   GiftEvent, LikeEvent, RoomUserSeqEvent)

    OFFLINE = {"UserOfflineError", "FailedParseRoomIdError", "UserNotFoundError"}
    while True:
        client = TikTokLiveClient(unique_id=user)

        @client.on(ConnectEvent)
        async def on_connect(event: ConnectEvent) -> None:
            game.status = f"LIVE connected (room {getattr(event, 'room_id', '?')})"
            game.add_log("connected to the live")

        @client.on(DisconnectEvent)
        async def on_disconnect(event: DisconnectEvent) -> None:
            game.status = "disconnected"
            game.add_log("disconnected")

        @client.on(GiftEvent)
        async def on_gift(event: GiftEvent) -> None:
            g = event.gift
            if g is None:
                return
            if getattr(event, "streaking", False):
                return  # combo in progress; the final event carries the total
            name = getattr(g, "gift_name", None) or getattr(g, "name", "gift")
            diamonds = int(getattr(g, "diamond_count", 0) or 0)
            repeat = int(getattr(event, "repeat_count", 1) or 1)
            who = getattr(event.user, "unique_id", "viewer")
            game.on_gift(who, name, diamonds, repeat)

        @client.on(LikeEvent)
        async def on_like(event: LikeEvent) -> None:
            count = int(getattr(event, "count", 1) or getattr(event, "like_count", 1) or 1)
            game.on_like(getattr(event.user, "unique_id", "viewer"), count)

        @client.on(RoomUserSeqEvent)
        async def on_room_users(event: RoomUserSeqEvent) -> None:
            # this TikTok model has no viewer_count field; total_user is the viewer total
            n = getattr(event, "total_user", 0) or 0
            game.set_viewers(int(n))

        @client.on(CommentEvent)
        async def on_comment(event: CommentEvent) -> None:
            text = getattr(event, "comment", "") or ""
            who = getattr(event.user, "unique_id", "viewer")
            msg = game.on_chat(who, text)
            if msg:
                game.add_log(msg)

        task = asyncio.create_task(client.connect())
        try:
            while not task.done():
                await asyncio.sleep(0.25)
            exc = task.exception()
        finally:
            try:
                await client.disconnect()
            except Exception:
                pass
            task.cancel()
        if exc is None:
            # stream ended / disconnected cleanly: stay alive and wait for the next live
            game.status = "disconnected - retrying in 10s"
            await asyncio.sleep(10)
            continue
        offline = isinstance(exc, ValueError) or type(exc).__name__ in OFFLINE
        if offline:
            game.status = f"{user} is not live - retrying in 60s"
            game.add_log(f"offline ({type(exc).__name__}) - retrying in 60s")
            await asyncio.sleep(60)
            continue
        game.status = f"connection error: {exc}"
        return


async def run(args: argparse.Namespace) -> None:
    global USER
    USER = args.user
    set_host(args.user)
    game = make_game(args.game, rounds=args.rounds, mode=args.mode) if args.game != "boss" else Game()
    if game is None:
        game = Game()
    with Live(game.render(), refresh_per_second=4) as ui:
        if args.demo:
            job = asyncio.create_task(demo(game, args.seconds or 20))
        else:
            job = asyncio.create_task(live(game, args.user))
        try:
            while not job.done():
                game.tick()
                ui.update(game.render())
                await asyncio.sleep(0.25)
            ui.update(game.render())
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass
        finally:
            job.cancel()
            try:
                await job
            except (asyncio.CancelledError, Exception):
                pass


def main() -> None:
    ap = argparse.ArgumentParser(description="TikTok LIVE game pack")
    ap.add_argument("--user", default=USER, help=f"TikTok account (default {USER})")
    ap.add_argument("--game", choices=list(GAMES), default="trivia", help="which game (default trivia)")
    ap.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS,
                     help=f"rounds per match (default {DEFAULT_ROUNDS}; trivia/games use it)")
    ap.add_argument("--mode", choices=["speed", "timed"], default="speed",
                    help="round mode: speed = first correct answer ends the round; timed = round runs to 0")
    ap.add_argument("--demo", action="store_true", help="simulate events, no live needed")
    ap.add_argument("--seconds", type=float, default=0, help="auto-stop after N seconds (demo/tests)")
    args = ap.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()