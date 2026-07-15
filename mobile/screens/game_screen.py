from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image as KivyImage
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle
from kivy.clock import Clock
from kivy.animation import Animation
from kivy.utils import get_color_from_hex

import math

from engine import assets as game_assets
from engine.audio import pick_track
from mobile import fx
from mobile.theme import COLORS, FONT_SIZES, SPACING, with_alpha
from mobile.widgets import (
    AccentButton, GhostButton, DirButton, ThemedButton, StatBar, Chip,
    CardPanel, MutedLabel, ScrollableLog, Toast, make_navbar, nav_to, fade_to,
)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])


class _Scrim(Widget):
    """Vertical fade from transparent to the app background — melts the scene
    art into the UI below it."""

    STEPS = 8

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._rects = []
        with self.canvas:
            base = COLORS["bg"]
            for i in range(self.STEPS):
                a = (i / (self.STEPS - 1)) ** 1.6
                Color(base[0], base[1], base[2], a)
                self._rects.append(Rectangle(pos=self.pos, size=(0, 0)))
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_):
        step_h = self.height / self.STEPS
        for i, r in enumerate(self._rects):
            r.pos = (self.x, self.top - (i + 1) * step_h)
            r.size = (self.width, step_h + 1)


class GameScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="game", **kwargs)
        self.ctrl = ctrl
        self._last_log_len = 0
        self._prev_gold = None
        self._prev_objective = None
        self._obj_pulser = None
        self._ending_shown = False
        self._kb_ev = None      # Ken Burns drift clock
        self._kb_t = 0.0
        self._low_anim = None

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        root.add_widget(self._build_banner())

        # HP / Mana card
        bars_wrap = BoxLayout(orientation="vertical", size_hint_y=None,
                              height=dp(94), padding=[LG, SM, LG, 0])
        self._bars_card = CardPanel(padding=[MD, SM], spacing=dp(4))
        self._hp_bar = StatBar(label_text="HP", color=COLORS["hp"], gradient=True)
        self._mana_bar = StatBar(label_text="Mana", color=COLORS["mana"])
        self._bars_card.add_widget(self._hp_bar)
        self._bars_card.add_widget(self._mana_bar)
        # Tapping your own vitals is the instinctive way to ask "what am I?" --
        # so the bars card opens the full sheet.
        self._bars_card.bind(on_touch_down=self._bars_touched)
        bars_wrap.add_widget(self._bars_card)
        root.add_widget(bars_wrap)

        root.add_widget(Widget(size_hint_y=None, height=SM))

        # objective chip-card (single, styled source of truth)
        self._objective_wrap = BoxLayout(orientation="vertical", size_hint_y=None,
                                         height=0, padding=[LG, 0])
        self._objective_card = CardPanel(padding=[MD, dp(6)],
                                         fill_color=with_alpha(COLORS["warning"], 0.10),
                                         border_color=with_alpha(COLORS["warning"], 0.35))
        self._objective_lbl = Label(text="", font_size=dp(FONT_SIZES["small"]),
                                    color=COLORS["warning"], markup=True,
                                    halign="left", valign="middle")
        self._objective_lbl.bind(size=self._objective_lbl.setter("text_size"))
        self._objective_card.add_widget(self._objective_lbl)
        self._objective_wrap.add_widget(self._objective_card)
        root.add_widget(self._objective_wrap)

        # status chips
        self._status_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                                     height=0, spacing=SM, padding=[LG, 0])
        root.add_widget(self._status_row)

        # loose items in the room, as one-tap Take buttons. Without this there
        # is no way to pick anything up on a phone at all.
        self._items_row = BoxLayout(orientation="vertical", size_hint_y=None,
                                    height=0, spacing=SM, padding=[LG, 0])
        root.add_widget(self._items_row)

        # adventure log
        log_wrap = BoxLayout(orientation="vertical", padding=[0, dp(4)])
        self._log = ScrollableLog(size_hint_y=1)
        log_wrap.add_widget(self._log)
        root.add_widget(log_wrap)

        # context actions
        actions = BoxLayout(orientation="horizontal", size_hint_y=None,
                            height=dp(46), spacing=SM, padding=[LG, 0])
        self._look_btn = GhostButton(text="Look", font_size=dp(FONT_SIZES["small"]))
        self._look_btn.bind(on_release=lambda _: self._do_look())
        self._search_btn = GhostButton(text="Search", font_size=dp(FONT_SIZES["small"]))
        self._search_btn.bind(on_release=lambda _: self._do_search())
        self._rest_btn = GhostButton(text="Rest", font_size=dp(FONT_SIZES["small"]))
        self._rest_btn.bind(on_release=lambda _: self._do_rest())
        self._talk_btn = AccentButton(text="Talk", font_size=dp(FONT_SIZES["small"]))
        self._talk_btn.bind(on_release=lambda _: self._do_talk())
        for b in (self._look_btn, self._search_btn, self._rest_btn, self._talk_btn):
            b.height = dp(46)
            actions.add_widget(b)
        root.add_widget(actions)

        root.add_widget(Widget(size_hint_y=None, height=SM))
        root.add_widget(self._build_compass())
        root.add_widget(Widget(size_hint_y=None, height=SM))

        self._nav = make_navbar(self, ctrl, "World")
        root.add_widget(self._nav)

        self.add_widget(root)

        # low-HP warning vignette (edges glow red, breathing)
        self._vignette = Widget(size_hint=(1, 1), opacity=0)
        with self._vignette.canvas:
            self._vig_col = Color(*with_alpha(COLORS["danger"], 0.20))
            self._vig_rects = [Rectangle() for _ in range(4)]
        self._vignette.bind(pos=self._layout_vignette, size=self._layout_vignette)
        self.add_widget(self._vignette)

    # ------------------------------------------------------------------ build
    def _build_banner(self):
        banner = FloatLayout(size_hint_y=None, height=dp(168))
        with banner.canvas.before:
            Color(*COLORS["bg_2"])
            self._banner_bg = Rectangle(pos=banner.pos, size=banner.size)
        banner.bind(pos=self._upd_banner, size=self._upd_banner)

        self._scene = KivyImage(source="", fit_mode="cover",
                                size_hint=(None, None))
        banner.add_widget(self._scene)
        banner.bind(pos=self._layout_scene, size=self._layout_scene)
        banner.add_widget(_Scrim(size_hint=(1, None), height=dp(84),
                                 pos_hint={"x": 0, "y": 0}))

        # room name over the art, bottom-left
        self._room_name_lbl = Label(text="", font_size=dp(FONT_SIZES["header"] + 2),
                                    color=COLORS["text"], bold=True,
                                    halign="left", valign="bottom",
                                    size_hint=(1, None), height=dp(34),
                                    pos_hint={"x": 0, "y": 0},
                                    padding=(LG, dp(6)))
        self._room_name_lbl.bind(size=self._room_name_lbl.setter("text_size"))
        banner.add_widget(self._room_name_lbl)

        # gold chip bottom-right
        self._gold_chip = Chip(text="0g", color=COLORS["gold"],
                               pos_hint={"right": 0.96, "y": 0.06})
        banner.add_widget(self._gold_chip)

        # hint button floating top-right
        hint_btn = GhostButton(text="?", size_hint=(None, None),
                               size=(dp(40), dp(40)),
                               pos_hint={"right": 0.96, "top": 0.92})
        hint_btn.bind(on_release=lambda _: self._show_hint())
        banner.add_widget(hint_btn)
        return banner

    def _upd_banner(self, widget, *_):
        self._banner_bg.pos = widget.pos
        self._banner_bg.size = widget.size

    def _layout_scene(self, banner, *_):
        # image oversized ~10% so it can drift without exposing edges
        self._scene_banner = banner
        self._scene.size = (banner.width * 1.10, banner.height * 1.10)
        self._apply_kb_offset()

    def _apply_kb_offset(self):
        banner = getattr(self, "_scene_banner", None)
        if banner is None:
            return
        over_x = self._scene.width - banner.width
        over_y = self._scene.height - banner.height
        phase = self._kb_t
        ox = (0.5 + 0.5 * math.sin(phase * 0.35)) * over_x
        oy = (0.5 + 0.5 * math.sin(phase * 0.22 + 1.7)) * over_y
        self._scene.pos = (banner.x - ox, banner.y - oy)

    def _kb_tick(self, dt):
        self._kb_t += dt
        self._apply_kb_offset()

    def on_pre_enter(self, *_):
        if self._kb_ev is None:
            self._kb_ev = Clock.schedule_interval(self._kb_tick, 1 / 20.0)

    def on_leave(self, *_):
        if self._kb_ev is not None:
            self._kb_ev.cancel()
            self._kb_ev = None

    def _layout_vignette(self, w, *_):
        t = dp(46)
        self._vig_rects[0].pos = (w.x, w.top - t)
        self._vig_rects[0].size = (w.width, t)
        self._vig_rects[1].pos = (w.x, w.y)
        self._vig_rects[1].size = (w.width, t)
        self._vig_rects[2].pos = (w.x, w.y)
        self._vig_rects[2].size = (t * 0.6, w.height)
        self._vig_rects[3].pos = (w.right - t * 0.6, w.y)
        self._vig_rects[3].size = (t * 0.6, w.height)

    def _sync_vignette(self, hp, max_hp):
        low = max_hp > 0 and hp / max_hp < 0.3
        if low and self._low_anim is None:
            self._low_anim = (Animation(opacity=1.0, d=0.9)
                              + Animation(opacity=0.35, d=0.9))
            self._low_anim.repeat = True
            self._low_anim.start(self._vignette)
        elif not low and self._low_anim is not None:
            self._low_anim.cancel(self._vignette)
            self._low_anim = None
            self._vignette.opacity = 0

    def _build_compass(self):
        """Directional cluster: N on top, W/E flanking, S below. Unavailable
        directions keep an invisible placeholder so the layout never jumps."""
        wrap = BoxLayout(orientation="vertical", size_hint_y=None,
                         height=dp(44) * 3 + SM * 2, spacing=SM)
        self._dir_btns = {}
        pill_w = dp(122)

        def row(*cells):
            r = BoxLayout(orientation="horizontal", size_hint_y=None,
                          height=dp(44), spacing=SM)
            r.add_widget(Widget())            # centering springs
            for cell in cells:
                r.add_widget(cell)
            r.add_widget(Widget())
            return r

        def dir_btn(direction, arrow):
            if arrow == "»":   # east: arrow after the word
                label = f"{direction.title()} {arrow}"
            elif arrow:
                label = f"{arrow} {direction.title()}"
            else:
                label = direction.title()
            btn = DirButton(text=label, size_hint_x=None, width=pill_w)
            btn.height = dp(44)
            btn.bind(on_release=lambda _, d=direction: self._do_move(d))
            self._dir_btns[direction] = btn
            return btn

        gap = Widget(size_hint_x=None, width=dp(24))
        wrap.add_widget(row(dir_btn("north", "")))
        wrap.add_widget(row(dir_btn("west", "«"), gap, dir_btn("east", "»")))
        wrap.add_widget(row(dir_btn("south", "")))
        return wrap

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    # ---------------------------------------------------------------- refresh
    def on_enter(self, *args):
        self._nav.set_active("World")
        if self.ctrl.has_player() and not self.ctrl.is_finished():
            self._ending_shown = False
        self.refresh()

    def refresh(self):
        if not self.ctrl.has_player():
            return
        self._dispatch_events()
        if self.ctrl.in_combat():
            fade_to(self.manager, "combat")
            return
        if self.ctrl.is_finished():
            if not self._ending_shown:
                self._ending_shown = True
                ending = self.ctrl.get_ending() or "The End"
                run_stats = self.ctrl.get_run_stats()

                def to_title():
                    fade_to(self.manager, "start")
                fx.ending_ceremony(ending, run_stats, on_done=to_title)
            return

        summary = self.ctrl.get_player_summary()
        room = self.ctrl.get_current_room_summary()
        self._room_name_lbl.text = room.get("name", "")
        gold = summary.get("gold", 0)
        if self._prev_gold is not None and gold > self._prev_gold:
            fx.float_text(self._gold_chip, f"+{gold - self._prev_gold}",
                          color=COLORS["gold"])
        self._prev_gold = gold
        self._gold_chip.text = f"{gold} gold"
        self._sync_vignette(summary.get("hp", 1), summary.get("max_hp", 1))
        self._update_scene(room.get("id"))
        self._update_music(room.get("id"))
        self._hp_bar.update(summary["hp"], summary["max_hp"],
                            f"HP  {summary['hp']} / {summary['max_hp']}")
        if summary["max_mana"] > 0:
            self._mana_bar.update(summary["mana"], summary["max_mana"],
                                  f"Mana  {summary['mana']} / {summary['max_mana']}")
            self._mana_bar.height = dp(36)
            self._mana_bar.opacity = 1
        else:
            self._mana_bar.height = 0
            self._mana_bar.opacity = 0

        self._refresh_status_chips(summary.get("status_effects", {}))

        obj = self.ctrl.get_current_objective()
        if obj:
            self._objective_lbl.text = f"»  {obj}"
            self._objective_wrap.height = dp(44)
            self._objective_wrap.opacity = 1
            if self._prev_objective is not None and obj != self._prev_objective:
                # a new goal deserves a moment of attention
                if self._obj_pulser:
                    self._obj_pulser.stop()
                self._obj_pulser = fx.Pulser(self._objective_card._border_col,
                                             COLORS["warning"], speed=9.0)
                Clock.schedule_once(lambda _dt: self._stop_obj_pulse(), 1.6)
            self._prev_objective = obj
        else:
            self._objective_wrap.height = 0
            self._objective_wrap.opacity = 0

        self._refresh_items(room)
        self._refresh_exits()
        self._refresh_log()
        self._refresh_rest_btn(summary)

        self._talk_btn.disabled = not bool(room.get("npc_id"))
        self._nav.set_enabled("Shop", self.ctrl.has_shop())

    RARITY_COLORS = {"relic": "#ffb454", "legendary": "#ff8a3d",
                     "epic": "#b06bff", "rare": "#5aa9ff",
                     "uncommon": "#63d19e", "quest": "#ffb454"}

    def _refresh_items(self, room):
        """One Take button per loose item — the only way to pick things up."""
        self._items_row.clear_widgets()
        items = room.get("items", [])
        if not items:
            self._items_row.height = 0
            self._items_row.opacity = 0
            return
        self._items_row.opacity = 1
        self._items_row.height = len(items) * dp(44) + (len(items) - 1) * SM
        for item in items:
            hexcol = self.RARITY_COLORS.get(item.get("rarity", ""), None)
            col = get_color_from_hex(hexcol) if hexcol else COLORS["accent"]
            btn = ThemedButton(text=f"Take {item['name']}",
                               font_size=dp(FONT_SIZES["small"]),
                               size_hint_y=None, height=dp(44),
                               bg_color=with_alpha(col, 0.26),
                               fg_color=col)
            btn.bind(on_release=lambda _w, iid=item["id"]: self._do_take(iid))
            self._items_row.add_widget(btn)

    def _bars_touched(self, card, touch):
        if not card.collide_point(*touch.pos) or not self.ctrl.has_player():
            return False
        self.manager.get_screen("character").open_from("game")
        fade_to(self.manager, "character")
        return True

    def _do_take(self, item_id):
        result = self.ctrl.take_item(item_id)
        Toast.show(result.split("\n")[0], color=COLORS["gold"])
        self.refresh()

    def _refresh_rest_btn(self, summary):
        """Rest now costs camp supplies, so the button has to say how many."""
        left = summary.get("rest_charges", 0)
        maxi = summary.get("max_rest_charges", 3)
        room_id = self.ctrl.get_current_room_summary().get("id")
        safe = room_id in self.ctrl.game.SAFE_REST_ROOMS
        if safe:
            self._rest_btn.text = "Rest"
            self._rest_btn.disabled = False
        else:
            self._rest_btn.text = f"Camp {left}/{maxi}"
            self._rest_btn.disabled = left <= 0

    def _update_scene(self, room_id):
        path = game_assets.resolve("room", room_id) if room_id else None
        if path and self._scene.source != path:
            self._scene.source = path
        self._scene.opacity = 1 if path else 0

    def _update_music(self, room_id):
        audio = getattr(self.ctrl, "audio", None)
        if audio:
            victory = self.ctrl.get_ending() not in (None, "Defeat")
            audio.ensure_music(pick_track(room_id, False, False,
                                          self.ctrl.is_finished(), victory))

    def _dispatch_events(self):
        audio = getattr(self.ctrl, "audio", None)
        for e in self.ctrl.drain_events():
            if e.type == "sfx" and audio:
                audio.play_sfx(e.get("name"))
            elif e.type == "level_up":
                Toast.show(f"Level up! You are now level {e.get('level')}.",
                           color=COLORS["gold"], duration=2.0)
                if audio:
                    audio.play_sfx("level_up")
            elif e.type == "loot":
                Toast.show(f"Found: {e.get('name')}", color=COLORS["good"], duration=1.6)
                if audio:
                    audio.play_sfx("loot")
            elif e.type == "gold":
                if audio:
                    audio.play_sfx("gold")

    def _refresh_status_chips(self, effects):
        self._status_row.clear_widgets()
        if not effects:
            self._status_row.height = 0
            return
        self._status_row.height = dp(30)
        for name, turns in effects.items():
            self._status_row.add_widget(
                Chip(text=f"{name.title()} ({turns})", color=COLORS["warning"]))

    def _refresh_exits(self):
        exits = self.ctrl.get_available_exits()
        for direction, btn in self._dir_btns.items():
            available = direction in exits
            btn.opacity = 1 if available else 0
            btn.disabled = not available

    def _stop_obj_pulse(self):
        if self._obj_pulser:
            self._obj_pulser.stop()
            self._obj_pulser = None

    def _refresh_log(self):
        lines = self.ctrl.get_log()
        fresh = max(0, len(lines) - self._last_log_len)
        self._last_log_len = len(lines)
        self._log.set_lines(lines[-30:], new_count=min(fresh, 12))

    # ---------------------------------------------------------------- actions
    def _show_hint(self):
        hint = self.ctrl.get_hint()
        if hint:
            Toast.show(hint, color=COLORS["warning"], duration=3.0)

    def _do_move(self, direction):
        self.ctrl.move(direction)
        self.refresh()

    def _do_look(self):
        self.ctrl.look()
        self.refresh()

    def _do_search(self):
        before = self.ctrl.get_player_summary().get("gold", 0)
        self.ctrl.search()
        after = self.ctrl.get_player_summary().get("gold", 0)
        if after > before:
            Toast.show(f"Found {after - before} gold!", color=COLORS["gold"])
        self.refresh()

    def _do_rest(self):
        self.ctrl.rest()
        Toast.show("You feel rested.", color=COLORS["good"], duration=1.4)
        self.refresh()

    def _do_talk(self):
        self.ctrl.talk_to_npc()
        if self.ctrl.get_dialogue_options():
            fade_to(self.manager, "dialogue")
        self.refresh()

    def _go_inventory(self):
        nav_to(self.manager, "inventory")

    def _go_spells(self):
        nav_to(self.manager, "spells")

    def _go_journal(self):
        nav_to(self.manager, "journal")

    def _go_shop(self):
        if self.ctrl.has_shop():
            nav_to(self.manager, "shop")

    def _go_menu(self):
        nav_to(self.manager, "settings")
