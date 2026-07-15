from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle

from mobile.theme import COLORS, FONT_SIZES, SPACING, with_alpha
from mobile.widgets import (
    AutoLabel, CardPanel, Chip, ScreenHeader, SectionTitle, ThemedButton,
    Toast, make_navbar,
)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])

STATUS_COLORS = {
    "active": COLORS["accent"],
    "completed": COLORS["good"],
    "recovered": COLORS["good"],
    "not started": COLORS["muted"],
}


class JournalScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="journal", **kwargs)
        self.ctrl = ctrl

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        root.add_widget(ScreenHeader(title="Quest Journal"))

        sv = ScrollView(do_scroll_x=False)
        self._content = GridLayout(cols=1, spacing=MD, size_hint_y=None,
                                   padding=[LG, MD, LG, LG])
        self._content.bind(minimum_height=self._content.setter("height"))
        sv.add_widget(self._content)
        root.add_widget(sv)

        hint_wrap = BoxLayout(orientation="vertical", size_hint_y=None,
                              height=dp(62), padding=[LG, SM])
        hint_btn = ThemedButton(text="Get a Hint")
        hint_btn.height = dp(46)
        hint_btn.bind(on_release=lambda _: self._show_hint())
        hint_wrap.add_widget(hint_btn)
        root.add_widget(hint_wrap)

        self._nav = make_navbar(self, ctrl, "Journal")
        root.add_widget(self._nav)
        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def on_enter(self, *args):
        self._nav.set_active("Journal")
        self._nav.set_enabled("Shop", self.ctrl.has_shop())
        self.refresh()

    def refresh(self):
        self._content.clear_widgets()
        journal = self.ctrl.get_journal()

        self._content.add_widget(SectionTitle(text="Quests"))
        for quest in journal.get("quests", []):
            card = CardPanel(auto_height=True, padding=MD, spacing=dp(6))
            top = BoxLayout(orientation="horizontal", size_hint_y=None,
                            height=dp(26), spacing=SM)
            title = Label(text=quest["title"], font_size=dp(FONT_SIZES["body"]),
                          bold=True, color=COLORS["text"],
                          halign="left", valign="middle")
            title.bind(size=title.setter("text_size"))
            top.add_widget(title)
            status = quest["status"]
            s_color = next((c for key, c in STATUS_COLORS.items()
                            if key in status.lower()), COLORS["muted"])
            top.add_widget(Chip(text=status, color=s_color))
            card.add_widget(top)
            card.add_widget(AutoLabel(text=quest["objective"],
                                      font_size=dp(FONT_SIZES["small"]),
                                      color=COLORS["muted"]))
            self._content.add_widget(card)

        notes = journal.get("notes", [])
        if notes:
            self._content.add_widget(SectionTitle(text="Notes"))
            notes_card = CardPanel(auto_height=True, padding=MD, spacing=dp(6))
            for note in notes:
                notes_card.add_widget(AutoLabel(text=f"•  {note}",
                                                font_size=dp(FONT_SIZES["small"]),
                                                color=COLORS["text"]))
            self._content.add_widget(notes_card)

        endings = journal.get("endings", [])
        if endings:
            self._content.add_widget(SectionTitle(text="Possible Endings"))
            end_card = CardPanel(auto_height=True, padding=MD, spacing=dp(6))
            for ending in endings:
                end_card.add_widget(AutoLabel(text=f"•  {ending}",
                                              font_size=dp(FONT_SIZES["small"]),
                                              color=COLORS["muted"]))
            self._content.add_widget(end_card)

    def _show_hint(self):
        hint = self.ctrl.get_hint()
        if hint:
            Toast.show(hint, color=COLORS["warning"], duration=3.5)
