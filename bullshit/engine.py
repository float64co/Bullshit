"""Core rules for Bullshit! (a.k.a. Cheat). UI-agnostic."""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
SUITS = ["♠", "♥", "♦", "♣"]
JOKER = 13  # rank index of a joker (wild: always counts as the claimed rank)
MAX_PLAY = 4
FREE_RANK = 8  # the 9s
FREE_PLAY = 5


class QuitGame(Exception):
    """Raised by a UI when the human wants out."""


def vb(player, base: str, third: str | None = None) -> str:
    """Verb agreement: 'You play' but 'Marge plays'."""
    if player.name.lower() == "you":
        return base
    return third or base + "s"


@dataclass(frozen=True, order=True)
class Card:
    rank: int  # 0..12, or JOKER
    suit: int  # 0..3

    @property
    def joker(self) -> bool:
        return self.rank == JOKER

    @property
    def label(self) -> str:
        return "JK" if self.joker else RANKS[self.rank] + SUITS[self.suit]

    @property
    def red(self) -> bool:
        return not self.joker and self.suit in (1, 2)

    def __str__(self) -> str:
        return self.label


@dataclass
class Player:
    idx: int
    name: str
    human: bool = False
    hand: list = field(default_factory=list)
    bot: object = None
    # running in-game record
    plays: int = 0
    lies: int = 0
    calls: int = 0
    calls_ok: int = 0

    def sort_hand(self) -> None:
        self.hand.sort()

    @property
    def style(self) -> str:
        return getattr(self.bot, "style", "") if self.bot else ""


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

    @property
    def truthful(self) -> bool:
        return all(c.rank == self.rank or c.joker for c in self.cards)


@dataclass
class Result:
    caller: Player
    accused: Player
    play: Play
    lied: bool
    loser: Player
    picked_up: int


@dataclass
class HistoryEntry:
    number: int
    player: str
    rank: int
    count: int
    free: bool = False
    caller: str | None = None
    lied: bool | None = None
    loser: str | None = None
    picked_up: int = 0


class Game:
    def __init__(self, names, humans=(0,), decks=1, rng=None, bot_factory=None,
                 five_nines=False, jokers=0, start_rank=0):
        """names: player names in seat order. humans: seats of human players."""
        self.rng = rng or random.Random()
        n = len(names)
        if n < 2:
            raise ValueError("need at least two players")
        if not 0 <= start_rank < 13:
            raise ValueError("start_rank must be 0-12")
        self.five_nines = five_nines
        self.decks = decks or 1
        self.jokers = jokers
        humans = set(humans or ())
        self.players = [Player(i, nm, human=(i in humans)) for i, nm in enumerate(names)]
        if bot_factory:
            for p in self.players:
                if not p.human:
                    p.bot = bot_factory(self.rng, p)
        self.pile: list[Card] = []
        self.turn = 0
        self.rank = start_rank
        self.last_play: Play | None = None
        self.winner: Player | None = None
        self.history: list[HistoryEntry] = []
        # public record of called plays by number of cards played: [lies, total]
        self.k_stats = {k: [0, 0] for k in range(1, FREE_PLAY + 1)}
        # public knowledge: ranks everyone has seen a player pick up (revealed by a call)
        self.known: list[Counter] = [Counter() for _ in self.players]
        self.deal()

    # ---- derived ----
    @property
    def humans(self):
        return [p for p in self.players if p.human]

    @property
    def total_cards(self) -> int:
        return 52 * self.decks + self.jokers

    @property
    def max_copies(self) -> int:
        """Most cards that could ever pass for one rank (jokers are wild)."""
        return 4 * self.decks + self.jokers

    @property
    def free_turn(self) -> bool:
        """Five-9s rule is live: on a 9s turn a player may dump cards uncallably (see is_free)."""
        return self.five_nines and self.rank == FREE_RANK

    def is_free(self, cards) -> bool:
        """A 9s-turn play is free if it's exactly five cards, or if the player holds fewer
        than five (then any number of their cards, even their last, is a free dump)."""
        return self.free_turn and (len(cards) == FREE_PLAY or len(self.current.hand) < FREE_PLAY)

    @property
    def max_play(self) -> int:
        return FREE_PLAY if self.free_turn and len(self.current.hand) >= FREE_PLAY else MAX_PLAY

    @property
    def current(self) -> Player:
        return self.players[self.turn]

    # ---- setup ----
    def deal(self) -> None:
        deck = [Card(r, s) for _ in range(self.decks) for r in range(13) for s in range(4)]
        deck += [Card(JOKER, 0)] * self.jokers
        self.rng.shuffle(deck)
        for i, c in enumerate(deck):
            self.players[i % len(self.players)].hand.append(c)
        for p in self.players:
            p.sort_hand()

    def order_after(self, idx: int):
        n = len(self.players)
        return [self.players[(idx + k) % n] for k in range(1, n)]

    # ---- actions ----
    def play(self, cards) -> Play:
        p = self.current
        cards = list(cards)
        free = self.is_free(cards)
        if not cards or not (free or len(cards) <= MAX_PLAY):
            raise ValueError(f"play 1-{MAX_PLAY} cards")
        for c in cards:
            p.hand.remove(c)  # ValueError if not held
        k = self.known[p.idx]
        for c in cards:
            if (c.rank == self.rank or c.joker) and k[c.rank] > 0:
                k[c.rank] -= 1
        self.pile.extend(cards)
        self.last_play = Play(p, cards, self.rank, free)
        if not free:
            p.plays += 1
            p.lies += not self.last_play.truthful
        return self.last_play

    def call(self, caller: Player) -> Result:
        play = self.last_play
        lied = not play.truthful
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
        caller.calls += 1
        caller.calls_ok += lied
        return Result(caller, play.player, play, lied, loser, n)

    def record(self, play: Play, result: Result | None = None) -> None:
        self.history.append(HistoryEntry(
            len(self.history) + 1, play.player.name, play.rank, len(play.cards), play.free,
            result.caller.name if result else None,
            result.lied if result else None,
            result.loser.name if result else None,
            result.picked_up if result else 0))

    def check_winner(self) -> Player | None:
        p = self.current
        if not p.hand:
            self.winner = p
        return self.winner

    def advance(self) -> None:
        self.turn = (self.turn + 1) % len(self.players)
        self.rank = (self.rank + 1) % 13


def run(game: Game, ui, observers=()) -> Player:
    """Drive a full game. `ui` supplies the humans' decisions and renders events;
    `observers` get the same event calls (on_start/on_play/on_result/on_winner...)."""

    def emit(name, *args):
        getattr(ui, name)(*args)
        for o in observers:
            f = getattr(o, name, None)
            if f:
                f(*args)

    emit("on_start", game)
    while True:
        p = game.current
        emit("on_turn", game)
        cards = ui.choose_play(game) if p.human else p.bot.choose_play(game, p)
        play = game.play(cards)
        emit("on_play", game, play)

        caller = None
        result = None
        if play.free:
            emit("on_free", game, play)
        else:
            # humans get first refusal so CPUs can't pre-empt them, then CPUs in seat order
            order = game.order_after(p.idx)
            order = [q for q in order if q.human] + [q for q in order if not q.human]
            for q in order:
                yes = ui.ask_call(game, play, q) if q.human else q.bot.wants_call(game, q, play)
                if yes:
                    caller = q
                    break
            if caller:
                emit("on_call", game, caller, play)
                result = game.call(caller)
                emit("on_result", game, result)
            else:
                emit("on_pass", game, play)
        game.record(play, result)

        if game.check_winner():
            emit("on_winner", game, game.winner)
            return game.winner
        game.advance()
