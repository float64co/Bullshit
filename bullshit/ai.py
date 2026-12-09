"""CPU opponents."""
from __future__ import annotations

import math
from collections import Counter

from .engine import FREE_PLAY, JOKER, MAX_PLAY

NAMES = [
    "Slick Rick", "Dolores", "Big Tony", "Madame Z", "Lefty", "Nan",
    "The Duke", "Pepper", "Wilbur", "Jinx", "Captain Bluff", "Marge",
    "Fast Eddie", "Gladys", "Vince", "Ophelia",
]

# style: (bluff range, aggro range, blurb)
STYLES = {
    "Bluffer":        ((0.50, 0.80), (0.10, 0.40), "pads plays with lies, slow to call"),
    "Skeptic":        ((0.10, 0.30), (0.70, 1.00), "calls bullshit at the slightest whiff"),
    "Straight Arrow": ((0.00, 0.15), (0.40, 0.60), "rarely lies, calls fairly"),
    "Shark":          ((0.30, 0.50), (0.50, 0.70), "balanced and hard to read"),
    "Wildcard":       ((0.10, 0.80), (0.00, 1.00), "completely unpredictable"),
}
DIFFICULTIES = {"easy": 0.0, "normal": 0.5, "hard": 1.0}


def make_factory(difficulty: str = "normal"):
    return lambda rng, player=None: Bot(rng, player, difficulty)


class Bot:
    """A CPU player. `bluff` = appetite for padding true plays with lies,
    `aggro` = eagerness to call bullshit, `skill` = how well it reasons."""

    def __init__(self, rng, player=None, difficulty="normal", style=None):
        self.rng = rng
        self.difficulty = difficulty
        self.skill = DIFFICULTIES[difficulty]
        self.style = style or rng.choice(list(STYLES))
        (b0, b1), (a0, a1), self.blurb = STYLES[self.style]
        self.bluff = rng.uniform(b0, b1)
        self.aggro = rng.uniform(a0, a1)

    # ---- playing ----
    def choose_play(self, game, me):
        rank = game.rank
        hand = me.hand
        if game.free_turn:  # five-9s rule: always take the free dump
            return self._dump(game, me, hand, FREE_PLAY)
        real = [c for c in hand if c.rank == rank]
        jokers = [c for c in hand if c.joker]
        if self.skill >= 1.0 and real and len(hand) > MAX_PLAY:
            truths = real[:MAX_PLAY]  # hoard jokers for later
        else:
            truths = (real + jokers)[:MAX_PLAY]
        others = [c for c in hand if c.rank != rank and not c.joker]
        if truths:
            cards = list(truths)
            if others and len(cards) < MAX_PLAY and self.rng.random() < self.bluff * 0.4:
                cards += self._dump(game, me, others, 1)
            return cards
        weights = {0.0: [0.5, 0.3, 0.2], 0.5: [0.7, 0.22, 0.08], 1.0: [0.75, 0.2, 0.05]}[self.skill]
        n = self.rng.choices([1, 2, 3], weights)[0]
        return self._dump(game, me, others, min(n, len(others)))

    def _wait(self, game, rank):
        """My turns until the claimed rank would be `rank` (i.e. I can play it honestly)."""
        n = len(game.players)
        for k in range(1, 14):
            if (game.rank + k * n) % 13 == rank:
                return k
        return 99

    def _dump(self, game, me, pool, n):
        """Pick n cards from `pool` to get rid of."""
        pool = list(pool)
        counts = Counter(c.rank for c in me.hand)
        if self.skill == 0.0:
            self.rng.shuffle(pool)
            return pool[:n]
        if self.skill >= 1.0:
            # keep jokers, keep pairs, and keep ranks I can play honestly soonest
            key = lambda c: (c.joker, counts[c.rank] >= 2, -self._wait(game, c.rank), self.rng.random())
        else:
            key = lambda c: (c.joker, counts[c.rank], self.rng.random())
        return sorted(pool, key=key)[:n]

    # ---- calling ----
    def p_truth(self, game, me, play) -> float:
        """P(accused really held `claimed` cards of the rank): hypergeometric over
        cards we can't see, plus what we've seen the accused pick up."""
        k, R, X = len(play.cards), play.rank, play.player
        mine = sum(1 for c in me.hand if c.rank == R or c.joker)
        kx = game.known[X.idx][R] + game.known[X.idx][JOKER]
        need = max(0, k - kx)
        if need == 0:
            return 0.97
        others = [j for j in range(len(game.players)) if j != me.idx]
        K = game.max_copies - mine - sum(game.known[j][R] + game.known[j][JOKER] for j in others)
        known_total = sum(sum(game.known[j].values()) for j in others)
        N = game.total_cards - len(me.hand) - known_total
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
        R = play.rank
        mine = sum(1 for c in me.hand if c.rank == R or c.joker)
        if mine + k > game.max_copies and len(game.history) <= 500:
            return True  # mathematically impossible: sure thing (unless the table is worn out)
        model = 1 - self.p_truth(game, me, play)
        lies, seen = game.k_stats[k]
        empirical = (lies + 2) / (seen + 4)  # what called plays of this size have turned out to be
        w = (seen / (seen + 6)) * (0.0 if self.skill == 0.0 else 1.0)
        p_lie = (1 - 0.65 * w) * model + 0.65 * w * empirical
        pile = len(game.pile)
        thr = 0.55 - 0.25 * self.aggro + pile * 0.006 * (1 - 0.5 * self.aggro)
        thr += self.rng.gauss(0, {0.0: 0.15, 0.5: 0.05, 1.0: 0.02}[self.skill])
        if not play.player.hand:  # they win unless we stop them: be much more suspicious
            thr = 0.2 + 0.1 * (1 - self.aggro)
        # long games: the table gets tired of arguing, which breaks endless pickup cycles
        thr += max(0, len(game.history) - 250) / 250
        if p_lie > thr:
            return True
        return self.rng.random() < 0.04 * self.aggro
