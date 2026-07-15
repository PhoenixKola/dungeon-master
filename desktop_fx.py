"""Desktop game-feel effects (Tkinter) — ceremonies and banners.

Full-window moments built from borderless alpha Toplevels positioned over the
game window: combat intro ribbons, the victory screen (fallen foes' portraits,
spoils, XP bar filling), level-up splashes with gains, and full-screen endings.
Every overlay cleans itself up; everything degrades if Pillow/art is missing.
"""

import math
import random
import tkinter as tk

from engine import assets as game_assets

try:
    from PIL import Image, ImageTk
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False

COLORS = {
    "bg": "#0a0c14",
    "panel": "#161a26",
    "panel_2": "#1f2433",
    "border": "#323a52",
    "border_soft": "#262c3e",
    "text": "#e8eaf2",
    "muted": "#8b93a7",
    "gold": "#f4c95d",
    "good": "#7bd88f",
    "danger": "#ff6b6b",
    "xp": "#b794ff",
    "accent": "#8ab4ff",
}

UI_FONT = "Segoe UI"


def _mix(a, b, t):
    """Blend two #rrggbb colours; t=0 gives a, t=1 gives b."""
    t = max(0.0, min(1.0, t))
    ar, ag, ab = int(a[1:3], 16), int(a[3:5], 16), int(a[5:7], 16)
    br, bg_, bb = int(b[1:3], 16), int(b[3:5], 16), int(b[5:7], 16)
    return "#%02x%02x%02x" % (int(ar + (br - ar) * t),
                              int(ag + (bg_ - ag) * t),
                              int(ab + (bb - ab) * t))


def _overlay_base(root, alpha=0.94, click_dismiss=True):
    """Borderless dark Toplevel covering the game window."""
    top = tk.Toplevel(root)
    top.overrideredirect(True)
    top.configure(bg=COLORS["bg"])
    x, y = root.winfo_rootx(), root.winfo_rooty()
    w, h = root.winfo_width(), root.winfo_height()
    top.geometry(f"{w}x{h}+{x}+{y}")
    top.attributes("-alpha", 0.0)
    top.transient(root)
    top.attributes("-topmost", True)
    top.lift()

    state = {"closed": False, "on_done": None}

    def fade(val, target, step, then=None):
        if state["closed"] and then is None:
            return
        val += step
        done = (step > 0 and val >= target) or (step < 0 and val <= target)
        val = target if done else val
        try:
            top.attributes("-alpha", val)
        except tk.TclError:
            return
        if done:
            if then:
                then()
        else:
            top.after(24, lambda: fade(val, target, step, then))

    def close(_e=None):
        if state["closed"]:
            return
        state["closed"] = True

        def destroy():
            try:
                top.destroy()
            except tk.TclError:
                pass
            if state["on_done"]:
                state["on_done"]()
        fade(alpha, 0.0, -0.12, destroy)

    fade(0.0, alpha, 0.10)
    if click_dismiss:
        top.bind("<Button-1>", close)
        top.bind("<Return>", close)
        top.bind("<space>", close)
        top.focus_set()
    return top, close, state


def _burst(canvas, cx, cy, color, n=30):
    """Radial particle burst on a canvas."""
    parts = []
    for _ in range(n):
        ang = random.uniform(0, 2 * math.pi)
        speed = random.uniform(60, 190)
        r = random.choice([2, 2, 3, 4])
        dot = canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                                 fill=color, outline="")
        parts.append([dot, math.cos(ang) * speed, math.sin(ang) * speed])

    def step(t):
        if not canvas.winfo_exists():
            return
        if t > 0.9:
            for dot, *_ in parts:
                canvas.delete(dot)
            return
        ease = 1 - (1 - t / 0.9) ** 2
        for dot, vx, vy in parts:
            canvas.coords(dot,
                          cx + vx * ease - 2, cy + vy * ease + 40 * ease * ease - 2,
                          cx + vx * ease + 2, cy + vy * ease + 40 * ease * ease + 2)
        canvas.after(30, lambda: step(t + 0.03))
    step(0.0)


