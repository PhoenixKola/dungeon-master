from dataclasses import dataclass, field


@dataclass
class Player:
    name: str
    class_name: str
    hp: int
    max_hp: int
    attack: int
    gold: int
    mana: int = 0
    max_mana: int = 0
    level: int = 1
    xp: int = 0
    next_xp: int = 25
    inventory: list[str] = field(default_factory=list)
    location: str = "village_square"
    flags: dict = field(default_factory=dict)
    spells: list[str] = field(default_factory=list)
    weapon: str | None = None
    armor: str | None = None
    accessory: str | None = None
    defense: int = 0
    crit_chance: float = 0.05
    crit_mult: float = 1.5
    dodge: float = 0.0
    accuracy: float = 0.9
    status_effects: dict = field(default_factory=dict)
    actions_taken: int = 0
    enemies_defeated: int = 0
    gold_collected: int = 0
    rooms_visited: list[str] = field(default_factory=list)
    deaths: int = 0
    difficulty: str = "normal"
    spell_casts: dict = field(default_factory=dict)
    rest_charges: int = 3
    ability_cooldown: int = 0
    charge: int = 0
    transform_turns: int = 0

    def to_dict(self):
        return {
            "name": self.name,
            "class_name": self.class_name,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "attack": self.attack,
            "gold": self.gold,
            "mana": self.mana,
            "max_mana": self.max_mana,
            "level": self.level,
            "xp": self.xp,
            "next_xp": self.next_xp,
            "inventory": self.inventory,
            "location": self.location,
            "flags": self.flags,
            "spells": self.spells,
            "weapon": self.weapon,
            "armor": self.armor,
            "accessory": self.accessory,
            "defense": self.defense,
            "crit_chance": self.crit_chance,
            "crit_mult": self.crit_mult,
            "dodge": self.dodge,
            "accuracy": self.accuracy,
            "status_effects": self.status_effects,
            "actions_taken": self.actions_taken,
            "enemies_defeated": self.enemies_defeated,
            "gold_collected": self.gold_collected,
            "rooms_visited": self.rooms_visited,
            "deaths": self.deaths,
            "difficulty": self.difficulty,
            "spell_casts": self.spell_casts,
            "rest_charges": self.rest_charges,
            "ability_cooldown": self.ability_cooldown,
            "charge": self.charge,
            "transform_turns": self.transform_turns,
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            name=data["name"],
            class_name=data["class_name"],
            hp=data["hp"],
            max_hp=data["max_hp"],
            attack=data["attack"],
            gold=data["gold"],
            mana=data.get("mana", 0),
            max_mana=data.get("max_mana", 0),
            level=data.get("level", 1),
            xp=data.get("xp", 0),
            next_xp=data.get("next_xp", 25),
            inventory=data.get("inventory", []),
            location=data.get("location", "village_square"),
            flags=data.get("flags", {}),
            spells=data.get("spells", []),
            weapon=data.get("weapon"),
            armor=data.get("armor"),
            accessory=data.get("accessory"),
            defense=data.get("defense", 0),
            crit_chance=data.get("crit_chance", 0.05),
            crit_mult=data.get("crit_mult", 1.5),
            dodge=data.get("dodge", 0.0),
            accuracy=data.get("accuracy", 0.9),
            status_effects=data.get("status_effects", {}),
            actions_taken=data.get("actions_taken", 0),
            enemies_defeated=data.get("enemies_defeated", 0),
            gold_collected=data.get("gold_collected", 0),
            rooms_visited=data.get("rooms_visited", []),
            deaths=data.get("deaths", 0),
            difficulty=data.get("difficulty", "normal"),
            spell_casts=data.get("spell_casts", {}),
            rest_charges=data.get("rest_charges", 3),
            ability_cooldown=data.get("ability_cooldown", 0),
            charge=data.get("charge", 0),
            transform_turns=data.get("transform_turns", 0),
        )


@dataclass
class MonsterState:
    monster_id: str
    name: str
    hp: int
    max_hp: int
    attack: int
    gold_drop: list[int]
    loot_table: list[str]
    xp_reward: int = 5
    skill_name: str | None = None
    skill_chance: float = 0.0
    skill_damage_bonus: int = 0
    skill_heal: int = 0
    ai_tag: str = "normal"
    defense: int = 0
    crit_chance: float = 0.03
    crit_mult: float = 1.5
    dodge: float = 0.0
    accuracy: float = 0.85
    skill_cooldown: int = 0      # data: min turns between skills
    telegraph: bool = False      # data: heavy attacks are wound up a turn ahead
    enrage_threshold: float = 0.0  # data: hp fraction that triggers enrage (0 = never)
    enrage_bonus: int = 0        # data: attack gained when enraged
    # --- runtime state (persisted so mid-fight saves are faithful) ---
    skill_cd: int = 0            # remaining cooldown
    wind_up: int = 0            # >0 means telegraphing a heavy hit next turn
    enraged: bool = False
    status_effects: dict = field(default_factory=dict)
    intent: str = ""

    def to_dict(self):
        return {
            "monster_id": self.monster_id,
            "name": self.name,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "attack": self.attack,
            "gold_drop": self.gold_drop,
            "loot_table": self.loot_table,
            "xp_reward": self.xp_reward,
            "skill_name": self.skill_name,
            "skill_chance": self.skill_chance,
            "skill_damage_bonus": self.skill_damage_bonus,
            "skill_heal": self.skill_heal,
            "ai_tag": self.ai_tag,
            "defense": self.defense,
            "crit_chance": self.crit_chance,
            "crit_mult": self.crit_mult,
            "dodge": self.dodge,
            "accuracy": self.accuracy,
            "skill_cooldown": self.skill_cooldown,
            "telegraph": self.telegraph,
            "enrage_threshold": self.enrage_threshold,
            "enrage_bonus": self.enrage_bonus,
            "skill_cd": self.skill_cd,
            "wind_up": self.wind_up,
            "enraged": self.enraged,
            "status_effects": self.status_effects,
            "intent": self.intent,
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            monster_id=data["monster_id"],
            name=data["name"],
            hp=data["hp"],
            max_hp=data["max_hp"],
            attack=data["attack"],
            gold_drop=data.get("gold_drop", [0, 0]),
            loot_table=data.get("loot_table", []),
            xp_reward=data.get("xp_reward", 5),
            skill_name=data.get("skill_name"),
            skill_chance=data.get("skill_chance", 0.0),
            skill_damage_bonus=data.get("skill_damage_bonus", 0),
            skill_heal=data.get("skill_heal", 0),
            ai_tag=data.get("ai_tag", "normal"),
            defense=data.get("defense", 0),
            crit_chance=data.get("crit_chance", 0.03),
            crit_mult=data.get("crit_mult", 1.5),
            dodge=data.get("dodge", 0.0),
            accuracy=data.get("accuracy", 0.85),
            skill_cooldown=data.get("skill_cooldown", 0),
            telegraph=data.get("telegraph", False),
            enrage_threshold=data.get("enrage_threshold", 0.0),
            enrage_bonus=data.get("enrage_bonus", 0),
            skill_cd=data.get("skill_cd", 0),
            wind_up=data.get("wind_up", 0),
            enraged=data.get("enraged", False),
            status_effects=data.get("status_effects", {}),
            intent=data.get("intent", ""),
        )
