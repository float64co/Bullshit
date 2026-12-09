import random
from collections import Counter

import pytest

from bullshit.ai import DIFFICULTIES, NAMES, STYLES, Bot, make_factory
from bullshit.engine import JOKER, Card, Game, QuitGame, run, vb


class Silent:
    """UI stub: never prints, humans always play their first card and never call."""

    def __getattr__(self, name):
        return lambda *a, **k: None

    def choose_play(self, game):
        return game.current.hand[: game.max_play][:1]

    def ask_call(self, game, play, who):
        return False


def bots(n, **kw):
    return Game(NAMES[:n], humans=(), rng=random.Random(kw.pop("seed", 0)),
                bot_factory=make_factory(kw.pop("difficulty", "normal")), **kw)


def multiset(g):
    return Counter(c for p in g.players for c in p.hand) + Counter(g.pile)


def test_deal_one_deck():
    g = bots(4)
    assert sorted(len(p.hand) for p in g.players) == [13] * 4
    assert set(multiset(g).values()) == {1} and len(multiset(g)) == 52


@pytest.mark.parametrize("decks,jokers", [(1, 0), (2, 0), (1, 2), (3, 4)])
def test_card_conservation(decks, jokers):
    g = bots(5, decks=decks, jokers=jokers, seed=3)
    run(g, Silent())
    m = multiset(g)
    assert sum(m.values()) == 52 * decks + jokers
    assert all(v == decks for c, v in m.items() if not c.joker)
    assert m[Card(JOKER, 0)] == jokers


def test_default_is_always_one_deck():
    for n in (2, 8, 12):
        assert bots(n).decks == 1


def test_call_honest_and_liar():
    g = Game(["a", "b", "c"], humans=(), rng=random.Random(1))
    a, b, c = g.players
    a.hand = [Card(0, 0), Card(5, 1)]
    g.play([a.hand[0]])               # honest: claimed A
    res = g.call(b)
    assert not res.lied and res.loser is b and len(b.hand) > 13 and g.pile == []
    g.advance()
    g.current.hand = [Card(5, 0)]
    g.play([Card(5, 0)])              # claimed 2, played a 6
    res = g.call(c)
    assert res.lied and res.loser is g.players[1]


def test_play_validation():
    g = Game(["a", "b"], humans=(), rng=random.Random(1))
    with pytest.raises(ValueError):
        g.play([])
    with pytest.raises(ValueError):
        g.play(g.current.hand[:5])    # five only allowed under five-nines
    with pytest.raises(ValueError):
        g.play([Card(0, 0)] if Card(0, 0) not in g.current.hand else [Card(JOKER, 0)])


def test_joker_is_wild():
    g = Game(["a", "b"], humans=(), rng=random.Random(1), jokers=1)
    p = g.current
    p.hand = [Card(JOKER, 0), Card(3, 0)]
    play = g.play([Card(JOKER, 0)])
    assert play.truthful and not g.call(g.players[1]).lied


def test_five_nines_free_play():
    g = Game(["a", "b"], humans=(), rng=random.Random(1), five_nines=True, start_rank=8)
    assert g.free_turn and g.max_play == 5
    play = g.play(g.current.hand[:5])
    assert play.free and len(play.cards) == 5
    g2 = Game(["a", "b"], humans=(), rng=random.Random(1), five_nines=False, start_rank=8)
    assert not g2.free_turn
    with pytest.raises(ValueError):
        g2.play(g2.current.hand[:5])


def test_five_nines_never_callable_in_run():
    g = bots(4, five_nines=True, seed=5)
    calls = []

    class U(Silent):
        def on_call(self, game, caller, play):
            calls.append(play.free)

    run(g, U())
    assert not any(calls)
    assert any(h.free for h in g.history)


def test_start_rank():
    assert Game(["a", "b"], humans=(), start_rank=6).rank == 6
    with pytest.raises(ValueError):
        Game(["a", "b"], humans=(), start_rank=13)


def test_rank_wraps():
    g = Game(["a", "b"], humans=(), start_rank=12)
    g.advance()
    assert g.rank == 0


def test_history_records_calls():
    g = bots(3, seed=2)
    run(g, Silent())
    assert len(g.history) > 3
    assert all(h.caller is None or h.lied is not None for h in g.history)
    assert [h.number for h in g.history] == list(range(1, len(g.history) + 1))


