from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle

from mobile.theme import COLORS, FONT_SIZES, with_alpha
from mobile.widgets import (AccentButton, AutoLabel, GhostButton, ThemedButton,
                            ScreenHeader, CardPanel, BodyLabel, MutedLabel)


class ClassSelectScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="class_select", **kwargs)
        self.ctrl = ctrl
        self._selected_class = "warrior"

        outer = BoxLayout(orientation="vertical")
        with outer.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=outer.pos, size=outer.size)
        outer.bind(pos=self._upd, size=self._upd)
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))

        outer.add_widget(ScreenHeader(
            title="Create Character",
            on_back=lambda: setattr(self.manager, "current", "start")))

        name_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        name_lbl = Label(text="Name:", color=COLORS["text"], size_hint_x=0.25,
                         font_size=dp(FONT_SIZES["body"]))
        self._name_input = TextInput(text="Hero", multiline=False, font_size=dp(FONT_SIZES["body"]),
                                     size_hint_x=0.75, background_color=COLORS["panel_2"],
                                     foreground_color=COLORS["text"])
        name_row.add_widget(name_lbl)
        name_row.add_widget(self._name_input)
        root.add_widget(name_row)

        diff_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        diff_lbl = Label(text="Difficulty:", color=COLORS["text"], size_hint_x=0.25,
                         font_size=dp(FONT_SIZES["body"]))
        self._diff_spinner = Spinner(text="Normal", values=("Story", "Normal", "Hard"),
                                     size_hint_x=0.75, background_color=COLORS["panel_2"],
                                     color=COLORS["text"], font_size=dp(FONT_SIZES["body"]))
        diff_row.add_widget(diff_lbl)
        diff_row.add_widget(self._diff_spinner)
        root.add_widget(diff_row)

        classes_lbl = Label(text="Choose Class", font_size=dp(FONT_SIZES["header"]),
                            color=COLORS["muted"], size_hint_y=None, height=dp(28))
        root.add_widget(classes_lbl)

        self._class_cards = {}
        classes_layout = GridLayout(cols=1, spacing=dp(12), size_hint_y=None,
                                    padding=[0, dp(4)])
        classes_layout.bind(minimum_height=classes_layout.setter("height"))

        class_data = ctrl.get_class_data()
        for cls_name, data in class_data.items():
            card = self._make_class_card(cls_name, data)
            classes_layout.add_widget(card)

        from kivy.uix.scrollview import ScrollView
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(classes_layout)
        root.add_widget(sv)

        start_btn = AccentButton(text="Start Adventure")
        start_btn.bind(on_release=lambda _: self._start_game())
        root.add_widget(start_btn)

        outer.add_widget(root)
        self.add_widget(outer)
        self._highlight_selected()

    def _upd(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def _make_class_card(self, cls_name, data):
        card = CardPanel(auto_height=True, padding=dp(12),
                         spacing=dp(6), border_color=COLORS["border_soft"])
        card.cls_name = cls_name

        title_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24))
        title_row.add_widget(Label(text=cls_name.title(), font_size=dp(FONT_SIZES["header"]),
                                   color=COLORS["accent"], bold=True, halign="left",
                                   size_hint_x=0.6))
        title_row.add_widget(Label(text=f"HP:{data['hp']} ATK:{data['attack']} DEF:{data['defense']}",
                                   font_size=dp(FONT_SIZES["small"]), color=COLORS["muted"],
                                   halign="right", size_hint_x=0.4))
        card.add_widget(title_row)

        card.add_widget(AutoLabel(text=data["description"],
                                  font_size=dp(FONT_SIZES["small"]),
                                  color=COLORS["text"]))
        card.add_widget(AutoLabel(
            text=f"[b]{data['ability']}[/b] - {data['ability_desc']}",
            font_size=dp(FONT_SIZES["small"]), color=COLORS["muted"]))

        card.bind(on_touch_down=lambda w, t: self._select_class(w, t))
        self._class_cards[cls_name] = card
        return card

    def _select_class(self, widget, touch):
        if widget.collide_point(*touch.pos):
            self._selected_class = widget.cls_name
            self._highlight_selected()
            return True
        return False

    def _highlight_selected(self):
        for cls_name, card in self._class_cards.items():
            if cls_name == self._selected_class:
                card.set_fill(with_alpha(COLORS["accent"], 0.16))
                card.set_border(COLORS["accent"])
            else:
                card.set_fill(COLORS["panel"])
                card.set_border(COLORS["border_soft"])

    def _start_game(self):
        name = self._name_input.text.strip() or "Hero"
        difficulty = self._diff_spinner.text.lower()
        self.ctrl.new_game(name, self._selected_class, difficulty)
        self.manager.current = "game"
