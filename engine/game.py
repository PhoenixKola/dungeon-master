import copy
import json
import random
from pathlib import Path

from engine.combat import (
    DIFFICULTY_MULTIPLIERS,
    apply_status_damage,
    build_monster,
    check_enrage,
    decide_enemy_action,
    enemy_uses_skill,
    generate_intent,
    resolve_attack,
    roll_damage,
    roll_gold,
    roll_loot,
    tick_status_effects,
)
from engine.commands import parse_command
from engine import events as ev
from engine.events import EventEmitter
from engine.models import MonsterState, Player
from engine.saves import (
    ACHIEVEMENT_DEFS,
    delete_save,
    list_saves,
    load_achievements,
    load_game,
    save_achievements,
    save_game,
)


ROOT_DIR = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT_DIR / "content"

# Embedded defaults act as a safety net if the JSON files are missing/corrupt.
_DEFAULT_CLASS_DATA = {
    "warrior": {
        "hp": 40, "attack": 7, "gold": 12, "mana": 0, "defense": 2,
        "crit_chance": 0.05, "crit_mult": 1.5, "dodge": 0.0, "accuracy": 0.90,
        "spells": [], "inventory": ["potion", "leather_armor"],
        "ability": "Shield Wall",
        "ability_desc": "Raise your shield, gaining Shielded for 3 turns (reduced damage).",
        "description": "A tough frontline fighter with high HP and defense.",
        "level_unlocks": {},
    },
    "rogue": {
        "hp": 32, "attack": 8, "gold": 15, "mana": 0, "defense": 0,
        "crit_chance": 0.20, "crit_mult": 1.75, "dodge": 0.10, "accuracy": 0.95,
        "spells": [], "inventory": ["potion", "lucky_charm"],
        "ability": "Backstab",
        "ability_desc": "Strike for massive damage with a greatly increased crit chance.",
        "description": "A fast striker with high crit, dodge and better loot chance.",
        "level_unlocks": {},
    },
    "mage": {
        "hp": 28, "attack": 5, "gold": 10, "mana": 20, "defense": 0,
        "crit_chance": 0.05, "crit_mult": 1.5, "dodge": 0.05, "accuracy": 0.90,
        "spells": ["firebolt", "heal"], "inventory": ["potion", "moon_ring"],
        "ability": "Arcane Focus",
        "ability_desc": "Gain Focused for 3 turns (increased spell damage).",
        "description": "A spellcaster with powerful magic but fragile body.",
        "level_unlocks": {},
    },
}

_DEFAULT_SPELLS = {
    "firebolt": {"cost": 4, "element": "fire", "desc": "Firebolt (4 mana): single-target fire damage"},
    "heal": {"cost": 5, "element": "holy", "desc": "Heal (5 mana): restore HP"},
    "chain_lightning": {"cost": 8, "element": "lightning", "desc": "Chain Lightning (8 mana): hit all enemies"},
    "ignite": {"cost": 3, "element": "fire", "desc": "Ignite (3 mana): burn an enemy for damage over time"},
    "frost_shard": {"cost": 5, "element": "frost", "desc": "Frost Shard (5 mana): damage and chill a foe, weakening its attacks"},
    "life_drain": {"cost": 6, "element": "shadow", "desc": "Life Drain (6 mana): damage a foe and heal yourself for part of it"},
    "arcane_barrier": {"cost": 4, "element": "arcane", "desc": "Arcane Barrier (4 mana): shield yourself for 3 turns and gain regeneration"},
}


def _load_content_json(filename, fallback):
    path = CONTENT_DIR / filename
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return fallback


# Data-driven class/spell tables (module-level: imported by the mobile UI).
CLASS_DATA = _load_content_json("classes.json", _DEFAULT_CLASS_DATA)
SPELLS = _load_content_json("spells.json", _DEFAULT_SPELLS)


