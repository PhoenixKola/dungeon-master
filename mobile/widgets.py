"""Reusable Kivy widgets for the mobile UI.

Rounded buttons with press feedback, smooth gradient stat bars, rounded
cards, chips, toasts and a color-coded scrolling log. Class names and the
public methods used by the screens are kept stable.
"""

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle, Rectangle, Line
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from mobile.theme import COLORS, FONT_SIZES, BUTTON_HEIGHT, RADIUS, shade, with_alpha


# --------------------------------------------------------------------------- #
#  Buttons
# --------------------------------------------------------------------------- #
class ThemedButton(Button):
    """Flat rounded button with a hover/press lift and disabled styling."""

    def __init__(self, bg_color=None, fg_color=None, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_disabled_normal = ""
        self.background_color = (0, 0, 0, 0)   # we draw our own bg
        self._bg_color = bg_color or COLORS["panel_3"]
        self._fg_color = fg_color or COLORS["text"]
        self.color = self._fg_color
        self.font_size = dp(FONT_SIZES["button"])
        self.size_hint_y = None
        self.height = dp(BUTTON_HEIGHT)
        self.bold = True
        with self.canvas.before:
            self._col = Color(*self._bg_color)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(RADIUS)])
        self.bind(pos=self._sync, size=self._sync, state=self._on_state, disabled=self._on_state)
        self._on_state()  # buttons constructed disabled must style as disabled

    def _sync(self, *_):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def _on_state(self, *_):
        if self.disabled:
            self._col.rgba = shade(self._bg_color, -0.50)
            self.color = with_alpha(self._fg_color, 0.38)
        elif self.state == "down":
            self._col.rgba = shade(self._bg_color, -0.18)
            self.color = self._fg_color
        else:
            self._col.rgba = self._bg_color
            self.color = self._fg_color


class AccentButton(ThemedButton):
    def __init__(self, **kwargs):
        super().__init__(bg_color=COLORS["accent"], fg_color=COLORS["bg_2"], **kwargs)


class DangerButton(ThemedButton):
    def __init__(self, **kwargs):
        super().__init__(bg_color=(0.612, 0.239, 0.239, 1), **kwargs)


class GoldButton(ThemedButton):
    def __init__(self, **kwargs):
        super().__init__(bg_color=COLORS["accent_2"], fg_color=COLORS["bg_2"], **kwargs)


class GhostButton(ThemedButton):
    """Low-emphasis button: transparent fill, 1px border, muted-light text."""

    def __init__(self, border_color=None, **kwargs):
        kwargs.setdefault("fg_color", COLORS["text"])
        super().__init__(bg_color=(0, 0, 0, 0), **kwargs)
        with self.canvas.before:
            self._ghost_col = Color(*(border_color or COLORS["border"]))
            self._ghost_line = Line(width=dp(1.1),
                                    rounded_rectangle=(0, 0, 0, 0, dp(RADIUS)))
        self.bind(pos=self._sync_ghost, size=self._sync_ghost)
        self._on_state()  # re-style now that the ghost border exists

    def _sync_ghost(self, *_):
        self._ghost_line.rounded_rectangle = (self.x, self.y, self.width,
                                              self.height, dp(RADIUS))

    def _on_state(self, *_):
        if not hasattr(self, "_ghost_col"):
            return  # super().__init__ styling pass; ghost visuals not built yet
        if self.disabled:
            self.color = with_alpha(self._fg_color, 0.32)
            self._ghost_col.rgba = with_alpha(COLORS["border"], 0.4)
        elif self.state == "down":
            self._col.rgba = with_alpha(COLORS["text"], 0.10)
            self.color = self._fg_color
        else:
            self._col.rgba = (0, 0, 0, 0)
            self.color = self._fg_color
            self._ghost_col.rgba = COLORS["border"]


class DirButton(ThemedButton):
    """Compass exit pill: tonal accent fill with accent text (e.g. '▲ North')."""

    def __init__(self, **kwargs):
        kwargs.setdefault("font_size", dp(FONT_SIZES["small"] + 1))
        super().__init__(bg_color=with_alpha(COLORS["accent"], 0.16),
                         fg_color=COLORS["accent"], **kwargs)
        self.height = dp(46)


