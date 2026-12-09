"""Animated ANSI-art intro for the curses interface."""
from __future__ import annotations

import curses
import math
import random
import time

BANNER = [
    "██████╗ ██╗   ██╗██╗     ██╗     ███████╗██╗  ██╗██╗████████╗██╗",
    "██╔══██╗██║   ██║██║     ██║     ██╔════╝██║  ██║██║╚══██╔══╝██║",
    "██████╔╝██║   ██║██║     ██║     ███████╗███████║██║   ██║   ██║",
    "██╔══██╗██║   ██║██║     ██║     ╚════██║██╔══██║██║   ██║   ╚═╝",
    "██████╔╝╚██████╔╝███████╗███████╗███████║██║  ██║██║   ██║   ██╗",
    "╚═════╝  ╚═════╝ ╚══════╝╚══════╝╚══════╝╚═╝  ╚═╝╚═╝   ╚═╝   ╚═╝",
]
BW = max(len(r) for r in BANNER)
SUBTITLE = "the card game of lies, deceit & questionable poker faces"
GLITCH = "█▓▒░#@%&$"
CARD_W, CARD_H = 7, 5
FAN = [("A", "♠"), ("A", "♥"), ("A", "♦"), ("A", "♣"), ("2", "♣")]
FPS = 30


THEME = "default"  # default | light | mono  (set by the CLI before curses starts)

# readable stand-ins on light backgrounds for the bright-on-dark colours we use
LIGHT_REMAP = {
    231: 16, 255: 233, 252: 238, 250: 240, 249: 241, 245: 243, 244: 243, 243: 240, 238: 250,
    235: 252, 229: 94, 226: 136, 220: 136, 214: 130, 208: 166, 190: 64, 154: 28, 118: 28,
    82: 28, 81: 31, 51: 30, 159: 31, 195: 240, 117: 31, 157: 28, 151: 28, 223: 94, 218: 127,
    216: 130, 183: 97, 203: 160, 201: 127,
}


def set_theme(name: str) -> None:
    global THEME
    THEME = name


class Palette:
    """Lazy curses colour-pair allocator with 256-colour and 8-colour modes."""

    def __init__(self):
        self.pairs = {}
        self.rich = curses.COLORS >= 256

    def __call__(self, rich_color: int, basic: int = curses.COLOR_WHITE) -> int:
        if THEME == "mono":
            return 0
        if THEME == "light":
            rich_color = LIGHT_REMAP.get(rich_color, rich_color)
            if basic == curses.COLOR_WHITE:
                basic = curses.COLOR_BLACK
        fg = rich_color if self.rich else basic
        if fg not in self.pairs:
            curses.init_pair(len(self.pairs) + 1, fg, -1)
            self.pairs[fg] = len(self.pairs) + 1
        return curses.color_pair(self.pairs[fg])


def put(scr, y, x, s, attr=0):
    h, w = scr.getmaxyx()
    if y < 0 or y >= h or x >= w:
        return
    if x < 0:
        s, x = s[-x:], 0
    s = s[: w - x - (1 if y == h - 1 else 0)]
    if s:
        try:
            scr.addstr(y, x, s, attr)
        except curses.error:
            pass


