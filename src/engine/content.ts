import classesJson from '../../content/classes.json';
import dialoguesJson from '../../content/dialogues.json';
import itemsJson from '../../content/items.json';
import monstersJson from '../../content/monsters.json';
import npcsJson from '../../content/npcs.json';
import questsJson from '../../content/quests.json';
import roomsJson from '../../content/rooms.json';
import type { ClassId, DialogueOption, Dir, Element, Item, Monster, Npc, Room } from './types';

export const ROOMS = roomsJson as unknown as Record<string, Room>;
export const ITEMS = itemsJson as unknown as Record<string, Item>;
export const MONSTERS = monstersJson as unknown as Record<string, Monster>;
export const NPCS = npcsJson as Record<string, Npc>;
export const DIALOGUES = dialoguesJson as Record<string, DialogueOption[]>;
export const QUESTS = questsJson as Record<string, { title: string; intro: string; objective: string; endings: string[] }>;

export interface Unlock { perk?: string; detail?: string; spell?: string; stats?: Record<string, number> }
export interface ClassDef {
  hp: number; attack: number; gold: number; mana: number; defense: number; crit_chance: number; crit_mult: number;
  dodge: number; accuracy: number; spells: string[]; inventory: string[]; passive: string; description: string;
  level_unlocks: Record<string, Unlock>;
}
export const CLASSES = classesJson as unknown as Record<ClassId, ClassDef>;

export interface Skill {
  id: string; name: string; desc: string; target: 'enemy' | 'all' | 'self'; element: Element;
  mana?: number; cooldown?: number; cls?: ClassId; level?: number; anywhere?: boolean;
}
const list: Skill[] = [
  { id: 'shield_wall', name: 'Shield Wall', cls: 'warrior', level: 1, cooldown: 5, target: 'self', element: 'steel', desc: 'Take a third less damage for 3 rounds.' },
  { id: 'cleave', name: 'Cleave', cls: 'warrior', level: 1, cooldown: 3, target: 'all', element: 'steel', desc: 'A wide arc through every enemy. Brutal against a lone foe.' },
  { id: 'shield_bash', name: 'Shield Bash', cls: 'warrior', level: 3, cooldown: 4, target: 'enemy', element: 'steel', desc: 'Strike and stun. Breaks a wind-up.' },
  { id: 'second_wind', name: 'Second Wind', cls: 'warrior', level: 5, cooldown: 7, target: 'self', element: 'holy', desc: 'Recover a third of your health.' },
  { id: 'backstab', name: 'Backstab', cls: 'rogue', level: 1, cooldown: 4, target: 'enemy', element: 'shadow', desc: 'Double damage that never misses, often critical.' },
  { id: 'venom_strike', name: 'Venom Strike', cls: 'rogue', level: 1, cooldown: 3, target: 'enemy', element: 'poison', desc: 'A quick cut that poisons for 3 rounds.' },
  { id: 'vanish', name: 'Vanish', cls: 'rogue', level: 3, cooldown: 5, target: 'self', element: 'shadow', desc: 'Nearly untouchable this round. Your next hit is critical.' },
  { id: 'fan_of_knives', name: 'Fan of Knives', cls: 'rogue', level: 5, cooldown: 4, target: 'all', element: 'steel', desc: 'Blades for everyone.' },
  { id: 'arcane_focus', name: 'Arcane Focus', cls: 'mage', level: 1, cooldown: 5, target: 'self', element: 'arcane', desc: 'Regain 8 mana. Spells hit harder for 3 rounds.' },
  { id: 'firebolt', name: 'Firebolt', mana: 4, target: 'enemy', element: 'fire', desc: 'A lance of flame at one enemy.' },
  { id: 'heal', name: 'Heal', mana: 5, target: 'self', element: 'holy', anywhere: true, desc: 'Mend your wounds.' },
  { id: 'chain_lightning', name: 'Chain Lightning', mana: 8, target: 'all', element: 'lightning', desc: 'Lightning leaps between every enemy.' },
  { id: 'ignite', name: 'Ignite', mana: 3, target: 'enemy', element: 'fire', desc: 'Set an enemy burning for 3 rounds.' },
  { id: 'frost_shard', name: 'Frost Shard', mana: 5, target: 'enemy', element: 'frost', desc: 'Damage and chill. Chilled foes strike weaker. Breaks a wind-up.' },
  { id: 'life_drain', name: 'Life Drain', mana: 6, target: 'enemy', element: 'shadow', desc: 'Steal life from an enemy.' },
  { id: 'arcane_barrier', name: 'Arcane Barrier', mana: 4, target: 'self', element: 'arcane', desc: 'Shielded and mending for 3 rounds.' },
];
export const SKILLS: Record<string, Skill> = Object.fromEntries(list.map((s) => [s.id, s]));
export const CLASS_SKILLS = (cls: ClassId) => list.filter((s) => s.cls === cls);

