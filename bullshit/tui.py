"""curses interface."""
from __future__ import annotations

import curses
import math
import random
import time

from . import intro
from .engine import MAX_PLAY, RANKS, QuitGame, run, vb
from .intro import BANNER, BW, Palette, put, run_intro

CELL = 5          # compact hand: one line per card
CARD_W, PITCH = 5, 6   # art hand: 5-wide sprites, 1 column gap
ART_ROW_H = 4     # lift row + 3 card rows
OPP_COL_W = 27
OPP_NARROW_W = 19
MIN_H, MIN_W = 16, 50


def segs(line):
    """Normalise an overlay line to a list of (text, attr) segments."""
    if isinstance(line, tuple):
        return [line]
    return line


class TUI:
    def __init__(self, scr, pal=None, speed=1.0, manual=False, call_time=2.0):
        self.scr = scr
        self.pal = pal or Palette()
        self.speed = speed
        self.manual = manual or call_time <= 0
        self.call_time = call_time if call_time > 0 else 2.0
        self.game = None
        self.log: list[tuple[str, int]] = []
        self.cursor = 0
        self.selected: set[int] = set()
        self.prompt = ""
        self.help = ""
        self.overlay = None
        self.prompt_mode = ""
        self.viewer = None
        self.rematch = False
        self.btns: list[tuple[str, str]] = []
        self.btn_rects: list[tuple[int, int, int, str]] = []
        self.cell_rects: list[tuple[int, int, int, int, int]] = []
        self.per_hand = 10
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
        self.c_call = p(51, curses.COLOR_CYAN) | curses.A_BOLD
        self.c_border = self.c_call
        self.pastels = [p(c, b) | curses.A_BOLD for c, b in (
            (218, curses.COLOR_MAGENTA), (216, curses.COLOR_YELLOW), (157, curses.COLOR_GREEN),
            (117, curses.COLOR_CYAN), (183, curses.COLOR_MAGENTA), (229, curses.COLOR_YELLOW),
            (223, curses.COLOR_YELLOW), (159, curses.COLOR_CYAN), (195, curses.COLOR_WHITE),
            (151, curses.COLOR_GREEN))]
        if intro.THEME == "mono":
            self.c_title = curses.A_BOLD
        elif intro.THEME == "light":
            rich = curses.COLORS >= 256
            curses.init_pair(200, 16 if rich else curses.COLOR_BLACK, 231 if rich else curses.COLOR_WHITE)
            self.c_title = curses.color_pair(200) | curses.A_BOLD
        else:
            curses.init_pair(200, 231 if curses.COLORS >= 256 else curses.COLOR_WHITE, curses.COLOR_BLACK)
            self.c_title = curses.color_pair(200) | curses.A_BOLD
        self.c_button = curses.A_REVERSE | curses.A_BOLD

    # ---------- helpers ----------
    def reset(self, game):
        self.game = game
        self.log = []
        self.cursor = 0
        self.selected = set()
        self.overlay = None
        self.prompt = self.help = ""
        self.viewer = None
        self.rematch = False
        self.btns = []

    def say(self, text, attr=None):
        self.log.append((text, self.c_text if attr is None else attr))
        del self.log[:-200]

    def card_attr(self, card):
        if card.joker:
            return self.c_name
        return self.c_red if card.red else self.c_card

    def human(self):
        if self.viewer:
            return self.viewer
        hs = self.game.humans
        return hs[0] if len(hs) == 1 else None

    @property
    def multi(self):
        return len(self.game.humans) > 1

    def card_art(self, cards, attrs=True):
        """3 lines of segments drawing small cards side by side."""
        rows = [[], [], []]
        for i, c in enumerate(cards):
            gap = [(" ", 0)] if i else []
            rows[0] += gap + [("┌───┐", self.c_text)]
            rows[1] += gap + [("│", self.c_text), (f"{c.label:^3}", self.card_attr(c)), ("│", self.c_text)]
            rows[2] += gap + [("└───┘", self.c_text)]
        return rows

    # ---------- drawing ----------
    def render(self, extra=None):
        scr, g = self.scr, self.game
        scr.erase()
        h, w = scr.getmaxyx()
        self.btn_rects, self.cell_rects = [], []
        if h < MIN_H or w < MIN_W:
            put(scr, 0, 0, f"Terminal too small (need {MIN_W}x{MIN_H})", self.c_bad)
            return
        # title bar
        put(scr, 0, 1, "♠ ♥ ", self.c_red)
        put(scr, 0, 5, "BULLSHIT!", self.c_title)
        put(scr, 0, 14, " ♦ ♣", self.c_red)
        claim = f"Claim: {RANKS[g.rank]}"
        put(scr, 0, w - len(claim) - 2, claim, self.c_good)
        extras = []
        if g.decks > 1:
            extras.append(f"{g.decks} decks")
        if g.jokers:
            extras.append(f"{g.jokers} jokers")
        if g.five_nines:
            extras.append("5-9s")
        if extras:
            t = ", ".join(extras) + "  │  "
            put(scr, 0, w - len(claim) - 2 - len(t), t, self.c_info)
        put(scr, 1, 0, "─" * w, self.c_dim)

        # --- layout decisions ---
        me = self.human()
        n = len(me.hand) if me else 0
        pile_h, bottom, log_min = 3, 2, 3

        def grid(col_w):
            cols = max(1, (w - 2) // col_w)
            return cols, -(-len(g.players) // cols)

        opp_w, bar = OPP_COL_W, True
        cols, rows = grid(opp_w)
        per_art = max(1, (w - 2) // PITCH)
        per_c = max(1, (w - 2) // CELL)
        art_h = 1 + -(-n // per_art) * ART_ROW_H if n else 0
        comp_h = 1 + -(-n // per_c) if n else 0
        top = lambda r: 2 + r + 1 + pile_h
        mode = "art"
        if me and top(rows) + bottom + art_h + log_min > h:
            mode = "compact"
        if me and top(rows) + bottom + comp_h + log_min > h:
            opp_w, bar = OPP_NARROW_W, False
            cols, rows = grid(opp_w)
        hand_h = (art_h if mode == "art" else comp_h) if me else 0
        self.per_hand = per_art if mode == "art" else per_c

        # --- players ---
        for i, p in enumerate(g.players):
            r, c = divmod(i, cols)
            y, x = 2 + r, 1 + c * opp_w
            cur = p is g.current
            name = (p.name + (" (you)" if p.human and p.name.lower() != "you" and not self.multi else ""))[:13]
            attr = (self.c_name | curses.A_REVERSE) if cur else (self.c_good if p.human else self.c_info)
            put(scr, y, x, ("▶" if cur else " ") + f"{name:<13}", attr)
            put(scr, y, x + 15, f"{len(p.hand):>2}", self.c_card)
            if bar:
                put(scr, y, x + 18, "▮" * min(len(p.hand), 8) + ("+" if len(p.hand) > 8 else ""), self.c_dim)

        # --- pile ---
        y = 2 + rows
        put(scr, y, 0, "─" * w, self.c_dim)
        npile = len(g.pile)
        if npile:
            layers = 1 + (npile > 4) + (npile > 10)
            for L in reversed(range(layers)):
                put(scr, y + 1, 1 + L, "┌───┐", self.c_text)
                put(scr, y + 2, 1 + L, "│", self.c_text)
                put(scr, y + 2, 2 + L, "▒▒▒", self.c_hot)
                put(scr, y + 2, 5 + L, "│", self.c_text)
                put(scr, y + 3, 1 + L, "└───┘", self.c_text)
        else:
            put(scr, y + 1, 1, "┌╌╌╌┐", self.c_dim)
            put(scr, y + 2, 1, "╎   ╎", self.c_dim)
            put(scr, y + 3, 1, "└╌╌╌┘", self.c_dim)
        tx = 10
        put(scr, y + 1, tx, f"PILE: {npile} card{'s' if npile != 1 else ''}", self.c_card)
        lp = g.last_play
        if lp and npile:
            put(scr, y + 2, tx, f"last: {lp.player.name} claimed {lp.claim}", self.c_text)
        put(scr, y + 3, tx, f"play #{len(g.history) + 1}", self.c_dim)

        # --- log ---
        log_top = y + 1 + pile_h
        y_hand = h - bottom - hand_h
        log_bot = y_hand if me else h - bottom
        room = log_bot - log_top
        if room > 0:
            for i, (t, a) in enumerate(self.log[-room:]):
                put(scr, log_top + i, 1, t[: w - 2], a)

        # --- hand ---
        if me:
            put(scr, y_hand, 0, "─" * w, self.c_dim)
            for i, card in enumerate(me.hand):
                sel = i in self.selected
                cur = i == self.cursor and self.prompt_mode == "play"
                at = self.card_attr(card) | (curses.A_REVERSE if sel else 0)
                lab = card.label
                if mode == "art":
                    r, c = divmod(i, per_art)
                    base = y_hand + 1 + r * ART_ROW_H
                    y0 = base + (0 if sel else 1)
                    x0 = 1 + c * PITCH
                    bd = self.c_name if cur else (self.c_good if sel else self.c_dim)
                    put(scr, y0, x0, "┌───┐", bd)
                    put(scr, y0 + 1, x0, "│", bd)
                    put(scr, y0 + 1, x0 + 1, f"{lab:^3}", at)
                    put(scr, y0 + 1, x0 + 4, "│", bd)
                    put(scr, y0 + 2, x0, "└───┘", bd)
                    self.cell_rects.append((base, base + 3, x0, x0 + 4, i))
                else:
                    r, c = divmod(i, per_c)
                    x0 = 1 + c * CELL
                    txt = f"[{lab:^3}]" if cur else f" {lab:^3} "
                    put(scr, y_hand + 1 + r, x0, txt, at)
                    self.cell_rects.append((y_hand + 1 + r, y_hand + 1 + r, x0, x0 + 4, i))

        # --- prompt / buttons / help ---
        bx = w - 1
        for label, name in reversed(self.btns):
            t = f" {label} "
            bx -= len(t) + 1
            put(scr, h - 2, bx, t, self.c_button)
            self.btn_rects.append((h - 2, bx, bx + len(t) - 1, name))
        pw = (bx if self.btns else w) - 2
        put(scr, h - 2, 1, self.prompt[:pw], self.c_name)
        put(scr, h - 1, 1, self.help[: w - 2], self.c_dim)

        if extra:
            extra(scr)
        if self.overlay:
            self._draw_overlay(h, w)

    def draw(self):
        self.render()
        self.scr.refresh()

    def _draw_overlay(self, h, w):
        lines = [segs(l) for l in self.overlay]
        widths = [sum(len(t) for t, _ in l) for l in lines]
        bw = min(w - 2, max(widths) + 8)
        bh = len(lines) + 4
        y0, x0 = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
        for r in range(bh):
            put(self.scr, y0 + r, x0, " " * bw)
        put(self.scr, y0, x0, "╭" + "─" * (bw - 2) + "╮", self.c_border)
        put(self.scr, y0 + bh - 1, x0, "╰" + "─" * (bw - 2) + "╯", self.c_border)
        for r in range(1, bh - 1):
            put(self.scr, y0 + r, x0, "│", self.c_border)
            put(self.scr, y0 + r, x0 + bw - 1, "│", self.c_border)
        for i, (l, wd) in enumerate(zip(lines, widths)):
            x = x0 + (bw - wd) // 2
            for t, a in l:
                put(self.scr, y0 + 2 + i, x, t, a)
                x += len(t)

    # ---------- input ----------
    def _mouse(self):
        try:
            _, mx, my, _, state = curses.getmouse()
        except curses.error:
            return None
        if not state & curses.BUTTON1_PRESSED:
            return None
        for y, x0, x1, name in self.btn_rects:
            if my == y and x0 <= mx <= x1:
                return ("btn", name)
        for y0, y1, x0, x1, i in self.cell_rects:
            if y0 <= my <= y1 and x0 <= mx <= x1:
                return ("card", i)
        return None

    def key(self, timeout=-1):
        """Next key as an int, or ('card', i)/('btn', name) for mouse clicks; -1 on timeout."""
        while True:
            self.scr.timeout(timeout)
            k = self.scr.getch()
            if k == curses.KEY_RESIZE:
                self.draw()
                if timeout >= 0:
                    return -1
                continue
            if k == curses.KEY_MOUSE:
                hit = self._mouse()
                if hit:
                    return hit
                if timeout >= 0:
                    return -1
                continue
            return k

    def wait(self, secs, interruptible=True):
        self.draw()
        end = time.monotonic() + secs * self.speed
        try:
            while time.monotonic() < end:
                k = self.key(40)
                if k in (ord("b"), ord("B")):
                    curses.ungetch(k)  # keep an early call for the call window
                    break
                if k in (ord("m"), ord("M")):
                    self.toggle_manual()
                elif k != -1 and not isinstance(k, tuple) and interruptible:
                    break
        finally:
            self.scr.timeout(-1)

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

    def panel(self, lines):
        """Show an overlay until a key is pressed."""
        old = self.overlay
        self.overlay = lines + [("", 0), ("press any key", self.c_dim)]
        self.draw()
        curses.flushinp()
        self.key()
        self.overlay = old

    def show_history(self):
        g = self.game
        lines = [("Recent plays", self.c_name), ("", 0)]
        if not g.history:
            lines.append(("nothing yet", self.c_dim))
        for hentry in g.history[-12:]:
            head = f"#{hentry.number} {hentry.player}: {hentry.count} × {RANKS[hentry.rank]}"
            if hentry.free:
                lines.append((f"{head}  — five-9s dump", self.c_name))
            elif hentry.caller is None:
                lines.append((f"{head}  — not called", self.c_dim))
            elif hentry.lied:
                lines.append((f"{head}  — {hentry.caller} called: LIAR ({hentry.loser} +{hentry.picked_up})", self.c_good))
            else:
                lines.append((f"{head}  — {hentry.caller} called: honest ({hentry.loser} +{hentry.picked_up})", self.c_bad))
        self.panel(lines)

    def show_players(self):
        g = self.game
        pct = lambda a, b: f"{100 * a // b}%" if b else "–"
        lines = [(f"{'Player':<14}{'Style':<15}{'Cards':>6}{'Calls':>7}{'Right':>7}{'Bluffs':>9}", self.c_name), ("", 0)]
        for p in g.players:
            style = "human" if p.human else p.style
            lines.append((f"{p.name[:13]:<14}{style:<15}{len(p.hand):>6}{p.calls:>7}"
                          f"{pct(p.calls_ok, p.calls):>7}{f'{p.lies}/{p.plays}':>9}",
                          self.c_good if p.human else self.c_text))
        self.panel(lines)

    def enter_view(self, who):
        """Hot-seat: hide the board and hand the keyboard to `who`."""
        if not self.multi:
            return
        if self.viewer is not who:
            self.viewer = None
            self.overlay = [("Pass the keyboard to", self.c_dim), (who.name, self.c_name),
                            ("", 0), ("press any key when ready", self.c_dim)]
            self.prompt = self.help = ""
            self.btns = []
            self.draw()
            curses.flushinp()
            self.key()
            self.overlay = None
        self.viewer = who

    # ---------- UI interface ----------
    def on_start(self, game):
        self.game = game
        curses.curs_set(0)
        self.say(f"{len(game.players)} players, {game.decks} deck(s). Shed your cards — by any means.", self.c_info)
        self.say("Lie freely. Call BULLSHIT when you smell one.", self.c_info)
        cpus = [f"{p.name} the {p.style}" for p in game.players if p.bot]
        if cpus:
            self.say("Opposition: " + ", ".join(cpus) + ".   (press i for details)", self.c_dim)
        self.wait(0.8)

    def on_turn(self, game):
        p = game.current
        self.selected.clear()
        self.cursor = 0
        self.say(f"— {p.name}: claim {RANKS[game.rank]}s —", self.c_dim)
        self.prompt, self.help = "", ""
        if self.multi and self.viewer is not p:
            self.viewer = None
        if not p.human:
            self.prompt = f"{p.name} is thinking…"
            self.wait(0.6)
            self.prompt = ""

    def choose_play(self, game):
        me = game.current
        self.enter_view(me)
        rank = RANKS[game.rank]
        self.prompt_mode = "play"
        self.btns = [("PLAY", "play")]
        self.help = ("←→↑↓ move  SPACE/click select  r all " + rank + "s  ENTER play  "
                     "H history  i players  m manual  q quit")
        try:
            while True:
                mx = game.max_play
                few = len(me.hand) < 5
                self.prompt = (f"FREE 9s! Play any of your {len(me.hand)} card(s) — uncallable "
                               f"[{len(self.selected)} selected]" if game.free_turn and few else
                               f"FREE 9s! Play exactly 5 of ANY cards (uncallable), or 1-{MAX_PLAY} as normal "
                               f"[{len(self.selected)} selected]" if game.free_turn else
                               f"Your turn! Claim your {len(self.selected)} selected card(s) as {rank}s (max {MAX_PLAY})")
                self.draw()
                k = self.key()
                n, per = len(me.hand), self.per_hand
                if isinstance(k, tuple):
                    if k[0] == "card":
                        self.cursor = k[1]
                        self.toggle(k[1], mx)
                        continue
                    k = 10  # PLAY button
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
                    self.toggle(self.cursor, mx)
                elif k in (ord("r"), ord("R")):
                    want = [i for i, c in enumerate(me.hand) if c.rank == game.rank or c.joker]
                    self.selected = set(want[:mx])
                elif k in (ord("c"), 27):
                    self.selected.clear()
                elif k in (10, 13, curses.KEY_ENTER):
                    if self.selected:
                        return [me.hand[i] for i in sorted(self.selected)]
                elif k in (ord("H"),):
                    self.show_history()
                elif k in (ord("i"), ord("I")):
                    self.show_players()
                elif k in (ord("m"), ord("M")):
                    self.toggle_manual()
                elif k in (ord("q"), ord("Q")):
                    self.confirm_quit()
        finally:
            self.prompt_mode = ""
            self.btns = []
            self.selected.clear()

    def toggle(self, i, mx):
        if i in self.selected:
            self.selected.discard(i)
        elif len(self.selected) < mx:
            self.selected.add(i)

    def on_play(self, game, play):
        p = play.player
        self.say(f"{p.name} {vb(p, 'play')} {play.claim}  ({len(p.hand)} left)", self.c_text)
        self.prompt = f"{p.name} {vb(p, 'slap')} down {play.claim}…"
        self.help = ""
        self.wait(0.7)

    def ask_call(self, game, play, who):
        self.enter_view(who)
        held = sum(1 for c in who.hand if c.rank == play.rank or c.joker)
        base = f"{play.player.name} claims {play.claim}. You hold {held} {RANKS[play.rank]}(s). "
        if self.multi:
            base = f"{who.name}: " + base
        end = time.monotonic() + self.call_time
        self.btns = [("BULLSHIT!", "bs"), ("PASS", "pass")]
        try:
            while True:
                if self.manual or self.multi:
                    self.prompt = base + "Call it?"
                    self.help = "b = BULLSHIT!   ENTER = pass   H history   i players   m timed mode   q quit"
                    timeout = -1
                else:
                    left = max(0.0, end - time.monotonic())
                    if left <= 0:
                        return False
                    n = int(left / self.call_time * 16 + 0.99)
                    self.prompt = base + "[" + "▓" * n + "░" * (16 - n) + "] press b!"
                    self.help = "b = BULLSHIT!   ENTER = pass now   H history   m manual stepping   q quit"
                    timeout = 30
                self.draw()
                k = self.key(timeout)
                if k == -1:
                    continue
                if isinstance(k, tuple):
                    return k[1] == "bs"
                if k in (ord("b"), ord("B"), ord("y"), ord("Y")):
                    return True
                if k in (10, 13, ord(" "), ord("n"), ord("N"), curses.KEY_ENTER):
                    return False
                if k in (ord("m"), ord("M")):
                    self.toggle_manual()
                elif k == ord("H"):
                    self.show_history()
                elif k in (ord("i"), ord("I")):
                    self.show_players()
                elif k in (ord("q"), ord("Q")):
                    self.confirm_quit()
                end = max(end, time.monotonic() + self.call_time)
        finally:
            self.help = ""
            self.btns = []
            self.scr.timeout(-1)

    def on_call(self, game, caller, play):
        self.say(f"{caller.name} {vb(caller, 'call')} BULLSHIT on {play.player.name}!", self.c_call)
        who = caller.name.upper()
        art = random.choice(self.pastels)
        if self.scr.getmaxyx()[1] >= BW + 6:
            self.overlay = [(r, art) for r in BANNER] + [("", 0), (f"called by {who}", self.c_name)]
        else:
            self.overlay = [("BULLSHIT!", art), (f"called by {who}", self.c_name)]
        self.prompt = ""
        self.wait(1.1)

    def on_free(self, game, play):
        p = play.player
        n = len(play.cards)
        self.say(f"{p.name} {vb(p, 'dump')} {n} card{'s' if n != 1 else ''} — five-9s rule, no calls!  ({len(p.hand)} left)", self.c_name)
        self.overlay = [("FIVE 9s RULE", self.c_name), (f"{p.name} {vb(p, 'dump')} {n} card{'s' if n != 1 else ''}", self.c_text),
                        ("nobody may call bullshit", self.c_dim)]
        self.prompt = ""
        self.wait(1.4)
        self.overlay = None

    def on_pass(self, game, play):
        self.wait(0.25)

    def on_result(self, game, r):
        reveal = "  ".join(c.label for c in r.play.cards)
        if r.lied:
            verdict = f"LIAR! {r.accused.name} {vb(r.accused, 'take')} the pile ({r.picked_up})"
            self.say(f"Revealed {reveal} — liar! {r.accused.name} {vb(r.accused, 'pick')} up {r.picked_up}.", self.c_good)
            va = self.c_good
        else:
            verdict = f"HONEST! {r.caller.name} {vb(r.caller, 'take')} the pile ({r.picked_up})"
            self.say(f"Revealed {reveal} — honest! {r.caller.name} {vb(r.caller, 'pick')} up {r.picked_up}.", self.c_bad)
            va = self.c_bad
        self.overlay = ([(f"{r.play.player.name} claimed {r.play.claim}:", self.c_text), ("", 0)]
                        + self.card_art(r.play.cards) + [("", 0), (verdict, va)])
        self.wait(2.2)
        self.overlay = None

    def confetti(self, secs):
        h, w = self.scr.getmaxyx()
        parts = []
        end = time.monotonic() + secs

        def paint(scr):
            for p in parts:
                put(scr, int(p["y"]), int(p["x"]), p["ch"], p["col"])

        while time.monotonic() < end:
            for _ in range(max(1, w // 40)):
                parts.append({"x": random.uniform(0, w - 1), "y": -1.0, "v": random.uniform(0.2, 0.7),
                              "dx": random.uniform(-0.25, 0.25), "ch": random.choice("▪●■♦♥♠♣*✦♡"),
                              "col": random.choice(self.pastels)})
            for p in parts:
                p["y"] += p["v"]
                p["x"] += p["dx"]
            parts[:] = [p for p in parts if p["y"] < h]
            self.render(paint)
            self.scr.refresh()
            if self.key(33) != -1:
                break

    def on_winner(self, game, winner):
        you = winner.human
        self.say(f"★ {winner.name} {vb(winner, 'win')}! ★", self.c_good)
        title = "YOU WIN!" if winner.name.lower() == "you" else f"{winner.name} WINS!"
        self.overlay = [("★ ★ ★", self.c_name), (title, self.c_good),
                        ("" if you else "better luck next time", self.c_dim), ("", 0),
                        ("press any key", self.c_dim)]
        self.prompt = self.help = ""
        self.btns = []
        self.viewer = None
        curses.flushinp()
        if you:
            self.confetti(4.0)
        self.overlay[-1] = ("Play again? (y/n)", self.c_name)
        self.draw()
        curses.flushinp()
        while True:
            k = self.key()
            if k in (ord("y"), ord("Y"), 10, 13):
                self.rematch = True
                return
            if k in (ord("n"), ord("N"), ord("q"), ord("Q"), 27):
                self.rematch = False
                return


def play_tui(make_game, speed=1.0, intro_on=True, manual=False, call_time=2.0, mouse=True, observers=()):
    """Run games (rematches included) in curses. `make_game` builds a fresh Game."""
    def main(scr):
        curses.start_color()
        try:
            curses.use_default_colors()
        except curses.error:
            pass
        pal = Palette()
        if mouse:
            curses.mousemask(curses.BUTTON1_PRESSED)
            curses.mouseinterval(0)
        if intro_on:
            run_intro(scr, pal)
        scr.keypad(True)
        scr.timeout(-1)
        ui = TUI(scr, pal, speed, manual, call_time)
        while True:
            game = make_game()
            ui.reset(game)
            winner = run(game, ui, observers)
            if not ui.rematch:
                return winner

    return curses.wrapper(main)
