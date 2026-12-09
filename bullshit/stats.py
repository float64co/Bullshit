"""Persistent win/loss and calling-accuracy stats for human players."""
from __future__ import annotations

import json
import os
from pathlib import Path

FIELDS = ("games", "wins", "plays", "lies", "calls", "calls_ok", "called_on", "caught")


def default_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")
    return Path(base) / "bullshit" / "stats.json"


def load(path: Path | None = None) -> dict:
    try:
        return json.loads(Path(path or default_path()).read_text())
    except (OSError, ValueError):
        return {}


def pct(a, b) -> str:
    return f"{100 * a / b:.0f}%" if b else "–"


def format_stats(data: dict) -> str:
    if not data:
        return "No games recorded yet."
    out = [f"{'player':<14}{'games':>6}{'wins':>6}{'win%':>6}{'calls':>7}{'call acc':>10}{'bluffs':>8}{'caught':>8}"]
    for name, s in sorted(data.items(), key=lambda kv: -kv[1].get("games", 0)):
        g = lambda k: s.get(k, 0)
        out.append(f"{name[:13]:<14}{g('games'):>6}{g('wins'):>6}{pct(g('wins'), g('games')):>6}"
                   f"{g('calls'):>7}{pct(g('calls_ok'), g('calls')):>10}{g('lies'):>8}"
                   f"{pct(g('caught'), g('lies')):>8}")
    out.append("(call acc = your calls that were right; caught = share of your bluffs that were called)")
    return "\n".join(out)


class Stats:
    """Observer: plug into engine.run(observers=[...]). Saves after each finished game."""

    def __init__(self, path: Path | None = None, enabled: bool = True):
        self.path = Path(path) if path else default_path()
        self.enabled = enabled
        self.data = load(self.path) if enabled else {}
        self.session: dict[str, dict] = {}

    def _rec(self, player):
        d = self.data.setdefault(player.name, {})
        for f in FIELDS:
            d.setdefault(f, 0)
        return d

    def on_play(self, game, play):
        if self.enabled and play.player.human and not play.free:
            d = self._rec(play.player)
            d["plays"] += 1
            d["lies"] += not play.truthful

    def on_result(self, game, r):
        if not self.enabled:
            return
        if r.caller.human:
            d = self._rec(r.caller)
            d["calls"] += 1
            d["calls_ok"] += r.lied
        if r.accused.human:
            d = self._rec(r.accused)
            d["called_on"] += 1
            d["caught"] += r.lied

    def on_winner(self, game, winner):
        if not self.enabled:
            return
        for p in game.humans:
            d = self._rec(p)
            d["games"] += 1
            d["wins"] += p is winner
        self.save()

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=1))
            tmp.replace(self.path)
        except OSError:
            pass