export const FORMS: Record<ClassId, { name: string; blurb: string; perks: string; color: number }> = {
  warrior: { name: 'Bulwark Titan', color: 0xe8b04b, blurb: 'Stone-skinned and immovable. Blows glance off you.', perks: '+5 attack, +5 defense' },
  rogue: { name: 'Nightblade', color: 0x7fe3c0, blurb: 'You step between shadows. They cannot lay a hand on you.', perks: '+3 attack, +35% critical, +25% dodge' },
  mage: { name: 'Archmage Ascendant', color: 0xa98bff, blurb: 'The weave answers you now, and it answers cheaply.', perks: '+5 spell power, spells cost half' },
};
export const DIFFICULTY = {
  story: { hp: 0.7, attack: 0.6, gold: 1.4, loot: 1.3, xp: 1.2, label: 'Story', desc: 'Gentle combat. See the tale through.' },
  normal: { hp: 1, attack: 1, gold: 1, loot: 1, xp: 1, label: 'Normal', desc: 'Read your enemies or bleed for it.' },
  hard: { hp: 1.25, attack: 1.25, gold: 0.85, loot: 0.8, xp: 1, label: 'Hard', desc: 'Every mistake is remembered.' },
} as const;

export const OPPOSITE: Record<Dir, Dir> = { north: 'south', south: 'north', east: 'west', west: 'east' };

export const ACHIEVEMENTS: Record<string, [string, string]> = {
  first_victory: ['First Blood', 'Win your first fight'],
  hero_ending: ['The Hero', 'Return the Moon Relic to the priest'],
  greed_ending: ['The Price of Everything', 'Sell the Moon Relic to Captain Vex'],
  power_ending: ['Something Far More Dangerous', 'Claim the Moon Relic for yourself'],
  cleanse_ending: ['The Quiet Path', 'Lay the Moon Relic to rest in the well'],
  no_death_run: ['Unbroken', 'Finish the tale without falling'],
  goblin_chief: ['Goblin Slayer', 'Defeat the Goblin Chief'],
  cellar_found: ['Hidden Depths', 'Discover the watchtower cellar'],
  all_rooms: ['Cartographer', 'Visit every place in the valley'],
  level_5: ['Veteran', 'Reach level 5'],
  level_10: ['Champion', 'Reach level 10'],
  rich: ['Hoarder', 'Hold 100 gold at once'],
  spider_hunter: ['Spider Hunter', 'Clear the hollow and claim the bounty'],
  reforged: ['Master at Arms', 'Reforge a weapon at the smithy'],
  troll_slayer: ['Troll Slayer', 'Defeat the Cave Troll'],
  mire_king: ['Kingslayer', 'Defeat Vorlag, the Drowned King'],
  crown_bearer: ['Crown Bearer', 'Decide the fate of the Rusted Crown'],
  moonforged: ['Moonforged', 'Draw the Moon Blade from the moonwell'],
  frost_warden: ["Warden's Bane", 'Defeat the Frost Warden'],
};

export const ENDINGS: Record<string, { title: string; text: string }> = {
  hero: { title: 'The Hero', text: "You place the Moon Relic in the priest's hands. A calm silver light washes over the shrine, and one by one the windows of the village answer it. They will say you saved the valley from the darkness below. They will even be right." },
  greed: { title: 'The Price of Everything', text: 'Vex counts out the coin with something like respect. The village never learns what was lost, and you leave richer than any traveller has a right to be. Behind you, the moon goes on fading.' },
  power: { title: 'The Ascendant', text: 'You raise the Moon Relic in the Ancient Chamber and its light floods your veins. The wardens kneel. You leave not as a hero, but as something far more dangerous.' },
  cleanse: { title: 'The Quiet Path', text: 'The Hermit guides your hands as you lower the relic into the still pool. Its light dims gently, the curse unwound rather than claimed. No one will sing of this. But the valley sleeps soundly, and so, at last, do you.' },
  defeat: { title: 'You Have Fallen', text: 'The moon looks away.' },
};
