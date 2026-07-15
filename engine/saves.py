import json
import time
from pathlib import Path

SAVE_VERSION = 2
ROOT_DIR = Path(__file__).resolve().parent.parent
SAVES_DIR = ROOT_DIR / "saves"
ACHIEVEMENTS_FILE = SAVES_DIR / "achievements.json"


def normalize_slot(slot):
    slot = (slot or "save1").strip().lower().replace(" ", "_")
    return slot or "save1"


def save_game(data, slot="save1"):
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    slot_name = normalize_slot(slot)
    path = SAVES_DIR / f"{slot_name}.json"
    data["_save_version"] = SAVE_VERSION
    data["_timestamp"] = time.time()
    data["_slot"] = slot_name
    try:
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except (OSError, TypeError) as e:
        raise IOError(f"Failed to save game: {e}") from e
    return path


def load_game(slot="save1"):
    slot_name = normalize_slot(slot)
    path = SAVES_DIR / f"{slot_name}.json"
    if not path.exists():
        raise FileNotFoundError(f"No save file found for slot '{slot_name}'.")
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"Save file '{slot_name}' is corrupted: {e}") from e
    except OSError as e:
        raise IOError(f"Cannot read save file '{slot_name}': {e}") from e
    data = migrate_save(data)
    return data


def migrate_save(data):
    version = data.get("_save_version", 1)
    if version < 2:
        player = data.get("player", {})
        player.setdefault("defense", 0)
        player.setdefault("status_effects", {})
        player.setdefault("actions_taken", 0)
        player.setdefault("enemies_defeated", 0)
        player.setdefault("gold_collected", 0)
        player.setdefault("rooms_visited", [])
        player.setdefault("deaths", 0)
        player.setdefault("difficulty", "normal")
        flags = player.get("flags", {})
        flags.setdefault("revealed_exits", {})
        if flags.get("cellar_revealed"):
            flags["revealed_exits"]["watchtower_ruins"] = ["north"]
        if flags.get("bridge_shortcut_open"):
            flags["revealed_exits"]["cave_entrance"] = ["north"]
        data["_save_version"] = SAVE_VERSION
    return data


def delete_save(slot):
    slot_name = normalize_slot(slot)
    path = SAVES_DIR / f"{slot_name}.json"
    if path.exists():
        path.unlink()
        return True
    return False


def list_saves():
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(SAVES_DIR.glob("*.json"))
    results = []
    for file in files:
        if file.name == "achievements.json":
            continue
        try:
            with file.open("r", encoding="utf-8") as f:
                data = json.load(f)
            player = data.get("player", {})
            results.append({
                "slot": file.stem,
                "name": player.get("name", "Unknown"),
                "class_name": player.get("class_name", "Unknown"),
                "level": player.get("level", 1),
                "location": player.get("location", "unknown"),
                "timestamp": data.get("_timestamp", 0),
                "ending": data.get("ending"),
                "difficulty": player.get("difficulty", "normal"),
            })
        except (json.JSONDecodeError, OSError):
            results.append({
                "slot": file.stem,
                "name": "Corrupted",
                "class_name": "?",
                "level": 0,
                "location": "?",
                "timestamp": 0,
                "ending": None,
                "difficulty": "?",
            })
    return results


def load_achievements():
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    if not ACHIEVEMENTS_FILE.exists():
        return {}
    try:
        with ACHIEVEMENTS_FILE.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def save_achievements(achievements):
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with ACHIEVEMENTS_FILE.open("w", encoding="utf-8") as f:
            json.dump(achievements, f, indent=2)
    except (OSError, TypeError):
        pass


ACHIEVEMENT_DEFS = {
    "first_victory": "First Victory - Win your first combat",
    "hero_ending": "Hero Ending - Return the Moon Relic to the priest",
    "greed_ending": "Greed Ending - Sell the Moon Relic to Captain Vex",
    "power_ending": "Power Ending - Use the Moon Relic for yourself",
    "no_death_run": "No Death Run - Complete the game without dying",
    "goblin_chief": "Goblin Slayer - Defeat the Goblin Chief",
    "cellar_found": "Hidden Depths - Discover the Watchtower Cellar",
    "all_rooms": "Explorer - Visit every room",
    "level_5": "Veteran - Reach level 5",
    "level_10": "Champion - Reach level 10",
    "rich": "Hoarder - Accumulate 100 gold",
    "cleanse_ending": "Cleanse Ending - Lay the Moon Relic to rest with the Hermit",
    "spider_hunter": "Spider Hunter - Clear the hollow and claim the bounty",
    "reforged": "Master at Arms - Reforge a weapon at the smithy",
    "troll_slayer": "Troll Slayer - Defeat the Cave Troll",
    "mire_king": "Kingslayer - Defeat Vorlag, the Drowned King",
    "crown_bearer": "Crown Bearer - Decide the fate of the Rusted Crown",
    "moonforged": "Moonforged - Draw the Moon Blade from the moonwell",
    "frost_warden": "Warden's Bane - Defeat the Frost Warden",
}
