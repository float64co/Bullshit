import argparse
import random
import sys

from . import __version__
from .ai import DIFFICULTIES, NAMES, STYLES, make_factory
from .engine import RANKS, Game, QuitGame, run
from .stats import Stats, default_path, format_stats, load


def build_parser():
    ap = argparse.ArgumentParser(prog="bullshit", description="Bullshit! the card game (a.k.a. Cheat)")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    g = ap.add_argument_group("players")
    g.add_argument("-n", "--cpus", type=int, default=3, help="number of CPU players (default 3)")
    g.add_argument("--name", action="append", help="a human player's name (repeat for hot-seat play)")
    g.add_argument("--humans", type=int, default=0, help="number of humans sharing the keyboard (default 1)")
    g.add_argument("--watch", action="store_true", help="spectate: CPUs only, no human")
    g.add_argument("--difficulty", choices=list(DIFFICULTIES), default="normal",
                   help="how clever the CPUs are (default normal); each CPU also has a "
                        "personality: " + ", ".join(STYLES))
    r = ap.add_argument_group("rules")
    r.add_argument("-d", "--decks", type=int, default=1, help="number of decks to shuffle together (default 1)")
    r.add_argument("--jokers", type=int, default=0, help="add N wild jokers to the deck (default 0)")
    r.add_argument("--start-rank", default="A", type=str.upper, metavar="RANK",
                   help="rank claimed on the first turn: " + " ".join(RANKS) + " (default A)")
    r.add_argument("--five-nines", action="store_true",
                   help="house rule: on a 9s turn, play any 5 cards and nobody may call")
    r.add_argument("--call-time", type=float, default=None, metavar="SECS",
                   help="seconds you get to call bullshit in the curses UI (min 1.5); implies --timed")
    u = ap.add_argument_group("interface")
    u.add_argument("-u", "--ui", choices=["tui", "cli"], help="interface (default: tui if on a terminal)")
    u.add_argument("--no-intro", action="store_true", help="skip the animated intro")
    u.add_argument("--fast", action="store_true", help="shorten animation delays")
    u.add_argument("--timed", action="store_true",
                   help="start with a timed call window (default 2s) instead of manual stepping; toggle with m")
    u.add_argument("--no-mouse", action="store_true", help="don't capture the mouse in the curses UI")
    u.add_argument("--theme", choices=["default", "light", "mono"], default="default",
                   help="colour theme for the curses UI")
    u.add_argument("--no-color", action="store_true", help="no colours at all (also honours NO_COLOR)")
    s = ap.add_argument_group("misc")
    s.add_argument("--seed", type=int, help="random seed")
    s.add_argument("--stats", action="store_true", help="show your saved stats and exit")
    s.add_argument("--no-stats", action="store_true", help="don't record stats")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)

    if a.stats:
        print(format_stats(load()))
        print(f"\n({default_path()})")
        return

    if a.start_rank not in RANKS:
        ap.error("--start-rank must be one of " + " ".join(RANKS))
    if a.call_time is not None and 0 < a.call_time < 1.5:
        ap.error("--call-time must be at least 1.5 seconds (or 0 for manual stepping)")
    timed = a.timed or bool(a.call_time)
    manual = not timed
    if not 1 <= a.decks <= 4:
        ap.error("--decks must be 1-4")
    if not 0 <= a.jokers <= 8:
        ap.error("--jokers must be 0-8")
    if a.watch and (a.name or a.humans > 1):
        ap.error("--watch can't be combined with human players")

    names = list(a.name or [])
    n_humans = 0 if a.watch else max(a.humans or 0, len(names), 1)
    names += [f"Player {i + 1}" for i in range(len(names), n_humans)]
    if names and len(set(n.lower() for n in names)) != len(names):
        ap.error("human names must be different")
    if not n_humans and a.cpus < 2:
        ap.error("--watch needs at least 2 CPUs")
    if n_humans == 1 and not a.name:
        names = ["You"]
    if n_humans + a.cpus < 2 or n_humans + a.cpus > len(NAMES) + 1 or a.cpus > len(NAMES):
        ap.error(f"need 2-{len(NAMES)} players in total")

    rng = random.Random(a.seed)
    cpu_names = [n for n in rng.sample(NAMES, a.cpus)]
    # seat humans evenly around the table (a single human always sits first)
    total = n_humans + a.cpus
    human_seats = [i * total // n_humans for i in range(n_humans)] if n_humans else []
    seats, hi, ci = [], iter(names), iter(cpu_names)
    for i in range(total):
        seats.append(next(hi) if i in human_seats else next(ci))
    factory = make_factory(a.difficulty)

    def make_game():
        return Game(seats, humans=human_seats, rng=rng, bot_factory=factory,
                    five_nines=a.five_nines, decks=a.decks, jokers=a.jokers,
                    start_rank=RANKS.index(a.start_rank))

    stats = Stats(enabled=not a.no_stats and not a.watch)
    ui_kind = a.ui or ("tui" if sys.stdin.isatty() and sys.stdout.isatty() else "cli")
    try:
        if ui_kind == "tui":
            from . import intro
            intro.set_theme("mono" if a.no_color else a.theme)
            from .tui import play_tui
            winner = play_tui(make_game, 0.3 if a.fast else 1.0, not a.no_intro,
                              manual, a.call_time or 2.0, not a.no_mouse, [stats])
            print(f"{winner.name} won!" if winner else "")
        else:
            from . import cli
            if a.no_color:
                cli.USE_COLOR = False
            ui = cli.CLI(0 if a.fast else 1.0)
            while True:
                run(make_game(), ui, [stats])
                if not ui.play_again():
                    break
    except QuitGame:
        print("Bye!")
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
