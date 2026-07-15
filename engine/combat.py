import random
from dataclasses import dataclass

from engine.models import MonsterState

DIFFICULTY_MULTIPLIERS = {
    "story": {"hp": 0.6, "attack": 0.5, "gold": 1.5, "loot": 1.4, "xp": 1.3},
    "normal": {"hp": 1.0, "attack": 1.0, "gold": 1.0, "loot": 1.0, "xp": 1.0},
    "hard": {"hp": 1.4, "attack": 1.3, "gold": 0.8, "loot": 0.7, "xp": 0.9},
}


def build_monster(monster_id, monster_data, difficulty="normal"):
    mult = DIFFICULTY_MULTIPLIERS.get(difficulty, DIFFICULTY_MULTIPLIERS["normal"])
    hp = max(1, int(monster_data["hp"] * mult["hp"]))
    attack = max(1, int(monster_data["attack"] * mult["attack"]))
    return MonsterState(
        monster_id=monster_id,
        name=monster_data["name"],
        hp=hp,
        max_hp=hp,
        attack=attack,
        gold_drop=monster_data.get("gold_drop", [0, 0]),
        loot_table=monster_data.get("loot_table", []),
        xp_reward=max(1, int(monster_data.get("xp_reward", 5) * mult["xp"])),
        skill_name=monster_data.get("skill_name"),
        skill_chance=monster_data.get("skill_chance", 0.0),
        skill_damage_bonus=monster_data.get("skill_damage_bonus", 0),
        skill_heal=monster_data.get("skill_heal", 0),
        ai_tag=monster_data.get("ai_tag", "normal"),
        defense=monster_data.get("defense", 0),
        crit_chance=monster_data.get("crit_chance", 0.03),
        crit_mult=monster_data.get("crit_mult", 1.5),
        dodge=monster_data.get("dodge", 0.0),
        accuracy=monster_data.get("accuracy", 0.85),
        skill_cooldown=monster_data.get("skill_cooldown", 0),
        telegraph=monster_data.get("telegraph", False),
        enrage_threshold=monster_data.get("enrage_threshold", 0.0),
        enrage_bonus=monster_data.get("enrage_bonus", 0),
    )


# --------------------------------------------------------------------------- #
#  Unified attack resolution -- one code path for player and monster strikes.
# --------------------------------------------------------------------------- #
@dataclass
class AttackResult:
    hit: bool
    crit: bool
    damage: int          # HP actually removed after defense mitigation
    raw: int = 0         # pre-defense damage (for display/analysis)


def _stat(entity, name, default):
    return getattr(entity, name, default)


def resolve_attack(attacker, defender, power=1.0, variance=0.20,
                   flat_bonus=0, guaranteed_hit=False, can_crit=True,
                   ignore_defense=0):
    """Resolve one strike from ``attacker`` against ``defender``.

    Both may be a Player or a MonsterState -- they share the stat names
    (attack, defense, crit_chance, crit_mult, dodge, accuracy). Returns an
    AttackResult. Damage is at least 1 on a hit so combat always progresses.
    """
    accuracy = _stat(attacker, "accuracy", 0.9)
    dodge = _stat(defender, "dodge", 0.0)
    raw_chance = accuracy - dodge
    # Honour a genuine 100% when the stats reach it; otherwise keep combat
    # honest with a 40%-99% band (nothing sub-perfect is ever a sure thing).
    hit_chance = 1.0 if raw_chance >= 1.0 else min(0.99, max(0.40, raw_chance))
    if not guaranteed_hit and random.random() > hit_chance:
        return AttackResult(hit=False, crit=False, damage=0, raw=0)

    base = _stat(attacker, "attack", 1) * power + flat_bonus
    low = max(1, int(base * (1 - variance)))
    high = max(low, int(base * (1 + variance)))
    raw = random.randint(low, high)

    crit = False
    if can_crit and random.random() < _stat(attacker, "crit_chance", 0.0):
        crit = True
        raw = int(raw * _stat(attacker, "crit_mult", 1.5))

    defense = max(0, _stat(defender, "defense", 0) - ignore_defense)
    damage = max(1, raw - defense)
    return AttackResult(hit=True, crit=crit, damage=damage, raw=raw)


def roll_damage(base_attack, high_bonus=2):
    low = max(1, base_attack - 1)
    high = max(low, base_attack + high_bonus)
    return random.randint(low, high)


def roll_gold(gold_range, difficulty="normal"):
    if not gold_range:
        return 0
    mult = DIFFICULTY_MULTIPLIERS.get(difficulty, DIFFICULTY_MULTIPLIERS["normal"])
    low, high = gold_range
    base = random.randint(low, high)
    return max(0, int(base * mult["gold"]))


