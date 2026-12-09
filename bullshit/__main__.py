import argparse
import random
import sys

from .ai import NAMES, Bot
from .engine import Game, QuitGame, run


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bullshit", description="Bullshit! the card game (a.k.a. Cheat)")
    ap.add_argument("-n", "--cpus", type=int, default=3, help="number of CPU players (default 3)")
    ap.add_argument("-u", "--ui", choices=["tui", "cli"], help="interface (default: tui if on a terminal)")
    ap.add_argument("--name", default="You", help="your name")
    ap.add_argument("--seed", type=int, help="random seed")
    ap.add_argument("--no-intro", action="store_true", help="skip the animated intro")
    ap.add_argument("--fast", action="store_true", help="shorten animation delays")
    ap.add_argument("-d", "--decks", type=int, default=1, help="number of decks to shuffle together (default 1)")
    ap.add_argument("--five-nines", action="store_true",
                    help="house rule: on a 9s turn, play any 5 cards and nobody may call")
    ap.add_argument("--manual", action="store_true", help="start with manual stepping (decide on every CPU play; toggle with m)")
    ap.add_argument("--watch", action="store_true", help="spectate: CPUs only, no human")
    a = ap.parse_args(argv)

    min_cpus = 2 if a.watch else 1
    if not min_cpus <= a.cpus <= 12:
        ap.error(f"--cpus must be {min_cpus}-12")
    if not 1 <= a.decks <= 4:
        ap.error("--decks must be 1-4")
    rng = random.Random(a.seed)
    cpu_names = rng.sample(NAMES, a.cpus)
    names = cpu_names if a.watch else [a.name] + cpu_names
    game = Game(names, human_index=None if a.watch else 0, rng=rng, bot_factory=Bot, five_nines=a.five_nines, decks=a.decks)

    ui_kind = a.ui or ("tui" if sys.stdin.isatty() and sys.stdout.isatty() else "cli")
    speed = 0.3 if a.fast else 1.0
    try:
        if ui_kind == "tui":
            from .tui import play_tui
            winner = play_tui(game, speed, intro=not a.no_intro, manual=a.manual)
            print(f"{winner.name} won!" if winner else "")
        else:
            from .cli import CLI
            run(game, CLI(0 if a.fast else 1.0))
    except QuitGame:
        print("Bye!")
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