# --------------------------------------------------------------------------- #
#  Bars
# --------------------------------------------------------------------------- #
class _BarCanvas(Widget):
    """A rounded, gradient-aware progress bar drawn on the canvas, animated."""

    def __init__(self, color, gradient=False, **kwargs):
        super().__init__(**kwargs)
        self._color = color
        self.gradient = gradient
        self._ratio = 1.0
        self._shown = 1.0
        self._anim_ev = None  # scheduled only while the bar is moving
        with self.canvas:
            self._track_col = Color(*shade(COLORS["bg_2"], -0.2))
            self._track = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(6)])
            self._fill_col = Color(*color)
            self._fill = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(6)])
        self.bind(pos=self._redraw, size=self._redraw)

    def set_ratio(self, ratio):
        self._ratio = max(0.0, min(1.0, ratio))
        # Tick only while there is distance to cover; _animate unschedules
        # itself once settled so idle bars cost zero CPU.
        if self._anim_ev is None and abs(self._ratio - self._shown) >= 0.005:
            self._anim_ev = Clock.schedule_interval(self._animate, 1 / 60.0)

    def _fill_color(self, ratio):
        if not self.gradient:
            return self._color
        if ratio > 0.5:
            return _lerp(COLORS["warning"], COLORS["good"], (ratio - 0.5) * 2)
        return _lerp(COLORS["hp"], COLORS["warning"], ratio * 2)

    def _animate(self, _dt):
        if abs(self._ratio - self._shown) < 0.005:
            self._shown = self._ratio
            self._redraw()
            if self._anim_ev is not None:
                self._anim_ev.cancel()
                self._anim_ev = None
            return
        self._shown += (self._ratio - self._shown) * 0.25
        self._redraw()

    def _redraw(self, *_):
        self._track.pos = self.pos
        self._track.size = self.size
        w = self.width * self._shown
        self._fill.pos = self.pos
        self._fill.size = (w, self.height)
        self._fill_col.rgba = self._fill_color(self._shown)


def _lerp(c1, c2, t):
    return tuple(c1[i] + (c2[i] - c1[i]) * t for i in range(4))


class StatBar(BoxLayout):
    """Labelled animated bar. update(current, maximum, label) keeps the old API."""

    def __init__(self, label_text="HP", color=None, gradient=False, **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(40),
                         spacing=dp(3), padding=[dp(2), 0], **kwargs)
        self._label = Label(text=label_text, font_size=dp(FONT_SIZES["small"]),
                            color=COLORS["text"], size_hint_y=None, height=dp(16),
                            halign="left", bold=True)
        self._label.bind(size=self._label.setter("text_size"))
        self._bar = _BarCanvas(color or COLORS["hp"], gradient=gradient,
                               size_hint_y=None, height=dp(16))
        self.add_widget(self._label)
        self.add_widget(self._bar)

    def update(self, current, maximum, label=None):
        if label:
            self._label.text = label
        maximum = max(1, maximum)
        self._bar.set_ratio(current / maximum)


# --------------------------------------------------------------------------- #
#  Labels & containers
# --------------------------------------------------------------------------- #
class AutoLabel(Label):
    """Label that wraps to its width and grows to fit its text — the cure for
    every truncated fixed-height label. Give it a color/halign and forget it."""

    def __init__(self, **kwargs):
        kwargs.setdefault("font_size", dp(FONT_SIZES["body"]))
        kwargs.setdefault("color", COLORS["text"])
        kwargs.setdefault("halign", "left")
        kwargs.setdefault("valign", "top")
        kwargs.setdefault("markup", True)
        kwargs.setdefault("size_hint_y", None)
        super().__init__(**kwargs)
        self.bind(width=lambda *_: setattr(self, "text_size", (self.width, None)))
        self.bind(texture_size=lambda *_: setattr(self, "height", self.texture_size[1]))


