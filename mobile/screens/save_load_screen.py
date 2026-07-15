import time

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle, Ellipse

from mobile.theme import COLORS, FONT_SIZES, SPACING, with_alpha
from mobile.widgets import (
    AccentButton, GhostButton, ThemedButton, ScreenHeader,
    CardPanel, EmptyState, Toast,
)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])

CLASS_GLYPH = {"warrior": "W", "rogue": "R", "mage": "M"}
CLASS_TINT = {
    "warrior": (0.85, 0.55, 0.35, 1),
    "rogue": (0.45, 0.85, 0.60, 1),
    "mage": (0.55, 0.65, 1.0, 1),
}


class _ClassMedallion(Widget):
    """Small tinted circle with the class initial."""

    def __init__(self, class_name, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (dp(44), dp(44)))
        super().__init__(**kwargs)
        key = (class_name or "").lower()
        tint = CLASS_TINT.get(key, COLORS["accent"])
        with self.canvas:
            Color(*with_alpha(tint, 0.18))
            self._disc = Ellipse(pos=self.pos, size=self.size)
        self._lbl = Label(text=CLASS_GLYPH.get(key, "?"), bold=True,
                          font_size=dp(18), color=tint,
                          size_hint=(None, None))
        self.add_widget(self._lbl)
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_):
        self._disc.pos = self.pos
        self._disc.size = self.size
        self._lbl.size = self.size
        self._lbl.pos = self.pos


class SaveLoadScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="save_load", **kwargs)
        self.ctrl = ctrl
        self._mode = "save"

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        self._header = ScreenHeader(title="Save Game", on_back=lambda: self._go_back())
        self._title_lbl = self._header.title_lbl
        root.add_widget(self._header)

        self._body = BoxLayout(orientation="vertical", padding=[LG, MD])
        sv = ScrollView(do_scroll_x=False)
        self._slots_layout = GridLayout(cols=1, spacing=MD, size_hint_y=None,
                                        padding=[0, 0, 0, MD])
        self._slots_layout.bind(minimum_height=self._slots_layout.setter("height"))
        sv.add_widget(self._slots_layout)
        self._body.add_widget(sv)
        root.add_widget(self._body)

        # footer: only meaningful in save mode; toggled by set_mode()
        self._footer = BoxLayout(orientation="vertical", size_hint_y=None,
                                 height=dp(68), padding=[LG, SM])
        self._new_slot_btn = AccentButton(text="Save to New Slot")
        self._new_slot_btn.bind(on_release=lambda _: self._save_new())
        self._footer.add_widget(self._new_slot_btn)
        root.add_widget(self._footer)

        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def set_mode(self, mode):
        self._mode = mode
        self._title_lbl.text = "Save Game" if mode == "save" else "Load Game"
        self._sync_footer()

    def _sync_footer(self):
        show = self._mode == "save"
        self._footer.height = dp(68) if show else 0
        self._footer.opacity = 1 if show else 0
        self._new_slot_btn.disabled = not show

    def on_enter(self, *args):
        self._sync_footer()
        self.refresh()

    def refresh(self):
        self._slots_layout.clear_widgets()
        saves = self.ctrl.get_saves()
        if not saves:
            if self._mode == "load":
                self._slots_layout.add_widget(
                    EmptyState("( )", "No saves yet",
                               "Your adventures will appear here.",
                               size_hint_y=None, height=dp(320)))
            else:
                self._slots_layout.add_widget(
                    EmptyState("+", "No save slots",
                               "Use the button below to create one.",
                               size_hint_y=None, height=dp(320)))
            return
        for save_info in saves:
            self._slots_layout.add_widget(self._make_save_card(save_info))

    def _make_save_card(self, save_info):
        card = CardPanel(size_hint_y=None, height=dp(128), padding=MD, spacing=SM)

        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(46),
                        spacing=MD)
        top.add_widget(_ClassMedallion(save_info.get("class_name", "")))

        names = BoxLayout(orientation="vertical")
        title = Label(text=f"{save_info.get('name', '?')}  ·  Lv {save_info.get('level', 1)}",
                      font_size=dp(FONT_SIZES["body"]), bold=True,
                      color=COLORS["text"], halign="left", valign="middle")
        title.bind(size=title.setter("text_size"))
        names.add_widget(title)
        ts = save_info.get("timestamp", 0)
        when = time.strftime("%b %d, %H:%M", time.localtime(ts)) if ts else "unknown"
        sub = Label(text=f"{save_info.get('class_name', '?')}  ·  "
                         f"{save_info.get('location', '?')}  ·  {when}",
                    font_size=dp(FONT_SIZES["small"]), color=COLORS["muted"],
                    halign="left", valign="middle")
        sub.bind(size=sub.setter("text_size"))
        names.add_widget(sub)
        top.add_widget(names)
        card.add_widget(top)

        btns = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(46),
                         spacing=SM)
        slot = save_info.get("slot", "save1")
        if self._mode == "load":
            main_btn = AccentButton(text="Load", font_size=dp(FONT_SIZES["small"]))
            main_btn.bind(on_release=lambda _, s=slot: self._load(s))
        else:
            main_btn = AccentButton(text="Overwrite", font_size=dp(FONT_SIZES["small"]))
            main_btn.bind(on_release=lambda _, s=slot: self._save(s))
        main_btn.height = dp(46)
        btns.add_widget(main_btn)

        del_btn = GhostButton(text="Delete", font_size=dp(FONT_SIZES["small"]),
                              fg_color=COLORS["danger"], size_hint_x=0.45,
                              border_color=with_alpha(COLORS["danger"], 0.5))
        del_btn.height = dp(46)
        del_btn.bind(on_release=lambda _, s=slot: self._delete(s))
        btns.add_widget(del_btn)
        card.add_widget(btns)
        return card

    def _save(self, slot):
        self.ctrl.save_game(slot)
        Toast.show("Game saved.", color=COLORS["good"], duration=1.4)
        self.refresh()

    def _save_new(self):
        slot = f"save_{int(time.time())}"
        self.ctrl.save_game(slot)
        Toast.show("Game saved.", color=COLORS["good"], duration=1.4)
        self.refresh()

    def _load(self, slot):
        self.ctrl.load_game(slot)
        self.manager.current = "game"

    def _delete(self, slot):
        self.ctrl.delete_save(slot)
        self.refresh()

    def _go_back(self):
        if self.ctrl.has_player():
            self.manager.current = "game"
        else:
            self.manager.current = "start"