def combat_banner(root, text):
    """Transient ribbon across the middle: 'A Wolf attacks!'"""
    top = tk.Toplevel(root)
    top.overrideredirect(True)
    top.configure(bg="#2a1216")
    w = root.winfo_width()
    x = root.winfo_rootx()
    y = root.winfo_rooty() + int(root.winfo_height() * 0.32)
    top.geometry(f"{w}x54+{x}+{y}")
    top.attributes("-alpha", 0.0)
    top.attributes("-topmost", True)
    top.lift()
    tk.Frame(top, bg=COLORS["danger"], height=2).pack(side="top", fill="x")
    tk.Label(top, text=text, bg="#2a1216", fg=COLORS["text"],
             font=(UI_FONT, 14, "bold")).pack(expand=True)
    tk.Frame(top, bg=COLORS["danger"], height=2).pack(side="bottom", fill="x")

    def fade(val, target, step, then=None):
        val += step
        done = (step > 0 and val >= target) or (step < 0 and val <= target)
        val = target if done else val
        try:
            top.attributes("-alpha", val)
        except tk.TclError:
            return
        if done:
            if then:
                then()
        else:
            top.after(24, lambda: fade(val, target, step, then))

    def dismiss():
        fade(0.92, 0.0, -0.10, lambda: top.winfo_exists() and top.destroy())
    fade(0.0, 0.92, 0.12)
    top.after(1400, dismiss)


def _portrait_photo(monster_id, size=64):
    if not _HAS_PIL:
        return None
    path = game_assets.resolve("portrait", monster_id)
    if not path:
        return None
    try:
        img = Image.open(path).convert("RGB").resize((size, size), Image.LANCZOS)
        return ImageTk.PhotoImage(img)
    except Exception:
        return None


def victory(root, rewards, defeated=None, xp_state=None, flawless=False,
            boss_name=None, on_done=None):
    """The end-of-fight moment: fallen foes, spoils, XP filling."""
    top, close, state = _overlay_base(root)
    state["on_done"] = on_done
    top._photos = []  # keep references

    # particle canvas must be created BEFORE the content frame so the frame
    # naturally stacks above it (Canvas.lower() is tag_lower, not stacking!)
    cv = tk.Canvas(top, width=root.winfo_width(), height=root.winfo_height(),
                   bg=COLORS["bg"], highlightthickness=0)
    cv.place(x=0, y=0)
    cv.bind("<Button-1>", close)

    inner = tk.Frame(top, bg=COLORS["bg"])
    inner.place(relx=0.5, rely=0.44, anchor="center")

    title_text = f"{boss_name.upper()} HAS FALLEN" if boss_name else "VICTORY"
    tk.Label(inner, text=title_text, bg=COLORS["bg"],
             fg=COLORS["gold"] if boss_name else COLORS["good"],
             font=(UI_FONT, 30 if boss_name else 34, "bold")).pack(pady=(0, 2))
    if flawless:
        tk.Label(inner, text="—  F L A W L E S S  —", bg=COLORS["bg"],
                 fg=COLORS["gold"], font=(UI_FONT, 11, "bold")).pack(pady=(0, 6))

    row = tk.Frame(inner, bg=COLORS["bg"])
    row.pack(pady=6)
    for mid, _name in (defeated or [])[:5]:
        photo = _portrait_photo(mid)
        if photo:
            top._photos.append(photo)
            tk.Label(row, image=photo, bg=COLORS["bg"], bd=0).pack(
                side="left", padx=6)

    if rewards.get("xp"):
        tk.Label(inner, text=f"+{rewards['xp']} XP", bg=COLORS["bg"],
                 fg=COLORS["xp"], font=(UI_FONT, 14, "bold")).pack(pady=1)
    if rewards.get("gold"):
        tk.Label(inner, text=f"+{rewards['gold']} gold", bg=COLORS["bg"],
                 fg=COLORS["gold"], font=(UI_FONT, 14, "bold")).pack(pady=1)
    for entry in rewards.get("loot", []):
        name, color = entry if isinstance(entry, tuple) else (entry, COLORS["text"])
        tk.Label(inner, text=name, bg=COLORS["bg"], fg=color,
                 font=(UI_FONT, 13, "bold")).pack(pady=1)
    if not (rewards.get("xp") or rewards.get("gold") or rewards.get("loot")):
        tk.Label(inner, text="The way is clear.", bg=COLORS["bg"],
                 fg=COLORS["text"], font=(UI_FONT, 13)).pack(pady=2)

    # XP bar filling
    if xp_state:
        xp, next_xp, gained = xp_state
        end = min(1.0, xp / max(1, next_xp))
        start = max(0.0, (xp - gained) / max(1, next_xp))
        bar = tk.Canvas(inner, width=280, height=10, bg="#221a33",
                        highlightthickness=0)
        bar.pack(pady=(10, 0))
        fill = bar.create_rectangle(0, 0, 280 * start, 10,
                                    fill=COLORS["xp"], outline="")

        def grow(t):
            if not bar.winfo_exists():
                return
            p = min(1.0, t / 0.9)
            ease = 1 - (1 - p) ** 3
            bar.coords(fill, 0, 0, 280 * (start + (end - start) * ease), 10)
            if p < 1.0:
                bar.after(24, lambda: grow(t + 0.024))
        bar.after(450, lambda: grow(0.0))

    tk.Label(inner, text="click to continue", bg=COLORS["bg"],
             fg=COLORS["muted"], font=(UI_FONT, 9, "italic")).pack(pady=(12, 0))

    if boss_name:
        top.after(150, lambda: _burst(cv, root.winfo_width() // 2,
                                      int(root.winfo_height() * 0.36),
                                      COLORS["gold"], n=42))
    top.after(4200, close)
    return top