class SectionTitle(Label):
    def __init__(self, **kwargs):
        super().__init__(font_size=dp(FONT_SIZES["header"]), color=COLORS["accent"],
                         size_hint_y=None, height=dp(30), halign="left", bold=True, **kwargs)
        self.bind(size=self.setter("text_size"))


class BodyLabel(Label):
    def __init__(self, **kwargs):
        kwargs.setdefault("font_size", dp(FONT_SIZES["body"]))
        kwargs.setdefault("color", COLORS["text"])
        kwargs.setdefault("halign", "left")
        kwargs.setdefault("valign", "top")
        kwargs.setdefault("markup", True)
        super().__init__(**kwargs)
        self.bind(size=self.setter("text_size"))


class MutedLabel(BodyLabel):
    def __init__(self, **kwargs):
        kwargs.setdefault("color", COLORS["muted"])
        super().__init__(**kwargs)


class Chip(Label):
    """Small rounded status pill."""

    def __init__(self, text="", color=None, **kwargs):
        color = color or COLORS["muted"]
        super().__init__(text=text, font_size=dp(FONT_SIZES["tiny"]), bold=True,
                         color=color, size_hint=(None, None), height=dp(22),
                         padding=(dp(8), 0), **kwargs)
        self.bind(texture_size=lambda *_: setattr(self, "width", self.texture_size[0] + dp(16)))
        with self.canvas.before:
            Color(*with_alpha(color, 0.16))
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size


class HeaderBar(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="horizontal", size_hint_y=None, height=dp(54),
                         padding=[dp(14), dp(8)], spacing=dp(8), **kwargs)
        with self.canvas.before:
            Color(*COLORS["panel"])
            self._bg = Rectangle(pos=self.pos, size=self.size)
            Color(*COLORS["border_soft"])
            self._line = Rectangle(pos=self.pos, size=(self.width, dp(1)))
        self.bind(pos=self._update_bg, size=self._update_bg)

    def _update_bg(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._line.pos = self.pos
        self._line.size = (self.width, dp(1))


class CardPanel(BoxLayout):
    def __init__(self, border_color=None, auto_height=False, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", dp(12))
        kwargs.setdefault("spacing", dp(6))
        self._fill = kwargs.pop("fill_color", COLORS["panel"])
        if auto_height:
            kwargs.setdefault("size_hint_y", None)
        super().__init__(**kwargs)
        if auto_height:
            self.bind(minimum_height=self.setter("height"))
        with self.canvas.before:
            self._col = Color(*self._fill)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(RADIUS)])
            self._border_col = Color(*(border_color or COLORS["border_soft"]))
            self._border = Line(width=dp(1), rounded_rectangle=(0, 0, 0, 0, dp(RADIUS)))
        self.bind(pos=self._update_bg, size=self._update_bg)

    def set_fill(self, color):
        self._col.rgba = color

    def set_border(self, color):
        self._border_col.rgba = color

    def _update_bg(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._border.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(RADIUS))


# --------------------------------------------------------------------------- #
#  Scrolling, color-coded log
# --------------------------------------------------------------------------- #
def classify_line(text):
    low = text.lower().strip()
    if low.startswith("[") and low.endswith("]"):
        return COLORS["text"], True
    if low.startswith("===") or low.startswith("ending:"):
        return COLORS["gold"], True
    if "level up" in low or "you learn" in low or "defeated" in low or "found:" in low or low.startswith("you escape"):
        return COLORS["good"], False
    if "game over" in low or "collapse" in low or "hits you" in low or "you take" in low:
        return COLORS["danger"], False
    if any(w in low for w in ("firebolt", "frost", "lightning", "drain", "barrier", "ignite", "cast")):
        return COLORS["xp"], False
    if "gold" in low or "discount" in low:
        return COLORS["gold"], False
    if low.startswith("objective") or low.startswith("hint") or "blessing" in low:
        return COLORS["warning"], False
    if low.startswith("exits:") or low.startswith("enemies:") or low.startswith("  "):
        return COLORS["muted"], False
    return COLORS["text"], False


