import json
import shutil
import tempfile
from pathlib import Path

import pytest

from engine.game import Game, CLASS_DATA, SPELLS
from engine.models import Player, MonsterState
from engine.combat import build_monster, roll_damage, roll_gold, roll_loot
from engine.commands import parse_command
from engine.saves import save_game, load_game, delete_save, list_saves, SAVES_DIR


@pytest.fixture
def game():
    g = Game()
    g.new_game("Tester", "warrior", "normal")
    return g


@pytest.fixture
def mage_game():
    g = Game()
    g.new_game("Mage", "mage", "normal")
    return g


@pytest.fixture
def rogue_game():
    g = Game()
    g.new_game("Rogue", "rogue", "normal")
    return g


class TestContentLoading:
    def test_rooms_load(self):
        g = Game()
        assert len(g.base_rooms) > 0

    def test_items_load(self):
        g = Game()
        assert len(g.base_items) > 0

    def test_monsters_load(self):
        g = Game()
        assert len(g.base_monsters) > 0

    def test_npcs_load(self):
        g = Game()
        assert len(g.base_npcs) > 0

    def test_quests_load(self):
        g = Game()
        assert len(g.base_quests) > 0

    def test_dialogues_load(self):
        g = Game()
        assert len(g.base_dialogues) > 0

    def test_content_validation_passes(self):
        g = Game()
        assert len(g.content_errors) == 0, f"Content errors: {g.content_errors}"


class TestNewGame:
    def test_warrior_starts_correctly(self, game):
        assert game.player.class_name == "Warrior"
        assert game.player.hp == game.player.max_hp
        assert game.player.location == "village_square"

    def test_mage_starts_correctly(self, mage_game):
        assert mage_game.player.class_name == "Mage"
        assert mage_game.player.mana > 0
        assert "firebolt" in mage_game.player.spells

    def test_rogue_starts_correctly(self, rogue_game):
        assert rogue_game.player.class_name == "Rogue"
        assert rogue_game.player.attack >= 8

    def test_all_classes_initialize(self):
        for cls in CLASS_DATA:
            g = Game()
            g.new_game("Test", cls, "normal")
            assert g.player is not None
            assert g.player.hp > 0

    def test_all_difficulties(self):
        for diff in ["story", "normal", "hard"]:
            g = Game()
            g.new_game("Test", "warrior", diff)
            assert g.player.difficulty == diff


