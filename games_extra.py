"""Chat-answered games for the TikTok LIVE overlay.

Each class implements the switcher interface used by bridge.py / game.py:
    __init__(rounds=20), on_gift, on_like, on_chat, tick, set_viewers, snapshot, render, add_log

Games
- TriviaGame ("trivia"): basic math (a + b). The question is shown on the overlay; viewers
  (host included) TYPE THE ANSWER IN CHAT. Likes sent during a round feed that viewer's
  round-likes and amplify the points earned when they guess right: +1 point per
  LIKES_PER_BONUS likes (cap BONUS_CAP). A match is `rounds` rounds (default 20,
  `--rounds N` or host chat `!rounds N`); the leaderboard resets when a match ends.
- TriviaPlus ("triviaplus"): TriviaGame + streaks; a correct answer is worth 1 + floor(streak/3)
  base points (streak resets on a wrong guess).
- GuessWord ("guessword"): the secret word is shown masked ("a _ _ l e"); viewers (host
  included) type guesses in chat; a gift reveals a hidden letter (3 hints per word);
  host chat commands `!hint`, `!skip`, `!word`; a match is `rounds` words.

Common chat commands: !top, !q, !likes, !rounds [N] (host only to change), !word, !hints.
"""
from __future__ import annotations

import os
import random
import re
import time
from collections import Counter, deque

from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

HOST_ID = os.environ.get("TIKTOK_USER", "host").strip().lower().lstrip("@") or "host"


def set_host(user: str) -> None:
    """Set which TikTok username is allowed to use host-only chat commands."""
    global HOST_ID
    HOST_ID = (user or "").strip().lower().lstrip("@") or "host"
LIKES_PER_BONUS = 5      # every 5 likes in the round = +1 point on a correct guess
BONUS_CAP = 10           # max bonus points from likes in one round
SPEED_BONUS_MAX = 5      # fastest answer gets this many extra points...
SPEED_WINDOW = 30.0      # ...linear decay to 0 over this many seconds
ROUND_SECONDS = 30       # each round lasts this long; everyone can guess during it
DEFAULT_ROUNDS = 20
MODES = ("speed", "timed")
DEFAULT_MODE = "speed"    # speed: first correct answer ends the round; timed: round runs to 0, all can guess

# Shell game timing / scoring
SHELL_REVEAL_SECONDS = 2.0
SHELL_SWAP_SECONDS = 0.45
SHELL_SWAPS = 10
SHELL_GUESS_SECONDS = 10.0
SHELL_RESULT_SECONDS = 4.0
SHELL_BASE_POINTS = 100
SHELL_SPEED_MAX = 20
SHELL_POS_WORDS = {"1": 0, "2": 1, "3": 2, "left": 0, "middle": 1, "center": 1, "right": 2,
                    "a": 0, "b": 1, "c": 2}

WORDS = ["apple", "brain", "candy", "dragon", "eagle", "flash", "glimmer",
         "harvest", "ivory", "jewel", "kiosk", "lantern", "melon", "notch",
         "orange", "pearl", "queen", "raven", "star", "tiger"]


def _lead_event(game) -> None:
    """Emit a 'lead' event when the leaderboard leader changes."""
    if not game.scores:
        return
    top = game.scores.most_common(1)[0][0]
    if top != game.leader:
        game.leader = top
        game.events.append({"type": "lead", "user": top, "score": game.scores[top]})