class ScrollableLog(ScrollView):
    def __init__(self, **kwargs):
        super().__init__(do_scroll_x=False, bar_width=dp(4),
                         bar_color=COLORS["border"], **kwargs)
        self._layout = GridLayout(cols=1, size_hint_y=None, spacing=dp(4),
                                  padding=[dp(16), dp(8)])
        self._layout.bind(minimum_height=self._layout.setter("height"))
        self.add_widget(self._layout)

    def add_line(self, text, color=None, animate=False):
        stripped = text.strip()
        if stripped == "":
            # paragraph gap between action blocks
            self._layout.add_widget(Widget(size_hint_y=None, height=dp(10)))
            return
        col, bold = classify_line(text)
        is_room = stripped.startswith("[") and stripped.endswith("]")
        if is_room:
            text = stripped.strip("[] ").upper()
            col = COLORS["accent"]
        lbl = Label(text=text, color=color or col,
                    font_size=dp(FONT_SIZES["body"] + (1 if is_room else 1)),
                    size_hint_y=None, halign="left", valign="top", markup=True,
                    bold=bold, line_height=1.15)
        lbl.bind(width=lambda w, *_: setattr(w, "text_size", (w.width, None)))
        lbl.bind(texture_size=lambda w, *_: setattr(w, "height", max(dp(18), w.texture_size[1])))
        if animate:
            lbl.opacity = 0
            Animation(opacity=1, d=0.35, t="out_quad").start(lbl)
        self._layout.add_widget(lbl)
        Clock.schedule_once(lambda _dt: setattr(self, "scroll_y", 0), 0)

    def clear(self):
        self._layout.clear_widgets()

    def set_lines(self, lines, new_count=0):
        """Rebuild the feed; the last `new_count` lines fade in as fresh story."""
        self._layout.clear_widgets()
        total = len(lines)
        for i, line in enumerate(lines):
            self.add_line(line, animate=(total - i) <= new_count)


# --------------------------------------------------------------------------- #
#  Toast
# --------------------------------------------------------------------------- #
class Toast(BoxLayout):
    """Transient notification that slides in at the top and fades out."""

    @staticmethod
    def show(text, color=None, duration=2.0):
        color = color or COLORS["accent"]
        toast = Toast(text, color)
        Window.add_widget(toast)
        toast.opacity = 0
        toast._slide_in()
        Clock.schedule_once(lambda _dt: toast._dismiss(), duration)

    def __init__(self, text, color, **kwargs):
        super().__init__(orientation="vertical", size_hint=(None, None),
                         padding=(dp(16), dp(10)), **kwargs)
        lbl = Label(text=text, font_size=dp(FONT_SIZES["body"]), color=color,
                    bold=True, halign="center", valign="middle", markup=True)
        lbl.bind(texture_size=self._fit)
        self.add_widget(lbl)
        self._lbl = lbl
        with self.canvas.before:
            Color(*shade(color, -0.55))
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(RADIUS)])
            self._bcol = Color(*color)
            self._border = Line(width=dp(1.2), rounded_rectangle=(0, 0, 0, 0, dp(RADIUS)))
        self.bind(pos=self._sync, size=self._sync)

    def _fit(self, _w, size):
        self.width = min(Window.width - dp(40), size[0] + dp(32))
        self.height = size[1] + dp(20)
        self._lbl.text_size = (self.width - dp(32), None)
        self.center_x = Window.width / 2
        self.top = Window.height - dp(40)

    def _sync(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._border.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(RADIUS))

    def _slide_in(self):
        Animation(opacity=1, d=0.18).start(self)

    def _dismiss(self):
        anim = Animation(opacity=0, d=0.35)
        anim.bind(on_complete=lambda *_: Window.remove_widget(self))
        anim.start(self)


