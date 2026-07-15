import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from engine.game import Game, CLASS_DATA, SPELLS


class MobileController:
    def __init__(self):
        self.game = Game()
        self.log_lines = []

    # Lines the mobile UI already renders as chrome (compass, objective chip,
    # stat bars, enemy cards) — echoing them in the story feed is pure noise.
    _CHROME_PREFIXES = ("exits:", "objective:", "hp:", "mana:", "enemies:",
                        "dialogue options:")

    def _add_log(self, text):
        import re
        if not text:
            return
        kept = []
        for line in text.split("\n"):
            low = line.strip().lower()
            if any(low.startswith(p) for p in self._CHROME_PREFIXES):
                continue
            if re.match(r"^\s*\d+\.\s", line):  # numbered dialogue choices
                continue
            kept.append(line.rstrip())
        # trim leading/trailing blanks and collapse runs of blanks
        block = []
        for line in kept:
            if line == "" and (not block or block[-1] == ""):
                continue
            block.append(line)
        while block and block[-1] == "":
            block.pop()
        if not block:
            return
        # drop the block entirely if it's identical to the previous one
        # (e.g. pressing Look twice in the same room)
        if self.log_lines and self.log_lines[-len(block):] == block:
            return
        if self.log_lines:
            self.log_lines.append("")  # paragraph gap between action blocks
        self.log_lines.extend(block)
        if len(self.log_lines) > 200:
            self.log_lines = self.log_lines[-150:]

    def get_log(self):
        return list(self.log_lines)

    def clear_log(self):
        self.log_lines.clear()

    def drain_events(self):
        """Return and clear queued engine events (damage, crit, level_up,
        loot, telegraph, sfx cues...). Screens call this after an action to
        drive Toasts, sound effects and flashes. See engine/events.py."""
        return self.game.drain_events()

    def has_player(self):
        return self.game.player is not None

    def is_finished(self):
        return self.game.finished

    def get_ending(self):
        return self.game.ending

    def new_game(self, name, class_name, difficulty="normal"):
        self.log_lines.clear()
        self.game.new_game(name, class_name, difficulty)
        look_text = self.game.look()
        self._add_log("Your quest begins.")
        self._add_log(look_text)
        return look_text

    def get_class_data(self):
        return CLASS_DATA

    def get_spells_data(self):
        return SPELLS

    def save_game(self, slot="save1"):
        result = self.game.save(slot)
        self._add_log(result)
        return result

    def load_game(self, slot="save1"):
        try:
            result = self.game.load(slot)
            self._add_log(result)
            return result
        except (FileNotFoundError, ValueError, IOError) as e:
            msg = str(e)
            self._add_log(msg)
            return msg

    def delete_save(self, slot):
        return self.game.delete_slot(slot)

    def get_saves(self):
        return self.game.get_saves()

    def get_player_summary(self):
        p = self.game.player
        if not p:
            return {}
        return {
            "name": p.name,
            "class_name": p.class_name,
            "level": p.level,
            "hp": p.hp,
            "max_hp": p.max_hp,
            "mana": p.mana,
            "max_mana": p.max_mana,
            "attack": p.attack,
            "defense": p.defense,
            "gold": p.gold,
            "xp": p.xp,
            "next_xp": p.next_xp,
            "difficulty": p.difficulty,
            "status_effects": dict(p.status_effects),
            "crit_chance": p.crit_chance,
            "crit_mult": p.crit_mult,
            "accuracy": p.accuracy,
            "dodge": p.dodge,
            "charge": p.charge,
            "charge_max": self.game.CHARGE_MAX,
            "charge_pct": int(self.game.charge_ratio() * 100),
            "transformed": self.game.is_transformed(),
            "transform_turns": p.transform_turns,
            "ability_cooldown": p.ability_cooldown,
            "rest_charges": p.rest_charges,
            "max_rest_charges": self.game.MAX_REST_CHARGES,
            "enemies_defeated": p.enemies_defeated,
            "gold_collected": p.gold_collected,
            "actions_taken": p.actions_taken,
            "rooms_visited": len(p.rooms_visited),
            "perks": list(p.flags.get("perks", [])),
        }

    def get_transform_info(self):
        """The class's transformation, plus live charge state for the UI."""
        if not self.game.player:
            return None
        info = self.game.transform_info()
        if not info:
            return None
        data = dict(info)
        data["ready"] = self.game.transform_ready()
        data["active"] = self.game.is_transformed()
        data["turns_left"] = self.game.player.transform_turns
        data["duration"] = self.game.TRANSFORM_DURATION
        data["pct"] = int(self.game.charge_ratio() * 100)
        return data

    def transform(self):
        result = self.game.transform()
        self._add_log(result)
        return result

    def get_ability_info(self):
        if not self.game.player:
            return {}
        key = self.game.player.class_name.lower()
        data = CLASS_DATA.get(key, {})
        return {
            "name": data.get("ability", "Ability"),
            "desc": data.get("ability_desc", ""),
            "cooldown": self.game.player.ability_cooldown,
            "every": self.game.ABILITY_COOLDOWN.get(key, 3),
            "ready": self.game.ability_ready(),
        }

    def get_class_progression(self):
        return self.game.class_progression()

    def get_current_room_summary(self):
        if not self.game.player:
            return {}
        room = self.game.get_room()
        return {
            "id": self.game.player.location,
            "name": room.get("name", "Unknown"),
            "description": room.get("description", ""),
            "items": [{"id": iid, "name": self.game.item_name(iid),
                       "rarity": self.game.items.get(iid, {}).get(
                           "rarity", self.game.items.get(iid, {}).get(
                               "type", "common"))}
                      for iid in room.get("items", [])],
            "npc_id": room.get("npc_id"),
            "npc_name": self.game.npcs.get(room.get("npc_id", ""), {}).get("name", ""),
            "has_enemies": bool(self.game.active_enemies),
        }

    def get_current_objective(self):
        # Ask the engine rather than reading the flag: it re-derives the
        # objective so a loaded save can't show a stale one.
        return self.game.get_current_objective()

    def get_available_exits(self):
        if not self.game.player:
            return {}
        return self.game.get_available_exits()

    def move(self, direction):
        result = self.game.move(direction)
        self._add_log(result)
        return result

    def look(self):
        result = self.game.look()
        self._add_log(result)
        return result

    def search(self):
        result = self.game.search_room()
        self._add_log(result)
        return result

    def take_item(self, item_id):
        result = self.game.take(item_id)
        self._add_log(result)
        return result

    def rest(self):
        result = self.game.rest()
        self._add_log(result)
        return result

    def get_inventory(self):
        if not self.game.player:
            return []
        counts = {}
        order = []
        for item_id in self.game.player.inventory:
            if item_id not in counts:
                order.append(item_id)
            counts[item_id] = counts.get(item_id, 0) + 1
        items = []
        for item_id in order:
            item_data = self.game.items.get(item_id, {})
            items.append({
                "id": item_id,
                "name": self.game.item_name(item_id),
                "type": item_data.get("type", "item"),
                "rarity": item_data.get("rarity", "common"),
                "count": counts[item_id],
                "description": item_data.get("description", ""),
            })
        return items

    def get_equipment(self):
        if not self.game.player:
            return {}
        p = self.game.player
        return {
            "weapon": {"id": p.weapon, "name": self.game.item_name(p.weapon) if p.weapon else "None"},
            "armor": {"id": p.armor, "name": self.game.item_name(p.armor) if p.armor else "None"},
            "accessory": {"id": p.accessory, "name": self.game.item_name(p.accessory) if p.accessory else "None"},
        }

    def use_item(self, item_id):
        result = self.game.use_item(item_id)
        self._add_log(result)
        return result

    def equip_item(self, item_id):
        result = self.game.equip_item(item_id)
        self._add_log(result)
        return result

    def drop_item(self, item_id):
        result = self.game.drop_item(item_id)
        self._add_log(result)
        return result

    def get_item_rarity(self, item_id):
        return self.game.items.get(item_id, {}).get("rarity", "common")

    def get_item_details(self, item_id):
        result = self.game.examine(item_id)
        return result

    def get_npcs(self):
        if not self.game.player:
            return []
        room = self.game.get_room()
        npc_id = room.get("npc_id")
        if not npc_id:
            return []
        npc = self.game.npcs.get(npc_id, {})
        return [{"id": npc_id, "name": npc.get("name", npc_id)}]

    def talk_to_npc(self, npc_id=None):
        result = self.game.talk(npc_id)
        self._add_log(result)
        return result

    def get_dialogue_options(self):
        options = self.game.dialogue_options()
        return [{"key": o["key"], "label": o["label"]} for o in options]

    def choose_dialogue(self, choice_key):
        result = self.game.choose_dialogue(choice_key)
        self._add_log(result)
        return result

    def get_shop_items(self):
        items = []
        for item_id in self.game.shop_items():
            item_data = self.game.items.get(item_id, {})
            items.append({
                "id": item_id,
                "name": self.game.item_name(item_id),
                "price": self.game.price_for(item_id),
                "rarity": item_data.get("rarity", "common"),
                "description": item_data.get("description", ""),
                "type": item_data.get("type", "item"),
                "stats": self.item_stat_line(item_id),
            })
        return items

    def has_shop(self):
        return self.game.current_shopkeeper()[1] is not None

    def get_shop_name(self):
        _, npc = self.game.current_shopkeeper()
        return npc.get("name", "Shop") if npc else ""

    def get_discount(self):
        return self.game.pending_shop_discount

    def item_stat_line(self, item_id):
        """Compact '+5 ATK · +3 Mana' summary — matches the desktop cards."""
        item = self.game.items.get(item_id, {})
        parts = []
        for key, label in (("attack_bonus", "ATK"), ("defense_bonus", "DEF"),
                           ("hp_bonus", "HP"), ("mana_bonus", "Mana")):
            if item.get(key):
                parts.append(f"+{item[key]} {label}")
        if item.get("crit_bonus"):
            parts.append(f"+{int(item['crit_bonus'] * 100)}% crit")
        if item.get("dodge_bonus"):
            parts.append(f"+{int(item['dodge_bonus'] * 100)}% dodge")
        if item.get("heal"):
            parts.append(f"heals {item['heal']}")
        if item.get("mana_restore"):
            parts.append(f"+{item['mana_restore']} mana")
        return "  ·  ".join(parts)

    def get_sellable_items(self):
        """Carried items a keeper would buy, with what they pay."""
        rows = []
        for item_id, name, value, count in self.game.sellable_inventory():
            data = self.game.items.get(item_id, {})
            rows.append({
                "id": item_id,
                "name": name,
                "value": value,
                "count": count,
                "rarity": data.get("rarity", "common"),
                "description": data.get("description", ""),
                "type": data.get("type", "item"),
                "stats": self.item_stat_line(item_id),
            })
        return rows

    def sell_item(self, item_id):
        result = self.game.sell(item_id)
        self._add_log(result)
        return result

    def buy_item(self, item_id):
        result = self.game.buy(item_id)
        self._add_log(result)
        return result

    def get_enemies(self):
        enemies = []
        for i, e in enumerate(self.game.active_enemies):
            enemies.append({
                "index": i,
                "id": e.monster_id,
                "name": e.name,
                "hp": e.hp,
                "max_hp": e.max_hp,
                "attack": e.attack,
                "intent": e.intent,
                "skill_name": e.skill_name,
                "status_effects": dict(e.status_effects),
                "ai_tag": e.ai_tag,
                "wind_up": e.wind_up,
                "enraged": e.enraged,
            })
        return enemies

    def in_combat(self):
        return bool(self.game.active_enemies)

    def attack_enemy(self, target=None):
        target_str = str(target + 1) if target is not None else None
        result = self.game.attack_enemy(target_str)
        self._add_log(result)
        return result

    def defend(self):
        result = self.game.defend()
        self._add_log(result)
        return result

    def use_ability(self, target=None):
        target_str = str(target + 1) if target is not None else None
        result = self.game.use_ability(target_str)
        self._add_log(result)
        return result

    def cast_spell(self, spell_id, target=None):
        target_str = str(target + 1) if target is not None else None
        result = self.game.cast_spell(spell_id, target_str)
        self._add_log(result)
        return result

    def run_from_combat(self):
        result = self.game.run_away()
        self._add_log(result)
        return result

    def get_player_spells(self):
        if not self.game.player:
            return []
        spells = []
        for s in self.game.player.spells:
            info = SPELLS.get(s, {"cost": 0, "desc": s})
            cost = self.game.spell_cost(s)
            rank = self.game.spell_rank(s)
            into, need = self.game.spell_rank_progress(s)
            spells.append({
                "id": s,
                "name": self.game.spell_name(s),
                "cost": cost,
                "description": info["desc"],
                "can_cast": self.game.player.mana >= cost,
                "rank": rank,
                "rank_numeral": self.game.RANK_NUMERAL[rank],
                "rank_into": into,
                "rank_need": need,
                "bonus": self.game.spell_bonus(s),
            })
        return spells

    def get_journal(self):
        if not self.game.player:
            return {"quests": [], "notes": [], "objective": "", "endings": []}
        quests = []
        for quest_id, quest in self.game.quests.items():
            if self.game.ending:
                status = f"Completed: {self.game.ending}"
            elif quest_id == "moon_relic" and self.game.player.flags.get("relic_found"):
                status = "Relic recovered"
            elif self.game.player.flags.get("quest_started"):
                status = "Active"
            else:
                status = "Not started"
            quests.append({"id": quest_id, "title": quest["title"], "objective": quest["objective"], "status": status})
        notes = self.game.player.flags.get("journal_discovered", [])
        endings = self.game.quests.get("moon_relic", {}).get("endings", [])
        objective = self.game.player.flags.get("current_objective", "")
        return {"quests": quests, "notes": notes, "objective": objective, "endings": endings}

    def get_hint(self):
        if not self.game.player:
            return ""
        return self.game.hint_text()

    def get_achievements(self):
        from engine.saves import ACHIEVEMENT_DEFS
        result = []
        for key, desc in ACHIEVEMENT_DEFS.items():
            result.append({"key": key, "description": desc, "unlocked": self.game.achievements.get(key, False)})
        return result

    def get_run_stats(self):
        return self.game.run_stats()

    def get_run_summary(self):
        if not self.game.player:
            return ""
        return self.game.run_summary()
