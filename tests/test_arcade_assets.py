"""Static checks for the demo archive page / browser demo engine."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = ["trivia", "triviaplus", "guessword", "chess", "shellgame", "boss"]


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class ArcadeAssetsTest(unittest.TestCase):
    def test_overlay_loads_demo_js_and_handles_demo_param(self):
        html = read("overlay/index.html")
        self.assertIn('<script src="demo.js"></script>', html)
        self.assertIn("params.get('demo')", html)
        self.assertIn("OverlayDemo.start", html)

    def test_demo_js_defines_every_game(self):
        js = read("overlay/demo.js")
        for g in GAMES:
            self.assertIn(f"'{g}'", js)
        self.assertIn("window.OverlayDemo", js)
        self.assertIn("class TriviaSim", js)
        self.assertIn("class GuessWordSim", js)
        self.assertIn("class ChessSim", js)
        self.assertIn("class ShellSim", js)
        self.assertIn("class BossSim", js)

    def test_arcade_embeds_all_six_demos(self):
        html = read("overlay/arcade.html")
        for g in GAMES:
            self.assertIn(f"index.html?demo={g}&switcher=0&bg=dark", html)
            self.assertIn(f'id="{g}"', html)
        self.assertEqual(len(re.findall(r"<iframe\b", html)), 6)
        self.assertIn("Host it yourself", html)
        self.assertNotIn("eltoront", html.lower())

    def test_github_pages_landing_redirects(self):
        html = read("index.html")
        self.assertIn("overlay/arcade.html", html)

    def test_requirements_include_chess(self):
        req = read("requirements.txt")
        for pkg in ("TikTokLive", "rich", "websockets", "chess"):
            self.assertIn(pkg, req)

    def test_shell_game_skins_covers_prizes_and_audio(self):
        html = read("overlay/shell_game.html")
        for skin in ("neon", "backalley", "noir", "ballpark", "moonlight"):
            self.assertIn(f"skin-{skin}", html)
            self.assertIn(f"\n  {skin}: {{", html)
        for cover in ("shells", "gloves"):
            self.assertIn(f"'{cover}'", html)
        for prize in ("coin", "pearl", "diamond"):
            self.assertIn(f"{prize}: 0x", html)
        self.assertIn("function makeGlove", html)
        self.assertIn("function makeCup", html)
        self.assertIn("const SoundFX", html)
        self.assertIn("speak(text, voiceCfg)", html)
        self.assertIn("speechSynthesis", html)
        self.assertIn("d.type === 'shellconfig'", html)
        self.assertIn("getLook", html)
        # dark skins with full role-play flavor lines
        self.assertIn("watch the shell, friend", html)
        self.assertIn("baseball gloves", html.lower())
        self.assertIn("window.ShellGame", html)

    def test_overlay_forwards_shell_skin_options(self):
        html = read("overlay/index.html")
        for ctl in ('id="shellskin"', 'id="shellcovers"', 'id="shellprize"', 'id="shellaudio"'):
            self.assertIn(ctl, html)
        self.assertIn("shell_game.html?", html)
        self.assertIn("sendShellConfig", html)
        self.assertIn("show-shellopts", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