# --------------------------------------------------------------------------- #
#  Bottom navigation bar
# --------------------------------------------------------------------------- #
class NavItem(Button):
    """Vector icon + label tab (Kivy's Roboto has no symbol glyphs, so the
    icons are drawn with canvas primitives). Active = accent + top indicator."""

    def __init__(self, icon, label, **kwargs):
        super().__init__(text=label, halign="center", valign="bottom",
                         font_size=dp(FONT_SIZES["tiny"] + 1), bold=True,
                         background_normal="", background_down="",
                         background_disabled_normal="",
                         background_color=(0, 0, 0, 0), color=COLORS["muted"],
                         padding=(0, dp(6)),
                         **kwargs)
        self.bind(size=self.setter("text_size"))
        self.icon = icon
        self._active = False
        with self.canvas.before:
            self._ind_col = Color(0, 0, 0, 0)
            self._ind = RoundedRectangle(pos=self.pos, size=(0, 0), radius=[dp(2)])
        with self.canvas.after:
            self._icon_col = Color(*COLORS["muted"])
            self._icon_group = []
        self.bind(pos=self._sync, size=self._sync, disabled=self._restyle)

    def set_active(self, active):
        self._active = active
        self._restyle()

    def _restyle(self, *_):
        if self.disabled:
            c = with_alpha(COLORS["muted"], 0.35)
            self._ind_col.rgba = (0, 0, 0, 0)
        elif self._active:
            c = COLORS["accent"]
            self._ind_col.rgba = COLORS["accent"]
        else:
            c = COLORS["muted"]
            self._ind_col.rgba = (0, 0, 0, 0)
        self.color = c
        self._icon_col.rgba = c
        self._sync()

    def _sync(self, *_):
        w = self.width * 0.44
        self._ind.pos = (self.center_x - w / 2, self.top - dp(3))
        self._ind.size = (w, dp(3))
        self._draw_icon()

    def _draw_icon(self):
        # clear previous icon instructions
        for instr in self._icon_group:
            self.canvas.after.remove(instr)
        self._icon_group = []
        cx = self.center_x
        cy = self.top - dp(22)          # icon center, above the label
        s = dp(9)                        # icon half-size
        lw = dp(1.5)
        add = self._icon_group.append
        self.canvas.after.add(self._icon_col)

        def line(points, close=False):
            ln = Line(points=points, width=lw, close=close,
                      joint="round", cap="round")
            self.canvas.after.add(ln)
            add(ln)

        def circle(x, y, r):
            ln = Line(circle=(x, y, r), width=lw)
            self.canvas.after.add(ln)
            add(ln)

        if self.icon == "bag":
            line([cx - s, cy - s, cx + s, cy - s, cx + s * 0.8, cy + s * 0.5,
                  cx - s * 0.8, cy + s * 0.5], close=True)
            ln = Line(bezier=[cx - s * 0.45, cy + s * 0.5, cx, cy + s * 1.5,
                              cx + s * 0.45, cy + s * 0.5], width=lw)
            self.canvas.after.add(ln)
            add(ln)
        elif self.icon == "spells":  # 4-point sparkle
            line([cx, cy - s, cx + s * 0.28, cy - s * 0.28, cx + s, cy,
                  cx + s * 0.28, cy + s * 0.28, cx, cy + s,
                  cx - s * 0.28, cy + s * 0.28, cx - s, cy,
                  cx - s * 0.28, cy - s * 0.28], close=True)
        elif self.icon == "journal":  # book
            line([cx - s, cy - s, cx + s, cy - s, cx + s, cy + s,
                  cx - s, cy + s], close=True)
            line([cx - s * 0.35, cy - s, cx - s * 0.35, cy + s])
        elif self.icon == "shop":  # coin
            circle(cx, cy, s)
            line([cx - s * 0.4, cy, cx + s * 0.4, cy])
        elif self.icon == "menu":  # 3 bars
            for i in (-1, 0, 1):
                line([cx - s, cy + i * s * 0.62, cx + s, cy + i * s * 0.62])
        elif self.icon == "map":  # folded map
            line([cx - s, cy - s * 0.75, cx - s * 0.33, cy - s * 0.4,
                  cx + s * 0.33, cy - s * 0.75, cx + s, cy - s * 0.4,
                  cx + s, cy + s * 0.75, cx + s * 0.33, cy + s * 0.4,
                  cx - s * 0.33, cy + s * 0.75, cx - s, cy + s * 0.4], close=True)
            line([cx - s * 0.33, cy - s * 0.4, cx - s * 0.33, cy + s * 0.75])
            line([cx + s * 0.33, cy - s * 0.75, cx + s * 0.33, cy + s * 0.4])
        elif self.icon == "world":  # compass: circle + needle diamond
            circle(cx, cy, s)
            line([cx, cy - s * 0.55, cx + s * 0.3, cy, cx, cy + s * 0.55,
                  cx - s * 0.3, cy], close=True)


