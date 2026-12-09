![Bullshit! in the curses interface](screenshot.png)

# Bullshit!

The bluffing card game, with CPU opponents. Curses UI with an animated intro, a plain
CLI, 1–12 CPUs with their own personalities, and a pile of house rules.

## Play

    python -m bullshit                 # curses UI with animated intro, you + 3 CPUs
    python -m bullshit -n 7            # 7 CPUs
    python -m bullshit --difficulty hard
    python -m bullshit -u cli          # plain text interface
    python -m bullshit --watch -n 4    # spectate CPUs only
    python -m bullshit --humans 2 -n 2 # hot-seat: two people share the keyboard
    python -m bullshit --name Luke --jokers 2 --five-nines
    python -m bullshit --stats         # your saved record

Rules: the claimed rank climbs A,2,3…K and wraps. On your turn play 1–4 cards face
down and claim they're the current rank. Anyone may call bullshit: a liar takes the
pile, a wrongly-accusing caller takes it. First to empty their hand wins. There is no
draw pile: the whole deck is dealt at the start.

### Options

| flag | what it does |
| --- | --- |
| `-n, --cpus N` | number of CPU players (default 3) |
| `--difficulty easy\|normal\|hard` | how clever the CPUs are. Each CPU also has a personality: Bluffer, Skeptic, Straight Arrow, Shark or Wildcard (press `i` in game) |
| `--humans N`, `--name NAME` | hot-seat play; repeat `--name` per person. The board hides between turns |
| `-d, --decks N` | shuffle N decks together (default always 1) |
| `--jokers N` | add N wild jokers (`JK`) that count as whatever rank is claimed |
| `--start-rank RANK` | rank claimed on the first turn (default A) |
| `--five-nines` | on a 9s turn, a player may play any five cards and nobody may call. With fewer than five cards you can dump any number of them (even your last) the same way |
| `--timed` | start with a timed call window instead of the default manual stepping |
| `--call-time SECS` | length of that window (min 1.5, default 2); implies `--timed` |
| `--theme default\|light\|mono`, `--no-color` | colours (also honours `NO_COLOR`) |
| `--no-mouse`, `--no-intro`, `--fast` | curses UI behaviour |
| `--stats`, `--no-stats` | show / don't record your stats (`~/.local/share/bullshit/stats.json`) |
| `--seed N`, `--watch`, `--version` | the rest |

### Curses keys

Arrows/hjkl move, SPACE or a click selects, `r` selects all of the claimed rank (and
jokers), ENTER or the PLAY button plays, `b` or the BULLSHIT! button calls,
ENTER/space/PASS lets it slide, `H` shows recent plays and who called whom, `i` shows
the players (personalities, calls, bluffs), `m` toggles between manual stepping (the default: each CPU play waits for you to call or pass) and a timed call window, `q` quits.
After a win you can play again with `y`.

## Develop

    pip install -e '.[dev]'
    pytest

## Install

    pipx install git+https://github.com/float64co/Bullshit    # or: pip install .  (from a clone)
    bullshit

(`pipx install .` from a clone works too.) Requires Python 3.9+. Without installing,
`python -m bullshit` works from the project directory.
