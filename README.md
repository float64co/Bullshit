![Bullshit! in the curses interface](screenshot.png)

# Bullshit!

The bluffing card game, with CPU opponents.

## Install

    pipx install git+https://github.com/float64co/Bullshit    # or: pip install .  (from a clone)
    bullshit

(`pipx install .` from a clone works too.) Requires Python 3.9+. Without installing,
`python -m bullshit` works from the project directory.

## Play

    python -m bullshit                 # curses UI with animated intro, you + 3 CPUs
    python -m bullshit -n 7            # 7 CPUs 
    python -m bullshit -d 2            # shuffle 2 decks together (default is always 1)
    python -m bullshit -u cli          # plain text interface
    python -m bullshit --watch -n 4    # spectate CPUs only
    python -m bullshit --no-intro --fast --seed 42

Rules: the claimed rank climbs A,2,3…K and wraps. On your turn play 1–4 cards face
down and claim they're the current rank. Anyone may call bullshit: a liar takes the
pile, a wrongly-accusing caller takes it. First to empty their hand wins.

Curses keys: arrows/hjkl move, SPACE select, `r` select all of the claimed rank,
ENTER play, `b` call bullshit, ENTER/space let it slide, `q` quit.
You get a 2s window to hit `b` on every CPU play; press `m` (or start with `--manual`)
to step manually instead — each CPU play waits for you to call (`b`) or pass (ENTER).

`--five-nines` house rule: when the claimed rank is 9, a player with 5+ cards may play any five
cards at once, and nobody may call bullshit that turn (1–4 cards play normally).