class NavBar(BoxLayout):
    """Bottom tab bar: panel background, top hairline, evenly spaced NavItems.

    items: list of (icon_key, label, callback). set_active(label) highlights one.
    """

    def __init__(self, items, **kwargs):
        super().__init__(orientation="horizontal", size_hint_y=None,
                         height=dp(62), padding=[dp(6), dp(4)], spacing=dp(4),
                         **kwargs)
        with self.canvas.before:
            Color(*COLORS["bg_2"])
            self._bg = Rectangle(pos=self.pos, size=self.size)
            Color(*COLORS["border_soft"])
            self._line = Rectangle(pos=self.pos, size=(self.width, dp(1)))
        self.bind(pos=self._upd, size=self._upd)
        self._items = {}
        for icon, label, callback in items:
            item = NavItem(icon, label)
            item.bind(on_release=lambda _w, cb=callback: cb())
            self.add_widget(item)
            self._items[label] = item

    def set_active(self, label):
        for name, item in self._items.items():
            item.set_active(name == label)

    def set_enabled(self, label, enabled):
        if label in self._items:
            self._items[label].disabled = not enabled

    def _upd(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._line.pos = (self.x, self.top - dp(1))
        self._line.size = (self.width, dp(1))


# --------------------------------------------------------------------------- #
#  Screen header (one header to rule every sub-screen)
# --------------------------------------------------------------------------- #
class ScreenHeader(BoxLayout):
    """Full-bleed 56dp header: optional '‹ Back' chevron, left-aligned bold
    title, optional right-side widget (e.g. a Chip)."""

    def __init__(self, title="", on_back=None, right_widget=None, **kwargs):
        super().__init__(orientation="horizontal", size_hint_y=None, height=dp(56),
                         padding=[dp(16), dp(8)], spacing=dp(10), **kwargs)
        with self.canvas.before:
            Color(*COLORS["bg_2"])
            self._bg = Rectangle(pos=self.pos, size=self.size)
            Color(*COLORS["border_soft"])
            self._line = Rectangle(pos=self.pos, size=(0, 0))
        self.bind(pos=self._upd, size=self._upd)

        if on_back:
            back = Button(text="‹", font_size=dp(26), bold=True,
                          background_normal="", background_down="",
                          background_color=(0, 0, 0, 0), color=COLORS["muted"],
                          size_hint=(None, None), size=(dp(36), dp(40)))
            back.bind(on_release=lambda *_: on_back())
            self.add_widget(back)

        self.title_lbl = Label(text=title, font_size=dp(FONT_SIZES["header"] + 1),
                               bold=True, color=COLORS["text"],
                               halign="left", valign="middle")
        self.title_lbl.bind(size=self.title_lbl.setter("text_size"))
        self.add_widget(self.title_lbl)

        if right_widget is not None:
            self.add_widget(right_widget)

    def _upd(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._line.pos = self.pos
        self._line.size = (self.width, dp(1))


# Tab order used for directional slide transitions between nav screens.
NAV_ORDER = ["game", "map", "inventory", "spells", "journal", "shop", "settings"]


def nav_to(manager, name):
    """Switch screens with a direction-aware slide (left/right by tab order);
    non-nav screens (combat, dialogue...) get a quick fade instead."""
    from kivy.uix.screenmanager import SlideTransition, FadeTransition
    cur, new = manager.current, name
    if cur in NAV_ORDER and new in NAV_ORDER:
        direction = "left" if NAV_ORDER.index(new) > NAV_ORDER.index(cur) else "right"
        manager.transition = SlideTransition(direction=direction, duration=0.18)
    else:
        manager.transition = FadeTransition(duration=0.12)
    manager.current = name


def fade_to(manager, name):
    """Quick fade for modal-ish flows (combat, dialogue, save/load)."""
    from kivy.uix.screenmanager import FadeTransition
    manager.transition = FadeTransition(duration=0.12)
    manager.current = name


def make_navbar(screen, ctrl, active):
    """Standard bottom NavBar for a main screen. Call in on_pre_enter/refresh:
    navbar.set_active(label); navbar.set_enabled('Shop', ctrl.has_shop())."""
    sm = lambda name: nav_to(screen.manager, name)  # noqa: E731
    bar = NavBar([
        ("world", "World", lambda: sm("game")),
        ("map", "Map", lambda: sm("map")),
        ("bag", "Bag", lambda: sm("inventory")),
        ("spells", "Spells", lambda: sm("spells")),
        ("journal", "Journal", lambda: sm("journal")),
        ("shop", "Shop", lambda: (ctrl.has_shop() and sm("shop"))),
        ("menu", "Menu", lambda: sm("settings")),
    ])
    bar.set_active(active)
    return bar


# --------------------------------------------------------------------------- #
#  Empty state
# --------------------------------------------------------------------------- #
class EmptyState(BoxLayout):
    """Centered glyph + title + hint for otherwise-empty lists/screens."""

    def __init__(self, glyph="☾", title="Nothing here", hint="", **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", dp(24))
        kwargs.setdefault("spacing", dp(6))
        super().__init__(**kwargs)
        self.add_widget(Widget())  # top spring
        g = Label(text=glyph, font_size=dp(44), color=with_alpha(COLORS["muted"], 0.55),
                  size_hint_y=None, height=dp(64), halign="center")
        t = Label(text=title, font_size=dp(FONT_SIZES["header"]), bold=True,
                  color=COLORS["text"], size_hint_y=None, height=dp(28), halign="center")
        self.add_widget(g)
        self.add_widget(t)
        if hint:
            h = Label(text=hint, font_size=dp(FONT_SIZES["small"]),
                      color=COLORS["muted"], size_hint_y=None, height=dp(22),
                      halign="center")
            self.add_widget(h)
        self.add_widget(Widget())  # bottom spring


# --------------------------------------------------------------------------- #
#  Modal
# --------------------------------------------------------------------------- #
class AppModal(ModalView):
    """Rounded dark modal card: title row, .body container, optional actions.

    modal = AppModal("How to Play"); modal.body.add_widget(...);
    modal.add_action(AccentButton(...)); modal.open()
    """

    def __init__(self, title="", **kwargs):
        kwargs.setdefault("size_hint", (0.92, None))
        kwargs.setdefault("height", dp(480))
        kwargs.setdefault("auto_dismiss", True)
        super().__init__(background="", background_color=(0, 0, 0, 0.55), **kwargs)
        self._card = CardPanel(padding=dp(16), spacing=dp(10),
                               fill_color=COLORS["panel"],
                               border_color=COLORS["border"])
        title_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(34))
        t = Label(text=title, font_size=dp(FONT_SIZES["header"]), bold=True,
                  color=COLORS["accent"], halign="left", valign="middle")
        t.bind(size=t.setter("text_size"))
        title_row.add_widget(t)
        close = Button(text="✕", size_hint=(None, None), size=(dp(34), dp(34)),
                       background_normal="", background_down="",
                       background_color=(0, 0, 0, 0), color=COLORS["muted"],
                       font_size=dp(16), bold=True)
        close.bind(on_release=lambda *_: self.dismiss())
        title_row.add_widget(close)
        self._card.add_widget(title_row)

        self.body = BoxLayout(orientation="vertical", spacing=dp(8))
        self._card.add_widget(self.body)

        self._actions = BoxLayout(orientation="horizontal", size_hint_y=None,
                                  height=0, spacing=dp(8))
        self._card.add_widget(self._actions)
        super().add_widget(self._card)

    def add_action(self, btn):
        self._actions.height = dp(52)
        self._actions.add_widget(btn)
