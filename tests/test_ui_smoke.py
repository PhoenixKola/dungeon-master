"""Smoke tests for the two UIs.

Every UI break this project shipped -- the blank victory screen, the ending card
that built half-way and stopped, the tofu glyphs -- was invisible to an
engine-only suite. These tests actually construct the real UIs, drive them
through the states that broke before, and fail if a widget tree raises.

They are skipped, not failed, where the toolkit can't open a display, so the
suite still runs on a headless box without a fake pass.
"""

import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("KIVY_NO_ARGS", "1")
os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")

CLASSES = ("warrior", "rogue", "mage")


# --------------------------------------------------------------------------- #
#  Desktop (Tkinter)
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def tk_root():
    """One Tk root for the whole module.

    Tk does not like several live Tk() instances in one process -- doing that
    made these tests skip at random -- so the root is shared and each test
    starts a fresh game on it instead.
    """
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available for Tkinter")
    root.geometry("1480x900")
    yield root
    try:
        root.destroy()
    except Exception:
        pass


@pytest.fixture(scope="module")
def desktop(tk_root):
    import ui
    app = ui.DungeonUI(tk_root)
    if app.start_overlay is not None:
        app._title_anim_running = False
        try:
            app.start_overlay.destroy()
        except Exception:
            pass
        app.start_overlay = None
    return app, tk_root


def _pump(root):
    root.update_idletasks()
    root.update()


def _close_modals(root):
    import tkinter as tk
    for w in root.winfo_children():
        if isinstance(w, tk.Toplevel):
            try:
                w.destroy()
            except Exception:
                pass


@pytest.mark.parametrize("class_name", CLASSES)
def test_desktop_builds_and_refreshes_for_every_class(desktop, class_name):
    app, root = desktop
    app.game.new_game("Hero", class_name, "normal")
    app.refresh_ui(initial=True)
    _pump(root)


@pytest.mark.parametrize("class_name", CLASSES)
def test_desktop_character_sheet_opens_for_every_class(desktop, class_name):
    app, root = desktop
    app.game.new_game("Hero", class_name, "normal")
    app.refresh_ui(initial=True)
    app.show_character_modal()
    _pump(root)
    _close_modals(root)


def test_desktop_modals_all_open(desktop):
    app, root = desktop
    app.game.new_game("Hero", "mage", "normal")
    app.refresh_ui(initial=True)
    for opener in (app.show_character_modal, app.show_journal_modal,
                   app.show_achievements, app.show_how_to_play):
        opener()
        _pump(root)
        _close_modals(root)


@pytest.mark.parametrize("class_name", CLASSES)
def test_desktop_combat_panel_renders(desktop, class_name):
    from engine.combat import build_monster
    app, root = desktop
    app.game.new_game("Hero", class_name, "normal")
    app.game.active_enemies = [
        build_monster("goblin", app.game.monsters["goblin"]),
        build_monster("cave_bat", app.game.monsters["cave_bat"]),
    ]
    app.refresh_ui()
    _pump(root)


def test_desktop_transform_cue_does_not_raise(desktop):
    """The ceremony that used to fail silently behind a bare except."""
    from engine.combat import build_monster
    import desktop_fx
    app, root = desktop
    app.game.new_game("Hero", "warrior", "normal")
    app.game.active_enemies = [build_monster("goblin", app.game.monsters["goblin"])]
    app.game.player.charge = app.game.CHARGE_MAX
    app.refresh_ui()
    app.game.transform()
    for event in app.game.drain_events():
        if event.type == "transform":
            app._play_desktop_event(event)
    _pump(root)
    _close_modals(root)


@pytest.mark.parametrize("ending", ["Defeat", "Hero Ending", "Greed Ending",
                                    "Power Ending", "Cleanse Ending"])
def test_desktop_ending_card_builds_fully(tk_root, ending):
    """A missing colour key once clipped this card at ~170px."""
    import desktop_fx
    from engine.game import Game
    game = Game()
    game.new_game("Hero", "mage", "normal")
    top = desktop_fx.ending(tk_root, ending, game.run_stats())
    tk_root.update_idletasks()
    # The card is place()d, so the Toplevel never sizes to it -- measure the
    # card itself. A card that raised part-way through (as the missing colour
    # key once did) stops around 170px instead of ~450.
    tallest = max((c.winfo_reqheight() for c in top.winfo_children()), default=0)
    assert tallest > 300, f"ending card did not build fully ({tallest}px)"
    top.destroy()


def test_desktop_victory_ceremony_builds(tk_root):
    import desktop_fx
    rewards = {"xp": 30, "gold": 12, "loot": [("Potion", "#fff")]}
    top = desktop_fx.victory(tk_root, rewards, defeated=[("goblin", "Goblin")],
                             xp_state=(10, 40, 30), flawless=True,
                             boss_name="Moon Guardian")
    tk_root.update_idletasks()
    top.destroy()


def test_desktop_level_up_ceremony_builds(tk_root):
    import desktop_fx
    top = desktop_fx.level_up(tk_root, 5, {"hp_gain": 5, "atk_gain": 1,
                                           "spells": ["You learn Ignite!"]})
    tk_root.update_idletasks()
    top.destroy()


def test_desktop_shop_buy_tab_lists_stock(desktop):
    app, root = desktop
    app.game.new_game("Hero", "warrior", "normal")
    app.game.player.location = "merchant_shop"
    app._set_shop_mode("buy")
    _pump(root)
    assert app.shop_item_map, "buy tab listed nothing"
    assert set(app.shop_item_map.values()) <= set(app.game.items)


