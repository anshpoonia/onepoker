"""Mafia, with the server as the narrator.

Everyone is dealt a secret role. The Mafia know each other; nobody else
knows anything. The game alternates:

  roles    everyone looks at their role card (ends when all are ready)
  night    every living player picks someone:
             Mafia      who to kill (they see each other's picks; most picks wins)
             Doctor     who to save (not the same person two nights running)
             Detective  who to investigate (learns "Mafia" or "not Mafia" at dawn)
             Villager   who they suspect (a cover action, so nobody can tell
                        who holds a power by watching who is busy)
  dawn     the narrator announces the night's death, and the dead player's role
  day      open discussion
  vote     everyone votes for a player or to skip; the most votes is out,
           a tie (or Skip winning) means nobody is
  verdict  the eliminated player's role is revealed, then night falls again

The Town wins when every Mafia member is gone. The Mafia win as soon as they
are at least as many as everyone else.

This module is pure: no clock, no network. ``remove`` handles people who
leave (they die and their role is shown). The room drives the phase timers.
Roles are sealed at the start with salted SHA-256 commitments and unsealed
when the game ends, so anyone can check nothing was swapped mid-game.
"""
from __future__ import annotations

from collections import Counter

from felt import fairness

ROLES = ("mafia", "doctor", "detective", "villager")
POWER = {"mafia": "kill", "doctor": "protect", "detective": "check", "villager": "suspect"}
ROLE_TITLE = {"mafia": "Mafia", "doctor": "Doctor", "detective": "Detective", "villager": "Villager"}
ROLE_WITH_ARTICLE = {"mafia": "Mafia", "doctor": "the Doctor", "detective": "the Detective", "villager": "a Villager"}
PHASES = ("roles", "night", "dawn", "day", "vote", "verdict", "over")
SKIP = "skip"

# How many Mafia for a given table size when the host leaves it on "auto".
# About one in four, with the Doctor and Detective on the Town's side.
AUTO_MAFIA = {4: 1, 5: 1, 6: 1, 7: 2, 8: 2, 9: 2, 10: 2, 11: 3, 12: 3, 13: 3, 14: 3, 15: 4, 16: 4}


class MafiaError(Exception):
    pass


def team_of(role: str) -> str:
    return "mafia" if role == "mafia" else "town"


