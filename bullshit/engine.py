"""Core rules for Bullshit! (a.k.a. Cheat). UI-agnostic."""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
SUITS = ["♠", "♥", "♦", "♣"]
MAX_PLAY = 4
FREE_RANK = 8  # the 9s
FREE_PLAY = 5


class QuitGame(Exception):
    """Raised by a UI when the human wants out."""


@dataclass(frozen=True, order=True)
class Card:
    rank: int  # 0..12
    suit: int  # 0..3

    @property
    def label(self) -> str:
        return RANKS[self.rank] + SUITS[self.suit]

    @property
    def red(self) -> bool:
        return self.suit in (1, 2)

    def __str__(self) -> str:
        return self.label


@dataclass
class Player:
    idx: int
    name: str
    human: bool = False
    hand: list = field(default_factory=list)
    bot: object = None

    def sort_hand(self) -> None:
        self.hand.sort()


@dataclass
class Play:
    player: Player
    cards: list
    rank: int  # the rank that was *claimed*
    free: bool = False  # five-9s rule: uncallable dump

    @property
    def claim(self) -> str:
        n = len(self.cards)
        return f"{n} × {RANKS[self.rank]}"


@dataclass
class Result:
    caller: Player
    accused: Player
    play: Play
    lied: bool
    loser: Player
    picked_up: int


class Game:
    def __init__(self, names, human_index=0, decks=None, rng=None, bot_factory=None, five_nines=False):
        """names: list of player names. human_index: seat of the human or None."""
        self.rng = rng or random.Random()
        self.five_nines = five_nines
        n = len(names)
        if n < 2:
            raise ValueError("need at least two players")
        self.decks = decks or (1 if n <= 6 else 2)
        self.players = [Player(i, nm, human=(i == human_index)) for i, nm in enumerate(names)]
        if bot_factory:
            for p in self.players:
                if not p.human:
                    p.bot = bot_factory(self.rng, p)
        self.pile: list[Card] = []
        self.turn = 0
        self.rank = 0
        self.last_play: Play | None = None
        self.winner: Player | None = None
        # public knowledge: ranks everyone has seen a player pick up (revealed by a call)
        # public record of called bluffs by number of cards played: [lies, total]
        self.k_stats = {k: [0, 0] for k in range(1, MAX_PLAY + 1)}
        self.known: list[Counter] = [Counter() for _ in self.players]
        self.deal()

    @property
    def max_copies(self) -> int:
        return 4 * self.decks

    @property
    def free_turn(self) -> bool:
        """Five-9s rule: on a 9s turn, a player holding 5+ cards may dump any five, uncallable."""
        return self.five_nines and self.rank == FREE_RANK and len(self.current.hand) >= FREE_PLAY

    @property
    def max_play(self) -> int:
        return FREE_PLAY if self.free_turn else MAX_PLAY

    @property
    def current(self) -> Player:
        return self.players[self.turn]

    def deal(self) -> None:
        deck = [Card(r, s) for _ in range(self.decks) for r in range(13) for s in range(4)]
        self.rng.shuffle(deck)
        for i, c in enumerate(deck):
            self.players[i % len(self.players)].hand.append(c)
        for p in self.players:
            p.sort_hand()

    def order_after(self, idx: int):
        n = len(self.players)
        return [self.players[(idx + k) % n] for k in range(1, n)]

    def play(self, cards) -> Play:
        p = self.current
        cards = list(cards)
        free = self.free_turn and len(cards) == FREE_PLAY
        if not (free or 1 <= len(cards) <= MAX_PLAY):
            raise ValueError(f"play 1-{MAX_PLAY} cards")
        for c in cards:
            p.hand.remove(c)  # ValueError if not held
        k = self.known[p.idx]
        for c in cards:
            if c.rank == self.rank and k[c.rank] > 0:
                k[c.rank] -= 1
        self.pile.extend(cards)
        self.last_play = Play(p, cards, self.rank, free)
        return self.last_play

    def call(self, caller: Player) -> Result:
        play = self.last_play
        lied = any(c.rank != play.rank for c in play.cards)
        loser = play.player if lied else caller
        n = len(self.pile)
        st = self.k_stats[len(play.cards)]
        st[0] += lied
        st[1] += 1
        for c in play.cards:
            self.known[loser.idx][c.rank] += 1
        loser.hand.extend(self.pile)
        loser.sort_hand()
        self.pile = []
        return Result(caller, play.player, play, lied, loser, n)

    def check_winner(self) -> Player | None:
        p = self.current
        if not p.hand:
            self.winner = p
        return self.winner

    def advance(self) -> None:
        self.turn = (self.turn + 1) % len(self.players)
        self.rank = (self.rank + 1) % 13


def run(game: Game, ui) -> Player:
    """Drive a full game. `ui` supplies the human's decisions and renders events."""
    ui.on_start(game)
    while True:
        p = game.current
        ui.on_turn(game)
        cards = ui.choose_play(game) if p.human else p.bot.choose_play(game, p)
        play = game.play(cards)
        ui.on_play(game, play)

        caller = None
        if play.free:
            ui.on_free(game, play)
            order = []
        else:
            order = None
        # humans get first refusal so CPUs can't pre-empt them, then CPUs in seat order
        if order is None:
            order = game.order_after(p.idx)
            order = [q for q in order if q.human] + [q for q in order if not q.human]
        for q in order:
            yes = ui.ask_call(game, play) if q.human else q.bot.wants_call(game, q, play)
            if yes:
                caller = q
                break
        if caller:
            ui.on_call(game, caller, play)
            ui.on_result(game, game.call(caller))
        elif not play.free:
            ui.on_pass(game, play)

        if game.check_winner():
            ui.on_winner(game, game.winner)
            return game.winner
        game.advance()