def ease_out(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def card_sprite(rank, suit, face_up=True):
    if not face_up:
        return ["┌─────┐", "│░░░░░│", "│░ ? ░│", "│░░░░░│", "└─────┘"]
    r = rank.ljust(2)
    return ["┌─────┐", f"│{r}   │", f"│  {suit}  │", f"│   {rank.rjust(2)}│", "└─────┘"]


def run_intro(scr, pal: Palette | None = None) -> None:
    pal = pal or Palette()
    rng = random.Random()
    curses.curs_set(0)
    scr.nodelay(True)
    scr.timeout(0)

    pastel = [pal(c, b) for c, b in ((218, curses.COLOR_MAGENTA), (216, curses.COLOR_YELLOW),
                                     (157, curses.COLOR_GREEN), (117, curses.COLOR_CYAN),
                                     (183, curses.COLOR_MAGENTA), (229, curses.COLOR_YELLOW))]
    grad = [pal(c, curses.COLOR_YELLOW if i < 3 else curses.COLOR_GREEN)
            for i, c in enumerate((208, 214, 220, 190, 154, 118))]
    white = pal(231) | curses.A_BOLD
    dim = pal(244) | curses.A_DIM
    glitch_cols = [pal(c, curses.COLOR_YELLOW) for c in (208, 226, 118, 231)]

    h, w = scr.getmaxyx()
    big = w >= BW + 2 and h >= 14
    show_fan = big and h >= 24

    content_h = 6 + 1 + (CARD_H + 1 if show_fan else 0) + 2
    top = max(0, (h - content_h) // 2) if big else h // 2
    left = (w - BW) // 2
    fan_gap = 2
    fan_total = len(FAN) * CARD_W + (len(FAN) - 1) * fan_gap
    fan_left = (w - fan_total) // 2
    fan_top = top + 7
    sub_row = top + 7 + (CARD_H + 1 if show_fan else 0)

    drops = []

    def new_bubble(x, y):
        return {"x": x, "y": y, "v": rng.uniform(0.05, 0.22), "t": rng.uniform(0, 6.3),
                "sway": rng.uniform(0.5, 2.0), "col": rng.choice(pastel),
                "ch": rng.choice("♠♥♦♣♥♦✦·*✧♡")}
    T_REVEAL, T_CARDS = 25, 100
    REVEAL_FRAMES = 60
    frame = 0
    start = time.monotonic()
    ready_at = None

    while True:
        if scr.getch() != -1:
            if frame > 8:
                break
        # --- drifting pastel suits & sparkles ---
        if frame == 0:  # pre-populate so the sky isn't empty
            for _ in range(w * h // 70):
                drops.append(new_bubble(rng.uniform(0, w - 1), rng.uniform(0, h)))
        if rng.random() < w / 300:
            drops.append(new_bubble(rng.uniform(0, w - 1), h + 1))
        scr.erase()
        for d in drops:
            d["y"] -= d["v"]
            d["t"] += 0.08
            x = int(d["x"] + math.sin(d["t"]) * d["sway"])
            twinkle = curses.A_BOLD if math.sin(d["t"] * 2.5 + d["x"]) > 0.3 else curses.A_DIM
            put(scr, int(d["y"]), x, d["ch"], d["col"] | twinkle)
        drops = [d for d in drops if d["y"] > -1]

        # --- banner reveal ---
        prog = (frame - T_REVEAL) / REVEAL_FRAMES
        if not big:
            if prog > 0:
                put(scr, h // 2, max(0, (w - 17) // 2), "B U L L S H I T !", grad[0] | curses.A_BOLD)
                put(scr, h // 2 + 1, max(0, (w - 12) // 2), "press any key", dim)
        elif prog > 0:
            front = int(min(prog, 1.0) * (BW + 12))
            # clear the sparkles behind the revealed portion
            blank_w = min(front, BW)
            for r in range(-1, 8 + (CARD_H + 2 if show_fan else 0) + 2):
                if top + r - 0 >= 0:
                    put(scr, top + r, left, " " * blank_w)
            shimmer = ((frame - T_REVEAL - REVEAL_FRAMES) * 1.6) % (BW + 40) - 10
            for r, row in enumerate(BANNER):
                for cx, ch in enumerate(row):
                    if ch == " " or cx >= front:
                        continue
                    if cx > front - 10 and prog < 1.0:
                        put(scr, top + r, left + cx, rng.choice(GLITCH), rng.choice(glitch_cols) | curses.A_BOLD)
                    else:
                        attr = grad[r] | curses.A_BOLD
                        if prog >= 1.0 and abs(cx + r * 2 - shimmer) < 3:
                            attr = white
                        put(scr, top + r, left + cx, ch, attr)

        # --- flying card fan ---
        if show_fan and frame >= T_CARDS:
            for i, (rank, suit) in enumerate(FAN):
                s = (frame - T_CARDS - i * 8) / 22
                if s <= 0:
                    continue
                final_x = fan_left + i * (CARD_W + fan_gap)
                x = int(final_x + (w - final_x) * (1 - ease_out(s)))
                face_up = s >= (1.6 if i == len(FAN) - 1 else 1.0)
                sprite = card_sprite(rank, suit, face_up)
                if face_up:
                    attr = (pal(196, curses.COLOR_RED) if suit in "♥♦" else pal(255)) | curses.A_BOLD
                else:
                    attr = pal(244)
                for ry, line in enumerate(sprite):
                    put(scr, fan_top + ry, x, line, attr)

        # --- subtitle / prompt ---
        last_card_done = T_CARDS + (len(FAN) - 1) * 8 + 22 + 14
        t_sub = (T_CARDS + 10) if show_fan else (T_REVEAL + REVEAL_FRAMES)
        if big and frame > t_sub:
            n = min(len(SUBTITLE), (frame - t_sub) * 2)
            put(scr, sub_row, (w - len(SUBTITLE)) // 2, SUBTITLE[:n], pal(250))
        if big and frame > (last_card_done if show_fan else t_sub + len(SUBTITLE) // 2 + 6):
            if ready_at is None:
                ready_at = frame
            if show_fan:
                put(scr, fan_top + CARD_H, (w - 20) // 2, "four aces. trust me.", pal(214))
            if (frame // 15) % 2 == 0:
                msg = "[ press any key ]"
                put(scr, sub_row + 2, (w - len(msg)) // 2, msg, white)

        scr.refresh()
        frame += 1
        # steady frame pacing
        target = start + frame / FPS
        delay = target - time.monotonic()
        if delay > 0:
            curses.napms(int(delay * 1000))
        elif delay < -0.5:
            start = time.monotonic() - frame / FPS
        if big and ready_at is not None and frame - ready_at > FPS * 60:
            break
    curses.flushinp()
