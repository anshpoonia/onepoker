"""Inkling: one player draws a secret word, everyone else races to guess it.

A game is a number of laps; in each lap every player draws once. A turn goes:

  choose   the artist picks one of the offered words (easy / medium / hard,
           plus one of the room's own words if the host added some)
  draw     the artist draws; everyone else types guesses. The faster you get
           it, the more you score; the artist scores for every player who
           gets it. Harder words are worth more to everyone.
  reveal   the word is shown with the points from the turn

The drawing itself is a list of small ops streamed from the artist; the engine
only validates and stores them (see ``check_ops``). It never sends the word to
anyone who hasn't guessed it, so it can't be read out of the browser.

Pure and deterministic given an rng: no clock, no network. The room supplies
"how much time was left" when a guess lands, and drives the phase timers.
"""
from __future__ import annotations

import re
import unicodedata

from .words import BANK

LEVELS = {"easy": 1.0, "medium": 1.25, "hard": 1.5, "custom": 1.25}
W, H = 1000, 750  # the canvas's logical size
COLORS = 22  # palette entries (the client defines the actual colours)
SIZES = 5  # brush sizes
MAX_OPS_PER_MESSAGE = 80
MAX_POINTS_PER_MESSAGE = 600
MAX_OPS = 8000  # per drawing
MAX_POINTS = 60000  # per drawing
CUSTOM_MAX = 300
CUSTOM_WORD_MAX = 32

STROKE, MORE, FILL, UNDO, CLEAR = 0, 1, 2, 3, 4


class InklingError(Exception):
    pass


# ------------------------------------------------------------------ words

_ARTICLES = ("a", "an", "the")


def normalize(text: str) -> str:
    """Lower-case letters and digits only, accents dropped, a leading article ignored."""
    t = unicodedata.normalize("NFKD", str(text).lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    parts = re.findall(r"[a-z0-9]+", t)
    if len(parts) > 1 and parts[0] in _ARTICLES:
        parts = parts[1:]
    return "".join(parts)


def distance(a: str, b: str, cap: int = 3) -> int:
    """Levenshtein distance, giving up (returning ``cap``) once it's clearly far."""
    if abs(len(a) - len(b)) >= cap:
        return cap
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) >= cap:
            return cap
        prev = cur
    return min(prev[-1], cap)


def judge(guess: str, word: str) -> str:
    """"exact", "close" (one typo away — two for long words) or "wrong"."""
    g, w = normalize(guess), normalize(word)
    if not g:
        return "wrong"
    if g == w:
        return "exact"
    if len(w) >= 4:
        allowed = 2 if len(w) >= 8 else 1
        if distance(g, w) <= allowed:
            return "close"
    return "wrong"


def mask_of(word: str, revealed) -> list[str]:
    """The word as blanks: letters and digits hidden unless revealed, everything else shown."""
    shown = set(revealed)
    return [ch if (not ch.isalnum() or i in shown) else "_" for i, ch in enumerate(word)]


def parse_custom(text) -> list[str]:
    """The host's own words: comma (or newline) separated, de-duplicated."""
    out, seen = [], set()
    for raw in re.split(r"[,\n;]+", str(text or "")):
        w = re.sub(r"\s+", " ", raw).strip()[:CUSTOM_WORD_MAX].strip()
        key = normalize(w)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(w)
        if len(out) >= CUSTOM_MAX:
            break
    return out


def round5(x: float) -> int:
    return int(5 * round(x / 5))


# ------------------------------------------------------------------ drawing data

def _coords(vals) -> int:
    if len(vals) < 2 or len(vals) % 2:
        raise InklingError("Bad drawing data")
    for i, v in enumerate(vals):
        if isinstance(v, bool) or not isinstance(v, int):
            raise InklingError("Bad drawing data")
        if not 0 <= v <= (W if i % 2 == 0 else H):
            raise InklingError("Bad drawing data")
    return len(vals) // 2


