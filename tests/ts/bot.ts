import { ITEMS, MONSTERS, ROOMS, SKILLS } from '../../src/engine/content';
import { Game, manaCost } from '../../src/engine/engine';
import type { ClassId, Difficulty, EndingId, GameEvent, Slot } from '../../src/engine/types';

export type Style = 'smart' | 'masher';
const HEALS = ['greater_potion', 'potion', 'elixir', 'witchbloom', 'forest_herb'];
const MANA = ['greater_mana_tonic', 'mana_tonic', 'elixir'];

export function fightTurn(g: Game, style: Style): GameEvent[] {
  const p = g.p; const st = g.stats;
  if (style === 'masher') return g.attack();
  const foes = [...g.s.enemies].sort((a, b) => a.hp - b.hp);
  const weak = foes[0];
  const heavy = foes.find((e) => e.intent === 'heavy' || e.intent === 'windup');
  const ready = (id: string) => !g.skillBlocked(id);
  if (g.canTransform()) return g.transform();
  if (!g.s.itemUsed) {
    if (p.hp < st.maxHp * 0.45) { const h = HEALS.find((i) => !g.useBlocked(i)); if (h) return g.use(h); }
    if (p.cls === 'mage' && p.mana < 5) { const m = MANA.find((i) => !g.useBlocked(i)); if (m) return g.use(m); }
    const bomb = ['fire_bomb', 'venom_vial', 'throwing_knife'].find((i) => !g.useBlocked(i));
    if (bomb && g.isBossFight) return g.use(bomb, weak.uid);
  }
  if (heavy) {
    for (const id of ['shield_bash', 'frost_shard']) if (ready(id)) return g.skill(id, heavy.uid);
    if (heavy.intent === 'heavy') return ready('vanish') ? g.skill('vanish') : g.defend();
  }
  if (p.hp < st.maxHp * 0.5) for (const id of ['second_wind', 'heal', 'life_drain']) if (ready(id)) return g.skill(id, weak.uid);
  const order = foes.length > 1
    ? ['shield_wall', 'cleave', 'fan_of_knives', 'chain_lightning', 'backstab', 'venom_strike', 'frost_shard', 'firebolt', 'ignite']
    : ['arcane_focus', 'shield_wall', 'backstab', 'venom_strike', 'shield_bash', 'cleave', 'frost_shard', 'firebolt', 'ignite'];
  for (const id of order) if (ready(id) && (!SKILLS[id].mana || p.mana >= manaCost(p, SKILLS[id]))) return g.skill(id, weak.uid);
  return g.attack(weak.uid);
}

export function fight(g: Game, style: Style = 'smart'): boolean {
  for (let i = 0; g.inCombat && !g.s.ending; i++) {
    if (i > 400) throw new Error(`fight never ended: ${JSON.stringify(g.s.enemies)}`);
    fightTurn(g, style);
  }
  return g.s.ending !== 'defeat';
}

const worth = (g: Game, id: string) => {
  const i = ITEMS[id]; const mage = g.p.cls === 'mage';
  return (i.attack_bonus ?? 0) * (mage ? 0.6 : 2) + (i.defense_bonus ?? 0) * 3 + (i.hp_bonus ?? 0) * 0.4 + (mage ? (i.mana_bonus ?? 0) * 0.7 : 0)
    + (i.crit_bonus ?? 0) * 20 + (i.dodge_bonus ?? 0) * 25 + (mage && id === 'arcane_staff' ? 3 : 0);
};
export function dress(g: Game) {
  for (const id of [...g.p.inventory]) {
    const slot = ITEMS[id].slot as Slot | undefined;
    if (!slot) continue;
    const cur = g.p[slot];
    if (!cur || worth(g, id) > worth(g, cur)) g.equip(id);
  }
}
function shop(g: Game) {
  for (const id of [...g.p.inventory]) if (ITEMS[id].type === 'loot' || (ITEMS[id].slot && worth(g, id) <= worth(g, g.p[ITEMS[id].slot!] ?? id))) g.sell(id);
  const gear = g.shop.filter((id) => ITEMS[id].slot && g.price(id) <= g.p.gold)
    .map((id) => ({ id, up: worth(g, id) - (g.p[ITEMS[id].slot!] ? worth(g, g.p[ITEMS[id].slot!]!) : 0) })).sort((a, b) => b.up - a.up);
  if (gear[0]?.up > 1) { g.buy(gear[0].id); dress(g); }
  const heal = g.shop.includes('greater_potion') ? 'greater_potion' : 'potion';
  while (g.shop.includes(heal) && g.p.gold >= g.price(heal) && g.p.inventory.filter((i) => HEALS.includes(i)).length < 5) g.buy(heal);
}
function settle(g: Game, style: Style) {
  if (g.inCombat && !fight(g, style)) return;
  dress(g);
  for (const id of [...g.items]) if (id !== 'moon_relic') g.take(id);
  if (g.secretHere()) g.search();
  if (g.shop.length) shop(g);
  if (g.p.hp < g.stats.maxHp * 0.7 || (g.p.cls === 'mage' && g.p.mana < g.stats.maxMana * 0.5)) { g.rest(); if (g.inCombat) fight(g, style); }
}
export function travel(g: Game, to: string, style: Style = 'smart') {
  for (let i = 0; g.s.location !== to && !g.s.ending; i++) {
    if (i > 80) throw new Error(`cannot reach ${to} from ${g.s.location}`);
    const path = g.route(to) ?? explore(g, to);
    if (!path?.length) throw new Error(`no way to ${to} from ${g.s.location}`);
    g.move(path[0]);
    settle(g, style);
  }
}
/** Breadth-first over the true map, ignoring what has been visited. */
function explore(g: Game, to: string) {
  const seen = new Set([g.s.location]); const q = [{ id: g.s.location, path: [] as ReturnType<Game['exits']>[number]['dir'][] }];
  while (q.length) {
    const { id, path } = q.shift()!;
    if (id === to) return path;
    for (const e of g.exits(id)) if (!e.locked && !seen.has(e.to)) { seen.add(e.to); q.push({ id: e.to, path: [...path, e.dir] }); }
  }
  return null;
}
function refresh(g: Game, style: Style) {
  if (g.p.hp >= g.stats.maxHp * 0.95 && g.p.rations === 3) return;
  const safe = Object.keys(ROOMS).filter((id) => ROOMS[id].safe && g.s.visited.includes(id));
  const near = safe.map((id) => ({ id, n: g.route(id)?.length ?? 99 })).sort((a, b) => a.n - b.n)[0];
  travel(g, near.id, style);
  if (!g.s.ending) g.rest();
}
export const talk = (g: Game, key: string) => g.choose(key);

