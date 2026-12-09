"""curses interface."""
from __future__ import annotations

import curses
import random
import time

from .engine import MAX_PLAY, RANKS, QuitGame, run
from .intro import BANNER, BW, Palette, put, run_intro

CELL = 5
CALL_WINDOW = 2.0  # seconds the human has to call (never scaled by --fast)
OPP_COL_W = 27


class TUI:
    def __init__(self, scr, speed=1.0, manual=False):
        self.scr = scr
        self.manual = manual
        self.speed = speed
        self.pal = Palette()
        self.game = None
        self.log: list[tuple[str, int]] = []
        self.cursor = 0
        self.selected: set[int] = set()
        self.prompt = ""
        self.overlay: list[tuple[str, int]] | None = None
        self.help = ""
        p = self.pal
        self.c_red = p(196, curses.COLOR_RED) | curses.A_BOLD
        self.c_card = p(255) | curses.A_BOLD
        self.c_name = p(220, curses.COLOR_YELLOW) | curses.A_BOLD
        self.c_good = p(82, curses.COLOR_GREEN) | curses.A_BOLD
        self.c_bad = p(203, curses.COLOR_RED) | curses.A_BOLD
        self.c_dim = p(245) | curses.A_DIM
        self.c_info = p(81, curses.COLOR_CYAN)
        self.c_hot = p(201, curses.COLOR_MAGENTA) | curses.A_BOLD
        self.c_text = p(252)
        curses.init_pair(200, 231 if curses.COLORS >= 256 else curses.COLOR_WHITE, curses.COLOR_BLACK)
        self.c_title = curses.color_pair(200) | curses.A_BOLD
        self.c_call = p(51, curses.COLOR_CYAN) | curses.A_BOLD
        self.c_border = self.c_call
        self.pastels = [p(c, b) | curses.A_BOLD for c, b in (
            (218, curses.COLOR_MAGENTA), (216, curses.COLOR_YELLOW), (157, curses.COLOR_GREEN),
            (117, curses.COLOR_CYAN), (183, curses.COLOR_MAGENTA), (229, curses.COLOR_YELLOW),
            (223, curses.COLOR_YELLOW), (159, curses.COLOR_CYAN), (195, curses.COLOR_WHITE),
            (151, curses.COLOR_GREEN))]

    # ---------- helpers ----------
    def say(self, text, attr=None):
        self.log.append((text, self.c_text if attr is None else attr))
        del self.log[:-200]

    def card_attr(self, card):
        return self.c_red if card.red else self.c_card

    def human(self):
        return next((p for p in self.game.players if p.human), None)

    # ---------- drawing ----------
    def draw(self):
        scr, g = self.scr, self.game
        scr.erase()
        h, w = scr.getmaxyx()
        if h < 18 or w < 50:
            put(scr, 0, 0, "Terminal too small (need 50x18)", self.c_bad)
            scr.refresh()
            return
        # title bar
        put(scr, 0, 1, "♠ ♥ ", self.c_red)
        put(scr, 0, 5, "BULLSHIT!", self.c_title)
        put(scr, 0, 14, " ♦ ♣", self.c_red)
        claim = f"Claim: {RANKS[g.rank]}"
        put(scr, 0, w - len(claim) - 2, claim, self.c_good)
        if g.decks > 1:
            decks = f"{g.decks} decks  │  "
            put(scr, 0, w - len(claim) - 2 - len(decks), decks, self.c_info)
        put(scr, 1, 0, "─" * w, self.c_dim)

        # opponents grid
        cols = max(1, (w - 2) // OPP_COL_W)
        rows = -(-len(g.players) // cols)
        for i, p in enumerate(g.players):
            r, c = divmod(i, cols)
            y, x = 2 + r, 1 + c * OPP_COL_W
            cur = p is g.current
            name = (p.name + (" (you)" if p.human and p.name != "You" else ""))[:13]
            bar = "▮" * min(len(p.hand), 8) + ("+" if len(p.hand) > 8 else "")
            attr = (self.c_name | curses.A_REVERSE) if cur else (self.c_info if not p.human else self.c_good)
            put(scr, y, x, ("▶" if cur else " ") + f"{name:<13}", attr)
            put(scr, y, x + 15, f"{len(p.hand):>2} ", self.c_card)
            put(scr, y, x + 18, bar, self.c_dim)

        # pile / status line
        y = 2 + rows
        put(scr, y, 0, "─" * w, self.c_dim)
        lp = g.last_play
        pile = f" PILE ▒▒▒ {len(g.pile)} cards "
        put(scr, y + 1, 0, pile, self.c_hot)
        if lp and g.pile:
            put(scr, y + 1, len(pile) + 2, f"last: {lp.player.name} claimed {lp.claim}", self.c_text)

        # hand layout
        me = self.human()
        per = max(1, (w - 2) // CELL)
        hand_rows = -(-len(me.hand) // per) if me else 0
        hand_top = h - 3 - hand_rows
        # log
        log_top, log_bot = y + 2, hand_top - 1 if me else h - 3
        room = log_bot - log_top
        if room > 0:
            for i, (t, a) in enumerate(self.log[-room:]):
                put(scr, log_top + i, 1, t[: w - 2], a)
        # hand
        if me:
            put(scr, hand_top - 1, 0, "─" * w, self.c_dim)
            for i, card in enumerate(me.hand):
                r, c = divmod(i, per)
                lab = card.label
                at = self.card_attr(card)
                if i in self.selected:
                    at |= curses.A_REVERSE
                txt = f"[{lab:^3}]" if i == self.cursor and self.prompt_mode == "play" else f" {lab:^3} "
                put(scr, hand_top + r, 1 + c * CELL, txt, at)
        put(scr, h - 2, 1, self.prompt[: w - 2], self.c_name)
        put(scr, h - 1, 1, self.help[: w - 2], self.c_dim)

        if self.overlay:
            self._draw_overlay(h, w)
        scr.refresh()

    prompt_mode = ""

    def _draw_overlay(self, h, w):
        lines = self.overlay
        bw = min(w - 2, max(len(t) for t, _ in lines) + 6)
        bh = len(lines) + 2
        y0, x0 = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
        for r in range(bh):
            put(self.scr, y0 + r, x0, " " * bw)
        put(self.scr, y0, x0, "╔" + "═" * (bw - 2) + "╗", self.c_border)
        put(self.scr, y0 + bh - 1, x0, "╚" + "═" * (bw - 2) + "╝", self.c_border)
        for r in range(1, bh - 1):
            put(self.scr, y0 + r, x0, "║", self.c_border)
            put(self.scr, y0 + r, x0 + bw - 1, "║", self.c_border)
        for i, (t, a) in enumerate(lines):
            put(self.scr, y0 + 1 + i, x0 + (bw - len(t)) // 2, t, a)

    def wait(self, secs, interruptible=True):
        self.draw()
        end = time.monotonic() + secs * self.speed
        self.scr.timeout(40)
        try:
            while time.monotonic() < end:
                k = self.scr.getch()
                if k == curses.KEY_RESIZE:
                    self.draw()
                elif k in (ord("b"), ord("B")):
                    curses.ungetch(k)  # keep an early call for the call window
                    break
                elif k in (ord("m"), ord("M")):
                    self.toggle_manual()
                elif k != -1 and interruptible:
                    break
        finally:
            self.scr.timeout(-1)

    def key(self):
        while True:
            k = self.scr.getch()
            if k == curses.KEY_RESIZE:
                self.draw()
                continue
            return k

    def toggle_manual(self):
        self.manual = not self.manual
        self.say("Manual stepping ON: you decide on every play." if self.manual
                 else "Manual stepping OFF: timed call window.", self.c_info)

    def confirm_quit(self):
        old = self.prompt
        self.prompt = "Quit game? (y/N)"
        self.draw()
        k = self.key()
        self.prompt = old
        if k in (ord("y"), ord("Y")):
            raise QuitGame

    # ---------- UI interface ----------
    def on_start(self, game):
        self.game = game
        curses.curs_set(0)
        self.say(f"{len(game.players)} players, {game.decks} deck(s). Shed your cards — by any means.", self.c_info)
        self.say("Lie freely. Call BULLSHIT when you smell one.", self.c_info)
        self.wait(0.8)

    def on_turn(self, game):
        p = game.current
        self.selected.clear()
        self.cursor = 0
        self.say(f"— {p.name}: claim {RANKS[game.rank]}s —", self.c_dim)
        self.prompt, self.help = "", ""
        if not p.human:
            self.prompt = f"{p.name} is thinking…"
            self.wait(0.6)
            self.prompt = ""

    def choose_play(self, game):
        me = game.current
        rank = RANKS[game.rank]
        self.prompt_mode = "play"
        self.help = "←→↑↓ move  SPACE select  r select all " + rank + "s  ENTER play  m manual-step  q quit"
        w = self.scr.getmaxyx()[1]
        per = max(1, (w - 2) // CELL)
        try:
            while True:
                mx = game.max_play
                self.prompt = (f"FREE 9s! Play exactly 5 of ANY cards (uncallable), or 1-{MAX_PLAY} as normal "
                               f"[{len(self.selected)} selected]" if mx > MAX_PLAY else
                               f"Your turn! Claim your {len(self.selected)} selected card(s) as {rank}s (max {MAX_PLAY})")
                self.draw()
                k = self.key()
                n = len(me.hand)
                if k in (curses.KEY_LEFT, ord("h")):
                    self.cursor = (self.cursor - 1) % n
                elif k in (curses.KEY_RIGHT, ord("l")):
                    self.cursor = (self.cursor + 1) % n
                elif k in (curses.KEY_UP, ord("k")):
                    self.cursor = max(0, self.cursor - per)
                elif k in (curses.KEY_DOWN, ord("j")):
                    self.cursor = min(n - 1, self.cursor + per)
                elif k == curses.KEY_HOME:
                    self.cursor = 0
                elif k == curses.KEY_END:
                    self.cursor = n - 1
                elif k == ord(" "):
                    if self.cursor in self.selected:
                        self.selected.discard(self.cursor)
                    elif len(self.selected) < game.max_play:
                        self.selected.add(self.cursor)
                elif k in (ord("r"), ord("R")):
                    self.selected = {i for i, c in enumerate(me.hand) if c.rank == game.rank}
                    self.selected = set(sorted(self.selected)[:game.max_play])
                elif k in (ord("c"), 27):
                    self.selected.clear()
                elif k in (10, 13, curses.KEY_ENTER):
                    if self.selected:
                        cards = [me.hand[i] for i in sorted(self.selected)]
                        return cards
                elif k in (ord("m"), ord("M")):
                    self.toggle_manual()
                elif k in (ord("q"), ord("Q")):
                    self.confirm_quit()
        finally:
            self.prompt_mode = ""
            self.selected.clear()

    def on_play(self, game, play):
        p = play.player
        self.say(f"{p.name} plays {play.claim}  ({len(p.hand)} left)", self.c_text)
        self.prompt = f"{p.name} slaps down {play.claim}…"
        self.help = ""
        self.wait(0.7)

    def ask_call(self, game, play):
        me = self.human()
        held = sum(1 for c in me.hand if c.rank == play.rank)
        base = f"{play.player.name} claims {play.claim}. You hold {held} {RANKS[play.rank]}(s). "
        end = time.monotonic() + CALL_WINDOW
        try:
            while True:
                if self.manual:
                    self.prompt = base + "Call it?"
                    self.help = "b = BULLSHIT!   ENTER = pass   m = timed mode   q quit"
                    self.scr.timeout(-1)
                else:
                    left = max(0.0, end - time.monotonic())
                    if left <= 0:
                        return False
                    n = int(left / CALL_WINDOW * 16 + 0.99)
                    self.prompt = base + "[" + "▓" * n + "░" * (16 - n) + "] press b!"
                    self.help = "b = BULLSHIT!   ENTER = pass now   m = manual stepping   q quit"
                    self.scr.timeout(30)
                self.draw()
                k = self.scr.getch()
                if k == -1 or k == curses.KEY_RESIZE:
                    continue
                if k in (ord("b"), ord("B"), ord("y"), ord("Y")):
                    return True
                if k in (10, 13, ord(" "), ord("n"), ord("N"), curses.KEY_ENTER):
                    return False
                if k in (ord("m"), ord("M")):
                    self.toggle_manual()
                    end = time.monotonic() + CALL_WINDOW
                elif k in (ord("q"), ord("Q")):
                    self.confirm_quit()
                    end = time.monotonic() + CALL_WINDOW
        finally:
            self.help = ""
            self.scr.timeout(-1)

    def on_call(self, game, caller, play):
        self.say(f"{caller.name} calls BULLSHIT on {play.player.name}!", self.c_call)
        who = caller.name.upper()
        if self.scr.getmaxyx()[1] >= BW + 6:
            art = random.choice(self.pastels)
            self.overlay = [(r, art) for r in BANNER] + [("", 0), (f"called by {who}", self.c_name)]
        else:
            self.overlay = [("BULLSHIT!", random.choice(self.pastels)), (f"called by {who}", self.c_name)]
        self.prompt = ""
        self.wait(1.1)

    def on_free(self, game, play):
        p = play.player
        self.say(f"{p.name} dumps 5 cards — five-9s rule, no calls!  ({len(p.hand)} left)", self.c_name)
        self.overlay = [("FIVE 9s RULE", self.c_name), (f"{p.name} dumps 5 cards", self.c_text),
                        ("nobody may call bullshit", self.c_dim)]
        self.prompt = ""
        self.wait(1.4)
        self.overlay = None

    def on_pass(self, game, play):
        self.wait(0.25)

    def on_result(self, game, r):
        reveal = "  ".join(c.label for c in r.play.cards)
        pick = lambda pl: "pick" if pl.name.lower() == "you" else "picks"
        if r.lied:
            verdict = f"LIAR! {r.accused.name} takes the pile ({r.picked_up})"
            self.say(f"Revealed {reveal} — liar! {r.accused.name} {pick(r.accused)} up {r.picked_up}.", self.c_good)
            va = self.c_good
        else:
            verdict = f"HONEST! {r.caller.name} takes the pile ({r.picked_up})"
            self.say(f"Revealed {reveal} — honest! {r.caller.name} {pick(r.caller)} up {r.picked_up}.", self.c_bad)
            va = self.c_bad
        self.overlay = [(f"{r.play.player.name} claimed {r.play.claim}:", self.c_text), ("", 0),
                        (reveal, self.card_attr(r.play.cards[0])), ("", 0), (verdict, va)]
        self.wait(2.2)
        self.overlay = None

    def on_winner(self, game, winner):
        you = winner.human
        self.say(f"★ {winner.name} wins! ★", self.c_good)
        self.overlay = [("★ ★ ★", self.c_name), ("YOU WIN!" if you else f"{winner.name} WINS!", self.c_good),
                        ("" if you else "better luck next time", self.c_dim), ("", 0),
                        ("press any key", self.c_dim)]
        self.prompt = self.help = ""
        self.draw()
        self.scr.timeout(-1)
        curses.flushinp()
        self.key()


def play_tui(game, speed=1.0, intro=True, manual=False):
    def main(scr):
        curses.start_color()
        try:
            curses.use_default_colors()
        except curses.error:
            pass
        pal = Palette()
        if intro:
            run_intro(scr, pal)
        ui = TUI(scr, speed, manual)
        scr.keypad(True)
        scr.timeout(-1)
        return run(game, ui)

    return curses.wrapper(main)