def check_ops(ops) -> tuple[list, int]:
    """Validate a batch of drawing ops; return (ops, number of points).

    [0, colour, size, x, y, x, y, …]   start a stroke
    [1, x, y, …]                       more points for the current stroke
    [2, colour, x, y]                  flood fill
    [3]                                undo the last stroke / fill / clear
    [4]                                clear the canvas
    """
    if not isinstance(ops, list) or not ops or len(ops) > MAX_OPS_PER_MESSAGE:
        raise InklingError("Bad drawing data")
    points = 0
    out = []
    for op in ops:
        if not isinstance(op, list) or not op or not isinstance(op[0], int) or isinstance(op[0], bool):
            raise InklingError("Bad drawing data")
        kind = op[0]
        if kind == STROKE:
            if len(op) < 5 or not all(isinstance(v, int) and not isinstance(v, bool) for v in op[1:3]):
                raise InklingError("Bad drawing data")
            if not (0 <= op[1] < COLORS and 0 <= op[2] < SIZES):
                raise InklingError("Bad drawing data")
            points += _coords(op[3:])
        elif kind == MORE:
            points += _coords(op[1:])
        elif kind == FILL:
            if len(op) != 4 or isinstance(op[1], bool) or not isinstance(op[1], int) or not 0 <= op[1] < COLORS:
                raise InklingError("Bad drawing data")
            points += _coords(op[2:])
        elif kind in (UNDO, CLEAR):
            if len(op) != 1:
                raise InklingError("Bad drawing data")
        else:
            raise InklingError("Bad drawing data")
        out.append(list(op))
    if points > MAX_POINTS_PER_MESSAGE:
        raise InklingError("Bad drawing data")
    return out, points


# ------------------------------------------------------------------ the game