def level_up(root, level, gains=None, on_done=None):
    gains = gains or {}
    top, close, state = _overlay_base(root)
    state["on_done"] = on_done

    cv = tk.Canvas(top, width=root.winfo_width(), height=root.winfo_height(),
                   bg=COLORS["bg"], highlightthickness=0)
    cv.place(x=0, y=0)
    cv.bind("<Button-1>", close)

    inner = tk.Frame(top, bg=COLORS["bg"])
    inner.place(relx=0.5, rely=0.44, anchor="center")
    tk.Label(inner, text="LEVEL UP", bg=COLORS["bg"], fg=COLORS["muted"],
             font=(UI_FONT, 12, "bold")).pack()
    tk.Label(inner, text=str(level), bg=COLORS["bg"], fg=COLORS["gold"],
             font=(UI_FONT, 54, "bold")).pack()
    bits = []
    if gains.get("hp_gain"):
        bits.append(f"+{gains['hp_gain']} Max HP")
    if gains.get("atk_gain"):
        bits.append(f"+{gains['atk_gain']} Attack")
    if gains.get("mana_gain"):
        bits.append(f"+{gains['mana_gain']} Max Mana")
    if gains.get("def_gain"):
        bits.append(f"+{gains['def_gain']} Defense")
    if bits:
        tk.Label(inner, text="    ".join(bits), bg=COLORS["bg"],
                 fg=COLORS["good"], font=(UI_FONT, 13, "bold")).pack(pady=2)
    for msg in gains.get("spells", []):
        tk.Label(inner, text=msg, bg=COLORS["bg"], fg=COLORS["xp"],
                 font=(UI_FONT, 12, "bold")).pack()
    tk.Label(inner, text="Fully restored — click to continue", bg=COLORS["bg"],
             fg=COLORS["muted"], font=(UI_FONT, 9, "italic")).pack(pady=(10, 0))

    top.after(150, lambda: _burst(cv, root.winfo_width() // 2,
                                  int(root.winfo_height() * 0.40),
                                  COLORS["gold"], n=36))
    top.after(2600, close)
    return top


def transform(root, name, color, glyph, blurb="", perks="", turns=4,
              on_done=None):
    """The transformation cue: rings blow outward, the form names itself.

    Deliberately shorter than the victory ceremony -- it fires mid-fight, so it
    has to read in about a second and get out of the player's way.
    """
    top, close, state = _overlay_base(root, alpha=0.95)
    state["on_done"] = on_done

    w, h = root.winfo_width(), root.winfo_height()
    cv = tk.Canvas(top, width=w, height=h, bg=COLORS["bg"],
                   highlightthickness=0)
    cv.place(x=0, y=0)
    cv.bind("<Button-1>", close)
    cx, cy = w // 2, int(h * 0.42)

    # A soft radial bloom behind the name. Built from many concentric ovals
    # (Tk has no gradients) with small steps, so it reads as light rather than
    # as stacked shapes.
    steps = 22
    for i in range(steps):
        t = i / steps
        rx = 620 * (1 - t) + 60
        ry = rx * 0.5
        cv.create_oval(cx - rx, cy - ry, cx + rx, cy + ry,
                       fill=_mix(COLORS["bg"], color, 0.015 + t * 0.10),
                       outline="")

    # Shockwave rings: staggered, thick at birth, thinning as they fly out.
    def ring(delay, hue, max_r):
        def go():
            if not cv.winfo_exists():
                return
            oid = cv.create_oval(cx, cy, cx, cy, outline=hue, width=5)

            def grow(t):
                if not cv.winfo_exists():
                    return
                if t > 1.0:
                    cv.delete(oid)
                    return
                ease = 1 - (1 - t) ** 3
                r = 30 + ease * max_r
                cv.coords(oid, cx - r, cy - r * 0.55, cx + r, cy + r * 0.55)
                cv.itemconfig(oid, width=max(1, int(5 * (1 - t) ** 0.7)),
                              outline=_mix(hue, COLORS["bg"], t * 0.85))
                cv.after(20, lambda: grow(t + 0.085))
            grow(0.0)
        top.after(delay, go)

    # The shockwave clears out before the name lands, so the rings never cut
    # across the type.
    for i, (hue, r) in enumerate(((color, 300), ("#ffffff", 230), (color, 170))):
        ring(i * 70, hue, r)
    top.after(40, lambda: _burst(cv, cx, cy, color, n=54))
    top.after(200, lambda: _burst(cv, cx, cy, "#ffffff", n=26))

    # Text goes straight onto the canvas: a Frame would paint an opaque slab
    # over the bloom and read as a black box. It lands after the shockwave, and
    # the name steps up through a few shades so it reads as arriving.
    def write():
        if not cv.winfo_exists():
            return
        cv.create_text(cx, cy - 72, text=glyph, fill=color, font=(UI_FONT, 40))
        title = cv.create_text(cx, cy - 18, text=name.upper(),
                               fill=_mix(COLORS["bg"], color, 0.3),
                               font=(UI_FONT, 30, "bold"))

        def fade(i):
            if not cv.winfo_exists() or i > 6:
                return
            cv.itemconfig(title, fill=_mix(COLORS["bg"], color, 0.3 + i * 0.12))
            cv.after(28, lambda: fade(i + 1))
        fade(0)

        y = cy + 20
        if blurb:
            cv.create_text(cx, y, text=blurb, fill=COLORS["text"],
                           font=(UI_FONT, 11, "italic"))
            y += 28
        if perks:
            cv.create_text(cx, y, text=perks, fill=COLORS["good"],
                           font=(UI_FONT, 11, "bold"))
            y += 28
        cv.create_text(cx, y, text=f"{turns} turns", fill=COLORS["muted"],
                       font=(UI_FONT, 9))
    top.after(300, write)

    top.after(2100, close)
    return top


