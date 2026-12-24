import { CLASSES, ITEMS, MONSTERS, ROOMS, SKILLS } from './engine/content';
import { statsOf } from './engine/engine';
import type { ClassId, Slot, State } from './engine/types';

export interface Slotted { v: 3; at: number; state: State }
export interface Store { getItem(k: string): string | null; setItem(k: string, v: string): void; removeItem(k: string): void }
export const SLOTS = ['auto', '1', '2', '3'] as const;
export type SlotId = (typeof SLOTS)[number];

export class SaveError extends Error {}
const need: (ok: unknown, why: string) => asserts ok = (ok, why) => { if (!ok) throw new SaveError(why); };
const isObj = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object' && !Array.isArray(x);
const isInt = (x: unknown, lo: number, hi: number): x is number => typeof x === 'number' && Number.isInteger(x) && x >= lo && x <= hi;
const ids = (x: unknown, table: Record<string, unknown>, what: string): string[] => {
  need(Array.isArray(x) && x.length < 1000 && x.every((i) => typeof i === 'string' && Object.hasOwn(table, i)), `The ${what} in this save are not from this game.`);
  return x as string[];
};
const counts = (x: unknown, table: Record<string, unknown>, what: string) => {
  need(isObj(x) && Object.entries(x).every(([k, v]) => Object.hasOwn(table, k) && isInt(v, 0, 1e6)), `The ${what} in this save are damaged.`);
};

/** Checks everything before anything is replaced, so a bad file can never damage the game in progress. */
export function validate(raw: unknown): State {
  need(isObj(raw), 'This is not a save file.');
  need(raw.v === 3, 'This save is from an unknown version.');
  const s = raw as unknown as State; const p = s.player as unknown;
  need(isObj(p), 'This save has no hero.');
  const pl = s.player;
  need(typeof pl.name === 'string' && pl.name.length <= 40, 'The hero has no readable name.');
  need(typeof pl.cls === 'string' && Object.hasOwn(CLASSES, pl.cls), 'The hero has an unknown calling.');
  need(['story', 'normal', 'hard'].includes(pl.difficulty), 'The difficulty is unknown.');
  need(isInt(pl.level, 1, 99) && isInt(pl.xp, 0, 1e9) && isInt(pl.hp, 0, 1e5) && isInt(pl.mana, 0, 1e5) && isInt(pl.gold, 0, 1e9), "The hero's numbers are damaged.");
  need([pl.charge, pl.transform, pl.blessing, pl.rations].every((n) => isInt(n, 0, 1000)), "The hero's numbers are damaged.");
  ids(pl.inventory, ITEMS, 'items'); ids(pl.spells, SKILLS, 'spells');
  for (const slot of ['weapon', 'armor', 'accessory'] as Slot[]) need(pl[slot] === null || ITEMS[pl[slot]!]?.slot === slot, 'The equipment in this save is damaged.');
  counts(pl.casts, SKILLS, 'spells'); counts(pl.reforged, ITEMS, 'weapons');
  need(isObj(pl.statuses) && isObj(pl.cooldowns), 'The hero is damaged.');
  need(typeof s.location === 'string' && Object.hasOwn(ROOMS, s.location), 'This save is somewhere that does not exist.');
  need(s.previous === null || (typeof s.previous === 'string' && Object.hasOwn(ROOMS, s.previous)), 'This save is somewhere that does not exist.');
  ids(s.visited, ROOMS, 'places');
  need(isObj(s.roomItems) && isObj(s.roomEnemies), 'The world in this save is damaged.');
  for (const id of Object.keys(ROOMS)) { ids(s.roomItems[id], ITEMS, 'items'); ids(s.roomEnemies[id], MONSTERS, 'creatures'); }
  need(Array.isArray(s.enemies) && s.enemies.every((e) => isObj(e) && Object.hasOwn(MONSTERS, e.id) && isInt(e.hp, 1, 1e5) && isInt(e.maxHp, 1, 1e5) && isObj(e.statuses)), 'The fight in this save is damaged.');
  need(isObj(s.flags) && Array.isArray(s.notes) && s.notes.every((n) => typeof n === 'string') && isObj(s.tally) && isObj(s.spoils) && typeof s.rng === 'number', 'This save is damaged.');
  return structuredClone(s);
}

