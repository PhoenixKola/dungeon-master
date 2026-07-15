"""Dungeon Master Agent - desktop UI (Tkinter).

A polished, animated front-end for the text RPG engine: an animated title
screen, a typewriter adventure log, smooth stat bars, hover tooltips,
contextual hints, combat-aware panels, and toast notifications.
"""

import math
import random
import sys
import tkinter as tk
from collections import deque
from tkinter import messagebox, ttk


def enable_dark_titlebar(root):
    """Ask DWM for a dark titlebar on Windows 10/11; silent no-op elsewhere."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (19 on older builds)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(ctypes.c_int(1)), 4)
    except Exception:
        pass

from engine import assets as game_assets
from engine import events as ev
from engine.audio import AudioEngine, pick_track
from engine.game import CLASS_DATA, SPELLS, Game
from engine.saves import ACHIEVEMENT_DEFS
import desktop_fx as dfx

try:
    from PIL import Image, ImageTk
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False


# --------------------------------------------------------------------------- #
#  Theme
# --------------------------------------------------------------------------- #
COLORS = {
    "bg": "#0d0f17",
    "panel": "#161a26",
    "panel_2": "#1f2433",
    "panel_3": "#2a3145",
    "border": "#323a52",
    "border_soft": "#262c3e",
    "text": "#e8eaf2",
    "muted": "#8b93a7",
    "accent": "#8ab4ff",       # moonlight blue
    "accent_2": "#6ee7b7",     # mint
    "gold": "#f4c95d",
    "danger": "#ff6b6b",
    "hp": "#ff5c7a",
    "mana": "#6aa6ff",
    "xp": "#b794ff",
    "good": "#7bd88f",
    "warning": "#ffd166",
    "log_bg": "#0a0c12",
    "header_bg": "#12141d",
    "hint_bg": "#1a2030",
}

RARITY_COLORS = {
    "common": "#aeb6c8",
    "uncommon": "#6ee7b7",
    "rare": "#8ab4ff",
    "relic": "#f0a8ff",
    "legendary": "#f4c95d",
}

# Spell -> (button label, needs a single target)
SPELL_UI = {
    "firebolt": ("Firebolt", True),
    "ignite": ("Ignite", True),
    "frost_shard": ("Frost Shard", True),
    "life_drain": ("Life Drain", True),
    "chain_lightning": ("Chain Lightning", False),
    "heal": ("Heal", False),
    "arcane_barrier": ("Arcane Barrier", False),
}

CLASS_FLAVOR = {
    "warrior": "Stand at the front. Soak the blows. Outlast everything.",
    "rogue": "Strike first, strike hard, take the best of the loot.",
    "mage": "Fragile, but bend fire, frost and lightning to your will.",
}

UI_FONT = "Segoe UI"
LOG_FONT = "Consolas"
TITLE_FONT = "Georgia"


# --------------------------------------------------------------------------- #
#  Small color helpers
# --------------------------------------------------------------------------- #
def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c))) for c in rgb)


def _mix(c1, c2, t):
    """Blend two hex colors. t=0 -> c1, t=1 -> c2."""
    a, b = _hex_to_rgb(c1), _hex_to_rgb(c2)
    return _rgb_to_hex([a[i] + (b[i] - a[i]) * t for i in range(3)])


# --------------------------------------------------------------------------- #
#  Tooltip
# --------------------------------------------------------------------------- #
class Tooltip:
    """Lightweight hover tooltip for any widget."""

    def __init__(self, widget, text, delay=450):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.tip = None
        self._after = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def update(self, text):
        self.text = text

    def _schedule(self, _=None):
        self._cancel()
        if self.text:
            self._after = self.widget.after(self.delay, self._show)

    def _cancel(self):
        if self._after:
            try:
                self.widget.after_cancel(self._after)
            except Exception:
                pass
            self._after = None

    def _show(self):
        if self.tip or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 14
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
            x = min(x, self.widget.winfo_screenwidth() - 320)
        except Exception:
            return
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        frame = tk.Frame(self.tip, bg=COLORS["border"], padx=1, pady=1)
        frame.pack()
        tk.Label(frame, text=self.text, bg=COLORS["panel_3"], fg=COLORS["text"],
                 font=(UI_FONT, 9), justify="left", wraplength=280,
                 padx=8, pady=5).pack()

    def _hide(self, _=None):
        self._cancel()
        if self.tip:
            self.tip.destroy()
            self.tip = None


# --------------------------------------------------------------------------- #
#  Rounded button (canvas-drawn -- Tk buttons cannot have rounded corners)
# --------------------------------------------------------------------------- #
class RoundedButton(tk.Canvas):
    """Drop-in for the old tk.Button factory: rounded fill, hover/press
    states, and a .config/.configure shim for text/state/bg updates."""

    RADIUS = 8
    PAD_X, PAD_Y = 14, 8

    def __init__(self, parent, text="", command=None, bg=None, fg=None,
                 width=None, state="normal", font_size=9):
        self._btn_bg = bg or COLORS["panel_3"]
        self._btn_fg = fg or COLORS["text"]
        self._btn_state = state
        self._command = command
        self._btn_text = text
        self._font = (UI_FONT, font_size, "bold")
        try:
            import tkinter.font as tkfont
            f = tkfont.Font(family=UI_FONT, size=font_size, weight="bold")
            tw = f.measure(text)
            th = f.metrics("linespace")
        except Exception:
            tw, th = len(text) * 8, 16
        min_w = max(tw + self.PAD_X * 2, (width or 0) * 8)
        super().__init__(parent, width=min_w, height=th + self.PAD_Y * 2,
                         bg=parent.cget("bg"), highlightthickness=0, bd=0,
                         cursor="hand2")
        self._base_bg = self._btn_bg
        self._hovered = False
        self._pressed = False
        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")
        self._redraw()

    # ---- drawing
    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _current_fill(self):
        if self._btn_state == "disabled":
            return _mix(self._btn_bg, COLORS["panel"], 0.65)
        if self._pressed:
            return _mix(self._btn_bg, "#000000", 0.18)
        if self._hovered:
            return _mix(self._btn_bg, "#ffffff", 0.12)
        return self._btn_bg

    def _redraw(self):
        self.delete("all")
        w = max(self.winfo_width(), 6)
        h = max(self.winfo_height(), 6)
        fg = self._btn_fg if self._btn_state != "disabled" else COLORS["muted"]
        self._round_rect(1, 1, w - 2, h - 2, self.RADIUS, fill=self._current_fill())
        self.create_text(w // 2, h // 2, text=self._btn_text, fill=fg, font=self._font)

    # ---- interaction
    def _on_enter(self, _e):
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e):
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e):
        if self._btn_state == "normal":
            self._pressed = True
            self._redraw()

    def _on_release(self, e):
        was = self._pressed
        self._pressed = False
        self._redraw()
        inside = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        if was and inside and self._btn_state == "normal" and self._command:
            self._command()

    # ---- tk.Button API shim
    def configure(self, cnf=None, **kw):
        handled = {}
        for key in ("text", "state", "bg", "fg", "command"):
            if key in kw:
                handled[key] = kw.pop(key)
        if "text" in handled:
            self._btn_text = handled["text"]
        if "state" in handled:
            self._btn_state = str(handled["state"])
        if "bg" in handled:
            self._btn_bg = handled["bg"]
            self._base_bg = handled["bg"]
        if "fg" in handled:
            self._btn_fg = handled["fg"]
        if "command" in handled:
            self._command = handled["command"]
        if kw or cnf:
            super().configure(cnf, **kw)
        if handled:
            self._redraw()

    config = configure

    def __getitem__(self, key):
        if key == "state":
            return self._btn_state
        if key == "text":
            return self._btn_text
        return super().__getitem__(key)


# --------------------------------------------------------------------------- #
#  Animated stat bar
# --------------------------------------------------------------------------- #
class AnimatedBar:
    """A canvas bar that smoothly tweens toward its target value."""

    def __init__(self, parent, height=20, color="#8ab4ff", gradient=False):
        self.canvas = tk.Canvas(parent, height=height, bg=COLORS["panel_2"],
                                highlightthickness=0, bd=0)
        self.color = color
        self.gradient = gradient
        self.current = 0.0
        self.target = 0.0
        self.maximum = 1
        self.label = ""
        self._virgin = True   # first set() snaps instead of tweening from 0
        self._animating = False
        self._pulse = 0.0
        self.canvas.bind("<Configure>", lambda e: self._draw())

    def grid(self, **kw):
        self.canvas.grid(**kw)

    def set(self, current, maximum, label=None):
        self.maximum = max(1, maximum)
        self.target = max(0, min(current, self.maximum))
        self.label = label if label is not None else f"{int(current)}/{int(maximum)}"
        if self._virgin:
            self._virgin = False
            self.current = self.target
            self._draw()
        if not self._animating:
            self._animating = True
            self._tick()

    def _fill_color(self, ratio):
        if not self.gradient:
            return self.color
        if ratio > 0.5:
            return _mix(COLORS["warning"], COLORS["good"], (ratio - 0.5) * 2)
        return _mix(COLORS["hp"], COLORS["warning"], ratio * 2)

    def _tick(self):
        if not self.canvas.winfo_exists():
            return
        diff = self.target - self.current
        if abs(diff) < 0.4:
            self.current = self.target
        else:
            self.current += diff * 0.25
        ratio = self.current / self.maximum if self.maximum else 0
        low = ratio < 0.25 and self.target > 0
        self._pulse = (self._pulse + 0.18) if low else 0.0
        self._draw()
        still_moving = abs(self.target - self.current) >= 0.4
        if still_moving or low:
            self.canvas.after(16, self._tick)
        else:
            self._animating = False

    def _draw(self):
        c = self.canvas
        if not c.winfo_exists():
            return
        c.delete("all")
        w = max(c.winfo_width(), 10)
        h = max(c.winfo_height(), 10)
        ratio = self.current / self.maximum if self.maximum else 0
        # track
        c.create_rectangle(0, 0, w, h, fill="#080a10", outline="")
        fill_w = int(w * max(0, min(1, ratio)))
        color = self._fill_color(ratio)
        if self._pulse:
            import math
            glow = (math.sin(self._pulse) + 1) / 2
            color = _mix(color, "#ffffff", 0.25 * glow)
        if fill_w > 0:
            c.create_rectangle(0, 0, fill_w, h, fill=color, outline="")
            # subtle top highlight
            c.create_rectangle(0, 0, fill_w, max(2, h // 3),
                               fill=_mix(color, "#ffffff", 0.22), outline="")
        c.create_rectangle(0, 0, w - 1, h - 1, outline=COLORS["border"])
        if self.label:
            # The label crosses both the bright fill and the dark track, so no
            # single text colour can stay legible. A dark halo on every side
            # does: light text reads against gold, red and empty track alike.
            cx, cy = w // 2, h // 2
            font = (UI_FONT, 8, "bold")
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1),
                           (-1, -1), (1, -1), (-1, 1), (1, 1)):
                c.create_text(cx + dx, cy + dy, text=self.label, fill="#05070c",
                              font=font)
            c.create_text(cx, cy, text=self.label, fill="#ffffff", font=font)


# --------------------------------------------------------------------------- #
#  Toast notifications
# --------------------------------------------------------------------------- #
class ToastManager:
    def __init__(self, root):
        self.root = root
        self.active = []

    def show(self, text, color=None, duration=2200):
        color = color or COLORS["accent"]
        try:
            top = tk.Toplevel(self.root)
        except Exception:
            return
        top.wm_overrideredirect(True)
        try:
            top.wm_attributes("-alpha", 0.0)
            top.wm_attributes("-topmost", True)
        except Exception:
            pass
        outer = tk.Frame(top, bg=color, padx=2, pady=2)
        outer.pack()
        tk.Label(outer, text=text, bg=COLORS["panel_3"], fg=color,
                 font=(UI_FONT, 11, "bold"), padx=16, pady=9).pack()
        top.update_idletasks()
        self.active.append(top)
        self._reposition()
        self._fade(top, 0.0, 1.0, duration)

    def _reposition(self):
        self.active = [t for t in self.active if t.winfo_exists()]
        try:
            rx = self.root.winfo_rootx() + self.root.winfo_width() // 2
            ry = self.root.winfo_rooty() + 70
        except Exception:
            return
        for i, t in enumerate(self.active):
            w = t.winfo_width()
            t.wm_geometry(f"+{rx - w // 2}+{ry + i * 50}")

    def _fade(self, top, val, target, duration):
        if not top.winfo_exists():
            return
        step = 0.12 if target > val else -0.08
        val += step
        val = max(0.0, min(1.0, val))
        try:
            top.wm_attributes("-alpha", val)
        except Exception:
            pass
        if step > 0 and val >= target:
            top.after(duration, lambda: self._fade(top, 1.0, 0.0, duration))
        elif step < 0 and val <= 0:
            top.destroy()
            self._reposition()
        else:
            top.after(28, lambda: self._fade(top, val, target, duration))


# --------------------------------------------------------------------------- #
#  Main UI
# --------------------------------------------------------------------------- #
class DungeonUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Dungeon Master Agent")
        self.root.geometry("1480x900")
        self.root.minsize(1180, 740)
        self.root.configure(bg=COLORS["bg"])

        self.game = Game()
        self.command_history = []
        self.history_index = -1

        # header / status vars
        self.current_room_title = tk.StringVar(value="")
        self.objective_var = tk.StringVar(value="")
        self.hint_var = tk.StringVar(value="")
        self.location_var = tk.StringVar(value="")
        self.class_var = tk.StringVar(value="")
        self.level_var = tk.StringVar(value="")
        self.gold_var = tk.StringVar(value="")
        self.atk_var = tk.StringVar(value="")
        self.def_var = tk.StringVar(value="")
        self.weapon_var = tk.StringVar(value="Weapon: None")
        self.armor_var = tk.StringVar(value="Armor: None")
        self.accessory_var = tk.StringVar(value="Accessory: None")
        self.rooms_var = tk.StringVar(value="")

        self.inventory_item_map = {}
        self.shop_item_map = {}
        self.dialogue_item_map = {}
        self.spell_buttons = []
        self.enemy_bars = []
        self._prev_enemy_hp = {}

        # change-tracking for toasts / flashes
        self.prev = {}

        # typewriter state
        self.typewriter_enabled = True
        self._tw_queue = deque()
        self._tw_active = False
        self._tw_buf = ""
        self._tw_tag = "system"

        # animation bookkeeping
        self._title_anim_running = False
        self._title_after = None
        self.start_overlay = None

        self.toasts = ToastManager(root)

        # art / audio / juice
        self.audio = AudioEngine()
        self._scene_cache = {}      # room_id -> PIL Image (raw)
        self._scene_photo = None    # keep a reference or Tk drops the image
        self._scene_room = None
        self._scene_kb = None       # cached (key, scaled, overlay, margins)
        self._portrait_photos = {}  # (monster_id, size) -> ImageTk
        self._shaking = False
        self._event_handlers = self._register_event_handlers()

        # game-feel state
        self._dirty = False              # unsaved progress since last save
        self._replaying = False          # a combat turn is being replayed
        self._fight = None               # per-fight bookkeeping dict
        self._prev_in_combat = False
        self._ending_shown = False
        self._ceremony_open = False
        # Must exist before the first refresh: loading a save made mid-combat
        # renders the combat panel on frame one, and _render_combat reads this
        # before it assigns it.
        self._selected_enemy_index = None
        self._enemy_cards = []
        self._windup_cards = []
        self._ambient_phase = 0.0
        self._battle_portraits = []   # scene-canvas portraits, index-aligned
        self._battle_jitter = {}      # idx -> remaining shake ticks
        self._battle_pos = {}         # idx -> (x, y) on the scene canvas
        self._scene_flash = 0

        self._setup_styles()
        self.build_layout()
        self.bind_shortcuts()
        self.show_start_screen()
        enable_dark_titlebar(self.root)
        self._set_app_icon()
        self.root.after(600, self._ambient_tick)
        self.audio.ensure_music("explore")

    # ----------------------------------------------------------------- styles
    def _setup_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Vertical.TScrollbar", background=COLORS["panel_3"],
                        troughcolor=COLORS["bg"], bordercolor=COLORS["bg"],
                        arrowcolor=COLORS["muted"], relief="flat")

    # -------------------------------------------------------------- factories
    def styled_frame(self, parent, **kw):
        return tk.Frame(parent, bg=COLORS["panel"],
                        highlightbackground=COLORS["border_soft"],
                        highlightthickness=1, **kw)

    def section_title(self, parent, text, icon=""):
        label = (f"{icon}  {text}" if icon else text)
        return tk.Label(parent, text=label, bg=COLORS["panel"], fg=COLORS["accent"],
                        font=(UI_FONT, 11, "bold"), anchor="w")

    def make_button(self, parent, text, command, bg=None, fg=None, width=None,
                    state="normal", tooltip=None, font_size=9):
        btn = RoundedButton(parent, text=text, command=command, bg=bg, fg=fg,
                            width=width, state=state, font_size=font_size)
        if tooltip:
            Tooltip(btn, tooltip)
        return btn

    # -------------------------------------------------------------- settings
    def show_settings_modal(self):
        """Dark settings modal replacing the old native menubar."""
        win = tk.Toplevel(self.root)
        win.title("Settings")
        win.configure(bg=COLORS["panel"], padx=22, pady=18)
        win.transient(self.root)
        win.grab_set()
        win.resizable(False, False)

        tk.Label(win, text="⚙  Settings", bg=COLORS["panel"], fg=COLORS["accent"],
                 font=(TITLE_FONT, 15, "bold")).grid(row=0, column=0, columnspan=2,
                                                     sticky="w", pady=(0, 6))

        def section(row, text):
            wrap = tk.Frame(win, bg=COLORS["panel"])
            wrap.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(12, 5))
            wrap.grid_columnconfigure(1, weight=1)
            tk.Label(wrap, text=text.upper(), bg=COLORS["panel"], fg=COLORS["gold"],
                     font=(UI_FONT, 8, "bold")).grid(row=0, column=0, sticky="w")
            tk.Frame(wrap, bg=COLORS["border_soft"], height=1).grid(
                row=0, column=1, sticky="ew", padx=(10, 0))

        section(1, "Audio")
        music_btn = self.make_button(
            win, f"Music: {'On' if self.audio.music_on else 'Off'}", None)
        sfx_btn = self.make_button(
            win, f"Sound: {'On' if self.audio.sfx_on else 'Off'}", None)

        def flip_music():
            on = self.audio.toggle_music()
            music_btn.config(text=f"Music: {'On' if on else 'Off'}")
            if on:
                self._update_music()

        def flip_sfx():
            on = self.audio.toggle_sfx()
            sfx_btn.config(text=f"Sound: {'On' if on else 'Off'}")

        music_btn.config(command=flip_music)
        sfx_btn.config(command=flip_sfx)
        music_btn.grid(row=2, column=0, sticky="ew", padx=(0, 4), pady=2)
        sfx_btn.grid(row=2, column=1, sticky="ew", padx=(4, 0), pady=2)

        vol_frame = tk.Frame(win, bg=COLORS["panel"])
        vol_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 2))
        tk.Label(vol_frame, text="Music volume", bg=COLORS["panel"],
                 fg=COLORS["muted"], font=(UI_FONT, 9)).pack(side="left", padx=(0, 10))
        vol_btns = {}

        def pick_vol(v):
            self.audio.set_music_volume(v / 100)
            for pct2, b2 in vol_btns.items():
                b2.config(bg=COLORS["accent"] if pct2 == v else COLORS["panel_3"],
                          fg="#0a0c12" if pct2 == v else COLORS["text"])
        current_pct = int(round(self.audio.music_volume * 100 / 25) * 25) or 50
        for pct in (25, 50, 75, 100):
            b = self.make_button(vol_frame, f"{pct}", lambda v=pct: pick_vol(v),
                                 font_size=8,
                                 bg=COLORS["accent"] if pct == current_pct else None,
                                 fg="#0a0c12" if pct == current_pct else None)
            b.pack(side="left", padx=2)
            vol_btns[pct] = b

        section(4, "Interface")
        tw_btn = self.make_button(
            win, f"Typewriter text: {'On' if self.typewriter_enabled else 'Off'}", None)

        def flip_tw():
            self.toggle_typewriter()
            tw_btn.config(text=f"Typewriter text: {'On' if self.typewriter_enabled else 'Off'}")

        tw_btn.config(command=flip_tw)
        tw_btn.grid(row=5, column=0, sticky="ew", padx=(0, 4), pady=2)
        self.make_button(win, "Clear log", self.clear_output).grid(
            row=5, column=1, sticky="ew", padx=(4, 0), pady=2)

        section(6, "Game")
        self.make_button(win, "Achievements", lambda: (win.destroy(), self.show_achievements())).grid(
            row=7, column=0, sticky="ew", padx=(0, 4), pady=2)
        self.make_button(win, "How to Play", lambda: (win.destroy(), self.show_how_to_play())).grid(
            row=7, column=1, sticky="ew", padx=(4, 0), pady=2)
        self.make_button(win, "Return to Title", lambda: (win.destroy(), self.show_start_screen())).grid(
            row=8, column=0, sticky="ew", padx=(0, 4), pady=2)
        self.make_button(win, "Quit Game", lambda: (win.destroy(), self.confirm_quit()),
                         bg="#5a2e2e").grid(row=8, column=1, sticky="ew", padx=(4, 0), pady=2)

        self.make_button(win, "Close", win.destroy, bg=COLORS["accent"], fg="#0a0c12").grid(
            row=9, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        win.grid_columnconfigure(0, weight=1)
        win.grid_columnconfigure(1, weight=1)
        win.bind("<Escape>", lambda e: win.destroy())
        # center on the main window
        win.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
        enable_dark_titlebar(win)

    def toggle_typewriter(self):
        self.typewriter_enabled = not self.typewriter_enabled

    # ----------------------------------------------------------------- layout
    def build_layout(self):
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)
        self._build_header()

        main = tk.Frame(self.root, bg=COLORS["bg"], padx=12, pady=10)
        main.grid(row=1, column=0, sticky="nsew")
        main.grid_columnconfigure(0, weight=2, minsize=250)
        main.grid_columnconfigure(1, weight=5, minsize=440)
        main.grid_columnconfigure(2, weight=3, minsize=300)
        main.grid_rowconfigure(0, weight=1)
        self.build_left(main)
        self.build_center(main)
        self.build_right(main)

    def _build_header(self):
        header = tk.Frame(self.root, bg=COLORS["header_bg"], padx=18, pady=10)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        tk.Label(header, text="☾  Dungeon Master Agent", bg=COLORS["header_bg"],
                 fg=COLORS["text"], font=(TITLE_FONT, 17, "bold")).grid(
            row=0, column=0, sticky="w")
        tk.Label(header, textvariable=self.current_room_title, bg=COLORS["header_bg"],
                 fg=COLORS["accent"], font=(UI_FONT, 11, "bold")).grid(
            row=0, column=1, sticky="w", padx=(20, 0))

        btn_frame = tk.Frame(header, bg=COLORS["header_bg"])
        btn_frame.grid(row=0, column=2, sticky="e")
        self.make_button(btn_frame, "New Game", self.start_new_game,
                         bg=COLORS["accent"], fg="#0a0c12",
                         tooltip="Create a new character  (Ctrl+N)").pack(side="left", padx=3)
        self.make_button(btn_frame, "Save", self.open_save_window,
                         tooltip="Save your progress  (Ctrl+S)").pack(side="left", padx=3)
        self.make_button(btn_frame, "Load", self.open_load_window,
                         tooltip="Load a saved game  (Ctrl+L)").pack(side="left", padx=3)
        self.make_button(btn_frame, "⚙", self.show_settings_modal,
                         tooltip="Settings — audio, interface, achievements",
                         font_size=11).pack(side="left", padx=(10, 0))

        # objective line
        obj = tk.Frame(header, bg=COLORS["header_bg"])
        obj.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        tk.Label(obj, text="◆", bg=COLORS["header_bg"], fg=COLORS["gold"],
                 font=(UI_FONT, 9)).pack(side="left", padx=(0, 6))
        tk.Label(obj, textvariable=self.objective_var, bg=COLORS["header_bg"],
                 fg=COLORS["warning"], font=(UI_FONT, 10, "italic"),
                 anchor="w").pack(side="left")

        # contextual hint bar
        hint = tk.Frame(self.root, bg=COLORS["hint_bg"], padx=18, pady=6)
        hint.grid(row=2, column=0, sticky="ew")
        self.root.grid_rowconfigure(2, weight=0)
        tk.Label(hint, text="✦", bg=COLORS["hint_bg"], fg=COLORS["gold"],
                 font=(UI_FONT, 10)).pack(side="left", padx=(0, 8))
        tk.Label(hint, textvariable=self.hint_var, bg=COLORS["hint_bg"],
                 fg=COLORS["muted"], font=(UI_FONT, 10), anchor="w").pack(
            side="left", fill="x", expand=True)
        # keep hint bar above the game rows ordering correct
        hint.grid(row=2, column=0, sticky="ew")

    # -------------------------------------------------------------- left pane
    def build_left(self, parent):
        left = self.styled_frame(parent, padx=12, pady=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.grid_columnconfigure(0, weight=1)

        self.section_title(left, "Map & Travel", "⚑").grid(
            row=0, column=0, sticky="ew", pady=(0, 6))
        tk.Label(left, textvariable=self.location_var, bg=COLORS["panel"],
                 fg=COLORS["muted"], font=(UI_FONT, 9), justify="left",
                 wraplength=250, anchor="nw").grid(row=1, column=0, sticky="ew", pady=(0, 10))

        # compass
        m = tk.Frame(left, bg=COLORS["panel_2"], padx=10, pady=10,
                     highlightbackground=COLORS["border_soft"], highlightthickness=1)
        m.grid(row=2, column=0, sticky="ew")
        for c in range(3):
            m.grid_columnconfigure(c, weight=1)
        self.btn_north = self.make_button(m, "▲ N", lambda: self.run_command("north"),
                                          tooltip="Travel north", font_size=10)
        self.btn_north.grid(row=0, column=1, padx=2, pady=2, sticky="ew")
        self.btn_west = self.make_button(m, "◀ W", lambda: self.run_command("west"),
                                         tooltip="Travel west", font_size=10)
        self.btn_west.grid(row=1, column=0, padx=2, pady=2, sticky="ew")
        self.room_center = tk.Label(m, text="---", bg=COLORS["panel_3"],
                                    fg=COLORS["accent"], font=(UI_FONT, 9, "bold"),
                                    width=8, height=2, wraplength=70)
        self.room_center.grid(row=1, column=1, padx=2, pady=2, sticky="nsew")
        self.btn_east = self.make_button(m, "E ▶", lambda: self.run_command("east"),
                                         tooltip="Travel east", font_size=10)
        self.btn_east.grid(row=1, column=2, padx=2, pady=2, sticky="ew")
        self.btn_south = self.make_button(m, "▼ S", lambda: self.run_command("south"),
                                          tooltip="Travel south")
        self.btn_south.grid(row=2, column=1, padx=2, pady=2, sticky="ew")
        self.dir_buttons = {"north": self.btn_north, "south": self.btn_south,
                            "east": self.btn_east, "west": self.btn_west}
        self.dir_tooltips = {d: Tooltip(b, f"Travel {d}") for d, b in self.dir_buttons.items()}

        # what's here right now
        self.section_title(left, "In This Area", "◈").grid(
            row=3, column=0, sticky="ew", pady=(14, 4))
        # Items here are buttons, not prose: seeing the Moon Relic listed and
        # having no way to click it is what sent players hunting for a verb.
        self.area_frame = tk.Frame(left, bg=COLORS["panel"])
        self.area_frame.grid(row=4, column=0, sticky="ew")
        self.area_frame.grid_columnconfigure(0, weight=1)

        # quick actions
        self.section_title(left, "Actions", "✦").grid(
            row=5, column=0, sticky="ew", pady=(14, 4))
        q = tk.Frame(left, bg=COLORS["panel"])
        q.grid(row=6, column=0, sticky="ew")
        for col in range(3):
            q.grid_columnconfigure(col, weight=1)
        actions = [
            ("Look", "look", self._action_cmd("look"), "Re-read the room description and exits"),
            ("Talk", "talk", self._action_cmd("talk"), "Speak to whoever is here"),
            ("Search", "search", self._action_cmd("search"), "Hunt for hidden passages and secrets"),
            ("Shop", "shop", self._action_cmd("shop"), "Browse a merchant's wares"),
            ("Rest", "rest", self._action_cmd("rest"), "Recover HP and mana (may be interrupted)"),
            ("Journal", "journal", self.show_journal_modal, "Open your quest journal"),
            ("Hint", "hint", self.show_hint_toast, "Get a nudge toward your next goal"),
            ("Character", "stats", self.show_character_modal, "Open your character sheet"),
            ("Help", "help", self.show_how_to_play, "How to play  (F1)"),
        ]
        self.left_action_btns = {}
        for i, (label, cmd, callback, tip) in enumerate(actions):
            b = self.make_button(q, label, callback, tooltip=tip, font_size=10)
            b.grid(row=i // 3, column=i % 3, sticky="ew", padx=3, pady=3)
            self.left_action_btns[cmd] = b
        # world map fills the leftover space
        self.section_title(left, "World Map", "⚑").grid(
            row=7, column=0, sticky="ew", pady=(14, 4))
        self.map_canvas = tk.Canvas(left, bg=COLORS["panel_2"], height=220,
                                    highlightbackground=COLORS["border_soft"],
                                    highlightthickness=1)
        self.map_canvas.grid(row=8, column=0, sticky="nsew")
        left.grid_rowconfigure(8, weight=1)
        self.map_canvas.bind("<Configure>", lambda e: self._draw_map())
        self._map_coords = None
        tk.Label(left, textvariable=self.rooms_var, bg=COLORS["panel"],
                 fg=COLORS["muted"], font=(UI_FONT, 8), anchor="w").grid(
            row=9, column=0, sticky="sw", pady=(8, 0))

    DIR_VEC = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}

    def _map_layout(self):
        """BFS the room graph into grid coordinates (rooms are compass-laid)."""
        if self._map_coords is not None:
            return self._map_coords
        coords = {"village_square": (0, 0)}
        queue = ["village_square"]
        while queue:
            rid = queue.pop(0)
            room = self.game.base_rooms.get(rid, {})
            links = dict(room.get("exits", {}))
            links.update(room.get("hidden_exits", {}))
            for d, target in links.items():
                if target in coords or d not in self.DIR_VEC:
                    continue
                dx, dy = self.DIR_VEC[d]
                cx, cy = coords[rid]
                pos = (cx + dx, cy + dy)
                if pos in coords.values():
                    continue  # non-euclidean corner: skip rather than overlap
                coords[target] = pos
                queue.append(target)
        self._map_coords = coords
        return coords

    def _draw_map(self):
        c = getattr(self, "map_canvas", None)
        if not c or not c.winfo_exists():
            return
        c.delete("all")
        p = self.game.player
        if not p:
            return
        coords = self._map_layout()
        visited = [r for r in p.rooms_visited if r in coords]
        if not visited:
            return
        # frontier: unexplored rooms adjacent to somewhere you've been
        frontier = set()
        revealed = p.flags.get("revealed_exits", {})
        for rid in visited:
            room = self.game.rooms.get(rid, {})
            links = dict(room.get("exits", {}))
            for d in revealed.get(rid, []):
                hidden = room.get("hidden_exits", {})
                if d in hidden:
                    links[d] = hidden[d]
            for t in links.values():
                if t in coords and t not in p.rooms_visited:
                    frontier.add(t)
        shown = set(visited) | frontier
        xs = [coords[r][0] for r in shown]
        ys = [coords[r][1] for r in shown]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        w = max(c.winfo_width(), 40)
        h = max(c.winfo_height(), 40)
        cols = max_x - min_x + 1
        rows = max_y - min_y + 1
        cell = min(36, max(20, min((w - 24) // max(1, cols),
                                   (h - 24) // max(1, rows))))
        ox = (w - cols * cell) / 2 - min_x * cell
        oy = (h - rows * cell) / 2 - min_y * cell

        def center(rid):
            gx, gy = coords[rid]
            return ox + gx * cell + cell / 2, oy + gy * cell + cell / 2
        # connections between visited rooms
        drawn = set()
        for rid in visited:
            room = self.game.rooms.get(rid, {})
            for t in room.get("exits", {}).values():
                if t in p.rooms_visited and t in coords:
                    key = tuple(sorted((rid, t)))
                    if key in drawn:
                        continue
                    drawn.add(key)
                    x1, y1 = center(rid)
                    x2, y2 = center(t)
                    c.create_line(x1, y1, x2, y2, fill=COLORS["border"], width=2)
        half = cell * 0.34
        for rid in frontier:
            x, y = center(rid)
            c.create_rectangle(x - half, y - half, x + half, y + half,
                               outline=COLORS["border_soft"], fill=COLORS["panel"])
            c.create_text(x, y, text="?", fill=COLORS["muted"],
                          font=(UI_FONT, max(7, int(cell * 0.3)), "bold"))
        for rid in visited:
            x, y = center(rid)
            current = rid == p.location
            c.create_rectangle(x - half, y - half, x + half, y + half,
                               fill=COLORS["gold"] if current else COLORS["panel_3"],
                               outline=COLORS["gold"] if current else COLORS["accent"],
                               width=2 if current else 1)
        cur = self.game.rooms.get(p.location, {}).get("name", "")
        c.create_text(8, h - 10, text=cur, anchor="w", fill=COLORS["muted"],
                      font=(UI_FONT, 8))

    def _action_cmd(self, cmd):
        return lambda: self.run_command(cmd)

    # ------------------------------------------------------------ center pane
    def build_center(self, parent):
        center = self.styled_frame(parent, padx=12, pady=12)
        center.grid(row=0, column=1, sticky="nsew", padx=(0, 8))
        center.grid_columnconfigure(0, weight=1)
        center.grid_rowconfigure(2, weight=1)
        self.center_frame = center

        # scene banner: per-room painted art (assets/images/rooms/<id>.png)
        self.scene_canvas = tk.Canvas(center, height=168, bg=COLORS["log_bg"],
                                      highlightbackground=COLORS["border"],
                                      highlightthickness=1)
        self.scene_canvas.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.scene_canvas.bind("<Configure>", lambda e: self._redraw_scene())

        head = tk.Frame(center, bg=COLORS["panel"])
        head.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        head.grid_columnconfigure(0, weight=1)
        self.section_title(head, "Adventure Log", "✎").grid(row=0, column=0, sticky="w")
        tk.Label(head, text="click the log to skip text", bg=COLORS["panel"],
                 fg=COLORS["muted"], font=(UI_FONT, 8, "italic")).grid(row=0, column=1, sticky="e")
        self.make_button(head, "Clear", self.clear_output, font_size=8,
                         tooltip="Clear the adventure log").grid(
            row=0, column=2, sticky="e", padx=(8, 0))

        log_frame = tk.Frame(center, bg=COLORS["log_bg"],
                             highlightbackground=COLORS["border"], highlightthickness=1)
        log_frame.grid(row=2, column=0, sticky="nsew")
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(0, weight=1)
        self.output = tk.Text(log_frame, wrap="word", font=(LOG_FONT, 11),
                              state="disabled", bg=COLORS["log_bg"], fg=COLORS["text"],
                              insertbackground=COLORS["text"], relief="flat",
                              padx=14, pady=12, spacing1=2, spacing3=3)
        self.output.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.output.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.output.configure(yscrollcommand=scrollbar.set)
        self.output.bind("<Button-1>", lambda e: self._flush_typewriter())

        tag_colors = {
            "player": COLORS["accent"], "system": COLORS["text"],
            "good": COLORS["good"], "danger": COLORS["danger"],
            "gold": COLORS["gold"], "muted": COLORS["muted"],
            "warning": COLORS["warning"], "title": "#ffffff",
            "enemy": COLORS["danger"], "magic": COLORS["xp"],
        }
        for tag, color in tag_colors.items():
            self.output.tag_configure(tag, foreground=color)
        self.output.tag_configure("title", font=(LOG_FONT, 12, "bold"))
        self.output.tag_configure("player", font=(LOG_FONT, 11, "bold"))

        # dialogue choices appear here, directly under the story text
        self.dialogue_frame = tk.Frame(center, bg=COLORS["panel"])
        self.dialogue_frame.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        self.dialogue_frame.grid_remove()
        for c in range(2):
            self.dialogue_frame.grid_columnconfigure(c, weight=1)

        # command entry
        entry_frame = tk.Frame(center, bg=COLORS["panel"], pady=8)
        entry_frame.grid(row=4, column=0, sticky="ew")
        entry_frame.grid_columnconfigure(0, weight=1)
        tk.Label(entry_frame, text="›", bg=COLORS["panel"], fg=COLORS["accent"],
                 font=(LOG_FONT, 14, "bold")).grid(row=0, column=0, sticky="w", padx=(2, 4))
        self.command_entry = tk.Entry(entry_frame, font=(UI_FONT, 11),
                                      bg=COLORS["panel_2"], fg=COLORS["text"],
                                      insertbackground=COLORS["accent"], relief="flat")
        self.command_entry.grid(row=0, column=1, sticky="ew", padx=(0, 6), ipady=7)
        self.command_entry.bind("<Return>", self.on_enter)
        self.command_entry.bind("<Up>", self.history_up)
        self.command_entry.bind("<Down>", self.history_down)
        self.make_button(entry_frame, "Send", self.on_send, bg=COLORS["accent"],
                         fg="#0a0c12", width=8,
                         tooltip="Run the typed command (Enter)").grid(row=0, column=2)

    # ------------------------------------------------------------- right pane
    def build_right(self, parent):
        """Segmented tabs (Character | Bag | Shop) instead of a scroll pillar.
        A Combat tab appears and takes over automatically during fights."""
        right = tk.Frame(parent, bg=COLORS["bg"])
        right.grid(row=0, column=2, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        tabbar = tk.Frame(right, bg=COLORS["bg"])
        tabbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self._tab_buttons = {}
        for c in range(4):
            tabbar.grid_columnconfigure(c, weight=1)
        for i, name in enumerate(("Character", "Bag", "Shop")):
            b = self.make_button(tabbar, name, lambda n=name: self.select_tab(n))
            b.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 3, 3))
            self._tab_buttons[name] = b
        combat_tab = self.make_button(tabbar, "Combat",
                                      lambda: self.select_tab("Combat"),
                                      bg="#9c3a3a")
        combat_tab.grid(row=0, column=3, sticky="ew")
        combat_tab.grid_remove()  # only visible during a fight
        self._tab_buttons["Combat"] = combat_tab

        stack = tk.Frame(right, bg=COLORS["bg"])
        stack.grid(row=1, column=0, sticky="nsew")
        stack.grid_columnconfigure(0, weight=1)
        stack.grid_rowconfigure(0, weight=1)
        self._tab_frames = {}
        for name in ("Character", "Bag", "Shop", "Combat"):
            f = tk.Frame(stack, bg=COLORS["bg"])
            f.grid(row=0, column=0, sticky="nsew")
            f.grid_columnconfigure(0, weight=1)
            self._tab_frames[name] = f

        self.build_stats(self._tab_frames["Character"])
        self.build_equipment(self._tab_frames["Character"])
        self.build_spellbook(self._tab_frames["Character"])
        self.build_inventory(self._tab_frames["Bag"])
        self.build_shop_panel(self._tab_frames["Shop"])
        self.build_combat(self._tab_frames["Combat"])

        self._active_tab = "Character"
        self._tab_before_combat = "Character"
        self._was_in_combat = False
        self.select_tab("Character")

    def select_tab(self, name):
        self._active_tab = name
        self._tab_frames[name].tkraise()
        for tab, btn in self._tab_buttons.items():
            if tab == "Combat":
                btn.config(bg="#9c3a3a" if tab == name else "#5a2e2e")
            else:
                btn.config(bg=COLORS["accent"] if tab == name else COLORS["panel_3"],
                           fg="#0a0c12" if tab == name else COLORS["text"])

    def _sync_combat_takeover(self, in_combat):
        """Show + auto-select the Combat tab when a fight starts; restore the
        previous tab when it ends."""
        if in_combat and not self._was_in_combat:
            self._tab_before_combat = self._active_tab
            self._tab_buttons["Combat"].grid()
            self.select_tab("Combat")
        elif not in_combat and self._was_in_combat:
            self._tab_buttons["Combat"].grid_remove()
            if self._active_tab == "Combat":
                self.select_tab(self._tab_before_combat)
        self._was_in_combat = in_combat

    def build_stats(self, parent):
        s = self.styled_frame(parent, padx=12, pady=10)
        s.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        s.grid_columnconfigure(0, weight=1)
        self.section_title(s, "Character", "⚔").grid(row=0, column=0, sticky="ew")
        tk.Label(s, textvariable=self.class_var, bg=COLORS["panel"], fg=COLORS["text"],
                 font=(UI_FONT, 11, "bold"), anchor="w").grid(row=1, column=0, sticky="ew", pady=(6, 0))

        row = tk.Frame(s, bg=COLORS["panel"])
        row.grid(row=2, column=0, sticky="ew", pady=(6, 10))

        def chip(var, fg):
            lbl = tk.Label(row, textvariable=var, bg=COLORS["panel_2"], fg=fg,
                           font=(UI_FONT, 9, "bold"), padx=9, pady=3)
            lbl.pack(side="left", padx=(0, 6))
            return lbl
        chip(self.level_var, COLORS["accent"])
        chip(self.gold_var, COLORS["gold"])
        chip(self.atk_var, COLORS["text"])
        chip(self.def_var, COLORS["text"])

        self.hp_bar = AnimatedBar(s, height=24, gradient=True)
        self.hp_bar.grid(row=3, column=0, sticky="ew", pady=(0, 6))
        self.mana_bar = AnimatedBar(s, height=20, color=COLORS["mana"])
        self.mana_bar.grid(row=4, column=0, sticky="ew", pady=(0, 6))
        self.xp_bar = AnimatedBar(s, height=20, color=COLORS["xp"])
        self.xp_bar.grid(row=5, column=0, sticky="ew", pady=(0, 5))

        # The ultimate meter. Kept beside the other bars so the player reads
        # their whole state in one column.
        self.charge_bar = AnimatedBar(s, height=20, color=COLORS["gold"])
        self.charge_bar.grid(row=6, column=0, sticky="ew", pady=(0, 5))
        self.btn_transform = self.make_button(
            s, "Transform", lambda: self.run_command("transform"),
            bg=COLORS["panel_3"], font_size=9)
        self.btn_transform.grid(row=7, column=0, sticky="ew", pady=(1, 4))
        self.transform_tip = Tooltip(self.btn_transform,
                                     "Charge by fighting, then unleash it")

        self.status_frame = tk.Frame(s, bg=COLORS["panel"])
        self.status_frame.grid(row=8, column=0, sticky="ew", pady=(2, 0))

    def build_equipment(self, parent):
        e = self.styled_frame(parent, padx=12, pady=10)
        e.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        e.grid_columnconfigure(0, weight=1)
        self.section_title(e, "Equipment", "⚒").grid(row=0, column=0, sticky="ew")
        for i, var in enumerate([self.weapon_var, self.armor_var, self.accessory_var]):
            tk.Label(e, textvariable=var, bg=COLORS["panel"], fg=COLORS["text"],
                     font=(UI_FONT, 9), anchor="w").grid(row=i + 1, column=0, sticky="ew", pady=1)

    # Plain-language effect lines — the raw engine descs read like tooltips.
    SPELL_INFO = {
        "firebolt": ("Firebolt", "🔥", "Hurls fire at one enemy", "7-12 damage"),
        "heal": ("Heal", "✚", "Mends your wounds", "restores 8-14 HP"),
        "chain_lightning": ("Chain Lightning", "⚡", "Strikes every enemy at once",
                            "4-9 damage each"),
        "ignite": ("Ignite", "🔥", "Sets a foe alight", "3-5 damage + burn 3 turns"),
        "frost_shard": ("Frost Shard", "❄", "Chills a foe, weakening its blows",
                        "5-9 damage + chill"),
        "life_drain": ("Life Drain", "🜁", "Steals life from a foe",
                       "6-10 damage, heals you half"),
        "arcane_barrier": ("Arcane Barrier", "◈", "Wards you for 3 turns",
                           "shield + regeneration"),
    }

    def build_spellbook(self, parent):
        sb = self.styled_frame(parent, padx=12, pady=10)
        sb.grid(row=2, column=0, sticky="nsew", pady=(0, 6))
        parent.grid_rowconfigure(2, weight=1)
        sb.grid_columnconfigure(0, weight=1)
        sb.grid_rowconfigure(1, weight=1)
        self.spellbook_frame = sb
        head = tk.Frame(sb, bg=COLORS["panel"])
        head.grid(row=0, column=0, sticky="ew")
        head.grid_columnconfigure(0, weight=1)
        self.section_title(head, "Spellbook", "✦").grid(row=0, column=0, sticky="w")
        self.spell_mana_var = tk.StringVar(value="")
        tk.Label(head, textvariable=self.spell_mana_var, bg=COLORS["panel"],
                 fg=COLORS["mana"], font=(UI_FONT, 9, "bold")).grid(
            row=0, column=1, sticky="e")
        outer, self.spellbook_rows = self._scroll_area(sb, height=230)
        outer.grid(row=1, column=0, sticky="nsew", pady=(6, 0))

    def _render_spellbook(self, p, in_combat, finished):
        for w in self.spellbook_rows.winfo_children():
            w.destroy()
        self.spell_mana_var.set(f"{p.mana} / {p.max_mana} mana" if p.max_mana else "")
        if not p.spells:
            tk.Label(self.spellbook_rows,
                     text="You know no magic.\nWarriors and rogues rely on steel.",
                     bg=COLORS["panel"], fg=COLORS["muted"], justify="left",
                     font=(UI_FONT, 9, "italic")).pack(anchor="w", pady=14)
            return
        for spell in p.spells:
            name, glyph, what, effect = self.SPELL_INFO.get(
                spell, (spell.replace("_", " ").title(), "✦",
                        SPELLS.get(spell, {}).get("desc", ""), ""))
            cost = self.game.spell_cost(spell)
            affordable = p.mana >= cost
            castable = affordable and not finished and (in_combat or spell == "heal")
            rank = self.game.spell_rank(spell)
            into, need = self.game.spell_rank_progress(spell)

            card = tk.Frame(self.spellbook_rows, bg=COLORS["panel_2"],
                            highlightbackground=COLORS["border_soft"],
                            highlightthickness=1)
            card.pack(fill="x", pady=3, padx=(0, 6))
            card.grid_columnconfigure(1, weight=1)

            tk.Label(card, text=glyph, bg=COLORS["panel_2"],
                     fg=COLORS["xp"] if affordable else COLORS["muted"],
                     font=(UI_FONT, 13)).grid(row=0, column=0, rowspan=2,
                                              padx=(10, 8), pady=8)
            name_row = tk.Frame(card, bg=COLORS["panel_2"])
            name_row.grid(row=0, column=1, sticky="w", pady=(7, 0))
            tk.Label(name_row, text=name, bg=COLORS["panel_2"],
                     fg=COLORS["text"] if affordable else COLORS["muted"],
                     font=(UI_FONT, 10, "bold")).pack(side="left")
            # Rank badge: mastery is visible progress, so it earns real estate.
            tk.Label(name_row, text=f"  RANK {self.game.RANK_NUMERAL[rank]}",
                     bg=COLORS["panel_2"],
                     fg=COLORS["gold"] if rank > 1 else COLORS["muted"],
                     font=(UI_FONT, 8, "bold")).pack(side="left")
            tk.Label(card, text=f"{cost} mana", bg=COLORS["panel_2"],
                     fg=COLORS["mana"] if affordable else COLORS["danger"],
                     font=(UI_FONT, 9, "bold")).grid(row=0, column=2, padx=10,
                                                     sticky="e")
            tk.Label(card, text=what, bg=COLORS["panel_2"], fg=COLORS["muted"],
                     font=(UI_FONT, 8), anchor="w").grid(row=1, column=1,
                                                         sticky="w")
            if effect:
                bonus = self.game.spell_bonus(spell)
                shown = f"{effect}  +{bonus}" if bonus else effect
                tk.Label(card, text=shown, bg=COLORS["panel_2"],
                         fg=COLORS["accent_2"], font=(UI_FONT, 8),
                         anchor="e").grid(row=1, column=2, padx=10, sticky="e")

            track = tk.Frame(card, bg=COLORS["panel_2"])
            track.grid(row=2, column=1, columnspan=2, sticky="ew", padx=(0, 10))
            tk.Label(track, text=(f"{into}/{need} casts to Rank "
                                  f"{self.game.RANK_NUMERAL[rank + 1]}"
                                  if need else "Mastered"),
                     bg=COLORS["panel_2"],
                     fg=COLORS["gold"] if not need else COLORS["muted"],
                     font=(UI_FONT, 8, "italic"), anchor="w").pack(anchor="w")

            btn_row = tk.Frame(card, bg=COLORS["panel_2"])
            btn_row.grid(row=3, column=0, columnspan=3, sticky="ew",
                         padx=10, pady=(4, 8))
            _lbl, needs_target = SPELL_UI.get(spell, (name, True))
            b = self.make_button(btn_row, "Cast" if castable else
                                 ("Not enough mana" if not affordable
                                  else "Only in combat"),
                                 lambda s=spell, t=needs_target: self.cast_spell_btn(s, t),
                                 bg="#3a4a8c" if castable else COLORS["panel_3"],
                                 font_size=9)
            b.config(state="normal" if castable else "disabled")
            b.pack(fill="x")

    def build_combat(self, parent):
        c = self.styled_frame(parent, padx=12, pady=10)
        c.grid(row=0, column=0, sticky="nsew")
        parent.grid_rowconfigure(0, weight=1)
        c.grid_columnconfigure(0, weight=1)
        self.combat_frame = c
        self.combat_title = self.section_title(c, "Combat", "☠")
        self.combat_title.grid(row=0, column=0, sticky="ew")

        you = tk.Frame(c, bg=COLORS["panel"])
        you.grid(row=1, column=0, sticky="ew", pady=(6, 2))
        you.grid_columnconfigure(0, weight=1)
        self.combat_hp_bar = AnimatedBar(you, height=16, gradient=True)
        self.combat_hp_bar.grid(row=0, column=0, sticky="ew", pady=(0, 2))
        self.combat_mana_bar = AnimatedBar(you, height=11, color=COLORS["mana"])
        self.combat_mana_bar.grid(row=1, column=0, sticky="ew")

        self.no_combat_label = tk.Label(c, text="No enemies nearby. Explore to find a fight.",
                                        bg=COLORS["panel"], fg=COLORS["muted"],
                                        font=(UI_FONT, 9, "italic"), anchor="w")
        self.no_combat_label.grid(row=2, column=0, sticky="ew", pady=(6, 0))

        self.enemy_container = tk.Frame(c, bg=COLORS["panel"])
        self.enemy_container.grid(row=3, column=0, sticky="ew", pady=(6, 6))
        self.enemy_container.grid_columnconfigure(0, weight=1)

        # ---- actions: one labelled block, even grid, primary action first
        actions = tk.Frame(c, bg=COLORS["panel"])
        actions.grid(row=4, column=0, sticky="ew", pady=(4, 0))
        actions.grid_columnconfigure(0, weight=1)
        actions.grid_columnconfigure(1, weight=1)
        self._combat_caption(actions, "Actions").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.btn_attack = self.make_button(actions, "⚔  Attack",
                                           self.attack_selected_enemy,
                                           bg="#9c3a3a", font_size=10,
                                           tooltip="Strike the selected enemy")
        self.btn_attack.grid(row=1, column=0, sticky="ew", padx=(0, 3), pady=3)
        self.btn_defend = self.make_button(actions, "◈  Defend",
                                           lambda: self.run_command("defend"),
                                           bg="#445069", font_size=10,
                                           tooltip="Brace: halve the next blow")
        self.btn_defend.grid(row=1, column=1, sticky="ew", padx=(3, 0), pady=3)
        self.btn_ability = self.make_button(actions, "Ability", self.use_ability_btn,
                                            bg="#6b3fa0", font_size=10)
        self.btn_ability.grid(row=2, column=0, sticky="ew", padx=(0, 3), pady=3)
        self.btn_run = self.make_button(actions, "→  Run",
                                        lambda: self.run_command("run"),
                                        bg="#6d5a2f", font_size=10,
                                        tooltip="Try to flee the battle")
        self.btn_run.grid(row=2, column=1, sticky="ew", padx=(3, 0), pady=3)
        self.ability_tip = Tooltip(self.btn_ability, "Use your class ability")

        # The ultimate belongs *in* the fight. The Character tab is hidden during
        # combat, so its charge bar can't be the only place this lives.
        self.combat_charge_bar = AnimatedBar(actions, height=18,
                                             color=COLORS["gold"])
        self.combat_charge_bar.grid(row=3, column=0, columnspan=2, sticky="ew",
                                    pady=(8, 3))
        self.btn_combat_transform = self.make_button(
            actions, "Transform", lambda: self.run_command("transform"),
            bg=COLORS["panel_3"], font_size=10)
        self.btn_combat_transform.grid(row=4, column=0, columnspan=2,
                                       sticky="ew", pady=(0, 2))
        self.combat_transform_tip = Tooltip(self.btn_combat_transform,
                                            "Charge by fighting, then unleash it")

        # ---- spells: their own captioned block, cost-aware
        self.spell_block = tk.Frame(c, bg=COLORS["panel"])
        self.spell_block.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        self.spell_block.grid_columnconfigure(0, weight=1)
        self.spell_caption = self._combat_caption(self.spell_block, "Spells")
        self.spell_caption.grid(row=0, column=0, sticky="w", pady=(0, 4))
        self.spell_frame = tk.Frame(self.spell_block, bg=COLORS["panel"])
        self.spell_frame.grid(row=1, column=0, sticky="ew")
        self.spell_frame.grid_columnconfigure(0, weight=1)
        self.spell_frame.grid_columnconfigure(1, weight=1)

    def _combat_caption(self, parent, text):
        return tk.Label(parent, text=text.upper(), bg=COLORS["panel"],
                        fg=COLORS["muted"], font=(UI_FONT, 8, "bold"))

    def build_inventory(self, parent):
        i = self.styled_frame(parent, padx=12, pady=10)
        i.grid(row=0, column=0, sticky="nsew")
        parent.grid_rowconfigure(0, weight=1)
        i.grid_columnconfigure(0, weight=1)
        i.grid_rowconfigure(1, weight=1)
        self.section_title(i, "Inventory", "▣").grid(row=0, column=0, sticky="ew")
        inv_outer, self.inv_rows = self._scroll_area(i, height=300)
        inv_outer.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        self._sel_item_id = None
        self._inv_row_widgets = {}
        self.inv_detail = tk.Label(i, text="", bg=COLORS["panel"], fg=COLORS["muted"],
                                   font=(UI_FONT, 8), justify="left", wraplength=290, anchor="w")
        self.inv_detail.grid(row=2, column=0, sticky="ew", pady=(4, 2))
        a = tk.Frame(i, bg=COLORS["panel"])
        a.grid(row=3, column=0, sticky="ew", pady=(4, 0))
        for col in range(3):
            a.grid_columnconfigure(col, weight=1)
        self.make_button(a, "Use", self.use_selected_inventory_item,
                         tooltip="Use / drink / throw the selected item").grid(row=0, column=0, sticky="ew", padx=2)
        self.make_button(a, "Equip", self.equip_selected_inventory_item,
                         tooltip="Equip the selected weapon, armor or trinket").grid(row=0, column=1, sticky="ew", padx=2)
        self.make_button(a, "Info", self.examine_selected_inventory_item,
                         tooltip="Read full details in the log").grid(row=0, column=2, sticky="ew", padx=2)

    def build_shop_panel(self, parent):
        """Buy and Sell as two full-height card lists behind a tab.

        The old panel stacked two Listboxes, which gave each half a cramped
        seven rows and no room for a price, a description or what an item
        actually does. Cards match the Bag, and the tab means whichever mode
        you're in owns the whole panel.
        """
        s = self.styled_frame(parent, padx=12, pady=10)
        s.grid(row=0, column=0, sticky="nsew")
        parent.grid_rowconfigure(0, weight=1)
        s.grid_columnconfigure(0, weight=1)
        s.grid_rowconfigure(3, weight=1)
        self.shop_frame = s

        head = tk.Frame(s, bg=COLORS["panel"])
        head.grid(row=0, column=0, sticky="ew")
        head.grid_columnconfigure(0, weight=1)
        self.shop_title = self.section_title(head, "Shop", "◈")
        self.shop_title.grid(row=0, column=0, sticky="w")
        self.shop_gold_var = tk.StringVar(value="")
        tk.Label(head, textvariable=self.shop_gold_var, bg=COLORS["panel_2"],
                 fg=COLORS["gold"], font=(UI_FONT, 9, "bold"), padx=9,
                 pady=3).grid(row=0, column=1, sticky="e")

        # --- Buy / Sell tabs
        self._shop_mode = "buy"
        tabs = tk.Frame(s, bg=COLORS["panel"])
        tabs.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        tabs.grid_columnconfigure(0, weight=1)
        tabs.grid_columnconfigure(1, weight=1)
        self.btn_shop_buy_tab = self.make_button(
            tabs, "Buy", lambda: self._set_shop_mode("buy"), font_size=10)
        self.btn_shop_buy_tab.grid(row=0, column=0, sticky="ew", padx=(0, 3))
        self.btn_shop_sell_tab = self.make_button(
            tabs, "Sell", lambda: self._set_shop_mode("sell"), font_size=10)
        self.btn_shop_sell_tab.grid(row=0, column=1, sticky="ew", padx=(3, 0))

        self.shop_hint = tk.Label(s, text="", bg=COLORS["panel"],
                                  fg=COLORS["muted"], font=(UI_FONT, 8),
                                  anchor="w")
        self.shop_hint.grid(row=2, column=0, sticky="ew", pady=(8, 4))

        outer, self.shop_rows = self._scroll_area(s, height=430)
        outer.grid(row=3, column=0, sticky="nsew")

        # Kept so the old keyboard/log paths and tests still resolve an item.
        self.shop_item_map = {}
        self.sell_item_map = {}

    def _set_shop_mode(self, mode):
        self._shop_mode = mode
        self.refresh_ui()

    def _shop_card(self, parent, item_id, price_text, price_color, action_label,
                   action_cmd, enabled, tooltip=""):
        """One item as a Bag-style card: name, rarity, price, what it does."""
        item = self.game.items.get(item_id, {})
        rarity = item.get("rarity", "common")
        col = RARITY_COLORS.get(rarity, COLORS["text"])

        card = tk.Frame(parent, bg=COLORS["panel_2"],
                        highlightbackground=COLORS["border_soft"],
                        highlightthickness=1)
        card.pack(fill="x", pady=3, padx=(0, 6))
        card.grid_columnconfigure(0, weight=1)

        top = tk.Frame(card, bg=COLORS["panel_2"])
        top.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 0))
        top.grid_columnconfigure(0, weight=1)
        tk.Label(top, text=item.get("name", item_id), bg=COLORS["panel_2"],
                 fg=col, font=(UI_FONT, 10, "bold"), anchor="w").grid(
            row=0, column=0, sticky="w")
        tk.Label(top, text=price_text, bg=COLORS["panel_2"], fg=price_color,
                 font=(UI_FONT, 10, "bold")).grid(row=0, column=1, sticky="e")

        sub = tk.Frame(card, bg=COLORS["panel_2"])
        sub.grid(row=1, column=0, sticky="ew", padx=10)
        sub.grid_columnconfigure(0, weight=1)
        tag = rarity.title() if rarity != "common" else item.get("type", "item").title()
        tk.Label(sub, text=tag, bg=COLORS["panel_2"], fg=COLORS["muted"],
                 font=(UI_FONT, 8), anchor="w").grid(row=0, column=0, sticky="w")
        stats = self._item_stat_line(item_id)
        if stats:
            tk.Label(sub, text=stats, bg=COLORS["panel_2"],
                     fg=COLORS["accent_2"], font=(UI_FONT, 8, "bold"),
                     anchor="e").grid(row=0, column=1, sticky="e")

        desc = item.get("description", "")
        if desc:
            tk.Label(card, text=desc, bg=COLORS["panel_2"], fg=COLORS["muted"],
                     font=(UI_FONT, 8), anchor="w", justify="left",
                     wraplength=300).grid(row=2, column=0, sticky="ew",
                                          padx=10, pady=(3, 0))

        btn = self.make_button(card, action_label, action_cmd,
                               bg=COLORS["accent_2"] if enabled and action_label == "Buy"
                               else (COLORS["gold"] if enabled else COLORS["panel_3"]),
                               fg="#0a0c12" if enabled else COLORS["muted"],
                               font_size=9, tooltip=tooltip)
        btn.config(state="normal" if enabled else "disabled")
        btn.grid(row=3, column=0, sticky="ew", padx=10, pady=(6, 8))
        return card

    def _item_stat_line(self, item_id):
        """Compact '+5 ATK · +3 Mana' summary for a card."""
        item = self.game.items.get(item_id, {})
        parts = []
        for key, label in (("attack_bonus", "ATK"), ("defense_bonus", "DEF"),
                           ("hp_bonus", "HP"), ("mana_bonus", "Mana")):
            if item.get(key):
                parts.append(f"+{item[key]} {label}")
        if item.get("crit_bonus"):
            parts.append(f"+{int(item['crit_bonus'] * 100)}% crit")
        if item.get("dodge_bonus"):
            parts.append(f"+{int(item['dodge_bonus'] * 100)}% dodge")
        if item.get("heal"):
            parts.append(f"heals {item['heal']}")
        if item.get("mana_restore"):
            parts.append(f"+{item['mana_restore']} mana")
        return "  ·  ".join(parts)

    # ----------------------------------------------------------- shortcuts
    def bind_shortcuts(self):
        self.root.bind("<Control-n>", lambda e: self.start_new_game())
        self.root.bind("<Control-s>", lambda e: self.open_save_window())
        self.root.bind("<Control-l>", lambda e: self.open_load_window())
        self.root.bind("<F1>", lambda e: self.run_command("help"))
        for i in range(1, 5):
            self.root.bind(str(i), lambda e, n=i - 1: self.quick_choose_dialogue(n))
        # movement: arrows / WASD when not typing in the command box
        for keys, direction in ((("<Up>", "w"), "north"), (("<Down>", "s"), "south"),
                                (("<Left>", "a"), "west"), (("<Right>", "d"), "east")):
            for k in keys:
                self.root.bind(k, lambda e, d=direction: self._key_move(d))

    def _key_move(self, direction):
        # ignore when the user is typing, mid-combat, or before a game starts
        if self.root.focus_get() == self.command_entry:
            return
        if not self.game.player or self.game.active_enemies or self.game.finished:
            return
        if self.start_overlay and self.start_overlay.winfo_exists():
            return
        self.run_command(direction)

    # ============================================================ START SCREEN
    def show_start_screen(self):
        if self.start_overlay and self.start_overlay.winfo_exists():
            return
        overlay = tk.Frame(self.root, bg=COLORS["bg"])
        overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.start_overlay = overlay

        canvas = tk.Canvas(overlay, bg="#06070d", highlightthickness=0)
        canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.title_canvas = canvas
        self._stars = []
        self._title_anim_running = True
        canvas.bind("<Configure>", lambda e: self._init_stars(e.width, e.height))
        self._animate_title()

        content = tk.Frame(canvas, bg="#06070d")
        canvas.create_window(0, 0, window=content, anchor="nw", tags="content")
        canvas.bind("<Configure>", lambda e: canvas.coords(
            "content", e.width // 2 - 230, max(60, e.height // 2 - 230)), add="+")
        content.configure(width=460)

        tk.Label(content, text="☾", bg="#06070d", fg=COLORS["gold"],
                 font=(TITLE_FONT, 64)).pack(pady=(0, 4))
        tk.Label(content, text="DUNGEON MASTER", bg="#06070d", fg=COLORS["text"],
                 font=(TITLE_FONT, 34, "bold")).pack()
        tk.Label(content, text="A G E N T", bg="#06070d", fg=COLORS["accent"],
                 font=(TITLE_FONT, 20, "bold")).pack()
        tk.Label(content, text="A dark fantasy RPG beneath a fading moon.",
                 bg="#06070d", fg=COLORS["muted"], font=(UI_FONT, 11, "italic")).pack(pady=(10, 24))

        if self.game.content_errors:
            tk.Label(content, text="⚠ Some content failed to load (see log).",
                     bg="#06070d", fg=COLORS["warning"], font=(UI_FONT, 9)).pack(pady=(0, 8))

        btns = tk.Frame(content, bg="#06070d")
        btns.pack()
        has_saves = bool(self.game.get_saves())
        self.make_button(btns, "  ✦  New Adventure  ", self._start_from_title,
                         bg=COLORS["accent"], fg="#0a0c12", width=22, font_size=11,
                         tooltip="Create a character and begin").pack(pady=4)
        self.make_button(btns, "  Continue  ", self._continue_from_title,
                         bg=COLORS["panel_3"], width=22, font_size=11,
                         state="normal" if has_saves else "disabled",
                         tooltip="Load a saved game").pack(pady=4)
        self.make_button(btns, "  Achievements  ", self.show_achievements,
                         bg=COLORS["panel_3"], width=22, font_size=11,
                         tooltip="See what you've unlocked").pack(pady=4)
        self.make_button(btns, "  How to Play  ", self.show_how_to_play,
                         bg=COLORS["panel_3"], width=22, font_size=11,
                         tooltip="Learn the controls").pack(pady=4)
        self.make_button(btns, "  Quit  ", self.confirm_quit,
                         bg=COLORS["panel_2"], width=22, font_size=11).pack(pady=4)

        tk.Label(content, text="Tip: type commands in the log, or use the side panels.",
                 bg="#06070d", fg=COLORS["muted"], font=(UI_FONT, 8)).pack(pady=(22, 0))

    def _init_stars(self, w, h):
        self._stars = []
        for _ in range(90):
            self._stars.append({
                "x": random.randint(0, max(1, w)), "y": random.randint(0, max(1, h)),
                "r": random.choice([1, 1, 1, 2]), "phase": random.uniform(0, 6.28),
                "speed": random.uniform(0.02, 0.08),
            })
        self._star_w, self._star_h = w, h

    def _animate_title(self):
        if not self._title_anim_running:
            return
        canvas = getattr(self, "title_canvas", None)
        if not canvas or not canvas.winfo_exists():
            return
        import math
        canvas.delete("star")
        w = canvas.winfo_width()
        h = canvas.winfo_height()
        # soft moon glow top-right
        cx, cy = int(w * 0.78), int(h * 0.26)
        for i, rr in enumerate([130, 95, 62, 34]):
            shade = _mix("#06070d", COLORS["gold"], 0.04 + i * 0.05)
            canvas.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=shade,
                               outline="", tags="star")
        for st in self._stars:
            st["phase"] += st["speed"]
            tw = (math.sin(st["phase"]) + 1) / 2
            shade = _mix("#1b2236", "#dfe7ff", tw)
            r = st["r"]
            canvas.create_oval(st["x"] - r, st["y"] - r, st["x"] + r, st["y"] + r,
                               fill=shade, outline="", tags="star")
        canvas.tag_lower("star")
        self._title_after = canvas.after(50, self._animate_title)

    def _hide_start_screen(self):
        self._title_anim_running = False
        if self._title_after:
            try:
                self.title_canvas.after_cancel(self._title_after)
            except Exception:
                pass
            self._title_after = None
        if self.start_overlay and self.start_overlay.winfo_exists():
            self.start_overlay.destroy()
        self.start_overlay = None

    def _start_from_title(self):
        self.open_new_game_window()

    def _continue_from_title(self):
        self.open_load_window()

    # ============================================================ NEW GAME
    def start_new_game(self):
        if self.game.player and not self.game.finished:
            if not messagebox.askyesno("New Game", "Start a new game? Unsaved progress will be lost."):
                return
        self.open_new_game_window()

    def open_new_game_window(self):
        win = tk.Toplevel(self.root)
        win.title("Create Your Character")
        win.geometry("560x600")
        win.resizable(False, False)
        win.configure(bg=COLORS["panel"])
        win.transient(self.root)
        win.grab_set()

        tk.Label(win, text="Create Your Character", bg=COLORS["panel"], fg=COLORS["text"],
                 font=(TITLE_FONT, 18, "bold")).pack(pady=(18, 4))

        name_frame = tk.Frame(win, bg=COLORS["panel"])
        name_frame.pack(fill="x", padx=28, pady=(8, 4))
        tk.Label(name_frame, text="Name", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=(UI_FONT, 10)).pack(anchor="w")
        name_entry = tk.Entry(name_frame, font=(UI_FONT, 12), bg=COLORS["panel_2"],
                              fg=COLORS["text"], insertbackground=COLORS["accent"], relief="flat")
        name_entry.pack(fill="x", ipady=6)
        name_entry.insert(0, "Adventurer")

        tk.Label(win, text="Class", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=(UI_FONT, 10)).pack(anchor="w", padx=28, pady=(14, 4))
        class_var = tk.StringVar(value="warrior")
        class_row = tk.Frame(win, bg=COLORS["panel"])
        class_row.pack(fill="x", padx=24)
        desc_label = tk.Label(win, text="", bg=COLORS["panel_2"], fg=COLORS["muted"],
                              font=(UI_FONT, 9), wraplength=480, justify="left",
                              padx=12, pady=10)

        def update_desc(*_):
            cls = class_var.get()
            d = CLASS_DATA[cls]
            spells = ", ".join(d["spells"]) if d["spells"] else "none"
            txt = (f"{CLASS_FLAVOR.get(cls, d['description'])}\n\n"
                   f"HP {d['hp']}   ATK {d['attack']}   DEF {d['defense']}   "
                   f"Mana {d['mana']}   Gold {d['gold']}\n"
                   f"Ability: {d['ability']} — {d['ability_desc']}\n"
                   f"Spells: {spells}\n"
                   f"Starting gear: {', '.join(d['inventory'])}")
            desc_label.config(text=txt)

        for cls_name in CLASS_DATA:
            rb = tk.Radiobutton(class_row, text=cls_name.title(), variable=class_var,
                                value=cls_name, bg=COLORS["panel_3"], fg=COLORS["text"],
                                selectcolor=COLORS["accent"], indicatoron=False,
                                width=12, pady=8, font=(UI_FONT, 10, "bold"),
                                activebackground=COLORS["panel_3"], relief="flat", bd=0,
                                command=update_desc)
            rb.pack(side="left", expand=True, fill="x", padx=3)
        desc_label.pack(fill="x", padx=28, pady=(10, 8))
        update_desc()

        tk.Label(win, text="Difficulty", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=(UI_FONT, 10)).pack(anchor="w", padx=28, pady=(8, 4))
        diff_var = tk.StringVar(value="normal")
        diff_row = tk.Frame(win, bg=COLORS["panel"])
        diff_row.pack(fill="x", padx=24)
        diffs = [("story", "Story", "Relaxed combat, more loot"),
                 ("normal", "Normal", "A balanced challenge"),
                 ("hard", "Hard", "Tougher foes, less loot")]
        for val, label, tip in diffs:
            rb = tk.Radiobutton(diff_row, text=label, variable=diff_var, value=val,
                                bg=COLORS["panel_3"], fg=COLORS["text"],
                                selectcolor=COLORS["accent_2"], indicatoron=False,
                                width=12, pady=7, font=(UI_FONT, 10, "bold"),
                                activebackground=COLORS["panel_3"], relief="flat", bd=0)
            rb.pack(side="left", expand=True, fill="x", padx=3)
            Tooltip(rb, tip)

        def confirm():
            name = name_entry.get().strip() or "Adventurer"
            self.game.new_game(name, class_var.get(), diff_var.get())
            win.destroy()
            self._hide_start_screen()
            self.clear_output()
            self.prev = {}
            self._write_segments_instant([
                (f"✦  {name} the {class_var.get().title()} begins their quest.\n", "good"),
                (f"Difficulty: {diff_var.get().title()}\n\n", "muted"),
            ])
            self.write_multiline(self.game.look())
            self.refresh_ui(initial=True)
            self.command_entry.focus_set()

        self.make_button(win, "Begin Adventure", confirm, bg=COLORS["accent"],
                         fg="#0a0c12", width=22, font_size=11).pack(pady=(14, 16))
        name_entry.focus_set()
        win.bind("<Return>", lambda e: confirm())

    # ============================================================ SAVE / LOAD
    CLASS_TINTS = {"warrior": "#d98c59", "rogue": "#73d999", "mage": "#8ca6ff"}

    def _save_rows(self, win, saves, mode, refresh_cb):
        """Card-style save rows: medallion, name, class, date — no slot ids."""
        import datetime
        outer, frame = self._scroll_area(win, height=250)
        outer.pack(fill="both", expand=True, padx=16, pady=(8, 4))
        if not saves:
            tk.Label(frame, text="No adventures saved yet.", bg=COLORS["panel"],
                     fg=COLORS["muted"], font=(UI_FONT, 11)).pack(pady=40)
            return
        for s in saves:
            row = tk.Frame(frame, bg=COLORS["panel_2"],
                           highlightbackground=COLORS["border_soft"],
                           highlightthickness=1)
            row.pack(fill="x", pady=3, padx=(0, 6))

            tint = self.CLASS_TINTS.get(s["class_name"].lower(), COLORS["accent"])
            med = tk.Canvas(row, width=40, height=40, bg=COLORS["panel_2"],
                            highlightthickness=0)
            med.create_oval(4, 4, 36, 36, fill=_mix(tint, COLORS["panel"], 0.72),
                            outline=tint)
            med.create_text(20, 20, text=s["class_name"][:1].upper(), fill=tint,
                            font=(UI_FONT, 13, "bold"))
            med.pack(side="left", padx=(10, 8), pady=8)

            info = tk.Frame(row, bg=COLORS["panel_2"])
            info.pack(side="left", fill="x", expand=True, pady=8)
            title = f"{s['name']}  ·  Lv {s['level']} {s['class_name']}"
            if s.get("ending"):
                title += f"   [{s['ending']}]"
            tk.Label(info, text=title, bg=COLORS["panel_2"], fg=COLORS["text"],
                     font=(UI_FONT, 10, "bold"), anchor="w").pack(fill="x")
            when = ""
            if s.get("timestamp"):
                when = datetime.datetime.fromtimestamp(
                    s["timestamp"]).strftime("%b %d, %H:%M")
            tk.Label(info, text=when, bg=COLORS["panel_2"], fg=COLORS["muted"],
                     font=(UI_FONT, 8), anchor="w").pack(fill="x")

            btns = tk.Frame(row, bg=COLORS["panel_2"])
            btns.pack(side="right", padx=10)
            slot = s["slot"]
            if mode == "load":
                self.make_button(btns, "Load",
                                 lambda sl=slot: self._do_load_slot(sl, win),
                                 bg=COLORS["accent"], fg="#0a0c12").pack(
                    side="left", padx=3)
            else:
                self.make_button(btns, "Overwrite",
                                 lambda sl=slot: self._do_save_slot(sl, win, refresh_cb),
                                 bg=COLORS["accent"], fg="#0a0c12").pack(
                    side="left", padx=3)

            def do_delete(sl=slot, nm=s["name"]):
                if messagebox.askyesno("Delete Save",
                                       f"Delete {nm}'s adventure? This cannot be undone."):
                    self.game.delete_slot(sl)
                    win.destroy()
                    refresh_cb()
            self.make_button(btns, "Delete", do_delete,
                             bg="#5a2e2e").pack(side="left", padx=3)

    def _do_save_slot(self, slot, win, refresh_cb):
        self.game.save(slot)
        self._dirty = False
        self.toasts.show("Game saved.", COLORS["good"])
        win.destroy()

    def _do_load_slot(self, slot, win):
        win.destroy()
        result = self.game.process_command(f"load {slot}")
        self._hide_start_screen()
        if result:
            self.clear_output()
            self.prev = {}
            self.write_multiline("Your tale resumes.", animate=False)
            self.write_multiline(result, animate=False)
        self.refresh_ui(initial=True)
        self.command_entry.focus_set()

    def open_save_window(self):
        if not self.game.player:
            messagebox.showinfo("Save", "Start a game before saving.")
            return
        win = self._modal("Save Game", 500, 420)
        tk.Label(win, text="Save Game", bg=COLORS["panel"], fg=COLORS["text"],
                 font=(TITLE_FONT, 14, "bold")).pack(pady=(14, 2))
        tk.Label(win, text="Overwrite an old save or create a new one.",
                 bg=COLORS["panel"], fg=COLORS["muted"],
                 font=(UI_FONT, 9)).pack()
        self._save_rows(win, self.game.get_saves(), "save", self.open_save_window)

        def save_new():
            import time as _t
            self.game.save(f"save_{int(_t.time())}")
            self._dirty = False
            self.toasts.show("Game saved.", COLORS["good"])
            win.destroy()
        self.make_button(win, "Save to New Slot", save_new, bg=COLORS["accent"],
                         fg="#0a0c12", width=22).pack(pady=(4, 14))

    def open_load_window(self):
        win = self._modal("Load Game", 500, 400)
        tk.Label(win, text="Load Game", bg=COLORS["panel"], fg=COLORS["text"],
                 font=(TITLE_FONT, 14, "bold")).pack(pady=(14, 2))
        tk.Label(win, text="Pick up where you left off.",
                 bg=COLORS["panel"], fg=COLORS["muted"],
                 font=(UI_FONT, 9)).pack()
        self._save_rows(win, self.game.get_saves(), "load", self.open_load_window)
        tk.Frame(win, bg=COLORS["panel"], height=8).pack()

    def _modal(self, title, w, h):
        win = tk.Toplevel(self.root)
        win.title(title)
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        win.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        win.resizable(False, False)
        win.configure(bg=COLORS["panel"])
        win.transient(self.root)
        win.grab_set()
        win.bind("<Escape>", lambda e: win.destroy())
        enable_dark_titlebar(win)
        return win

    def _scroll_area(self, parent, height=300):
        """Scrollable dark area with a visible scrollbar + mousewheel."""
        outer = tk.Frame(parent, bg=COLORS["panel"])
        canvas = tk.Canvas(outer, bg=COLORS["panel"], highlightthickness=0,
                           height=height)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        inner = tk.Frame(canvas, bg=COLORS["panel"])
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfig(win_id, width=e.width))

        def _wheel(e):
            canvas.yview_scroll(int(-e.delta / 120), "units")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", _wheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        return outer, inner

    # ============================================================ OVERLAYS
    def show_achievements(self):
        win = self._modal("Achievements", 460, 480)
        tk.Label(win, text="★  Achievements", bg=COLORS["panel"], fg=COLORS["gold"],
                 font=(TITLE_FONT, 15, "bold")).pack(pady=(14, 4))
        unlocked = sum(1 for k in ACHIEVEMENT_DEFS if self.game.achievements.get(k))
        tk.Label(win, text=f"{unlocked} / {len(ACHIEVEMENT_DEFS)} unlocked",
                 bg=COLORS["panel"], fg=COLORS["muted"], font=(UI_FONT, 10)).pack()
        outer, frame = self._scroll_area(win, height=360)
        outer.pack(fill="both", expand=True, padx=16, pady=12)
        for key, desc in ACHIEVEMENT_DEFS.items():
            got = self.game.achievements.get(key)
            row = tk.Frame(frame, bg=COLORS["panel_2"] if got else COLORS["panel"],
                           highlightbackground=COLORS["border_soft"], highlightthickness=1)
            row.pack(fill="x", pady=2, padx=(0, 6))
            icon = "★" if got else "☆"
            tk.Label(row, text=icon, bg=row["bg"], fg=COLORS["gold"] if got else COLORS["muted"],
                     font=(UI_FONT, 12)).pack(side="left", padx=8, pady=6)
            name, _, detail = desc.partition(" - ")
            tk.Label(row, text=name, bg=row["bg"], fg=COLORS["text"] if got else COLORS["muted"],
                     font=(UI_FONT, 10, "bold")).pack(side="left")
            tk.Label(row, text="  " + detail, bg=row["bg"], fg=COLORS["muted"],
                     font=(UI_FONT, 9)).pack(side="left")

    def show_how_to_play(self):
        win = self._modal("How to Play", 560, 560)
        tk.Label(win, text="❖  How to Play", bg=COLORS["panel"], fg=COLORS["accent"],
                 font=(TITLE_FONT, 16, "bold")).pack(pady=(14, 8))
        txt = tk.Text(win, wrap="word", font=(UI_FONT, 10), bg=COLORS["panel_2"],
                      fg=COLORS["text"], relief="flat", padx=14, pady=12, height=24)
        txt.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        guide = (
            "THE GOAL\n"
            "  Recover the stolen Moon Relic and decide its fate. Four endings await:\n"
            "  return it (Hero), sell it (Greed), claim its power (Power), or lay it\n"
            "  to rest with the Hermit (Cleanse).\n\n"
            "GETTING STARTED\n"
            "  1. Talk to Elder Rowan in the Village Square and ask about the relic.\n"
            "  2. Visit Mira's shop and Bram's smithy to gear up.\n"
            "  3. Head north through the forest toward the caves.\n\n"
            "MOVING & ACTING\n"
            "  - Use the compass (N/S/E/W) or type 'north', 'go east', etc.\n"
            "  - Click a side-panel button, or type the command in the log.\n"
            "  - 'look', 'search' (find secrets), 'rest' (recover), 'talk', 'shop'.\n\n"
            "COMBAT\n"
            "  - Select a target in the Combat panel, then Attack / cast a spell.\n"
            "  - Defend to reduce damage; use your class Ability for an edge.\n"
            "  - Throw a Throwing Knife / Fire Bomb, poison a foe with a Venom Vial,\n"
            "    or escape with a Smoke Bomb (use them from the Inventory panel).\n"
            "  - Watch the enemy's INTENT to plan your turn.\n\n"
            "GROWING STRONGER\n"
            "  - Win fights for XP, gold and loot. Level up to raise your stats.\n"
            "  - Mages learn new spells as they level; the Priest and Hermit teach more.\n"
            "  - Reforge a weapon at Bram's smithy for permanent attack.\n\n"
            "SHORTCUTS\n"
            "  Ctrl+N new game   Ctrl+S save   Ctrl+L load   F1 help\n"
            "  1-4 pick dialogue   double-click items   Up/Down recall commands\n"
        )
        txt.insert("1.0", guide)
        txt.configure(state="disabled")
        self.make_button(win, "Got it", win.destroy, bg=COLORS["accent"],
                         fg="#0a0c12", width=12).pack(pady=(0, 12))

    def _modal_bar(self, parent, current, maximum, color, label, gradient=False):
        bar = AnimatedBar(parent, height=18, color=color, gradient=gradient)
        bar.canvas.configure(width=300)
        bar.canvas.pack(fill="x", pady=(2, 6))
        bar.set(current, maximum, label)
        return bar

    def _sheet_heading(self, parent, text):
        tk.Label(parent, text=text.upper(), bg=COLORS["panel"],
                 fg=COLORS["accent"], font=(UI_FONT, 9, "bold"),
                 anchor="w").pack(fill="x", pady=(14, 4))

    def _sheet_card(self, parent, accent=None):
        card = tk.Frame(parent, bg=COLORS["panel_2"],
                        highlightbackground=accent or COLORS["border_soft"],
                        highlightthickness=1)
        card.pack(fill="x", pady=3)
        return card

    def show_character_modal(self):
        """The full sheet: what you are, what you can do, what's coming.

        Scrollable by construction -- this view only grows as the game does.
        """
        if not self.game.player:
            self.toasts.show("Start a game first.", COLORS["warning"])
            return
        p = self.game.player
        win = self._modal("Character", 520, 700)
        win.grid_columnconfigure(0, weight=1)

        # --- fixed header
        head = tk.Frame(win, bg=COLORS["panel"], padx=20, pady=14)
        head.pack(fill="x")
        tk.Label(head, text=p.name, bg=COLORS["panel"], fg=COLORS["text"],
                 font=(TITLE_FONT, 18, "bold"), anchor="w").pack(fill="x")
        tk.Label(head, text=f"{p.class_name}  ·  {p.difficulty.title()} mode  ·  "
                            f"Level {p.level}",
                 bg=COLORS["panel"], fg=COLORS["accent"],
                 font=(UI_FONT, 10, "bold"), anchor="w").pack(fill="x")

        outer, body = self._scroll_area(win, height=520)
        outer.pack(fill="both", expand=True, padx=(20, 6))

        # --- vitals
        self._modal_bar(body, p.hp, p.max_hp, COLORS["hp"],
                        f"HP  {p.hp} / {p.max_hp}", gradient=True)
        if p.max_mana > 0:
            self._modal_bar(body, p.mana, p.max_mana, COLORS["mana"],
                            f"Mana  {p.mana} / {p.max_mana}")
        self._modal_bar(body, p.xp, p.next_xp, COLORS["xp"],
                        f"XP  {p.xp} / {p.next_xp}   ·   "
                        f"{max(0, p.next_xp - p.xp)} to level {p.level + 1}")

        # --- the numbers that actually drive combat, spelled out
        self._sheet_heading(body, "Combat stats")
        stats = [
            ("Attack", str(p.attack), COLORS["text"],
             "Base power behind every swing"),
            ("Defense", str(p.defense), COLORS["text"],
             "Flat damage shaved off each hit you take"),
            ("Crit chance", f"{int(p.crit_chance * 100)}%", COLORS["warning"],
             "Odds a blow lands critical"),
            ("Crit damage", f"×{p.crit_mult:g}", COLORS["warning"],
             "Multiplier applied on a crit"),
            ("Accuracy", f"{int(p.accuracy * 100)}%", COLORS["accent_2"],
             "Odds you connect before dodge"),
            ("Dodge", f"{int(p.dodge * 100)}%", COLORS["accent_2"],
             "Odds you slip an incoming blow"),
        ]
        grid = tk.Frame(body, bg=COLORS["panel"])
        grid.pack(fill="x")
        for i in range(3):
            grid.grid_columnconfigure(i, weight=1)
        for i, (lbl, val, col, tip) in enumerate(stats):
            cell = tk.Frame(grid, bg=COLORS["panel_2"], padx=10, pady=8)
            cell.grid(row=i // 3, column=i % 3, padx=3, pady=3, sticky="ew")
            tk.Label(cell, text=val, bg=COLORS["panel_2"], fg=col,
                     font=(UI_FONT, 14, "bold")).pack()
            tk.Label(cell, text=lbl, bg=COLORS["panel_2"], fg=COLORS["muted"],
                     font=(UI_FONT, 8)).pack()
            Tooltip(cell, tip)

        # --- transformation
        info = self.game.transform_info()
        if info:
            self._sheet_heading(body, "Transformation")
            card = self._sheet_card(body, accent=info["color"])
            top = tk.Frame(card, bg=COLORS["panel_2"])
            top.pack(fill="x", padx=12, pady=(10, 2))
            tk.Label(top, text=info["glyph"], bg=COLORS["panel_2"],
                     fg=info["color"], font=(UI_FONT, 16)).pack(side="left",
                                                                padx=(0, 8))
            tk.Label(top, text=info["name"], bg=COLORS["panel_2"],
                     fg=info["color"], font=(UI_FONT, 12, "bold")).pack(side="left")
            pct = int(self.game.charge_ratio() * 100)
            state = (f"ACTIVE · {p.transform_turns} turns left"
                     if self.game.is_transformed()
                     else ("READY" if pct >= 100 else f"{pct}% charged"))
            tk.Label(top, text=state, bg=COLORS["panel_2"],
                     fg=COLORS["gold"] if pct >= 100 else COLORS["muted"],
                     font=(UI_FONT, 9, "bold")).pack(side="right")
            tk.Label(card, text=info["blurb"], bg=COLORS["panel_2"],
                     fg=COLORS["text"], font=(UI_FONT, 9, "italic"),
                     anchor="w", justify="left", wraplength=380).pack(
                fill="x", padx=12, pady=(2, 4))
            tk.Label(card, text=info["perks"], bg=COLORS["panel_2"],
                     fg=COLORS["accent_2"], font=(UI_FONT, 9), anchor="w",
                     justify="left", wraplength=380).pack(fill="x", padx=12)
            tk.Label(card,
                     text=f"Charges as you land and take blows. "
                          f"Lasts {self.game.TRANSFORM_DURATION} turns.",
                     bg=COLORS["panel_2"], fg=COLORS["muted"],
                     font=(UI_FONT, 8), anchor="w", justify="left",
                     wraplength=380).pack(fill="x", padx=12, pady=(2, 10))

        # --- class ability
        cdata = CLASS_DATA.get(p.class_name.lower(), {})
        if cdata.get("ability"):
            self._sheet_heading(body, "Class ability")
            card = self._sheet_card(body)
            row = tk.Frame(card, bg=COLORS["panel_2"])
            row.pack(fill="x", padx=12, pady=(10, 2))
            tk.Label(row, text=cdata["ability"], bg=COLORS["panel_2"],
                     fg=COLORS["text"], font=(UI_FONT, 11, "bold")).pack(side="left")
            cd = p.ability_cooldown
            tk.Label(row, text=(f"{cd} turns to recharge" if cd
                                else "Ready"),
                     bg=COLORS["panel_2"],
                     fg=COLORS["muted"] if cd else COLORS["accent_2"],
                     font=(UI_FONT, 9, "bold")).pack(side="right")
            tk.Label(card, text=cdata.get("ability_desc", ""),
                     bg=COLORS["panel_2"], fg=COLORS["muted"],
                     font=(UI_FONT, 9), anchor="w", justify="left",
                     wraplength=380).pack(fill="x", padx=12)
            every = self.game.ABILITY_COOLDOWN.get(p.class_name.lower(), 3)
            tk.Label(card, text=f"Usable once every {every} turns.",
                     bg=COLORS["panel_2"], fg=COLORS["muted"],
                     font=(UI_FONT, 8), anchor="w").pack(fill="x", padx=12,
                                                         pady=(2, 10))

        # --- the road ahead: earned vs still to come
        rows = self.game.class_progression()
        if rows:
            self._sheet_heading(body, "The road ahead")
            for lvl, title, detail, earned in rows:
                card = tk.Frame(body, bg=COLORS["panel_2"] if earned
                                else COLORS["panel"],
                                highlightbackground=COLORS["border_soft"],
                                highlightthickness=1)
                card.pack(fill="x", pady=2)
                r = tk.Frame(card, bg=card["bg"])
                r.pack(fill="x", padx=10, pady=6)
                badge = tk.Label(r, text=f"Lv {lvl}", bg=card["bg"],
                                 fg=COLORS["accent"] if earned else COLORS["muted"],
                                 font=(UI_FONT, 8, "bold"), width=5)
                badge.pack(side="left")
                tk.Label(r, text="✓" if earned else "🔒", bg=card["bg"],
                         fg=COLORS["accent_2"] if earned else COLORS["muted"],
                         font=(UI_FONT, 9)).pack(side="left", padx=(0, 8))
                mid = tk.Frame(r, bg=card["bg"])
                mid.pack(side="left", fill="x", expand=True)
                tk.Label(mid, text=title, bg=card["bg"],
                         fg=COLORS["text"] if earned else COLORS["muted"],
                         font=(UI_FONT, 10, "bold"), anchor="w").pack(fill="x")
                if detail:
                    tk.Label(mid, text=detail, bg=card["bg"], fg=COLORS["muted"],
                             font=(UI_FONT, 8), anchor="w", justify="left",
                             wraplength=280).pack(fill="x")

        # --- equipment
        self._sheet_heading(body, "Equipment")
        for slot_label, item_id in [("Weapon", p.weapon), ("Armor", p.armor),
                                    ("Trinket", p.accessory)]:
            name = self.game.item_name(item_id) if item_id else "None"
            extra = ""
            if item_id:
                it = self.game.items.get(item_id, {})
                bits = [f"+{it[k]} {lab}" for k, lab in
                        [("attack_bonus", "ATK"), ("defense_bonus", "DEF"),
                         ("hp_bonus", "HP"), ("mana_bonus", "Mana")] if it.get(k)]
                extra = ("   " + ", ".join(bits)) if bits else ""
            tk.Label(body, text=f"  {slot_label}:  {name}{extra}",
                     bg=COLORS["panel"],
                     fg=COLORS["text"] if item_id else COLORS["muted"],
                     font=(UI_FONT, 9), anchor="w").pack(fill="x")

        # --- spells, with mastery
        if p.spells:
            self._sheet_heading(body, "Spells")
            for s in p.spells:
                name, glyph, what, effect = self.SPELL_INFO.get(
                    s, (s.replace("_", " ").title(), "✦",
                        SPELLS.get(s, {}).get("desc", ""), ""))
                rank = self.game.spell_rank(s)
                into, need = self.game.spell_rank_progress(s)
                card = self._sheet_card(body)
                r = tk.Frame(card, bg=COLORS["panel_2"])
                r.pack(fill="x", padx=12, pady=(8, 2))
                tk.Label(r, text=f"{glyph}  {name}", bg=COLORS["panel_2"],
                         fg=COLORS["text"], font=(UI_FONT, 10, "bold")).pack(
                    side="left")
                tk.Label(r, text=f"RANK {self.game.RANK_NUMERAL[rank]}",
                         bg=COLORS["panel_2"],
                         fg=COLORS["gold"] if rank > 1 else COLORS["muted"],
                         font=(UI_FONT, 8, "bold")).pack(side="right")
                sub = tk.Frame(card, bg=COLORS["panel_2"])
                sub.pack(fill="x", padx=12, pady=(0, 8))
                tk.Label(sub, text=f"{what}  ·  {self.game.spell_cost(s)} mana",
                         bg=COLORS["panel_2"], fg=COLORS["muted"],
                         font=(UI_FONT, 8)).pack(side="left")
                tk.Label(sub, text=(f"{into}/{need} casts to next rank"
                                    if need else "Mastered"),
                         bg=COLORS["panel_2"],
                         fg=COLORS["muted"] if need else COLORS["gold"],
                         font=(UI_FONT, 8, "italic")).pack(side="right")

        # --- perks already earned (warrior/rogue have no spell list to show)
        perks = p.flags.get("perks", [])
        if perks:
            self._sheet_heading(body, "Perks earned")
            tk.Label(body, text="   ·  " + "\n   ·  ".join(perks),
                     bg=COLORS["panel"], fg=COLORS["accent_2"],
                     font=(UI_FONT, 9), anchor="w", justify="left").pack(fill="x")

        # --- status
        if p.status_effects:
            self._sheet_heading(body, "Status")
            chips = tk.Frame(body, bg=COLORS["panel"])
            chips.pack(fill="x")
            for effect, turns in p.status_effects.items():
                tk.Label(chips, text=f" {effect} ({turns}) ",
                         bg=COLORS["panel_2"], fg=COLORS["warning"],
                         font=(UI_FONT, 8, "bold")).pack(side="left", padx=2)

        # --- run so far
        self._sheet_heading(body, "This run")
        info_rows = [
            ("Enemies defeated", p.enemies_defeated),
            ("Gold collected", p.gold_collected),
            ("Rooms discovered",
             f"{len(p.rooms_visited)} / {len(self.game.base_rooms)}"),
            ("Actions taken", p.actions_taken),
            ("Camp supplies", f"{p.rest_charges} / {self.game.MAX_REST_CHARGES}"),
        ]
        for lbl, val in info_rows:
            r = tk.Frame(body, bg=COLORS["panel"])
            r.pack(fill="x", pady=1)
            tk.Label(r, text=lbl, bg=COLORS["panel"], fg=COLORS["muted"],
                     font=(UI_FONT, 9), anchor="w").pack(side="left")
            tk.Label(r, text=str(val), bg=COLORS["panel"], fg=COLORS["text"],
                     font=(UI_FONT, 9, "bold"), anchor="e").pack(side="right")

        tk.Frame(body, bg=COLORS["panel"], height=8).pack()

        self.make_button(win, "Close", win.destroy, bg=COLORS["panel_3"],
                         width=12).pack(pady=12)

    def show_journal_modal(self):
        if not self.game.player:
            self.toasts.show("Start a game first.", COLORS["warning"])
            return
        p = self.game.player
        win = self._modal("Quest Journal", 480, 560)
        tk.Label(win, text="Quest Journal", bg=COLORS["panel"], fg=COLORS["gold"],
                 font=(TITLE_FONT, 16, "bold")).pack(pady=(14, 8))
        body = tk.Frame(win, bg=COLORS["panel"], padx=18)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=1)

        row = 0
        for quest_id, quest in self.game.quests.items():
            status, col = self._quest_status(quest_id, p)
            card = tk.Frame(body, bg=COLORS["panel_2"], padx=12, pady=8,
                            highlightbackground=COLORS["border_soft"], highlightthickness=1)
            card.grid(row=row, column=0, sticky="ew", pady=4)
            card.grid_columnconfigure(0, weight=1)
            head = tk.Frame(card, bg=COLORS["panel_2"])
            head.grid(sticky="ew")
            head.grid_columnconfigure(0, weight=1)
            tk.Label(head, text=quest["title"], bg=COLORS["panel_2"], fg=COLORS["text"],
                     font=(UI_FONT, 11, "bold"), anchor="w").grid(row=0, column=0, sticky="w")
            tk.Label(head, text=status, bg=COLORS["panel_2"], fg=col,
                     font=(UI_FONT, 9, "bold")).grid(row=0, column=1, sticky="e")
            tk.Label(card, text=quest["objective"], bg=COLORS["panel_2"], fg=COLORS["muted"],
                     font=(UI_FONT, 9), anchor="w", wraplength=420, justify="left").grid(sticky="ew", pady=(2, 0))
            row += 1

        notes = p.flags.get("journal_discovered", [])
        if notes:
            tk.Label(body, text="Notes & Discoveries", bg=COLORS["panel"], fg=COLORS["accent"],
                     font=(UI_FONT, 10, "bold")).grid(sticky="w", pady=(12, 2))
            for note in notes:
                tk.Label(body, text=f"  • {note}", bg=COLORS["panel"], fg=COLORS["text"],
                         font=(UI_FONT, 9), anchor="w", wraplength=430,
                         justify="left").grid(sticky="ew")
            row += 1

        tk.Label(body, text="Possible Endings", bg=COLORS["panel"], fg=COLORS["accent"],
                 font=(UI_FONT, 10, "bold")).grid(sticky="w", pady=(12, 2))
        for ending in self.game.quests.get("moon_relic", {}).get("endings", []):
            tk.Label(body, text=f"  • {ending}", bg=COLORS["panel"], fg=COLORS["muted"],
                     font=(UI_FONT, 9), anchor="w", wraplength=430,
                     justify="left").grid(sticky="ew")

        self.make_button(win, "Close", win.destroy, bg=COLORS["panel_3"],
                         width=12).pack(pady=12)

    def _quest_status(self, quest_id, p):
        if self.game.ending:
            if quest_id == "moon_relic":
                return self.game.ending, COLORS["gold"]
        if quest_id == "moon_relic":
            if p.flags.get("relic_found"):
                return "Relic recovered", COLORS["warning"]
            if p.flags.get("quest_started"):
                return "Active", COLORS["good"]
            return "Not started", COLORS["muted"]
        if quest_id == "spider_hunt":
            if p.flags.get("spider_bounty_paid"):
                return "Complete", COLORS["gold"]
            if p.flags.get("spiders_cleared"):
                return "Bounty ready", COLORS["warning"]
            return "Available", COLORS["muted"]
        if quest_id == "frostfall":
            if "frost_brand" in p.inventory or p.weapon == "frost_brand":
                return "Complete", COLORS["gold"]
            return "Available", COLORS["muted"]
        return "Available", COLORS["muted"]

    def show_hint_toast(self):
        if not self.game.player:
            self.toasts.show("Start a game first.", COLORS["warning"])
            return
        hint = self.game.hint_text().replace("Hint: ", "")
        self.toasts.show(f"✦  {hint}", COLORS["warning"], 4200)

    # ============================================================ COMMAND FLOW
    def on_enter(self, _):
        self.on_send()

    def on_send(self):
        command = self.command_entry.get().strip()
        if command:
            self.command_history.append(command)
            self.history_index = -1
            self.command_entry.delete(0, tk.END)
            self.run_command(command)

    def run_command(self, command):
        if self._replaying:
            return  # the current turn is still playing out
        if not self.game.player and command not in ("help",):
            self.toasts.show("Start or load a game first.", COLORS["warning"])
            return
        self._flush_typewriter()
        self.write_line(f"› {command}", "player")
        result = self.game.process_command(command)
        if result == "__QUIT__":
            self.confirm_quit()
            return
        if result:
            self.write_multiline(result)
        if self.game.player and command.split()[0] not in ("save", "load", "help"):
            self._dirty = True
        # Route the trailing blank line through the SAME queue so it cannot
        # race ahead of the still-animating typewriter text.
        self.write_multiline("")
        events = self.game.drain_events()
        paced_types = {"damage", "player_hurt", "miss", "enemy_defeated",
                       "telegraph", "heal", "combat_end"}
        if any(e.type in paced_types for e in events):
            self._replay_events(events)
        else:
            for e in events:
                handler = self._event_handlers.get(e.type)
                if handler:
                    handler(e)
            self.refresh_ui()

    def _dispatch_events(self):
        """Drain the engine's event queue and route each event to a feedback
        handler (sound effects, screen shake, toasts)."""
        handlers = getattr(self, "_event_handlers", {})
        for event in self.game.drain_events():
            handler = handlers.get(event.type)
            if handler:
                handler(event)

    def _register_event_handlers(self):
        return {
            ev.SFX: lambda e: self.audio.play_sfx(e.get("name")),
            ev.PLAYER_HURT: lambda e: self._shake(4 if e.get("crit") else 2),
            ev.TELEGRAPH: lambda e: self.toasts.show(
                f"⚠ {e.get('name')} winds up {e.get('skill')}!", COLORS["warning"]),
            ev.LEVEL_UP: self._on_level_up_instant,
            ev.LOOT: lambda e: self.audio.play_sfx("loot"),
            ev.GOLD: lambda e: self.audio.play_sfx("gold"),
            ev.ENEMY_DEFEATED: lambda e: self.audio.play_sfx("enemy_defeated"),
            ev.COMBAT_START: self._on_combat_start,
            ev.ENDING: lambda e: self.audio.play_sfx(
                "defeat" if e.get("ending") == "Defeat" else "victory"),
        }

    def _on_combat_start(self, e):
        self.audio.play_sfx("telegraph")
        self._new_fight()
        names = " & ".join(en.name for en in self.game.active_enemies[:3])
        plural = "" if len(self.game.active_enemies) == 1 else ""
        dfx.combat_banner(self.root, f"{names} attack{plural}!")

    def _on_level_up_instant(self, e):
        self.audio.play_sfx("level_up")
        dfx.level_up(self.root, e.get("level"), dict(e.data))

    def _new_fight(self):
        self._fight = {"rewards": {"gold": 0, "xp": 0, "loot": []},
                       "defeated": [], "boss": None, "hurt": False,
                       "levels": [], "won": None}

    # ------------------------------------------------- paced combat replay
    def _set_combat_busy(self, busy):
        self._replaying = busy
        state = "disabled" if busy else "normal"
        try:
            for btn in (self.btn_attack, self.btn_defend, self.btn_ability,
                        self.btn_run):
                btn.config(state=state)
            for b in self.spell_buttons:
                b.config(state=state)
        except Exception:
            pass

    def _replay_events(self, events):
        if self._fight is None:
            self._new_fight()
        self._set_combat_busy(True)

        def step(i):
            if i >= len(events):
                self._set_combat_busy(False)
                self.refresh_ui()
                return
            beat = self._play_desktop_event(events[i])
            if beat <= 0:
                step(i + 1)
            else:
                self.root.after(beat, lambda: step(i + 1))
        step(0)

    def _play_desktop_event(self, e):
        """Apply one combat event's feedback; return the beat in ms."""
        t = e.type
        f = self._fight
        p = self.game.player
        if t == "sfx":
            self.audio.play_sfx(e.get("name"))
            return 0
        if t == "cast":
            return 150
        if t == "damage" and e.get("source") == "player":
            idx = e.get("target_id", -1)
            card = self._enemy_cards[idx] if 0 <= idx < len(self._enemy_cards) else None
            crit = e.get("crit")
            if card is not None and card.winfo_exists():
                self._flash_widget(card, "#ffffff")
                self._float_text(card, f"CRIT {e.get('amount')}!" if crit
                                 else f"-{e.get('amount')}",
                                 COLORS["gold"] if crit else COLORS["danger"])
                hp_left = e.get("hp_left")
                if hp_left is not None and idx < len(self.enemy_bars):
                    maxi = getattr(card, "_max_hp", max(1, hp_left))
                    self.enemy_bars[idx].set(hp_left, maxi, f"{hp_left} / {maxi}")
            if crit:
                self._shake(3)
            self._battle_jitter[idx] = 4
            return 500
        if t == "miss":
            if e.get("source") == "player" and self._enemy_cards:
                idx = min(self._selected_enemy_index or 0, len(self._enemy_cards) - 1)
                self._float_text(self._enemy_cards[idx], "MISS", COLORS["muted"])
            else:
                self._float_text(self.hp_bar.canvas, "DODGED", COLORS["accent_2"])
            return 430
        if t == "enemy_defeated":
            f["rewards"]["xp"] += e.get("xp", 0)
            f["defeated"].append((e.get("monster_id"), e.get("name")))
            if e.get("boss"):
                f["boss"] = e.get("name")
            self.audio.play_sfx("enemy_defeated")
            idx = e.get("index", -1)
            if 0 <= idx < len(self._enemy_cards):
                card = self._enemy_cards[idx]
                if card.winfo_exists():
                    self._flash_widget(card, COLORS["danger"])
                    self.root.after(260, lambda c=card: c.winfo_exists()
                                    and c.grid_remove())
            pos = self._battle_pos.get(idx)
            if pos and _HAS_PIL:
                dfx._burst(self.scene_canvas, pos[0], pos[1], COLORS["danger"], n=22)
            if 0 <= idx < len(self._battle_portraits):
                self._battle_portraits[idx] = None
            return 580
        if t == "player_hurt":
            f["hurt"] = True
            self._shake(4 if e.get("crit") else 2)
            self._float_text(self.hp_bar.canvas, f"-{e.get('amount')}",
                             COLORS["danger"])
            hp_left = e.get("hp_left")
            if hp_left is not None and p:
                self.hp_bar.set(hp_left, p.max_hp, f"HP  {hp_left} / {p.max_hp}")
                self.combat_hp_bar.set(hp_left, p.max_hp,
                                       f"You   {hp_left} / {p.max_hp}")
            self._scene_flash = 3
            self.audio.play_sfx("player_hurt")
            return 520
        if t == "heal":
            self._float_text(self.hp_bar.canvas, f"+{e.get('amount')}",
                             COLORS["good"])
            hp_left = e.get("hp_left")
            if hp_left is not None and p:
                self.hp_bar.set(hp_left, p.max_hp, f"HP  {hp_left} / {p.max_hp}")
                self.combat_hp_bar.set(hp_left, p.max_hp,
                                       f"You   {hp_left} / {p.max_hp}")
            return 380
        if t == "telegraph":
            self.toasts.show(f"⚠ {e.get('name')} winds up {e.get('skill')}!",
                             COLORS["warning"])
            self.audio.play_sfx("telegraph")
            return 540
        if t == "level_up":
            f["levels"].append((e.get("level"), dict(e.data)))
            self.audio.play_sfx("level_up")
            return 200
        if t == "spell_rank":
            self.toasts.show(f"✦  {e.get('name')} → Rank "
                             f"{self.game.RANK_NUMERAL[e.get('rank', 2)]}  "
                             f"({e.get('perk')})", COLORS["gold"])
            self._float_text(self.mana_bar.canvas, "RANK UP", COLORS["gold"])
            return 420
        if t == "charge_full":
            self.toasts.show(f"{e.get('glyph', '✦')}  {e.get('name')} is ready — "
                             f"transform!", e.get("color", COLORS["gold"]))
            self._float_text(self.charge_bar.canvas, "READY",
                             e.get("color", COLORS["gold"]))
            return 420
        if t == "transform":
            self._shake(6)
            self._ceremony_open = True

            def _done():
                self._ceremony_open = False
            try:
                dfx.transform(self.root, e.get("name", "Your other form"),
                              e.get("color", COLORS["gold"]),
                              e.get("glyph", "✦"), e.get("blurb", ""),
                              e.get("perks", ""), e.get("turns", 4),
                              on_done=_done)
            except Exception:
                import traceback
                traceback.print_exc()  # the cue is the feature; never hide a break
                self._ceremony_open = False
            return 1200
        if t == "transform_end":
            self.toasts.show(f"{e.get('name')} fades. You are yourself again.",
                             COLORS["muted"])
            return 380
        if t == "loot":
            rarity = self.game.items.get(e.get("item_id"), {}).get("rarity", "common")
            f["rewards"]["loot"].append(
                (e.get("name"), RARITY_COLORS.get(rarity, COLORS["text"])))
            self.audio.play_sfx("loot")
            return 0
        if t == "gold":
            f["rewards"]["gold"] += e.get("amount", 0)
            self.audio.play_sfx("gold")
            return 0
        if t == "combat_end":
            f["won"] = bool(e.get("victory"))
            return 0
        if t == "combat_start":
            self._on_combat_start(e)
            return 700
        if t == "ending":
            self.audio.play_sfx("defeat" if e.get("ending") == "Defeat" else "victory")
            return 0
        return 0

    # -------------------------------------------------------- ceremonies
    def _sync_ceremonies(self, in_combat, finished):
        if finished and self.game.player and not self._ending_shown:
            self._ending_shown = True
            ending = self.game.ending or "The End"
            stats = self.game.run_stats()

            def to_title():
                self._ceremony_open = False
                self.show_start_screen()
            self._ceremony_open = True
            try:
                dfx.ending(self.root, ending, stats, on_done=to_title)
            except Exception:
                import traceback
                traceback.print_exc()  # never fail silently: the UI is the product
                self._ceremony_open = False
                to_title()
        elif (self._prev_in_combat and not in_combat and self._fight
                and not self._ceremony_open and not finished):
            fight, self._fight = self._fight, None
            won = fight["won"] if fight["won"] is not None else bool(fight["defeated"])
            if won:
                self._ceremony_open = True
                p = self.game.player

                def next_level():
                    if fight["levels"]:
                        level, gains = fight["levels"].pop(0)
                        dfx.level_up(self.root, level, gains, on_done=next_level)
                    else:
                        self._ceremony_open = False
                self.audio.play_sfx("victory")
                try:
                    dfx.victory(self.root, fight["rewards"],
                                defeated=fight["defeated"],
                                xp_state=(p.xp, p.next_xp, fight["rewards"]["xp"]),
                                flawless=not fight["hurt"],
                                boss_name=fight["boss"], on_done=next_level)
                except Exception:
                    import traceback
                    traceback.print_exc()
                    self._ceremony_open = False
        self._prev_in_combat = in_combat

    # --------------------------------------------------------- ambient life
    def _set_app_icon(self):
        if not _HAS_PIL:
            return
        path = game_assets.resolve("ui", "app_icon")
        if path:
            try:
                self._icon_photo = ImageTk.PhotoImage(Image.open(path))
                self.root.iconphoto(True, self._icon_photo)
            except Exception:
                pass

    def _ambient_tick(self):
        """One 90ms heartbeat drives: scene drift, low-HP border pulse and
        wind-up card flicker. Cheap, and only does work when there is any."""
        if not self.root.winfo_exists():
            return
        self._ambient_phase += 0.09
        ph = self._ambient_phase
        p = self.game.player
        # Ken Burns drift on the scene art (and battle-layer jitter/flash)
        if p and self._scene_room:
            self._redraw_scene(drift=ph)
            for i in list(self._battle_jitter):
                if self._battle_jitter[i] > 0:
                    self._battle_jitter[i] -= 1
            if self._scene_flash > 0:
                self._scene_flash -= 1
        # low-HP pulse on the log frame border
        try:
            if p and p.max_hp and p.hp / p.max_hp < 0.3 and not self.game.finished:
                blend = 0.5 + 0.5 * math.sin(ph * 2.2)
                self.center_frame.configure(
                    highlightbackground=_mix(COLORS["border_soft"],
                                             COLORS["danger"], 0.25 + 0.55 * blend))
            else:
                self.center_frame.configure(
                    highlightbackground=COLORS["border_soft"])
        except Exception:
            pass
        # wind-up warning flicker
        on = math.sin(ph * 5.0) > 0
        for card in self._windup_cards:
            if card.winfo_exists():
                card.configure(highlightbackground=COLORS["warning"] if on
                               else _mix(COLORS["warning"], COLORS["panel"], 0.6))
        self.root.after(90, self._ambient_tick)

    # ------------------------------------------------------------ scene panel
    def _scene_image(self, room_id):
        if not _HAS_PIL or not room_id:
            return None
        if room_id not in self._scene_cache:
            path = game_assets.resolve("room", room_id)
            try:
                self._scene_cache[room_id] = Image.open(path).convert("RGB") if path else None
            except Exception:
                self._scene_cache[room_id] = None
        return self._scene_cache[room_id]

    def _update_scene(self, room_id):
        if room_id != self._scene_room:
            self._scene_room = room_id
            self._redraw_scene()

    def _redraw_scene(self, drift=None):
        c = getattr(self, "scene_canvas", None)
        if not c or not c.winfo_exists():
            return
        w = max(c.winfo_width(), 10)
        h = max(c.winfo_height(), 10)
        img = self._scene_image(self._scene_room)
        if img is None:
            c.delete("all")
            # coded fallback: quiet night gradient with a moon dot
            for i in range(0, h, 4):
                t = i / h
                shade = _mix("#0b0e1a", "#1a2030", t)
                c.create_rectangle(0, i, w, i + 4, fill=shade, outline="")
            c.create_oval(w - 90, 18, w - 50, 58, fill="#e8eaf2", outline="")
            self._scene_kb = None
            return

        key = (self._scene_room, w, h)
        if not self._scene_kb or self._scene_kb[0] != key:
            # rebuild the oversized scaled image + scrim overlay once per
            # room/size; the drift ticks then only crop + composite.
            margin = 1.08
            scale = max(w * margin / img.width, h * margin / img.height)
            sw, sh = int(img.width * scale) + 1, int(img.height * scale) + 1
            scaled = img.resize((sw, sh), Image.LANCZOS).convert("RGBA")
            strip = 48
            overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            base = (7, 8, 13)
            for i in range(strip):
                alpha = int(210 * ((i / strip) ** 1.6))
                row = Image.new("RGBA", (w, 1), (*base, alpha))
                overlay.paste(row, (0, h - strip + i))
            self._scene_kb = (key, scaled, overlay, sw - w, sh - h)

        _key, scaled, overlay, over_x, over_y = self._scene_kb
        if drift is None:
            ox, oy = over_x // 2, over_y // 2
        else:
            ox = int((0.5 + 0.5 * math.sin(drift * 0.16)) * over_x)
            oy = int((0.5 + 0.5 * math.sin(drift * 0.10 + 1.7)) * over_y)
        cropped = scaled.crop((ox, oy, ox + w, oy + h))
        cropped = Image.alpha_composite(cropped, overlay).convert("RGB")
        self._scene_photo = ImageTk.PhotoImage(cropped)
        c.delete("all")
        c.create_image(0, 0, image=self._scene_photo, anchor="nw")
        room_name = self.game.rooms.get(self._scene_room, {}).get("name", "")
        if room_name:
            c.create_text(16, h - 14, text=room_name, anchor="w",
                          fill="#f2f4fa", font=(UI_FONT, 13, "bold"))
        self._draw_battle_layer(c, w, h)

    def _select_battle_target(self, idx):
        if self._replaying or not self.game.active_enemies:
            return
        self._selected_enemy_index = min(idx, len(self.game.active_enemies) - 1)
        self._render_combat(self.game.player, True, self.game.finished)
        self._redraw_scene(drift=self._ambient_phase)

    def _draw_battle_layer(self, c, w, h):
        """During combat the scene becomes the battlefield: darkened art with
        the enemies' portraits front and center, flinching when struck."""
        enemies = self.game.active_enemies
        if not enemies or not self._battle_portraits:
            self._battle_pos = {}
            return
        c.create_rectangle(0, 0, w, h, fill="#170a10", stipple="gray50",
                           outline="")
        n = len(enemies)
        spacing = 128
        x0 = w / 2 - (n - 1) * spacing / 2
        cy = h * 0.42
        self._battle_pos = {}
        for i, enemy in enumerate(enemies):
            photo = (self._battle_portraits[i]
                     if i < len(self._battle_portraits) else None)
            jx = jy = 0
            if self._battle_jitter.get(i, 0) > 0:
                jx = random.randint(-6, 6)
                jy = random.randint(-4, 4)
            x = x0 + i * spacing
            self._battle_pos[i] = (x, cy)
            if photo:
                if i == (self._selected_enemy_index or 0):
                    c.create_rectangle(x - 52 + jx, cy - 52 + jy,
                                       x + 52 + jx, cy + 52 + jy,
                                       outline=COLORS["danger"], width=2)
                tag = f"foe{i}"
                c.create_image(x + jx, cy + jy, image=photo, tags=(tag,))
                c.tag_bind(tag, "<Button-1>",
                           lambda _e, n=i: self._select_battle_target(n))
            hp_txt = f"{enemy.hp} / {enemy.max_hp}"
            c.create_text(x + jx, cy + 64 + jy, text=enemy.name,
                          fill="#f2f4fa", font=(UI_FONT, 10, "bold"))
            c.create_text(x + jx, cy + 80 + jy, text=hp_txt,
                          fill=COLORS["danger"], font=(UI_FONT, 9))
            if enemy.wind_up > 0:
                c.create_text(x + jx, cy - 64 + jy, text="⚠",
                              fill=COLORS["warning"], font=(UI_FONT, 14, "bold"))
        if self._scene_flash > 0:
            c.create_rectangle(0, 0, w, h, fill=COLORS["danger"],
                               stipple="gray25", outline="")

    # -------------------------------------------------------------- portraits
    def _portrait_photo(self, monster_id, size=52):
        key = (monster_id, size)
        if key not in self._portrait_photos:
            photo = None
            if _HAS_PIL:
                path = game_assets.resolve("portrait", monster_id)
                if path:
                    try:
                        img = Image.open(path).convert("RGB").resize((size, size), Image.LANCZOS)
                        photo = ImageTk.PhotoImage(img)
                    except Exception:
                        photo = None
            self._portrait_photos[key] = photo
        return self._portrait_photos[key]

    # ------------------------------------------------------------ screen shake
    def _shake(self, intensity=2):
        if self._shaking:
            return
        self._shaking = True
        try:
            x0, y0 = self.root.winfo_x(), self.root.winfo_y()
        except Exception:
            self._shaking = False
            return
        seq = [(intensity, 0), (-intensity, intensity), (intensity // 2, -intensity), (0, 0)]

        def step(i):
            if i >= len(seq) or not self.root.winfo_exists():
                self._shaking = False
                if self.root.winfo_exists():
                    self.root.geometry(f"+{x0}+{y0}")
                return
            dx, dy = seq[i]
            self.root.geometry(f"+{x0 + dx}+{y0 + dy}")
            self.root.after(26, lambda: step(i + 1))

        step(0)

    # ------------------------------------------------------------------ music
    def _update_music(self):
        if not self.game.player:
            self.audio.ensure_music("explore")
            return
        boss = any(e.ai_tag == "boss" for e in self.game.active_enemies)
        track = pick_track(self.game.player.location, bool(self.game.active_enemies),
                           boss, self.game.finished,
                           self.game.ending not in (None, "Defeat"))
        if self.game.finished and self.game.ending == "Defeat":
            self.audio.stop_music()
        else:
            self.audio.ensure_music(track)

    def history_up(self, _):
        if self.command_history and self.history_index < len(self.command_history) - 1:
            self.history_index += 1
            self.command_entry.delete(0, tk.END)
            self.command_entry.insert(0, self.command_history[-(self.history_index + 1)])

    def history_down(self, _):
        if self.history_index > 0:
            self.history_index -= 1
            self.command_entry.delete(0, tk.END)
            self.command_entry.insert(0, self.command_history[-(self.history_index + 1)])
        elif self.history_index == 0:
            self.history_index = -1
            self.command_entry.delete(0, tk.END)

    # ----------------------------------------------------------- combat/spells
    def selected_enemy_token(self):
        sel = self._selected_enemy_index
        return str(sel + 1) if sel is not None else None

    def attack_selected_enemy(self):
        token = self.selected_enemy_token()
        self.run_command(f"attack {token}" if token else "attack")

    def use_ability_btn(self):
        token = self.selected_enemy_token()
        self.run_command(f"ability {token}" if token else "ability")

    def cast_spell_btn(self, spell, needs_target):
        token = self.selected_enemy_token()
        if needs_target and token:
            self.run_command(f"cast {spell} {token}")
        else:
            self.run_command(f"cast {spell}")

    # ----------------------------------------------------------- inventory/shop
    def get_selected_inventory_item(self):
        return self._sel_item_id

    def use_selected_inventory_item(self, _=None):
        item = self.get_selected_inventory_item()
        if item:
            self.run_command(f"use {item}")

    def equip_selected_inventory_item(self):
        item = self.get_selected_inventory_item()
        if item:
            self.run_command(f"equip {item}")

    def examine_selected_inventory_item(self):
        item = self.get_selected_inventory_item()
        if item:
            self.run_command(f"examine {item}")

    def _show_inventory_detail(self, _=None):
        item_id = self.get_selected_inventory_item()
        if not item_id:
            self.inv_detail.config(text="Select an item to inspect it.")
            return
        self.inv_detail.config(text=self._item_summary(item_id))

    def quick_choose_dialogue(self, index):
        if isinstance(self.root.focus_get(), tk.Entry):
            return
        options = self.game.dialogue_options() if self.game.player else []
        if index < len(options):
            self.run_command(f"choose {options[index]['key']}")

    def _item_summary(self, item_id):
        item = self.game.items.get(item_id, {})
        parts = []
        for key, label in [("attack_bonus", "ATK"), ("defense_bonus", "DEF"),
                           ("hp_bonus", "HP"), ("mana_bonus", "Mana")]:
            if item.get(key):
                parts.append(f"+{item[key]} {label}")
        if item.get("heal"):
            parts.append(f"heals {item['heal']} HP")
        if item.get("mana_restore"):
            parts.append(f"+{item['mana_restore']} mana")
        if item.get("effect") == "escape":
            parts.append("escape combat")
        if item.get("effect") == "damage":
            lo, hi = item.get("damage", [0, 0])
            parts.append(f"throw: {lo}-{hi} dmg")
        if item.get("effect") == "poison_enemy":
            parts.append("poisons a foe")
        if item.get("effect") == "cure":
            parts.append("cures ailments")
        stat = "  •  ".join(parts)
        desc = item.get("description", "")
        return f"{desc}\n{stat}" if stat else desc

    # ============================================================ OUTPUT / LOG
    def pick_tag_for_line(self, line):
        low = line.lower()
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            return "title"
        if s.startswith("==="):
            return "title"
        if "level up" in low or "you learn" in low or low.startswith("you gain"):
            return "good"
        if "defeated" in low or "found:" in low or low.startswith("you escape") or "+gold" in low:
            return "good"
        if "ending:" in low or "=== run summary" in low:
            return "title"
        if "cast" in low or "firebolt" in low or "frost" in low or "lightning" in low or "drain" in low or "barrier" in low:
            return "magic"
        if "game over" in low or "collapse" in low or "hits you" in low or "damage!" in low or "bars the way" in low:
            return "danger"
        if "damage" in low and "you take" in low:
            return "danger"
        if low.startswith("+") and "gold" in low:
            return "gold"
        if "gold" in low and ("buy" in low or "find" in low or "discount" in low):
            return "gold"
        if "discount" in low or "blessing" in low or low.startswith("objective") or low.startswith("hint:"):
            return "warning"
        if line.startswith("  ") or low.startswith("enemies:") or low.startswith("exits:"):
            return "muted"
        return "system"

    def write_line(self, text, tag="system"):
        self.output.configure(state="normal")
        self.output.insert(tk.END, text + "\n", tag)
        self.output.see(tk.END)
        self.output.configure(state="disabled")

    _CHROME_PREFIXES = ("exits:", "objective:", "hp:", "mana:", "enemies:")

    def _filter_chrome(self, lines):
        """Drop lines the UI already renders (compass, header, bars, dialogue
        buttons) so the log reads as story, not status output."""
        kept = []
        in_dialogue_list = False
        for line in lines:
            low = line.strip().lower()
            if low.startswith("dialogue options:"):
                in_dialogue_list = True
                continue
            if in_dialogue_list:
                if low[:2].strip().rstrip(".").isdigit() or low[:1].isdigit():
                    continue
                in_dialogue_list = False
            if any(low.startswith(pfx) for pfx in self._CHROME_PREFIXES):
                continue
            kept.append(line)
        while kept and kept[0] == "":
            kept.pop(0)
        return kept

    def write_multiline(self, text, animate=True):
        lines = self._filter_chrome(text.splitlines()) or [""]
        segments = [(line + "\n", self.pick_tag_for_line(line))
                    for line in lines]
        if animate and self.typewriter_enabled:
            self._tw_queue.extend(segments)
            if not self._tw_active:
                self._tw_active = True
                self._tw_step()
        else:
            self._write_segments_instant(segments)

    def _write_segments_instant(self, segments):
        self.output.configure(state="normal")
        for text, tag in segments:
            self.output.insert(tk.END, text, tag)
        self.output.see(tk.END)
        self.output.configure(state="disabled")

    def _tw_step(self):
        if not self._tw_buf:
            if not self._tw_queue:
                self._tw_active = False
                return
            self._tw_buf, self._tw_tag = self._tw_queue.popleft()
        remaining = len(self._tw_buf) + sum(len(t) for t, _ in self._tw_queue)
        step = 8 if remaining > 360 else 2
        chunk, self._tw_buf = self._tw_buf[:step], self._tw_buf[step:]
        self.output.configure(state="normal")
        self.output.insert(tk.END, chunk, self._tw_tag)
        self.output.see(tk.END)
        self.output.configure(state="disabled")
        self.output.after(10, self._tw_step)

    def _flush_typewriter(self):
        if not self._tw_active and not self._tw_buf and not self._tw_queue:
            return
        self.output.configure(state="normal")
        if self._tw_buf:
            self.output.insert(tk.END, self._tw_buf, self._tw_tag)
            self._tw_buf = ""
        while self._tw_queue:
            text, tag = self._tw_queue.popleft()
            self.output.insert(tk.END, text, tag)
        self.output.see(tk.END)
        self.output.configure(state="disabled")
        self._tw_active = False

    def clear_output(self):
        self._tw_queue.clear()
        self._tw_buf = ""
        self._tw_active = False
        self.output.configure(state="normal")
        self.output.delete("1.0", tk.END)
        self.output.configure(state="disabled")

    # ============================================================ REFRESH
    def _flash_center(self):
        frame = self.center_frame
        try:
            frame.configure(highlightbackground=COLORS["danger"], highlightthickness=2)
            frame.after(160, lambda: frame.configure(
                highlightbackground=COLORS["border_soft"], highlightthickness=1))
        except Exception:
            pass

    def _float_text(self, widget, text, color, dx=0):
        """Float a damage/heal number upward from a widget, fading out."""
        try:
            if not widget.winfo_exists():
                return
            x = widget.winfo_rootx() - self.root.winfo_rootx() + widget.winfo_width() // 2 + dx
            y = widget.winfo_rooty() - self.root.winfo_rooty() + 2
        except Exception:
            return
        lbl = tk.Label(self.root, text=text, bg=COLORS["bg"], fg=color,
                       font=(UI_FONT, 13, "bold"))
        lbl.place(x=x, y=y, anchor="center")

        def step(n=0):
            if n >= 16 or not lbl.winfo_exists():
                lbl.destroy()
                return
            lbl.place_configure(y=y - n * 3)
            lbl.configure(fg=_mix(color, COLORS["bg"], n / 16))
            lbl.after(30, lambda: step(n + 1))
        step()

    def _flash_widget(self, frame, color=None):
        color = color or COLORS["danger"]
        try:
            orig = frame.cget("highlightbackground")
            frame.configure(highlightbackground=color, highlightthickness=2)
            frame.after(180, lambda: frame.configure(
                highlightbackground=orig, highlightthickness=frame.cget("highlightthickness")))
        except Exception:
            pass

    def refresh_ui(self, initial=False):
        if not self.game.player:
            return
        p = self.game.player
        room = self.game.get_room()
        in_combat = bool(self.game.active_enemies)
        finished = self.game.finished
        if not initial:
            self._sync_ceremonies(in_combat, finished)
        else:
            self._prev_in_combat = in_combat
            self._dirty = False
            if not finished:
                self._ending_shown = False

        # ---- detect changes for toasts/flash
        if not initial:
            self._emit_change_toasts(p)
        self._snapshot(p)

        # ---- scene art + music + combat tab takeover
        self._update_scene(p.location)
        self._update_music()
        self._sync_combat_takeover(in_combat)

        # ---- header / hint
        self.current_room_title.set(room.get("name", ""))
        self.objective_var.set(self.game.get_current_objective())
        self.location_var.set(room.get("description", ""))
        self.hint_var.set(self._contextual_hint(p, room, in_combat, finished))
        self.rooms_var.set(f"Discovered {len(p.rooms_visited)} / {len(self.game.base_rooms)} locations")
        self._render_area(room, in_combat, finished)
        self._draw_map()

        # ---- character
        self.class_var.set(f"{p.name} the {p.class_name}  ·  {p.difficulty.title()}")
        self.level_var.set(f"Lv {p.level}")
        self.gold_var.set(f"◉ {p.gold}g")
        self.atk_var.set(f"ATK {p.attack}")
        self.def_var.set(f"DEF {p.defense}")
        self.hp_bar.set(p.hp, p.max_hp, f"HP  {p.hp} / {p.max_hp}")
        if p.max_mana > 0:
            self.mana_bar.set(p.mana, p.max_mana, f"Mana  {p.mana} / {p.max_mana}")
            self.mana_bar.canvas.grid()
        else:
            self.mana_bar.canvas.grid_remove()
        self.xp_bar.set(p.xp, p.next_xp, f"XP  {p.xp} / {p.next_xp}")
        self._render_status_chips(p)
        self._render_character_tab(p, in_combat, finished)

        # ---- equipment
        self.weapon_var.set(f"⚔  Weapon:  {self.game.item_name(p.weapon) if p.weapon else 'None'}")
        self.armor_var.set(f"❖  Armor:  {self.game.item_name(p.armor) if p.armor else 'None'}")
        self.accessory_var.set(f"◈  Trinket:  {self.game.item_name(p.accessory) if p.accessory else 'None'}")

        # ---- compass
        self.room_center.config(text=room.get("name", "---"))
        exits = self.game.get_available_exits(room)
        all_exits = room.get("exits", {})
        requirements = room.get("exit_requirements", {})
        for direction, btn in self.dir_buttons.items():
            target_id = exits.get(direction)
            locked_target = all_exits.get(direction)
            enabled = bool(target_id) and not in_combat and not finished
            btn.config(state="normal" if enabled else "disabled")
            if target_id:
                dest = self.game.rooms.get(target_id, {}).get("name", target_id)
                req = requirements.get(direction)
                if req and not self.game.check_requirement(req):
                    self.dir_tooltips[direction].update(f"{dest} — locked ({req.replace('_', ' ')})")
                else:
                    self.dir_tooltips[direction].update(f"Travel {direction} to {dest}")
            elif locked_target:
                self.dir_tooltips[direction].update("A hidden way? Try 'search' here.")
            else:
                self.dir_tooltips[direction].update(f"No exit {direction}")

        # ---- left action availability
        has_npc = bool(room.get("npc_id"))
        _, shopkeeper = self.game.current_shopkeeper()
        self.left_action_btns["talk"].config(state="normal" if has_npc and not in_combat else "disabled")
        self.left_action_btns["shop"].config(state="normal" if shopkeeper and not in_combat else "disabled")
        self.left_action_btns["rest"].config(state="disabled" if in_combat or finished else "normal")
        self.left_action_btns["search"].config(state="disabled" if in_combat else "normal")

        # ---- combat
        self._render_combat(p, in_combat, finished)

        # ---- inventory
        self._render_inventory(p)

        # ---- shop
        self._render_shop(shopkeeper, finished)

        # ---- dialogue
        self._render_dialogue()

    def _snapshot(self, p):
        self.prev = {
            "hp": p.hp, "mana": p.mana, "gold": p.gold, "level": p.level,
            "inv": list(p.inventory), "ach": set(self.game.achievements.keys()),
            "ending": self.game.ending,
        }

    def _emit_change_toasts(self, p):
        prev = self.prev
        if not prev:
            return
        hp_delta = p.hp - prev.get("hp", p.hp)
        if hp_delta < 0:
            self._flash_center()
            self.root.after(20, lambda d=hp_delta: self._float_text(
                self.hp_bar.canvas, f"{d}", COLORS["hp"]))
        elif hp_delta > 0:
            self.root.after(20, lambda d=hp_delta: self._float_text(
                self.hp_bar.canvas, f"+{d}", COLORS["good"]))
        if p.level > prev.get("level", p.level):
            pass  # the level-up ceremony announces this now
        gold_gain = p.gold - prev.get("gold", p.gold)
        if gold_gain > 0:
            self.toasts.show(f"+{gold_gain} gold", COLORS["gold"], 1500)
        # new items
        prev_inv = prev.get("inv", [])
        prev_counts = {i: prev_inv.count(i) for i in set(prev_inv)}
        for item_id in set(p.inventory):
            gained = p.inventory.count(item_id) - prev_counts.get(item_id, 0)
            if gained > 0 and item_id not in ("moon_key",):
                rarity = self.game.item_rarity(item_id)
                col = RARITY_COLORS.get(rarity, COLORS["accent"])
                self.toasts.show(f"Obtained: {self.game.item_name(item_id)}", col, 1800)
        # achievements
        new_ach = set(self.game.achievements.keys()) - prev.get("ach", set())
        for key in new_ach:
            desc = ACHIEVEMENT_DEFS.get(key, key)
            self.toasts.show(f"★  Achievement: {desc.split(' - ')[0]}", COLORS["gold"], 3000)
        # ending
        if self.game.ending and self.game.ending != prev.get("ending"):
            col = COLORS["danger"] if self.game.ending == "Defeat" else COLORS["gold"]
            self.toasts.show(f"❦  {self.game.ending}", col, 3500)

    def _contextual_hint(self, p, room, in_combat, finished):
        if finished:
            return "Your tale is told. Start a New Game or Load to play again."
        if in_combat:
            return ("Select an enemy, then Attack, cast a spell, or Defend. "
                    "Throw items from your bag, or Run to flee.")
        flags = p.flags
        if not flags.get("quest_started"):
            if room.get("npc_id") == "elder":
                return "Talk to Elder Rowan and ask about the relic to begin your quest."
            return "Return to the Village Square and talk to Elder Rowan to begin."
        if self.game.current_shopkeeper()[1]:
            return "A shop is open. Double-click an item to buy it (Info shows details)."
        if self.game.dialogue_options():
            return "Someone will talk here — press 1-4 or use the Conversation panel."
        if not flags.get("moon_key_found"):
            return "Seek the Moon Key from the Goblin Chief, north through the caves."
        if not flags.get("relic_found"):
            if p.location == "ancient_chamber":
                return "The Moon Relic hovers on the pedestal — 'take moon relic' to claim it."
            return "Use the Moon Key at the Ancient Gate to reach the relic."
        return "Decide the relic's fate: the priest, Captain Vex, the Ancient Chamber, or the Hermit's well."

    def _render_status_chips(self, p):
        for w in self.status_frame.winfo_children():
            w.destroy()
        chips = {"shielded": COLORS["accent"], "focused": COLORS["xp"],
                 "regen": COLORS["good"], "weakened": COLORS["danger"],
                 "burning": COLORS["danger"], "poisoned": COLORS["good"]}
        if not p.status_effects:
            return
        for effect, turns in p.status_effects.items():
            col = chips.get(effect, COLORS["muted"])
            chip = tk.Label(self.status_frame, text=f" {effect} {turns} ",
                            bg=_mix(COLORS["panel"], col, 0.18), fg=col,
                            font=(UI_FONT, 8, "bold"), padx=4)
            chip.pack(side="left", padx=2)

    def _render_combat(self, p, in_combat, finished):
        for w in self.enemy_container.winfo_children():
            w.destroy()
        self.enemy_bars = []
        self._enemy_cards = []
        self._windup_cards = []
        if in_combat:
            prev_sel = self._selected_enemy_index or 0
            self._selected_enemy_index = min(prev_sel,
                                             len(self.game.active_enemies) - 1)
        else:
            self._selected_enemy_index = None
        self._battle_jitter = {}
        self._battle_portraits = []
        if in_combat:
            for enemy in self.game.active_enemies:
                self._battle_portraits.append(
                    self._portrait_photo(enemy.monster_id, size=96))

        self.combat_hp_bar.set(p.hp, p.max_hp, f"You   {p.hp} / {p.max_hp}")
        if p.max_mana > 0:
            self.combat_mana_bar.set(p.mana, p.max_mana,
                                     f"Mana   {p.mana} / {p.max_mana}")
            self.combat_mana_bar.canvas.grid()
        else:
            self.combat_mana_bar.canvas.grid_remove()
        if in_combat:
            self.combat_title.config(fg=COLORS["danger"], text="☠  Combat — your move")
            self.no_combat_label.grid_remove()
            for idx, enemy in enumerate(self.game.active_enemies):
                prev_hp = self._prev_enemy_hp.get(id(enemy))
                damage = (prev_hp - enemy.hp) if prev_hp is not None else 0
                self._build_enemy_card(idx, enemy, damage)
            self._prev_enemy_hp = {id(e): e.hp for e in self.game.active_enemies}
        else:
            self.combat_title.config(fg=COLORS["accent"], text="☠  Combat")
            self.no_combat_label.grid()
            self._prev_enemy_hp = {}

        combat_state = "normal" if in_combat and not finished else "disabled"
        for btn in (self.btn_attack, self.btn_defend, self.btn_run):
            btn.config(state=combat_state)

        # The ability button carries its own cooldown: the label is the timer,
        # so the player never has to click to find out it isn't ready.
        ability = CLASS_DATA.get(p.class_name.lower(), {})
        ability_name = ability.get("ability", "Ability")
        cd = p.ability_cooldown
        if cd > 0:
            self.btn_ability.config(text=f"{ability_name}  ·  {cd}",
                                    state="disabled", bg=COLORS["panel_3"])
            self.ability_tip.update(
                f"{ability_name} is recovering — ready in {cd} turn"
                f"{'s' if cd != 1 else ''}")
        else:
            self.btn_ability.config(text=ability_name, state=combat_state,
                                    bg="#6b3fa0")
            self.ability_tip.update(ability.get("ability_desc",
                                                "Use your class ability"))

        # spell buttons (dynamic)
        for b in self.spell_buttons:
            b.destroy()
        self.spell_buttons = []
        if not p.spells:
            self.spell_block.grid_remove()
        else:
            self.spell_block.grid()
            self.spell_caption.config(
                text=f"SPELLS   ·   {p.mana}/{p.max_mana} MANA" if p.max_mana
                else "SPELLS")
        col = 0
        for spell in p.spells:
            label, needs_target = SPELL_UI.get(spell, (spell.title(), True))
            info = SPELLS.get(spell, {"cost": 0, "desc": label})
            cost = self.game.spell_cost(spell)
            rank = self.game.spell_rank(spell)
            affordable = p.mana >= cost
            usable = affordable and not finished and (in_combat or spell in ("heal",))
            tip = info["desc"]
            if rank > 1:
                tip += f"  (Rank {self.game.RANK_NUMERAL[rank]}: "
                tip += f"+{self.game.spell_bonus(spell)} power)"
            b = self.make_button(self.spell_frame, f"{label}  ·  {cost}",
                                 lambda s=spell, t=needs_target: self.cast_spell_btn(s, t),
                                 bg="#3a4a8c" if affordable else "#2a3145",
                                 font_size=9, tooltip=tip)
            b.config(state="normal" if usable else "disabled")
            b.grid(row=col // 2, column=col % 2, sticky="ew",
                   padx=(0, 3) if col % 2 == 0 else (3, 0), pady=3)
            self.spell_buttons.append(b)
            col += 1

    RARITY_COLORS = {"relic": "#ffb454", "legendary": "#ff8a3d",
                     "epic": "#b06bff", "rare": "#5aa9ff",
                     "uncommon": "#63d19e", "common": "#9aa4bf",
                     "quest": "#ffb454"}

    def _render_area(self, room, in_combat, finished):
        """What's here — with the items as one-click Take buttons."""
        for w in self.area_frame.winfo_children():
            w.destroy()

        npc_id = room.get("npc_id")
        if npc_id:
            npc_name = self.game.npcs.get(npc_id, {}).get("name", npc_id)
            tk.Label(self.area_frame, text=f"❝  {npc_name} is here",
                     bg=COLORS["panel"], fg=COLORS["text"], font=(UI_FONT, 9),
                     anchor="w").pack(fill="x", pady=(0, 2))

        items = room.get("items", [])
        for iid in items:
            item = self.game.items.get(iid, {})
            rarity = item.get("rarity", item.get("type", "common"))
            col = self.RARITY_COLORS.get(rarity, COLORS["text"])
            b = self.make_button(
                self.area_frame, f"✋  Take {self.game.item_name(iid)}",
                lambda i=iid: self.run_command(f"take {i}"),
                bg=_mix(COLORS["panel_2"], col, 0.22), font_size=9,
                tooltip=item.get("description", f"Pick up the {self.game.item_name(iid)}"))
            b.config(state="disabled" if (in_combat or finished) else "normal")
            b.pack(fill="x", pady=2)

        if in_combat:
            n = len(self.game.active_enemies)
            tk.Label(self.area_frame,
                     text=f"☠  {n} hostile{'s' if n != 1 else ''}! "
                          f"Deal with them first.",
                     bg=COLORS["panel"], fg=COLORS["danger"],
                     font=(UI_FONT, 9, "bold"), anchor="w",
                     wraplength=250, justify="left").pack(fill="x", pady=(2, 0))
        elif not items and not npc_id:
            tk.Label(self.area_frame, text="Nothing of note. Try searching.",
                     bg=COLORS["panel"], fg=COLORS["muted"],
                     font=(UI_FONT, 9, "italic"), anchor="w").pack(fill="x")

    def _render_character_tab(self, p, in_combat, finished):
        self._render_charge(p, in_combat, finished)
        self._render_spellbook(p, in_combat, finished)

    def _render_charge(self, p, in_combat, finished):
        """The ultimate meter and its button, mirrored on both panels.

        The Character tab copy is the at-a-glance one; the combat copy is the
        one you actually press, since the Character tab is hidden mid-fight.
        """
        info = self.game.transform_info()
        pairs = ((self.charge_bar, self.btn_transform, self.transform_tip),
                 (self.combat_charge_bar, self.btn_combat_transform,
                  self.combat_transform_tip))
        if not info:
            for bar, btn, _tip in pairs:
                bar.canvas.grid_remove()
                btn.grid_remove()
            return
        for bar, btn, _tip in pairs:
            bar.canvas.grid()
            btn.grid()

        if self.game.is_transformed():
            turns = p.transform_turns
            label = (f"{info['glyph']}  {info['name'].upper()}  ·  "
                     f"{turns} turn{'s' if turns != 1 else ''} left")
            for bar, btn, tip in pairs:
                bar.set(turns, self.game.TRANSFORM_DURATION, label)
                bar.color = info["color"]
                btn.config(text="Transformed", state="disabled",
                           bg=COLORS["panel_3"])
                tip.update(info["perks"])
            return

        pct = int(self.game.charge_ratio() * 100)
        label = f"{info['glyph']}  {info['name'].upper()}  ·  {pct}%"
        ready_now = self.game.transform_ready() and in_combat and not finished
        for bar, btn, tip in pairs:
            bar.set(p.charge, self.game.CHARGE_MAX, label)
            if ready_now:
                btn.config(text=f"{info['glyph']}  Transform  —  READY",
                           state="normal", bg="#8c5a12")
                tip.update(f"{info['blurb']}  ({info['perks']})")
            elif self.game.transform_ready():
                btn.config(text="Ready — save it for a fight", state="disabled",
                           bg=COLORS["panel_3"])
                tip.update("Full charge. Unleash it in combat.")
            else:
                btn.config(text=f"Charging  {pct}%", state="disabled",
                           bg=COLORS["panel_3"])
                tip.update(f"Land and take blows to charge {info['name']}")

    def _build_enemy_card(self, idx, enemy, damage=0):
        selected = (idx == self._selected_enemy_index)
        hit = damage > 0
        border = "#ffffff" if hit else (COLORS["danger"] if selected else COLORS["border_soft"])
        card = tk.Frame(self.enemy_container,
                        bg=COLORS["panel_2"],
                        highlightbackground=border,
                        highlightthickness=2 if (selected or hit) else 1)
        card.grid(row=idx, column=0, sticky="ew", pady=3)
        card.grid_columnconfigure(0, weight=1)
        card._max_hp = enemy.max_hp
        self._enemy_cards.append(card)
        if enemy.wind_up > 0:
            self._windup_cards.append(card)

        top = tk.Frame(card, bg=COLORS["panel_2"])
        top.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 2))
        top.grid_columnconfigure(1, weight=1)
        portrait = self._portrait_photo(enemy.monster_id)
        if portrait:
            pic = tk.Label(top, image=portrait, bg=COLORS["panel_2"], bd=0)
            pic.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 8))
        name = tk.Label(top, text=f"{idx + 1}.  {enemy.name}", bg=COLORS["panel_2"],
                        fg=COLORS["text"] if selected else COLORS["muted"],
                        font=(UI_FONT, 10, "bold"), anchor="w")
        name.grid(row=0, column=1, sticky="w")
        statuses = " ".join(f"[{k} {v}]" for k, v in enemy.status_effects.items())
        if enemy.wind_up > 0:
            statuses = ("⚠ winding up!  " + statuses).strip()
        if statuses:
            tk.Label(top, text=statuses, bg=COLORS["panel_2"], fg=COLORS["warning"],
                     font=(UI_FONT, 8), anchor="w").grid(row=1, column=1, sticky="w")

        bar = AnimatedBar(card, height=14, color=COLORS["danger"])
        bar.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 2))
        bar.set(enemy.hp, enemy.max_hp, f"{enemy.hp} / {enemy.max_hp}")
        self.enemy_bars.append(bar)

        if enemy.intent:
            tk.Label(card, text=f"→ {enemy.intent}", bg=COLORS["panel_2"],
                     fg=COLORS["warning"], font=(UI_FONT, 8, "italic"),
                     anchor="w", wraplength=270).grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 6))
        else:
            tk.Frame(card, bg=COLORS["panel_2"], height=4).grid(row=3, column=0)

        def select(_=None, i=idx):
            self._selected_enemy_index = i
            self._render_combat(self.game.player, True, self.game.finished)
        clickable = [card, top, name, bar.canvas]
        if portrait:
            clickable.append(pic)
        for w in clickable:
            w.bind("<Button-1>", select)

        if damage > 0:
            normal_border = COLORS["danger"] if selected else COLORS["border_soft"]
            def revert():
                if card.winfo_exists():
                    card.configure(highlightbackground=normal_border,
                                   highlightthickness=2 if selected else 1)
            card.after(220, revert)
            self.root.after(20, lambda b=bar.canvas: self._float_text(b, f"-{damage}", COLORS["danger"]))

    def _render_inventory(self, p):
        for w in self.inv_rows.winfo_children():
            w.destroy()
        self._inv_row_widgets = {}
        counts, order = {}, []
        for item_id in p.inventory:
            if item_id not in counts:
                order.append(item_id)
            counts[item_id] = counts.get(item_id, 0) + 1
        if self._sel_item_id not in order:
            self._sel_item_id = None
        if not order:
            tk.Label(self.inv_rows, text="Your bag is empty.", bg=COLORS["panel"],
                     fg=COLORS["muted"], font=(UI_FONT, 10, "italic")).pack(pady=26)
            self.inv_detail.config(text="")
            return
        for item_id in order:
            item = self.game.items.get(item_id,
                                       {"name": item_id.replace("_", " ").title()})
            rarity = item.get("rarity", "common")
            selected = item_id == self._sel_item_id
            row = tk.Frame(self.inv_rows, bg=COLORS["panel_2"],
                           highlightbackground=COLORS["accent"] if selected
                           else COLORS["border_soft"],
                           highlightthickness=1)
            row.pack(fill="x", pady=2, padx=(0, 6))
            qty = f"  x{counts[item_id]}" if counts[item_id] > 1 else ""
            name = tk.Label(row, text=f"{item['name']}{qty}", bg=COLORS["panel_2"],
                            fg=RARITY_COLORS.get(rarity, COLORS["text"]),
                            font=(UI_FONT, 10, "bold"), anchor="w")
            name.pack(side="left", padx=10, pady=7)
            tag = rarity.title() if rarity != "common" else item.get("type", "item").title()
            tag_lbl = tk.Label(row, text=tag, bg=COLORS["panel_2"],
                               fg=COLORS["muted"], font=(UI_FONT, 8))
            tag_lbl.pack(side="right", padx=10)

            def select(_e=None, iid=item_id):
                self._sel_item_id = iid
                for rid, rw in self._inv_row_widgets.items():
                    if rw.winfo_exists():
                        rw.configure(highlightbackground=COLORS["accent"]
                                     if rid == iid else COLORS["border_soft"])
                self.inv_detail.config(text=self._item_summary(iid))

            def use(_e=None, iid=item_id):
                self._sel_item_id = iid
                self.run_command(f"use {iid}")
            for wdg in (row, name, tag_lbl):
                wdg.bind("<Button-1>", select)
                wdg.bind("<Double-Button-1>", use)
            self._inv_row_widgets[item_id] = row
        if self._sel_item_id:
            self.inv_detail.config(text=self._item_summary(self._sel_item_id))
        else:
            self.inv_detail.config(text="Select an item to inspect it.")

    def _render_shop(self, shopkeeper, finished):
        for w in self.shop_rows.winfo_children():
            w.destroy()
        self.shop_item_map = {}
        self.sell_item_map = {}

        if not shopkeeper:
            self._tab_buttons["Shop"].config(state="disabled")
            if self._active_tab == "Shop":
                self.select_tab("Character")
            return

        self._tab_buttons["Shop"].config(state="normal")
        p = self.game.player
        discount = self.game.pending_shop_discount
        title = f"◈  {shopkeeper['name']}"
        if discount:
            title += f"   ({discount}% off!)"
        self.shop_title.config(text=title)
        self.shop_gold_var.set(f"◉ {p.gold}g")

        # tab styling: the active mode reads as pressed
        for btn, mode in ((self.btn_shop_buy_tab, "buy"),
                          (self.btn_shop_sell_tab, "sell")):
            active = self._shop_mode == mode
            btn.config(bg=COLORS["accent"] if active else COLORS["panel_3"],
                       fg="#0a0c12" if active else COLORS["muted"])

        if self._shop_mode == "buy":
            self._render_shop_buy(p, finished)
        else:
            self._render_shop_sell(p, finished)

    def _render_shop_buy(self, p, finished):
        items = self.game.shop_items()
        self.shop_hint.config(text=f"{len(items)} in stock  ·  you have {p.gold}g")
        if not items:
            tk.Label(self.shop_rows, text="This keeper has nothing to sell.",
                     bg=COLORS["panel"], fg=COLORS["muted"],
                     font=(UI_FONT, 9, "italic")).pack(pady=26)
            return
        for idx, item_id in enumerate(items):
            if item_id not in self.game.items:
                continue
            price = self.game.price_for(item_id)
            affordable = p.gold >= price and not finished
            self.shop_item_map[idx] = item_id
            self._shop_card(
                self.shop_rows, item_id, f"{price}g",
                COLORS["gold"] if affordable else COLORS["danger"],
                "Buy" if affordable else
                ("Need more gold" if p.gold < price else "Buy"),
                lambda i=item_id: self.run_command(f"buy {i}"),
                enabled=affordable,
                tooltip=self._item_summary(item_id))

    def _render_shop_sell(self, p, finished):
        rows = self.game.sellable_inventory()
        total = sum(v * c for _i, _n, v, c in rows)
        self.shop_hint.config(
            text=f"{total}g if you sell it all  ·  quest items and worn gear stay put"
            if rows else "Quest items and gear you're wearing can't be sold.")
        if not rows:
            tk.Label(self.shop_rows, text="Nothing here they'd want.",
                     bg=COLORS["panel"], fg=COLORS["muted"],
                     font=(UI_FONT, 9, "italic")).pack(pady=26)
            return
        for idx, (item_id, _name, value, count) in enumerate(rows):
            self.sell_item_map[idx] = item_id
            qty = f"  x{count}" if count > 1 else ""
            self._shop_card(
                self.shop_rows, item_id, f"+{value}g", COLORS["gold"],
                f"Sell{qty}", lambda i=item_id: self.run_command(f"sell {i}"),
                enabled=not finished,
                tooltip=self._item_summary(item_id))

    def get_selected_shop_item(self):
        """First affordable item — the old keyboard/log path kept working."""
        for item_id in self.shop_item_map.values():
            return item_id
        return None

    def buy_selected_shop_item(self, _=None):
        item = self.get_selected_shop_item()
        if item:
            self.run_command(f"buy {item}")

    def examine_selected_shop_item(self):
        item = self.get_selected_shop_item()
        if item:
            self.run_command(f"examine {item}")

    def _render_dialogue(self):
        for child in self.dialogue_frame.winfo_children():
            child.destroy()
        self.dialogue_item_map = {}
        options = self.game.dialogue_options() if self.game.player else []
        if not options:
            self.dialogue_frame.grid_remove()
            return
        self.dialogue_frame.grid()
        tk.Label(self.dialogue_frame, text="❝  Choose your words  (1–4)",
                 bg=COLORS["panel"], fg=COLORS["accent_2"],
                 font=(UI_FONT, 9, "bold"), anchor="w").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        for idx, option in enumerate(options):
            self.dialogue_item_map[idx] = option["key"]
            btn = self.make_button(
                self.dialogue_frame, f"{idx + 1}.  {option['label']}",
                lambda k=option["key"]: self.run_command(f"choose {k}"))
            btn.grid(row=1 + idx // 2, column=idx % 2, sticky="ew",
                     padx=(0 if idx % 2 == 0 else 4, 4 if idx % 2 == 0 else 0),
                     pady=3)

    # ============================================================ MISC
    def confirm_quit(self):
        if self.game.player and not self.game.finished and self._dirty:
            if not messagebox.askyesno("Quit", "You have unsaved progress. Quit anyway?"):
                return
        self.root.destroy()

    def destroy(self):
        self.root.destroy()


def run_app():
    root = tk.Tk()
    app = DungeonUI(root)
    root.protocol("WM_DELETE_WINDOW", app.confirm_quit)
    root.mainloop()


if __name__ == "__main__":
    run_app()
