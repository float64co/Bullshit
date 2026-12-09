"""CPU opponents."""
from __future__ import annotations

import math
from collections import Counter

from .engine import MAX_PLAY

NAMES = [
    "Slick Rick", "Dolores", "Big Tony", "Madame Z", "Lefty", "Nan",
    "The Duke", "Pepper", "Wilbur", "Jinx", "Captain Bluff", "Marge",
    "Fast Eddie", "Gladys", "Vince", "Ophelia",
]


class Bot:
    """A CPU player. `bluff` = appetite for padding true plays with lies,
    `aggro` = eagerness to call bullshit."""

    def __init__(self, rng, player=None):
        self.rng = rng
        self.bluff = rng.uniform(0.1, 0.6)
        self.aggro = rng.uniform(0.0, 1.0)

    # ---- playing ----
    def choose_play(self, game, me):
        rank = game.rank
        hand = me.hand
        if game.free_turn:  # five-9s rule: always take the free dump
            return self._junk(list(hand), 5)
        truths = [c for c in hand if c.rank == rank][:MAX_PLAY]
        others = [c for c in hand if c.rank != rank]
        if truths:
            cards = list(truths)
            if others and len(cards) < MAX_PLAY and self.rng.random() < self.bluff * 0.4:
                cards.append(self._junk(others, 1)[0])
            return cards
        n = self.rng.choices([1, 2, 3], [0.7, 0.22, 0.08])[0]
        return self._junk(others, min(n, len(others)))

    def _junk(self, cards, n):
        """Dump the cards we're least likely to ever play honestly (singletons first)."""
        counts = Counter(c.rank for c in cards)
        ranked = sorted(cards, key=lambda c: (counts[c.rank], self.rng.random()))
        return ranked[:n]

    # ---- calling ----
    def p_truth(self, game, me, play) -> float:
        """P(accused really held `claimed` cards of the rank): hypergeometric over
        cards we can't see, plus what we've seen the accused pick up."""
        k, R, X = len(play.cards), play.rank, play.player
        mine = sum(1 for c in me.hand if c.rank == R)
        kx = game.known[X.idx][R]
        need = max(0, k - kx)
        if need == 0:
            return 0.97
        others = [j for j in range(len(game.players)) if j != me.idx]
        K = game.max_copies - mine - sum(game.known[j][R] for j in others)
        known_total = sum(sum(game.known[j].values()) for j in others)
        N = 52 * game.decks - len(me.hand) - known_total
        h = max(0, len(X.hand) + k - sum(game.known[X.idx].values()))
        h = min(h, N)
        K = min(K, N)
        if K < need or N <= 0:
            return 0.0
        den = math.comb(N, h)
        p = sum(math.comb(K, x) * math.comb(N - K, h - x) for x in range(need, min(K, h) + 1))
        return p / den if den else 0.0

    def wants_call(self, game, me, play) -> bool:
        k = len(play.cards)
        mine = sum(1 for c in me.hand if c.rank == play.rank)
        if mine + k > game.max_copies:
            return True  # mathematically impossible: sure thing
        model = 1 - self.p_truth(game, me, play)
        lies, seen = game.k_stats[k]
        empirical = (lies + 2) / (seen + 4)  # what called plays of this size have turned out to be
        w = seen / (seen + 6)
        p_lie = (1 - 0.65 * w) * model + 0.65 * w * empirical
        pile = len(game.pile)
        thr = 0.55 - 0.25 * self.aggro + pile * 0.006 * (1 - 0.5 * self.aggro)
        thr += self.rng.gauss(0, 0.05)
        if not play.player.hand:  # they win unless we stop them: be much more suspicious
            thr = 0.2 + 0.1 * (1 - self.aggro)
        if p_lie > thr:
            return True
        return self.rng.random() < 0.04 * self.aggro
