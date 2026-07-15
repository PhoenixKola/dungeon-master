import math
import random

from kivy.animation import Animation
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle, Ellipse
from kivy.clock import Clock

from mobile.theme import COLORS, FONT_SIZES, with_alpha
from mobile.widgets import AccentButton, ThemedButton, MutedLabel, BodyLabel


HOW_TO_PLAY = (
    "[b]The Goal[/b]\n"
    "Recover the stolen Moon Relic and decide its fate. Four endings await: "
    "return it (Hero), sell it (Greed), claim its power (Power), or lay it to "
    "rest with the Hermit (Cleanse).\n\n"
    "[b]Getting Started[/b]\n"
    "Talk to Elder Rowan in the Village Square, then gear up at Mira's shop and "
    "Bram's smithy before heading north into the caves.\n\n"
    "[b]Exploring[/b]\n"
    "Tap an exit to travel. Use Look, Search (find secrets), Rest and Talk. "
    "The objective and a hint are always shown at the top.\n\n"
    "[b]Combat[/b]\n"
    "Tap an enemy to target it, then Attack, cast a spell, or use an item. "
    "Defend to reduce damage and watch each enemy's intent. Throw a knife or "
    "fire bomb, poison a foe, or use a smoke bomb to escape.\n\n"
    "[b]Growing Stronger[/b]\n"
    "Win fights for XP, gold and loot. Mages learn spells as they level; the "
    "Priest and Hermit teach more. Reforge weapons at Bram's smithy."
)


class _Starfield(Widget):
    """Slow-twinkling stars behind the title. Runs only while visible."""

    N = 34

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._stars = []   # (Color, Ellipse, phase, speed, base_alpha)
        self._built = None
        self._ev = None
        self._t = 0.0
        self.bind(size=self._build)

    def _build(self, *_):
        # (re)build once the widget has its real size; rebuild if it grows a lot
        if self.width < dp(180) or self.height < dp(320):
            return
        if self._built and abs(self.width - self._built[0]) < dp(60) \
                and abs(self.height - self._built[1]) < dp(60):
            return
        self._built = (self.width, self.height)
        self.canvas.clear()
        self._stars = []
        rng = random.Random(9)
        with self.canvas:
            for _ in range(self.N):
                base = rng.uniform(0.25, 0.9)
                col = Color(0.9, 0.92, 1.0, base)
                r = rng.choice([dp(1), dp(1), dp(1.6), dp(2.2)])
                e = Ellipse(pos=(rng.uniform(0, self.width),
                                 rng.uniform(self.height * 0.35, self.height)),
                            size=(r, r))
                self._stars.append((col, e, rng.uniform(0, 6.28),
                                    rng.uniform(0.4, 1.4), base))

    def start(self):
        if self._ev is None:
            self._ev = Clock.schedule_interval(self._tick, 1 / 12.0)

    def stop(self):
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None

    def _tick(self, dt):
        self._t += dt
        for col, _e, phase, speed, base in self._stars:
            col.a = base * (0.55 + 0.45 * math.sin(self._t * speed + phase))


class _Moon(Widget):
    """Canvas-drawn crescent moon with a soft, slowly breathing halo."""

    HALO_ALPHAS = (0.02, 0.03, 0.04, 0.05, 0.07, 0.09)

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (dp(120), dp(96)))
        kwargs.setdefault("pos_hint", {"center_x": 0.5})
        super().__init__(**kwargs)
        self._breathe = 0.0
        self._ev = None
        with self.canvas:
            self._halos = []
            for a in self.HALO_ALPHAS:
                Color(*with_alpha(COLORS["gold"], a))
                self._halos.append(Ellipse(pos=self.pos, size=(0, 0)))
            Color(0.93, 0.92, 0.86, 1)
            self._disc = Ellipse(pos=self.pos, size=(0, 0))
            Color(*COLORS["bg_2"])
            self._bite = Ellipse(pos=self.pos, size=(0, 0))
        self.bind(pos=self._sync, size=self._sync)
        Clock.schedule_once(self._sync, 0)

    def start(self):
        if self._ev is None:
            self._ev = Clock.schedule_interval(self._tick, 1 / 15.0)

    def stop(self):
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None

    def _tick(self, dt):
        self._breathe += dt
        self._sync()

    def _sync(self, *_):
        r = min(self.height, dp(72)) / 2
        cx, cy = self.center_x, self.center_y
        n = len(self._halos)
        swell = 1.0 + 0.06 * math.sin(self._breathe * 0.8)
        for i, halo in enumerate(self._halos):
            hr = r * (2.8 - i * (1.6 / n)) * swell
            halo.pos = (cx - hr, cy - hr)
            halo.size = (hr * 2, hr * 2)
        self._disc.pos = (cx - r, cy - r)
        self._disc.size = (r * 2, r * 2)
        # offset dark disc carves the crescent
        self._bite.pos = (cx - r + r * 0.55, cy - r + r * 0.28)
        self._bite.size = (r * 2, r * 2)


class StartScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="start", **kwargs)
        self.ctrl = ctrl

        from kivy.uix.floatlayout import FloatLayout
        wrap = FloatLayout()
        with wrap.canvas.before:
            Color(*COLORS["bg_2"])
            self._bg = Rectangle(pos=wrap.pos, size=wrap.size)
        wrap.bind(pos=self._upd, size=self._upd)

        self._stars = _Starfield(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        wrap.add_widget(self._stars)

        root = BoxLayout(orientation="vertical", padding=dp(32), spacing=dp(14),
                         size_hint=(1, 1), pos_hint={"x": 0, "y": 0})

        root.add_widget(BoxLayout(size_hint_y=0.12))

        self._moon = _Moon(size_hint_y=None, height=dp(96))
        root.add_widget(self._moon)

        title = Label(text="DUNGEON MASTER", font_size=dp(34), bold=True,
                      color=COLORS["text"], size_hint_y=None, height=dp(46))
        root.add_widget(title)
        sub = Label(text="A G E N T", font_size=dp(20), bold=True,
                    color=COLORS["accent"], size_hint_y=None, height=dp(28))
        root.add_widget(sub)
        tagline = MutedLabel(text="A dark fantasy RPG beneath a fading moon.",
                             halign="center", size_hint_y=None, height=dp(26),
                             font_size=dp(FONT_SIZES["small"]))
        root.add_widget(tagline)

        root.add_widget(BoxLayout(size_hint_y=0.12))

        new_btn = AccentButton(text="New Adventure", size_hint_x=0.78, pos_hint={"center_x": 0.5})
        new_btn.bind(on_release=lambda _: self._go_new_game())
        root.add_widget(new_btn)

        self._continue_btn = ThemedButton(text="Continue", size_hint_x=0.78, pos_hint={"center_x": 0.5})
        self._continue_btn.bind(on_release=lambda _: self._go_load())
        root.add_widget(self._continue_btn)

        howto_btn = ThemedButton(text="How to Play", size_hint_x=0.78, pos_hint={"center_x": 0.5})
        howto_btn.bind(on_release=lambda _: self._show_howto())
        root.add_widget(howto_btn)

        root.add_widget(BoxLayout(size_hint_y=0.18))
        root.add_widget(MutedLabel(text="v2.0  •  Touch Optimized", size_hint_y=None,
                                   height=dp(20), halign="center",
                                   font_size=dp(FONT_SIZES["tiny"])))
        wrap.add_widget(root)
        self.add_widget(wrap)
        self._menu_btns = [new_btn, self._continue_btn, howto_btn]

    def _upd(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def on_enter(self, *_):
        has_saves = bool(self.ctrl.get_saves())
        self._continue_btn.disabled = not has_saves
        audio = getattr(self.ctrl, "audio", None)
        if audio:
            audio.ensure_music("explore")
        self._stars.start()
        self._moon.start()
        # staggered entrance for the menu
        for i, btn in enumerate(self._menu_btns):
            btn.opacity = 0
            Animation(opacity=1, d=0.3, t="out_quad").start(btn) if i == 0 else                 Clock.schedule_once(
                    lambda _dt, b=btn: Animation(opacity=1, d=0.3, t="out_quad").start(b),
                    0.09 * i)

    def on_leave(self, *_):
        self._stars.stop()
        self._moon.stop()

    def _show_howto(self):
        content = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(12))
        sv = ScrollView(do_scroll_x=False)
        lbl = BodyLabel(text=HOW_TO_PLAY, size_hint_y=None, font_size=dp(FONT_SIZES["small"]))
        lbl.bind(texture_size=lambda *_: setattr(lbl, "height", lbl.texture_size[1]))
        sv.add_widget(lbl)
        content.add_widget(sv)
        popup = Popup(title="How to Play", content=content,
                      size_hint=(0.92, 0.85), separator_color=COLORS["accent"],
                      background_color=COLORS["panel"], title_color=COLORS["accent"])
        close = AccentButton(text="Got it", size_hint_y=None, height=dp(46))
        close.bind(on_release=popup.dismiss)
        content.add_widget(close)
        # let the label know its wrap width once shown
        Clock.schedule_once(lambda _dt: setattr(lbl, "text_size", (sv.width - dp(8), None)), 0.1)
        popup.open()

    def _go_new_game(self):
        self.manager.current = "class_select"

    def _go_load(self):
        self.manager.get_screen("save_load").set_mode("load")
        self.manager.current = "save_load"
