"""Plain line-oriented interface."""
from __future__ import annotations

import sys
import time

from .engine import MAX_PLAY, RANKS, QuitGame

USE_COLOR = sys.stdout.isatty()


def c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if USE_COLOR else s


def card_str(card) -> str:
    return c("31;1", card.label) if card.red else c("1", card.label)


def cards_str(cards) -> str:
    return " ".join(card_str(x) for x in cards)


class CLI:
    def __init__(self, speed: float = 1.0):
        self.speed = speed

    def pause(self, s=0.6):
        if self.speed > 0:
            time.sleep(s * self.speed)

    def _input(self, prompt):
        try:
            return input(prompt).strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            raise QuitGame

    # --- events ---
    def on_start(self, game):
        print(c("31;1", "\n  B U L L S H I T !\n"))
        print("Players: " + ", ".join(
            c("36", p.name) + (" (you)" if p.human else "") for p in game.players))
        if game.decks > 1:
            print(f"({game.decks} decks in play)")
        print("Cards dealt. Lie your way to an empty hand. Type 'q' to quit.\n")

    def on_turn(self, game):
        p = game.current
        print(c("2", "─" * 60))
        print(f"{c('33;1', 'Your' if p.human else p.name + chr(39) + 's')} turn — must claim {c('32;1', RANKS[game.rank])}s "
              f"| pile: {len(game.pile)} | " +
              ", ".join(f"{q.name}:{len(q.hand)}" for q in game.players))

    def choose_play(self, game):
        me = game.current
        rank = RANKS[game.rank]
        while True:
            print("\nYour hand:")
            print("  " + "  ".join(f"{c('2', str(i + 1) + ':')}{card_str(x)}"
                                   for i, x in enumerate(me.hand)))
            free = game.free_turn
            note = f"up to {MAX_PLAY} cards to claim as {rank}s" + (", or EXACTLY 5 for a free uncallable dump" if free else "")
            ans = self._input(f"Pick {note} > ")
            if ans in ("q", "quit"):
                raise QuitGame
            try:
                idx = sorted({int(t) for t in ans.replace(",", " ").split()})
                if not idx or len(idx) > game.max_play or (len(idx) == 5 and not free) or idx[0] < 1 or idx[-1] > len(me.hand):
                    raise ValueError
            except ValueError:
                print(f"  Enter 1-{MAX_PLAY} distinct card numbers, e.g. '2 5'.")
                continue
            return [me.hand[i - 1] for i in idx]

    def on_play(self, game, play):
        who = c("33;1", play.player.name)
        print(f"{who} plays {len(play.cards)} card(s) face down: \"{len(play.cards)} × {RANKS[play.rank]}\" "
              f"({len(play.player.hand)} left)")
        self.pause(0.5)

    def ask_call(self, game, play):
        ans = self._input(c("35;1", f"Call BULLSHIT on {play.player.name}'s {play.claim}? [y/N] "))
        if ans in ("q", "quit"):
            raise QuitGame
        return ans in ("y", "yes", "b", "bs")

    def on_call(self, game, caller, play):
        print(c("36;1", f"\n  ★ {caller.name.upper()} CALLS BULLSHIT! ★"))
        self.pause(0.8)

    def on_free(self, game, play):
        print(c("36;1", f"{play.player.name} dumps 5 cards under the five-9s rule — no calls allowed. "
                        f"({len(play.player.hand)} left)"))
        self.pause(0.8)

    def on_pass(self, game, play):
        print(c("2", "  nobody challenges."))
        self.pause(0.3)

    def on_result(self, game, r):
        print(f"  Revealed: {cards_str(r.play.cards)}")
        self.pause(0.6)
        if r.lied:
            print(c("32", f"  Liar! {r.accused.name} takes the pile ({r.picked_up} cards)."))
        else:
            print(c("33", f"  Honest! {r.caller.name} takes the pile ({r.picked_up} cards)."))
        self.pause(0.6)

    def on_winner(self, game, winner):
        print(c("32;1", f"\n  ★★★ {winner.name} wins! ★★★ " + ("Congratulations!" if winner.human else "")))
