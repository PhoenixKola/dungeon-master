"""Game-feel effects for the mobile UI — the motion layer.

Floating damage numbers, card shakes, screen flashes, pulsing warnings and
full-screen ceremonies (combat intro, level-up, victory, ending). Everything
here is fire-and-forget: call it and it cleans itself up.
"""

import math
import random

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.widget import Widget

from mobile.theme import COLORS, FONT_SIZES, with_alpha
from mobile.widgets import CardPanel


# --------------------------------------------------------------------------- #
#  Micro effects
# --------------------------------------------------------------------------- #
def float_text(widget, text, color=None, big=False, dx=0):
    """Rise-and-fade number/word over a widget (damage, +gold, MISS...)."""
    color = color or COLORS["danger"]
    x, y = widget.to_window(widget.center_x, widget.center_y)
    lbl = Label(text=text, bold=True, markup=True, color=color,
                font_size=dp(FONT_SIZES["header"] + (6 if big else 0)),
                size_hint=(None, None), size=(dp(140), dp(30)),
                halign="center", outline_width=2,
                outline_color=(0.02, 0.02, 0.05, 1))
    lbl.center_x = x + dx + random.randint(-12, 12)
    lbl.y = y
    Window.add_widget(lbl)
    anim = Animation(y=lbl.y + dp(46), opacity=0.0, d=0.9, t="out_quad")
    anim.bind(on_complete=lambda *_: Window.remove_widget(lbl))
    anim.start(lbl)


def shake(widget, intensity=6, d=0.05):
    """Quick horizontal flinch. Safe inside layouts: x is restored at the end
    and layouts only reposition on the next layout pass anyway."""
    x0 = widget.x
    (Animation(x=x0 - intensity, d=d) + Animation(x=x0 + intensity, d=d)
     + Animation(x=x0, d=d, t="out_quad")).start(widget)


def flash_screen(color=None, alpha=0.22, d=0.25):
    """Full-window color flash (red when hurt, white on crit...)."""
    color = color or COLORS["danger"]
    w = Widget(size_hint=(None, None), size=Window.size, pos=(0, 0))
    with w.canvas:
        Color(color[0], color[1], color[2], alpha)
        Rectangle(pos=(0, 0), size=Window.size)
    Window.add_widget(w)
    anim = Animation(opacity=0, d=d)
    anim.bind(on_complete=lambda *_: Window.remove_widget(w))
    anim.start(w)


class Pulser:
    """Sinusoidally pulses a kivy Color instruction's alpha while active —
    used for wind-up warning borders. Call stop() to restore."""

    def __init__(self, color_instruction, base_rgba, speed=5.0):
        self._col = color_instruction
        self._base = base_rgba
        self._speed = speed
        self._t = 0.0
        self._ev = Clock.schedule_interval(self._tick, 1 / 30.0)

    def _tick(self, dt):
        self._t += dt
        a = 0.55 + 0.45 * math.sin(self._t * self._speed)
        r, g, b = self._base[0], self._base[1], self._base[2]
        self._col.rgba = (r, g, b, a)

    def stop(self):
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None
        self._col.rgba = self._base


# --------------------------------------------------------------------------- #
#  Ceremonies
# --------------------------------------------------------------------------- #
class _Burst(Widget):
    """Radial particle burst used by the level-up ceremony."""

    def __init__(self, center, color, n=26, **kwargs):
        super().__init__(size_hint=(None, None), size=(0, 0), **kwargs)
        self._parts = []
        with self.canvas:
            for _ in range(n):
                Color(*with_alpha(color, random.uniform(0.5, 1.0)))
                r = random.uniform(dp(2), dp(5))
                e = Ellipse(pos=center, size=(r, r))
                ang = random.uniform(0, 2 * math.pi)
                speed = random.uniform(dp(70), dp(190))
                self._parts.append((e, math.cos(ang) * speed,
                                    math.sin(ang) * speed))
        self._cx, self._cy = center
        self._t = 0.0
        self._ev = Clock.schedule_interval(self._tick, 1 / 60.0)

    def _tick(self, dt):
        self._t += dt
        if self._t > 0.9:
            self._ev.cancel()
            if self.parent:
                self.parent.remove_widget(self)
            return
        ease = 1 - (1 - self._t / 0.9) ** 2
        self.opacity = 1 - ease
        for e, vx, vy in self._parts:
            e.pos = (self._cx + vx * ease, self._cy + vy * ease - dp(30) * ease * ease)


