from kivy.animation import Animation
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image as KivyImage
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle
from kivy.clock import Clock

from engine import assets as game_assets
from mobile import fx
from mobile.theme import COLORS, FONT_SIZES, SPACING, RARITY_COLORS, with_alpha
from mobile.widgets import (
    AccentButton, AutoLabel, GhostButton, ThemedButton, DangerButton,
    HeaderBar, StatBar, Chip, BodyLabel, MutedLabel, CardPanel, Toast, fade_to,
)

SM, MD, LG = dp(SPACING["sm"]), dp(SPACING["md"]), dp(SPACING["lg"])


class CombatScreen(Screen):
    def __init__(self, ctrl, **kwargs):
        super().__init__(name="combat", **kwargs)
        self.ctrl = ctrl
        self._target_idx = 0
        self._prev_hp = {}
        self._cards = {}
        self._pulsers = []
        self._rewards = {"gold": 0, "xp": 0, "loot": []}
        self._fight_announced = False
        self._ceremony_open = False
        self._busy = False              # a turn is replaying beat by beat
        self._defeated = []             # [(monster_id, name)] this fight
        self._boss_name = None
        self._fight_start_hp = None
        self._took_damage = False
        self._pending_levels = []       # [(level, gains_dict)]
        self._won = None                # COMBAT_END verdict

        root = BoxLayout(orientation="vertical")
        with root.canvas.before:
            Color(*COLORS["bg"])
            self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._upd_bg, size=self._upd_bg)

        header = HeaderBar()
        self._title_lbl = Label(text="Combat — your move", font_size=dp(FONT_SIZES["header"]),
                                color=COLORS["danger"], bold=True, halign="left")
        self._title_lbl.bind(size=self._title_lbl.setter("text_size"))
        header.add_widget(self._title_lbl)
        root.add_widget(header)

        bars_wrap = BoxLayout(orientation="vertical", size_hint_y=None,
                              height=dp(128), padding=[LG, SM, LG, dp(4)])
        bars_card = CardPanel(padding=[MD, SM], spacing=dp(4))
        self._hp_bar = StatBar(label_text="HP", color=COLORS["hp"], gradient=True)
        bars_card.add_widget(self._hp_bar)
        self._mana_bar = StatBar(label_text="Mana", color=COLORS["mana"])
        bars_card.add_widget(self._mana_bar)
        # The ultimate meter sits with the other vitals: it *is* a vital now.
        self._charge_bar = StatBar(label_text="", color=COLORS["gold"])
        bars_card.add_widget(self._charge_bar)
        bars_wrap.add_widget(bars_card)
        root.add_widget(bars_wrap)

        enemy_scroll = ScrollView(do_scroll_x=False, size_hint_y=0.40)
        self._enemy_layout = GridLayout(cols=1, spacing=MD, padding=[LG, SM],
                                        size_hint_y=None)
        self._enemy_layout.bind(minimum_height=self._enemy_layout.setter("height"))
        enemy_scroll.add_widget(self._enemy_layout)
        root.add_widget(enemy_scroll)

        self._combat_log = Label(text="", font_size=dp(FONT_SIZES["small"]),
                                 color=COLORS["muted"], size_hint_y=1,
                                 halign="left", valign="top", markup=True,
                                 padding=(LG, dp(6)))
        self._combat_log.bind(size=self._combat_log.setter("text_size"))
        root.add_widget(self._combat_log)

        action_panel = BoxLayout(orientation="vertical", size_hint_y=None,
                                 height=dp(182), padding=[LG, SM], spacing=SM)
        with action_panel.canvas.before:
            Color(*COLORS["bg_2"])
            self._action_bg = Rectangle(pos=action_panel.pos, size=action_panel.size)
            Color(*COLORS["border_soft"])
            self._action_line = Rectangle(pos=action_panel.pos, size=(0, 0))
        action_panel.bind(pos=self._upd_action_bg, size=self._upd_action_bg)

        row1 = GridLayout(cols=3, spacing=SM, size_hint_y=None, height=dp(50))
        self._atk_btn = DangerButton(text="Attack")
        self._atk_btn.bind(on_release=lambda _: self._do_attack())
        self._def_btn = ThemedButton(text="Defend")
        self._def_btn.bind(on_release=lambda _: self._do_defend())
        self._ability_btn = AccentButton(text="Ability")
        self._ability_btn.bind(on_release=lambda _: self._do_ability())
        row1.add_widget(self._atk_btn)
        row1.add_widget(self._def_btn)
        row1.add_widget(self._ability_btn)
        action_panel.add_widget(row1)

        row2 = GridLayout(cols=3, spacing=SM, size_hint_y=None, height=dp(50))
        self._spell_btn = ThemedButton(text="Cast Spell")
        self._spell_btn.bind(on_release=lambda _: self._go_spells())
        self._item_btn = GhostButton(text="Use Item")
        self._item_btn.bind(on_release=lambda _: self._go_items())
        self._run_btn = GhostButton(text="Run")
        self._run_btn.bind(on_release=lambda _: self._do_run())
        row2.add_widget(self._spell_btn)
        row2.add_widget(self._item_btn)
        row2.add_widget(self._run_btn)
        action_panel.add_widget(row2)

        # Full-width, because when it lights up it is the only button that
        # matters.
        self._transform_btn = ThemedButton(text="Transform", size_hint_y=None,
                                           height=dp(48))
        self._transform_btn.bind(on_release=lambda _: self._do_transform())
        action_panel.add_widget(self._transform_btn)

        root.add_widget(action_panel)
        self.add_widget(root)

    def _upd_bg(self, widget, *_):
        self._bg.pos = widget.pos
        self._bg.size = widget.size

    def _upd_action_bg(self, widget, *_):
        self._action_bg.pos = widget.pos
        self._action_bg.size = widget.size
        self._action_line.pos = (widget.x, widget.top - dp(1))
        self._action_line.size = (widget.width, dp(1))

    def on_enter(self, *args):
        self._prev_hp = {}
        first_entry = not self._fight_announced
        if first_entry:
            self._rewards = {"gold": 0, "xp": 0, "loot": []}
            self._defeated = []
            self._boss_name = None
            self._pending_levels = []
            self._won = None
            self._took_damage = False
            summary = self.ctrl.get_player_summary()
            self._fight_start_hp = summary.get("hp")
        pending = self.ctrl.drain_events()
        if pending:
            # a spell/item was used on another screen: replay its turn here
            self.refresh_static()
            self._run_replay(pending)
        else:
            self.refresh()
        enemies = self.ctrl.get_enemies()
        if enemies and first_entry:
            self._fight_announced = True
            fx.combat_banner(self._announce(enemies))

    @staticmethod
    def _announce(enemies):
        """'Moon Guardian & 2x Moon Warden attack!'

        Repeating every name blew past the screen edge in the finale; counting
        duplicates is both shorter and clearer.
        """
        counts = {}
        for enemy in enemies:
            counts[enemy["name"]] = counts.get(enemy["name"], 0) + 1
        parts = [name if n == 1 else f"{n}x {name}" for name, n in counts.items()]
        if len(parts) > 2:
            parts = parts[:2] + ["more"]
        names = " & ".join(parts)
        return f"{names} attack{'s' if len(enemies) == 1 else ''}!"

    def refresh(self):
        if not self.ctrl.has_player():
            return
        self._dispatch_events()
        audio = getattr(self.ctrl, "audio", None)

        # fight over? hold the moment before leaving the screen
        if self.ctrl.is_finished():
            if not self._ceremony_open:
                self._ceremony_open = True
                ending = self.ctrl.get_ending() or "Defeat"
                run_stats = self.ctrl.get_run_stats()

                def back_to_title():
                    self._ceremony_open = False
                    fade_to(self.manager, "start")
                if audio:
                    audio.play_sfx("defeat" if ending == "Defeat" else "victory")
                fx.ending_ceremony(ending, run_stats, on_done=back_to_title)
            return
        if not self.ctrl.in_combat():
            fought = self._fight_announced
            won = self._won if self._won is not None else bool(self._defeated)
            if fought and won and not self._ceremony_open:
                self._ceremony_open = True

                def after_levels():
                    self._ceremony_open = False
                    self._fight_announced = False
                    fade_to(self.manager, "game")

                def next_level_ceremony():
                    if self._pending_levels:
                        level, gains = self._pending_levels.pop(0)
                        fx.level_up_ceremony(level, gains, on_done=next_level_ceremony)
                        aud = getattr(self.ctrl, "audio", None)
                        if aud:
                            aud.play_sfx("level_up")
                    else:
                        after_levels()

                if audio:
                    audio.play_sfx("victory")
                summary = self.ctrl.get_player_summary()
                flawless = not self._took_damage
                fx.victory_ceremony(
                    self._rewards, defeated=self._defeated,
                    xp_state=(summary.get("xp", 0), summary.get("next_xp", 1),
                              self._rewards.get("xp", 0)),
                    flawless=flawless, boss_name=self._boss_name,
                    on_done=next_level_ceremony)
            elif not self._ceremony_open:
                # fled or wandered in with no fight: just leave quietly
                self._fight_announced = False
                fade_to(self.manager, "game")
            return

        summary = self.ctrl.get_player_summary()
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
        self._refresh_charge()
        self._refresh_ability_btn()

        enemies = self.ctrl.get_enemies()
        audio = getattr(self.ctrl, "audio", None)
        if audio:
            boss = any(e.get("ai_tag") == "boss" for e in enemies)
            audio.ensure_music("boss" if boss else "combat")
        for pulser in self._pulsers:
            pulser.stop()
        self._pulsers = []
        self._enemy_layout.clear_widgets()
        self._cards = {}
        for i, enemy in enumerate(enemies):
            card = self._make_enemy_card(i, enemy)
            self._enemy_layout.add_widget(card)
            self._cards[i] = card

        if self._target_idx >= len(enemies):
            self._target_idx = 0

        self._title_lbl.text = "Combat — your move" if enemies else "Combat"

        log_lines = self.ctrl.get_log()
        self._combat_log.text = "\n".join(log_lines[-6:])

    def _refresh_charge(self):
        """Charge meter + the button that spends it."""
        info = self.ctrl.get_transform_info()
        if not info:
            self._charge_bar.height = 0
            self._charge_bar.opacity = 0
            self._transform_btn.height = 0
            self._transform_btn.opacity = 0
            self._transform_btn.disabled = True
            return
        self._charge_bar.opacity = 1
        self._charge_bar.height = dp(36)
        self._transform_btn.opacity = 1
        self._transform_btn.height = dp(48)

        def style(ready):
            # A ready ultimate should *look* ready, not just say so.
            btn = self._transform_btn
            btn._bg_color = COLORS["gold"] if ready else COLORS["panel_3"]
            btn._fg_color = COLORS["bg_2"] if ready else COLORS["text"]
            btn._on_state()

        if info["active"]:
            left = info["turns_left"]
            self._charge_bar.update(
                left, info["duration"],
                f"{info['name'].upper()}  ·  {left} turn"
                f"{'s' if left != 1 else ''} left")
            self._transform_btn.text = "Transformed"
            self._transform_btn.disabled = True
            style(False)
        else:
            self._charge_bar.update(
                info["pct"], 100,
                f"{info['name'].upper()}  ·  {info['pct']}%")
            if info["ready"]:
                self._transform_btn.text = "Transform — READY"
                self._transform_btn.disabled = False
                style(True)
            else:
                self._transform_btn.text = f"Charging  {info['pct']}%"
                self._transform_btn.disabled = True
                style(False)

    def _refresh_ability_btn(self):
        """The cooldown lives on the label, so a tap is never wasted."""
        info = self.ctrl.get_ability_info()
        if not info:
            return
        cd = info.get("cooldown", 0)
        if cd > 0:
            self._ability_btn.text = f"{info['name']}  {cd}"
            self._ability_btn.disabled = True
        else:
            self._ability_btn.text = info.get("name", "Ability")
            self._ability_btn.disabled = False

    def _do_transform(self):
        self._run_turn(lambda: self.ctrl.transform())

    def refresh_static(self):
        """Rebuild bars/cards to current state without triggering ceremonies
        (used right before replaying a pending turn)."""
        if not self.ctrl.has_player():
            return
        summary = self.ctrl.get_player_summary()
        self._hp_bar.update(summary["hp"], summary["max_hp"],
                            f"HP  {summary['hp']} / {summary['max_hp']}")
        if summary["max_mana"] > 0:
            self._mana_bar.update(summary["mana"], summary["max_mana"],
                                  f"Mana  {summary['mana']} / {summary['max_mana']}")

    def _dispatch_events(self):
        audio = getattr(self.ctrl, "audio", None)
        for e in self.ctrl.drain_events():
            if e.type == "sfx" and audio:
                audio.play_sfx(e.get("name"))
            elif e.type == "damage" and e.get("source") == "player":
                card = self._cards.get(e.get("target_id", -1))
                if card is None and self._cards:
                    card = self._cards.get(self._target_idx) or next(iter(self._cards.values()))
                if card is not None:
                    crit = e.get("crit")
                    fx.float_text(card, f"CRIT {e.get('amount')}!" if crit
                                  else f"-{e.get('amount')}",
                                  color=COLORS["gold"] if crit else COLORS["danger"],
                                  big=bool(crit))
                    fx.shake(card, intensity=dp(8) if crit else dp(5))
                    if crit:
                        fx.flash_screen(COLORS["gold"], alpha=0.10, d=0.2)
            elif e.type == "miss":
                if e.get("source") == "player" and self._cards:
                    card = self._cards.get(self._target_idx) or next(iter(self._cards.values()))
                    fx.float_text(card, "MISS", color=COLORS["muted"])
                else:
                    fx.float_text(self._hp_bar, "DODGED", color=COLORS["accent_2"])
            elif e.type == "player_hurt":
                fx.float_text(self._hp_bar, f"-{e.get('amount')}",
                              color=COLORS["danger"], big=bool(e.get("crit")))
                fx.flash_screen(COLORS["danger"],
                                alpha=0.26 if e.get("crit") else 0.16, d=0.3)
                fx.shake(self._hp_bar, intensity=dp(4))
            elif e.type == "heal":
                fx.float_text(self._hp_bar, f"+{e.get('amount')}", color=COLORS["good"])
            elif e.type == "enemy_defeated":
                self._rewards["xp"] += e.get("xp", 0)
            elif e.type == "telegraph":
                Toast.show(f"(!) {e.get('name')} winds up {e.get('skill')}!",
                           color=COLORS["warning"], duration=1.8)
            elif e.type == "level_up":
                fx.level_up_ceremony(e.get("level"))
                if audio:
                    audio.play_sfx("level_up")
            elif e.type == "loot":
                self._rewards["loot"].append(e.get("name"))
                if audio:
                    audio.play_sfx("loot")
            elif e.type == "gold":
                self._rewards["gold"] += e.get("amount", 0)
                if audio:
                    audio.play_sfx("gold")
            elif e.type == "spell_rank":
                Toast.show(f"{e.get('name')} -> Rank {e.get('rank')}  "
                           f"({e.get('perk')})", color=COLORS["gold"],
                           duration=2.2)
                fx.float_text(self._mana_bar, "RANK UP", color=COLORS["gold"])
            elif e.type == "charge_full":
                Toast.show(f"{e.get('name')} is ready — transform!",
                           color=COLORS["gold"], duration=2.0)
                fx.float_text(self._charge_bar, "READY", color=COLORS["gold"],
                              big=True)
            elif e.type == "transform":
                fx.flash_screen(COLORS["gold"], alpha=0.22, d=0.3)
                fx.transform_ceremony(
                    e.get("name", "Your other form"),
                    e.get("color", "#f4c95d"), e.get("glyph", ""),
                    e.get("blurb", ""), e.get("perks", ""), e.get("turns", 4))
            elif e.type == "transform_end":
                Toast.show(f"{e.get('name')} fades.", color=COLORS["muted"],
                           duration=1.6)

    def _make_enemy_card(self, idx, enemy):
        selected = idx == self._target_idx
        winding = enemy.get("wind_up", 0) > 0
        border = COLORS["warning"] if winding else (
            COLORS["accent"] if selected else COLORS["border_soft"])
        card = CardPanel(auto_height=True, padding=MD, spacing=dp(6),
                         fill_color=COLORS["panel"], border_color=border)
        if selected:
            card.set_fill(with_alpha(COLORS["accent"], 0.10))

        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(46),
                        spacing=dp(8))
        path = game_assets.resolve("portrait", enemy.get("id"))
        if path:
            top.add_widget(KivyImage(source=path, size_hint=(None, None),
                                     size=(dp(44), dp(44)), fit_mode="contain"))
        low_hp = enemy["hp"] < enemy["max_hp"] * 0.3
        name_color = COLORS["danger"] if low_hp else COLORS["text"]
        name_txt = enemy["name"] + ("  (ENRAGED)" if enemy.get("enraged") else "")
        name_lbl = Label(text=name_txt, font_size=dp(FONT_SIZES["body"]),
                         color=COLORS["danger"] if enemy.get("enraged") else name_color,
                         bold=True, halign="left", valign="middle")
        name_lbl.bind(size=name_lbl.setter("text_size"))
        top.add_widget(name_lbl)
        hp_lbl = Label(text=f"{enemy['hp']} / {enemy['max_hp']}",
                       font_size=dp(FONT_SIZES["small"]), color=COLORS["danger"],
                       halign="right", valign="middle",
                       size_hint_x=None, width=dp(64))
        hp_lbl.bind(size=hp_lbl.setter("text_size"))
        top.add_widget(hp_lbl)
        card.add_widget(top)

        hp_bar = StatBar(label_text="", color=COLORS["hp"])
        hp_bar.update(enemy["hp"], enemy["max_hp"])
        hp_bar.height = dp(10)
        hp_bar._label.height = 0
        hp_bar._label.opacity = 0
        card.add_widget(hp_bar)
        card._hp_bar_ref = hp_bar
        card._hp_lbl = hp_lbl
        card._max_hp = enemy["max_hp"]

        if enemy.get("intent"):
            card.add_widget(AutoLabel(text=f"› {enemy['intent']}",
                                      font_size=dp(FONT_SIZES["small"]),
                                      color=COLORS["warning"]))
        effects = enemy.get("status_effects", {})
        if effects:
            chips = BoxLayout(orientation="horizontal", size_hint_y=None,
                              height=dp(24), spacing=dp(6))
            for name in effects:
                chips.add_widget(Chip(text=name.title(), color=COLORS["xp"]))
            chips.add_widget(Label())  # left-pack the chips
            card.add_widget(chips)

        if winding:
            self._pulsers.append(fx.Pulser(card._border_col, COLORS["warning"]))

        prev = self._prev_hp.get(idx)
        if prev is not None and enemy["hp"] < prev:
            self._flash_card(card)
        self._prev_hp[idx] = enemy["hp"]

        card.bind(on_touch_down=lambda w, t, i=idx: self._select_target(w, t, i))
        return card

    def _flash_card(self, card):
        card.set_border(COLORS["danger"])
        orig = COLORS["accent"]

        def revert(_dt):
            card.set_border(orig)
        Clock.schedule_once(revert, 0.3)
        anim = Animation(opacity=0.55, d=0.08) + Animation(opacity=1, d=0.12)
        anim.start(card)

    def _select_target(self, widget, touch, idx):
        if widget.collide_point(*touch.pos):
            self._target_idx = idx
            self.refresh()
            return True
        return False

    def _do_attack(self):
        self._run_turn(lambda: self.ctrl.attack_enemy(self._target_idx))

    def _do_defend(self):
        self._run_turn(self.ctrl.defend)

    def _do_ability(self):
        self._run_turn(lambda: self.ctrl.use_ability(self._target_idx))

    def _do_run(self):
        self._run_turn(self.ctrl.run_from_combat)

    # ---------------- beat-based turn replay ----------------
    def _set_busy(self, busy):
        self._busy = busy
        for btn in (self._atk_btn, self._def_btn, self._ability_btn,
                    self._spell_btn, self._item_btn, self._run_btn):
            btn.disabled = busy

    def _run_turn(self, action):
        if self._busy:
            return
        action()  # engine resolves instantly; we replay its event stream
        self._run_replay(self.ctrl.drain_events())

    def _run_replay(self, events):
        self._set_busy(True)

        def step(i, _dt=None):
            if i >= len(events):
                self._set_busy(False)
                self.refresh()
                return
            beat = self._play_one(events[i])
            if beat <= 0:
                step(i + 1)
            else:
                Clock.schedule_once(lambda _d: step(i + 1), beat)
        step(0)

    def _play_one(self, e):
        """Apply one event's feedback. Returns the beat (pause) after it."""
        audio = getattr(self.ctrl, "audio", None)
        t = e.type
        if t == "sfx":
            if audio:
                audio.play_sfx(e.get("name"))
            return 0
        if t == "cast":
            return 0.15
        if t == "damage" and e.get("source") == "player":
            idx = e.get("target_id", -1)
            card = self._cards.get(idx)
            if card is None and self._cards:
                card = self._cards.get(self._target_idx) or next(iter(self._cards.values()))
            if card is not None:
                crit = e.get("crit")
                fx.float_text(card, f"CRIT {e.get('amount')}!" if crit
                              else f"-{e.get('amount')}",
                              color=COLORS["gold"] if crit else COLORS["danger"],
                              big=bool(crit))
                fx.shake(card, intensity=dp(8) if crit else dp(5))
                if crit:
                    fx.flash_screen(COLORS["gold"], alpha=0.10, d=0.2)
                hp_left = e.get("hp_left")
                if hp_left is not None and hasattr(card, "_hp_bar_ref"):
                    card._hp_bar_ref.update(hp_left, card._max_hp)
                    card._hp_lbl.text = f"{hp_left} / {card._max_hp}"
            return 0.5
        if t == "miss":
            if e.get("source") == "player" and self._cards:
                card = self._cards.get(self._target_idx) or next(iter(self._cards.values()))
                fx.float_text(card, "MISS", color=COLORS["muted"])
            else:
                fx.float_text(self._hp_bar, "DODGED", color=COLORS["accent_2"])
            return 0.45
        if t == "enemy_defeated":
            self._rewards["xp"] += e.get("xp", 0)
            self._defeated.append((e.get("monster_id"), e.get("name")))
            if e.get("boss"):
                self._boss_name = e.get("name")
            card = self._cards.pop(e.get("index", -1), None)
            if card is not None:
                anim = Animation(opacity=0, height=0, d=0.35, t="out_quad")
                anim.start(card)
            return 0.6
        if t == "player_hurt":
            self._took_damage = True
            fx.float_text(self._hp_bar, f"-{e.get('amount')}",
                          color=COLORS["danger"], big=bool(e.get("crit")))
            fx.flash_screen(COLORS["danger"],
                            alpha=0.26 if e.get("crit") else 0.16, d=0.3)
            fx.shake(self._hp_bar, intensity=dp(4))
            hp_left = e.get("hp_left")
            if hp_left is not None:
                summary = self.ctrl.get_player_summary()
                self._hp_bar.update(hp_left, summary.get("max_hp", 1),
                                    f"HP  {hp_left} / {summary.get('max_hp', 1)}")
            return 0.55
        if t == "heal":
            fx.float_text(self._hp_bar, f"+{e.get('amount')}", color=COLORS["good"])
            return 0.4
        if t == "telegraph":
            Toast.show(f"(!) {e.get('name')} winds up {e.get('skill')}!",
                       color=COLORS["warning"], duration=1.8)
            return 0.55
        if t == "level_up":
            self._pending_levels.append((e.get("level"), dict(e.data)))
            return 0.2
        if t == "loot":
            rarity = "common"
            try:
                # LOOT carries item_id; color the reward line by rarity
                rarity = self.ctrl.get_item_rarity(e.get("item_id"))
            except Exception:
                pass
            self._rewards["loot"].append((e.get("name"),
                                          RARITY_COLORS.get(rarity, COLORS["text"])))
            if audio:
                audio.play_sfx("loot")
            return 0
        if t == "gold":
            self._rewards["gold"] += e.get("amount", 0)
            if audio:
                audio.play_sfx("gold")
            return 0
        if t == "combat_end":
            self._won = bool(e.get("victory"))
            return 0
        return 0

    def _go_spells(self):
        self.manager.get_screen("spells").set_combat_mode(True, self._target_idx)
        fade_to(self.manager, "spells")

    def _go_items(self):
        self.manager.get_screen("inventory").set_combat_mode(True)
        fade_to(self.manager, "inventory")
