"""Tests for the Shell Game (TikTok LIVE overlay game).

Run:
    .venv/Scripts/python.exe -m unittest tests.test_shell_game -v
or:
    .venv/Scripts/python.exe tests/test_shell_game.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import games_extra
from games_extra import ShellGame, make_game, set_host

ORIG = {k: getattr(games_extra, k) for k in (
    "SHELL_REVEAL_SECONDS", "SHELL_SWAP_SECONDS", "SHELL_GUESS_SECONDS", "SHELL_RESULT_SECONDS")}


class ShellGameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        games_extra.SHELL_REVEAL_SECONDS = 0.02
        games_extra.SHELL_SWAP_SECONDS = 0.005
        games_extra.SHELL_GUESS_SECONDS = 0.25
        games_extra.SHELL_RESULT_SECONDS = 0.02
        set_host("@hostuser")

    @classmethod
    def tearDownClass(cls):
        for k, v in ORIG.items():
            setattr(games_extra, k, v)
        set_host("@your_username")

    def _ready_to_guess(self) -> ShellGame:
        g = ShellGame(rounds=5, mode="timed")
        time.sleep(0.03)
        g.tick()                      # reveal -> shuffle
        time.sleep(0.10)
        g.tick()                      # shuffle -> guessing
        self.assertEqual(g.phase, "guessing")
        return g

    def test_prize_distribution_is_uniform(self):
        counts = Counter(ShellGame(rounds=5).prize_cup for _ in range(1500))
        for cup in range(3):
            share = counts[cup] / 1500
            self.assertGreater(share, 0.25, f"cup {cup} share {share:.3f} too low")
            self.assertLess(share, 0.42, f"cup {cup} share {share:.3f} too high")

    def test_swap_sequence_valid(self):
        for _ in range(300):
            seq = ShellGame._make_swaps()
            self.assertEqual(len(seq), games_extra.SHELL_SWAPS)
            prev = None
            for a, b in seq:
                self.assertIn(a, (0, 1, 2))
                self.assertIn(b, (0, 1, 2))
                self.assertNotEqual(a, b)
                key = tuple(sorted((a, b)))
                self.assertNotEqual(key, prev, "two identical swaps in a row")
                prev = key

    def test_cup_at_stays_a_permutation(self):
        g = ShellGame(rounds=5)
        for _ in range(20):
            time.sleep(0.03)
            g.tick()
            self.assertEqual(sorted(g.cup_at), [0, 1, 2])

    def test_phase_flow_and_scoring(self):
        g = self._ready_to_guess()
        prize_pos = g.cup_at.index(g.prize_cup)
        wrong = ((prize_pos + 1) % 3) + 1
        self.assertIsNone(g.on_chat("bob", str(wrong)))
        self.assertIsNone(g.on_chat("alice", str(prize_pos + 1)))
        self.assertEqual(g.scores["alice"], 120)      # 100 base + max 20 speed, no like bonus
        self.assertNotIn("bob", g.scores)
        self.assertEqual(len(g.recent), 2)

        time.sleep(0.27)
        g.tick()
        self.assertEqual(g.phase, "result")
        self.assertTrue(g.last_result["winner"])
        self.assertEqual(g.last_result["prize_pos"], prize_pos)
        self.assertEqual(g.last_result["user"], "alice")

        snap = g.snapshot()
        self.assertEqual(snap["game"], "shellgame")
        for k in ("phase", "round", "rounds_total", "prize_pos", "cup_at", "scores",
                  "recent", "last_result", "gifters", "likers", "status", "message"):
            self.assertIn(k, snap)
        json.dumps(snap)  # must be JSON serializable

    def test_duplicate_guess_does_not_double_score(self):
        g = self._ready_to_guess()
        prize_pos = g.cup_at.index(g.prize_cup)
        g.on_chat("alice", str(prize_pos + 1))
        first = g.scores["alice"]
        msg = g.on_chat("alice", str(prize_pos + 1))
        self.assertIn("already guessed", msg)
        self.assertEqual(g.scores["alice"], first)

    def test_likes_and_gift_hint(self):
        g = self._ready_to_guess()
        g.on_like("dave", 12)
        self.assertEqual(g.likers["dave"], 12)
        self.assertEqual(g.round_likes["dave"], 12)
        self.assertFalse(g.snapshot()["hint"])
        g.on_gift("carol", "Rose", 1, 2)
        self.assertEqual(g.gifters["carol"], 2)
        self.assertTrue(g.snapshot()["hint"])

    def test_host_only_commands(self):
        g = self._ready_to_guess()
        self.assertEqual(g.on_chat("bob", "!skip"), "only the host can skip")
        self.assertEqual(g.on_chat("bob", "!new"), "only the host can start a new round")
        self.assertEqual(g.on_chat("bob", "!rounds 9"), "only the host can change the rounds count")
        self.assertEqual(g.on_chat("hostuser", "!rounds 9"), "rounds per match set to 9")
        self.assertEqual(g.rounds_total, 9)
        self.assertEqual(g.on_chat("hostuser", "!new"), "new round started")
        self.assertEqual(g.round, 2)
        self.assertEqual(g.phase, "reveal")
        self.assertEqual(g.on_chat("hostuser", "!skip"), "skipped to the reveal")
        self.assertEqual(g.phase, "result")

    def test_match_rollover_resets_scores(self):
        g = self._ready_to_guess()
        g.rounds_total = 1
        g.scores["alice"] = 50
        g.phase = "result"
        g.phase_ends = 0
        g.tick()
        self.assertEqual(g.match, 2)
        self.assertEqual(g.round, 1)
        self.assertEqual(dict(g.scores), {})
        self.assertEqual(g.phase, "reveal")

    def test_word_aliases(self):
        self.assertEqual(ShellGame._parse_cup("1"), 0)
        self.assertEqual(ShellGame._parse_cup("cup 2"), 1)
        self.assertEqual(ShellGame._parse_cup("middle"), 1)
        self.assertEqual(ShellGame._parse_cup("Right"), 2)
        self.assertEqual(ShellGame._parse_cup("A"), 0)
        self.assertIsNone(ShellGame._parse_cup("4"))
        self.assertIsNone(ShellGame._parse_cup("hello"))

    def test_factory_and_switcher_signature(self):
        g = make_game("shellgame", rounds=3, mode="speed")
        self.assertIsInstance(g, ShellGame)
        self.assertEqual(g.rounds_total, 3)
        self.assertEqual(g.mode, "speed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
