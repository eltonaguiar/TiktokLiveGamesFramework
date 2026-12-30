/* Browser-side demo simulator for the overlay.
 *
 * Mirrors the Python game state machines in game.py / games_extra.py so the
 * same overlay/index.html UI can be archived on a static page (e.g. GitHub
 * Pages) with no Python server and no TikTok connection.
 *
 * Usage:
 *   window.OverlayDemo.start('trivia', { onState: fn, onEvent: fn });
 *   window.OverlayDemo.start('shellgame', { onState: fn, onEvent: fn });
 *   window.OverlayDemo.stop();
 *
 * Games: trivia, triviaplus, guessword, chess, shellgame, boss
 */
(function () {
  'use strict';

  const USERS = ['maya_rose', 'jd_plays', 'lulu_x', 'sam_gifts', 'kai_99',
                  'nina_tv', 'alex_77', 'priya_x', 'mo_plays', 'zoe_live'];
  const GIFTS = [['Rose', 1], ['TikTok', 1], ['Finger Heart', 5], ['Ice Cream Cone', 1],
                  ['Donut', 30], ['Galaxy', 1000], ['Universe', 34999]];
  const WORDS = ['apple', 'brain', 'candy', 'dragon', 'eagle', 'flash', 'glimmer',
                  'harvest', 'ivory', 'jewel', 'kiosk', 'lantern', 'melon', 'notch',
                  'orange', 'pearl', 'queen', 'raven', 'star', 'tiger'];
  const WRONG_WORDS = ['cat', 'dog', 'star', 'moon', 'pizza', 'code', 'hello', 'tiger', 'apple', 'dragon'];
  const BOSSES = ['Cactus King', 'Gift Goblin', 'Hype Hydra', 'Diamond Dragon', 'Combo Kraken'];
  const BOSS_EMOJI = ['🌵', '🎁', '🐍', '🐉', '🦑'];

  // Four real mate-in-1 positions (generated with python-chess; the same
  // random-playout + "exactly one mate" generator used by ChessGame).
  const PUZZLES = [{"start_board":[["r","","b","q","k","","","r"],["p","p","p","","","p","",""],["","","n","","","","",""],["","","","","p","","N",""],["P","","Q","","","","","p"],["b","","","","","","","P"],["","","R","n","P","P","P",""],["","N","B","","K","B","R",""]],"mate_board":[["r","","b","q","k","","","r"],["p","p","p","","","Q","",""],["","","n","","","","",""],["","","","","p","","N",""],["P","","","","","","","p"],["b","","","","","","","P"],["","","R","n","P","P","P",""],["","N","B","","K","B","R",""]],"solution":"Qxf7#","from":"c4","to":"f7","wrong":{"from":"g5","to":"h7","san":"Nh7"},"turn":"white"},{"start_board":[["r","","b","","k","r","",""],["p","","","n","","p","p","p"],["","","p","","","","","n"],["","","","p","p","","B",""],["","P","N","","","","",""],["p","","P","P","","P","",""],["","R","","","P","N","R","P"],["Q","","K","","","B","",""]],"mate_board":[["r","","b","","k","r","",""],["p","","","n","","p","p","p"],["","","p","N","","","","n"],["","","","p","p","","B",""],["","P","","","","","",""],["p","","P","P","","P","",""],["","R","","","P","N","R","P"],["Q","","K","","","B","",""]],"solution":"Nd6#","from":"c4","to":"d6","wrong":{"from":"g5","to":"d8","san":"Bd8"},"turn":"white"},{"start_board":[["r","n","","","","k","",""],["p","","p","","","","p","r"],["R","p","","","","p","P","p"],["","","n","","","p","",""],["","P","P","","b","P","R",""],["","","","","","","","N"],["","","","Q","P","","","P"],["","","B","","K","B","",""]],"mate_board":[["r","n","","Q","","k","",""],["p","","p","","","","p","r"],["R","p","","","","p","P","p"],["","","n","","","p","",""],["","P","P","","b","P","R",""],["","","","","","","","N"],["","","","","P","","","P"],["","","B","","K","B","",""]],"solution":"Qd8#","from":"d2","to":"d8","wrong":{"from":"a6","to":"a7","san":"Rxa7"},"turn":"white"},{"start_board":[["r","n","b","q","k","b","n","r"],["","p","","p","p","","","p"],["p","","p","","","p","",""],["","","","","","","p",""],["","","","","","","",""],["P","","","P","P","","","P"],["","P","P","","","P","P",""],["R","N","B","Q","K","B","N","R"]],"mate_board":[["r","n","b","q","k","b","n","r"],["","p","","p","p","","","p"],["p","","p","","","p","",""],["","","","","","","p","Q"],["","","","","","","",""],["P","","","P","P","","","P"],["","P","P","","","P","P",""],["R","N","B","","K","B","N","R"]],"solution":"Qh5#","from":"d1","to":"h5","wrong":{"from":"h1","to":"h2","san":"Rh2"},"turn":"white"}];

  const rand = (n) => Math.floor(Math.random() * n);
  const pick = (arr) => arr[rand(arr.length)];
  const top = (map, n) => Array.from(map.entries()).sort((a, b) => b[1] - a[1]).slice(0, n);
  const bump = (map, key, n) => map.set(key, (map.get(key) || 0) + n);
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const round1 = (x) => Math.round(x * 10) / 10;

  function pushRecent(list, item, max) {
    list.unshift(item);
    if (list.length > max) list.length = max;
  }

  class DemoBase {
    constructor(game) {
      this.game = game;
      this.events = [];
      this.status = 'DEMO (simulated events)';
      this.viewers = 120 + rand(360);
      this.lastViewersAt = 0;
      this.scores = new Map();
      this.likers = new Map();
      this.gifters = new Map();
      this.recent = [];
      this.leader = null;
      this.show_scores = true;
      this.rounds_total = 8;
      this.round = 0;
      this.match = 1;
    }
    emit(e) { this.events.push(e); }
    drain() { const out = this.events.slice(); this.events.length = 0; return out; }
    pickUser() { return pick(USERS); }
    tickViewers(now) {
      if (now - this.lastViewersAt > 900) {
        this.lastViewersAt = now;
        this.viewers = 120 + rand(360);
      }
    }
    checkLead() {
      const t = top(this.scores, 1)[0];
      if (t && t[0] !== this.leader) {
        this.leader = t[0];
        this.emit({ type: 'lead', user: t[0], score: t[1] });
      }
    }
    scoreRows() { return top(this.scores, 10); }
    gifterRows() { return top(this.gifters, 10); }
    likerRows(withRound) {
      return top(this.likers, 10).map(([u, t]) => [u, t, withRound && this.round_likes ? (this.round_likes.get(u) || 0) : 0]);
    }
  }

  // ------------------------------------------------------------------ Trivia / Trivia+
  class TriviaSim extends DemoBase {
    constructor(plus) {
      super(plus ? 'triviaplus' : 'trivia');
      this.plus = !!plus;
      this.title = plus ? 'TRIVIA PLUS' : 'MATH TRIVIA';
      this.mode = 'speed';
      this.round_likes = new Map();
      this.streaks = new Map();
      this.solved = new Set();
      this.newRound(Date.now());
    }
    newRound(now) {
      this.round += 1;
      const a = 1 + rand(20), b = 1 + rand(20);
      this.question = `${a} + ${b}`;
      this.answer = a + b;
      this.round_likes.clear();
      this.solved = new Set();
      this.roundStart = now;
      this.roundEnds = now + 30000;
      this.nextCorrectAt = now + 2200 + rand(2800);
    }
    finishRound(now) {
      if (this.round >= this.rounds_total) {
        const t = top(this.scores, 1)[0];
        this.emit({ type: 'match_end', winner: t ? t[0] : null, score: t ? t[1] : 0, top: top(this.scores, 10) });
        this.match += 1;
        this.round = 0;
        this.scores.clear();
        if (this.plus) this.streaks.clear();
        this.leader = null;
      }
      this.newRound(now);
    }
    randomEvent(now) {
      const r = Math.random();
      if (r < 0.30) {
        const u = this.pickUser();
        const n = 1 + rand(8);
        bump(this.likers, u, n);
        bump(this.round_likes, u, n);
        return;
      }
      if (r < 0.38) {
        const u = this.pickUser();
        const gift = pick(GIFTS);
        bump(this.gifters, u, gift[1]);
        return;
      }
      const u = this.pickUser();
      if (now >= this.nextCorrectAt && Math.random() < 0.62) {
        if (this.solved.has(u)) return;
        const streak = this.streaks.get(u) || 0;
        const base = this.plus ? 1 + Math.floor(streak / 3) : 1;
        const bonus = Math.min(10, Math.floor((this.round_likes.get(u) || 0) / 5));
        const elapsed = Math.max(0, (now - this.roundStart) / 1000);
        const speed = Math.max(0, Math.round(5 * Math.max(0, 1 - elapsed / 30)));
        const pts = base + bonus + speed;
        bump(this.scores, u, pts);
        this.solved.add(u);
        pushRecent(this.recent, { user: u, text: String(this.answer), ok: true, points: pts, speed: speed }, 8);
        if (this.plus) {
          const ns = streak + 1;
          this.streaks.set(u, ns);
          if (ns >= 3 && ns % 3 === 0) this.emit({ type: 'streak', user: u, streak: ns });
        }
        this.emit({ type: 'trivia_correct', user: u, option: String(this.answer), points: pts, speed: speed });
        this.checkLead();
        this.finishRound(now);
      } else {
        let v = this.answer + pick([-3, -2, -1, 1, 2, 3]);
        if (v < 0) v = Math.abs(v) + 1;
        if (v === this.answer) v += 1;
        if (this.plus) this.streaks.set(u, 0);
        pushRecent(this.recent, { user: u, text: String(v), ok: false, points: 0 }, 8);
        this.emit({ type: 'trivia_wrong', user: u, option: String(v) });
      }
    }
    tick(now) {
      this.tickViewers(now);
      if (now >= this.roundEnds) {
        this.emit({ type: 'round_timeout', answer: String(this.answer) });
        this.finishRound(now);
      }
    }
    snapshot() {
      const s = {
        type: 'state', game: this.game, title: this.title, question: this.question,
        round: this.round, rounds_total: this.rounds_total, match: this.match,
        mode: this.mode, time_left: Math.max(0, Math.floor((this.roundEnds - Date.now()) / 1000) + 1),
        scores: this.scoreRows(), recent: this.recent.slice(0, 8), leader: this.leader,
        show_scores: this.show_scores, likers: this.likerRows(true), gifters: this.gifterRows(),
        viewers: this.viewers, status: this.status
      };
      if (this.plus) s.streaks = top(this.streaks, 10);
      return s;
    }
  }

  // ------------------------------------------------------------------ Guess Word
  class GuessWordSim extends DemoBase {
    constructor() {
      super('guessword');
      this.title = 'GUESS THE WORD';
      this.pendingFinish = 0;
      this.newWord();
    }
    newWord() {
      let w = pick(WORDS);
      for (let i = 0; i < 4 && w === this.secret; i++) w = pick(WORDS);
      this.secret = w;
      this.revealed = new Set();
      this.hints_left = 3;
      this.recent = [];
      this.pendingFinish = 0;
      this.round += 1;
    }
    masked() {
      return this.secret.split('').map((c, i) => this.revealed.has(i) ? c : '_').join(' ');
    }
    finishWord() {
      if (this.round >= this.rounds_total) {
        const t = top(this.scores, 1)[0];
        this.emit({ type: 'match_end', winner: t ? t[0] : null, score: t ? t[1] : 0, top: top(this.scores, 10) });
        this.match += 1;
        this.round = 0;
        this.scores.clear();
        this.leader = null;
      }
      this.newWord();
    }
    randomEvent(now) {
      if (this.pendingFinish) return;
      const r = Math.random();
      if (r < 0.25) {
        bump(this.likers, this.pickUser(), 1 + rand(8));
        return;
      }
      if (r < 0.43) {
        const u = this.pickUser();
        const gift = pick(GIFTS);
        bump(this.gifters, u, gift[1] * 1);
        if (this.hints_left > 0) {
          const hidden = [];
          for (let i = 0; i < this.secret.length; i++) if (!this.revealed.has(i)) hidden.push(i);
          if (hidden.length) {
            const idx = pick(hidden);
            this.revealed.add(idx);
            this.hints_left = Math.max(0, this.hints_left - 1);
            this.emit({ type: 'word_hint', user: u, letter: this.secret[idx] });
          }
        }
        return;
      }
      const u = this.pickUser();
      if (Math.random() < 0.55) {
        let g = pick(WRONG_WORDS);
        if (g === this.secret) g = 'cat';
        pushRecent(this.recent, { user: u, text: g, ok: false, points: 0 }, 8);
        this.emit({ type: 'trivia_wrong', user: u, option: g });
      } else {
        bump(this.scores, u, 1);
        for (let i = 0; i < this.secret.length; i++) this.revealed.add(i);
        pushRecent(this.recent, { user: u, text: this.secret, ok: true, points: 1 }, 8);
        this.emit({ type: 'word_correct', user: u, word: this.secret });
        this.checkLead();
        this.pendingFinish = now + 1300;
      }
    }
    tick(now) {
      this.tickViewers(now);
      if (this.pendingFinish && now >= this.pendingFinish) this.finishWord();
    }
    snapshot() {
      return {
        type: 'state', game: 'guessword', title: this.title,
        masked: this.masked(), word_len: this.secret.length,
        round: this.round, rounds_total: this.rounds_total, match: this.match,
        scores: this.scoreRows(), recent: this.recent.slice(0, 8), leader: this.leader,
        hints_left: this.hints_left, show_scores: this.show_scores,
        likers: this.likerRows(false), gifters: this.gifterRows(),
        viewers: this.viewers, status: this.status
      };
    }
  }

  // ------------------------------------------------------------------ Chess
  class ChessSim extends DemoBase {
    constructor() {
      super('chess');
      this.title = 'CHESS SOLVER';
      this.mode = 'speed';
      this.show_scores = false;
      this.show_notation = false;
      this.puzzleIndex = 0;
      this.newPuzzle(Date.now());
    }
    newPuzzle(now) {
      this.round += 1;
      const p = PUZZLES[this.puzzleIndex % PUZZLES.length];
      this.puzzleIndex += 1;
      this.puzzle = p;
      this.board = clone(p.start_board);
      this.turn = p.turn;
      this.solution = null;
      this.revealed = false;
      this.holdUntil = 0;
      this.last_guess = null;
      this.hints_left = 2;
      this.roundStart = now;
      this.roundEnds = now + 45000;
      this.solveAt = now + 4500 + rand(2500);
      this.wrongAt = now + 1800;
    }
    finishPuzzle(now) {
      if (this.round >= this.rounds_total) {
        const t = top(this.scores, 1)[0];
        this.emit({ type: 'match_end', winner: t ? t[0] : null, score: t ? t[1] : 0, top: top(this.scores, 10) });
        this.match += 1;
        this.round = 0;
        this.scores.clear();
        this.leader = null;
      }
      this.newPuzzle(now);
    }
    randomEvent(now) {
      const r = Math.random();
      if (r < 0.22) {
        bump(this.likers, this.pickUser(), 1 + rand(8));
        return;
      }
      if (r < 0.37 && !this.revealed) {
        const u = this.pickUser();
        const gift = pick(GIFTS);
        bump(this.gifters, u, gift[1]);
        if (this.hints_left > 0) {
          this.hints_left = Math.max(0, this.hints_left - 1);
          this.emit({ type: 'chess_hint', user: u, piece: this.puzzle.solution[0] });
        }
        return;
      }
      if (this.revealed) return;
      if (now >= this.solveAt) {
        const u = this.pickUser();
        const elapsed = Math.max(0, (now - this.roundStart) / 1000);
        const speed = Math.max(0, Math.round(5 * Math.max(0, 1 - elapsed / 45)));
        const pts = 1 + speed;
        bump(this.scores, u, pts);
        pushRecent(this.recent, { user: u, text: this.puzzle.solution, ok: true, points: pts }, 8);
        this.board = clone(this.puzzle.mate_board);
        this.solution = this.puzzle.solution;
        this.revealed = true;
        this.last_guess = { from: this.puzzle.from, to: this.puzzle.to,
                             san: this.puzzle.solution, user: u, ok: true };
        this.emit({ type: 'chess_correct', user: u, move: this.puzzle.solution, points: pts });
        this.checkLead();
        this.emit({ type: 'round_solved', answer: this.puzzle.solution });
        this.holdUntil = now + 8000;
        return;
      }
      if (now >= this.wrongAt) {
        const u = this.pickUser();
        const w = this.puzzle.wrong;
        this.last_guess = { from: w.from, to: w.to, san: w.san, user: u, ok: false };
        pushRecent(this.recent, { user: u, text: w.san, ok: false, points: 0 }, 8);
        this.emit({ type: 'trivia_wrong', user: u, option: w.san });
        this.wrongAt = now + 2600;
      }
    }
    tick(now) {
      this.tickViewers(now);
      if (!this.revealed && now >= this.roundEnds) {
        this.board = clone(this.puzzle.mate_board);
        this.solution = this.puzzle.solution;
        this.revealed = true;
        this.holdUntil = now + 8000;
        this.emit({ type: 'round_timeout', answer: this.puzzle.solution });
      } else if (this.revealed && now >= this.holdUntil) {
        this.finishPuzzle(now);
      }
    }
    snapshot() {
      return {
        type: 'state', game: 'chess', title: this.title, board: this.board, turn: this.turn,
        question: 'find the mate in 1', solution: this.solution,
        show_scores: this.show_scores || this.revealed,
        show_notation: this.show_notation,
        hold_left: this.revealed ? Math.max(0, Math.floor((this.holdUntil - Date.now()) / 1000) + 1) : 0,
        last_guess: this.last_guess,
        round: this.round, rounds_total: this.rounds_total, match: this.match, mode: this.mode,
        time_left: Math.max(0, Math.floor((this.roundEnds - Date.now()) / 1000) + 1),
        scores: this.scoreRows(), recent: this.recent.slice(0, 8), leader: this.leader,
        hints_left: this.hints_left, likers: this.likerRows(false), gifters: this.gifterRows(),
        viewers: this.viewers, status: this.status
      };
    }
  }

  // ------------------------------------------------------------------ Shell Game
  class ShellSim extends DemoBase {
    constructor() {
      super('shellgame');
      this.title = 'SHELL GAME';
      this.mode = 'speed';
      this.round_likes = new Map();
      this.liker_recent = [];
      this.streaks = new Map();
      this.guessed = new Map();
      this.last_points = new Map();
      this.last_result = null;
      this.hintUntil = 0;
      this.phase = 'reveal';
      this.newRound(Date.now());
    }
    makeSwaps() {
      const seq = [];
      let prev = null;
      for (let i = 0; i < 10; i++) {
        let a = rand(3), b = rand(3);
        while (b === a) b = rand(3);
        let key = [a, b].sort().join('-');
        if (prev && key === prev) {
          const pairs = [];
          for (let x = 0; x < 3; x++) for (let y = x + 1; y < 3; y++) if ([x, y].sort().join('-') !== prev) pairs.push([x, y]);
          const p = pick(pairs);
          a = p[0]; b = p[1];
          key = [a, b].sort().join('-');
        }
        prev = key;
        seq.push([a, b]);
      }
      return seq;
    }
    newRound(now) {
      this.round += 1;
      this.prize_cup = rand(3);
      this.cup_at = [0, 1, 2];
      this.swap_seq = this.makeSwaps();
      this.swap_index = 0;
      this.guessed = new Map();
      this.last_points = new Map();
      this.round_likes.clear();
      this.last_result = null;
      this.phase = 'reveal';
      this.phase_started = now;
      this.phase_ends = now + 2000;
      this.message = 'Watch the prize under the cup...';
    }
    startShuffle(now) {
      this.phase = 'shuffle';
      this.phase_started = now;
      this.phase_ends = now + this.swap_seq.length * 450;
      this.message = 'Shuffling - follow the prize!';
    }
    startGuessing(now) {
      this.phase = 'guessing';
      this.phase_started = now;
      this.phase_ends = now + 10000;
      this.message = 'Where is the prize? Type 1, 2 or 3 in chat!';
    }
    finishRound(now) {
      const prizePos = this.cup_at.indexOf(this.prize_cup);
      const winners = [];
      for (const [u, pos] of this.guessed.entries()) if (pos === prizePos) winners.push(u);
      this.phase = 'result';
      this.phase_started = now;
      this.phase_ends = now + 4000;
      if (winners.length) {
        const pts = this.last_points.get(winners[0]) || 0;
        this.message = `Cup ${prizePos + 1} had the prize! Winners: ${winners.slice(0, 3).join(', ')}`;
        this.last_result = { user: winners[0], guessed: prizePos, prize_pos: prizePos, winner: true, points: pts };
      } else if (this.guessed.size) {
        const first = this.guessed.entries().next().value;
        this.message = `${first[0]} guessed cup ${first[1] + 1} - wrong! The prize was under cup ${prizePos + 1}`;
        this.last_result = { user: first[0], guessed: first[1], prize_pos: prizePos, winner: false, points: 0 };
      } else {
        this.message = `Nobody guessed - the prize was under cup ${prizePos + 1}!`;
        this.last_result = { user: null, guessed: null, prize_pos: prizePos, winner: false, points: 0 };
      }
      this.emit({ type: 'shell_reveal', prize_pos: prizePos, winners: winners.slice(0, 3), answer: prizePos + 1 });
    }
    nextRound(now) {
      if (this.round >= this.rounds_total) {
        const t = top(this.scores, 1)[0];
        this.emit({ type: 'match_end', winner: t ? t[0] : null, score: t ? t[1] : 0, top: top(this.scores, 10) });
        this.match += 1;
        this.round = 0;
        this.scores.clear();
        this.streaks.clear();
        this.recent = [];
        this.leader = null;
      }
      this.newRound(now);
    }
    randomEvent(now) {
      const r = Math.random();
      if (r < 0.20) {
        const u = this.pickUser();
        const n = 1 + rand(8);
        bump(this.likers, u, n);
        bump(this.round_likes, u, n);
        this.liker_recent.push([now, u, n]);
        while (this.liker_recent.length && this.liker_recent[0][0] < now - 60000) this.liker_recent.shift();
        return;
      }
      if (r < 0.28) {
        const u = this.pickUser();
        const gift = pick(GIFTS);
        bump(this.gifters, u, gift[1]);
        this.hintUntil = now + 1600;
        this.emit({ type: 'shell_hint', user: u });
        return;
      }
      if (this.phase !== 'guessing') return;
      const u = this.pickUser();
      if (this.guessed.has(u)) return;
      const pos = rand(3);
      this.guessed.set(u, pos);
      const prizePos = this.cup_at.indexOf(this.prize_cup);
      const ok = pos === prizePos;
      const bonus = ok ? Math.min(10, Math.floor((this.round_likes.get(u) || 0) / 5)) : 0;
      let speed = 0, pts = 0;
      if (ok) {
        const secondsLeft = Math.max(0, (this.phase_ends - now) / 1000);
        speed = Math.round(20 * secondsLeft / 10.0);
        pts = 100 + speed + bonus;
        bump(this.scores, u, pts);
        bump(this.streaks, u, 1);
        this.last_points.set(u, pts);
        this.emit({ type: 'shell_correct', user: u, pos: pos + 1, points: pts, speed: speed });
        this.checkLead();
      } else {
        this.streaks.set(u, 0);
      }
      pushRecent(this.recent, { user: u, text: String(pos + 1), ok: ok, points: pts, speed: speed }, 10);
    }
    tick(now) {
      this.tickViewers(now);
      if (this.phase === 'reveal') {
        if (now >= this.phase_ends) this.startShuffle(now);
      } else if (this.phase === 'shuffle') {
        const target = Math.min(this.swap_seq.length, Math.floor((now - this.phase_started) / 450));
        while (this.swap_index < target) {
          const sw = this.swap_seq[this.swap_index];
          const tmp = this.cup_at[sw[0]];
          this.cup_at[sw[0]] = this.cup_at[sw[1]];
          this.cup_at[sw[1]] = tmp;
          this.swap_index += 1;
        }
        if (this.swap_index >= this.swap_seq.length) this.startGuessing(now);
      } else if (this.phase === 'guessing') {
        if (now >= this.phase_ends) this.finishRound(now);
      } else if (this.phase === 'result') {
        if (now >= this.phase_ends) this.nextRound(now);
      }
    }
    snapshot() {
      const now = Date.now();
      while (this.liker_recent.length && this.liker_recent[0][0] < now - 60000) this.liker_recent.shift();
      const rl = new Map();
      for (const [, u, n] of this.liker_recent) bump(rl, u, n);
      const prizePos = this.cup_at.indexOf(this.prize_cup);
      return {
        type: 'state', game: 'shellgame', title: this.title,
        round: this.round, rounds_total: this.rounds_total, match: this.match, mode: this.mode,
        phase: this.phase,
        phase_left: Math.round(Math.max(0, (this.phase_ends - now) / 1000) * 100) / 100,
        time_left: this.phase === 'guessing' ? Math.max(0, Math.floor((this.phase_ends - now) / 1000) + 1) : 0,
        prize_cup: this.prize_cup, prize_pos: prizePos, cup_at: this.cup_at.slice(),
        swap_seq: this.swap_seq, swap_index: this.swap_index, swap_total: this.swap_seq.length,
        swap_interval: 0.45,
        guessed_pos: this.last_result ? this.last_result.guessed : null,
        winner: this.last_result ? this.last_result.winner : null,
        last_result: this.last_result,
        hint: now < this.hintUntil, message: this.message,
        scores: this.scoreRows(), recent: this.recent.slice(0, 10), leader: this.leader,
        show_scores: this.show_scores,
        likers: top(this.likers, 10).map(([u, t]) => [u, t, rl.get(u) || 0]),
        gifters: this.gifterRows(), viewers: this.viewers, status: this.status
      };
    }
  }

  // ------------------------------------------------------------------ Gift Boss Battle
  class BossSim extends DemoBase {
    constructor() {
      super('boss');
      this.level = 1;
      this.boss_idx = 0;
      this.boss_max = 500;
      this.boss_hp = 500;
      this.hype = 0;
      this.hype_max = 500; // demo pacing (the hosted game starts at 1000)
      this.fever_until = 0;
      this.rose_petals = 0;
      this.storms = 0;
      this.power = 0;
      this.diamond_drops = 0;
      this.total_diamonds = 0;
      this.like_events = [];
      this.leader_gifter = null;
      this.show_scores = false;
    }
    applyDamage(amount, now) {
      this.boss_hp -= amount;
      if (this.boss_hp <= 0) {
        this.level += 1;
        this.boss_idx += 1;
        this.storms = 0;
        this.rose_petals = 0;
        this.power = 0;
        this.boss_max = Math.floor(this.boss_max * 1.35);
        this.boss_hp = this.boss_max;
        this.emit({ type: 'levelup', level: this.level });
      }
    }
    fever(now) { return now < this.fever_until; }
    randomEvent(now) {
      const r = Math.random();
      if (r < 0.12) {
        const u = this.pickUser();
        const heal = Math.max(1, Math.round(this.boss_max * 0.05));
        const before = this.boss_hp;
        this.boss_hp = Math.min(this.boss_max, this.boss_hp + heal);
        this.emit({ type: 'heal', user: u, hp: this.boss_hp - before });
        return;
      }
      if (r < 0.70) {
        const u = this.pickUser();
        const gifts = [['Rose', 1], ['Rose', 1], ['Rose', 1], ['Rose', 1], ['Rose', 1], ['Rose', 1],
                       ['TikTok', 1], ['TikTok', 1], ['TikTok', 1], ['TikTok', 1],
                       ['Finger Heart', 5], ['Finger Heart', 5], ['Finger Heart', 5],
                       ['Ice Cream Cone', 1], ['Ice Cream Cone', 1], ['Ice Cream Cone', 1], ['Ice Cream Cone', 1],
                       ['Donut', 30], ['Donut', 30], ['Galaxy', 1000]];
        const gift = pick(gifts);
        const diamonds = gift[1];
        const repeat = pick([1, 1, 1, 2, 3]);
        const name = gift[0];
        let dmg = diamonds * repeat * this.level;
        if (this.fever(now)) dmg *= 2;
        dmg = Math.round(dmg * (1 + this.power));
        bump(this.gifters, u, diamonds * repeat);
        this.total_diamonds += diamonds * repeat;
        this.applyDamage(dmg, now);
        this.emit({ type: 'gift', user: u, name: name, diamonds: diamonds * repeat });
        if (name.toLowerCase().indexOf('rose') >= 0) {
          this.rose_petals += Math.max(1, repeat);
          while (this.rose_petals >= 25) {
            this.rose_petals -= 25;
            const storm = 200 * this.level;
            this.applyDamage(storm, now);
            this.storms += 1;
            this.emit({ type: 'storm', count: 1 });
          }
        }
        const t = top(this.gifters, 1)[0];
        if (t && t[0] !== this.leader_gifter) {
          this.leader_gifter = t[0];
          this.emit({ type: 'lead', user: t[0], score: t[1] });
        }
        return;
      }
      const u = this.pickUser();
      const n = 10 + rand(50);
      bump(this.likers, u, n);
      this.like_events.push([now, u, n]);
      while (this.like_events.length && this.like_events[0][0] < now - 60000) this.like_events.shift();
      if (this.likers.get(u) - n < 30) {
        this.power = Math.min(1, this.power + 0.02);
        this.diamond_drops += 1;
        this.emit({ type: 'diamond', count: 1 });
      }
      this.hype += n;
      if (this.hype >= this.hype_max) {
        this.hype = 0;
        this.hype_max = Math.floor(this.hype_max * 1.2);
        this.fever_until = now + 30000;
        this.emit({ type: 'fever' });
      }
    }
    tick(now) {
      this.tickViewers(now);
      while (this.like_events.length && this.like_events[0][0] < now - 60000) this.like_events.shift();
    }
    snapshot() {
      const now = Date.now();
      const rl = new Map();
      for (const [, u, n] of this.like_events) bump(rl, u, n);
      return {
        type: 'state', game: 'boss',
        hp: Math.max(0, this.boss_hp), max: this.boss_max, level: this.level,
        boss: BOSSES[this.boss_idx % BOSSES.length], emoji: BOSS_EMOJI[this.boss_idx % BOSS_EMOJI.length],
        hype: this.hype, hype_max: this.hype_max, fever: this.fever(now),
        gifters: top(this.gifters, 10),
        likers: top(this.likers, 10).map(([u, t]) => [u, t, rl.get(u) || 0]),
        viewers: this.viewers, roses: this.rose_petals, rose_need: 25,
        power: Math.round(this.power * 1000) / 1000, diamonds: this.total_diamonds,
        status: this.status
      };
    }
  }

  // ------------------------------------------------------------------ controller
  const GAME_NAMES = ['trivia', 'triviaplus', 'guessword', 'chess', 'shellgame', 'boss'];
  let current = null;
  let handlers = null;
  let stateTimer = null;
  let eventTimer = null;
  let activeGame = null;

  function makeSim(name) {
    switch (name) {
      case 'trivia': return new TriviaSim(false);
      case 'triviaplus': return new TriviaSim(true);
      case 'guessword': return new GuessWordSim();
      case 'chess': return new ChessSim();
      case 'shellgame': return new ShellSim();
      case 'boss': return new BossSim();
      default: return new TriviaSim(false);
    }
  }

  function push() {
    if (!current || !handlers) return;
    try {
      handlers.onState(current.snapshot());
    } catch (err) {
      console.error('[OverlayDemo] onState failed', err);
    }
    const evs = current.drain();
    for (const e of evs) {
      try {
        if (handlers.onEvent) handlers.onEvent(e);
      } catch (err) {
        console.error('[OverlayDemo] onEvent failed', err);
      }
    }
  }

  function start(name, h) {
    stop();
    const key = String(name || 'trivia').toLowerCase();
    activeGame = GAME_NAMES.indexOf(key) >= 0 ? key : 'trivia';
    handlers = h || {};
    current = makeSim(activeGame);
    push();
    stateTimer = setInterval(() => {
      if (!current) return;
      current.tick(Date.now());
      push();
    }, 200);
    eventTimer = setInterval(() => {
      if (!current) return;
      current.randomEvent(Date.now());
      push();
    }, 620);
  }

  function stop() {
    if (stateTimer) clearInterval(stateTimer);
    if (eventTimer) clearInterval(eventTimer);
    stateTimer = null;
    eventTimer = null;
    current = null;
    handlers = null;
  }

  window.OverlayDemo = {
    start: start,
    stop: stop,
    games: GAME_NAMES.slice(),
    get activeGame() { return activeGame; },
    get snapshot() { return current ? current.snapshot() : null; }
  };
})();