def _ceremony_base(auto_dismiss=True):
    m = ModalView(size_hint=(1, 1), background="",
                  background_color=(0, 0, 0, 0), auto_dismiss=auto_dismiss)
    scrim = BoxLayout(orientation="vertical")
    with scrim.canvas.before:
        Color(0, 0, 0, 0.62)
        rect = Rectangle(pos=(0, 0), size=Window.size)
    scrim.bind(size=lambda w, s: setattr(rect, "size", s))
    m.add_widget(scrim)
    return m, scrim


def level_up_ceremony(level, gains=None, on_done=None):
    """Stop-the-world moment: dim, LEVEL N splash, what you gained, burst."""
    gains = gains or {}
    m, scrim = _ceremony_base()
    scrim.add_widget(Widget())
    small = Label(text="LEVEL UP", font_size=dp(14), bold=True,
                  color=COLORS["muted"], size_hint_y=None, height=dp(24))
    big = Label(text=str(level), font_size=dp(64), bold=True,
                color=COLORS["gold"], size_hint_y=None, height=dp(84),
                outline_width=3, outline_color=(0.05, 0.04, 0.01, 1))
    scrim.add_widget(small)
    scrim.add_widget(big)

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
        scrim.add_widget(Label(text="    ".join(bits),
                               font_size=dp(FONT_SIZES["body"]),
                               color=COLORS["good"], bold=True,
                               size_hint_y=None, height=dp(28)))
    for spell_msg in gains.get("spells", []):
        scrim.add_widget(Label(text=spell_msg, font_size=dp(FONT_SIZES["body"]),
                               color=COLORS["xp"], bold=True,
                               size_hint_y=None, height=dp(26)))
    scrim.add_widget(Label(text="Fully restored.  Tap to continue",
                           font_size=dp(FONT_SIZES["small"]), color=COLORS["muted"],
                           size_hint_y=None, height=dp(34)))
    scrim.add_widget(Widget())
    if on_done:
        m.bind(on_dismiss=lambda *_: on_done())
    m.open()
    big.opacity = 0
    Animation(opacity=1, d=0.25, t="out_quad").start(big)
    Clock.schedule_once(
        lambda _dt: Window.add_widget(_Burst((Window.width / 2, Window.height / 2),
                                             COLORS["gold"])), 0.1)
    Clock.schedule_once(lambda _dt: m.dismiss(), 2.6)


class _Diamond(Widget):
    """A four-point star drawn on canvas — the glyph stand-in for the cue."""

    def __init__(self, color, **kwargs):
        super().__init__(**kwargs)
        self._color = color
        with self.canvas:
            self._col = Color(*color)
            self._poly = Line(points=[], width=dp(2), close=True)
            self._col2 = Color(*with_alpha(color, 0.35))
            self._core = Line(points=[], width=dp(6), close=True)
        self.bind(pos=self._sync, size=self._sync)
        # The canvas is built before the layout hands out a width, so sync once
        # more on the next frame or the star draws off to the left.
        Clock.schedule_once(self._sync, 0)

    def _sync(self, *_):
        cx, cy = self.center_x, self.center_y
        r = min(dp(26), self.height / 2)
        pts = [cx, cy + r, cx + r * 0.42, cy, cx, cy - r, cx - r * 0.42, cy]
        self._poly.points = pts
        self._core.points = [cx, cy + r * 0.5, cx + r * 0.2, cy,
                             cx, cy - r * 0.5, cx - r * 0.2, cy]


class _Rings(Widget):
    """Expanding shockwave rings, drawn as fading ellipse outlines."""

    def __init__(self, center, color, **kwargs):
        super().__init__(size_hint=(None, None), size=(0, 0), **kwargs)
        self._center = center
        self._rings = []
        with self.canvas:
            for i in range(3):
                col = Color(*with_alpha(color, 0.0))
                line = Line(ellipse=(center[0], center[1], 0, 0), width=dp(2.5))
                self._rings.append((col, line, i * 0.09))
        self._t = 0.0
        Clock.schedule_interval(self._step, 1 / 60)

    def _step(self, dt):
        self._t += dt
        alive = False
        cx, cy = self._center
        for col, line, delay in self._rings:
            t = (self._t - delay) / 0.45
            if t < 0:
                alive = True
                continue
            if t > 1:
                col.a = 0
                continue
            alive = True
            ease = 1 - (1 - t) ** 3
            r = dp(20) + ease * dp(150)
            line.ellipse = (cx - r, cy - r * 0.7, r * 2, r * 1.4)
            line.width = max(dp(0.5), dp(3) * (1 - t))
            col.a = (1 - t) * 0.9
        if not alive:
            Clock.unschedule(self._step)
            if self.parent:
                self.parent.remove_widget(self)
            return False
        return True