def roll_loot(loot_table, difficulty="normal"):
    if not loot_table:
        return None
    mult = DIFFICULTY_MULTIPLIERS.get(difficulty, DIFFICULTY_MULTIPLIERS["normal"])
    chance = 0.6 * mult["loot"]
    if random.random() < chance:
        return random.choice(loot_table)
    return None


def enemy_uses_skill(enemy):
    if not enemy.skill_name:
        return False
    return random.random() < enemy.skill_chance


def generate_intent(enemy):
    # A wound-up heavy attack is the most important thing to telegraph.
    if enemy.wind_up > 0:
        skill = enemy.skill_name or "a devastating blow"
        return f"(!) {enemy.name} is winding up {skill} - brace or dodge!"
    if enemy.skill_name and enemy.skill_cd <= 0 and random.random() < enemy.skill_chance * 0.8:
        if enemy.skill_heal > 0 and enemy.hp < enemy.max_hp * 0.5:
            return f"{enemy.name} seems to be gathering energy to heal."
        return f"{enemy.name} looks ready to use {enemy.skill_name}."
    intents = [
        f"{enemy.name} readies an attack.",
        f"{enemy.name} shifts aggressively.",
        f"{enemy.name} circles for an opening.",
    ]
    if enemy.ai_tag == "boss":
        intents.append(f"{enemy.name} is gathering power.")
    if enemy.ai_tag == "aggressive":
        intents.append(f"{enemy.name} snarls and lunges forward.")
    return random.choice(intents)


def decide_enemy_action(enemy):
    """Choose what an enemy does this turn and mutate its telegraph/cooldown
    state. Returns a dict the caller turns into damage/healing.

    kinds: 'heal', 'telegraph' (winds up, little/no damage now), 'heavy'
    (the released big hit or an un-telegraphed skill), 'attack' (basic).
    """
    # Release a previously telegraphed heavy attack.
    if enemy.wind_up > 0:
        enemy.wind_up = 0
        enemy.skill_cd = enemy.skill_cooldown
        return {
            "kind": "heavy",
            "power": 1.8 if enemy.ai_tag == "boss" else 1.6,
            "bonus": enemy.skill_damage_bonus,
            "skill": enemy.skill_name,
        }

    if enemy.skill_cd > 0:
        enemy.skill_cd -= 1

    skill_ready = enemy.skill_name and enemy.skill_cd <= 0 and random.random() < enemy.skill_chance
    if skill_ready:
        if enemy.skill_heal > 0 and enemy.hp < enemy.max_hp * 0.5:
            enemy.skill_cd = enemy.skill_cooldown
            return {"kind": "heal", "amount": enemy.skill_heal}
        if enemy.telegraph:
            # Wind up now; the heavy hit lands next turn.
            enemy.wind_up = 1
            return {"kind": "telegraph", "skill": enemy.skill_name}
        # Un-telegraphed skill fires immediately.
        enemy.skill_cd = enemy.skill_cooldown
        return {
            "kind": "heavy",
            "power": 1.4,
            "bonus": enemy.skill_damage_bonus,
            "skill": enemy.skill_name,
        }

    power = 1.0
    if enemy.ai_tag == "aggressive":
        power = 1.1
    elif enemy.ai_tag == "defensive":
        power = 0.9
    return {"kind": "attack", "power": power}


def check_enrage(enemy):
    """If a boss crosses its enrage threshold, apply the bonus once and return
    a message; otherwise return None."""
    if enemy.enrage_threshold <= 0 or enemy.enraged:
        return None
    if enemy.hp <= enemy.max_hp * enemy.enrage_threshold:
        enemy.enraged = True
        enemy.attack += enemy.enrage_bonus
        enemy.crit_chance = min(0.6, enemy.crit_chance + 0.1)
        return f"{enemy.name} ENRAGES, growing far more dangerous!"
    return None


def apply_status_damage(target_hp, status_effects):
    damage = 0
    messages = []
    if status_effects.get("burning", 0) > 0:
        burn_dmg = random.randint(1, 3)
        damage += burn_dmg
        status_effects["burning"] -= 1
        messages.append(f"Burning deals {burn_dmg} damage.")
        if status_effects["burning"] <= 0:
            del status_effects["burning"]
    if status_effects.get("poisoned", 0) > 0:
        poison_dmg = random.randint(2, 4)
        damage += poison_dmg
        status_effects["poisoned"] -= 1
        messages.append(f"Poison deals {poison_dmg} damage.")
        if status_effects["poisoned"] <= 0:
            del status_effects["poisoned"]
    return max(0, target_hp - damage), messages


# Status effects that simply count down each turn.
TIMED_EFFECTS = ("shielded", "focused", "weakened", "chilled", "regen", "empowered")


def tick_status_effects(status_effects):
    expired = []
    for key in list(status_effects.keys()):
        if key in TIMED_EFFECTS:
            status_effects[key] -= 1
            if status_effects[key] <= 0:
                expired.append(key)
                del status_effects[key]
    return expired
