from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle

from mobile.theme import COLORS, FONT_SIZES, SPACING
from mobile.widgets import (
    AccentButton, AutoLabel, CardPanel, Chip, EmptyState, GhostButton,
    ScreenHeader, make_navbar, fade_to,
)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])


class SpellsScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="spells", **kwargs)
        self.ctrl = ctrl
        self._combat_mode = False
        self._target_idx = 0

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        self._mana_chip = Chip(text="0 / 0 mana", color=COLORS["mana"])
        self._header = ScreenHeader(title="Spellbook", right_widget=self._mana_chip)
        root.add_widget(self._header)

        sv = ScrollView(do_scroll_x=False)
        self._spells_layout = GridLayout(cols=1, spacing=MD, size_hint_y=None,
                                         padding=[LG, MD, LG, LG])
        self._spells_layout.bind(minimum_height=self._spells_layout.setter("height"))
        sv.add_widget(self._spells_layout)
        root.add_widget(sv)

        # back row only shown in combat mode (spell picking is a stack flow)
        self._back_wrap = BoxLayout(orientation="vertical", size_hint_y=None,
                                    height=0, padding=[LG, SM])
        self._back_btn = GhostButton(text="Back to Combat")
        self._back_btn.height = dp(46)
        self._back_btn.bind(on_release=lambda _: self._go_back())
        self._back_wrap.add_widget(self._back_btn)
        root.add_widget(self._back_wrap)

        self._nav = make_navbar(self, ctrl, "Spells")
        root.add_widget(self._nav)
        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def set_combat_mode(self, enabled, target_idx=0):
        self._combat_mode = enabled
        self._target_idx = target_idx

    def on_enter(self, *args):
        self._nav.set_active("Spells")
        self._nav.set_enabled("Shop", self.ctrl.has_shop())
        self.refresh()

    def refresh(self):
        summary = self.ctrl.get_player_summary()
        self._mana_chip.text = f"{summary.get('mana', 0)} / {summary.get('max_mana', 0)} mana"

        # combat mode: lock the nav, offer an explicit way back
        in_combat = self._combat_mode
        self._back_wrap.height = dp(62) if in_combat else 0
        self._back_wrap.opacity = 1 if in_combat else 0
        self._nav.disabled = in_combat

        self._spells_layout.clear_widgets()
        spells = self.ctrl.get_player_spells()
        if not spells:
            self._spells_layout.add_widget(
                EmptyState("*", "No spells known",
                           "Level up or seek out teachers to learn magic.",
                           size_hint_y=None, height=dp(300)))
            return
        for spell in spells:
            self._spells_layout.add_widget(self._make_spell_card(spell))

    def _make_spell_card(self, spell):
        card = CardPanel(auto_height=True, padding=MD, spacing=dp(6))

        top = BoxLayout(orientation="horizontal", size_hint_y=None,
                        height=dp(24), spacing=SM)
        name = Label(text=spell["name"], font_size=dp(FONT_SIZES["body"]),
                     bold=True, color=COLORS["accent"],
                     halign="left", valign="middle")
        name.bind(size=name.setter("text_size"))
        top.add_widget(name)
        rank = Label(text=f"RANK {spell.get('rank_numeral', 'I')}",
                     font_size=dp(FONT_SIZES["small"] - 1), bold=True,
                     color=COLORS["gold"] if spell.get("rank", 1) > 1
                     else COLORS["muted"],
                     halign="right", valign="middle",
                     size_hint_x=None, width=dp(62))
        rank.bind(size=rank.setter("text_size"))
        top.add_widget(rank)
        cost_color = COLORS["good"] if spell["can_cast"] else COLORS["danger"]
        cost = Label(text=f"{spell['cost']} mana", font_size=dp(FONT_SIZES["small"]),
                     color=cost_color, halign="right", valign="middle",
                     size_hint_x=None, width=dp(70))
        cost.bind(size=cost.setter("text_size"))
        top.add_widget(cost)
        card.add_widget(top)

        # strip the redundant "Name (N mana):" prefix from the description
        desc_text = spell["description"]
        if ":" in desc_text:
            desc_text = desc_text.split(":", 1)[1].strip().capitalize()
        if spell.get("bonus"):
            desc_text += f"   (+{spell['bonus']} power)"
        card.add_widget(AutoLabel(text=desc_text, font_size=dp(FONT_SIZES["small"]),
                                  color=COLORS["muted"]))
        need = spell.get("rank_need", 0)
        card.add_widget(AutoLabel(
            text=(f"{spell.get('rank_into', 0)}/{need} casts to next rank"
                  if need else "Mastered"),
            font_size=dp(FONT_SIZES["small"] - 1),
            color=COLORS["muted"] if need else COLORS["gold"]))

        if self._combat_mode:
            cast_btn = AccentButton(text="Cast", font_size=dp(FONT_SIZES["small"]),
                                    size_hint=(None, None), size=(dp(120), dp(42)),
                                    pos_hint={"right": 1},
                                    disabled=not spell["can_cast"])
            cast_btn.bind(on_release=lambda _, sid=spell["id"]: self._cast(sid))
            card.add_widget(cast_btn)
        return card

    def _cast(self, spell_id):
        self.ctrl.cast_spell(spell_id, self._target_idx)
        self._combat_mode = False
        self._nav.disabled = False
        fade_to(self.manager, "combat")

    def _go_back(self):
        self._combat_mode = False
        self._nav.disabled = False
        fade_to(self.manager, "combat")