def transform_ceremony(name, color, glyph="", blurb="", perks="", turns=4,
                       on_done=None):
    """The transformation cue, matched to the desktop beat for beat.

    Shockwave and particles first, then the name lands -- so the rings never
    cut across the type. Short, because it fires mid-fight.
    """
    col = get_color_from_hex(color) if isinstance(color, str) else color
    m, scrim = _ceremony_base()
    scrim.add_widget(Widget())

    # A drawn diamond stands in for the desktop's glyph: Kivy's Roboto has no
    # coverage for those symbols, and a tofu box would undercut the whole cue.
    glyph_lbl = _Diamond(col, size_hint_y=None, height=dp(56), opacity=0)
    title = Label(text=name.upper(), font_size=dp(30), bold=True, color=col,
                  size_hint_y=None, height=dp(46), opacity=0,
                  outline_width=2, outline_color=(0.02, 0.02, 0.05, 1))
    scrim.add_widget(glyph_lbl)
    scrim.add_widget(title)

    subs = []
    if blurb:
        subs.append(Label(text=blurb, font_size=dp(FONT_SIZES["body"]),
                          color=COLORS["text"], italic=True, halign="center",
                          size_hint_y=None, height=dp(46), opacity=0))
    if perks:
        subs.append(Label(text=perks, font_size=dp(FONT_SIZES["body"]),
                          color=COLORS["good"], bold=True, halign="center",
                          size_hint_y=None, height=dp(30), opacity=0))
    subs.append(Label(text=f"{turns} turns", halign="center",
                      font_size=dp(FONT_SIZES["small"]), color=COLORS["muted"],
                      size_hint_y=None, height=dp(26), opacity=0))
    for s in subs:
        s.bind(width=lambda w, val: setattr(w, "text_size", (val, None)))
        scrim.add_widget(s)
    scrim.add_widget(Widget())

    if on_done:
        m.bind(on_dismiss=lambda *_: on_done())
    m.open()

    centre = (Window.width / 2, Window.height / 2)
    Window.add_widget(_Rings(centre, col))
    Clock.schedule_once(
        lambda _dt: Window.add_widget(_Burst(centre, col, n=34)), 0.05)
    Clock.schedule_once(
        lambda _dt: Window.add_widget(_Burst(centre, (1, 1, 1, 1), n=16)), 0.22)

    def reveal(_dt):
        for w in (glyph_lbl, title, *subs):
            Animation(opacity=1, d=0.22, t="out_quad").start(w)
    # After the last ring has cleared (0.18 stagger + 0.45 flight), so the
    # shockwave never cuts across the type.
    Clock.schedule_once(reveal, 0.66)
    Clock.schedule_once(lambda _dt: m.dismiss(), 2.4)
    return m


def combat_banner(text, color=None):
    """Slide-through ribbon announcing combat ('A Wolf attacks!')."""
    color = color or COLORS["danger"]
    bar = BoxLayout(size_hint=(1, None), height=dp(56),
                    pos=(0, Window.height * 0.62))
    with bar.canvas.before:
        Color(*with_alpha(color, 0.16))
        rect = Rectangle(pos=bar.pos, size=bar.size)
        Color(*with_alpha(color, 0.7))
        top = Rectangle(pos=bar.pos, size=(0, 0))
        bot = Rectangle(pos=bar.pos, size=(0, 0))

    def sync(*_):
        rect.pos, rect.size = bar.pos, bar.size
        top.pos = (bar.x, bar.top - dp(1.5))
        top.size = (bar.width, dp(1.5))
        bot.pos = (bar.x, bar.y)
        bot.size = (bar.width, dp(1.5))
    bar.bind(pos=sync, size=sync)
    # Constrain to the bar and ellipsize: a long roster (the finale announces
    # three) otherwise runs straight off both screen edges.
    lbl = Label(text=text, bold=True, color=COLORS["text"],
                font_size=dp(FONT_SIZES["header"] + 1),
                halign="center", valign="middle", shorten=True,
                shorten_from="right", padding_x=dp(10))
    lbl.bind(size=lambda w, val: setattr(w, "text_size", val))
    bar.add_widget(lbl)
    bar.opacity = 0
    Window.add_widget(bar)
    seq = (Animation(opacity=1, d=0.16)
           + Animation(opacity=1, d=1.1)
           + Animation(opacity=0, d=0.3))
    seq.bind(on_complete=lambda *_: Window.remove_widget(bar))
    seq.start(bar)