ENDING_FLAVOR = {
    "Defeat": "Your tale ends here, in the dark.",
    "Hero Ending": "The valley remembers your name.",
    "Greed Ending": "You leave richer than you came — and lighter, somehow.",
    "Power Ending": "The relic's light is yours now. So is what comes next.",
    "Cleanse Ending": "No songs, no statues. Only quiet, and rest.",
}


def ending(root, ending_name, stats=None, on_done=None):
    """Full-screen ending: a framed card with the run laid out as a stat grid.

    `stats` is an ordered list of (label, value) pairs.
    """
    is_defeat = ending_name == "Defeat"
    color = COLORS["danger"] if is_defeat else COLORS["gold"]
    top, close, state = _overlay_base(root, alpha=0.97, click_dismiss=False)
    state["on_done"] = on_done

    # framed card, not floating text over the game
    card = tk.Frame(top, bg=COLORS["panel"], highlightthickness=1,
                    highlightbackground=color)
    card.place(relx=0.5, rely=0.5, anchor="center", width=460)

    tk.Frame(card, bg=color, height=3).pack(fill="x")
    body = tk.Frame(card, bg=COLORS["panel"], padx=36, pady=26)
    body.pack(fill="both")

    tk.Label(body, text="YOUR STORY ENDS", bg=COLORS["panel"],
             fg=COLORS["muted"], font=(UI_FONT, 8, "bold")).pack()
    tk.Label(body, text=ending_name.upper(), bg=COLORS["panel"], fg=color,
             font=(UI_FONT, 26, "bold")).pack(pady=(2, 4))
    tk.Label(body, text=ENDING_FLAVOR.get(ending_name, ""), bg=COLORS["panel"],
             fg=COLORS["text"], font=(UI_FONT, 10, "italic"),
             wraplength=380).pack(pady=(0, 16))

    tk.Frame(body, bg=COLORS["border_soft"], height=1).pack(fill="x")

    grid = tk.Frame(body, bg=COLORS["panel"])
    grid.pack(fill="x", pady=(14, 18))
    grid.grid_columnconfigure(0, weight=1)
    grid.grid_columnconfigure(1, weight=0)
    for i, (label, value) in enumerate(stats or []):
        tk.Label(grid, text=label, bg=COLORS["panel"], fg=COLORS["muted"],
                 font=(UI_FONT, 9), anchor="w").grid(row=i, column=0,
                                                     sticky="w", pady=3)
        tk.Label(grid, text=str(value), bg=COLORS["panel"], fg=COLORS["text"],
                 font=(UI_FONT, 10, "bold"), anchor="e").grid(row=i, column=1,
                                                              sticky="e", pady=3)

    btn = tk.Button(body, text="Return to Title", command=close,
                    bg=color, fg="#0a0c12", relief="flat", bd=0,
                    font=(UI_FONT, 11, "bold"), pady=9,
                    cursor="hand2", activebackground=color)
    btn.pack(fill="x")
    return top