class Game(EventEmitter):
    # How steeply the XP-to-next-level climbs. Tuned against the actual content
    # budget (see gain_xp), not picked for feel -- at 1.45 the last unlocks were
    # mathematically unreachable.
    XP_CURVE = 1.25

    def __init__(self):
        self._init_events()
        self.content_errors = []
        self.base_rooms = self._load_json("rooms.json")
        self.base_items = self._load_json("items.json")
        self.base_npcs = self._load_json("npcs.json")
        self.base_monsters = self._load_json("monsters.json")
        self.base_quests = self._load_json("quests.json")
        self.base_dialogues = self._load_json("dialogues.json")
        self.rooms = {}
        self.items = {}
        self.npcs = {}
        self.monsters = {}
        self.quests = {}
        self.dialogues = {}
        self.player = None
        self.active_enemies = []
        self.active_enemy_source = None
        self.finished = False
        self.ending = None
        self.pending_shop_discount = 0
        self.seed = None
        self.achievements = load_achievements()
        self._validate_content()
        self.reset_world()

    def _load_json(self, filename):
        path = CONTENT_DIR / filename
        try:
            with path.open("r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            self.content_errors.append(f"Missing content file: {filename}")
            return {}
        except json.JSONDecodeError as e:
            self.content_errors.append(f"Malformed JSON in {filename}: {e}")
            return {}
        except OSError as e:
            self.content_errors.append(f"Cannot read {filename}: {e}")
            return {}

    def _validate_content(self):
        for room_id, room in self.base_rooms.items():
            for direction, target in room.get("exits", {}).items():
                if target not in self.base_rooms:
                    self.content_errors.append(f"Room '{room_id}' exit '{direction}' points to non-existent room '{target}'")
            for direction, target in room.get("hidden_exits", {}).items():
                if target not in self.base_rooms:
                    self.content_errors.append(f"Room '{room_id}' hidden exit '{direction}' points to non-existent room '{target}'")
            for item_id in room.get("items", []):
                if item_id not in self.base_items:
                    self.content_errors.append(f"Room '{room_id}' has non-existent item '{item_id}'")
            for enemy_id in room.get("enemy_ids", []):
                if enemy_id not in self.base_monsters:
                    self.content_errors.append(f"Room '{room_id}' has non-existent enemy '{enemy_id}'")
            npc_id = room.get("npc_id")
            if npc_id and npc_id not in self.base_npcs:
                self.content_errors.append(f"Room '{room_id}' has non-existent NPC '{npc_id}'")

    def reset_world(self):
        self.rooms = copy.deepcopy(self.base_rooms)
        self.items = copy.deepcopy(self.base_items)
        self.npcs = copy.deepcopy(self.base_npcs)
        self.monsters = copy.deepcopy(self.base_monsters)
        self.quests = copy.deepcopy(self.base_quests)
        self.dialogues = copy.deepcopy(self.base_dialogues)
        self.active_enemies = []
        self.active_enemy_source = None
        self.finished = False
        self.ending = None
        self.pending_shop_discount = 0

    def new_game(self, name, class_name, difficulty="normal"):
        chosen = CLASS_DATA[class_name]
        self.reset_world()
        self.seed = random.randint(1, 999999)
        random.seed(self.seed)
        self.player = Player(
            name=name,
            class_name=class_name.title(),
            hp=chosen["hp"],
            max_hp=chosen["hp"],
            attack=chosen["attack"],
            gold=chosen["gold"],
            mana=chosen["mana"],
            max_mana=chosen["mana"],
            level=1,
            xp=0,
            next_xp=25,
            inventory=chosen["inventory"][:],
            location="village_square",
            flags={
                "quest_started": False,
                "relic_found": False,
                "moon_key_found": False,
                "revealed_exits": {},
                "bridge_shortcut_open": False,
                "merchant_discount_seen": False,
                "ending": None,
                "journal_discovered": [],
                "blessing_active": 0,
                "current_objective": "Speak with Elder Rowan in the Village Square to begin your quest.",
            },
            spells=chosen["spells"][:],
            accessory="lucky_charm" if class_name == "rogue" else "moon_ring" if class_name == "mage" else None,
            armor="leather_armor" if class_name == "warrior" else None,
            defense=chosen["defense"],
            crit_chance=chosen.get("crit_chance", 0.05),
            crit_mult=chosen.get("crit_mult", 1.5),
            dodge=chosen.get("dodge", 0.0),
            accuracy=chosen.get("accuracy", 0.90),
            difficulty=difficulty,
            rooms_visited=["village_square"],
        )
        if self.player.armor:
            self.apply_equip_bonus(self.player.armor)
        if self.player.accessory:
            self.apply_equip_bonus(self.player.accessory)

    def to_dict(self):
        return {
            "player": self.player.to_dict() if self.player else None,
            "rooms": self.rooms,
            "active_enemies": [enemy.to_dict() for enemy in self.active_enemies],
            "active_enemy_source": self.active_enemy_source,
            "finished": self.finished,
            "ending": self.ending,
            "pending_shop_discount": self.pending_shop_discount,
            "seed": self.seed,
        }

    def load_from_dict(self, data):
        self.reset_world()
        self.player = Player.from_dict(data["player"])
        self.rooms = data.get("rooms", self.rooms)
        self.active_enemies = [MonsterState.from_dict(x) for x in data.get("active_enemies", [])]
        self.active_enemy_source = data.get("active_enemy_source")
        self.finished = data.get("finished", False)
        self.ending = data.get("ending")
        self.pending_shop_discount = data.get("pending_shop_discount", 0)
        self.seed = data.get("seed")
        if self.player.flags.get("ending"):
            self.ending = self.player.flags["ending"]
            self.finished = True
        self.refresh_objective()

    def save(self, slot="save1"):
        try:
            save_game(self.to_dict(), slot)
            return f"Game saved to slot '{slot}'."
        except IOError as e:
            return str(e)

    def load(self, slot="save1"):
        data = load_game(slot)
        self.load_from_dict(data)
        return f"Loaded slot '{slot}'.\n\n{self.look()}"

    def get_saves(self):
        return list_saves()

    def delete_slot(self, slot):
        return delete_save(slot)

    def get_room(self):
        return self.rooms.get(self.player.location, self.rooms.get("village_square", {}))

    def get_enemy_names(self):
        return [f"{idx + 1}. {enemy.name} ({enemy.hp}/{enemy.max_hp} HP)" for idx, enemy in enumerate(self.active_enemies)]

    def get_enemy(self, raw_target=None):
        if not self.active_enemies:
            return None, "There are no enemies to target."
        if raw_target is None or raw_target.strip() == "":
            return self.active_enemies[0], None
        target = raw_target.strip().lower()
        if target.isdigit():
            idx = int(target) - 1
            if 0 <= idx < len(self.active_enemies):
                return self.active_enemies[idx], None
        for enemy in self.active_enemies:
            if target in {enemy.monster_id, enemy.name.lower()}:
                return enemy, None
        return None, "That target is not in this fight."

    def item_name(self, item_id):
        item = self.items.get(item_id)
        return item["name"] if item else item_id.replace("_", " ").title()

    def item_rarity(self, item_id):
        item = self.items.get(item_id, {})
        return item.get("rarity", "common")

    def find_item_id(self, raw_name):
        raw_name = raw_name.strip().lower()
        for item_id, item in self.items.items():
            if raw_name == item_id or raw_name == item["name"].lower():
                return item_id
        for item_id, item in self.items.items():
            if raw_name in item["name"].lower() or raw_name in item_id:
                return item_id
        return None

    def room_item_match(self, raw_name):
        room = self.get_room()
        wanted = self.find_item_id(raw_name)
        if wanted and wanted in room.get("items", []):
            return wanted
        for item_id in room.get("items", []):
            if raw_name == item_id or raw_name == self.item_name(item_id).lower():
                return item_id
        return None

    def inventory_item_match(self, raw_name):
        wanted = self.find_item_id(raw_name)
        if wanted and wanted in self.player.inventory:
            return wanted
        for item_id in self.player.inventory:
            if raw_name == item_id or raw_name == self.item_name(item_id).lower():
                return item_id
        return None

    def apply_equip_bonus(self, item_id):
        item = self.items.get(item_id, {})
        self.player.attack += item.get("attack_bonus", 0)
        self.player.max_hp += item.get("hp_bonus", 0)
        self.player.hp = min(self.player.max_hp, self.player.hp + item.get("hp_bonus", 0))
        self.player.max_mana += item.get("mana_bonus", 0)
        self.player.mana = min(self.player.max_mana, self.player.mana + item.get("mana_bonus", 0))
        self.player.defense += item.get("defense_bonus", 0)
        self.player.crit_chance += item.get("crit_bonus", 0)
        self.player.dodge += item.get("dodge_bonus", 0)

    def remove_equip_bonus(self, item_id):
        item = self.items.get(item_id, {})
        self.player.attack -= item.get("attack_bonus", 0)
        self.player.max_hp -= item.get("hp_bonus", 0)
        self.player.hp = min(self.player.hp, self.player.max_hp)
        self.player.max_mana -= item.get("mana_bonus", 0)
        self.player.mana = min(self.player.mana, self.player.max_mana)
        self.player.defense -= item.get("defense_bonus", 0)
        self.player.crit_chance -= item.get("crit_bonus", 0)
        self.player.dodge -= item.get("dodge_bonus", 0)

    def process_command(self, raw_input):
        if not raw_input or not raw_input.strip():
            return None
        action, arg1, arg2 = parse_command(raw_input)
        if not self.player and action not in ("load", "quit", "help"):
            return "Start a new game or load a save first."
        if self.player:
            self.player.actions_taken += 1
        handlers = {
            "move": lambda: self.move(arg1),
            "look": lambda: self.look(),
            "search": lambda: self.search_room(),
            "take": lambda: self.take(arg1),
            "use": lambda: self.use_item(arg1),
            "equip": lambda: self.equip_item(arg1),
            "examine": lambda: self.examine(arg1),
            "talk": lambda: self.talk(arg1),
            "choose": lambda: self.choose_dialogue(arg1),
            "attack": lambda: self.attack_enemy(arg1),
            "defend": lambda: self.defend(),
            "ability": lambda: self.use_ability(arg1),
            "transform": lambda: self.transform(),
            "cast": lambda: self.cast_spell(arg1, arg2),
            "spellbook": lambda: self.spellbook_text(),
            "run": lambda: self.run_away(),
            "buy": lambda: self.buy(arg1),
            "sell": lambda: self.sell(arg1),
            "shop": lambda: self.shop_text(),
            "inventory": lambda: self.inventory_text(),
            "stats": lambda: self.stats_text(),
            "journal": lambda: self.journal_text(),
            "options": lambda: self.options_text(),
            "help": lambda: self.help_text(),
            "hint": lambda: self.hint_text(),
            "rest": lambda: self.rest(),
            "slots": lambda: self.slots_text(),
            "save": lambda: self.save(arg1 or "save1"),
            "load": lambda: self._safe_load(arg1 or "save1"),
            "drop": lambda: self.drop_item(arg1),
            "quit": lambda: "__QUIT__",
            "unknown": lambda: "Unknown command. Type 'help' for available commands.",
        }
        handler = handlers.get(action, handlers["unknown"])
        try:
            return handler()
        except Exception:
            # Keep the player's session alive, but never lose the evidence: a
            # silent except here is what hid the boss-victory crash and the
            # half-built ending card. Log it loudly, and say so honestly.
            import traceback
            traceback.print_exc()
            self.content_errors.append(traceback.format_exc())
            return ("Something went wrong processing that command - the details "
                    "were written to the console. Your game is safe; try again "
                    "or save and reload.")

    def _safe_load(self, slot):
        try:
            return self.load(slot)
        except (FileNotFoundError, ValueError, IOError) as e:
            return str(e)

    def look(self):
        room = self.get_room()
        lines = [f"[ {room['name']} ]", room["description"]]
        if room.get("items"):
            item_text = ", ".join(self.item_name(item_id) for item_id in room["items"])
            lines.append(f"You see: {item_text}")
        if room.get("npc_id"):
            npc = self.npcs.get(room["npc_id"], {})
            lines.append(f"Someone is here: {npc.get('name', room['npc_id'])}")
        if self.active_enemies:
            lines.append("Enemies: " + "; ".join(self.get_enemy_names()))
            for enemy in self.active_enemies:
                if enemy.intent:
                    lines.append(f"  {enemy.intent}")
        exits = list(room.get("exits", {}).keys())
        revealed = self.player.flags.get("revealed_exits", {}).get(self.player.location, [])
        for d in revealed:
            if d not in exits:
                exits.append(d)
        lines.append(f"Exits: {', '.join(exits)}")
        obj = self.player.flags.get("current_objective")
        if obj:
            lines.append(f"\nObjective: {obj}")
        return "\n".join(lines)

    def journal_text(self):
        if not self.player:
            return "No game started."
        lines = ["=== Quest Journal ==="]
        for quest_id, quest in self.quests.items():
            if self.ending:
                status = f"Completed: {self.ending}"
            elif quest_id == "moon_relic" and self.player.flags.get("relic_found"):
                status = "Relic recovered - decide its fate"
            elif self.player.flags.get("quest_started"):
                status = "Active"
            else:
                status = "Not started"
            lines.append(f"\n{quest['title']} [{status}]")
            lines.append(f"  {quest['objective']}")
        discoveries = self.player.flags.get("journal_discovered", [])
        if discoveries:
            lines.append("\n--- Notes ---")
            for note in discoveries:
                lines.append(f"  - {note}")
        lines.append("\n--- Possible Endings ---")
        for ending in self.quests.get("moon_relic", {}).get("endings", []):
            lines.append(f"  - {ending}")
        return "\n".join(lines)

    def stats_text(self):
        gear = [
            f"Weapon: {self.item_name(self.player.weapon) if self.player.weapon else 'None'}",
            f"Armor: {self.item_name(self.player.armor) if self.player.armor else 'None'}",
            f"Accessory: {self.item_name(self.player.accessory) if self.player.accessory else 'None'}",
        ]
        mana_line = f"\nMana: {self.player.mana}/{self.player.max_mana}" if self.player.max_mana > 0 else ""
        defense_line = f"\nDefense: {self.player.defense}" if self.player.defense > 0 else ""
        status_line = ""
        if self.player.status_effects:
            effects = [f"{k}({v})" for k, v in self.player.status_effects.items()]
            status_line = f"\nStatus: {', '.join(effects)}"
        return (
            f"{self.player.name} the {self.player.class_name} ({self.player.difficulty.title()} mode)\n"
            f"Level: {self.player.level}  XP: {self.player.xp}/{self.player.next_xp}\n"
            f"HP: {self.player.hp}/{self.player.max_hp}{mana_line}\n"
            f"Attack: {self.player.attack}{defense_line}{status_line}\n"
            f"Gold: {self.player.gold}\n"
            f"Location: {self.get_room()['name']}\n" + "\n".join(gear)
        )

    def inventory_text(self):
        if not self.player.inventory:
            return "Your inventory is empty."
        counts = {}
        for item_id in self.player.inventory:
            counts[item_id] = counts.get(item_id, 0) + 1
        lines = ["=== Inventory ==="]
        for item_id, count in counts.items():
            name = self.item_name(item_id)
            rarity = self.item_rarity(item_id)
            rarity_tag = f" [{rarity.title()}]" if rarity != "common" else ""
            qty = f" x{count}" if count > 1 else ""
            lines.append(f"  {name}{qty}{rarity_tag}")
        return "\n".join(lines)

    # --- Spell mastery ---------------------------------------------------- #
    # Spells rank up by being cast, so a caster's toolkit grows through play
    # instead of through a shop menu. Rank is always derived from the cast
    # count -- never stored -- so a save can't desync rank from progress.

    RANK_THRESHOLDS = (6, 16)          # casts needed for rank II, then III
    MAX_RANK = 3
    RANK_NUMERAL = {1: "I", 2: "II", 3: "III"}
    RANK_PERK = {
        2: "+2 power",
        3: "+4 power, costs 1 less mana",
    }

    def spell_rank(self, spell):
        casts = self.player.spell_casts.get(spell, 0)
        rank = 1
        for need in self.RANK_THRESHOLDS:
            if casts >= need:
                rank += 1
        return rank

    def spell_rank_progress(self, spell):
        """(casts_into_rank, casts_needed) -> (0, 0) once mastered."""
        casts = self.player.spell_casts.get(spell, 0)
        rank = self.spell_rank(spell)
        if rank >= self.MAX_RANK:
            return 0, 0
        floor = self.RANK_THRESHOLDS[rank - 2] if rank > 1 else 0
        need = self.RANK_THRESHOLDS[rank - 1]
        return casts - floor, need - floor

    def spell_bonus(self, spell):
        """Extra power a spell gets from its rank, plus any Archmage surge."""
        bonus = {1: 0, 2: 2, 3: 4}[self.spell_rank(spell)]
        if self.is_transformed() and self.player.class_name.lower() == "mage":
            bonus += 4
        return bonus

    def spell_cost(self, spell):
        base = SPELLS.get(spell, {}).get("cost", 0)
        # Rank III shaves a point off, but never below 1.
        if self.spell_rank(spell) >= self.MAX_RANK:
            base = max(1, base - 1)
        if self.is_transformed() and self.player.class_name.lower() == "mage":
            base = max(1, base // 2)
        return base

    def _record_cast(self, spell):
        """Count the cast and announce a rank-up if this one earned it."""
        before = self.spell_rank(spell)
        self.player.spell_casts[spell] = self.player.spell_casts.get(spell, 0) + 1
        after = self.spell_rank(spell)
        if after == before:
            return None
        name = self.spell_name(spell)
        perk = self.RANK_PERK[after]
        self.emit(ev.SPELL_RANK, spell=spell, name=name, rank=after, perk=perk)
        self.emit(ev.SFX, name="level_up")
        return (f"** {name} reaches Rank {self.RANK_NUMERAL[after]}! "
                f"({perk}) **")

    def spell_name(self, spell):
        info = SPELLS.get(spell, {})
        if info.get("name"):
            return info["name"]
        return spell.replace("_", " ").title()

    def spellbook_text(self):
        if not self.player.spells:
            return "You do not know any spells."
        lines = ["=== Spellbook ==="]
        for s in self.player.spells:
            info = SPELLS.get(s, {"desc": s, "cost": 0})
            cost = self.spell_cost(s)
            rank = self.RANK_NUMERAL[self.spell_rank(s)]
            can_cast = "  [Ready]" if self.player.mana >= cost else "  [Not enough mana]"
            into, need = self.spell_rank_progress(s)
            track = f"  ({into}/{need} to next rank)" if need else "  (mastered)"
            lines.append(f"  {info['desc']}  Rank {rank}{track}{can_cast}")
        return "\n".join(lines)

    def current_shopkeeper(self):
        npc_id = self.get_room().get("npc_id")
        if not npc_id:
            return None, None
        npc = self.npcs.get(npc_id, {})
        if npc.get("shop"):
            return npc_id, npc
        return None, None

    def shop_items(self):
        _, npc = self.current_shopkeeper()
        return npc.get("shop", []) if npc else []

    def price_for(self, item_id):
        price = self.items.get(item_id, {}).get("price", 0)
        if self.pending_shop_discount:
            return max(1, int(round(price * (100 - self.pending_shop_discount) / 100)))
        return price

    def shop_text(self):
        npc_id, npc = self.current_shopkeeper()
        if not npc:
            return "There is no shop here."
        lines = [f"=== {npc['name']}'s Shop ===", f"Your gold: {self.player.gold}", ""]
        if self.pending_shop_discount:
            lines.append(f"Discount active: {self.pending_shop_discount}% off!")
            lines.append("")
        for item_id in self.shop_items():
            item = self.items.get(item_id)
            if not item:
                continue
            rarity = item.get("rarity", "common")
            rarity_tag = f" [{rarity.title()}]" if rarity != "common" else ""
            lines.append(f"  {item['name']}{rarity_tag} - {self.price_for(item_id)}g")
            lines.append(f"    {item.get('description', '')}")
        sellable = self.sellable_inventory()
        if sellable:
            lines.append("")
            lines.append(f"--- {npc['name']} will buy ---")
            for _iid, name, value, count in sellable:
                tag = f" x{count}" if count > 1 else ""
                lines.append(f"  {name}{tag} - {value}g each")
        lines.append("\nUse: buy ITEM  |  sell ITEM")
        return "\n".join(lines)

    def help_text(self):
        return (
            "=== Commands ===\n"
            "Movement: north/south/east/west (or n/s/e/w), go [direction]\n"
            "Actions: look, search, take [item], use [item], equip [item]\n"
            "         examine [target], drop [item]\n"
            "Social: talk [npc], choose [option], shop, buy [item], sell [item]\n"
            "Combat: attack [target], defend, ability [target], transform\n"
            "        cast [spell] [target], run\n"
            "        use [throwing knife/fire bomb/venom vial/smoke bomb] in a fight\n"
            "Spells: firebolt, heal, chain_lightning, ignite, frost_shard,\n"
            "        life_drain, arcane_barrier (learn more from the priest & hermit)\n"
            "Info: inventory, stats, journal, hint, help\n"
            "System: save [slot], load [slot], slots, rest, quit\n"
            "\nShortcuts: 1/2/3 for dialogue choices, double-click items"
        )

    def hint_text(self):
        flags = self.player.flags
        if self.finished:
            return "Your adventure is complete. Start a new game or load a save."
        if not flags.get("quest_started"):
            return "Hint: Talk to Elder Rowan and ask about the relic to begin your quest."
        if not flags.get("moon_key_found"):
            return "Hint: The Moon Key is held by the Goblin Chief deep in the caves. Head north from the village."
        if not flags.get("relic_found"):
            if "moon_relic" in self.get_room().get("items", []):
                return ("Hint: The Moon Relic is right here on the pedestal - "
                        "type 'take moon relic' (or click it under In This Area) to claim it.")
            return "Hint: Use the Moon Key at the Ancient Gate to reach the Moon Relic."
        return "Hint: You have the Moon Relic. Return it to the priest, sell it to Vex, or use it in the Ancient Chamber."

    def dialogue_options(self):
        npc_id = self.get_room().get("npc_id")
        return self.dialogues.get(npc_id, []) if npc_id else []

    def options_text(self):
        options = self.dialogue_options()
        if not options:
            return "There are no dialogue choices here."
        return "Dialogue options:\n" + "\n".join(f"  {i}. {opt['label']}" for i, opt in enumerate(options, 1))

    def examine(self, raw_name):
        if not raw_name:
            return "Examine what? Try: examine [item/npc/enemy]"
        raw_name = raw_name.strip().lower()
        item_id = self.find_item_id(raw_name)
        if item_id:
            item = self.items[item_id]
            rarity = item.get("rarity", "common")
            lines = [f"{item['name']} [{rarity.title()}]", item.get("description", "No description.")]
            if item["type"] == "consumable":
                if item.get("heal"):
                    lines.append(f"  Restores {item['heal']} HP")
                if item.get("mana_restore"):
                    lines.append(f"  Restores {item['mana_restore']} mana")
            if item["type"] == "equipment":
                if item.get("attack_bonus"):
                    lines.append(f"  +{item['attack_bonus']} Attack")
                if item.get("hp_bonus"):
                    lines.append(f"  +{item['hp_bonus']} Max HP")
                if item.get("mana_bonus"):
                    lines.append(f"  +{item['mana_bonus']} Max Mana")
                if item.get("defense_bonus"):
                    lines.append(f"  +{item['defense_bonus']} Defense")
                lines.append(f"  Slot: {item.get('slot', 'unknown')}")
                current = getattr(self.player, item.get("slot", ""), None)
                if current and current != item_id:
                    cur_item = self.items.get(current, {})
                    lines.append(f"  Currently equipped: {cur_item.get('name', 'None')}")
            if item.get("price", 0) > 0:
                lines.append(f"  Value: {item['price']}g")
            return "\n".join(lines)
        npc_id = self.get_room().get("npc_id")
        if npc_id:
            npc = self.npcs.get(npc_id, {})
            if raw_name in {npc_id, npc.get("name", "").lower()}:
                return f"{npc['name']}\n{npc['dialogue']}"
        for enemy in self.active_enemies:
            if raw_name in {enemy.monster_id, enemy.name.lower()}:
                lines = [f"{enemy.name}", f"  HP: {enemy.hp}/{enemy.max_hp}", f"  Attack: {enemy.attack}"]
                if enemy.skill_name:
                    lines.append(f"  Skill: {enemy.skill_name}")
                if enemy.intent:
                    lines.append(f"  Intent: {enemy.intent}")
                if enemy.status_effects:
                    effects = [f"{k}({v})" for k, v in enemy.status_effects.items()]
                    lines.append(f"  Status: {', '.join(effects)}")
                return "\n".join(lines)
        return "You do not see that here."

    def check_requirement(self, requirement):
        if requirement == "moon_key":
            return "moon_key" in self.player.inventory or self.player.flags.get("moon_key_found")
        if requirement == "bridge_shortcut":
            return self.player.flags.get("bridge_shortcut_open")
        return True

    def requirement_message(self, requirement):
        if requirement == "moon_key":
            return "A moon-etched lock bars the way. You need the Moon Key."
        if requirement == "bridge_shortcut":
            return "The shortcut mechanism has not been opened yet."
        return "Something blocks your way."

    def on_enter_room(self):
        if self.player.max_mana > 0 and self.player.mana < self.player.max_mana:
            self.player.mana = min(self.player.max_mana, self.player.mana + 1)
        if self.player.flags.get("blessing_active", 0) > 0:
            self.player.flags["blessing_active"] -= 1
        loc = self.player.location
        if loc not in self.player.rooms_visited:
            self.player.rooms_visited.append(loc)
        if loc == "watchtower_ruins" and "There may be something under the tower." not in self.player.flags["journal_discovered"]:
            self.player.flags["journal_discovered"].append("There may be something under the tower.")
        self.refresh_objective()
        self._check_achievements()

    def refresh_objective(self):
        """Re-derive the objective from where you stand and what you carry.

        Called on room entry *and* after a load: the objective is a view of the
        world state, not a note left behind at save time.
        """
        if not self.player or self.finished:
            return
        loc = self.player.location
        flags = self.player.flags
        room = self.rooms.get(loc, {})
        if flags.get("relic_found"):
            flags["current_objective"] = (
                "Decide the fate of the Moon Relic: return it, sell it, or use it.")
        elif "moon_relic" in room.get("items", []):
            flags["current_objective"] = "Take the Moon Relic from the pedestal."
        elif loc == "ancient_gate" and flags.get("moon_key_found"):
            flags["current_objective"] = (
                "Use the Moon Key to open the Ancient Gate and enter the chamber.")
        elif loc == "goblin_nest" and not flags.get("moon_key_found"):
            flags["current_objective"] = "Defeat the Goblin Chief to obtain the Moon Key."

    def get_available_exits(self, room=None):
        if room is None:
            room = self.get_room()
        exits = dict(room.get("exits", {}))
        revealed = self.player.flags.get("revealed_exits", {}).get(self.player.location, [])
        for d in revealed:
            hidden = room.get("hidden_exits", {})
            if d in hidden:
                exits[d] = hidden[d]
        return exits

    def move(self, direction):
        if self.finished:
            return "Your story is finished. Load a save or start a new game."
        if self.active_enemies:
            return "You cannot leave while enemies are attacking you."
        if not direction:
            return "Go where? Try: north, south, east, west"
        room = self.get_room()
        all_exits = self.get_available_exits(room)
        target = all_exits.get(direction)
        if not target:
            return f"You cannot go {direction}."
        required = room.get("exit_requirements", {}).get(direction)
        if required and not self.check_requirement(required):
            return self.requirement_message(required)
        self.player.location = target
        self.on_enter_room()
        self.emit(ev.ENTER_ROOM, room_id=target, name=self.rooms.get(target, {}).get("name", target))
        text = self.look()
        event_text = self.trigger_room_entry()
        return text + ("\n\n" + event_text if event_text else "")

    def trigger_room_entry(self):
        room = self.get_room()
        wave = room.get("enemy_ids", [])
        if wave:
            difficulty = self.player.difficulty
            self.active_enemies = [build_monster(eid, self.monsters[eid], difficulty) for eid in wave]
            self.active_enemy_source = {"type": "room", "room_id": self.player.location}
            room["enemy_ids"] = []
            for enemy in self.active_enemies:
                enemy.intent = generate_intent(enemy)
            is_boss = any(e.ai_tag == "boss" for e in self.active_enemies)
            self.player.ability_cooldown = 0  # every fight opens with it ready
            self.emit(ev.COMBAT_START, count=len(self.active_enemies), boss=is_boss)
            return "Enemies block your path: " + ", ".join(enemy.name for enemy in self.active_enemies)
        if room.get("event_chance", 0) and random.random() < room["event_chance"]:
            return self.random_event_text(room)
        return ""

    def random_event_text(self, room):
        roll = random.random()
        if room.get("random_monsters") and roll < 0.4:
            count = 2 if len(room["random_monsters"]) > 1 and random.random() < 0.3 else 1
            difficulty = self.player.difficulty
            self.active_enemies = []
            for _ in range(count):
                enemy_id = random.choice(room["random_monsters"])
                self.active_enemies.append(build_monster(enemy_id, self.monsters[enemy_id], difficulty))
            self.active_enemy_source = {"type": "random", "room_id": self.player.location}
            for enemy in self.active_enemies:
                enemy.intent = generate_intent(enemy)
            return "A threat emerges: " + ", ".join(enemy.name for enemy in self.active_enemies)
        if roll < 0.55:
            gold_found = random.randint(1, 6)
            self.player.gold += gold_found
            self.player.gold_collected += gold_found
            return f"You find a hidden pouch with {gold_found} gold."
        if roll < 0.7 and self.get_room().get("npc_id") == "merchant":
            self.pending_shop_discount = 20
            self.player.flags["merchant_discount_seen"] = True
            note = "Mira sometimes offers a 20% discount when fortune smiles."
            if note not in self.player.flags["journal_discovered"]:
                self.player.flags["journal_discovered"].append(note)
            return "Mira smiles and declares a surprise discount. Prices drop by 20%!"
        if roll < 0.8 and self.player.location == "abandoned_shrine":
            self.player.flags["blessing_active"] = 3
            self.player.status_effects["shielded"] = 3
            return "A shrine blessing settles over you. You feel protected for the next few encounters."
        if roll < 0.88:
            heal = random.randint(2, 5)
            self.player.hp = min(self.player.max_hp, self.player.hp + heal)
            return f"You find a small spring and drink. You recover {heal} HP."
        damage = random.randint(1, 3)
        self.player.hp = max(1, self.player.hp - damage)
        return f"A relic pulse rattles your bones. You take {damage} damage."

    def take(self, raw_name):
        if self.finished:
            return "The journey is over."
        if not raw_name:
            return "Take what? Try: take [item name]"
        item_id = self.room_item_match(raw_name)
        if not item_id:
            return "That item is not here."
        room = self.get_room()
        room["items"].remove(item_id)
        self.player.inventory.append(item_id)
        text = f"You take the {self.item_name(item_id)}."
        if item_id == "moon_relic":
            self.player.flags["relic_found"] = True
            self.player.flags["current_objective"] = "Decide the fate of the Moon Relic: return it, sell it, or use it."
            text += "\nThe relic hums with strange power. Return it to the priest, sell it to Vex, or use it in the Ancient Chamber."
        if item_id == "moon_key":
            self.player.flags["moon_key_found"] = True
            self.player.flags["current_objective"] = "Use the Moon Key at the Ancient Gate to reach the relic."
            text += "\nThis crescent key should open the sealed gate to the north."
        return text

    def equip_item(self, raw_name):
        if not raw_name:
            return "Equip what? Try: equip [item name]"
        item_id = self.inventory_item_match(raw_name)
        if not item_id:
            return "You do not have that item."
        item = self.items.get(item_id, {})
        if item.get("type") != "equipment":
            return "That item cannot be equipped."
        slot = item.get("slot")
        if not slot:
            return "That item has no equipment slot."
        current = getattr(self.player, slot, None)
        if current == item_id:
            return f"{item['name']} is already equipped."
        if current:
            self.remove_equip_bonus(current)
            self.player.inventory.append(current)
        setattr(self.player, slot, item_id)
        self.player.inventory.remove(item_id)
        self.apply_equip_bonus(item_id)
        return f"You equip {item['name']} in the {slot} slot."

    def use_item(self, raw_name):
        if self.finished:
            return "The journey is over."
        if not raw_name:
            return "Use what? Try: use [item name]"
        item_id = self.inventory_item_match(raw_name)
        if not item_id:
            return "You do not have that item."
        item = self.items.get(item_id, {})
        if item.get("type") == "quest":
            if item_id == "moon_key" and self.player.location == "ancient_gate":
                intro = ("You set the Moon Key into the pulsing keyhole. The moon-etched "
                         "seal splits with a sound like cracking ice, and the way north "
                         "stands open.")
                return intro + "\n\n" + self.move("north")
            if item_id == "moon_relic" and self.player.location == "ancient_chamber":
                return self.finish_game("Power Ending",
                    "You raise the Moon Relic in the Ancient Chamber. Its light floods your veins. "
                    "You leave not as a hero, but as something far more dangerous.")
            return f"The {item['name']} cannot be used here. It may have a special purpose elsewhere."
        if item["type"] == "consumable":
            effect = item.get("effect")
            if effect == "escape":
                if not self.active_enemies:
                    return "There is no fight to escape from."
                self.active_enemies = []
                self.emit(ev.COMBAT_END, victory=False)
                self.active_enemy_source = None
                self.player.inventory.remove(item_id)
                return f"You shatter the {item['name']} at your feet. Under cover of smoke, you slip away cleanly!"
            if effect == "damage":
                if not self.active_enemies:
                    return f"You should save the {item['name']} for an enemy."
                enemy, err = self.get_enemy(None)
                if err:
                    return err
                low, high = item.get("damage", [4, 8])
                dmg = random.randint(low, high)
                enemy.hp = max(0, enemy.hp - dmg)
                self.player.inventory.remove(item_id)
                lines = [f"You hurl the {item['name']} at {enemy.name} for {dmg} damage."]
                if enemy.hp <= 0:
                    lines.append(self.handle_enemy_defeat(enemy))
                if self.active_enemies:
                    lines.append(self.enemy_turn())
                return "\n".join(filter(None, lines))
            if effect == "poison_enemy":
                if not self.active_enemies:
                    return f"You should save the {item['name']} for an enemy."
                enemy, err = self.get_enemy(None)
                if err:
                    return err
                enemy.status_effects["poisoned"] = 3
                self.player.inventory.remove(item_id)
                lines = [f"You coat your strike with {item['name']}. {enemy.name} is poisoned!"]
                if self.active_enemies:
                    lines.append(self.enemy_turn())
                return "\n".join(filter(None, lines))
            if effect == "cure":
                cured = [e for e in ("poisoned", "burning", "weakened") if e in self.player.status_effects]
                for e in cured:
                    del self.player.status_effects[e]
                self.player.inventory.remove(item_id)
                if cured:
                    return f"You drink the {item['name']} and the {', '.join(cured)} fades away."
                return f"You drink the {item['name']}, but feel no different. It keeps for later... actually, it's gone."
            old_hp = self.player.hp
            self.player.hp = min(self.player.max_hp, self.player.hp + item.get("heal", 0))
            mana_text = ""
            if item.get("mana_restore"):
                old_mana = self.player.mana
                self.player.mana = min(self.player.max_mana, self.player.mana + item["mana_restore"])
                mana_text = f" and restore {self.player.mana - old_mana} mana"
            if not item.get("heal") and not item.get("mana_restore"):
                return f"The {item['name']} has no use right now. Perhaps it can be sold."
            self.player.inventory.remove(item_id)
            return f"You use {item['name']} and recover {self.player.hp - old_hp} HP{mana_text}."
        if item["type"] == "equipment":
            return self.equip_item(raw_name)
        return "Nothing happens."

    def drop_item(self, raw_name):
        if not raw_name:
            return "Drop what?"
        item_id = self.inventory_item_match(raw_name)
        if not item_id:
            return "You do not have that item."
        item = self.items.get(item_id, {})
        if item.get("type") == "quest":
            return f"You cannot drop the {item['name']}. It seems important."
        self.player.inventory.remove(item_id)
        room = self.get_room()
        if "items" not in room:
            room["items"] = []
        room["items"].append(item_id)
        return f"You drop the {self.item_name(item_id)}."

    def search_room(self):
        loc = self.player.location
        revealed_exits = self.player.flags.get("revealed_exits", {})
        if loc == "watchtower_ruins" and "north" not in revealed_exits.get(loc, []):
            if loc not in revealed_exits:
                revealed_exits[loc] = []
            revealed_exits[loc].append("north")
            self.player.flags["revealed_exits"] = revealed_exits
            self.player.flags["journal_discovered"].append("A hidden cellar lies beneath the watchtower.")
            self._unlock_achievement("cellar_found")
            return "You find a concealed hatch beneath the rubble. A hidden cellar passage is now accessible to the north."
        if loc == "old_bridge" and not self.player.flags.get("bridge_shortcut_open"):
            self.player.flags["bridge_shortcut_open"] = True
            if "cave_entrance" not in revealed_exits:
                revealed_exits["cave_entrance"] = []
            if "north" not in revealed_exits.get("cave_entrance", []):
                revealed_exits["cave_entrance"].append("north")
            self.player.flags["revealed_exits"] = revealed_exits
            self.player.flags["journal_discovered"].append("The bridge mechanism opens a shortcut from the caves.")
            return "You restore the bridge lever. A shortcut from the cave entrance is now available."
        return "You search the area but find nothing new."

    def talk(self, raw_target=None):
        if self.finished:
            return "The journey is over."
        npc_id = self.get_room().get("npc_id")
        if not npc_id:
            return "There is nobody here to talk to."
        npc = self.npcs.get(npc_id, {})
        if raw_target and raw_target.strip().lower() not in {npc_id, npc.get("name", "").lower(), ""}:
            return f"{raw_target.title()} is not here."
        lines = [f"{npc['name']}: \"{npc['dialogue']}\""]
        opts = self.dialogue_options()
        if opts:
            lines += ["", self.options_text()]
        return "\n".join(lines)

    def choose_dialogue(self, raw_choice):
        if not raw_choice:
            return "Choose which option? Use the number or key."
        options = self.dialogue_options()
        if not options:
            return "There are no dialogue choices here."
        picked = None
        choice = raw_choice.strip().lower()
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(options):
                picked = options[idx]
        else:
            for option in options:
                if choice == option["key"] or choice == option["label"].lower():
                    picked = option
                    break
        if not picked:
            return "That dialogue choice is not available."
        return self.resolve_dialogue_effect(picked)

    def resolve_dialogue_effect(self, option):
        effect = option.get("effect")
        text = option["response"]
        if effect == "start_quest":
            self.player.flags["quest_started"] = True
            self.player.flags["current_objective"] = "Find the Moon Key in the goblin caves to the north."
        elif effect == "discount":
            self.pending_shop_discount = 20
        elif effect == "clue_cellar":
            note = "Captain Vex hinted that the tower hides a cellar."
            if note not in self.player.flags["journal_discovered"]:
                self.player.flags["journal_discovered"].append(note)
        elif effect == "learn_spell":
            spell = option.get("spell", "chain_lightning")
            if self.player.max_mana <= 0:
                text += "\n(But without mana, the words slip away. Only spellcasters can hold this magic.)"
            elif spell in self.player.spells:
                text += "\nYou already know this magic."
            else:
                self.player.spells.append(spell)
                text += f"\nYou learn {spell.replace('_', ' ').title()}!"
        elif effect == "forge_moon_blade":
            # The Frostfall payoff: the essence buys the one weapon that makes
            # the finale fair. This is the thread that pulls players off the
            # 5-move critical path and into the side content.
            # Check "already forged" first: once the essence is spent, the
            # missing-essence branch would otherwise claim the well is asleep.
            if self.player.flags.get("moon_blade_forged"):
                text = "\"The well gives once. You already carry its answer.\""
            elif "frost_essence" not in self.player.inventory:
                text = ("The hermit glances at the well. \"It sleeps. Bring me "
                        "something cold enough to wake it -- the Warden in the "
                        "frostfall depths carries such a thing.\"")
            else:
                self.player.inventory.remove("frost_essence")
                self.player.inventory.append("moon_blade")
                self.player.flags["moon_blade_forged"] = True
                text += "\nYou receive the Moon Blade!"
                self.emit(ev.LOOT, item_id="moon_blade", name="Moon Blade")
                self.emit(ev.SFX, name="loot")
                self._unlock_achievement("moonforged")
        elif effect == "upgrade_weapon":
            cost = option.get("cost", 25)
            if not self.player.weapon:
                text = "The smith eyes your empty hands. \"Bring me a weapon to reforge first.\""
            elif self.player.gold < cost:
                text = f"The smith shakes his head. \"Reforging costs {cost} gold. Come back when you can pay.\""
            else:
                self.player.gold -= cost
                self.player.attack += 2
                weapon_name = self.item_name(self.player.weapon)
                self.player.flags.setdefault("weapons_reforged", 0)
                self.player.flags["weapons_reforged"] += 1
                text = f"Sparks fly as the smith reforges your {weapon_name}. (+2 Attack, -{cost} gold)"
                self._unlock_achievement("reforged")
        elif effect == "bounty":
            if not self.player.flags.get("spider_bounty_paid") and self._spiders_cleared():
                reward = 35
                self.player.gold += reward
                self.player.gold_collected += reward
                self.player.flags["spider_bounty_paid"] = True
                text += f"\nBounty paid: +{reward} gold!"
                self._unlock_achievement("spider_hunter")
            elif self.player.flags.get("spider_bounty_paid"):
                text = "\"You already collected that bounty, friend. Find me another nest.\""
            else:
                text = "\"Clear out Spider Hollow, west past the misty grove, and the gold is yours.\""
        elif effect == "cleanse_ending":
            if self.player.flags.get("relic_found") and "moon_relic" in self.player.inventory:
                self.player.inventory.remove("moon_relic")
                return self.finish_game("Cleanse Ending",
                    "The Hermit guides your hands as you lower the Moon Relic into the still pool. "
                    "Its light dims gently, the curse unwound rather than claimed. No one will sing of this. "
                    "But the valley sleeps soundly, and so, at last, do you.")
            text = "The Hermit waits patiently. \"Bring me the relic, and I will show you the quiet path.\""
        elif effect == "start_mire_quest":
            if not self.player.flags.get("mire_quest_started"):
                self.player.flags["mire_quest_started"] = True
                note = "Grissel wants the Drowned King's crown. His crypt lies north of the Drowned Causeway."
                if note not in self.player.flags["journal_discovered"]:
                    self.player.flags["journal_discovered"].append(note)
                text += "\n(New quest: The Drowned King — see your journal.)"
        elif effect == "crown_witch":
            if "rusted_crown" not in self.player.inventory:
                text = "Grissel sniffs. \"Come back when you carry a king's crown, dearie.\""
            else:
                self.player.inventory.remove("rusted_crown")
                self.player.inventory.append("witch_charm")
                reward = 60
                self.player.gold += reward
                self.player.gold_collected += reward
                self.player.flags["crown_given"] = "witch"
                self.player.flags["current_objective"] = self.player.flags.get(
                    "current_objective", "")
                text += (f"\nShe presses a charm of bone and green thread into your hand, "
                         f"and gold besides. (+{reward} gold, Grissel's Charm)")
                self.emit(ev.LOOT, item_id="witch_charm", name="Grissel's Charm")
                self.emit(ev.GOLD, amount=reward)
                self._unlock_achievement("crown_bearer")
        elif effect == "crown_priest":
            if "rusted_crown" not in self.player.inventory:
                text = "The priest shakes his head gently. \"You do not carry the poor king's crown.\""
            else:
                self.player.inventory.remove("rusted_crown")
                self.player.inventory.append("sanctified_band")
                self.player.flags["crown_given"] = "priest"
                self.player.flags["blessing_active"] = 3
                text += ("\nA long sigh moves through the shrine, like a tide going out at last. "
                         "The priest gives you a silver band in thanks, and a blessing besides. "
                         "(Sanctified Band, Blessing)")
                self.emit(ev.LOOT, item_id="sanctified_band", name="Sanctified Band")
                self._unlock_achievement("crown_bearer")
        elif effect == "blessing":
            self.player.flags["blessing_active"] = 3
            self.player.status_effects["shielded"] = 3
        elif effect == "hero_ending":
            if self.player.flags.get("relic_found") and "moon_relic" in self.player.inventory:
                return self.finish_game("Hero Ending",
                    "You place the Moon Relic in the priest's hands. A calm silver light washes over the shrine. "
                    "Word spreads that you saved the valley from the darkness below.")
            text = "The priest reaches out, but you do not have the Moon Relic to give."
        elif effect == "greed_ending":
            if self.player.flags.get("relic_found") and "moon_relic" in self.player.inventory:
                self.player.gold += 60
                self.player.gold_collected += 60
                self.player.inventory.remove("moon_relic")
                return self.finish_game("Greed Ending",
                    "You sell the Moon Relic to Captain Vex for a mountain of gold. "
                    "The village never learns what was lost, and you leave richer than any traveler has a right to be.")
            text = "Vex extends a hand, but you have nothing to sell him."
        return text

    def buy(self, raw_name):
        if self.finished:
            return "The journey is over."
        if not raw_name:
            return "Buy what? Try: buy [item name]"
        _, npc = self.current_shopkeeper()
        if not npc:
            return "There is nobody selling goods here."
        item_id = self.find_item_id(raw_name)
        if not item_id or item_id not in self.shop_items():
            return "That item is not for sale here."
        price = self.price_for(item_id)
        if self.player.gold < price:
            return f"You need {price}g but only have {self.player.gold}g."
        self.player.gold -= price
        self.player.inventory.append(item_id)
        self.emit(ev.SFX, name="gold")
        return f"You buy {self.item_name(item_id)} for {price} gold."

    # --- Selling ---------------------------------------------------------- #
    # Loot used to be a dead end: 43 items, one gold sink, and a `value` field
    # nothing read. Selling closes the economy loop.

    SELL_RATE = 0.5          # shopkeepers buy at half of list price
    UNSELLABLE_TYPES = ("quest",)
    # Loot that never appears in a shop has no `price`, so the half-price rule
    # would floor it at 1g -- which once let you sell the Moon Blade for a coin.
    # Rarity sets a floor so an unpriced drop can never be worthless.
    RARITY_FLOOR = {"common": 1, "uncommon": 8, "rare": 40, "epic": 80,
                    "legendary": 120, "relic": 120}

    def sell_value(self, item_id):
        """What a shopkeeper pays.

        `value` wins if content sets one; otherwise half of list price, never
        below the item's rarity floor.
        """
        item = self.items.get(item_id, {})
        if item.get("value"):
            return int(item["value"])
        half = int(item.get("price", 0) * self.SELL_RATE)
        floor = self.RARITY_FLOOR.get(item.get("rarity", "common"), 1)
        return max(1, half, floor)

    def can_sell(self, item_id):
        """(sellable, reason) -- the reason is shown straight to the player."""
        item = self.items.get(item_id)
        if not item:
            return False, "You are not carrying that."
        if item.get("type") in self.UNSELLABLE_TYPES:
            return False, f"The {item['name']} is not yours to sell."
        if item_id in (self.player.weapon, self.player.armor, self.player.accessory):
            return False, f"You are wearing the {item['name']}. Unequip it first."
        return True, ""

    def sellable_inventory(self):
        """Distinct carried items a shopkeeper would take, with their price."""
        if not self.player:
            return []
        rows = []
        for item_id in dict.fromkeys(self.player.inventory):
            ok, _ = self.can_sell(item_id)
            if ok:
                rows.append((item_id, self.item_name(item_id),
                             self.sell_value(item_id),
                             self.player.inventory.count(item_id)))
        return rows

    def sell(self, raw_name):
        if self.finished:
            return "The journey is over."
        if not raw_name:
            return "Sell what? Try: sell [item name]"
        _, npc = self.current_shopkeeper()
        if not npc:
            return "There is nobody here who would buy that."
        item_id = self.inventory_item_match(raw_name)
        if not item_id:
            return "You are not carrying that."
        ok, reason = self.can_sell(item_id)
        if not ok:
            return reason
        value = self.sell_value(item_id)
        self.player.inventory.remove(item_id)
        self.player.gold += value
        self.player.gold_collected += value
        self.emit(ev.GOLD, amount=value)
        self.emit(ev.SFX, name="gold")
        self._check_achievements()
        return f"You sell {self.item_name(item_id)} for {value} gold."

    MAX_REST_CHARGES = 3
    SAFE_REST_ROOMS = ("village_square", "chapel", "market")

    def rest_charges_left(self):
        return self.player.rest_charges if self.player else 0

    def _restock_rests(self):
        """Sleeping somewhere safe is what refills your camp supplies."""
        if self.player.location in self.SAFE_REST_ROOMS:
            self.player.rest_charges = self.MAX_REST_CHARGES

    def rest(self):
        if self.finished:
            return "The journey is over."
        if self.active_enemies:
            return "You cannot rest while enemies are present!"
        if self.player.hp >= self.player.max_hp and self.player.mana >= self.player.max_mana:
            return "You are already rested. Save your supplies for the road ahead."

        safe = self.player.location in self.SAFE_REST_ROOMS
        if not safe and self.player.rest_charges <= 0:
            return ("You have no camp supplies left. Rest in the village to "
                    "restock, or press on and find another way to heal.")

        # Resting in a settlement is free but shallow; camping in the wild costs
        # a charge and mends far more. That is the trade the player now makes.
        if safe:
            heal = max(3, self.player.max_hp // 5)
            mana_heal = max(2, self.player.max_mana // 4) if self.player.max_mana else 0
            opener = "You rest at a hearth."
        else:
            self.player.rest_charges -= 1
            heal = max(6, self.player.max_hp // 2)
            mana_heal = max(4, self.player.max_mana // 2) if self.player.max_mana else 0
            opener = "You make camp and sleep."

        old_hp, old_mana = self.player.hp, self.player.mana
        self.player.hp = min(self.player.max_hp, self.player.hp + heal)
        self.player.mana = min(self.player.max_mana, self.player.mana + mana_heal)
        hp_gained = self.player.hp - old_hp
        mana_gained = self.player.mana - old_mana

        text = f"{opener} Recovered {hp_gained} HP"
        if mana_gained:
            text += f" and {mana_gained} mana"
        text += "."
        if safe:
            self._restock_rests()
            text += f" Camp supplies restocked ({self.player.rest_charges}/{self.MAX_REST_CHARGES})."
        else:
            left = self.player.rest_charges
            text += (f" Camp supplies: {left}/{self.MAX_REST_CHARGES}."
                     if left else " That was your last camp supply.")
        self.emit(ev.SFX, name="heal")

        # Sleeping rough where things hunt is a gamble.
        if not safe and random.random() < 0.30 and self.get_room().get("random_monsters"):
            text += "\n...but your rest is disturbed!"
            event = self.random_event_text(self.get_room())
            if event:
                text += f"\n{event}"
        return text

    def slots_text(self):
        saves = self.get_saves()
        if not saves:
            return "No save slots found."
        lines = ["=== Save Slots ==="]
        for s in saves:
            timestamp_str = ""
            if s["timestamp"]:
                import datetime
                dt = datetime.datetime.fromtimestamp(s["timestamp"])
                timestamp_str = dt.strftime(" (%Y-%m-%d %H:%M)")
            ending = f" [{s['ending']}]" if s["ending"] else ""
            lines.append(f"  {s['slot']}: {s['name']} Lv{s['level']} {s['class_name']}{ending}{timestamp_str}")
        return "\n".join(lines)

    def _apply_level_unlocks(self):
        """Grant any spells this class unlocks at the current level.
        Driven by CLASS_DATA[class]['level_unlocks'] so content scales without
        touching engine code."""
        lines = []
        class_key = self.player.class_name.lower()
        unlocks = CLASS_DATA.get(class_key, {}).get("level_unlocks", {})
        entry = unlocks.get(str(self.player.level)) or unlocks.get(self.player.level)
        if not entry:
            return lines
        entries = entry if isinstance(entry, list) else [entry]
        for spec in entries:
            spell = spec.get("spell")
            if spell and spell not in self.player.spells:
                self.player.spells.append(spell)
                lines.append(spec.get("message", f"You learn {spell.replace('_', ' ').title()}!"))
                self.emit(ev.CAST, spell=spell, element=SPELLS.get(spell, {}).get("element", "arcane"))
            # Non-casters progress through perks: permanent stat grants that
            # give Warrior and Rogue something to look forward to per level.
            perk = spec.get("perk")
            if perk:
                earned = self.player.flags.setdefault("perks", [])
                if perk not in earned:
                    earned.append(perk)
                    for stat, delta in spec.get("stats", {}).items():
                        setattr(self.player, stat, getattr(self.player, stat) + delta)
                    if spec.get("stats", {}).get("max_hp"):
                        self.player.hp = self.player.max_hp
                    lines.append(spec.get("message", f"You gain {perk}!"))
        return lines

    def class_progression(self):
        """Every unlock for this class as (level, title, detail, earned).

        Drives the Character sheet's road-ahead list: the player can see what
        levelling actually buys them instead of guessing.
        """
        if not self.player:
            return []
        unlocks = CLASS_DATA.get(self.player.class_name.lower(), {}).get(
            "level_unlocks", {})
        rows = []
        for lvl_key, entry in unlocks.items():
            try:
                lvl = int(lvl_key)
            except (TypeError, ValueError):
                continue
            for spec in (entry if isinstance(entry, list) else [entry]):
                if spec.get("spell"):
                    spell = spec["spell"]
                    title = self.spell_name(spell)
                    detail = SPELLS.get(spell, {}).get("desc", "").split(": ")[-1]
                    earned = spell in self.player.spells
                elif spec.get("perk"):
                    title = spec["perk"]
                    detail = spec.get("detail") or ", ".join(
                        f"{'+' if v > 0 else ''}{v} {k.replace('_', ' ')}"
                        for k, v in spec.get("stats", {}).items())
                    earned = spec["perk"] in self.player.flags.get("perks", [])
                else:
                    continue
                rows.append((lvl, title, detail, earned))
        rows.sort(key=lambda r: r[0])
        return rows

    def gain_xp(self, amount):
        self.player.xp += amount
        lines = [f"You gain {amount} XP."]
        while self.player.xp >= self.player.next_xp:
            self.player.xp -= self.player.next_xp
            self.player.level += 1
            # 1.45 outran the content by ~8x: clearing every fixed encounter in
            # the game only reached Lv5, stranding the Lv6-7 unlocks and putting
            # Lv10 ~800 grind-fights away. 1.25 lands a full clear at Lv7 (where
            # the last unlocks sit) and Champion within reach of a completionist.
            self.player.next_xp = int(self.player.next_xp * self.XP_CURVE)
            self.player.max_hp += 5
            self.player.hp = self.player.max_hp
            self.player.attack += 1
            gained_mana = 0
            if self.player.max_mana > 0:
                self.player.max_mana += 3
                self.player.mana = self.player.max_mana
                gained_mana = 3
            gained_def = 0
            if self.player.class_name == "Warrior":
                self.player.defense += 1
                gained_def = 1
            lines.append(f"Level up! You are now level {self.player.level}.")
            unlock_msgs = self._apply_level_unlocks()
            self.emit(ev.LEVEL_UP, level=self.player.level, hp_gain=5, atk_gain=1,
                      mana_gain=gained_mana, def_gain=gained_def,
                      spells=[m for m in unlock_msgs])
            for msg in unlock_msgs:
                lines.append(msg)
            if self.player.level >= 5:
                self._unlock_achievement("level_5")
            if self.player.level >= 10:
                self._unlock_achievement("level_10")
        return "\n".join(lines)

    def defend(self):
        if self.finished:
            return "The journey is over."
        if not self.active_enemies:
            return "There is nothing to defend against."
        self.player.status_effects["shielded"] = 2
        lines = ["You raise your guard. Damage reduced for the next attacks."]
        lines.append(self.enemy_turn())
        return "\n".join(filter(None, lines))

    # --- Transformation --------------------------------------------------- #
    # The ultimate. Charge builds only from fighting -- landing hits and taking
    # them -- so it can never be farmed out of combat the way rest once was.
    # At full charge the player spends the whole meter for a few devastating
    # turns, then reverts.

    TRANSFORM_DURATION = 4
    CHARGE_MAX = 100
    CHARGE_ON_HIT = 9        # per blow you land
    CHARGE_ON_HURT = 7       # per blow you eat -- losing builds it too

    TRANSFORM_DATA = {
        "warrior": {
            "name": "Bulwark Titan",
            "glyph": "🛡",
            "color": "#e8b04b",
            "blurb": "Stone-skinned and immovable. Blows glance off you.",
            "perks": "+4 attack, +5 defense, Shielded while transformed",
            "deltas": {"attack": 4, "defense": 5},
            "status": {"shielded": TRANSFORM_DURATION},
        },
        "rogue": {
            "name": "Nightblade",
            "glyph": "🗡",
            "color": "#8be2c0",
            "blurb": "You step between shadows. They cannot land a hand on you.",
            "perks": "+2 attack, +35% crit, +25% dodge, never miss",
            "deltas": {"attack": 2, "crit_chance": 0.35, "dodge": 0.25,
                       "accuracy": 0.10},
            "status": {},
        },
        "mage": {
            "name": "Archmage Ascendant",
            "glyph": "✦",
            "color": "#a98bff",
            "blurb": "The weave answers you now, and it answers cheaply.",
            "perks": "+4 spell power, spells cost half, +2 attack",
            "deltas": {"attack": 2},
            "status": {},
        },
    }

    def transform_info(self):
        return self.TRANSFORM_DATA.get(self.player.class_name.lower())

    def is_transformed(self):
        return bool(self.player and self.player.transform_turns > 0)

    def charge_ratio(self):
        if not self.player:
            return 0.0
        return min(1.0, self.player.charge / self.CHARGE_MAX)

    def transform_ready(self):
        return (self.player and not self.is_transformed()
                and self.player.charge >= self.CHARGE_MAX
                and bool(self.transform_info()))

    def _award_charge(self, amount):
        if not self.player or self.is_transformed():
            return
        before = self.player.charge
        self.player.charge = min(self.CHARGE_MAX, self.player.charge + amount)
        if before < self.CHARGE_MAX <= self.player.charge:
            info = self.transform_info()
            if info:
                self.emit(ev.CHARGE_FULL, name=info["name"], color=info["color"],
                          glyph=info["glyph"])
                self.emit(ev.SFX, name="telegraph")

    def emit(self, event_type, **data):
        """Charge is fed straight off the event stream.

        Every blow already announces itself here, so this is the one place that
        sees them all -- no need to sprinkle charge math through each attack,
        spell and ability.
        """
        if event_type == ev.DAMAGE and data.get("source") == "player":
            self._award_charge(self.CHARGE_ON_HIT)
        elif event_type == ev.PLAYER_HURT:
            self._award_charge(self.CHARGE_ON_HURT)
        super().emit(event_type, **data)

    def transform(self):
        if self.finished:
            return "The journey is over."
        info = self.transform_info()
        if not info:
            return "You have no transformation."
        if self.is_transformed():
            return f"You are already {info['name']}."
        if not self.active_enemies:
            return "You have nothing to unleash it on. Save it for a fight."
        if self.player.charge < self.CHARGE_MAX:
            pct = int(self.charge_ratio() * 100)
            return (f"Not enough power yet ({pct}%). Land and take blows in "
                    f"combat to charge {info['name']}.")

        self.player.charge = 0
        self.player.transform_turns = self.TRANSFORM_DURATION
        # Snapshot the deltas we applied so reverting can't drift, even if gear
        # or a level-up changes the base stats mid-transformation.
        self.player.flags["transform_deltas"] = dict(info["deltas"])
        for stat, delta in info["deltas"].items():
            setattr(self.player, stat, getattr(self.player, stat) + delta)
        for status, turns in info.get("status", {}).items():
            self.player.status_effects[status] = turns

        self.emit(ev.TRANSFORM, name=info["name"], color=info["color"],
                  glyph=info["glyph"], blurb=info["blurb"],
                  perks=info["perks"], turns=self.TRANSFORM_DURATION)
        self.emit(ev.SFX, name="level_up")
        lines = [f"** You become the {info['name']}! **", info["blurb"],
                 f"({info['perks']} - {self.TRANSFORM_DURATION} turns)"]
        if self.active_enemies:
            lines.append(self.enemy_turn())
        return "\n".join(filter(None, lines))

    def _end_transform(self):
        info = self.transform_info()
        for stat, delta in self.player.flags.pop("transform_deltas", {}).items():
            setattr(self.player, stat, getattr(self.player, stat) - delta)
        name = info["name"] if info else "your other form"
        self.emit(ev.TRANSFORM_END, name=name)
        return f"The power drains away. You are yourself again."

    # Turns before a class ability can fire again. Each is tuned to outlast its
    # own effect, so the ability is a decision you time rather than a button you
    # hold down.
    ABILITY_COOLDOWN = {"warrior": 4, "rogue": 3, "mage": 4}

    def ability_ready(self):
        return self.player.ability_cooldown <= 0

    def _start_ability_cooldown(self):
        turns = self.ABILITY_COOLDOWN.get(self.player.class_name.lower(), 3)
        self.player.ability_cooldown = turns

    def _tick_cooldowns(self):
        """Advance per-turn timers. Returns any message the turn should show."""
        if self.player.ability_cooldown > 0:
            self.player.ability_cooldown -= 1
        if self.player.transform_turns > 0:
            self.player.transform_turns -= 1
            if self.player.transform_turns == 0:
                return self._end_transform()
        return None

    def use_ability(self, raw_target=None):
        if self.finished:
            return "The journey is over."
        if self.player.ability_cooldown > 0:
            turns = self.player.ability_cooldown
            name = CLASS_DATA.get(self.player.class_name.lower(), {}).get(
                "ability", "Your ability")
            return (f"{name} is still recovering "
                    f"({turns} turn{'s' if turns != 1 else ''} left).")
        class_name = self.player.class_name.lower()
        if class_name == "warrior":
            self._start_ability_cooldown()
            self.player.status_effects["shielded"] = 3
            lines = ["You raise your Shield Wall! Damage reduced for 3 turns."]
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))
        elif class_name == "rogue":
            if not self.active_enemies:
                return "No enemy to backstab."
            enemy, err = self.get_enemy(raw_target)
            if err:
                return err
            self._start_ability_cooldown()
            # Backstab: big power, greatly boosted crit, and it never whiffs.
            boosted = copy.copy(self.player)
            boosted.crit_chance = min(0.95, self.player.crit_chance + 0.30)
            result = resolve_attack(boosted, enemy, power=2.0, guaranteed_hit=True)
            enemy.hp = max(0, enemy.hp - result.damage)
            if result.crit:
                lines = [f"Critical Backstab! You deal {result.damage} damage to {enemy.name}!"]
                self.emit(ev.SFX, name="crit")
            else:
                lines = [f"You backstab {enemy.name} for {result.damage} damage!"]
                self.emit(ev.SFX, name="hit")
            self.emit(ev.DAMAGE, source="player", target=enemy.name,
                      target_id=self.active_enemies.index(enemy) if enemy in self.active_enemies else -1,
                      amount=result.damage, crit=result.crit, hp_left=enemy.hp)
            enrage_msg = check_enrage(enemy)
            if enrage_msg:
                lines.append(enrage_msg)
            if enemy.hp <= 0:
                lines.append(self.handle_enemy_defeat(enemy))
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))
        elif class_name == "mage":
            self._start_ability_cooldown()
            self.player.status_effects["focused"] = 3
            lines = ["You channel Arcane Focus. Spell damage increased for 3 turns!"]
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))
        return "You have no class ability available."

    def cast_spell(self, raw_spell, raw_target=None):
        """Cast, then bank the cast toward the spell's rank.

        Mana spent is the signal that the cast actually resolved -- the inner
        method bails out before paying for bad targets or unknown spells, so a
        refused cast never counts toward mastery.
        """
        mana_before = self.player.mana if self.player else 0
        text = self._cast_spell_inner(raw_spell, raw_target)
        if not self.player:
            return text
        spell = (raw_spell or "").strip().lower()
        if spell in self.player.spells and self.player.mana < mana_before:
            rank_line = self._record_cast(spell)
            if rank_line:
                text = f"{text}\n{rank_line}"
        return text

    def _cast_spell_inner(self, raw_spell, raw_target=None):
        if self.finished:
            return "The journey is over."
        if not raw_spell:
            return self.spellbook_text()
        if not self.player.spells:
            return "You do not know any spells."
        spell = raw_spell.strip().lower()
        if spell not in self.player.spells:
            return f"You do not know '{spell}'. Type 'cast' to see your spellbook."
        spell_info = SPELLS.get(spell, {"cost": 99})
        cost = self.spell_cost(spell)
        if self.player.mana < cost:
            return f"Not enough mana. Need {cost}, have {self.player.mana}."

        # Targeting is validated inside each branch, so mana is spent there too:
        # a cast that never happened must not bill the player.
        focused_bonus = (3 if self.player.status_effects.get("focused", 0) > 0
                         else 0) + self.spell_bonus(spell)
        self.emit(ev.CAST, spell=spell, element=spell_info.get("element", "arcane"))
        self.emit(ev.SFX, name="cast")

        if spell == "firebolt":
            enemy, err = self.get_enemy(raw_target)
            if err:
                return err
            self.player.mana -= cost
            damage = random.randint(7, 12) + focused_bonus
            enemy.hp = max(0, enemy.hp - damage)
            self.emit(ev.DAMAGE, source="player", target=enemy.name,
                      target_id=self.active_enemies.index(enemy) if enemy in self.active_enemies else -1,
                      amount=damage, crit=False, element="fire", hp_left=enemy.hp)
            lines = [f"You cast Firebolt at {enemy.name} for {damage} damage."]
            if enemy.hp <= 0:
                lines.append(self.handle_enemy_defeat(enemy))
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))

        if spell == "heal":
            self.player.mana -= cost
            amount = random.randint(8, 14) + self.player.flags.get("blessing_active", 0) + focused_bonus
            old_hp = self.player.hp
            self.player.hp = min(self.player.max_hp, self.player.hp + amount)
            self.emit(ev.HEAL, target="player", amount=self.player.hp - old_hp,
                      hp_left=self.player.hp)
            self.emit(ev.SFX, name="heal")
            return f"You cast Heal and restore {self.player.hp - old_hp} HP."

        if spell == "chain_lightning":
            if not self.active_enemies:
                return "There are no enemies to target."
            self.player.mana -= cost
            lines = ["Lightning arcs across the battlefield!"]
            for enemy in self.active_enemies[:]:
                damage = random.randint(4, 9) + focused_bonus
                enemy.hp = max(0, enemy.hp - damage)
                lines.append(f"  {enemy.name} takes {damage} damage.")
                self.emit(ev.DAMAGE, source="player", target=enemy.name,
                          target_id=self.active_enemies.index(enemy) if enemy in self.active_enemies else -1,
                          amount=damage, crit=False, element="lightning", hp_left=enemy.hp)
                if enemy.hp <= 0:
                    lines.append(self.handle_enemy_defeat(enemy))
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))

        if spell == "ignite":
            enemy, err = self.get_enemy(raw_target)
            if err:
                return err
            self.player.mana -= cost
            damage = random.randint(3, 5) + focused_bonus
            enemy.hp = max(0, enemy.hp - damage)
            enemy.status_effects["burning"] = 3
            self.emit(ev.DAMAGE, source="player", target=enemy.name,
                      target_id=self.active_enemies.index(enemy) if enemy in self.active_enemies else -1,
                      amount=damage, crit=False, element="fire", hp_left=enemy.hp)
            lines = [f"You cast Ignite on {enemy.name} for {damage} damage. They are now burning!"]
            if enemy.hp <= 0:
                lines.append(self.handle_enemy_defeat(enemy))
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))

        if spell == "frost_shard":
            enemy, err = self.get_enemy(raw_target)
            if err:
                return err
            self.player.mana -= cost
            damage = random.randint(5, 9) + focused_bonus
            enemy.hp = max(0, enemy.hp - damage)
            enemy.status_effects["chilled"] = 2
            self.emit(ev.DAMAGE, source="player", target=enemy.name,
                      target_id=self.active_enemies.index(enemy) if enemy in self.active_enemies else -1,
                      amount=damage, crit=False, element="frost", hp_left=enemy.hp)
            lines = [f"You hurl a Frost Shard at {enemy.name} for {damage} damage. They are chilled and strike weaker!"]
            if enemy.hp <= 0:
                lines.append(self.handle_enemy_defeat(enemy))
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))

        if spell == "life_drain":
            enemy, err = self.get_enemy(raw_target)
            if err:
                return err
            self.player.mana -= cost
            damage = random.randint(6, 10) + focused_bonus
            enemy.hp = max(0, enemy.hp - damage)
            self.emit(ev.DAMAGE, source="player", target=enemy.name,
                      target_id=self.active_enemies.index(enemy) if enemy in self.active_enemies else -1,
                      amount=damage, crit=False, element="shadow", hp_left=enemy.hp)
            healed = max(1, damage // 2)
            old_hp = self.player.hp
            self.player.hp = min(self.player.max_hp, self.player.hp + healed)
            lines = [f"You drain {enemy.name} for {damage} damage and recover {self.player.hp - old_hp} HP."]
            if enemy.hp <= 0:
                lines.append(self.handle_enemy_defeat(enemy))
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))

        if spell == "arcane_barrier":
            self.player.mana -= cost
            self.player.status_effects["shielded"] = 3
            self.player.status_effects["regen"] = 3
            lines = ["An Arcane Barrier wraps around you. You are shielded and slowly mending."]
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))

        return "Nothing happens."

    def attack_enemy(self, raw_target=None):
        if self.finished:
            return "The journey is over."
        enemy, err = self.get_enemy(raw_target)
        if err:
            return err
        bonus = self.player.flags.get("blessing_active", 0)
        result = resolve_attack(self.player, enemy, flat_bonus=bonus)
        if not result.hit:
            self.emit(ev.MISS, source="player", target=enemy.name)
            self.emit(ev.SFX, name="miss")
            lines = [f"You swing at {enemy.name} but miss!"]
            if self.active_enemies:
                lines.append(self.enemy_turn())
            return "\n".join(filter(None, lines))
        enemy.hp = max(0, enemy.hp - result.damage)
        if result.crit:
            lines = [f"Critical hit! You strike {enemy.name} for {result.damage} damage!"]
            self.emit(ev.SFX, name="crit")
        else:
            lines = [f"You hit {enemy.name} for {result.damage} damage."]
            self.emit(ev.SFX, name="hit")
        self.emit(ev.DAMAGE, source="player", target=enemy.name,
                  target_id=self.active_enemies.index(enemy) if enemy in self.active_enemies else -1,
                  amount=result.damage, crit=result.crit, hp_left=enemy.hp)
        enrage_msg = check_enrage(enemy)
        if enrage_msg:
            lines.append(enrage_msg)
        if enemy.hp <= 0:
            lines.append(self.handle_enemy_defeat(enemy))
        if self.active_enemies:
            lines.append(self.enemy_turn())
        return "\n".join(filter(None, lines))

    def enemy_turn(self):
        lines = []
        revert = self._tick_cooldowns()
        if revert:
            lines.append(revert)
        for enemy in self.active_enemies[:]:
            enemy.hp, burn_msgs = apply_status_damage(enemy.hp, enemy.status_effects)
            for msg in burn_msgs:
                lines.append(f"  {enemy.name}: {msg}")
            if enemy.hp <= 0:
                lines.append(self.handle_enemy_defeat(enemy))
                continue

            enrage_msg = check_enrage(enemy)
            if enrage_msg:
                lines.append(enrage_msg)
                self.emit(ev.SFX, name="telegraph")

            action = decide_enemy_action(enemy)

            if action["kind"] == "heal":
                heal_amount = min(action["amount"], enemy.max_hp - enemy.hp)
                enemy.hp += heal_amount
                lines.append(f"{enemy.name} uses {enemy.skill_name} and heals {heal_amount} HP.")
                self.emit(ev.HEAL, target=enemy.name, amount=heal_amount)
                enemy.intent = generate_intent(enemy)
                continue

            if action["kind"] == "telegraph":
                lines.append(f"{enemy.name} winds up {enemy.skill_name}! (Defend, dodge, or strike first)")
                self.emit(ev.TELEGRAPH, monster_id=enemy.monster_id, name=enemy.name, skill=enemy.skill_name)
                self.emit(ev.SFX, name="telegraph")
                enemy.intent = generate_intent(enemy)
                continue

            chill_pen = 2 if enemy.status_effects.get("chilled", 0) > 0 else 0
            result = resolve_attack(
                enemy, self.player,
                power=action.get("power", 1.0),
                flat_bonus=action.get("bonus", 0) - chill_pen,
            )

            if not result.hit:
                lines.append(f"{enemy.name} lunges but you evade the blow!")
                self.emit(ev.MISS, source=enemy.name, target="player")
                tick_status_effects(enemy.status_effects)
                enemy.intent = generate_intent(enemy)
                continue

            damage = result.damage
            if self.player.status_effects.get("shielded", 0) > 0:
                damage = max(1, damage - 2)
            if self.player.flags.get("blessing_active", 0) > 0:
                damage = max(1, damage - 1)

            self.player.hp = max(0, self.player.hp - damage)
            heavy = action["kind"] == "heavy"
            if heavy and enemy.skill_name:
                lines.append(f"{enemy.name} unleashes {enemy.skill_name} for {damage} damage!")
            elif result.crit:
                lines.append(f"{enemy.name} lands a critical hit for {damage} damage!")
            else:
                lines.append(f"{enemy.name} hits you for {damage} damage.")
            self.emit(ev.PLAYER_HURT, amount=damage, source=enemy.name,
                      crit=result.crit or heavy, hp_left=self.player.hp)
            self.emit(ev.SFX, name="player_hurt")

            if self.player.hp <= 0:
                self.finished = True
                self.ending = "Defeat"
                self.player.flags["ending"] = "Defeat"
                self.player.deaths += 1
                self.emit(ev.ENDING, ending="Defeat")
                lines.append("You collapse. Game over.")
                return "\n".join(lines)

            tick_status_effects(enemy.status_effects)
            enemy.intent = generate_intent(enemy)

        if self.player.status_effects.get("regen", 0) > 0 and self.player.hp < self.player.max_hp:
            mend = min(4, self.player.max_hp - self.player.hp)
            self.player.hp += mend
            lines.append(f"Your Arcane Barrier mends {mend} HP.")

        expired = tick_status_effects(self.player.status_effects)
        for e in expired:
            lines.append(f"Your {e} effect fades.")

        lines.append(f"HP: {self.player.hp}/{self.player.max_hp}")
        if self.player.max_mana > 0:
            lines.append(f"Mana: {self.player.mana}/{self.player.max_mana}")
        if self.active_enemies:
            lines.append("Enemies: " + "; ".join(self.get_enemy_names()))
        return "\n".join(lines)

    def handle_enemy_defeat(self, enemy):
        if enemy not in self.active_enemies:
            return ""
        defeat_index = self.active_enemies.index(enemy)
        self.active_enemies.remove(enemy)
        self.player.enemies_defeated += 1
        lines = [f"{enemy.name} is defeated!"]
        self.emit(ev.ENEMY_DEFEATED, name=enemy.name, monster_id=enemy.monster_id,
                  xp=enemy.xp_reward, index=defeat_index,
                  boss=enemy.ai_tag == "boss")
        difficulty = self.player.difficulty
        gold = roll_gold(enemy.gold_drop, difficulty)
        loot = roll_loot(enemy.loot_table, difficulty)
        if self.player.class_name == "Rogue" and not loot:
            loot = roll_loot(enemy.loot_table, difficulty)
        if gold:
            self.player.gold += gold
            self.player.gold_collected += gold
            lines.append(f"  +{gold} gold")
            self.emit(ev.GOLD, amount=gold)
        if loot:
            self.player.inventory.append(loot)
            lines.append(f"  Found: {self.item_name(loot)}")
            self.emit(ev.LOOT, item_id=loot, name=self.item_name(loot))
        lines.append(self.gain_xp(enemy.xp_reward))
        if enemy.monster_id == "goblin_chief" and "moon_key" not in self.player.inventory:
            self.player.inventory.append("moon_key")
            self.player.flags["moon_key_found"] = True
            self.player.flags["current_objective"] = "Use the Moon Key at the Ancient Gate."
            lines.append("The Goblin Chief drops the Moon Key!")
            self._unlock_achievement("goblin_chief")
        if enemy.monster_id == "cave_troll":
            self._unlock_achievement("troll_slayer")
        if enemy.monster_id == "drowned_king":
            self._unlock_achievement("mire_king")
        if enemy.monster_id == "frost_warden":
            self._unlock_achievement("frost_warden")
        # Data-driven guaranteed drop (bosses/keys), configured in monsters.json.
        mdata = self.monsters.get(enemy.monster_id, {})
        gdrop = mdata.get("guaranteed_drop")
        if gdrop and gdrop not in self.player.inventory:
            self.player.inventory.append(gdrop)
            lines.append(mdata.get("drop_message", f"You claim: {self.item_name(gdrop)}"))
            self.emit(ev.LOOT, item_id=gdrop, name=self.item_name(gdrop))
        if not self.active_enemies and self.player.location == "spider_hollow":
            self.player.flags["spiders_cleared"] = True
            note = "You cleared the spider nest in the hollow. Captain Vex mentioned a bounty for that."
            if note not in self.player.flags["journal_discovered"]:
                self.player.flags["journal_discovered"].append(note)
        if not self.active_enemies:
            self.emit(ev.COMBAT_END, victory=True)
        if not self.active_enemies and self.player.max_mana > 0:
            self.player.mana = min(self.player.max_mana, self.player.mana + 2)
            lines.append("You recover 2 mana from the fading battle energy.")
        if self.player.enemies_defeated == 1:
            self._unlock_achievement("first_victory")
        if self.player.gold >= 100:
            self._unlock_achievement("rich")
        if len(self.player.rooms_visited) >= len(self.base_rooms):
            self._unlock_achievement("all_rooms")
        return "\n".join(lines)

    def run_away(self):
        if self.finished:
            return "The journey is over."
        if not self.active_enemies:
            return "You are not in combat."
        escape_chance = 0.55 if self.player.class_name == "Rogue" else 0.45
        if random.random() < escape_chance:
            self.active_enemies = []
            self.active_enemy_source = None
            self.emit(ev.COMBAT_END, victory=False)
            return "You escape successfully!"
        damage = roll_damage(max(enemy.attack for enemy in self.active_enemies), 1)
        if self.player.defense > 0:
            damage = max(1, damage - self.player.defense)
        self.player.hp = max(0, self.player.hp - damage)
        if self.player.hp <= 0:
            self.finished = True
            self.ending = "Defeat"
            self.player.flags["ending"] = "Defeat"
            self.player.deaths += 1
            return f"You fail to escape and take {damage} damage. You collapse. Game over."
        return f"You fail to escape and take {damage} damage. HP: {self.player.hp}/{self.player.max_hp}"

    def finish_game(self, ending_name, text):
        self.finished = True
        self.ending = ending_name
        self.player.flags["ending"] = ending_name
        self.emit(ev.ENDING, ending=ending_name)
        if "moon_relic" in self.player.inventory and ending_name == "Hero Ending":
            self.player.inventory.remove("moon_relic")
        achievement_map = {
            "Hero Ending": "hero_ending",
            "Greed Ending": "greed_ending",
            "Power Ending": "power_ending",
            "Cleanse Ending": "cleanse_ending",
        }
        if ending_name in achievement_map:
            self._unlock_achievement(achievement_map[ending_name])
        if self.player.deaths == 0 and ending_name != "Defeat":
            self._unlock_achievement("no_death_run")
        summary = self.run_summary()
        return f"{text}\n\nEnding: {ending_name}\n\n{summary}"

    def run_stats(self):
        """The run as ordered (label, value) pairs for UI stat grids."""
        if not self.player:
            return []
        p = self.player
        return [
            ("Class", f"{p.class_name}  ·  {p.difficulty.title()}"),
            ("Level reached", p.level),
            ("Enemies defeated", p.enemies_defeated),
            ("Gold collected", p.gold_collected),
            ("Rooms discovered", f"{len(p.rooms_visited)} / {len(self.base_rooms)}"),
            ("Secrets found", len(p.flags.get("journal_discovered", []))),
            ("Actions taken", p.actions_taken),
        ]

    def run_summary(self):
        lines = [
            "=== Run Summary ===",
            f"  Ending: {self.ending}",
            f"  Class: {self.player.class_name} ({self.player.difficulty.title()})",
            f"  Level: {self.player.level}",
            f"  Actions: {self.player.actions_taken}",
            f"  Enemies Defeated: {self.player.enemies_defeated}",
            f"  Gold Collected: {self.player.gold_collected}",
            f"  Rooms Discovered: {len(self.player.rooms_visited)}/{len(self.base_rooms)}",
            f"  Secrets Found: {len(self.player.flags.get('journal_discovered', []))}",
        ]
        return "\n".join(lines)

    def _unlock_achievement(self, key):
        if key not in self.achievements:
            self.achievements[key] = True
            save_achievements(self.achievements)

    def _check_achievements(self):
        if len(self.player.rooms_visited) >= len(self.base_rooms):
            self._unlock_achievement("all_rooms")
        if self.player.gold >= 100:
            self._unlock_achievement("rich")

    def get_achievements_text(self):
        lines = ["=== Achievements ==="]
        for key, desc in ACHIEVEMENT_DEFS.items():
            status = "Unlocked" if self.achievements.get(key) else "Locked"
            lines.append(f"  [{status}] {desc}")
        return "\n".join(lines)

    def _spiders_cleared(self):
        return bool(self.player.flags.get("spiders_cleared"))

    def get_current_objective(self):
        if not self.player:
            return ""
        # Derive on read: the objective can go stale from any state change
        # (loading, taking the relic, a script moving the player), and a stale
        # objective is worse than none -- it sends the player the wrong way.
        self.refresh_objective()
        return self.player.flags.get("current_objective", "")