class _XPFill(Widget):
    """Small XP bar that visibly fills to its new value during the ceremony."""

    def __init__(self, start_frac, end_frac, **kwargs):
        kwargs.setdefault("size_hint", (0.7, None))
        kwargs.setdefault("height", dp(10))
        kwargs.setdefault("pos_hint", {"center_x": 0.5})
        super().__init__(**kwargs)
        self._frac = max(0.0, min(1.0, start_frac))
        self._end = max(0.0, min(1.0, end_frac))
        with self.canvas:
            Color(*with_alpha(COLORS["xp"], 0.18))
            self._track = RoundedRectangle(radius=[dp(5)])
            Color(*COLORS["xp"])
            self._fill = RoundedRectangle(radius=[dp(5)])
        self.bind(pos=self._sync, size=self._sync)
        self._ev = None

    def begin(self, delay=0.5, duration=0.9):
        def run(_dt):
            self._t0 = 0.0
            self._start = self._frac
            self._ev = Clock.schedule_interval(self._tick, 1 / 60.0)
            self._dur = duration
        Clock.schedule_once(run, delay)

    def _tick(self, dt):
        self._t0 += dt
        p = min(1.0, self._t0 / self._dur)
        ease = 1 - (1 - p) ** 3
        self._frac = self._start + (self._end - self._start) * ease
        self._sync()
        if p >= 1.0:
            self._ev.cancel()
            self._ev = None

    def _sync(self, *_):
        self._track.pos = self.pos
        self._track.size = self.size
        self._fill.pos = self.pos
        self._fill.size = (self.width * self._frac, self.height)


def victory_ceremony(rewards, defeated=None, xp_state=None, flawless=False,
                     boss_name=None, on_done=None):
    """End-of-fight ceremony: fallen foes' portraits, spoils in rarity colors,
    the XP bar filling before your eyes. Tap to continue."""
    from engine import assets as game_assets
    from kivy.uix.image import Image as KivyImage

    m, scrim = _ceremony_base()
    scrim.spacing = dp(6)
    scrim.add_widget(Widget(size_hint_y=0.30))

    title_text = f"{boss_name.upper()} HAS FALLEN" if boss_name else "VICTORY"
    title = Label(text=title_text, font_size=dp(34 if boss_name else 40), bold=True,
                  color=COLORS["gold"] if boss_name else COLORS["good"],
                  size_hint_y=None, height=dp(56),
                  outline_width=3, outline_color=(0.01, 0.04, 0.02, 1))
    scrim.add_widget(title)

    if flawless:
        scrim.add_widget(Label(text="— FLAWLESS —", font_size=dp(FONT_SIZES["body"]),
                               bold=True, color=COLORS["gold"],
                               size_hint_y=None, height=dp(24)))

    # fallen foes
    portraits = BoxLayout(orientation="horizontal", size_hint=(None, None),
                          height=dp(64), spacing=dp(10),
                          pos_hint={"center_x": 0.5})
    shown = 0
    for mid, _name in (defeated or [])[:4]:
        path = game_assets.resolve("portrait", mid)
        if path:
            portraits.add_widget(KivyImage(source=path, size_hint=(None, None),
                                           size=(dp(60), dp(60))))
            shown += 1
    if shown:
        portraits.width = shown * dp(60) + (shown - 1) * dp(10)
        scrim.add_widget(portraits)

    # spoils
    spoils = []
    if rewards.get("xp"):
        spoils.append((f"+{rewards['xp']} XP", COLORS["xp"]))
    if rewards.get("gold"):
        spoils.append((f"+{rewards['gold']} gold", COLORS["gold"]))
    for entry in rewards.get("loot", []):
        if isinstance(entry, tuple):
            name, rcolor = entry
        else:
            name, rcolor = entry, COLORS["text"]
        spoils.append((name, rcolor))
    for text, color in spoils:
        scrim.add_widget(Label(text=text, font_size=dp(FONT_SIZES["header"]),
                               bold=True, color=color,
                               size_hint_y=None, height=dp(30)))
    if not spoils:
        scrim.add_widget(Label(text="The way is clear.",
                               font_size=dp(FONT_SIZES["header"]),
                               color=COLORS["text"], size_hint_y=None, height=dp(30)))

    # XP bar filling
    xp_fill = None
    if xp_state:
        xp, next_xp, gained = xp_state
        end = xp / max(1, next_xp)
        start = max(0.0, (xp - gained) / max(1, next_xp))
        xp_fill = _XPFill(start, end)
        scrim.add_widget(Widget(size_hint_y=None, height=dp(8)))
        scrim.add_widget(xp_fill)

    scrim.add_widget(Widget(size_hint_y=None, height=dp(6)))
    scrim.add_widget(Label(text="Tap to continue", font_size=dp(FONT_SIZES["small"]),
                           color=COLORS["muted"], size_hint_y=None, height=dp(30)))
    scrim.add_widget(Widget())

    if on_done:
        m.bind(on_dismiss=lambda *_: on_done())
    m.open()
    title.opacity = 0
    Animation(opacity=1, d=0.3, t="out_quad").start(title)
    if boss_name:
        Clock.schedule_once(
            lambda _dt: Window.add_widget(_Burst((Window.width / 2, Window.height * 0.6),
                                                 COLORS["gold"], n=40)), 0.15)
    if xp_fill:
        xp_fill.begin()
    Clock.schedule_once(lambda _dt: m.dismiss(), 4.2)