class Game:
    def __init__(self):
        self.ids: list[str] = []  # everyone playing, in seat order
        self.scores: dict[str, int] = {}
        self.laps = 3
        self.lap = 0
        self.queue: list[str] = []  # who still draws this lap
        self.artist: str | None = None
        self.phase = "choose"
        self.round = 0  # bumps on every phase change (stale-request guard)
        self.seq = 0
        self.turn = 0
        self.options: list[dict] = []
        self.word: str | None = None
        self.level: str | None = None
        self.revealed: list[int] = []
        self.hints_total = 0
        self.solved: dict[str, dict] = {}  # pid -> {"pts", "order"}
        self.gained: dict[str, int] = {}
        self.ops: list = []
        self.points = 0
        self.used: list[str] = []
        self.history: list[dict] = []
        self.ended_by: str | None = None
        self.custom: list[str] = []
        self.custom_only = False
        self.hints = True
        self.winners: list[str] = []
        self.winner: str | None = None
        self.log: list[dict] = []

    # ------------------------------------------------------------ setup

    @classmethod
    def start(cls, ids, *, laps: int = 3, rng, custom=(), custom_only: bool = False, hints: bool = True) -> "Game":
        ids = list(ids)
        if len(ids) < 2:
            raise InklingError("Inkling needs at least 2 players")
        custom = list(custom)
        if custom_only and len(custom) < 3:
            raise InklingError("Add at least 3 words of your own, or turn off “only our words”")
        g = cls()
        g.ids = ids
        g.scores = {p: 0 for p in ids}
        g.laps = laps
        g.custom = custom
        g.custom_only = custom_only
        g.hints = hints
        g._next_turn(rng)
        return g

    # ------------------------------------------------------------ queries

    @property
    def mult(self) -> float:
        return LEVELS.get(self.level or "easy", 1.0)

    def guessers(self) -> list[str]:
        return [p for p in self.ids if p != self.artist]

    def knows(self, pid) -> bool:
        return pid == self.artist or pid in self.solved or self.phase in ("reveal", "over")

    def all_in(self, present) -> bool:
        if self.phase == "choose":
            return self.artist not in present
        if self.phase == "draw":
            if self.artist not in present:
                return True
            here = [p for p in self.guessers() if p in present]
            return all(p in self.solved for p in here)
        return False

    def word_in(self, text) -> bool:
        """Is the artist trying to type the answer?"""
        w = normalize(self.word or "")
        return bool(w) and w in normalize(text)

    # MatchRoom's turn-clock interface: the room runs a phase clock instead.
    def on_clock(self):
        return None

    def between(self) -> bool:
        return False

    def advance(self, rng) -> None:
        pass

    def auto_move(self) -> None:
        pass

    def is_playing(self, pid) -> bool:
        return self.phase != "over" and pid in self.ids

    def has_player(self, pid) -> bool:
        return pid in self.ids

    # ------------------------------------------------------------ turns

    def _bump(self) -> None:
        self.seq += 1

    def _set_phase(self, phase) -> None:
        self.phase = phase
        self.round += 1
        self._bump()

    def _options(self, rng) -> list[dict]:
        used = {normalize(w) for w in self.used}

        def draw(pool, n, level, taken):
            fresh = [w for w in pool if normalize(w) not in used and normalize(w) not in taken]
            if len(fresh) < n:
                fresh = [w for w in pool if normalize(w) not in taken]
            picks = rng.sample(fresh, min(n, len(fresh)))
            taken.update(normalize(w) for w in picks)
            return [{"word": w, "level": level} for w in picks]

        taken: set = set()
        if self.custom_only:
            return draw(self.custom, 3, "custom", taken)
        out = []
        for level in ("easy", "medium", "hard"):
            out += draw(BANK[level], 1, level, taken)
        if self.custom:
            out += draw(self.custom, 1, "custom", taken)
        return out

    def _next_turn(self, rng) -> None:
        self.queue = [p for p in self.queue if p in self.ids]
        if not self.queue:
            self.lap += 1
            if self.lap > self.laps:
                self._finish()
                return
            self.queue = list(self.ids)
        self.artist = self.queue.pop(0)
        self.turn += 1
        self.options = self._options(rng)
        self.word = None
        self.level = None
        self.revealed = []
        self.hints_total = 0
        self.solved = {}
        self.gained = {}
        self.ops = []
        self.points = 0
        self.ended_by = None
        self._set_phase("choose")

    def pick(self, pid, index) -> None:
        if self.phase != "choose":
            raise InklingError("The word is already chosen")
        if pid != self.artist:
            raise InklingError("It's not your turn to draw")
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(self.options):
            raise InklingError("Pick one of the words")
        choice = self.options[index]
        self.word = choice["word"]
        self.level = choice["level"]
        self.used.append(self.word)
        self.options = []
        letters = sum(ch.isalnum() for ch in self.word)
        self.hints_total = 0 if not self.hints else 0 if letters <= 3 else 1 if letters <= 5 else 2
        self._set_phase("draw")
        self._say(f"✏️ Round {self.lap} — {{{self.artist}}} is drawing", kind="system")

    def guess(self, pid, text, frac_left: float) -> str:
        """Returns "correct", "close" or "wrong"."""
        if self.phase != "draw":
            raise InklingError("Nothing to guess right now")
        if pid == self.artist:
            raise InklingError("You're the one drawing!")
        if pid not in self.ids:
            raise InklingError("You're not in this game")
        if pid in self.solved:
            raise InklingError("You already got it")
        verdict = judge(text, self.word)
        if verdict == "exact":
            order = len(self.solved) + 1
            frac = min(1.0, max(0.0, frac_left))
            bonus = {1: 50, 2: 25}.get(order, 0)
            pts = round5((50 + 250 * frac + bonus) * self.mult)
            self.solved[pid] = {"pts": pts, "order": order}
            self.scores[pid] = self.scores.get(pid, 0) + pts
            self._say(f"guessed it! (+{pts})", pid=pid, kind="win")
            self._bump()
            return "correct"
        return "close" if verdict == "close" else "wrong"

    def reveal_hint(self, rng) -> bool:
        if self.phase != "draw" or len(self.revealed) >= self.hints_total:
            return False
        hidden = [i for i, ch in enumerate(self.word) if ch.isalnum() and i not in self.revealed]
        if len(hidden) <= 1:
            return False
        self.revealed.append(rng.choice(hidden))
        self._bump()
        return True

    def _end_turn(self, why: str) -> None:
        guessers = self.guessers()
        artist_pts = 0
        if self.artist in self.ids and guessers and self.solved:
            artist_pts = round5(300 * self.mult * len(self.solved) / len(guessers))
            self.scores[self.artist] = self.scores.get(self.artist, 0) + artist_pts
        self.gained = {p: s["pts"] for p, s in self.solved.items()}
        if self.artist in self.ids:
            self.gained[self.artist] = artist_pts
        self.ended_by = why
        self.history.append({
            "turn": self.turn, "lap": self.lap, "artist": self.artist, "word": self.word, "level": self.level,
            "solvers": sorted(self.solved, key=lambda p: self.solved[p]["order"]), "of": len(guessers),
            "artist_pts": artist_pts,
        })
        lead = {"solved": "Everyone got it!", "time": "Time's up!", "artist_left": "The artist left.",
                "artist_away": "The artist went missing."}.get(why, "")
        self._say(f"💡 {lead} The word was “{self.word}”", kind="system")
        self._set_phase("reveal")

    def resolve(self, rng, present=None) -> None:
        """End the current phase (its clock ran out, or everyone is done)."""
        if self.phase == "choose":
            if present is not None and self.artist not in present:
                self._say("is away — skipping their turn", pid=self.artist, kind="system")
                self._next_turn(rng)
            else:
                self.pick(self.artist, rng.randrange(len(self.options)))
        elif self.phase == "draw":
            if self.guessers() and all(p in self.solved for p in self.guessers()):
                why = "solved"
            elif present is not None and self.artist not in present:
                why = "artist_away"
            elif present is not None and all(p in self.solved for p in self.guessers() if p in present):
                why = "solved"
            else:
                why = "time"
            self._end_turn(why)
        elif self.phase == "reveal":
            self._next_turn(rng)

    def add_ops(self, pid, ops) -> tuple[int, list]:
        """Store a batch of the artist's drawing; returns (index of its first op, the ops)."""
        if self.phase != "draw" or pid != self.artist:
            raise InklingError("You're not drawing right now")
        clean, points = check_ops(ops)
        if len(self.ops) + len(clean) > MAX_OPS or self.points + points > MAX_POINTS:
            raise InklingError("The canvas is full — that's a masterpiece already")
        start = len(self.ops)
        self.ops.extend(clean)
        self.points += points
        return start, clean

    # ------------------------------------------------------------ people

    def add(self, pid) -> None:
        """A late arrival: guesses straight away, draws at the end of this lap."""
        if pid in self.ids or self.phase == "over":
            return
        self.ids.append(pid)
        self.scores.setdefault(pid, 0)
        self.queue.append(pid)
        self._bump()

    def remove(self, pid, rng=None) -> bool:
        if pid not in self.ids or self.phase == "over":
            return False
        self.ids.remove(pid)
        self.queue = [p for p in self.queue if p != pid]
        self._bump()
        if len(self.ids) < 2:
            self._finish()
            return True
        if pid == self.artist and self.phase == "choose":
            self._next_turn(rng)
        elif pid == self.artist and self.phase == "draw":
            self._end_turn("artist_left")
        return True

    def _finish(self) -> None:
        top = max((self.scores.get(p, 0) for p in self.ids), default=0)
        self.winners = [p for p in self.ids if self.scores.get(p, 0) == top] if self.ids else []
        self.winner = self.winners[0] if self.winners else None
        self.phase = "over"
        self.round += 1
        self._bump()

    def abort(self) -> None:
        self.winners = []
        self.winner = None
        self.phase = "over"
        self.round += 1
        self._bump()

    def placings(self) -> list[str]:
        return sorted(self.ids, key=lambda p: -self.scores.get(p, 0))

    def _say(self, text, kind="action", pid=None) -> None:
        e = {"text": text, "kind": kind}
        if pid:
            e["pid"] = pid
        self.log.append(e)

    # ------------------------------------------------------------ views

    def legal_for(self, pid) -> dict | None:
        if pid not in self.ids:
            return None
        base = {"round": self.round, "seq": self.seq, "turn": self.turn}
        if self.phase == "choose" and pid == self.artist:
            return {**base, "kind": "pick",
                    "options": [{**o, "mult": LEVELS[o["level"]]} for o in self.options]}
        if self.phase == "draw" and pid == self.artist:
            return {**base, "kind": "draw"}
        if self.phase == "draw" and pid not in self.solved:
            return {**base, "kind": "guess"}
        return None

    def view(self, viewer=None) -> dict:
        knows = self.knows(viewer)
        show_gain = self.phase in ("reveal", "over")
        players = []
        for p in self.ids:
            row = {"id": p, "score": self.scores.get(p, 0), "solved": p in self.solved}
            if p in self.solved:
                row["order"] = self.solved[p]["order"]
            if show_gain and p in self.gained:
                row["gained"] = self.gained[p]
            players.append(row)
        out = {
            "phase": self.phase,
            "round": self.round,
            "seq": self.seq,
            "lap": self.lap,
            "laps": self.laps,
            "turn": self.turn,
            "artist": self.artist,
            "players": players,
            "word": self.word if knows else None,
            "mask": mask_of(self.word, self.revealed) if self.word and not knows else None,
            "level": self.level,
            "mult": self.mult if self.level else None,
            "hints": [len(self.revealed), self.hints_total],
            "solved": len(self.solved),
            "guessers": len(self.guessers()),
            "sketch": {"turn": self.turn, "n": len(self.ops)},
            "ended_by": self.ended_by if self.phase == "reveal" else None,
            "queue": list(self.queue),
            "history": list(self.history),
            "winners": list(self.winners),
        }
        return out

    # ------------------------------------------------------------ persistence

    _FIELDS = ("ids", "scores", "laps", "lap", "queue", "artist", "phase", "round", "seq", "turn", "options",
               "word", "level", "revealed", "hints_total", "solved", "gained", "ops", "points", "used",
               "history", "ended_by", "custom", "custom_only", "hints", "winners", "winner")

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self._FIELDS}

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        g = cls()
        for k in cls._FIELDS:
            if k in data:
                setattr(g, k, data[k])
        return g
