import json
import random

import pytest

from bullshit import __version__
from bullshit.__main__ import build_parser, main
from bullshit.ai import make_factory
from bullshit.engine import Game, run
from bullshit.stats import Stats, format_stats, load


class Silent:
    def __getattr__(self, name):
        return lambda *a, **k: None

    def choose_play(self, game):
        return game.current.hand[:1]

    def ask_call(self, game, play, who):
        return False


def test_stats_recorded_and_persisted(tmp_path):
    path = tmp_path / "s.json"
    stats = Stats(path)
    g = Game(["You", "x", "y"], humans=(0,), rng=random.Random(1), bot_factory=make_factory("easy"))
    run(g, Silent(), [stats])
    data = load(path)
    assert data["You"]["games"] == 1
    assert data["You"]["wins"] in (0, 1)
    assert data["You"]["plays"] == g.players[0].plays
    run(Game(["You", "x", "y"], humans=(0,), rng=random.Random(2), bot_factory=make_factory("easy")),
        Silent(), [Stats(path)])
    assert load(path)["You"]["games"] == 2
    assert "You" in format_stats(load(path))


def test_stats_disabled_writes_nothing(tmp_path):
    path = tmp_path / "s.json"
    g = Game(["You", "x"], humans=(0,), rng=random.Random(1), bot_factory=make_factory("easy"))
    run(g, Silent(), [Stats(path, enabled=False)])
    assert not path.exists()


def test_stats_survive_corrupt_file(tmp_path):
    path = tmp_path / "s.json"
    path.write_text("{not json")
    assert load(path) == {}
    assert Stats(path).data == {}


def test_empty_stats_message():
    assert "No games" in format_stats({})


def test_version_flag(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert __version__ in capsys.readouterr().out


def test_cli_end_to_end(monkeypatch, capsys):
    answers = iter(["1", "n"] * 400)
    monkeypatch.setattr("builtins.input", lambda *_: next(answers, "q"))
    main(["-u", "cli", "-n", "2", "--fast", "--no-stats", "--seed", "1", "--no-color"])
    out = capsys.readouterr().out
    assert "BULLSHIT" in out or "B U L L S H I T" in out


def test_cli_watch_mode(capsys, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_: "n")
    main(["-u", "cli", "--watch", "-n", "3", "--fast", "--seed", "2", "--no-color"])
    assert "wins" in capsys.readouterr().out


@pytest.mark.parametrize("args", [
    ["--decks", "9"], ["--jokers", "99"], ["--start-rank", "Z"], ["--call-time", "0.5"],
    ["--watch", "--name", "bob"], ["-n", "0"], ["--watch", "-n", "1"], ["--name", "a", "--name", "A"],
])
def test_bad_args_rejected(args):
    with pytest.raises(SystemExit):
        main(["-u", "cli"] + args)


def test_parser_defaults():
    a = build_parser().parse_args([])
    assert a.decks == 1 and a.jokers == 0 and a.call_time is None and not a.timed and a.difficulty == "normal"


def test_manual_is_default_and_timed_opt_in(monkeypatch):
    seen = {}

    def fake(make_game, speed, intro, manual, call_time, mouse, observers):
        seen.update(manual=manual, call_time=call_time)

    monkeypatch.setattr("bullshit.tui.play_tui", fake)
    cases = [([], True, 2.0), (["--timed"], False, 2.0), (["--call-time", "3"], False, 3.0),
             (["--call-time", "0"], True, 2.0)]
    for argv, manual, ct in cases:
        main(["-u", "tui", "--no-stats"] + argv)
        assert (seen["manual"], seen["call_time"]) == (manual, ct), argv
    with pytest.raises(SystemExit):
        main(["-u", "tui", "--manual"])