def test_known_cards_after_call():
    g = Game(["a", "b", "c"], humans=(), rng=random.Random(1))
    a, b, _ = g.players
    a.hand = [Card(4, 0)]
    g.play([Card(4, 0)])          # claims A, is 5
    g.call(b)
    assert g.known[a.idx][4] == 1


def test_vb():
    class P:
        def __init__(self, n): self.name = n
    assert vb(P("You"), "play") == "play" and vb(P("Marge"), "play") == "plays"
    assert vb(P("you"), "pick") == "pick"


def test_in_game_records():
    g = bots(3, seed=4)
    run(g, Silent())
    assert sum(p.plays for p in g.players) > 0
    assert all(p.calls_ok <= p.calls for p in g.players)
    assert all(p.lies <= p.plays for p in g.players)


def test_hot_seat_asks_every_human():
    g = Game(["a", "b", "c"], humans=(0, 1), rng=random.Random(2),
             bot_factory=make_factory("easy"))
    asked = []

    class U(Silent):
        def ask_call(self, game, play, who):
            asked.append((play.player.name, who.name))
            return False

    run(g, U())
    assert ("a", "b") in asked or ("b", "a") in asked
    assert all(p != w for p, w in asked)


def test_quit_propagates():
    class Q(Silent):
        def choose_play(self, game):
            raise QuitGame

    with pytest.raises(QuitGame):
        run(Game(["a", "b"], humans=(0,), rng=random.Random(1), bot_factory=make_factory()), Q())


@pytest.mark.parametrize("diff", list(DIFFICULTIES))
@pytest.mark.parametrize("n", [2, 4, 9])
def test_cpu_games_finish(diff, n):
    for seed in range(3):
        g = bots(n, seed=seed, difficulty=diff, jokers=seed % 3, five_nines=bool(seed % 2))
        winner = run(g, Silent())
        assert winner is not None and not winner.hand


def test_styles_and_difficulty():
    rng = random.Random(0)
    for style in STYLES:
        b = Bot(rng, None, "hard", style)
        assert b.style == style and 0 <= b.bluff <= 1 and 0 <= b.aggro <= 1
    with pytest.raises(KeyError):
        Bot(rng, None, "impossible")


def test_bot_calls_the_impossible():
    g = Game(["a", "b"], humans=(), rng=random.Random(1), bot_factory=make_factory("hard"))
    me, other = g.players
    me.hand = [Card(0, 0), Card(0, 1), Card(0, 2)]
    other.hand = [Card(5, 0)] * 3
    g.rank = 0
    other_play = None
    g.turn = 1
    g.play([Card(5, 0), Card(5, 0)])  # claims two aces; I hold 3 of the 4
    assert me.bot.wants_call(g, me, g.last_play)


def test_bot_play_is_legal_everywhere():
    for seed in range(20):
        g = bots(4, seed=seed, jokers=2, five_nines=True, start_rank=seed % 13)
        for _ in range(30):
            if g.check_winner():
                break
            cards = g.current.bot.choose_play(g, g.current)
            assert 1 <= len(cards) <= g.max_play
            g.play(cards)
            g.advance()


def _nines(hand_size, **kw):
    g = Game(["a", "b"], humans=(), rng=random.Random(1), five_nines=True, start_rank=8,
             bot_factory=make_factory("normal"), **kw)
    g.current.hand = g.current.hand[:hand_size]
    return g


def test_five_nines_short_hand_any_count_is_free():
    for k in (1, 2, 3, 4):
        g = _nines(4)
        assert g.free_turn and g.max_play == 4
        play = g.play(g.current.hand[:k])
        assert play.free, k


def test_five_nines_exactly_five_cards_in_hand():
    g = _nines(5)
    assert g.max_play == 5
    assert not g.play(g.current.hand[:4]).free   # fewer than five from a full hand: normal claim
    g = _nines(5)
    assert g.play(g.current.hand[:5]).free


def test_five_nines_last_cards_win_uncalled():
    g = _nines(3)
    cards = list(g.current.hand)
    play = g.play(cards)
    assert play.free and g.check_winner() is g.players[0]


def test_five_nines_off_short_hand_is_normal():
    g = Game(["a", "b"], humans=(), rng=random.Random(1), five_nines=False, start_rank=8)
    g.current.hand = g.current.hand[:3]
    assert not g.play(g.current.hand[:2]).free
