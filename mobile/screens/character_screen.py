"""The full character sheet on mobile.

Mirrors the desktop sheet section for section -- vitals, the numbers that drive
combat, the transformation, the class ability and its cooldown, the road ahead
of unlocks, spells with their mastery ranks, and the run so far -- so a player
moving between the two never has to relearn where anything is.
"""

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle
from kivy.utils import get_color_from_hex

from mobile.theme import COLORS, FONT_SIZES, SPACING, with_alpha
from mobile.widgets import (
    AutoLabel, CardPanel, Chip, ScreenHeader, StatBar, fade_to,
)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])


class CharacterScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="character", **kwargs)
        self.ctrl = ctrl
        self._return_to = "settings"

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        self._level_chip = Chip(text="Lv 1", color=COLORS["accent"])
        root.add_widget(ScreenHeader(title="Character", on_back=self._go_back,
                                     right_widget=self._level_chip))

        scroll = ScrollView(do_scroll_x=False)
        self._body = BoxLayout(orientation="vertical", size_hint_y=None,
                               padding=[LG, MD], spacing=SM)
        self._body.bind(minimum_height=self._body.setter("height"))
        scroll.add_widget(self._body)
        root.add_widget(scroll)
        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def open_from(self, screen_name):
        self._return_to = screen_name

    def _go_back(self):
        fade_to(self.manager, self._return_to)

    def on_enter(self, *args):
        self.refresh()

    # ---------------------------------------------------------------- pieces
    def _heading(self, text):
        lbl = Label(text=text.upper(), font_size=dp(FONT_SIZES["small"] - 1),
                    bold=True, color=COLORS["accent"], halign="left",
                    valign="bottom", size_hint_y=None, height=dp(28))
        lbl.bind(size=lbl.setter("text_size"))
        self._body.add_widget(lbl)

    def _row(self, label, value, value_color=None):
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(24))
        left = Label(text=label, font_size=dp(FONT_SIZES["small"]),
                     color=COLORS["muted"], halign="left", valign="middle")
        left.bind(size=left.setter("text_size"))
        right = Label(text=str(value), font_size=dp(FONT_SIZES["small"]),
                      bold=True, color=value_color or COLORS["text"],
                      halign="right", valign="middle")
        right.bind(size=right.setter("text_size"))
        row.add_widget(left)
        row.add_widget(right)
        self._body.add_widget(row)

    # --------------------------------------------------------------- refresh
    def refresh(self):
        self._body.clear_widgets()
        if not self.ctrl.has_player():
            return
        s = self.ctrl.get_player_summary()
        self._level_chip.text = f"Lv {s['level']}"

        # --- identity
        name = Label(text=s["name"], font_size=dp(FONT_SIZES["title"]), bold=True,
                     color=COLORS["text"], halign="left", valign="middle",
                     size_hint_y=None, height=dp(36))
        name.bind(size=name.setter("text_size"))
        self._body.add_widget(name)
        sub = Label(text=f"{s['class_name']}  ·  {s['difficulty'].title()} mode",
                    font_size=dp(FONT_SIZES["small"]), bold=True,
                    color=COLORS["accent"], halign="left", valign="middle",
                    size_hint_y=None, height=dp(22))
        sub.bind(size=sub.setter("text_size"))
        self._body.add_widget(sub)

        # --- vitals
        vitals = CardPanel(auto_height=True, padding=MD, spacing=dp(4))
        hp = StatBar(label_text="", color=COLORS["hp"], gradient=True)
        vitals.add_widget(hp)
        hp.update(s["hp"], s["max_hp"], f"HP  {s['hp']} / {s['max_hp']}")
        if s["max_mana"] > 0:
            mana = StatBar(label_text="", color=COLORS["mana"])
            vitals.add_widget(mana)
            mana.update(s["mana"], s["max_mana"],
                        f"Mana  {s['mana']} / {s['max_mana']}")
        xp = StatBar(label_text="", color=COLORS["xp"])
        vitals.add_widget(xp)
        xp.update(s["xp"], s["next_xp"],
                  f"XP  {s['xp']} / {s['next_xp']}  ·  "
                  f"{max(0, s['next_xp'] - s['xp'])} to level {s['level'] + 1}")
        self._body.add_widget(vitals)

        # --- combat stats
        self._heading("Combat stats")
        stats = [
            ("Attack", str(s["attack"]), COLORS["text"]),
            ("Defense", str(s["defense"]), COLORS["text"]),
            ("Crit", f"{int(s.get('crit_chance', 0) * 100)}%", COLORS["warning"]),
            ("Crit dmg", f"x{s.get('crit_mult', 1.5):g}", COLORS["warning"]),
            ("Accuracy", f"{int(s.get('accuracy', 0.9) * 100)}%", COLORS["accent_2"]),
            ("Dodge", f"{int(s.get('dodge', 0) * 100)}%", COLORS["accent_2"]),
        ]
        grid = GridLayout(cols=3, spacing=SM, size_hint_y=None,
                          height=dp(64) * 2 + SM)
        for label, value, col in stats:
            cell = CardPanel(padding=[dp(4), dp(8)], spacing=0)
            v = Label(text=value, font_size=dp(FONT_SIZES["header"]), bold=True,
                      color=col, size_hint_y=None, height=dp(26))
            k = Label(text=label, font_size=dp(FONT_SIZES["small"] - 2),
                      color=COLORS["muted"], size_hint_y=None, height=dp(18))
            cell.add_widget(v)
            cell.add_widget(k)
            grid.add_widget(cell)
        self._body.add_widget(grid)

        # --- transformation
        info = self.ctrl.get_transform_info()
        if info:
            self._heading("Transformation")
            col = get_color_from_hex(info["color"])
            card = CardPanel(auto_height=True, padding=MD, spacing=dp(4),
                             border_color=with_alpha(col, 0.55))
            top = BoxLayout(orientation="horizontal", size_hint_y=None,
                            height=dp(28), spacing=SM)
            # No engine glyph here: Kivy's bundled Roboto has no coverage for
            # the symbols the desktop uses, and a tofu box is worse than none.
            title = Label(text=info["name"],
                          font_size=dp(FONT_SIZES["body"]), bold=True, color=col,
                          halign="left", valign="middle")
            title.bind(size=title.setter("text_size"))
            top.add_widget(title)
            state = (f"ACTIVE · {info['turns_left']} left" if info["active"]
                     else ("READY" if info["ready"] else f"{info['pct']}%"))
            st = Label(text=state, font_size=dp(FONT_SIZES["small"] - 1),
                       bold=True,
                       color=COLORS["gold"] if info["pct"] >= 100 else COLORS["muted"],
                       halign="right", valign="middle",
                       size_hint_x=None, width=dp(92))
            st.bind(size=st.setter("text_size"))
            top.add_widget(st)
            card.add_widget(top)
            bar = StatBar(label_text="", color=COLORS["gold"])
            card.add_widget(bar)
            bar.update(info["pct"], 100, f"{info['pct']}% charged")
            card.add_widget(AutoLabel(text=info["blurb"],
                                      font_size=dp(FONT_SIZES["small"]),
                                      color=COLORS["text"], italic=True))
            card.add_widget(AutoLabel(text=info["perks"],
                                      font_size=dp(FONT_SIZES["small"]),
                                      color=COLORS["accent_2"]))
            card.add_widget(AutoLabel(
                text=f"Charges as you land and take blows. "
                     f"Lasts {info['duration']} turns.",
                font_size=dp(FONT_SIZES["small"] - 1), color=COLORS["muted"]))
            self._body.add_widget(card)

        # --- class ability
        ability = self.ctrl.get_ability_info()
        if ability.get("name"):
            self._heading("Class ability")
            card = CardPanel(auto_height=True, padding=MD, spacing=dp(4))
            top = BoxLayout(orientation="horizontal", size_hint_y=None,
                            height=dp(26), spacing=SM)
            an = Label(text=ability["name"], font_size=dp(FONT_SIZES["body"]),
                       bold=True, color=COLORS["text"], halign="left",
                       valign="middle")
            an.bind(size=an.setter("text_size"))
            top.add_widget(an)
            cd = ability.get("cooldown", 0)
            cdl = Label(text=f"{cd} turns" if cd else "Ready",
                        font_size=dp(FONT_SIZES["small"] - 1), bold=True,
                        color=COLORS["muted"] if cd else COLORS["accent_2"],
                        halign="right", valign="middle",
                        size_hint_x=None, width=dp(70))
            cdl.bind(size=cdl.setter("text_size"))
            top.add_widget(cdl)
            card.add_widget(top)
            card.add_widget(AutoLabel(text=ability.get("desc", ""),
                                      font_size=dp(FONT_SIZES["small"]),
                                      color=COLORS["muted"]))
            card.add_widget(AutoLabel(
                text=f"Usable once every {ability.get('every', 3)} turns.",
                font_size=dp(FONT_SIZES["small"] - 1), color=COLORS["muted"]))
            self._body.add_widget(card)

        # --- the road ahead
        rows = self.ctrl.get_class_progression()
        if rows:
            self._heading("The road ahead")
            for lvl, title_text, detail, earned in rows:
                card = CardPanel(auto_height=True, padding=[MD, dp(8)],
                                 spacing=dp(2),
                                 fill_color=COLORS["panel"] if earned
                                 else with_alpha(COLORS["panel"], 0.35))
                head = BoxLayout(orientation="horizontal", size_hint_y=None,
                                 height=dp(22), spacing=SM)
                lv = Label(text=f"Lv {lvl}", font_size=dp(FONT_SIZES["small"] - 1),
                           bold=True,
                           color=COLORS["accent"] if earned else COLORS["muted"],
                           halign="left", valign="middle",
                           size_hint_x=None, width=dp(38))
                lv.bind(size=lv.setter("text_size"))
                head.add_widget(lv)
                nm = Label(text=title_text, font_size=dp(FONT_SIZES["small"]),
                           bold=True,
                           color=COLORS["text"] if earned else COLORS["muted"],
                           halign="left", valign="middle")
                nm.bind(size=nm.setter("text_size"))
                head.add_widget(nm)
                mark = Label(text="OK" if earned else "LOCKED",
                             font_size=dp(FONT_SIZES["small"] - 2), bold=True,
                             color=COLORS["accent_2"] if earned else COLORS["muted"],
                             halign="right", valign="middle",
                             size_hint_x=None, width=dp(54))
                mark.bind(size=mark.setter("text_size"))
                head.add_widget(mark)
                card.add_widget(head)
                if detail:
                    card.add_widget(AutoLabel(
                        text=detail, font_size=dp(FONT_SIZES["small"] - 1),
                        color=COLORS["muted"]))
                self._body.add_widget(card)

        # --- spells with mastery
        spells = self.ctrl.get_player_spells()
        if spells:
            self._heading("Spells")
            for sp in spells:
                card = CardPanel(auto_height=True, padding=[MD, dp(8)],
                                 spacing=dp(2))
                head = BoxLayout(orientation="horizontal", size_hint_y=None,
                                 height=dp(22), spacing=SM)
                nm = Label(text=sp["name"], font_size=dp(FONT_SIZES["small"]),
                           bold=True, color=COLORS["text"], halign="left",
                           valign="middle")
                nm.bind(size=nm.setter("text_size"))
                head.add_widget(nm)
                rk = Label(text=f"RANK {sp.get('rank_numeral', 'I')}",
                           font_size=dp(FONT_SIZES["small"] - 2), bold=True,
                           color=COLORS["gold"] if sp.get("rank", 1) > 1
                           else COLORS["muted"],
                           halign="right", valign="middle",
                           size_hint_x=None, width=dp(64))
                rk.bind(size=rk.setter("text_size"))
                head.add_widget(rk)
                card.add_widget(head)
                need = sp.get("rank_need", 0)
                card.add_widget(AutoLabel(
                    text=(f"{sp['cost']} mana  ·  "
                          + (f"{sp.get('rank_into', 0)}/{need} casts to next rank"
                             if need else "Mastered")),
                    font_size=dp(FONT_SIZES["small"] - 1),
                    color=COLORS["muted"] if need else COLORS["gold"]))
                self._body.add_widget(card)

        # --- perks
        perks = s.get("perks", [])
        if perks:
            self._heading("Perks earned")
            for perk in perks:
                self._body.add_widget(AutoLabel(
                    text=f"·  {perk}", font_size=dp(FONT_SIZES["small"]),
                    color=COLORS["accent_2"]))

        # --- this run
        self._heading("This run")
        self._row("Enemies defeated", s.get("enemies_defeated", 0))
        self._row("Gold collected", s.get("gold_collected", 0), COLORS["gold"])
        self._row("Rooms discovered", s.get("rooms_visited", 0))
        self._row("Actions taken", s.get("actions_taken", 0))
        self._row("Camp supplies",
                  f"{s.get('rest_charges', 0)} / {s.get('max_rest_charges', 3)}")
        self._body.add_widget(Widget(size_hint_y=None, height=dp(16)))