def auto_mafia(n: int) -> int:
    if n in AUTO_MAFIA:
        return AUTO_MAFIA[n]
    return max(1, n // 4)


def setup_problem(n: int, mafia: int, doctor: bool, detective: bool) -> str | None:
    """Why this role mix can't be dealt to ``n`` players (or None if it can)."""
    if n < 4:
        return "Mafia needs at least 4 players"
    if mafia < 1:
        return "There must be at least one Mafia member"
    if mafia * 2 >= n:
        return f"{mafia} Mafia is too many for {n} players — they'd win before the first night"
    if mafia + int(doctor) + int(detective) > n:
        return f"Not enough players for {mafia} Mafia plus the Doctor and Detective"
    return None


class Game:
    def __init__(self):
        self.ids: list[str] = []  # everyone dealt in, in seat order
        self.roles: dict[str, str] = {}
        self.dead: dict[str, dict] = {}  # pid -> {"n": day/night number, "how": "night" | "vote" | "left"}
        self.phase = "roles"
        self.n = 0  # night N is followed by day N
        self.round = 0  # bumps on every phase change (stale-request guard)
        self.seq = 0  # bumps on every change at all
        self.actions: dict[str, str] = {}  # tonight's picks: pid -> target
        self.votes: dict[str, str] = {}  # today's votes: pid -> target or SKIP
        self.ready: set[str] = set()
        self.last_protect: str | None = None
        self.checks: list[dict] = []  # {"n", "by", "target", "mafia"}
        self.news: dict | None = None  # the last dawn announcement
        self.verdict: dict | None = None  # the last vote result
        self.story: list[dict] = []  # everything that happened, revealed at the end
        self.winner_side: str | None = None  # "town" | "mafia"
        self.winner: str | None = None  # (MatchRoom compatibility; teams are credited by the room)
        self.mix: dict = {}
        self.salts: list[str] = []
        self.hashes: list[str] = []
        self.root = ""
        self.log: list[dict] = []

    # ------------------------------------------------------------ setup

    @classmethod
    def start(cls, ids, *, mafia: int, doctor: bool = True, detective: bool = True, rng) -> "Game":
        ids = list(ids)
        problem = setup_problem(len(ids), mafia, doctor, detective)
        if problem:
            raise MafiaError(problem)
        roles = ["mafia"] * mafia + (["doctor"] if doctor else []) + (["detective"] if detective else [])
        roles += ["villager"] * (len(ids) - len(roles))
        rng.shuffle(roles)
        g = cls()
        g.ids = ids
        g.roles = dict(zip(ids, roles))
        g.mix = {"mafia": mafia, "doctor": doctor, "detective": detective,
                 "villager": roles.count("villager"), "total": len(ids)}
        g.salts, g.hashes, g.root = fairness.commit([f"{pid}:{g.roles[pid]}" for pid in ids])
        g._say("Roles are dealt — look at yours and keep it secret", kind="system")
        return g

    # ------------------------------------------------------------ queries

    def is_alive(self, pid) -> bool:
        return pid in self.roles and pid not in self.dead

    def living(self) -> list[str]:
        return [p for p in self.ids if p not in self.dead]

    def team(self, pid) -> str:
        return team_of(self.roles[pid])

    def living_mafia(self) -> list[str]:
        return [p for p in self.living() if self.roles[p] == "mafia"]

    def role_holder(self, role) -> str | None:
        """The living holder of a single-player role (Doctor, Detective)."""
        for p in self.living():
            if self.roles[p] == role:
                return p
        return None

    def targets_for(self, pid) -> list[str]:
        if not self.is_alive(pid):
            return []
        living = self.living()
        if self.phase == "night":
            role = self.roles[pid]
            if role == "mafia":
                return [p for p in living if self.roles[p] != "mafia"]
            if role == "doctor":
                return [p for p in living if p != self.last_protect]
            return [p for p in living if p != pid]
        if self.phase == "vote":
            return [p for p in living if p != pid] + [SKIP]
        return []

    def waiting_for(self, present) -> list[str] | None:
        """Living, present players the current phase still needs (None: the phase just runs its clock)."""
        here = [p for p in self.living() if p in present]
        if self.phase in ("roles", "day"):
            return [p for p in here if p not in self.ready]
        if self.phase == "night":
            return [p for p in here if p not in self.actions]
        if self.phase == "vote":
            return [p for p in here if p not in self.votes]
        return None

    def all_in(self, present) -> bool:
        """True when everyone who is here has done their part, so the phase can end early."""
        waiting = self.waiting_for(present)
        if waiting is None:
            return False
        return not waiting and any(p in present for p in self.living())

    # MatchRoom's turn-clock interface: Mafia has no single player "on the clock".
    def on_clock(self):
        return None

    def between(self) -> bool:
        return False

    def advance(self, rng) -> None:
        pass

    def auto_move(self) -> None:
        pass

    def is_playing(self, pid) -> bool:
        return self.phase != "over" and self.is_alive(pid)

    def has_player(self, pid) -> bool:
        return pid in self.roles

    # ------------------------------------------------------------ moves

    def _bump(self) -> None:
        self.seq += 1

    def _need_alive(self, pid) -> None:
        if pid not in self.roles:
            raise MafiaError("You're not in this game")
        if pid in self.dead:
            raise MafiaError("The dead can only watch")

    def act(self, pid, target) -> None:
        """A night pick. Can be changed until the night ends."""
        if self.phase != "night":
            raise MafiaError("That can only be done at night")
        self._need_alive(pid)
        if target not in self.targets_for(pid):
            role = self.roles[pid]
            if role == "doctor" and target == self.last_protect and self.is_alive(target):
                raise MafiaError("You can't save the same person two nights in a row")
            if role == "mafia" and target in self.roles and self.roles[target] == "mafia":
                raise MafiaError("That's one of your own")
            raise MafiaError("Pick someone who is still alive")
        self.actions[pid] = target
        self._bump()

    def vote(self, pid, target) -> None:
        if self.phase != "vote":
            raise MafiaError("Voting hasn't started")
        self._need_alive(pid)
        if target == pid:
            raise MafiaError("You can't vote for yourself")
        if target not in self.targets_for(pid):
            raise MafiaError("Vote for someone still alive — or skip")
        if self.votes.get(pid) == target:
            return
        self.votes[pid] = target
        self._bump()

    def set_ready(self, pid, value: bool) -> None:
        if self.phase not in ("roles", "day"):
            raise MafiaError("Nothing to be ready for right now")
        self._need_alive(pid)
        if value == (pid in self.ready):
            return
        if value:
            self.ready.add(pid)
        else:
            self.ready.discard(pid)
        self._bump()

    # ------------------------------------------------------------ phases

    def resolve(self, rng) -> None:
        """End the current phase (its clock ran out, or everyone is done) and move on."""
        if self.phase == "over":
            return
        if self.phase in ("roles", "verdict"):
            self._begin_night()
        elif self.phase == "night":
            self._end_night(rng)
        elif self.phase == "dawn":
            self._set_phase("day")
            self._say(f"Day {self.n} — discuss: who is lying?", kind="system")
        elif self.phase == "day":
            self._set_phase("vote")
            self._say(f"Day {self.n} — the vote is open", kind="system")
        elif self.phase == "vote":
            self._end_vote()

    def _set_phase(self, phase) -> None:
        self.phase = phase
        self.round += 1
        self.ready = set()
        self._bump()

    def _begin_night(self) -> None:
        self.n += 1
        self.actions = {}
        self.votes = {}
        self._set_phase("night")
        self._say(f"🌙 Night {self.n} falls", kind="system")

    def _end_night(self, rng) -> None:
        n = self.n
        picks = [self.actions[m] for m in self.living_mafia() if m in self.actions]
        target = None
        if picks:
            counts = Counter(picks)
            top = max(counts.values())
            tied = sorted(t for t, c in counts.items() if c == top)
            target = tied[0] if len(tied) == 1 else rng.choice(tied)
        doctor = self.role_holder("doctor")
        protect = self.actions.get(doctor) if doctor else None
        self.last_protect = protect
        saved = target is not None and protect == target
        killed = target if target is not None and not saved else None
        check = None
        detective = self.role_holder("detective")
        if detective and detective in self.actions:
            t = self.actions[detective]
            check = {"n": n, "by": detective, "target": t, "mafia": self.roles[t] == "mafia"}
            self.checks.append(check)
        hunches = Counter(t for p, t in self.actions.items() if self.roles.get(p) == "villager")
        self.story.append({
            "kind": "night", "n": n, "target": target, "picks": {m: self.actions.get(m) for m in self.living_mafia()},
            "protect": protect, "saved": saved, "killed": killed,
            "check": {"target": check["target"], "mafia": check["mafia"]} if check else None,
            "hunch": hunches.most_common(1)[0] if hunches else None,
        })
        self.actions = {}
        if killed:
            self._kill(killed, "night")
            self.news = {"n": n, "killed": killed, "role": self.roles[killed]}
            self._say(f"☀️ Day {n} — {{{killed}}} was killed in the night. {{{killed}}} was "
                      f"{ROLE_WITH_ARTICLE[self.roles[killed]]}", kind="death")
        else:
            self.news = {"n": n, "killed": None, "role": None}
            self._say(f"☀️ Day {n} — nobody died in the night", kind="system")
        self._set_phase("dawn")
        self._check_win()

    def _end_vote(self) -> None:
        n = self.n
        tally: dict[str, list[str]] = {}
        for voter in self.living():
            t = self.votes.get(voter)
            if t is not None:
                tally.setdefault(t, []).append(voter)
        skip = len(tally.get(SKIP, []))
        cands = {t: len(v) for t, v in tally.items() if t != SKIP}
        top = max(cands.values()) if cands else 0
        leaders = [t for t in self.ids if cands and cands.get(t) == top]
        out = None
        if not cands:
            why = "skip" if skip else "silence"
        else:
            if len(leaders) > 1:
                why = "tie"
            elif skip >= top:
                why = "skip"
            else:
                out, why = leaders[0], "most"
        rows = sorted(tally.items(), key=lambda kv: (-len(kv[1]), kv[0] == SKIP, self._seat(kv[0])))
        self.verdict = {
            "n": n, "out": out, "role": self.roles[out] if out else None, "why": why,
            "tally": [{"target": t, "voters": v} for t, v in rows],
            "leaders": leaders,
        }
        self.story.append({"kind": "day", **{k: v for k, v in self.verdict.items() if k != "leaders"}})
        self.votes = {}
        if out:
            self._kill(out, "vote")
            self._say(f"⚖️ The town voted out {{{out}}} ({len(tally[out])} votes). {{{out}}} was "
                      f"{ROLE_WITH_ARTICLE[self.roles[out]]}", kind="death")
        else:
            reason = {
                "tie": "the vote was tied",
                "skip": "the town chose to skip",
                "silence": "nobody voted",
            }[why]
            self._say(f"⚖️ Nobody was voted out — {reason}", kind="system")
        self._set_phase("verdict")
        self._check_win()

    def _kill(self, pid, how) -> None:
        self.dead[pid] = {"n": self.n, "how": how, "phase": self.phase}
        self.actions.pop(pid, None)
        self.votes.pop(pid, None)
        self.ready.discard(pid)
        for who, t in list(self.actions.items()):
            if t == pid:
                del self.actions[who]
        for who, t in list(self.votes.items()):
            if t == pid:
                del self.votes[who]

    def _check_win(self) -> bool:
        mafia = len(self.living_mafia())
        town = len(self.living()) - mafia
        if mafia == 0 and town == 0:
            self.abort()
            return True
        side = "town" if mafia == 0 else "mafia" if mafia >= town else None
        if side is None:
            return False
        self.winner_side = side
        self.phase = "over"
        self.round += 1
        self._bump()
        return True

    def remove(self, pid, rng=None) -> bool:
        """Someone left the room mid-game: they die and their role is shown."""
        if not self.is_alive(pid) or self.phase == "over":
            return False
        self._kill(pid, "left")
        self.story.append({"kind": "left", "n": self.n, "pid": pid, "role": self.roles[pid], "phase": self.phase})
        self._say(f"was {ROLE_WITH_ARTICLE[self.roles[pid]]}", pid=pid, kind="death")
        self._bump()
        self._check_win()
        return True

    def abort(self) -> None:
        self.phase = "over"
        self.winner_side = None
        self.round += 1
        self._bump()

    def placings(self) -> list[str]:
        if self.winner_side is None:
            return []
        return [p for p in self.ids if self.team(p) == self.winner_side]

    # ------------------------------------------------------------ helpers

    def _seat(self, pid) -> int:
        try:
            return self.ids.index(pid)
        except ValueError:
            return len(self.ids)

    def _say(self, text, kind="action", pid=None) -> None:
        e = {"text": text, "kind": kind}
        if pid:
            e["pid"] = pid
        self.log.append(e)

    # ------------------------------------------------------------ views

    def sees_all(self, viewer) -> bool:
        """The dead (and everyone, once it's over) see every role and every night move."""
        return self.phase == "over" or (viewer in self.roles and viewer in self.dead)

    def role_seen(self, viewer, pid) -> str | None:
        if pid in self.dead or self.sees_all(viewer) or viewer == pid:
            return self.roles[pid]
        if viewer in self.roles and self.roles[viewer] == "mafia" and self.roles[pid] == "mafia":
            return "mafia"
        return None

    def legal_for(self, pid) -> dict | None:
        if not self.is_alive(pid) or self.phase == "over":
            return None
        base = {"round": self.round, "seq": self.seq}
        if self.phase in ("roles", "day"):
            return {**base, "kind": "ready", "ready": pid in self.ready}
        if self.phase == "night":
            return {**base, "kind": "act", "power": POWER[self.roles[pid]], "targets": self.targets_for(pid),
                    "current": self.actions.get(pid)}
        if self.phase == "vote":
            return {**base, "kind": "vote", "targets": self.targets_for(pid), "current": self.votes.get(pid)}
        return None

    def view(self, viewer=None) -> dict:
        all_seen = self.sees_all(viewer)
        players = []
        for pid in self.ids:
            row = {"id": pid, "alive": pid not in self.dead, "role": self.role_seen(viewer, pid)}
            if pid in self.dead:
                row["death"] = self.dead[pid]
            players.append(row)
        out = {
            "phase": self.phase,
            "n": self.n,
            "round": self.round,
            "seq": self.seq,
            "players": players,
            "mix": dict(self.mix),
            "alive": len(self.living()),
            "news": self.news,
            "verdict": self.verdict,
            "ready": [p for p in self.ids if p in self.ready],
            "votes": dict(self.votes) if self.phase == "vote" else {},
            "acted": sum(1 for p in self.living() if p in self.actions) if self.phase == "night" else 0,
            "winner_side": self.winner_side,
            "commitment": self.root,
            "sees_all": all_seen,
        }
        if viewer in self.roles:
            role = self.roles[viewer]
            me = {"role": role, "team": team_of(role), "alive": viewer not in self.dead}
            if role == "mafia":
                me["mates"] = [p for p in self.ids if self.roles[p] == "mafia" and p != viewer]
                if self.phase == "night":
                    me["picks"] = {m: self.actions.get(m) for m in self.living_mafia()}
            if role == "detective":
                me["checks"] = [c for c in self.checks if c["by"] == viewer]
            if role == "doctor":
                me["last_protect"] = self.last_protect if self.phase != "over" else None
            out["me"] = me
        if all_seen:
            out["night_moves"] = dict(self.actions) if self.phase == "night" else {}
            out["checks"] = list(self.checks)
            out["last_protect"] = self.last_protect
        if self.phase == "over":
            out["story"] = list(self.story)
            out["fairness"] = {
                "root": self.root,
                "hashes": list(self.hashes),
                "revealed": [{"pos": i, "value": f"{pid}:{self.roles[pid]}", "salt": self.salts[i]}
                             for i, pid in enumerate(self.ids)],
            }
        return out

    # ------------------------------------------------------------ persistence

    def to_dict(self) -> dict:
        return {
            "ids": self.ids, "roles": self.roles, "dead": self.dead, "phase": self.phase, "n": self.n,
            "round": self.round, "seq": self.seq, "actions": self.actions, "votes": self.votes,
            "ready": sorted(self.ready), "last_protect": self.last_protect, "checks": self.checks,
            "news": self.news, "verdict": self.verdict, "story": self.story, "winner_side": self.winner_side,
            "mix": self.mix, "salts": self.salts, "hashes": self.hashes, "root": self.root,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        g = cls()
        for key in ("ids", "roles", "dead", "phase", "n", "round", "seq", "actions", "votes", "last_protect",
                    "checks", "news", "verdict", "story", "winner_side", "mix", "salts", "hashes", "root"):
            if key in data:
                setattr(g, key, data[key])
        g.ready = set(data.get("ready", []))
        return g