def test_desktop_shop_sell_tab_hides_quest_items(desktop):
    app, root = desktop
    app.game.new_game("Hero", "warrior", "normal")
    app.game.player.location = "merchant_shop"
    app.game.player.inventory = ["potion", "moon_key"]
    app._set_shop_mode("sell")
    _pump(root)
    # The quest item must not be offered; the potion must be.
    assert "potion" in app.sell_item_map.values()
    assert "moon_key" not in app.sell_item_map.values()
    app._set_shop_mode("buy")


def test_desktop_shop_tabs_swap_content(desktop):
    """Each tab owns the panel -- the other tab's map must clear."""
    app, root = desktop
    app.game.new_game("Hero", "warrior", "normal")
    app.game.player.location = "merchant_shop"
    app.game.player.inventory = ["potion"]
    app._set_shop_mode("sell")
    _pump(root)
    assert app.sell_item_map and not app.shop_item_map
    app._set_shop_mode("buy")
    _pump(root)
    assert app.shop_item_map and not app.sell_item_map


def test_desktop_loads_a_save_made_mid_combat(desktop, tmp_path, monkeypatch):
    """Regression: _selected_enemy_index was only ever assigned inside
    _render_combat, so loading straight into a fight crashed on frame one."""
    from engine.combat import build_monster
    from engine import saves
    monkeypatch.setattr(saves, "SAVES_DIR", tmp_path)
    app, root = desktop
    app.game.new_game("Hero", "warrior", "normal")
    app.game.active_enemies = [
        build_monster("goblin", app.game.monsters["goblin"])]
    app.game.save("midfight")
    app.game.active_enemies = []
    app.game.load("midfight")
    app.refresh_ui(initial=True)      # must not raise
    _pump(root)
    assert app.game.active_enemies


def test_desktop_take_button_appears_for_room_items(desktop):
    app, root = desktop
    app.game.new_game("Hero", "warrior", "normal")
    app.game.player.location = "moonwell"          # holds an elixir
    app.refresh_ui()
    _pump(root)
    assert app.area_frame.winfo_children(), "no take affordance rendered"


# --------------------------------------------------------------------------- #
#  Mobile (Kivy)
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def kivy_app():
    pytest.importorskip("kivy")
    from kivy.config import Config
    Config.set("graphics", "width", "400")
    Config.set("graphics", "height", "780")
    try:
        from kivy.base import EventLoop
        from mobile.app import DungeonMasterApp
        app = DungeonMasterApp()
        root = app.build()
        EventLoop.ensure_window()
    except Exception as exc:                        # no GL/display in CI
        pytest.skip(f"kivy window unavailable: {exc}")
    yield app, root


MOBILE_SCREENS = ["start", "class_select", "game", "combat", "inventory",
                  "spells", "journal", "shop", "map", "character", "settings",
                  "save_load", "dialogue"]


def test_mobile_registers_every_screen(kivy_app):
    _app, root = kivy_app
    names = {s.name for s in root.screens}
    missing = set(MOBILE_SCREENS) - names
    assert not missing, f"screens missing from the app: {missing}"


@pytest.mark.parametrize("class_name", CLASSES)
def test_mobile_screens_refresh_for_every_class(kivy_app, class_name):
    """Drives each screen's refresh -- where the tofu and layout breaks lived."""
    app, root = kivy_app
    app.ctrl.new_game("Hero", class_name, "normal")
    for name in ("game", "inventory", "spells", "journal", "map", "character",
                 "settings"):
        screen = root.get_screen(name)
        if hasattr(screen, "refresh"):
            screen.refresh()


def test_mobile_combat_screen_refreshes(kivy_app):
    from engine.combat import build_monster
    app, root = kivy_app
    app.ctrl.new_game("Hero", "mage", "normal")
    game = app.ctrl.game
    game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
    screen = root.get_screen("combat")
    screen.refresh()
    assert not screen._transform_btn.disabled or game.player.charge < game.CHARGE_MAX


def test_mobile_transform_button_lights_up_when_charged(kivy_app):
    from engine.combat import build_monster
    app, root = kivy_app
    app.ctrl.new_game("Hero", "rogue", "normal")
    game = app.ctrl.game
    game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
    game.player.charge = game.CHARGE_MAX
    screen = root.get_screen("combat")
    screen.refresh()
    assert screen._transform_btn.disabled is False
    assert "READY" in screen._transform_btn.text


def test_mobile_shop_sell_mode_renders(kivy_app):
    app, root = kivy_app
    app.ctrl.new_game("Hero", "warrior", "normal")
    app.ctrl.game.player.location = "merchant_shop"
    app.ctrl.game.player.inventory = ["potion", "moon_key"]
    screen = root.get_screen("shop")
    screen._set_mode("sell")
    rows = app.ctrl.get_sellable_items()
    assert [r["id"] for r in rows] == ["potion"]
    screen._set_mode("buy")


def test_mobile_take_buttons_render_for_room_items(kivy_app):
    app, root = kivy_app
    app.ctrl.new_game("Hero", "warrior", "normal")
    app.ctrl.game.player.location = "moonwell"
    screen = root.get_screen("game")
    screen.refresh()
    assert screen._items_row.children, "no take affordance on mobile"


def test_mobile_and_desktop_agree_on_transform(kivy_app):
    """Both UIs must read the same engine data for every class."""
    app, _root = kivy_app
    for class_name in CLASSES:
        app.ctrl.new_game("Hero", class_name, "normal")
        info = app.ctrl.get_transform_info()
        assert info and info["name"] and info["perks"], class_name