/** Converts a save from the original Python game. */
export function fromLegacy(raw: unknown): State {
  need(isObj(raw) && isObj(raw.player), 'This is not a save file.');
  const o = raw.player as Record<string, unknown>;
  const f = (isObj(o.flags) ? o.flags : {}) as Record<string, unknown>;
  const cls = String(o.class_name).toLowerCase() as ClassId;
  need(Object.hasOwn(CLASSES, cls), 'The hero has an unknown calling.');
  const known = (x: unknown, t: Record<string, unknown>) => (Array.isArray(x) ? x.filter((i): i is string => typeof i === 'string' && Object.hasOwn(t, i)) : []);
  const num = (x: unknown, d: number) => (typeof x === 'number' && Number.isFinite(x) ? Math.max(0, Math.round(x)) : d);
  const inventory = known(o.inventory, ITEMS);
  const visited = known(o.rooms_visited, ROOMS);
  const location = typeof o.location === 'string' && Object.hasOwn(ROOMS, o.location) ? o.location : 'village_square';
  if (!visited.includes('village_square')) visited.unshift('village_square');
  if (!visited.includes(location)) visited.push(location);
  const world = [raw.room_states, raw.rooms, raw.world].find(isObj) as Record<string, Record<string, unknown>> | undefined;
  const roomList = (id: string, key: string, table: Record<string, unknown>, fallback: string[]) =>
    world?.[id] && Array.isArray(world[id][key]) ? known(world[id][key], table) : visited.includes(id) ? [] : [...fallback];
  const equipped = (slot: Slot) => {
    const id = o[slot];
    if (typeof id !== 'string' || ITEMS[id]?.slot !== slot) return null;
    // The old game kept worn items in the bag as well.
    const i = inventory.indexOf(id); if (i >= 0) inventory.splice(i, 1);
    return id;
  };
  const revealed = JSON.stringify(f.revealed_exits ?? {});
  const state: State = {
    v: 3, rng: (Math.random() * 2 ** 31) | 0,
    player: {
      name: String(o.name ?? 'Wanderer').slice(0, 40), cls, difficulty: (['story', 'normal', 'hard'] as const).find((d) => d === String(o.difficulty ?? raw.difficulty).toLowerCase()) ?? 'normal',
      level: Math.min(99, Math.max(1, num(o.level, 1))), xp: num(o.xp, 0), hp: Math.max(1, num(o.hp, 1)), mana: num(o.mana, 0), gold: num(o.gold, 0),
      weapon: equipped('weapon'), armor: equipped('armor'), accessory: equipped('accessory'), inventory,
      spells: known(o.spells, SKILLS), casts: isObj(o.spell_casts) ? Object.fromEntries(Object.entries(o.spell_casts).filter(([k]) => Object.hasOwn(SKILLS, k)).map(([k, v]) => [k, num(v, 0)])) : {},
      reforged: {}, statuses: {}, cooldowns: {}, charge: 0, transform: 0, blessing: Math.min(3, num(f.blessing_active, 0)), rations: 3,
    },
    location, previous: null, visited,
    roomItems: Object.fromEntries(Object.entries(ROOMS).map(([id, r]) => [id, roomList(id, 'items', ITEMS, r.items)])),
    roomEnemies: Object.fromEntries(Object.entries(ROOMS).map(([id, r]) => [id, roomList(id, 'enemy_ids', MONSTERS, r.enemy_ids)])),
    enemies: [], encounter: null, nextUid: 1, itemUsed: false, round: 0, tookHit: false, spoils: { xp: 0, gold: 0, loot: [], foes: [] },
    flags: {
      questStarted: !!f.quest_started, hasMoonKey: !!f.moon_key_found || inventory.includes('moon_key'), relicFound: !!f.relic_found || inventory.includes('moon_relic'),
      bridgeOpen: !!f.bridge_shortcut_open, cellarFound: revealed.includes('watchtower') || visited.includes('watchtower_cellar'),
      spidersCleared: !!f.spiders_cleared, spiderBounty: !!f.spider_bounty_paid, mireQuest: !!f.mire_quest_started, mapKnown: inventory.includes('old_map'),
      ...(f.crown_given === 'witch' || f.crown_given === 'priest' ? { crownGiven: f.crown_given } : {}),
      moonBlade: !!f.moon_blade_forged || inventory.includes('moon_blade') || o.weapon === 'moon_blade',
    },
    notes: Array.isArray(f.journal_discovered) ? f.journal_discovered.filter((n): n is string => typeof n === 'string').slice(0, 60) : [],
    ending: null, tally: { slain: num(o.enemies_defeated, 0), gold: num(o.gold_collected, 0), deaths: num(o.deaths, 0), actions: num(o.actions_taken, 0), seconds: 0 },
  };
  for (const e of ['warden', 'king'] as const) {
    const room = e === 'warden' ? 'frostfall_depths' : 'crypt_depths';
    if (!state.roomEnemies[room].length) state.flags[e === 'warden' ? 'wardenSlain' : 'kingSlain'] = true;
  }
  // Never strand a hero: if the key was lost to the old flee bug, its bearer returns.
  if (!state.flags.hasMoonKey && !state.roomEnemies.goblin_nest.length) state.roomEnemies.goblin_nest = [...ROOMS.goblin_nest.enemy_ids];
  const st = statsOf(state.player);
  state.player.hp = Math.min(state.player.hp, st.maxHp); state.player.mana = Math.min(state.player.mana, st.maxMana);
  return validate(state);
}

export function parse(text: string): State {
  let raw: unknown;
  try { raw = JSON.parse(text); } catch { throw new SaveError('This file is not readable as a save.'); }
  if (isObj(raw) && isObj(raw.state)) return validate(raw.state);
  if (isObj(raw) && raw.v === 3) return validate(raw);
  return fromLegacy(raw);
}

export class Saves {
  constructor(private store: Store) {}
  private key = (id: string) => `dma.save.${id}`;
  write(id: SlotId, state: State): boolean {
    try { this.store.setItem(this.key(id), JSON.stringify({ v: 3, at: Date.now(), state } satisfies Slotted)); return true; } catch { return false; }
  }
  read(id: SlotId): Slotted | null {
    const t = this.store.getItem(this.key(id));
    if (!t) return null;
    try { const o = JSON.parse(t); return { v: 3, at: Number(o.at) || 0, state: validate(o.state) }; } catch { return null; }
  }
  clear(id: SlotId) { this.store.removeItem(this.key(id)); }
  achievements(): string[] {
    try { const a = JSON.parse(this.store.getItem('dma.achievements') ?? '[]'); return Array.isArray(a) ? a.filter((x) => typeof x === 'string') : []; } catch { return []; }
  }
  setAchievements(a: Iterable<string>) { try { this.store.setItem('dma.achievements', JSON.stringify([...a])); } catch { /* storage full */ } }
}
