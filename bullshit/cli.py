"""Plain line-oriented interface."""
from __future__ import annotations

import os
import sys
import time

from .engine import MAX_PLAY, RANKS, QuitGame, vb

USE_COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if USE_COLOR else s


def card_str(card) -> str:
    if card.joker:
        return c("33;1", card.label)
    return c("31;1", card.label) if card.red else c("1", card.label)


def cards_str(cards) -> str:
    return " ".join(card_str(x) for x in cards)


class CLI:
    def __init__(self, speed: float = 1.0):
        self.speed = speed
        self.last_viewer = None

    def pause(self, s=0.6):
        if self.speed > 0:
            time.sleep(s * self.speed)

    def _input(self, prompt):
        try:
            return input(prompt).strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            raise QuitGame

    def _quit(self):
        if self._input("Quit the game? [y/N] ") in ("y", "yes"):
            raise QuitGame

    def _history(self, game, n=12):
        if not game.history:
            print("  (no plays yet)")
        for h in game.history[-n:]:
            base = f"  #{h.number:<3} {h.player} claimed {h.count} × {RANKS[h.rank]}"
            if h.free:
                tail = "— five-9s dump, uncallable"
            elif h.caller is None:
                tail = "— nobody called"
            elif h.lied:
                tail = f"— {h.caller} called: LIAR, {h.loser} took {h.picked_up}"
            else:
                tail = f"— {h.caller} called: honest, {h.loser} took {h.picked_up}"
            print(base + " " + tail)

    def _handoff(self, game, who):
        if len(game.humans) > 1 and self.last_viewer is not who:
            print("\n" * 3 + c("36;1", f"*** Pass the keyboard to {who.name} ***"))
            self._input("Press Enter when ready…")
            if USE_COLOR:
                print("\033[2J\033[H", end="")
        self.last_viewer = who

    # --- events ---
    def on_start(self, game):
        print(c("31;1", "\n  B U L L S H I T !\n"))
        print("Players:")
        for p in game.players:
            tag = "(you)" if p.human else f"— {p.style}: {p.bot.blurb}" if p.bot else ""
            print(f"  {c('36', p.name)} {c('2', tag)}")
        extras = []
        if game.decks > 1:
            extras.append(f"{game.decks} decks")
        if game.jokers:
            extras.append(f"{game.jokers} wild jokers (JK)")
        if game.five_nines:
            extras.append("five-9s rule")
        if game.rank:
            extras.append(f"starting at {RANKS[game.rank]}")
        if extras:
            print("Rules: " + ", ".join(extras))
        print("Cards dealt. Lie your way to an empty hand. 'q' quits, 'h' shows history.\n")

    def on_turn(self, game):
        p = game.current
        print(c("2", "─" * 60))
        who = "Your" if p.name.lower() == "you" else p.name + "'s"
        print(f"{c('33;1', who)} turn — must claim {c('32;1', RANKS[game.rank])}s "
              f"| pile: {len(game.pile)} | " +
              ", ".join(f"{q.name}:{len(q.hand)}" for q in game.players))

    def choose_play(self, game):
        me = game.current
        self._handoff(game, me)
        rank = RANKS[game.rank]
        while True:
            print("\nYour hand:" if me.name.lower() == "you" else f"\n{me.name}'s hand:")
            print("  " + "  ".join(f"{c('2', str(i + 1) + ':')}{card_str(x)}"
                                   for i, x in enumerate(me.hand)))
            free = game.free_turn
            if free and len(me.hand) < 5:
                note = "any of your cards (free five-9s dump, uncallable)"
            else:
                note = f"up to {MAX_PLAY} cards to claim as {rank}s" + (
                    ", or EXACTLY 5 for a free uncallable dump" if free else "")
            ans = self._input(f"Pick {note} > ")
            if ans in ("q", "quit"):
                self._quit()
                continue
            if ans in ("h", "history"):
                self._history(game)
                continue
            try:
                idx = sorted({int(t) for t in ans.replace(",", " ").split()})
                if not idx or len(idx) > game.max_play or (len(idx) == 5 and not (free and len(me.hand) >= 5)) or idx[0] < 1 \
                        or idx[-1] > len(me.hand):
                    raise ValueError
            except ValueError:
                print(f"  Enter 1-{game.max_play} distinct card numbers, e.g. '2 5'.")
                continue
            return [me.hand[i - 1] for i in idx]

    def on_play(self, game, play):
        p = play.player
        print(f"{c('33;1', p.name)} {vb(p, 'play')} {len(play.cards)} card(s) face down: "
              f"\"{play.claim}\" ({len(p.hand)} left)")
        self.pause(0.5)

    def ask_call(self, game, play, who):
        self._handoff(game, who)
        while True:
            ans = self._input(c("35;1", f"Call BULLSHIT on {play.player.name}'s {play.claim}? [y/N/h] "))
            if ans in ("q", "quit"):
                self._quit()
            elif ans in ("h", "history"):
                self._history(game)
            else:
                return ans in ("y", "yes", "b", "bs")

    def on_call(self, game, caller, play):
        print(c("36;1", f"\n  ★ {caller.name.upper()} {vb(caller, 'call').upper()} BULLSHIT! ★"))
        self.pause(0.8)

    def on_free(self, game, play):
        p = play.player
        n = len(play.cards)
        print(c("33;1", f"{p.name} {vb(p, 'dump')} {n} card{'s' if n != 1 else ''} under the five-9s rule — no calls allowed. "
                        f"({len(p.hand)} left)"))
        self.pause(0.8)

    def on_pass(self, game, play):
        print(c("2", "  nobody challenges."))
        self.pause(0.3)

    def on_result(self, game, r):
        print(f"  Revealed: {cards_str(r.play.cards)}")
        self.pause(0.6)
        if r.lied:
            print(c("32", f"  Liar! {r.accused.name} {vb(r.accused, 'take')} the pile ({r.picked_up} cards)."))
        else:
            print(c("33", f"  Honest! {r.caller.name} {vb(r.caller, 'take')} the pile ({r.picked_up} cards)."))
        self.pause(0.6)

    def on_winner(self, game, winner):
        print(c("32;1", f"\n  ★★★ {winner.name} {vb(winner, 'win')}! ★★★ " +
                ("Congratulations!" if winner.human else "")))

    def play_again(self) -> bool:
        try:
            return input("Play again? [y/N] ").strip().lower() in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            print()
            return False