class TestMovement:
    def test_move_north(self, game):
        result = game.process_command("north")
        assert "Forest Path" in result

    def test_move_shorthand(self, game):
        result = game.process_command("n")
        assert "Forest Path" in result

    def test_move_go(self, game):
        result = game.process_command("go east")
        assert "Merchant" in result

    def test_invalid_direction(self, game):
        # Merchant Shop only has a west exit; north is a wall.
        game.player.location = "merchant_shop"
        result = game.process_command("north")
        assert "cannot" in result.lower()

    def test_move_blocked_by_combat(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        result = game.process_command("north")
        assert "cannot leave" in result.lower()


class TestItems:
    def test_take_item(self, game):
        game.player.location = "forest_path"
        result = game.process_command("take forest herb")
        assert "take" in result.lower() or "Forest Herb" in result
        assert "forest_herb" in game.player.inventory

    def test_use_potion(self, game):
        game.player.hp = 10
        game.player.inventory.append("potion")
        result = game.process_command("use potion")
        assert "recover" in result.lower()
        assert game.player.hp > 10

    def test_equip_item(self, game):
        game.player.inventory.append("iron_sword")
        old_attack = game.player.attack
        result = game.process_command("equip iron sword")
        assert "equip" in result.lower()
        assert game.player.weapon == "iron_sword"
        assert game.player.attack > old_attack

    def test_equip_no_duplicate_bonus(self, game):
        game.player.inventory.append("iron_sword")
        game.process_command("equip iron sword")
        attack_after_first = game.player.attack
        game.player.inventory.append("iron_sword")
        game.process_command("equip iron sword")
        assert game.player.attack == attack_after_first

    def test_quest_item_cannot_drop(self, game):
        game.player.inventory.append("moon_key")
        result = game.process_command("drop moon key")
        assert "cannot" in result.lower()
        assert "moon_key" in game.player.inventory


class TestShop:
    def test_buy_item(self, game):
        game.player.location = "merchant_shop"
        game.player.gold = 100
        result = game.process_command("buy potion")
        assert "buy" in result.lower()
        assert "potion" in game.player.inventory

    def test_buy_insufficient_gold(self, game):
        game.player.location = "merchant_shop"
        game.player.gold = 0
        result = game.process_command("buy iron sword")
        assert "need" in result.lower() or "enough" in result.lower()


class TestDialogue:
    def test_talk_npc(self, game):
        result = game.process_command("talk")
        assert "Elder Rowan" in result

    def test_choose_quest(self, game):
        result = game.process_command("choose quest")
        assert "relic" in result.lower() or "cave" in result.lower()
        assert game.player.flags["quest_started"]


class TestCombat:
    def test_attack_enemy(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        game.active_enemies[0].dodge = 0.0
        game.player.accuracy = 1.0  # guarantee the strike lands (miss is now possible)
        result = game.process_command("attack")
        assert "damage" in result.lower()

    def test_enemy_defeat(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        game.active_enemies[0].hp = 1
        game.active_enemies[0].dodge = 0.0
        game.player.accuracy = 1.0  # guarantee the killing blow lands
        result = game.process_command("attack")
        assert "defeated" in result.lower()

    def test_defend(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        result = game.process_command("defend")
        assert "guard" in result.lower() or "shielded" in result.lower() or "damage" in result.lower()

    def test_run_away(self, game):
        escaped = False
        for _ in range(30):
            game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
            game.player.hp = game.player.max_hp
            result = game.process_command("run")
            if "escape" in result.lower():
                escaped = True
                break
        assert escaped, "Should escape at least once in 30 tries"


class TestXPLevelUp:
    def test_gain_xp(self, game):
        old_xp = game.player.xp
        game.gain_xp(10)
        assert game.player.xp == old_xp + 10

    def test_level_up(self, game):
        game.player.xp = 24
        game.gain_xp(5)
        assert game.player.level >= 2


class TestSaveLoad:
    def test_save_and_load(self, game):
        game.player.gold = 999
        game.save("test_slot_pytest")
        game2 = Game()
        game2.new_game("Other", "mage", "hard")
        game2.load("test_slot_pytest")
        assert game2.player.gold == 999
        assert game2.player.name == "Tester"
        delete_save("test_slot_pytest")

    def test_load_nonexistent(self, game):
        result = game.process_command("load nonexistent_xyz_slot")
        assert "no save" in result.lower() or "not found" in result.lower()

    def test_corrupted_save_handled(self, game, tmp_path):
        SAVES_DIR.mkdir(parents=True, exist_ok=True)
        bad_path = SAVES_DIR / "corrupted_test.json"
        bad_path.write_text("{ broken json {{}", encoding="utf-8")
        result = game.process_command("load corrupted_test")
        assert "corrupt" in result.lower() or "error" in result.lower() or "cannot" in result.lower()
        bad_path.unlink(missing_ok=True)


class TestMoonKeyEnding:
    def test_moon_key_from_chief(self, game):
        game.player.location = "goblin_nest"
        game.active_enemies = [build_monster("goblin_chief", game.monsters["goblin_chief"])]
        game.active_enemies[0].hp = 1
        game.active_enemies[0].dodge = 0.0
        game.player.accuracy = 1.0  # guarantee the killing blow lands
        game.process_command("attack")
        assert "moon_key" in game.player.inventory

    def test_hero_ending(self, game):
        game.player.flags["quest_started"] = True
        game.player.flags["relic_found"] = True
        game.player.inventory.append("moon_relic")
        game.player.location = "abandoned_shrine"
        result = game.process_command("choose relic")
        assert "Hero Ending" in result
        assert game.finished

    def test_power_ending(self, game):
        game.player.flags["relic_found"] = True
        game.player.inventory.append("moon_relic")
        game.player.location = "ancient_chamber"
        game.rooms["ancient_chamber"]["enemy_ids"] = []
        result = game.process_command("use moon relic")
        assert "Power Ending" in result
        assert game.finished


class TestCommandParser:
    def test_basic_directions(self):
        assert parse_command("n") == ("move", "north", None)
        assert parse_command("south") == ("move", "south", None)
        assert parse_command("go east") == ("move", "east", None)

    def test_take_commands(self):
        assert parse_command("take sword") == ("take", "sword", None)
        assert parse_command("pick up potion") == ("take", "potion", None)
        assert parse_command("grab herb") == ("take", "herb", None)

    def test_talk_commands(self):
        assert parse_command("talk") == ("talk", "", None)
        assert parse_command("talk to elder") == ("talk", "elder", None)
        assert parse_command("talk elder") == ("talk", "elder", None)

    def test_cast_commands(self):
        assert parse_command("cast firebolt 2") == ("cast", "firebolt", "2")
        assert parse_command("cast heal") == ("cast", "heal", None)
        assert parse_command("cast") == ("spellbook", None, None)

    def test_unknown_command(self):
        action, _, _ = parse_command("xyzzy")
        assert action == "unknown"


class TestNewSpells:
    def test_frost_shard_chills(self, mage_game):
        mage_game.player.spells.append("frost_shard")
        mage_game.player.mana = 20
        mage_game.active_enemies = [build_monster("cave_troll", mage_game.monsters["cave_troll"])]
        result = mage_game.cast_spell("frost_shard", "1")
        assert "frost shard" in result.lower()
        # Enemy may have died; if alive it should be chilled.
        if mage_game.active_enemies:
            assert mage_game.active_enemies[0].status_effects.get("chilled", 0) > 0

    def test_life_drain_heals(self, mage_game):
        mage_game.player.spells.append("life_drain")
        mage_game.player.mana = 20
        mage_game.player.hp = 5
        # Near-dead foe: it dies to the drain, so there is no counter-attack.
        enemy = build_monster("cave_troll", mage_game.monsters["cave_troll"])
        enemy.hp = 1
        mage_game.active_enemies = [enemy]
        mage_game.cast_spell("life_drain", "1")
        assert mage_game.player.hp > 5

    def test_arcane_barrier_buffs(self, mage_game):
        mage_game.player.spells.append("arcane_barrier")
        mage_game.player.mana = 20
        mage_game.cast_spell("arcane_barrier")
        assert mage_game.player.status_effects.get("shielded", 0) > 0
        assert mage_game.player.status_effects.get("regen", 0) > 0


class TestCombatItems:
    def test_smoke_bomb_escapes(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        game.player.inventory.append("smoke_bomb")
        result = game.use_item("smoke bomb")
        assert "slip away" in result.lower()
        assert game.active_enemies == []

    def test_throwing_knife_damages(self, game):
        game.active_enemies = [build_monster("cave_troll", game.monsters["cave_troll"])]
        start_hp = game.active_enemies[0].hp
        game.player.inventory.append("throwing_knife")
        game.use_item("throwing knife")
        assert "throwing_knife" not in game.player.inventory

    def test_antidote_cures(self, game):
        game.player.status_effects["poisoned"] = 3
        game.player.inventory.append("antidote")
        result = game.use_item("antidote")
        assert "poisoned" not in game.player.status_effects


class TestShopkeepers:
    def test_blacksmith_sells(self, game):
        game.player.location = "smithy"
        assert len(game.shop_items()) > 0
        game.player.gold = 100
        result = game.process_command("buy war axe")
        assert "war_axe" in game.player.inventory

    def test_reforge_weapon(self, game):
        game.player.location = "smithy"
        game.player.gold = 100
        game.player.inventory.append("iron_sword")
        game.equip_item("iron sword")
        atk = game.player.attack
        game.process_command("choose reforge")
        assert game.player.attack == atk + 2


class TestCleanseEnding:
    def test_cleanse_ending(self, game):
        game.player.flags["relic_found"] = True
        game.player.inventory.append("moon_relic")
        game.player.location = "moonwell"
        result = game.process_command("choose cleanse")
        assert "Cleanse Ending" in result
        assert game.finished


class TestDifficulty:
    def test_story_easier(self):
        monster = build_monster("goblin", {"name": "Goblin", "hp": 10, "attack": 3,
                                            "gold_drop": [1, 4], "loot_table": []}, "story")
        assert monster.hp < 10
        assert monster.attack < 3


class TestCombatFormula:
    def test_resolve_attack_hits_and_mitigates(self):
        from engine.combat import resolve_attack
        atk = build_monster("a", {"name": "A", "hp": 10, "attack": 10, "gold_drop": [0, 0],
                                  "loot_table": [], "accuracy": 1.0, "crit_chance": 0.0})
        soft = build_monster("b", {"name": "B", "hp": 10, "attack": 1, "gold_drop": [0, 0],
                                   "loot_table": [], "defense": 0})
        hard = build_monster("c", {"name": "C", "hp": 10, "attack": 1, "gold_drop": [0, 0],
                                   "loot_table": [], "defense": 5})
        # Average over many rolls: higher defense reduces damage taken.
        soft_total = sum(resolve_attack(atk, soft, variance=0.0).damage for _ in range(200))
        hard_total = sum(resolve_attack(atk, hard, variance=0.0).damage for _ in range(200))
        assert hard_total < soft_total

    def test_miss_possible_and_dodge_helps(self):
        from engine.combat import resolve_attack
        atk = build_monster("a", {"name": "A", "hp": 10, "attack": 6, "gold_drop": [0, 0],
                                  "loot_table": [], "accuracy": 0.85})
        evasive = build_monster("b", {"name": "B", "hp": 10, "attack": 1, "gold_drop": [0, 0],
                                      "loot_table": [], "dodge": 0.4})
        misses = sum(1 for _ in range(300) if not resolve_attack(atk, evasive).hit)
        assert misses > 0  # dodge produces real misses

    def test_crit_multiplies_damage(self):
        from engine.combat import resolve_attack
        crit_atk = build_monster("a", {"name": "A", "hp": 10, "attack": 10, "gold_drop": [0, 0],
                                       "loot_table": [], "accuracy": 1.0, "crit_chance": 1.0,
                                       "crit_mult": 2.0})
        target = build_monster("b", {"name": "B", "hp": 10, "attack": 1, "gold_drop": [0, 0],
                                     "loot_table": [], "defense": 0})
        result = resolve_attack(crit_atk, target, variance=0.0, guaranteed_hit=True)
        assert result.crit and result.damage >= 10  # 10 attack * 2.0 crit


class TestEnemyAI:
    def test_telegraph_then_heavy(self):
        from engine.combat import decide_enemy_action
        boss = build_monster("boss", {"name": "Boss", "hp": 40, "attack": 6, "gold_drop": [0, 0],
                                      "loot_table": [], "skill_name": "Slam", "skill_chance": 1.0,
                                      "skill_damage_bonus": 4, "telegraph": True, "ai_tag": "boss"})
        first = decide_enemy_action(boss)
        assert first["kind"] == "telegraph" and boss.wind_up == 1
        second = decide_enemy_action(boss)
        assert second["kind"] == "heavy" and boss.wind_up == 0

    def test_enrage_triggers_once(self):
        from engine.combat import check_enrage
        boss = build_monster("boss", {"name": "Boss", "hp": 40, "attack": 6, "gold_drop": [0, 0],
                                      "loot_table": [], "enrage_threshold": 0.5, "enrage_bonus": 3})
        boss.hp = 15  # below 50%
        msg = check_enrage(boss)
        assert msg and boss.enraged and boss.attack == 9
        assert check_enrage(boss) is None  # does not re-trigger


class TestEventBus:
    def test_attack_emits_damage_or_miss(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        game.drain_events()
        game.process_command("attack")
        types = {e.type for e in game.drain_events()}
        # Every attack resolves to exactly one of these outcomes.
        assert types & {"damage", "miss"}

    def test_levelup_and_loot_events(self, game):
        game.drain_events()
        game.gain_xp(1000)
        assert any(e.type == "level_up" for e in game.drain_events())


class TestDataDrivenUnlocks:
    def test_mage_learns_spell_by_level(self, mage_game):
        mage_game.player.spells = ["firebolt", "heal"]
        mage_game.player.level = 2
        mage_game.player.xp = 0
        mage_game.player.next_xp = 5
        mage_game.gain_xp(1000)  # rocket through several levels
        assert "chain_lightning" in mage_game.player.spells

    def test_class_data_from_json(self):
        assert CLASS_DATA["rogue"]["crit_chance"] >= 0.15  # rogue is a crit build

    def test_hard_tougher(self):
        monster = build_monster("goblin", {"name": "Goblin", "hp": 10, "attack": 5,
                                            "gold_drop": [1, 4], "loot_table": []}, "hard")
        assert monster.hp > 10
        assert monster.attack > 5


class TestSpellMastery:
    def test_rank_climbs_with_casts(self, mage_game):
        assert mage_game.spell_rank("firebolt") == 1
        mage_game.player.spell_casts["firebolt"] = 6
        assert mage_game.spell_rank("firebolt") == 2
        mage_game.player.spell_casts["firebolt"] = 16
        assert mage_game.spell_rank("firebolt") == 3

    def test_rank_caps_at_three(self, mage_game):
        mage_game.player.spell_casts["firebolt"] = 500
        assert mage_game.spell_rank("firebolt") == mage_game.MAX_RANK

    def test_rank_three_discounts_mana(self, mage_game):
        base = mage_game.spell_cost("firebolt")
        mage_game.player.spell_casts["firebolt"] = 16
        assert mage_game.spell_cost("firebolt") == base - 1

    def test_casting_counts_and_ranks_up(self, mage_game):
        mage_game.player.max_mana = 200
        mage_game.player.mana = 200
        mage_game.player.spell_casts["heal"] = 5  # one short of Rank II
        mage_game.player.hp = 1
        out = mage_game.cast_spell("heal")
        assert mage_game.player.spell_casts["heal"] == 6
        assert "Rank II" in out

    def test_refused_cast_does_not_count(self, mage_game):
        mage_game.active_enemies = []
        before = mage_game.player.spell_casts.get("firebolt", 0)
        mage_game.cast_spell("firebolt")  # no target -> refused
        assert mage_game.player.spell_casts.get("firebolt", 0) == before

    def test_unaffordable_cast_does_not_count(self, mage_game):
        mage_game.player.mana = 0
        mage_game.cast_spell("heal")
        assert mage_game.player.spell_casts.get("heal", 0) == 0

    def test_rank_survives_a_save_round_trip(self, mage_game):
        mage_game.player.spell_casts["firebolt"] = 9
        restored = Player.from_dict(mage_game.player.to_dict())
        assert restored.spell_casts["firebolt"] == 9


class TestAbilityCooldown:
    def test_ability_goes_on_cooldown(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        game.use_ability()
        assert game.player.ability_cooldown > 0

    def test_second_use_is_refused(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        game.use_ability()
        assert "recovering" in game.use_ability()

    def test_cooldown_ticks_down_each_turn(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        game.use_ability()
        start = game.player.ability_cooldown
        game.enemy_turn()
        assert game.player.ability_cooldown == start - 1

    def test_failed_backstab_keeps_ability_ready(self, rogue_game):
        rogue_game.active_enemies = []
        rogue_game.use_ability()
        assert rogue_game.player.ability_cooldown == 0


class TestRestBalance:
    def test_wild_rest_spends_a_charge(self, game):
        game.player.location = "misty_grove"
        game.player.hp = 1
        before = game.player.rest_charges
        game.rest()
        assert game.player.rest_charges == before - 1

    def test_wild_rest_runs_out(self, game):
        game.player.location = "misty_grove"
        game.player.rest_charges = 0
        game.player.hp = 1
        assert "no camp supplies" in game.rest()

    def test_village_rest_is_free_and_restocks(self, game):
        game.player.location = "village_square"
        game.player.rest_charges = 0
        game.player.hp = 1
        game.rest()
        assert game.player.rest_charges == game.MAX_REST_CHARGES

    def test_rest_at_full_health_is_refused(self, game):
        game.player.location = "misty_grove"
        before = game.player.rest_charges
        assert "already rested" in game.rest()
        assert game.player.rest_charges == before

    def test_cannot_rest_in_combat(self, game):
        game.player.hp = 1
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        assert "cannot rest" in game.rest()


class TestTransformation:
    def _charged(self, g):
        g.player.charge = g.CHARGE_MAX
        g.active_enemies = [build_monster("goblin", g.monsters["goblin"])]
        return g

    def test_charge_builds_from_landing_hits(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        game.emit("damage", source="player", target="Goblin", amount=5)
        assert game.player.charge == game.CHARGE_ON_HIT

    def test_charge_builds_from_taking_hits(self, game):
        game.emit("player_hurt", amount=3)
        assert game.player.charge == game.CHARGE_ON_HURT

    def test_enemy_damage_does_not_charge_the_meter(self, game):
        game.emit("damage", source="enemy", target="Tester", amount=5)
        assert game.player.charge == 0

    def test_charge_is_capped(self, game):
        for _ in range(50):
            game.emit("player_hurt", amount=1)
        assert game.player.charge == game.CHARGE_MAX

    def test_transform_refused_without_charge(self, game):
        game.active_enemies = [build_monster("goblin", game.monsters["goblin"])]
        assert "Not enough power" in game.transform()

    def test_transform_refused_outside_combat(self, game):
        game.player.charge = game.CHARGE_MAX
        assert "nothing to unleash" in game.transform()

    def test_transform_applies_and_spends_charge(self, game):
        self._charged(game)
        atk = game.player.attack
        game.transform()
        assert game.player.charge == 0
        assert game.is_transformed()
        gain = game.TRANSFORM_DATA["warrior"]["deltas"]["attack"]
        assert game.player.attack == atk + gain

    def test_transform_reverts_stats_exactly(self, rogue_game):
        self._charged(rogue_game)
        before = (rogue_game.player.attack, rogue_game.player.crit_chance,
                  rogue_game.player.dodge, rogue_game.player.accuracy)
        rogue_game.transform()
        for _ in range(rogue_game.TRANSFORM_DURATION + 1):
            rogue_game._tick_cooldowns()
        assert not rogue_game.is_transformed()
        after = (rogue_game.player.attack, rogue_game.player.crit_chance,
                 rogue_game.player.dodge, rogue_game.player.accuracy)
        assert after == pytest.approx(before)

    def test_charge_does_not_build_while_transformed(self, game):
        self._charged(game)
        game.transform()
        game.emit("player_hurt", amount=5)
        assert game.player.charge == 0

    def test_archmage_halves_spell_cost(self, mage_game):
        self._charged(mage_game)
        base = mage_game.spell_cost("firebolt")
        mage_game.transform()
        assert mage_game.spell_cost("firebolt") < base

    def test_transform_survives_a_save_round_trip(self, game):
        self._charged(game)
        game.transform()
        restored = Player.from_dict(game.player.to_dict())
        assert restored.transform_turns == game.player.transform_turns
        assert restored.charge == 0


class TestObjectiveDerivation:
    def test_objective_updates_when_standing_on_the_relic(self, game):
        game.player.location = "ancient_chamber"
        game.player.flags["current_objective"] = "stale text"
        game.refresh_objective()
        assert "Moon Relic" in game.player.flags["current_objective"]

    def test_hint_points_at_the_relic_in_the_chamber(self, game):
        game.player.location = "ancient_chamber"
        game.player.flags["quest_started"] = True
        game.player.flags["moon_key_found"] = True
        assert "take moon relic" in game.hint_text()

    def test_loading_refreshes_a_stale_objective(self, game):
        game.player.location = "ancient_chamber"
        data = game.to_dict()
        data["player"]["flags"]["current_objective"] = "Use the Moon Key ..."
        fresh = Game()
        fresh.load_from_dict(data)
        assert "Moon Relic" in fresh.player.flags["current_objective"]

    def test_taking_the_relic_moves_the_objective_on(self, game):
        game.player.location = "ancient_chamber"
        game.take("moon relic")
        game.refresh_objective()
        assert "fate" in game.player.flags["current_objective"]


class TestClassProgression:
    def test_every_class_has_a_road_ahead(self, game, rogue_game, mage_game):
        for g in (game, rogue_game, mage_game):
            assert g.class_progression(), "no unlocks for " + g.player.class_name

    def test_progression_marks_earned_rows(self, game):
        game.gain_xp(5000)
        rows = game.class_progression()
        assert any(earned for *_, earned in rows)

    def test_perks_grant_stats_once(self, game):
        game.player.level = 2
        first = game._apply_level_unlocks()
        defense = game.player.defense
        second = game._apply_level_unlocks()
        assert first and not second
        assert game.player.defense == defense


class TestSelling:
    def _at_shop(self, g):
        g.player.location = "merchant_shop"
        return g

    def test_sell_pays_gold_and_removes_item(self, game):
        self._at_shop(game)
        game.player.inventory = ["potion"]
        gold = game.player.gold
        out = game.sell("potion")
        assert "You sell" in out
        assert "potion" not in game.player.inventory
        assert game.player.gold > gold

    def test_sell_counts_toward_gold_collected(self, game):
        self._at_shop(game)
        game.player.inventory = ["potion"]
        before = game.player.gold_collected
        game.sell("potion")
        assert game.player.gold_collected > before

    def test_cannot_sell_quest_items(self, game):
        self._at_shop(game)
        game.player.inventory = ["moon_key"]
        assert "not yours to sell" in game.sell("moon key")
        assert "moon_key" in game.player.inventory

    def test_cannot_sell_equipped_gear(self, game):
        self._at_shop(game)
        game.player.inventory = ["iron_sword"]
        game.player.weapon = "iron_sword"
        assert "Unequip it first" in game.sell("iron sword")
        assert "iron_sword" in game.player.inventory

    def test_cannot_sell_without_a_shopkeeper(self, game):
        game.player.location = "forest_path"
        game.player.inventory = ["potion"]
        assert "nobody here" in game.sell("potion")
        assert "potion" in game.player.inventory

    def test_cannot_sell_what_you_do_not_carry(self, game):
        self._at_shop(game)
        game.player.inventory = []
        assert "not carrying" in game.sell("potion")

    def test_sellable_inventory_hides_quest_and_worn(self, game):
        self._at_shop(game)
        game.player.inventory = ["potion", "moon_key", "iron_sword"]
        game.player.weapon = "iron_sword"
        ids = [row[0] for row in game.sellable_inventory()]
        assert ids == ["potion"]

    def test_sell_value_prefers_explicit_value_field(self, game):
        game.items["witchbloom"]["value"] = 14
        assert game.sell_value("witchbloom") == 14

    def test_sell_value_falls_back_to_half_price(self, game):
        price = game.items["potion"]["price"]
        game.items["potion"].pop("value", None)
        assert game.sell_value("potion") == max(1, int(price * game.SELL_RATE))

    def test_sell_command_parses(self):
        assert parse_command("sell potion")[0] == "sell"

    def test_sell_is_refused_after_the_game_ends(self, game):
        self._at_shop(game)
        game.player.inventory = ["potion"]
        game.finished = True
        assert "journey is over" in game.sell("potion")


class TestMoonBladeChain:
    def test_moon_blade_is_obtainable(self, game):
        """It was defined in items.json and referenced nowhere else."""
        game.player.location = "moonwell"
        game.player.inventory.append("frost_essence")
        game.choose_dialogue("forge_blade")
        assert "moon_blade" in game.player.inventory

    def test_forging_consumes_the_essence(self, game):
        game.player.location = "moonwell"
        game.player.inventory.append("frost_essence")
        game.choose_dialogue("forge_blade")
        assert "frost_essence" not in game.player.inventory

    def test_hermit_refuses_without_the_essence(self, game):
        game.player.location = "moonwell"
        out = game.choose_dialogue("forge_blade")
        assert "moon_blade" not in game.player.inventory
        assert "frostfall" in out.lower()

    def test_well_gives_only_once(self, game):
        game.player.location = "moonwell"
        game.player.inventory.append("frost_essence")
        game.choose_dialogue("forge_blade")
        game.player.inventory.append("frost_essence")
        out = game.choose_dialogue("forge_blade")
        assert "gives once" in out
        assert game.player.inventory.count("moon_blade") == 1

    def test_frost_warden_always_drops_the_essence(self, game):
        assert game.monsters["frost_warden"]["guaranteed_drop"] == "frost_essence"

    def test_forging_unlocks_its_achievement(self, game):
        game.player.location = "moonwell"
        game.player.inventory.append("frost_essence")
        game.choose_dialogue("forge_blade")
        assert game.achievements.get("moonforged")


class TestFinaleBalance:
    def test_finale_boss_outranks_every_optional_boss(self, game):
        """The ending must be the climax, not the softest fight in the game."""
        finale = game.monsters["moon_guardian"]
        for other in ("drowned_king", "frost_warden", "cave_troll", "goblin_chief"):
            assert finale["hp"] > game.monsters[other]["hp"], other
            assert finale["attack"] >= game.monsters[other]["attack"], other

    def test_finale_room_has_adds(self, game):
        ids = game.base_rooms["ancient_chamber"]["enemy_ids"]
        assert ids.count("moon_guardian") == 1
        assert len(ids) > 1

    def test_full_clear_reaches_the_last_unlock_level(self, game):
        """Every level_unlock must be reachable from the game's XP budget."""
        fixed = sum(
            sum(game.monsters.get(e, {}).get("xp_reward", 0) for e in (r.get("enemy_ids") or []))
            for r in game.base_rooms.values())
        need = 0
        step = 25
        for _ in range(6):          # levels 1 -> 7
            need += step
            step = int(step * Game.XP_CURVE)
        assert fixed >= need, f"only {fixed} xp exists but Lv7 needs {need}"

    def test_every_class_unlock_is_reachable(self, game, rogue_game, mage_game):
        fixed = sum(
            sum(game.monsters.get(e, {}).get("xp_reward", 0) for e in (r.get("enemy_ids") or []))
            for r in game.base_rooms.values())
        for g in (game, rogue_game, mage_game):
            top = max(lvl for lvl, *_ in g.class_progression())
            need, step = 0, 25
            for _ in range(top - 1):
                need += step
                step = int(step * Game.XP_CURVE)
            assert fixed >= need, f"{g.player.class_name} gates Lv{top} at {need} xp, only {fixed} exists"

    def test_champion_is_not_an_endless_grind(self, game):
        need, step = 0, 25
        for _ in range(9):
            need += step
            step = int(step * Game.XP_CURVE)
        assert need < 700, f"Lv10 needs {need} xp - that is a grind wall"


class TestContentIntegrity:
    def test_every_item_is_obtainable(self, game):
        """Nothing may be defined but unreachable (the Moon Blade bug)."""
        import json
        from pathlib import Path
        src = Path("engine/game.py").read_text(encoding="utf-8")
        placed = set()
        for r in game.base_rooms.values():
            placed.update(r.get("items", []))
        for m in game.base_monsters.values():
            placed.update(m.get("loot_table", []))
            if m.get("guaranteed_drop"):
                placed.add(m["guaranteed_drop"])
        for n in game.base_npcs.values():
            placed.update(n.get("shop") or [])
        for c in CLASS_DATA.values():
            placed.update(c.get("inventory", []))
        orphans = [k for k in game.base_items
                   if k not in placed and f'"{k}"' not in src]
        assert not orphans, f"unobtainable items: {orphans}"

    def test_every_room_is_reachable_from_the_start(self, game):
        from collections import deque
        seen, q = {"village_square"}, deque(["village_square"])
        while q:
            rid = q.popleft()
            room = game.base_rooms.get(rid, {})
            links = dict(room.get("exits", {}))
            links.update(room.get("hidden_exits", {}))
            for target in links.values():
                if target not in seen:
                    seen.add(target)
                    q.append(target)
        assert not set(game.base_rooms) - seen, f"unreachable: {set(game.base_rooms) - seen}"

    def test_every_exit_points_at_a_real_room(self, game):
        for rid, room in game.base_rooms.items():
            links = dict(room.get("exits", {}))
            links.update(room.get("hidden_exits", {}))
            for direction, target in links.items():
                assert target in game.base_rooms, f"{rid}:{direction} -> {target}"

    def test_every_enemy_id_exists(self, game):
        for rid, room in game.base_rooms.items():
            for eid in (room.get("enemy_ids") or []) + (room.get("random_monsters") or []):
                assert eid in game.base_monsters, f"{rid} references missing monster {eid}"

    def test_every_room_item_exists(self, game):
        for rid, room in game.base_rooms.items():
            for iid in room.get("items", []):
                assert iid in game.base_items, f"{rid} references missing item {iid}"

    def test_every_loot_entry_exists(self, game):
        for mid, mon in game.base_monsters.items():
            for iid in mon.get("loot_table", []):
                assert iid in game.base_items, f"{mid} drops missing item {iid}"

    def test_every_shop_item_exists(self, game):
        for nid, npc in game.base_npcs.items():
            for iid in (npc.get("shop") or []):
                assert iid in game.base_items, f"{nid} sells missing item {iid}"

    def test_every_dialogue_npc_exists(self, game):
        for npc_id in game.dialogues:
            assert npc_id in game.base_npcs, f"dialogue for unknown npc {npc_id}"

    def test_every_achievement_has_a_definition(self, game):
        from engine.saves import ACHIEVEMENT_DEFS
        import re
        src = Path_read("engine/game.py")
        for key in re.findall(r'_unlock_achievement\("([a-z_0-9]+)"\)', src):
            assert key in ACHIEVEMENT_DEFS, f"unlocked but undefined: {key}"

    def test_every_spell_in_content_has_ui_copy(self, game):
        """A spell with no plain-language card would render blank."""
        import ui as desktop_ui
        for spell in SPELLS:
            assert spell in desktop_ui.SPELL_UI or spell in desktop_ui.DungeonUI.SPELL_INFO, spell


def Path_read(p):
    from pathlib import Path
    return Path(p).read_text(encoding="utf-8")


class TestErrorsAreNotSwallowed:
    def test_command_errors_are_recorded_not_hidden(self, game, monkeypatch):
        """A silent except is what hid two shipped crashes."""
        def boom():
            raise RuntimeError("kaboom")
        monkeypatch.setattr(game, "look", boom)
        out = game.process_command("look")
        assert "went wrong" in out
        assert any("kaboom" in e for e in game.content_errors)

    def test_the_game_survives_a_command_error(self, game, monkeypatch):
        monkeypatch.setattr(game, "look", lambda: (_ for _ in ()).throw(RuntimeError("x")))
        game.process_command("look")
        assert game.player is not None
        assert game.process_command("stats")


class TestEveryEndingIsReachable:
    """The four fates plus Defeat, driven through the real dialogue/item paths."""

    def _with_relic(self, game):
        game.player.flags["quest_started"] = True
        game.player.location = "ancient_chamber"
        game.active_enemies = []
        game.take("moon relic")
        assert "moon_relic" in game.player.inventory
        return game

    def test_hero_ending(self, game):
        self._with_relic(game)
        game.player.location = "abandoned_shrine"
        game.choose_dialogue("relic")
        assert game.ending == "Hero Ending"
        assert game.finished

    def test_greed_ending(self, game):
        self._with_relic(game)
        game.player.location = "watchtower_ruins"
        gold = game.player.gold
        game.choose_dialogue("deal")
        assert game.ending == "Greed Ending"
        assert game.player.gold > gold

    def test_power_ending(self, game):
        self._with_relic(game)
        game.player.location = "ancient_chamber"
        game.use_item("moon relic")
        assert game.ending == "Power Ending"

    def test_cleanse_ending(self, game):
        self._with_relic(game)
        game.player.location = "moonwell"
        game.choose_dialogue("cleanse")
        assert game.ending == "Cleanse Ending"

    def test_defeat_ending(self, game):
        game.active_enemies = [build_monster("moon_guardian",
                                             game.monsters["moon_guardian"])]
        game.player.hp = 1
        for _ in range(60):
            if game.finished:
                break
            game.attack_enemy("1")
        assert game.ending == "Defeat"

    def test_each_ending_unlocks_its_achievement(self, game):
        self._with_relic(game)
        game.player.location = "abandoned_shrine"
        game.choose_dialogue("relic")
        assert game.achievements.get("hero_ending")

    def test_every_ending_has_flavour_on_both_uis(self):
        """A missing entry would render the card with a blank line."""
        import desktop_fx
        from mobile import fx as mobile_fx
        for ending in ("Defeat", "Hero Ending", "Greed Ending", "Power Ending",
                       "Cleanse Ending"):
            assert desktop_fx.ENDING_FLAVOR.get(ending), f"desktop: {ending}"
            assert mobile_fx.ENDING_FLAVOR.get(ending), f"mobile: {ending}"

    def test_run_stats_populates_the_ending_card(self, game):
        rows = game.run_stats()
        assert rows and all(len(r) == 2 for r in rows)


class TestLootIsNeverWorthless:
    """Regression: unpriced loot fell through to max(1, price*0.5) = 1g, so the
    Moon Blade -- a +6 attack rare -- sold for a single coin."""

    VALUABLE = ("moon_blade", "frost_brand", "guardian_amulet",
                "royal_scepter", "venom_blade", "witch_charm",
                "sanctified_band")

    def test_named_loot_sells_for_a_real_price(self, game):
        for item_id in self.VALUABLE:
            assert game.sell_value(item_id) >= 40, item_id

    def test_no_gear_bonus_item_sells_for_pocket_change(self, game):
        for item_id, item in game.items.items():
            if item.get("type") == "quest":
                continue
            has_bonus = any(item.get(k) for k in
                            ("attack_bonus", "defense_bonus", "hp_bonus",
                             "mana_bonus"))
            if has_bonus:
                assert game.sell_value(item_id) > 2, item_id

    def test_rarity_sets_a_floor_for_unpriced_drops(self, game):
        game.items["test_relic"] = {"name": "Test Relic", "type": "equipment",
                                    "rarity": "legendary", "price": 0}
        assert game.sell_value("test_relic") >= game.RARITY_FLOOR["legendary"]

    def test_explicit_value_beats_the_floor(self, game):
        game.items["test_junk"] = {"name": "Junk", "type": "consumable",
                                   "rarity": "rare", "price": 0, "value": 3}
        assert game.sell_value("test_junk") == 3

    def test_common_junk_stays_cheap(self, game):
        assert game.sell_value("goblin_ear") <= 5

    def test_selling_a_rare_actually_pays_out(self, game):
        game.player.location = "merchant_shop"
        game.player.inventory = ["frost_brand"]
        gold = game.player.gold
        game.sell("frost brand")
        assert game.player.gold - gold >= 40