export interface Report { ending: EndingId | null; level: number; actions: number; fell: string | null; slain: number }
export function playthrough(cls: ClassId, difficulty: Difficulty, seed: number, ending: EndingId, full: boolean, style: Style = 'smart', g = Game.create('Bot', cls, difficulty, seed)): { g: Game; r: Report } {
  const go = (id: string) => { if (!g.s.ending) travel(g, id, style); };
  const say = (k: string) => { if (!g.s.ending) talk(g, k); };
  say('quest');
  go('merchant_shop'); go('smithy'); go('forest_path');
  const stops = full
    ? ['misty_grove', 'spider_hollow', 'watchtower_ruins', 'watchtower_cellar', 'merchant_shop', 'old_bridge', 'abandoned_shrine', 'moonwell', 'goblin_nest', 'smithy', 'merchant_shop', 'troll_den',
      'blighted_marsh', 'witch_hut', 'drowned_causeway', 'frostfall_cave', 'smithy', 'sunken_crypt', 'frostfall_depths', 'moonwell', 'smithy', 'merchant_shop', 'crypt_depths', 'witch_hut']
    : ['abandoned_shrine', 'goblin_nest', 'merchant_shop', 'smithy'];
  for (const stop of stops) {
    if (g.s.ending) break;
    if (ROOMS[stop].enemy_ids.length) refresh(g, style);
    go(stop);
    if (g.s.ending) break;
    if (g.npcId) for (const k of ['blessing', 'teach', 'ward', 'forge_blade', 'bounty', 'reforge', 'crown']) if (g.dialogue().some((o) => o.key === k)) say(k);
    dress(g);
  }
  if (!g.s.ending) { refresh(g, style); go('ancient_chamber'); }
  if (!g.s.ending) {
    g.take('moon_relic');
    if (ending === 'power') g.use('moon_relic');
    if (ending === 'hero') { go('abandoned_shrine'); say('relic'); }
    if (ending === 'greed') { go('watchtower_ruins'); say('deal'); }
    if (ending === 'cleanse') { go('moonwell'); say('cleanse'); }
  }
  return { g, r: { ending: g.s.ending, level: g.p.level, actions: g.s.tally.actions, fell: g.s.ending === 'defeat' ? g.s.location : null, slain: g.s.tally.slain } };
}

/** A staged fight against a room's own enemies at a typical level and kit. */
export function staged(cls: ClassId, difficulty: Difficulty, seed: number, room: string, level: number, style: Style, kit: Partial<Record<Slot, string>> = {}, potions = 2): { won: boolean; rounds: number; left: number } {
  const g = Game.create('Bot', cls, difficulty, seed);
  g.p.level = level;
  g.p.spells = ['firebolt', 'heal', 'chain_lightning', 'ignite', 'frost_shard', 'life_drain', 'arcane_barrier'].slice(0, cls === 'mage' ? Math.min(7, level) : 0);
  Object.assign(g.p, kit);
  g.p.inventory = Array(potions).fill('greater_potion');
  g.p.hp = g.stats.maxHp; g.p.mana = g.stats.maxMana;
  const from = Object.entries(ROOMS).flatMap(([id, r]) => Object.entries({ ...r.exits, ...r.hidden_exits }).filter(([, t]) => t === room).map(([d]) => ({ id, d })))[0];
  g.s.location = from.id; g.s.flags = { hasMoonKey: true, cellarFound: true, bridgeOpen: true };
  g.move(from.d as 'north');
  let rounds = 0; let left = 1;
  while (g.inCombat && !g.s.ending) { fightTurn(g, style); if (g.inCombat) left = g.p.hp / g.stats.maxHp; rounds = Math.max(rounds, g.s.round); if (rounds > 300) throw new Error(`stuck in ${room} ${MONSTERS[g.s.enemies[0].id].name}`); }
  return { won: g.s.ending !== 'defeat', rounds, left };
}
