from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle

from mobile.theme import COLORS, FONT_SIZES, SPACING
from mobile.widgets import (
    AccentButton, AppModal, AutoLabel, CardPanel, Chip, DangerButton,
    GhostButton, ScreenHeader, StatBar, ThemedButton, make_navbar, fade_to,
)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])


class SettingsScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="settings", **kwargs)
        self.ctrl = ctrl

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        root.add_widget(ScreenHeader(title="Menu"))

        body = BoxLayout(orientation="vertical", padding=[LG, MD], spacing=MD)

        # character summary card
        self._char_card = CardPanel(size_hint_y=None, height=dp(118),
                                    padding=MD, spacing=dp(6))
        top = BoxLayout(orientation="horizontal", size_hint_y=None,
                        height=dp(26), spacing=SM)
        self._name_lbl = Label(text="", font_size=dp(FONT_SIZES["body"]),
                               bold=True, color=COLORS["text"],
                               halign="left", valign="middle")
        self._name_lbl.bind(size=self._name_lbl.setter("text_size"))
        top.add_widget(self._name_lbl)
        self._level_chip = Chip(text="Lv 1", color=COLORS["accent"])
        top.add_widget(self._level_chip)
        self._gold_chip = Chip(text="0 gold", color=COLORS["gold"])
        top.add_widget(self._gold_chip)
        self._char_card.add_widget(top)
        self._stats_lbl = AutoLabel(text="", font_size=dp(FONT_SIZES["small"]),
                                    color=COLORS["muted"])
        self._char_card.add_widget(self._stats_lbl)
        self._hp_bar = StatBar(label_text="HP", color=COLORS["hp"], gradient=True)
        self._char_card.add_widget(self._hp_bar)
        body.add_widget(self._char_card)

        # The summary card above is a teaser; this opens the full sheet.
        sheet_btn = AccentButton(text="Character Sheet")
        sheet_btn.height = dp(48)
        sheet_btn.bind(on_release=lambda _: self._go_character())
        body.add_widget(sheet_btn)

        # actions
        row1 = BoxLayout(orientation="horizontal", size_hint_y=None,
                         height=dp(48), spacing=SM)
        save_btn = AccentButton(text="Save Game")
        save_btn.height = dp(48)
        save_btn.bind(on_release=lambda _: self._go_save())
        load_btn = ThemedButton(text="Load Game")
        load_btn.height = dp(48)
        load_btn.bind(on_release=lambda _: self._go_load())
        row1.add_widget(save_btn)
        row1.add_widget(load_btn)
        body.add_widget(row1)

        ach_btn = GhostButton(text="Achievements")
        ach_btn.height = dp(48)
        ach_btn.bind(on_release=lambda _: self._show_achievements())
        body.add_widget(ach_btn)

        audio_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                              height=dp(48), spacing=SM)
        self._music_btn = GhostButton(text="Music: On")
        self._music_btn.height = dp(48)
        self._music_btn.bind(on_release=lambda _: self._toggle_music())
        self._sfx_btn = GhostButton(text="Sound: On")
        self._sfx_btn.height = dp(48)
        self._sfx_btn.bind(on_release=lambda _: self._toggle_sfx())
        audio_row.add_widget(self._music_btn)
        audio_row.add_widget(self._sfx_btn)
        body.add_widget(audio_row)

        body.add_widget(Widget())  # spring pushes destructive action down

        quit_btn = DangerButton(text="Quit to Title")
        quit_btn.height = dp(48)
        quit_btn.bind(on_release=lambda _: self._quit_to_title())
        body.add_widget(quit_btn)

        root.add_widget(body)
        self._nav = make_navbar(self, ctrl, "Menu")
        root.add_widget(self._nav)
        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def on_enter(self, *args):
        self._nav.set_active("Menu")
        self._nav.set_enabled("Shop", self.ctrl.has_shop())
        self._refresh_stats()

    def _refresh_stats(self):
        if not self.ctrl.has_player():
            self._char_card.opacity = 0
            return
        self._char_card.opacity = 1
        s = self.ctrl.get_player_summary()
        self._name_lbl.text = f"{s['name']} the {s['class_name']}"
        self._level_chip.text = f"Lv {s['level']}"
        self._gold_chip.text = f"{s['gold']} gold"
        bits = [f"{s['difficulty'].title()} mode",
                f"ATK {s['attack']}", f"DEF {s['defense']}",
                f"XP {s['xp']}/{s['next_xp']}"]
        if s["max_mana"] > 0:
            bits.append(f"Mana {s['mana']}/{s['max_mana']}")
        self._stats_lbl.text = "   ·   ".join(bits)
        self._hp_bar.update(s["hp"], s["max_hp"], f"HP  {s['hp']} / {s['max_hp']}")

    def _show_achievements(self):
        achievements = self.ctrl.get_achievements()
        unlocked = sum(1 for a in achievements if a["unlocked"])
        modal = AppModal(title=f"Achievements  ({unlocked}/{len(achievements)})")
        sv = ScrollView(do_scroll_x=False)
        from kivy.uix.gridlayout import GridLayout
        grid = GridLayout(cols=1, spacing=SM, size_hint_y=None, padding=[0, SM])
        grid.bind(minimum_height=grid.setter("height"))
        for ach in achievements:
            color = "7bda8f" if ach["unlocked"] else "4a5164"
            mark = "•" if ach["unlocked"] else "·"
            grid.add_widget(AutoLabel(
                text=f"[color={color}]{mark}[/color]  {ach['description']}",
                font_size=dp(FONT_SIZES["small"]),
                color=COLORS["text"] if ach["unlocked"] else COLORS["muted"]))
        sv.add_widget(grid)
        modal.body.add_widget(sv)
        close = AccentButton(text="Close")
        close.height = dp(48)
        close.bind(on_release=lambda *_: modal.dismiss())
        modal.add_action(close)
        modal.open()

    def _toggle_music(self):
        audio = getattr(self.ctrl, "audio", None)
        if audio:
            on = audio.toggle_music()
            self._music_btn.text = f"Music: {'On' if on else 'Off'}"

    def _toggle_sfx(self):
        audio = getattr(self.ctrl, "audio", None)
        if audio:
            on = audio.toggle_sfx()
            self._sfx_btn.text = f"Sound: {'On' if on else 'Off'}"

    def _go_character(self):
        self.manager.get_screen("character").open_from("settings")
        fade_to(self.manager, "character")

    def _go_save(self):
        self.manager.get_screen("save_load").set_mode("save")
        fade_to(self.manager, "save_load")

    def _go_load(self):
        self.manager.get_screen("save_load").set_mode("load")
        fade_to(self.manager, "save_load")

    def _quit_to_title(self):
        self.manager.current = "start"