class TriviaGame:
    """Basic math trivia answered by typing the number in chat (likes add bonus points)."""

    game_key = "trivia"
    title = "MATH TRIVIA"

    def __init__(self, rounds: int = DEFAULT_ROUNDS, mode: str = DEFAULT_MODE) -> None:
        self.rounds_total = max(1, int(rounds or DEFAULT_ROUNDS))
        self.mode = mode if mode in MODES else DEFAULT_MODE
        self.status = "connecting..."
        self.viewers = 0
        self.scores: Counter[str] = Counter()
        self.likers: Counter[str] = Counter()
        self.gifters: Counter[str] = Counter()
        self.events: list[dict] = []
        self.log: deque[str] = deque(maxlen=7)
        self.recent: deque[dict] = deque(maxlen=8)
        self.round_likes: Counter[str] = Counter()
        self.match = 1
        self.round = 0
        self.leader: str | None = None
        self.show_scores = True
        self.round_start = time.time()
        self.round_ends = self.round_start + ROUND_SECONDS
        self.solved: set[str] = set()
        self.last_award = {"points": 0, "speed": 0, "like_bonus": 0}
        self._new_round()

    # -- rounds ----------------------------------------------------------
    def _new_round(self) -> None:
        a, b = random.randint(1, 20), random.randint(1, 20)
        self.question = f"{a} + {b}"
        self.answer = a + b
        self.round += 1
        self.round_likes.clear()
        self.round_start = time.time()
        self.round_ends = self.round_start + ROUND_SECONDS
        self.solved: set[str] = set()

    def _finish_round(self) -> None:
        if self.round >= self.rounds_total:
            winner = self.scores.most_common(1)
            wu, ws = (winner[0][0], winner[0][1]) if winner else (None, 0)
            self.events.append({"type": "match_end", "winner": wu, "score": ws,
                                "top": self.scores.most_common(10)})
            self.add_log(f"match {self.match} over! winner: {wu or 'nobody'} ({ws})")
            self.match += 1
            self.round = 0
            self.scores.clear()
            self.streaks = Counter()
            self.leader = None
        self._new_round()

    def _base_points(self, user: str) -> int:
        # streak bonus for TriviaPlus
        streak = getattr(self, "streaks", None)
        if streak:
            return 1 + streak.get(user, 0) // 3
        return 1

    def _award(self, user: str) -> int:
        bonus = min(BONUS_CAP, self.round_likes.get(user, 0) // LIKES_PER_BONUS)
        elapsed = max(0.0, time.time() - self.round_start)
        speed = max(0, int(round(SPEED_BONUS_MAX * max(0.0, 1.0 - elapsed / ROUND_SECONDS))))
        pts = self._base_points(user) + bonus + speed
        self.scores[user] += pts
        self.last_award = {"points": pts, "speed": speed, "like_bonus": bonus}
        _lead_event(self)
        return pts

    # -- events ------------------------------------------------------------
    def on_like(self, user: str, count: int = 1) -> None:
        n = max(1, int(count))
        self.likers[user] += n
        self.round_likes[user] += n

    def on_gift(self, user: str, name: str, diamonds: int, repeat: int = 1) -> None:
        self.gifters[user] += max(1, int(diamonds)) * max(1, int(repeat))  # leaderboard only

    def tick(self) -> None:
        if time.time() >= self.round_ends:
            self.events.append({"type": "round_timeout", "answer": str(self.answer)})
            self.add_log(f"time's up! the answer was {self.answer}")
            self._finish_round()

    def set_viewers(self, n: int) -> None:
        self.viewers = max(0, int(n))

    def add_log(self, s: str) -> None:
        self.log.appendleft(s)

    def on_chat(self, user: str, text: str) -> str | None:
        t = text.strip().lower()
        if not t:
            return None
        if t.startswith("!"):
            return self._command(user, t)
        if t.lstrip("-").isdigit():
            if int(t) == self.answer:
                if user in self.solved:
                    return None  # already scored this round
                pts = self._award(user)
                self.solved.add(user)
                speed = self.last_award["speed"]
                # in timed mode another guess is still possible - hide the number so
                # nobody can copy the correct answer from the overlay
                shown = t if self.mode == "speed" else "•••"
                self.recent.appendleft({"user": user, "text": shown, "ok": True, "points": pts,
                                        "speed": speed})
                self.events.append({"type": "trivia_correct", "user": user, "option": t,
                                    "points": pts, "speed": speed})
                self.add_log(f"{user} answered {t} - correct! +{pts} (speed +{speed})")
                if self.mode == "speed":
                    self._finish_round()
            else:
                self.recent.appendleft({"user": user, "text": t, "ok": False, "points": 0})
                self.events.append({"type": "trivia_wrong", "user": user, "option": t})
            return None
        return None

    def _command(self, user: str, t: str) -> str | None:
        if t == "!top":
            if not self.scores:
                return "no scores yet"
            u, n = self.scores.most_common(1)[0]
            return f"top: {u} ({n})"
        if t == "!q":
            return f"round {self.round}/{self.rounds_total}: {self.question} = ?"
        if t == "!likes":
            lk = self.round_likes.get(user, 0)
            return f"your round likes: {lk} (+{min(BONUS_CAP, lk // LIKES_PER_BONUS)} bonus points)"
        if t.startswith("!scoreboard"):
            self.show_scores = not self.show_scores
            return f"scoreboard {'on' if self.show_scores else 'off'}"
        if t.startswith("!mode"):
            parts = t.split()
            if len(parts) > 1:
                if user.strip().lower().lstrip("@") != HOST_ID:
                    return "only the host can change the mode"
                if parts[1] not in MODES:
                    return f"mode must be one of: {', '.join(MODES)}"
                self.mode = parts[1]
                return f"mode set to {self.mode}"
            return f"mode: {self.mode} (speed = first answer wins the round, timed = round runs to 0)"
        if t.startswith("!rounds"):
            parts = t.split()
            if len(parts) > 1 and parts[1].isdigit():
                if user.strip().lower().lstrip("@") != HOST_ID:
                    return "only the host can change the rounds count"
                self.rounds_total = max(1, int(parts[1]))
                return f"rounds per match set to {self.rounds_total}"
            return f"rounds per match: {self.rounds_total}"
        return None

    # -- output ----------------------------------------------------------------
    def snapshot(self) -> dict:
        return {"type": "state", "game": self.game_key, "title": self.title,
                "question": self.question,
                "round": self.round, "rounds_total": self.rounds_total,
                "match": self.match, "mode": self.mode,
                "time_left": max(0, int(self.round_ends - time.time()) + 1),
                "scores": self.scores.most_common(10),
                "recent": list(self.recent),
                "leader": self.leader,
                "show_scores": self.show_scores,
                "likers": [[u, t, self.round_likes.get(u, 0)]
                            for u, t in self.likers.most_common(10)],
                "gifters": self.gifters.most_common(10),
                "viewers": self.viewers, "status": self.status}

    def render(self) -> Panel:
        head = Text(f"ROUND {self.round}/{self.rounds_total}  -  {self.question} = ?  "
                     f"({max(0, int(self.round_ends - time.time()) + 1)}s)",
                     style="bold yellow")
        hint = Text("type the answer in chat (host too) - speed + likes before your guess = more points",
                     style="dim")
        meta = Text(f"match {self.match}   viewers: {self.viewers}   {self.status}", style="dim")
        board = Table(title="top guessers", box=None, padding=(0, 1))
        board.add_column("viewer", style="cyan")
        board.add_column("points", justify="right")
        for u, n in self.scores.most_common(10):
            board.add_row(u, str(n))
        recents = Table(title="recent guesses", box=None, padding=(0, 1))
        recents.add_column("viewer", style="magenta")
        recents.add_column("said", justify="right")
        recents.add_column("ok", justify="right")
        for r in self.recent:
            recents.add_row(r["user"], str(r["text"]), ("+%d" % r["points"]) if r["ok"] else "x")
        likers = Table(title="top likers (round likes)", box=None, padding=(0, 1))
        likers.add_column("viewer", style="cyan")
        likers.add_column("total", justify="right")
        likers.add_column("this round", justify="right", style="magenta")
        for u, tot in self.likers.most_common(10):
            likers.add_row(u, str(tot), str(self.round_likes.get(u, 0)))
        logbox = Table.grid()
        for line in self.log:
            logbox.add_row(Text.from_markup(line))
        return Panel(Group(head, hint, meta, board, recents, likers, logbox),
                     title=f"{self.title}  {HOST_ID}", border_style="green")


class TriviaPlus(TriviaGame):
    """TriviaGame with streaks: base points = 1 + floor(streak/3)."""

    game_key = "triviaplus"
    title = "TRIVIA PLUS"

    def __init__(self, rounds: int = DEFAULT_ROUNDS, mode: str = DEFAULT_MODE) -> None:
        self.streaks: Counter[str] = Counter()
        super().__init__(rounds=rounds, mode=mode)

    def _award(self, user: str) -> int:
        pts = super()._award(user)
        self.streaks[user] += 1
        if self.streaks[user] >= 3 and self.streaks[user] % 3 == 0:
            self.events.append({"type": "streak", "user": user, "streak": self.streaks[user]})
        return pts

    def on_chat(self, user: str, text: str) -> str | None:
        t = text.strip().lower()
        if t.lstrip("-").isdigit() and int(t) != self.answer:
            self.streaks[user] = 0
        return super().on_chat(user, text)

    def snapshot(self) -> dict:
        s = super().snapshot()
        s["streaks"] = [[u, n] for u, n in self.streaks.most_common(10)]
        return s


class GuessWord:
    """Masked word game: guess the word in chat; gifts reveal letters."""

    game_key = "guessword"
    title = "GUESS THE WORD"

    def __init__(self, rounds: int = DEFAULT_ROUNDS) -> None:
        self.rounds_total = max(1, int(rounds or DEFAULT_ROUNDS))
        self.status = "connecting..."
        self.viewers = 0
        self.scores: Counter[str] = Counter()
        self.likers: Counter[str] = Counter()
        self.gifters: Counter[str] = Counter()
        self.events: list[dict] = []
        self.log: deque[str] = deque(maxlen=7)
        self.recent: deque[dict] = deque(maxlen=8)
        self.leader: str | None = None
        self.match = 1
        self.round = 0
        self.hints_left = 3
        self.show_scores = True
        self.secret = ""
        self.masked = ""
        self._new_word()

    # -- rounds ----------------------------------------------------------
    def _new_word(self) -> None:
        self.secret = random.choice(WORDS)
        self.masked = " ".join("_" for _ in self.secret)
        self.hints_left = 3
        self.round += 1
        self.recent.clear()

    def _finish_word(self) -> None:
        if self.round >= self.rounds_total:
            winner = self.scores.most_common(1)
            wu, ws = (winner[0][0], winner[0][1]) if winner else (None, 0)
            self.events.append({"type": "match_end", "winner": wu, "score": ws})
            self.add_log(f"match {self.match} over! winner: {wu or 'nobody'} ({ws})")
            self.match += 1
            self.round = 0
            self.scores.clear()
            self.leader = None
        self._new_word()

    def _reveal(self) -> str | None:
        hidden = [i for i in range(len(self.secret)) if self.masked[2 * i] == "_"]
        if not hidden:
            return None
        i = random.choice(hidden)
        ch = self.secret[i]
        self.masked = self.masked[:2 * i] + ch + self.masked[2 * i + 1:]
        self.hints_left = max(0, self.hints_left - 1)
        return ch

    # -- events ------------------------------------------------------------
    def on_like(self, user: str, count: int = 1) -> None:
        self.likers[user] += max(1, int(count))

    def on_gift(self, user: str, name: str, diamonds: int, repeat: int = 1) -> None:
        self.gifters[user] += max(1, int(diamonds)) * max(1, int(repeat))  # leaderboard
        if self.hints_left > 0:
            ch = self._reveal()
            if ch:
                self.events.append({"type": "word_hint", "user": user, "letter": ch})
                self.add_log(f"{user}'s gift revealed '{ch}'")

    def tick(self) -> None:
        pass

    def set_viewers(self, n: int) -> None:
        self.viewers = max(0, int(n))

    def add_log(self, s: str) -> None:
        self.log.appendleft(s)

    def on_chat(self, user: str, text: str) -> str | None:
        t = text.strip().lower()
        if not t:
            return None
        if t.startswith("!"):
            return self._command(user, t)
        if t == self.secret:
            self.scores[user] += 1
            _lead_event(self)
            self.recent.appendleft({"user": user, "text": t, "ok": True, "points": 1})
            self.events.append({"type": "word_correct", "user": user, "word": self.secret})
            self.add_log(f"{user} guessed '{self.secret}' - correct!")
            self._finish_word()
            return None
        if len(t) >= 2 and t.isalpha():
            self.recent.appendleft({"user": user, "text": t, "ok": False, "points": 0})
            self.events.append({"type": "trivia_wrong", "user": user, "option": t})
        return None

    def _command(self, user: str, t: str) -> str | None:
        is_host = user.strip().lower().lstrip("@") == HOST_ID
        if t == "!top":
            if not self.scores:
                return "no scores yet"
            u, n = self.scores.most_common(1)[0]
            return f"top: {u} ({n})"
        if t == "!word":
            return f"round {self.round}/{self.rounds_total}: {self.masked}"
        if t == "!hints":
            return f"hints left: {self.hints_left}"
        if t == "!scoreboard":
            self.show_scores = not self.show_scores
            return f"scoreboard {'on' if self.show_scores else 'off'}"
        if t == "!hint":
            if self.hints_left <= 0:
                return "no hints left"
            ch = self._reveal()
            self.events.append({"type": "word_hint", "user": user, "letter": ch})
            return f"hint: '{ch}' ({self.hints_left} left)"
        if t == "!skip":
            if not is_host:
                return "only the host can skip"
            self.add_log(f"{user} skipped the word")
            self._new_word()
            return "word skipped"
        if t.startswith("!rounds"):
            parts = t.split()
            if len(parts) > 1 and parts[1].isdigit():
                if not is_host:
                    return "only the host can change the rounds count"
                self.rounds_total = max(1, int(parts[1]))
                return f"rounds per match set to {self.rounds_total}"
            return f"rounds per match: {self.rounds_total}"
        return None

    # -- output ----------------------------------------------------------------
    def snapshot(self) -> dict:
        return {"type": "state", "game": self.game_key, "title": self.title,
                "masked": self.masked, "word_len": len(self.secret),
                "round": self.round, "rounds_total": self.rounds_total, "match": self.match,
                "scores": self.scores.most_common(10),
                "recent": list(self.recent),
                "leader": self.leader, "hints_left": self.hints_left,
                "show_scores": getattr(self, 'show_scores', True),
                "likers": [[u, t, 0] for u, t in self.likers.most_common(10)],
                "gifters": self.gifters.most_common(10),
                "viewers": self.viewers, "status": self.status}

    def render(self) -> Panel:
        head = Text(f"ROUND {self.round}/{self.rounds_total}  -  {self.masked}", style="bold yellow")
        hint = Text("type the word in chat (host too) - gifts reveal a letter", style="dim")
        meta = Text(f"match {self.match}   hints left: {self.hints_left}   viewers: {self.viewers}   {self.status}", style="dim")
        board = Table(title="top guessers", box=None, padding=(0, 1))
        board.add_column("viewer", style="cyan")
        board.add_column("correct", justify="right")
        for u, n in self.scores.most_common(10):
            board.add_row(u, str(n))
        recents = Table(title="recent guesses", box=None, padding=(0, 1))
        recents.add_column("viewer", style="magenta")
        recents.add_column("said", justify="right")
        recents.add_column("ok", justify="right")
        for r in self.recent:
            recents.add_row(r["user"], str(r["text"]), "yes" if r["ok"] else "no")
        logbox = Table.grid()
        for line in self.log:
            logbox.add_row(Text.from_markup(line))
        return Panel(Group(head, hint, meta, board, recents, logbox),
                     title=f"{self.title}  {HOST_ID}", border_style="magenta")


CHESS_PIECES = {
    "P": "♙", "N": "♘", "B": "♗", "R": "♖", "Q": "♕", "K": "♔",
    "p": "♟", "n": "♞", "b": "♝", "r": "♜", "q": "♛", "k": "♚",
}
CHESS_ROUND_SECONDS = 45
CHESS_HOLD_SECONDS = 8     # after a mate is found, keep the winning position on screen


class ChessGame:
    """Chess solver - easy mode: find the move that mates the king.

    A position with exactly one mate-in-1 is generated by random playout.
    Viewers type the move in chat (SAN like 'Qh5' or 'Qh5#', or UCI like 'd1h5').
    Likes give the speed bonus like trivia; a gift reveals the piece to move as a hint.
    """

    game_key = "chess"
    title = "CHESS SOLVER"

    def __init__(self, rounds: int = DEFAULT_ROUNDS, mode: str = DEFAULT_MODE) -> None:
        self.rounds_total = max(1, int(rounds or DEFAULT_ROUNDS))
        self.mode = mode if mode in MODES else DEFAULT_MODE
        self.status = "connecting..."
        self.viewers = 0
        self.scores: Counter[str] = Counter()
        self.likers: Counter[str] = Counter()
        self.gifters: Counter[str] = Counter()
        self.events: list[dict] = []
        self.log: deque[str] = deque(maxlen=7)
        self.recent: deque[dict] = deque(maxlen=8)
        self.leader: str | None = None
        self.match = 1
        self.round = 0
        self.solved: set[str] = set()
        self.hints_left = 2
        self.show_scores = False
        self.show_notation = False
        self.round_start = time.time()
        self.round_ends = self.round_start + CHESS_ROUND_SECONDS
        self.board = None
        self.fen = ""
        self.solution = ""
        self.mate_sans: list[str] = []
        self.mate_move = None
        self.revealed = False
        self.last_guess = None
        self.next_puzzle_at: float | None = None
        self._new_puzzle()

    # -- puzzle ----------------------------------------------------------
    def _new_puzzle(self) -> None:
        import chess
        rng = random.Random()
        for _ in range(1500):
            b = chess.Board()
            for _ in range(rng.randint(6, 40)):
                ms = list(b.legal_moves)
                if not ms or b.is_game_over():
                    b = None
                    break
                b.push(rng.choice(ms))
            if b is None or b.is_game_over() or b.is_check():
                continue
            mates = []
            for mv in b.legal_moves:
                b.push(mv)
                if b.is_checkmate():
                    mates.append(mv)
                b.pop()
            if len(mates) == 1:
                self.board = b
                self.fen = b.fen()
                self.mate_move = mates[0]
                self.mate_sans = [b.san(mates[0])]
                self.solution = self.mate_sans[0]
                break
        else:
            # fallback: a fixed mate-in-1 position (Fool's-mate-like)
            self.board = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2")
            self.mate_move = chess.Move.from_uci("d8h4")
            self.mate_sans = ["Qh4#"]
            self.solution = self.mate_sans[0]
            self.fen = self.board.fen()
        self.mate_aliases = self._build_aliases()
        self.round += 1
        self.round_start = time.time()
        self.round_ends = self.round_start + CHESS_ROUND_SECONDS
        self.solved = set()
        self.revealed = False
        self.last_guess = None
        self.next_puzzle_at = None
        self.hints_left = 2

    def _build_aliases(self) -> set[str]:
        """Accepted loose spellings of the mating move (all lowercase)."""
        import chess
        if self.mate_move is None or self.board is None:
            return set()
        mv = self.mate_move
        to_sq = chess.square_name(mv.to_square)
        piece = self.board.piece_at(mv.from_square)
        letter = piece.symbol().lower() if piece else ""
        base = self.solution.rstrip("+#")
        aliases = {self.solution.lower(), base.lower()}
        if "x" in base:
            aliases.add(base.replace("x", "").lower())
        elif letter and letter != "p":
            aliases.add((base[0] + "x" + base[1:]).lower())
        aliases.add(to_sq)
        if letter and letter != "p":
            aliases.add(letter + to_sq)
            aliases.add(letter + "x" + to_sq)
        return aliases

    def _grid(self) -> list[list[str]]:
        grid = []
        for rank in range(7, -1, -1):
            row = []
            for file in range(8):
                pc = self.board.piece_at(file + 8 * rank) if self.board else None
                row.append(pc.symbol() if pc else "")  # 'N' white, 'n' black
            grid.append(row)
        return grid

    def add_log(self, s: str) -> None:
        self.log.appendleft(s)

    # -- events ------------------------------------------------------------
    def on_like(self, user: str, count: int = 1) -> None:
        self.likers[user] += max(1, int(count))

    def on_gift(self, user: str, name: str, diamonds: int, repeat: int = 1) -> None:
        self.gifters[user] += max(1, int(diamonds)) * max(1, int(repeat))  # leaderboard
        if self.hints_left > 0 and self.solution:
            self.hints_left -= 1
            piece = self.solution[0]
            self.events.append({"type": "chess_hint", "user": user, "piece": piece})
            self.add_log(f"{user}'s gift revealed a hint: the piece is {piece}")

    def _reveal_hold(self, timeout: bool = False) -> None:
        """Reveal the winning position and keep it on screen for CHESS_HOLD_SECONDS."""
        import chess
        self.revealed = True
        self.next_puzzle_at = time.time() + CHESS_HOLD_SECONDS
        if self.mate_move is not None and self.board is not None and self.mate_move in self.board.legal_moves:
            self.last_guess = {"from": chess.square_name(self.mate_move.from_square),
                                "to": chess.square_name(self.mate_move.to_square),
                                "san": self.solution, "user": "solution", "ok": True}
            self.board.push(self.mate_move)    # show the mating position (checkmate on the board)
        if timeout:
            self.events.append({"type": "round_timeout", "answer": self.solution})
            self.add_log(f"time's up! the move was {self.solution}")
        else:
            self.events.append({"type": "round_solved", "answer": self.solution})

    def tick(self) -> None:
        now = time.time()
        if self.next_puzzle_at is not None:
            if now >= self.next_puzzle_at:
                self.next_puzzle_at = None
                self._finish_round()
            return
        if now >= self.round_ends:
            self._reveal_hold(timeout=True)

    def set_viewers(self, n: int) -> None:
        self.viewers = max(0, int(n))

    def _parse_move(self, text: str) -> str | None:
        import chess
        if self.board is None:
            return None
        raw = text.strip().replace("0-0-0", "O-O-O").replace("0-0", "O-O")
        if not raw:
            return None
        core = raw.rstrip("+#!? ")
        cands = [raw, core]
        if core:
            # people type 'E4' or 'NF3' - normalize the piece letter and square case
            if core[0].upper() in "KQRBN":
                cands.append(core[0].upper() + core[1:].lower())
            else:
                cands.append(core.lower())
            cands.append(core[0].upper() + core[1:].lower())
        for cand in cands:
            try:
                mv = self.board.parse_san(cand)
                return self.board.san(mv)
            except Exception:
                continue
        for cand in cands + [raw.lower().replace(" ", "")]:
            try:
                mv = chess.Move.from_uci(cand.lower())
                if mv in self.board.legal_moves:
                    return self.board.san(mv)
            except Exception:
                continue
        # loose spellings of the mating move: Nf6 / Nxf6 / f6 / Nxf6# ...
        for cand in (raw.lower(), core.lower().replace(" ", "")):
            if cand in getattr(self, "mate_aliases", set()):
                return self.solution
        return None

    def on_chat(self, user: str, text: str) -> str | None:
        t = text.strip()
        if not t:
            return None
        if t.lower().startswith("!"):
            return self._command(user, t.lower())
        san = self._parse_move(t)
        if san is None:
            return None
        if self.revealed:
            return None  # solution is already on screen - wait for the next puzzle
        import chess
        mv = self.board.parse_san(san)
        guess = {"from": chess.square_name(mv.from_square), "to": chess.square_name(mv.to_square),
                  "san": san, "user": user,
                  "ok": san.rstrip("+#") == self.solution.rstrip("+#")}
        self.last_guess = guess
        if guess["ok"]:
            if user in self.solved:
                return None
            self.solved.add(user)
            pts = self._award(user)
            shown = san if self.mode == "speed" else "•••"
            self.recent.appendleft({"user": user, "text": shown, "ok": True, "points": pts})
            self.events.append({"type": "chess_correct", "user": user, "move": san, "points": pts})
            self.add_log(f"{user} found {san} - correct! +{pts}")
            self._reveal_hold()
            return None
        self.recent.appendleft({"user": user, "text": san, "ok": False, "points": 0})
        self.events.append({"type": "trivia_wrong", "user": user, "option": san})
        return None

    def _award(self, user: str) -> int:
        elapsed = max(0.0, time.time() - self.round_start)
        speed = max(0, int(round(SPEED_BONUS_MAX * max(0.0, 1.0 - elapsed / CHESS_ROUND_SECONDS))))
        pts = 1 + speed
        self.scores[user] += pts
        _lead_event(self)
        return pts

    def _finish_round(self) -> None:
        if self.round >= self.rounds_total:
            winner = self.scores.most_common(1)
            wu, ws = (winner[0][0], winner[0][1]) if winner else (None, 0)
            self.events.append({"type": "match_end", "winner": wu, "score": ws})
            self.add_log(f"match {self.match} over! winner: {wu or 'nobody'} ({ws})")
            self.match += 1
            self.round = 0
            self.scores.clear()
            self.leader = None
        self._new_puzzle()

    def _command(self, user: str, t: str) -> str | None:
        is_host = user.strip().lower().lstrip("@") == HOST_ID
        if t == "!top":
            if not self.scores:
                return "no scores yet"
            u, n = self.scores.most_common(1)[0]
            return f"top: {u} ({n})"
        if t == "!q":
            return f"round {self.round}/{self.rounds_total}: find the mating move"
        if t == "!scoreboard":
            self.show_scores = not self.show_scores
            return f"scoreboard {'on' if self.show_scores else 'off'}"
        if t == "!notation":
            self.show_notation = not self.show_notation
            return f"notation menu {'on' if self.show_notation else 'off'}"
        if t == "!solution":
            if not is_host:
                return "only the host can reveal the solution"
            self.revealed = True
            return f"solution: {self.solution}"
        if t == "!skip":
            if not is_host:
                return "only the host can skip"
            self._new_puzzle()
            return "puzzle skipped"
        if t.startswith("!mode"):
            parts = t.split()
            if len(parts) > 1:
                if not is_host:
                    return "only the host can change the mode"
                if parts[1] not in MODES:
                    return f"mode must be one of: {', '.join(MODES)}"
                self.mode = parts[1]
                return f"mode set to {self.mode}"
            return f"mode: {self.mode}"
        return None

    # -- output ------------------------------------------------------------
    def snapshot(self) -> dict:
        return {"type": "state", "game": self.game_key, "title": self.title,
                "board": self._grid(), "turn": "white" if (self.board and self.board.turn) else "black",
                "question": "find the mate in 1",
                "solution": self.solution if self.revealed else None,
                "show_scores": self.show_scores or self.revealed,
                "show_notation": self.show_notation,
                "hold_left": (max(0, int(self.next_puzzle_at - time.time()) + 1)
                               if self.next_puzzle_at else 0),
                "last_guess": self.last_guess,
                "round": self.round, "rounds_total": self.rounds_total,
                "match": self.match, "mode": self.mode,
                "time_left": max(0, int(self.round_ends - time.time()) + 1),
                "scores": self.scores.most_common(10),
                "recent": list(self.recent), "leader": self.leader,
                "hints_left": self.hints_left,
                "likers": [[u, t, 0] for u, t in self.likers.most_common(10)],
                "gifters": self.gifters.most_common(10),
                "viewers": self.viewers, "status": self.status}

    def render(self) -> Panel:
        head = Text(f"ROUND {self.round}/{self.rounds_total}  -  find the mate in 1 "
                    f"({self.mode}, {max(0, int(self.round_ends - time.time()) + 1)}s)",
                    style="bold yellow")
        grid = Table.grid(padding=0)
        for row in self._grid():
            grid.add_row(*[Text(CHESS_PIECES.get(c, c) if c else "·",
                                style="bold white" if c and c.isupper() else ("black" if c else "dim"))
                            for c in row])
        board_panel = Panel(grid, title="board", border_style="dim")
        board = Table(title="top guessers", box=None, padding=(0, 1))
        board.add_column("viewer", style="cyan")
        board.add_column("points", justify="right")
        for u, n in self.scores.most_common(10):
            board.add_row(u, str(n))
        recents = Table(title="recent guesses", box=None, padding=(0, 1))
        recents.add_column("viewer", style="magenta")
        recents.add_column("said", justify="right")
        recents.add_column("ok", justify="right")
        for r in self.recent:
            recents.add_row(r["user"], str(r["text"]), ("+%d" % r["points"]) if r["ok"] else "x")
        logbox = Table.grid()
        for line in self.log:
            logbox.add_row(Text.from_markup(line))
        return Panel(Group(head, board_panel, Text(f"solution: {self.solution}" if self.revealed else "", style="bold green"),
                           board, recents, logbox),
                     title=f"{self.title}  {HOST_ID}",
                     subtitle="type e4 / Nf3 / Qxf1 / O-O in chat, or click two squares - likes = speed bonus",
                     border_style="cyan")




class ShellGame:
    """3-cup shell game: watch the prize, follow the shuffle, then pick cup 1, 2 or 3 in chat.

    Phases: reveal (2s) -> shuffle (10 swaps x 0.45s) -> guessing (10s) -> result (4s) -> next round.
    Correct guesses score SHELL_BASE_POINTS + a speed bonus (up to +20) + a like bonus (+1 per
    5 round likes, max +10). Gifts make the prize glint briefly for everyone (hint).
    """

    game_key = "shellgame"
    title = "SHELL GAME"

    def __init__(self, rounds: int = DEFAULT_ROUNDS, mode: str = DEFAULT_MODE) -> None:
        self.rounds_total = max(1, int(rounds or DEFAULT_ROUNDS))
        self.mode = mode if mode in MODES else DEFAULT_MODE
        self.status = "connecting..."
        self.viewers = 0
        self.events: list[dict] = []
        self.log: deque[str] = deque(maxlen=7)
        self.recent: deque[dict] = deque(maxlen=10)
        self.scores: Counter[str] = Counter()
        self.streaks: Counter[str] = Counter()
        self.gifters: Counter[str] = Counter()
        self.likers: Counter[str] = Counter()
        self.liker_recent: deque[tuple[float, str, int]] = deque(maxlen=800)
        self.round_likes: Counter[str] = Counter()
        self.match = 1
        self.round = 0
        self.leader: str | None = None
        self.show_scores = True
        self.phase = "idle"
        self.phase_started = time.time()
        self.phase_ends = self.phase_started
        self.prize_cup = 0
        self.cup_at = [0, 1, 2]
        self.swap_seq: list[list[int]] = []
        self.swap_index = 0
        self.guessed: dict[str, int] = {}
        self.last_result: dict | None = None
        self.last_points: dict[str, int] = {}
        self.message = "Get ready..."
        self.hint_until = 0.0
        self._new_round()

    # -- rounds ----------------------------------------------------------
    @staticmethod
    def _make_swaps() -> list[list[int]]:
        seq: list[list[int]] = []
        prev: tuple[int, int] | None = None
        for _ in range(SHELL_SWAPS):
            a, b = random.sample(range(3), 2)
            key = tuple(sorted((a, b)))
            if key == prev:
                pairs = [(x, y) for x in range(3) for y in range(x + 1, 3) if (x, y) != prev]
                a, b = random.choice(pairs)
                key = tuple(sorted((a, b)))
            prev = key
            seq.append([a, b])
        return seq

    def _new_round(self) -> None:
        self.round += 1
        self.prize_cup = random.randrange(3)
        self.cup_at = [0, 1, 2]
        self.swap_seq = self._make_swaps()
        self.swap_index = 0
        self.guessed = {}
        self.last_points = {}
        self.round_likes.clear()
        self.last_result = None
        self.phase = "reveal"
        self.phase_started = time.time()
        self.phase_ends = self.phase_started + SHELL_REVEAL_SECONDS
        self.message = "Watch the prize under the cup..."
        self.add_log(f"round {self.round}: prize hidden - watch closely!")

    def _start_shuffle(self) -> None:
        self.phase = "shuffle"
        self.phase_started = time.time()
        self.phase_ends = self.phase_started + len(self.swap_seq) * SHELL_SWAP_SECONDS
        self.message = "Shuffling - follow the prize!"

    def _start_guessing(self) -> None:
        self.phase = "guessing"
        self.phase_started = time.time()
        self.phase_ends = self.phase_started + SHELL_GUESS_SECONDS
        self.message = "Where is the prize? Type 1, 2 or 3 in chat!"

    def _finish_round(self) -> None:
        now = time.time()
        prize_pos = self.cup_at.index(self.prize_cup)
        winners = [u for u, pos in self.guessed.items() if pos == prize_pos]
        self.phase = "result"
        self.phase_started = now
        self.phase_ends = now + SHELL_RESULT_SECONDS
        if winners:
            names = ", ".join(winners[:3])
            pts = self.last_points.get(winners[0], 0)
            self.message = f"Cup {prize_pos + 1} had the prize! Winners: {names}"
            result = {"user": winners[0], "guessed": prize_pos, "prize_pos": prize_pos,
                      "winner": True, "points": pts}
        elif self.guessed:
            u0, p0 = next(iter(self.guessed.items()))
            self.message = f"{u0} guessed cup {p0 + 1} - wrong! The prize was under cup {prize_pos + 1}"
            result = {"user": u0, "guessed": p0, "prize_pos": prize_pos,
                      "winner": False, "points": 0}
        else:
            self.message = f"Nobody guessed - the prize was under cup {prize_pos + 1}!"
            result = {"user": None, "guessed": None, "prize_pos": prize_pos,
                      "winner": False, "points": 0}
        self.last_result = result
        self.events.append({"type": "shell_reveal", "prize_pos": prize_pos,
                             "winners": winners[:3], "answer": prize_pos + 1})
        self.add_log(self.message)

    def _next_round(self) -> None:
        if self.round >= self.rounds_total:
            top = self.scores.most_common(10)
            wu, ws = (top[0][0], top[0][1]) if top else (None, 0)
            self.events.append({"type": "match_end", "winner": wu, "score": ws, "top": top})
            self.add_log(f"match {self.match} over! winner: {wu or 'nobody'} ({ws})")
            self.match += 1
            self.round = 0
            self.scores.clear()
            self.streaks.clear()
            self.recent.clear()
            self.leader = None
        self._new_round()

    # -- events ----------------------------------------------------------
    def on_like(self, user: str, count: int = 1) -> None:
        n = max(1, int(count))
        self.likers[user] += n
        self.round_likes[user] += n
        self.liker_recent.append((time.time(), user, n))

    def on_gift(self, user: str, name: str, diamonds: int, repeat: int = 1) -> None:
        self.gifters[user] += max(1, int(diamonds)) * max(1, int(repeat))
        self.hint_until = time.time() + 1.6
        self.events.append({"type": "shell_hint", "user": user})

    def set_viewers(self, n: int) -> None:
        self.viewers = max(0, int(n))

    def add_log(self, s: str) -> None:
        self.log.appendleft(s)

    @staticmethod
    def _parse_cup(text: str) -> int | None:
        t = text.strip().lower().strip("!?.,")
        if t in SHELL_POS_WORDS:
            return SHELL_POS_WORDS[t]
        m = re.match(r"^(?:cup\s*)?([1-3])$", t)
        if m:
            return int(m.group(1)) - 1
        return None

    def tick(self) -> None:
        now = time.time()
        if self.phase == "reveal":
            if now >= self.phase_ends:
                self._start_shuffle()
        elif self.phase == "shuffle":
            target = min(len(self.swap_seq), int((now - self.phase_started) / SHELL_SWAP_SECONDS))
            while self.swap_index < target:
                a, b = self.swap_seq[self.swap_index]
                self.cup_at[a], self.cup_at[b] = self.cup_at[b], self.cup_at[a]
                self.swap_index += 1
            if self.swap_index >= len(self.swap_seq):
                self._start_guessing()
        elif self.phase == "guessing":
            if now >= self.phase_ends:
                self._finish_round()
        elif self.phase == "result":
            if now >= self.phase_ends:
                self._next_round()

    def on_chat(self, user: str, text: str) -> str | None:
        t = (text or "").strip().lower()
        if not t:
            return None
        if t.startswith("!"):
            return self._command(user, t)
        pos = self._parse_cup(t)
        if pos is None:
            return None
        if self.phase != "guessing":
            return None
        if user in self.guessed:
            return f"{user} already guessed cup {self.guessed[user] + 1} this round"
        self.guessed[user] = pos
        prize_pos = self.cup_at.index(self.prize_cup)
        ok = (pos == prize_pos)
        bonus = min(BONUS_CAP, self.round_likes.get(user, 0) // LIKES_PER_BONUS) if ok else 0
        speed = 0
        pts = 0
        if ok:
            seconds_left = max(0.0, self.phase_ends - time.time())
            speed = int(round(SHELL_SPEED_MAX * seconds_left / SHELL_GUESS_SECONDS))
            pts = SHELL_BASE_POINTS + speed + bonus
            self.scores[user] += pts
            self.streaks[user] += 1
            self.last_points[user] = pts
            _lead_event(self)
            self.events.append({"type": "shell_correct", "user": user, "pos": pos + 1,
                                 "points": pts, "speed": speed})
            self.add_log(f"{user} picked cup {pos + 1} - CORRECT! +{pts} (speed +{speed})")
        else:
            self.streaks[user] = 0
            self.add_log(f"{user} picked cup {pos + 1} - wrong")
        self.recent.appendleft({"user": user, "text": str(pos + 1), "ok": ok,
                                 "points": pts, "speed": speed})
        return None

    def _command(self, user: str, t: str) -> str | None:
        if t == "!top":
            if not self.scores:
                return "no scores yet"
            u, n = self.scores.most_common(1)[0]
            return f"top: {u} ({n})"
        if t == "!q":
            return f"round {self.round}/{self.rounds_total}: {self.phase} - type 1, 2 or 3 in chat"
        if t == "!likes":
            lk = self.round_likes.get(user, 0)
            return f"your round likes: {lk} (+{min(BONUS_CAP, lk // LIKES_PER_BONUS)} bonus points)"
        if t.startswith("!scoreboard"):
            self.show_scores = not self.show_scores
            return f"scoreboard {'on' if self.show_scores else 'off'}"
        if t.startswith("!rounds"):
            parts = t.split()
            if len(parts) > 1 and parts[1].isdigit():
                if user.strip().lower().lstrip("@") != HOST_ID:
                    return "only the host can change the rounds count"
                self.rounds_total = max(1, int(parts[1]))
                return f"rounds per match set to {self.rounds_total}"
            return f"rounds per match: {self.rounds_total}"
        if t == "!skip":
            if user.strip().lower().lstrip("@") != HOST_ID:
                return "only the host can skip"
            if self.phase != "result":
                self._finish_round()
                return "skipped to the reveal"
            return "already showing the result"
        if t == "!new":
            if user.strip().lower().lstrip("@") != HOST_ID:
                return "only the host can start a new round"
            self._next_round()
            return "new round started"
        return None

    # -- output ----------------------------------------------------------
    def snapshot(self) -> dict:
        now = time.time()
        prize_pos = self.cup_at.index(self.prize_cup)
        cutoff = now - 60
        while self.liker_recent and self.liker_recent[0][0] < cutoff:
            self.liker_recent.popleft()
        rl: Counter[str] = Counter()
        for _, u, n in self.liker_recent:
            rl[u] += n
        result = self.last_result or {}
        return {"type": "state", "game": self.game_key, "title": self.title,
                "round": self.round, "rounds_total": self.rounds_total, "match": self.match,
                "mode": self.mode, "phase": self.phase,
                "phase_left": round(max(0.0, self.phase_ends - now), 2),
                "time_left": (max(0, int(self.phase_ends - now) + 1)
                               if self.phase == "guessing" else 0),
                "prize_cup": self.prize_cup, "prize_pos": prize_pos,
                "cup_at": list(self.cup_at), "swap_seq": self.swap_seq,
                "swap_index": self.swap_index, "swap_total": len(self.swap_seq),
                "swap_interval": SHELL_SWAP_SECONDS,
                "guessed_pos": result.get("guessed"),
                "winner": result.get("winner"),
                "last_result": self.last_result,
                "hint": now < self.hint_until,
                "message": self.message,
                "scores": self.scores.most_common(10),
                "recent": list(self.recent),
                "leader": self.leader,
                "show_scores": self.show_scores,
                "likers": [[u, tot, rl.get(u, 0)] for u, tot in self.likers.most_common(10)],
                "gifters": self.gifters.most_common(10),
                "viewers": self.viewers, "status": self.status}

    def render(self) -> Panel:
        head = Text(f"ROUND {self.round}/{self.rounds_total}  -  {self.title}  -  {self.phase.upper()}"
                     f"  ({max(0, int(self.phase_ends - time.time()) + 1)}s)", style="bold yellow")
        hint = Text("type 1, 2 or 3 in chat during the guess window - gifts flash the prize cup", style="dim")
        meta = Text(f"match {self.match}   viewers: {self.viewers}   {self.message}", style="dim")
        board = Table(title="top guessers", box=None, padding=(0, 1))
        board.add_column("viewer", style="cyan")
        board.add_column("points", justify="right")
        for u, n in self.scores.most_common(10):
            board.add_row(u, str(n))
        recents = Table(title="recent guesses", box=None, padding=(0, 1))
        recents.add_column("viewer", style="magenta")
        recents.add_column("said", justify="right")
        recents.add_column("ok", justify="right")
        for r in self.recent:
            recents.add_row(r["user"], str(r["text"]), ("+%d" % r["points"]) if r["ok"] else "x")
        likers = Table(title="top likers (recent likes)", box=None, padding=(0, 1))
        likers.add_column("viewer", style="cyan")
        likers.add_column("total", justify="right")
        for u, tot in self.likers.most_common(10):
            likers.add_row(u, str(tot))
        logbox = Table.grid()
        for line in self.log:
            logbox.add_row(Text.from_markup(line))
        return Panel(Group(head, hint, meta, board, recents, likers, logbox),
                     title=f"{self.title}  {HOST_ID}",
                     subtitle="watch the prize, follow the shuffle, then type 1 / 2 / 3 in chat",
                     border_style="yellow")


GAME_FACTORIES = {
    "trivia": TriviaGame,
    "triviaplus": TriviaPlus,
    "guessword": GuessWord,
    "chess": ChessGame,
    "shellgame": ShellGame,
}


def make_game(name: str, rounds: int = DEFAULT_ROUNDS, mode: str = DEFAULT_MODE):
    cls = GAME_FACTORIES.get(name)
    if cls is None:
        return None
    if cls is GuessWord:
        return cls(rounds=rounds)
    return cls(rounds=rounds, mode=mode)