ENDING_FLAVOR = {
    "Defeat": "Your tale ends here, in the dark.",
    "Hero Ending": "The valley remembers your name.",
    "Greed Ending": "You leave richer than you came — and lighter, somehow.",
    "Power Ending": "The relic's light is yours now. So is what comes next.",
    "Cleanse Ending": "No songs, no statues. Only quiet, and rest.",
}


def ending_ceremony(ending, stats=None, on_done=None):
    """Full-screen ending: a framed card with the run as a stat grid.

    `stats` is an ordered list of (label, value) pairs.
    """
    is_defeat = ending == "Defeat"
    color = COLORS["danger"] if is_defeat else COLORS["gold"]
    m, scrim = _ceremony_base(auto_dismiss=False)
    scrim.padding = [dp(20), dp(20)]

    scrim.add_widget(Widget())
    card = CardPanel(auto_height=True, padding=[dp(20), dp(22)], spacing=dp(4),
                     fill_color=COLORS["panel"], border_color=color)

    card.add_widget(Label(text="YOUR STORY ENDS", font_size=dp(FONT_SIZES["tiny"]),
                          bold=True, color=COLORS["muted"],
                          size_hint_y=None, height=dp(18)))
    title = Label(text=ending.upper(), font_size=dp(28), bold=True, color=color,
                  size_hint_y=None, height=dp(42),
                  outline_width=2, outline_color=(0, 0, 0, 1))
    card.add_widget(title)
    flavor = Label(text=ENDING_FLAVOR.get(ending, ""), italic=True,
                   font_size=dp(FONT_SIZES["small"]), color=COLORS["text"],
                   halign="center", valign="top", size_hint_y=None)
    flavor.bind(width=lambda w, *_: setattr(w, "text_size", (w.width, None)))
    flavor.bind(texture_size=lambda w, *_: setattr(w, "height", w.texture_size[1]))
    card.add_widget(flavor)
    card.add_widget(Widget(size_hint_y=None, height=dp(10)))

    for label, value in (stats or []):
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(26))
        left = Label(text=str(label), font_size=dp(FONT_SIZES["small"]),
                     color=COLORS["muted"], halign="left", valign="middle")
        left.bind(size=left.setter("text_size"))
        right = Label(text=str(value), font_size=dp(FONT_SIZES["body"]), bold=True,
                      color=COLORS["text"], halign="right", valign="middle")
        right.bind(size=right.setter("text_size"))
        row.add_widget(left)
        row.add_widget(right)
        card.add_widget(row)

    card.add_widget(Widget(size_hint_y=None, height=dp(14)))
    btn = Button(text="Return to Title", bold=True,
                 font_size=dp(FONT_SIZES["button"]),
                 background_normal="", background_down="",
                 background_color=(0, 0, 0, 0), color=COLORS["bg_2"],
                 size_hint_y=None, height=dp(50))
    with btn.canvas.before:
        Color(*color)
        brect = RoundedRectangle(pos=btn.pos, size=btn.size, radius=[dp(12)])
    btn.bind(pos=lambda w, *_: setattr(brect, "pos", w.pos),
             size=lambda w, *_: setattr(brect, "size", w.size))

    def done(*_):
        m.dismiss()
        if on_done:
            on_done()
    btn.bind(on_release=done)
    card.add_widget(btn)
    scrim.add_widget(card)
    scrim.add_widget(Widget())
    m.open()
    title.opacity = 0
    Animation(opacity=1, d=0.5).start(title)
