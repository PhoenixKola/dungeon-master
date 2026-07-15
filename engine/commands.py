DIRECTION_ALIASES = {
    "n": "north", "s": "south", "e": "east", "w": "west",
    "north": "north", "south": "south", "east": "east", "west": "west",
    "up": "north", "down": "south", "left": "west", "right": "east",
}

MOVE_VERBS = {"go", "walk", "move", "travel", "head"}
TAKE_VERBS = {"take", "get", "grab", "pick"}
USE_VERBS = {"use", "drink", "consume", "eat"}
EQUIP_VERBS = {"equip", "wear", "wield", "put"}
EXAMINE_VERBS = {"examine", "inspect", "look at", "check"}
TALK_VERBS = {"talk", "speak", "chat"}
ATTACK_VERBS = {"attack", "hit", "strike", "fight", "slash"}


def parse_command(raw_input):
    text = raw_input.strip()
    if not text:
        return None, None, None
    lower = text.lower()
    parts = lower.split()
    cmd = parts[0]
    rest = " ".join(parts[1:]) if len(parts) > 1 else ""

    if lower in DIRECTION_ALIASES:
        return "move", DIRECTION_ALIASES[lower], None

    if cmd in MOVE_VERBS:
        direction = rest.strip()
        if direction in DIRECTION_ALIASES:
            return "move", DIRECTION_ALIASES[direction], None
        return "move", direction, None

    if cmd in TAKE_VERBS:
        target = rest
        if target.startswith("up "):
            target = target[3:]
        return "take", target, None

    if cmd in USE_VERBS:
        return "use", rest, None

    if cmd in EQUIP_VERBS:
        return "equip", rest, None

    if cmd in EXAMINE_VERBS:
        return "examine", rest, None

    if cmd in TALK_VERBS:
        target = rest
        if target.startswith("to "):
            target = target[3:]
        return "talk", target, None

    if cmd in ATTACK_VERBS:
        return "attack", rest, None

    if cmd == "defend" or cmd == "block":
        return "defend", None, None

    if cmd == "ability":
        return "ability", rest, None

    if cmd == "cast":
        if not rest:
            return "spellbook", None, None
        spell_parts = rest.split()
        spell = spell_parts[0]
        target = " ".join(spell_parts[1:]) if len(spell_parts) > 1 else None
        return "cast", spell, target

    if cmd == "run" or lower == "flee" or lower == "escape":
        return "run", None, None

    if cmd == "buy" or cmd == "purchase":
        return "buy", rest, None

    if cmd in {"sell", "vendor"}:
        return "sell", rest, None

    if cmd == "choose" or cmd == "select":
        return "choose", rest, None

    if lower in {"look", "l"}:
        return "look", None, None

    if lower == "search":
        return "search", None, None

    if lower in {"inventory", "i", "inv"}:
        return "inventory", None, None

    if lower in {"stats", "stat", "character", "char"}:
        return "stats", None, None

    if lower in {"journal", "quest", "quests", "log"}:
        return "journal", None, None

    if lower in {"options", "dialogue", "dialog"}:
        return "options", None, None

    if lower in {"shop", "store", "trade"}:
        return "shop", None, None

    if lower == "help" or lower == "?":
        return "help", None, None

    if lower == "hint" or lower == "hints":
        return "hint", None, None

    if lower in {"rest", "camp"}:
        return "rest", None, None

    if lower in {"quit", "exit"}:
        return "quit", None, None

    if lower in {"slots", "saves"}:
        return "slots", None, None

    if cmd == "save":
        return "save", rest or "save1", None

    if cmd == "load":
        return "load", rest or "save1", None

    if cmd == "drop":
        return "drop", rest, None

    for verb in EXAMINE_VERBS:
        if lower.startswith(verb + " "):
            return "examine", lower[len(verb) + 1:], None

    if len(parts) >= 2 and parts[0] == "pick" and parts[1] == "up":
        return "take", " ".join(parts[2:]), None

    return "unknown", text, None
