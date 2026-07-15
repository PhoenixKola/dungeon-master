from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle

from mobile.theme import COLORS, FONT_SIZES, SPACING
from mobile.widgets import (AccentButton, AutoLabel, GhostButton, ThemedButton,
                            ScreenHeader, CardPanel, MutedLabel, fade_to)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])


class DialogueScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="dialogue", **kwargs)
        self.ctrl = ctrl

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        self._header = ScreenHeader(title="Dialogue",
                                     on_back=lambda: self._close())
        root.add_widget(self._header)

        text_wrap = BoxLayout(orientation="vertical", size_hint_y=0.4,
                              padding=[LG, MD])
        text_card = CardPanel(padding=MD)
        text_scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self._dialogue_text = AutoLabel(text="", font_size=dp(FONT_SIZES["body"]),
                                        color=COLORS["text"], line_height=1.2)
        text_scroll.add_widget(self._dialogue_text)
        text_card.add_widget(text_scroll)
        text_wrap.add_widget(text_card)
        root.add_widget(text_wrap)

        sv = ScrollView(do_scroll_x=False)
        self._options_layout = GridLayout(cols=1, spacing=SM, size_hint_y=None,
                                          padding=[LG, SM, LG, SM])
        self._options_layout.bind(minimum_height=self._options_layout.setter("height"))
        sv.add_widget(self._options_layout)
        root.add_widget(sv)

        close_wrap = BoxLayout(orientation="vertical", size_hint_y=None,
                               height=dp(66), padding=[LG, SM])
        close_btn = GhostButton(text="Close")
        close_btn.bind(on_release=lambda _: self._close())
        close_wrap.add_widget(close_btn)
        root.add_widget(close_wrap)

        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def on_enter(self, *args):
        self.refresh()

    def refresh(self):
        room = self.ctrl.get_current_room_summary()
        self._header.title_lbl.text = room.get("npc_name", "Dialogue")

        log_lines = self.ctrl.get_log()
        self._dialogue_text.text = "\n".join(log_lines[-8:])

        self._options_layout.clear_widgets()
        options = self.ctrl.get_dialogue_options()
        if not options:
            self._options_layout.add_widget(
                MutedLabel(text="No dialogue options available.", size_hint_y=None, height=dp(30)))
            return

        for i, option in enumerate(options, 1):
            btn = AccentButton(text=f"{i}. {option['label']}",
                               size_hint_y=None, height=dp(50),
                               font_size=dp(FONT_SIZES["body"]))
            btn.bind(on_release=lambda _, key=option["key"]: self._choose(key))
            self._options_layout.add_widget(btn)

    def _choose(self, key):
        self.ctrl.choose_dialogue(key)
        options = self.ctrl.get_dialogue_options()
        if options:
            self.refresh()
        else:
            self._close()

    def _close(self):
        fade_to(self.manager, "game")
