export type ClassId = 'warrior' | 'rogue' | 'mage';
export type Difficulty = 'story' | 'normal' | 'hard';
export type Dir = 'north' | 'south' | 'east' | 'west';
export type Slot = 'weapon' | 'armor' | 'accessory';
export type Status =
  | 'guard' | 'shielded' | 'focused' | 'regen' | 'evasive'
  | 'poisoned' | 'burning' | 'weakened' | 'chilled' | 'stunned';
export type Statuses = Partial<Record<Status, number>>;
export type EndingId = 'hero' | 'greed' | 'power' | 'cleanse' | 'defeat';
export type Element = 'steel' | 'fire' | 'frost' | 'lightning' | 'shadow' | 'holy' | 'arcane' | 'poison';

export interface Item {
  name: string; type: 'consumable' | 'equipment' | 'quest' | 'loot'; rarity: string; description: string;
  price?: number; value?: number; slot?: Slot; heal?: number; mana_restore?: number;
  effect?: 'escape' | 'damage' | 'poison_enemy' | 'cure'; damage?: number[];
  attack_bonus?: number; hp_bonus?: number; mana_bonus?: number; defense_bonus?: number;
  crit_bonus?: number; dodge_bonus?: number;
}
export interface Room {
  name: string; description: string; region: string; safe?: boolean;
  exits: Partial<Record<Dir, string>>; hidden_exits?: Partial<Record<Dir, string>>;
  exit_requirements?: Partial<Record<Dir, string>>;
  items: string[]; npc_id: string | null; enemy_ids: string[]; event_chance: number; random_monsters: string[];
}
export interface Monster {
  name: string; description: string; hp: number; attack: number; gold_drop: number[]; loot_table: string[];
  xp_reward: number; skill_name: string; skill_chance: number; skill_damage_bonus: number; skill_heal: number;
  ai_tag: string; skill_cooldown: number; telegraph?: boolean; defense?: number; dodge?: number; accuracy?: number;
  crit_chance?: number; enrage_threshold?: number; enrage_bonus?: number; guaranteed_drop?: string;
  drop_message?: string; inflicts?: [Status, number];
}
export interface DialogueOption { key: string; label: string; response: string; effect?: string; spell?: string }
export interface Npc { name: string; dialogue: string; shop: string[] }

export type IntentKind = 'attack' | 'skill' | 'windup' | 'heavy' | 'heal' | 'stunned';
export interface Enemy {
  uid: number; id: string; name: string; hp: number; maxHp: number; attack: number;
  cd: number; winding: boolean; enraged: boolean; statuses: Statuses; intent: IntentKind; xp: number;
}
export interface Player {
  name: string; cls: ClassId; difficulty: Difficulty; level: number; xp: number;
  hp: number; mana: number; gold: number; inventory: string[];
  weapon: string | null; armor: string | null; accessory: string | null;
  spells: string[]; casts: Record<string, number>; reforged: Record<string, number>;
  statuses: Statuses; cooldowns: Record<string, number>; charge: number; transform: number;
  blessing: number; rations: number;
}
export interface Flags {
  questStarted?: boolean; hasMoonKey?: boolean; relicFound?: boolean; bridgeOpen?: boolean; cellarFound?: boolean;
  spidersCleared?: boolean; spiderBounty?: boolean; mireQuest?: boolean; crownGiven?: 'witch' | 'priest';
  moonBlade?: boolean; wardenSlain?: boolean; kingSlain?: boolean; discount?: boolean; haggledAt?: number; mapKnown?: boolean;
}
export interface State {
  v: 3; rng: number; player: Player; location: string; previous: string | null; visited: string[];
  roomItems: Record<string, string[]>; roomEnemies: Record<string, string[]>;
  enemies: Enemy[]; encounter: 'room' | 'random' | null; nextUid: number; itemUsed: boolean; round: number; tookHit: boolean;
  spoils: { xp: number; gold: number; loot: string[]; foes: string[] };
  flags: Flags; notes: string[]; ending: EndingId | null;
  tally: { slain: number; gold: number; deaths: number; actions: number; seconds: number };
}

export type Who = 'player' | number;
export type GameEvent =
  | { t: 'room'; id: string; first: boolean }
  | { t: 'say'; text: string; speaker?: string; tone?: 'story' | 'good' | 'bad' | 'info' }
  | { t: 'encounter'; enemies: number[]; boss: boolean; ambush: boolean }
  | { t: 'cast'; from: Who; skill: string; name: string; element: Element; targets: Who[] }
  | { t: 'strike'; from: Who; to: Who; amount: number; crit: boolean; heavy: boolean; blocked: boolean; element: Element; hp: number }
  | { t: 'miss'; from: Who; to: Who }
  | { t: 'heal'; who: Who; amount: number; hp: number }
  | { t: 'mana'; amount: number; mana: number }
  | { t: 'status'; who: Who; status: Status; turns: number }
  | { t: 'dot'; who: Who; status: Status; amount: number; hp: number }
  | { t: 'windup'; who: number; name: string }
  | { t: 'interrupt'; who: number }
  | { t: 'enrage'; who: number }
  | { t: 'death'; who: Who }
  | { t: 'charged' }
  | { t: 'transform' } | { t: 'revert' }
  | { t: 'flee'; ok: boolean }
  | { t: 'victory'; xp: number; gold: number; loot: string[]; foes: string[]; flawless: boolean; boss: boolean }
  | { t: 'levelup'; level: number; gains: string[]; unlocks: string[] }
  | { t: 'mastery'; skill: string; rank: number }
  | { t: 'item'; id: string } | { t: 'lost'; id: string }
  | { t: 'gold'; amount: number }
  | { t: 'reveal'; dir: Dir; to: string }
  | { t: 'shop' }
  | { t: 'rest'; safe: boolean }
  | { t: 'turn' }
  | { t: 'achievement'; id: string }
  | { t: 'ending'; id: EndingId };
