import { ACHIEVEMENTS, CLASSES, CLASS_SKILLS, DIALOGUES, DIFFICULTY, ENDINGS, FORMS, ITEMS, MONSTERS, NPCS, ROOMS, SKILLS, type Skill } from './content';
import type {
  ClassId, DialogueOption, Difficulty, Dir, Element, EndingId, Enemy, GameEvent, Player, Slot, State, Status, Statuses, Who,
} from './types';

export const CHARGE_MAX = 100;
export const FORM_ROUNDS = 4;
export const MAX_RATIONS = 3;
export const BLESSING_FIGHTS = 3;
export const REFORGE_COSTS = [30, 60];
export const REFORGE_BONUS = 2;
export const SPELL_LESSONS: Record<string, { level: number; cost: number }> = {
  chain_lightning: { level: 2, cost: 40 }, life_drain: { level: 4, cost: 0 }, arcane_barrier: { level: 4, cost: 0 },
};
const RANKS = [6, 16];
const BOSS_ROOMS = new Set(Object.entries(ROOMS).filter(([, r]) => r.enemy_ids.some((e) => MONSTERS[e].ai_tag === 'boss')).map(([id]) => id));

export interface Stats { attack: number; defense: number; maxHp: number; maxMana: number; crit: number; critMult: number; dodge: number; accuracy: number }

export function nextXp(level: number): number {
  let n = 25;
  for (let i = 1; i < level; i++) n = Math.floor(n * 1.25);
  return n;
}

/** Stats are always derived, never stored, so equipping, forms and saves cannot drift. */
export function statsOf(p: Player): Stats {
  const c = CLASSES[p.cls];
  const up = p.level - 1;
  const s: Stats = {
    attack: c.attack + up, defense: c.defense + (p.cls === 'warrior' ? Math.floor(up / 2) : 0),
    maxHp: c.hp + up * 5, maxMana: c.mana + (c.mana ? up * 3 : 0),
    crit: c.crit_chance, critMult: c.crit_mult, dodge: c.dodge, accuracy: c.accuracy,
  };
  const key: Record<string, keyof Stats> = { attack: 'attack', defense: 'defense', max_hp: 'maxHp', max_mana: 'maxMana', crit_chance: 'crit', crit_mult: 'critMult', dodge: 'dodge', accuracy: 'accuracy' };
  for (const [lvl, u] of Object.entries(c.level_unlocks)) {
    if (Number(lvl) <= p.level) for (const [k, v] of Object.entries(u.stats ?? {})) s[key[k]] += v;
  }
  for (const id of [p.weapon, p.armor, p.accessory]) {
    if (!id) continue;
    const i = ITEMS[id];
    s.attack += i.attack_bonus ?? 0; s.defense += i.defense_bonus ?? 0; s.maxHp += i.hp_bonus ?? 0;
    s.maxMana += c.mana ? i.mana_bonus ?? 0 : 0; s.crit += i.crit_bonus ?? 0; s.dodge += i.dodge_bonus ?? 0;
  }
  if (p.weapon) s.attack += (p.reforged[p.weapon] ?? 0) * REFORGE_BONUS;
  if (p.blessing > 0) { s.attack += 1; s.defense += 1; }
  if (p.transform > 0) {
    if (p.cls === 'warrior') { s.attack += 5; s.defense += 5; }
    if (p.cls === 'rogue') { s.attack += 3; s.crit += 0.35; s.dodge += 0.25; s.accuracy = 1; }
    if (p.cls === 'mage') s.attack += 2;
  }
  if (p.statuses.evasive) s.dodge += 0.7;
  return s;
}

export function rankOf(p: Player, spell: string): number {
  const n = p.casts[spell] ?? 0;
  return 1 + RANKS.filter((r) => n >= r).length;
}
export function rankProgress(p: Player, spell: string): { into: number; need: number } | null {
  const r = rankOf(p, spell);
  if (r > RANKS.length) return null;
  const floor = r > 1 ? RANKS[r - 2] : 0;
  return { into: (p.casts[spell] ?? 0) - floor, need: RANKS[r - 1] - floor };
}
export function manaCost(p: Player, s: Skill): number {
  if (!s.mana) return 0;
  let m = s.mana - (rankOf(p, s.id) >= 3 ? 1 : 0);
  if (p.transform > 0 && p.cls === 'mage') m = Math.floor(m / 2);
  return Math.max(1, m);
}
export function skillsOf(p: Player): Skill[] {
  return [...CLASS_SKILLS(p.cls).filter((s) => (s.level ?? 1) <= p.level), ...p.spells.map((id) => SKILLS[id])];
}
const spellPower = (p: Player, id: string) =>
  [0, 2, 4][rankOf(p, id) - 1] + Math.floor((p.level - 1) * 0.8) + (p.statuses.focused ? 4 : 0) + (p.transform > 0 && p.cls === 'mage' ? 5 : 0)
  + (p.weapon ? (p.reforged[p.weapon] ?? 0) : 0) + (p.weapon === 'arcane_staff' ? 2 : p.weapon === 'royal_scepter' ? 5 : 0) + (p.blessing > 0 ? 1 : 0);

export function sellValue(id: string): number {
  const i = ITEMS[id];
  if (i.value) return i.value;
  const floor = ({ common: 1, uncommon: 4, rare: 26, legendary: 80, relic: 0 } as Record<string, number>)[i.rarity] ?? 1;
  return Math.max(1, Math.floor((i.price ?? 0) * 0.5), i.price ? 0 : floor);
}

export class Game {
  s: State;
  achievements: Set<string>;
  private out: GameEvent[] = [];

  constructor(state: State, achievements: Iterable<string> = []) {
    this.s = state;
    this.achievements = new Set(achievements);
  }

  static create(name: string, cls: ClassId, difficulty: Difficulty, seed = (Math.random() * 2 ** 31) | 0, achievements: Iterable<string> = []): Game {
    const c = CLASSES[cls];
    const inventory = [...c.inventory];
    const player: Player = {
      name: name.trim() || 'Wanderer', cls, difficulty, level: 1, xp: 0, hp: 0, mana: 0, gold: c.gold, inventory,
      weapon: null, armor: null, accessory: null, spells: [...c.spells], casts: {}, reforged: {}, statuses: {}, cooldowns: {},
      charge: 0, transform: 0, blessing: 0, rations: MAX_RATIONS,
    };
    for (const id of [...inventory]) {
      const slot = ITEMS[id].slot;
      if (slot && !player[slot]) { player[slot] = id; inventory.splice(inventory.indexOf(id), 1); }
    }
    const st = statsOf(player);
    player.hp = st.maxHp; player.mana = st.maxMana;
    return new Game({
      v: 3, rng: seed >>> 0, player, location: 'village_square', previous: null, visited: ['village_square'],
      roomItems: Object.fromEntries(Object.entries(ROOMS).map(([k, r]) => [k, [...r.items]])),
      roomEnemies: Object.fromEntries(Object.entries(ROOMS).map(([k, r]) => [k, [...r.enemy_ids]])),
      enemies: [], encounter: null, nextUid: 1, itemUsed: false, round: 0, tookHit: false,
      spoils: { xp: 0, gold: 0, loot: [], foes: [] }, flags: {}, notes: [], ending: null,
      tally: { slain: 0, gold: 0, deaths: 0, actions: 0, seconds: 0 },
    }, achievements);
  }

  // ---------------------------------------------------------------- basics
  get p() { return this.s.player; }
  get stats() { return statsOf(this.p); }
  get inCombat() { return this.s.enemies.length > 0; }
  get room() { return ROOMS[this.s.location]; }
  get npcId() { return this.room.npc_id; }
  get items() { return this.s.roomItems[this.s.location]; }
  get isBossFight() { return this.s.encounter === 'room' && BOSS_ROOMS.has(this.s.location); }

  private rand(): number {
    this.s.rng = (this.s.rng + 0x6d2b79f5) >>> 0;
    let t = this.s.rng;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  private int(a: number, b: number) { return a + Math.floor(this.rand() * (b - a + 1)); }
  private pick<T>(a: T[]): T { return a[Math.floor(this.rand() * a.length)]; }
  private emit(e: GameEvent) { this.out.push(e); }
  private say(text: string, tone: 'story' | 'good' | 'bad' | 'info' = 'info', speaker?: string) { this.emit({ t: 'say', text, tone, speaker }); }
  private flush(): GameEvent[] { const o = this.out; this.out = []; return o; }
  private run(fn: () => void): GameEvent[] {
    if (this.s.ending) return [];
    this.s.tally.actions++;
    fn();
    return this.flush();
  }
  private note(text: string) { if (!this.s.notes.includes(text)) this.s.notes.push(text); }
  private achieve(id: string) {
    if (this.achievements.has(id) || !ACHIEVEMENTS[id]) return;
    this.achievements.add(id);
    this.emit({ t: 'achievement', id });
  }
  private gain(id: string) { this.p.inventory.push(id); this.emit({ t: 'item', id }); if (id === 'moon_key') this.s.flags.hasMoonKey = true; }
  private lose(id: string) { const i = this.p.inventory.indexOf(id); if (i >= 0) this.p.inventory.splice(i, 1); }
  private addGold(n: number) {
    this.p.gold += n;
    if (n > 0) { this.s.tally.gold += n; this.emit({ t: 'gold', amount: n }); if (this.p.gold >= 100) this.achieve('rich'); }
  }
  has(id: string) { return this.p.inventory.includes(id); }
  enemy(uid: number) { return this.s.enemies.find((e) => e.uid === uid); }

  // ---------------------------------------------------------------- travel
  exits(roomId = this.s.location): { dir: Dir; to: string; locked: boolean }[] {
    const r = ROOMS[roomId];
    const all = { ...r.exits } as Partial<Record<Dir, string>>;
    for (const [d, to] of Object.entries(r.hidden_exits ?? {}) as [Dir, string][]) {
      if ((roomId === 'watchtower_ruins' && this.s.flags.cellarFound) || (roomId !== 'watchtower_ruins' && this.s.flags.bridgeOpen)) all[d] = to;
    }
    return (Object.entries(all) as [Dir, string][]).map(([dir, to]) => ({
      dir, to, locked: r.exit_requirements?.[dir] === 'moon_key' && !this.s.flags.hasMoonKey,
    }));
  }

  /** Shortest known route through places already visited (the last step may be unexplored). */
  route(to: string): Dir[] | null {
    const seen = new Set([this.s.location]);
    const q: { id: string; path: Dir[] }[] = [{ id: this.s.location, path: [] }];
    while (q.length) {
      const { id, path } = q.shift()!;
      if (id === to) return path;
      if (id !== this.s.location && !this.s.visited.includes(id)) continue;
      for (const e of this.exits(id)) if (!e.locked && !seen.has(e.to)) { seen.add(e.to); q.push({ id: e.to, path: [...path, e.dir] }); }
    }
    return null;
  }

  move(dir: Dir): GameEvent[] {
    return this.run(() => {
      if (this.inCombat) return this.say('Not while they are watching you.', 'bad');
      const exit = this.exits().find((e) => e.dir === dir);
      if (!exit) return this.say('There is no path that way.', 'bad');
      if (exit.locked) return this.say('A moon-etched lock bars the way. The Goblin Chief is said to wear its key.', 'bad');
      this.enter(exit.to);
    });
  }

  private enter(to: string) {
    this.s.previous = this.s.location;
    this.s.location = to;
    this.s.flags.discount = false;
    const first = !this.s.visited.includes(to);
    if (first) this.s.visited.push(to);
    this.p.mana = Math.min(this.stats.maxMana, this.p.mana + 1);
    this.emit({ t: 'room', id: to, first });
    if (to === 'watchtower_ruins') this.note('The rubble under the watchtower looks disturbed. There may be something beneath.');
    if (this.s.visited.length >= Object.keys(ROOMS).length) this.achieve('all_rooms');
    if (this.s.roomEnemies[to].length) return this.startFight(this.s.roomEnemies[to], 'room', false);
    const r = ROOMS[to];
    if (r.event_chance && this.rand() < r.event_chance) this.wander();
  }

  private wander() {
    const r = this.room;
    const roll = this.rand();
    if (r.random_monsters.length && roll < 0.62) {
      const pack = r.random_monsters.length > 1 && this.p.level > 1 && this.rand() < 0.35 ? 2 : 1;
      return this.startFight(Array.from({ length: pack }, () => this.pick(r.random_monsters)), 'random', false);
    }
    if (roll < 0.75) { this.say('Half buried in the dirt, a pouch someone will not be back for.', 'story'); return this.addGold(this.int(3, 9)); }
    if (this.npcId === 'merchant') return this.say('Mira looks up. "You again. Good. I was running out of people to disapprove of."', 'story');
    if (roll < 0.9 && this.p.hp < this.stats.maxHp) {
      this.say('A spring runs clear between the stones. You drink.', 'story');
      return this.healPlayer(this.int(4, 8));
    }
    this.say(this.pick(['Something moves off ahead of you, and does not come back.', 'For a moment the moon brightens. Then it thinks better of it.', 'You find old footprints. They are your size.']), 'story');
  }

  take(id: string): GameEvent[] {
    return this.run(() => {
      const i = this.items.indexOf(id);
      if (this.inCombat || i < 0) return this.say('You cannot reach that.', 'bad');
      this.items.splice(i, 1);
      this.gain(id);
      if (id === 'moon_relic') { this.s.flags.relicFound = true; this.say('The relic settles into your palms like something that has been waiting. Now it must go somewhere.', 'story'); }
      if (id === 'old_map') { this.s.flags.mapKnown = true; this.say('Every road in the valley, inked in a patient hand. Your map is complete.', 'good'); }
    });
  }

  secretHere(): 'cellar' | 'lever' | null {
    if (this.s.location === 'watchtower_ruins' && !this.s.flags.cellarFound) return 'cellar';
    if (this.s.location === 'old_bridge' && !this.s.flags.bridgeOpen) return 'lever';
    return null;
  }
  search(): GameEvent[] {
    return this.run(() => {
      if (this.inCombat) return;
      const s = this.secretHere();
      if (s === 'cellar') {
        this.s.flags.cellarFound = true;
        this.note('A hidden cellar lies beneath the watchtower.');
        this.say('You drag the rubble aside. Beneath it, a hatch, and beneath the hatch, a smell like a held breath.', 'good');
        this.emit({ t: 'reveal', dir: 'north', to: 'watchtower_cellar' });
        this.achieve('cellar_found');
      } else if (s === 'lever') {
        this.s.flags.bridgeOpen = true;
        this.note('The bridge lever opens the old gorge road straight to the cave entrance.');
        this.say('The lever fights you, then drops. Down in the gorge, chains haul an old road up out of the dark.', 'good');
        this.emit({ t: 'reveal', dir: 'north', to: 'cave_entrance' });
      } else this.say('Nothing here but the weather.', 'info');
    });
  }

  rest(): GameEvent[] {
    return this.run(() => {
      if (this.inCombat) return;
      const st = this.stats;
      const safe = !!this.room.safe;
      if (this.p.hp >= st.maxHp && this.p.mana >= st.maxMana && (!safe || this.p.rations >= MAX_RATIONS)) return this.say('You are rested enough. The road will not walk itself.');
      if (!safe && this.p.rations <= 0) return this.say('No rations left. Find a hearth or a holy place to restock.', 'bad');
      this.emit({ t: 'rest', safe });
      this.p.statuses = {};
      if (safe) {
        this.healPlayer(st.maxHp); this.giveMana(st.maxMana); this.p.rations = MAX_RATIONS;
        return this.say('You sleep, and nothing comes for you. Rations restocked.', 'good');
      }
      this.p.rations--;
      this.healPlayer(Math.max(8, Math.floor(st.maxHp * 0.6)));
      this.giveMana(Math.floor(st.maxMana * 0.6));
      if (this.room.random_monsters.length && this.rand() < 0.3) {
        this.say('You wake to breathing that is not yours.', 'bad');
        return this.startFight([this.pick(this.room.random_monsters)], 'random', true);
      }
      this.say('You sleep with one hand on your weapon.', 'info');
    });
  }

  // ---------------------------------------------------------------- items
  equip(id: string): GameEvent[] {
    return this.run(() => {
      const slot = ITEMS[id]?.slot;
      if (!slot || !this.has(id)) return this.say('You cannot wear that.', 'bad');
      if (this.inCombat) return this.say('There is no time to change now.', 'bad');
      this.lose(id);
      const old = this.p[slot];
      if (old) this.p.inventory.push(old);
      this.p[slot] = id;
      this.clamp();
    });
  }
  unequip(slot: Slot): GameEvent[] {
    return this.run(() => {
      const id = this.p[slot];
      if (!id || this.inCombat) return;
      this.p[slot] = null; this.p.inventory.push(id); this.clamp();
    });
  }
  private clamp() { const st = this.stats; this.p.hp = Math.min(this.p.hp, st.maxHp); this.p.mana = Math.min(this.p.mana, st.maxMana); }

  /** Why an item cannot be used right now, or null when it can. */
  useBlocked(id: string): string | null {
    const i = ITEMS[id];
    if (!i || !this.has(id)) return 'You are not carrying that.';
    if (i.type === 'quest') {
      if (id === 'moon_relic' && this.s.location === 'ancient_chamber' && !this.inCombat) return null;
      return 'It has a purpose, but not here.';
    }
    if (i.type !== 'consumable') return 'It has no use, but someone may buy it.';
    if (this.inCombat && this.s.itemUsed) return 'Only one item each round.';
    if (i.effect === 'damage' || i.effect === 'poison_enemy' || i.effect === 'escape') {
      if (!this.inCombat) return 'Save it for a fight.';
      if (i.effect === 'escape' && this.isBossFight) return 'There is no slipping away from this.';
      return null;
    }
    const st = this.stats;
    const helps = (i.heal && this.p.hp < st.maxHp) || (i.mana_restore && this.p.mana < st.maxMana)
      || (i.effect === 'cure' && (['poisoned', 'burning', 'weakened', 'chilled'] as Status[]).some((k) => this.p.statuses[k]));
    return helps ? null : 'It would be wasted right now.';
  }

  use(id: string, target?: number): GameEvent[] {
    return this.run(() => {
      const why = this.useBlocked(id);
      if (why) return this.say(why, 'bad');
      const i = ITEMS[id];
      if (id === 'moon_relic') return this.finish('power');
      this.lose(id);
      this.emit({ t: 'lost', id });
      if (this.inCombat) this.s.itemUsed = true;
      if (i.effect === 'escape') return this.escape();
      if (i.effect === 'damage' || i.effect === 'poison_enemy') {
        const e = this.target(target);
        const element: Element = i.effect === 'poison_enemy' ? 'poison' : id === 'fire_bomb' ? 'fire' : 'steel';
        this.emit({ t: 'cast', from: 'player', skill: id, name: i.name, element, targets: [e.uid] });
        if (i.effect === 'poison_enemy') this.addStatus(e.uid, 'poisoned', 4);
        else this.hurtEnemy(e, this.int(i.damage![0], i.damage![1]) + this.p.level, element, false);
        if (id === 'fire_bomb' && e.hp > 0) this.addStatus(e.uid, 'burning', 2);
        this.checkVictory();
        return;
      }
      if (i.effect === 'cure') for (const k of ['poisoned', 'burning', 'weakened', 'chilled'] as Status[]) delete this.p.statuses[k];
      if (i.heal) this.healPlayer(i.heal);
      if (i.mana_restore) this.giveMana(i.mana_restore);
    });
  }
  drop(id: string): GameEvent[] {
    return this.run(() => {
      if (this.inCombat || !this.has(id) || ITEMS[id].type === 'quest') return this.say('Better keep that.', 'bad');
      this.lose(id); this.items.push(id);
    });
  }

  // ---------------------------------------------------------------- people
  dialogue(): DialogueOption[] {
    const id = this.npcId;
    if (!id) return [];
    const f = this.s.flags;
    return (DIALOGUES[id] ?? []).filter((o) => {
      switch (o.effect) {
        case 'hero_ending': case 'cleanse_ending': case 'greed_ending': return this.has('moon_relic');
        case 'crown_witch': case 'crown_priest': return this.has('rusted_crown');
        case 'forge_moon_blade': return !f.moonBlade && this.has('frost_essence');
        case 'learn_spell': return this.p.cls === 'mage' && !this.p.spells.includes(o.spell ?? 'chain_lightning');
        case 'discount': return !f.discount && f.haggledAt !== this.p.level;
        case 'bounty': return !!f.spidersCleared && !f.spiderBounty;
        case 'blessing': return this.p.blessing < BLESSING_FIGHTS;
        case 'upgrade_weapon': return !!this.p.weapon && (this.p.reforged[this.p.weapon] ?? 0) < REFORGE_COSTS.length;
        case 'start_mire_quest': return !f.kingSlain;
        default: return true;
      }
    }).map((o) => {
      if (o.effect === 'upgrade_weapon') return { ...o, label: `Reforge my ${ITEMS[this.p.weapon!].name} (+${REFORGE_BONUS} attack, ${this.reforgeCost()} gold)` };
      if (o.effect === 'learn_spell') {
        const l = SPELL_LESSONS[o.spell ?? 'chain_lightning'];
        return { ...o, label: `${o.label} (${SKILLS[o.spell ?? 'chain_lightning'].name}${l.cost ? `, ${l.cost} gold` : ''})` };
      }
      return o;
    });
  }
  private reforgeCost() { return REFORGE_COSTS[this.p.reforged[this.p.weapon!] ?? 0]; }

  choose(key: string): GameEvent[] {
    return this.run(() => {
      const o = this.dialogue().find((x) => x.key === key);
      if (!o || this.inCombat) return;
      const who = NPCS[this.npcId!].name;
      const f = this.s.flags;
      let text = o.response;
      switch (o.effect) {
        case 'start_quest': f.questStarted = true; break;
        case 'trade': this.say(text, 'story', who); this.emit({ t: 'shop' }); return;
        case 'discount': f.discount = true; f.haggledAt = this.p.level; break;
        case 'clue_cellar': this.note('Captain Vex hinted that the tower hides a cellar.'); break;
        case 'start_mire_quest': f.mireQuest = true; this.note("Grissel wants the Drowned King's crown. His crypt lies north of the Drowned Causeway."); break;
        case 'blessing': this.p.blessing = BLESSING_FIGHTS; break;
        case 'learn_spell': {
          const id = o.spell ?? 'chain_lightning'; const l = SPELL_LESSONS[id];
          if (this.p.level < l.level) return this.say(`"You are not ready to hold this. Come back stronger." (Level ${l.level})`, 'story', who);
          if (this.p.gold < l.cost) return this.say(`"The shrine asks ${l.cost} gold for candles, and for my silence."`, 'story', who);
          if (l.cost) this.p.gold -= l.cost;
          this.p.spells.push(id);
          this.say(text, 'story', who);
          this.say(`You learn ${SKILLS[id].name}.`, 'good');
          return;
        }
        case 'forge_moon_blade': f.moonBlade = true; this.lose('frost_essence'); this.say(text, 'story', who); this.gain('moon_blade'); this.achieve('moonforged'); return;
        case 'upgrade_weapon': {
          const cost = this.reforgeCost(); const w = this.p.weapon!;
          if (this.p.gold < cost) return this.say(`Bram shakes his head. "${cost} gold. Coal is not free."`, 'story', who);
          this.p.gold -= cost; this.p.reforged[w] = (this.p.reforged[w] ?? 0) + 1;
          text = `Sparks climb the chimney. When Bram hands back your ${ITEMS[w].name}, it feels like it has made up its mind.`;
          this.achieve('reforged');
          break;
        }
        case 'bounty': f.spiderBounty = true; this.say('Vex counts out the coin without looking down. "A pleasure watching you work."', 'story', who); this.addGold(35); this.achieve('spider_hunter'); return;
        case 'crown_witch': f.crownGiven = 'witch'; this.lose('rusted_crown'); this.say(text, 'story', who); this.gain('witch_charm'); this.addGold(60); this.achieve('crown_bearer'); return;
        case 'crown_priest': f.crownGiven = 'priest'; this.lose('rusted_crown'); this.say(text, 'story', who); this.gain('sanctified_band'); this.p.blessing = BLESSING_FIGHTS; this.achieve('crown_bearer'); return;
        case 'hero_ending': return this.finish('hero');
        case 'greed_ending': this.lose('moon_relic'); this.addGold(60); return this.finish('greed');
        case 'cleanse_ending': return this.finish('cleanse');
      }
      this.say(text, 'story', who);
    });
  }

  get shop(): string[] { return this.npcId ? NPCS[this.npcId].shop : []; }
  price(id: string) { const p = ITEMS[id].price ?? (ITEMS[id].value ?? 10) * 1.0; return this.s.flags.discount ? Math.max(1, Math.round(p * 0.8)) : Math.round(p); }
  buy(id: string): GameEvent[] {
    return this.run(() => {
      if (!this.shop.includes(id)) return;
      const cost = this.price(id);
      if (this.p.gold < cost) return this.say(`You need ${cost - this.p.gold} more gold.`, 'bad');
      this.p.gold -= cost; this.gain(id);
    });
  }
  sell(id: string): GameEvent[] {
    return this.run(() => {
      if (!this.shop.length || !this.has(id) || ITEMS[id].type === 'quest') return this.say('No one here will take that.', 'bad');
      this.lose(id);
      // A discounted purchase must never sell for more than it cost.
      this.addGold(this.shop.includes(id) ? Math.min(sellValue(id), Math.floor(this.price(id) * 0.6)) : sellValue(id));
    });
  }

  // ---------------------------------------------------------------- combat
  private startFight(ids: string[], kind: 'room' | 'random', ambush: boolean) {
    const d = DIFFICULTY[this.p.difficulty];
    this.s.encounter = kind;
    this.s.enemies = ids.map((id) => {
      const m = MONSTERS[id];
      const hp = Math.max(1, Math.round(m.hp * d.hp));
      return { uid: this.s.nextUid++, id, name: m.name, hp, maxHp: hp, attack: Math.max(1, Math.round(m.attack * d.attack)), cd: 0, winding: false, enraged: false, statuses: {}, intent: 'attack', xp: Math.round(m.xp_reward * d.xp) } as Enemy;
    });
    this.s.itemUsed = false; this.s.round = 1; this.s.tookHit = false;
    this.s.spoils = { xp: 0, gold: 0, loot: [], foes: [] };
    this.p.cooldowns = {};
    for (const e of this.s.enemies) this.plan(e);
    this.emit({ t: 'encounter', enemies: this.s.enemies.map((e) => e.uid), boss: this.isBossFight, ambush });
    if (ambush) this.enemyPhase(); else this.emit({ t: 'turn' });
  }

  /** Enemies commit to their next move in advance, so the intent shown is always the truth. */
  private plan(e: Enemy) {
    const m = MONSTERS[e.id];
    if (e.statuses.stunned) { e.intent = 'stunned'; return; }
    if (e.winding) { e.intent = 'heavy'; return; }
    if (e.cd <= 0 && this.rand() < m.skill_chance + (e.enraged ? 0.15 : 0)) {
      if (m.skill_heal && e.hp < e.maxHp * 0.5 && this.rand() < 0.4) { e.intent = 'heal'; return; }
      e.intent = m.telegraph ? 'windup' : 'skill';
      return;
    }
    e.intent = 'attack';
  }

  private enemyHit(e: Enemy): { power: number; bonus: number } {
    const m = MONSTERS[e.id];
    if (e.intent === 'heavy') return { power: m.ai_tag === 'boss' ? 1.9 : 1.7, bonus: m.skill_damage_bonus };
    if (e.intent === 'skill') return { power: 1.2, bonus: m.skill_damage_bonus };
    return { power: m.ai_tag === 'aggressive' ? 1.1 : 1, bonus: 0 };
  }
  private mitigate(raw: number, e: Enemy): number {
    let d = raw * (14 / (14 + Math.max(0, this.stats.defense)));
    if (e.statuses.chilled || e.statuses.weakened) d *= 0.7;
    if (this.p.statuses.shielded) d *= 0.67;
    if (this.p.statuses.guard) d *= 0.35;
    return Math.max(1, Math.round(d));
  }
  /** The damage range an enemy's current intent would deal, after your defences. */
  forecast(e: Enemy, guarding = false): [number, number] | null {
    if (!['attack', 'skill', 'heavy'].includes(e.intent)) return null;
    const { power, bonus } = this.enemyHit(e);
    const base = e.attack * power + bonus;
    const f = (x: number) => { const v = this.mitigate(x, e); return guarding ? Math.max(1, Math.round(v * 0.35)) : v; };
    return [f(base * 0.85), f(base * 1.15)];
  }

  target(uid?: number): Enemy { return (uid !== undefined && this.enemy(uid)) || this.s.enemies[0]; }

  /** Why a skill cannot be used, or null when it can. */
  skillBlocked(id: string): string | null {
    const s = SKILLS[id];
    if (!s || !skillsOf(this.p).includes(s)) return 'You do not know this yet.';
    if (!this.inCombat && !s.anywhere) return 'Only in a fight.';
    if (this.p.cooldowns[id] > 0) return `Ready in ${this.p.cooldowns[id]}.`;
    if (s.mana && this.p.mana < manaCost(this.p, s)) return `Needs ${manaCost(this.p, s)} mana.`;
    if (id === 'heal' && this.p.hp >= this.stats.maxHp) return 'You are unhurt.';
    return null;
  }

  private strike(e: Enemy, power: number, element: Element, o: { sure?: boolean; crit?: number; forceCrit?: boolean } = {}): boolean {
    const st = this.stats;
    const m = MONSTERS[e.id];
    const hit = Math.min(0.99, Math.max(0.5, st.accuracy - (m.dodge ?? 0)));
    if (!o.sure && st.accuracy < 1 && this.rand() > hit) { this.emit({ t: 'miss', from: 'player', to: e.uid }); return false; }
    const weak = this.p.statuses.weakened ? 0.75 : 1;
    let raw = st.attack * power * weak * (0.85 + this.rand() * 0.3);
    const crit = !!o.forceCrit || this.rand() < Math.min(0.9, st.crit + (o.crit ?? 0));
    if (crit) raw *= st.critMult;
    this.hurtEnemy(e, Math.max(1, Math.round(raw - (m.defense ?? 0))), element, crit);
    return true;
  }
  private hurtEnemy(e: Enemy, amount: number, element: Element, crit: boolean) {
    e.hp = Math.max(0, e.hp - amount);
    this.emit({ t: 'strike', from: 'player', to: e.uid, amount, crit, heavy: false, blocked: false, element, hp: e.hp });
    this.charge(9);
    this.afterHurt(e);
  }
  private afterHurt(e: Enemy) {
    const m = MONSTERS[e.id];
    if (e.hp <= 0) return this.kill(e);
    if (m.enrage_threshold && !e.enraged && e.hp <= e.maxHp * m.enrage_threshold) {
      e.enraged = true; e.attack += m.enrage_bonus ?? 0; e.cd = 0;
      this.emit({ t: 'enrage', who: e.uid });
    }
  }
  private charge(n: number) {
    if (this.p.transform > 0 || this.p.charge >= CHARGE_MAX) return;
    this.p.charge = Math.min(CHARGE_MAX, this.p.charge + n);
    if (this.p.charge >= CHARGE_MAX) this.emit({ t: 'charged' });
  }
  private addStatus(who: Who, status: Status, turns: number) {
    const s = who === 'player' ? this.p.statuses : this.enemy(who)?.statuses;
    if (!s) return;
    s[status] = Math.max(s[status] ?? 0, turns);
    this.emit({ t: 'status', who, status, turns });
  }
  private stun(e: Enemy) {
    if (e.hp <= 0) return;
    if (e.winding || e.intent === 'windup') { this.emit({ t: 'interrupt', who: e.uid }); e.winding = false; e.cd = MONSTERS[e.id].skill_cooldown; }
    e.intent = 'stunned';
    this.addStatus(e.uid, 'stunned', 1);
  }
  private healPlayer(n: number) {
    const max = this.stats.maxHp; const got = Math.min(max - this.p.hp, Math.round(n));
    if (got <= 0) return;
    this.p.hp += got; this.emit({ t: 'heal', who: 'player', amount: got, hp: this.p.hp });
  }
  private giveMana(n: number) {
    const got = Math.min(this.stats.maxMana - this.p.mana, Math.round(n));
    if (got <= 0) return;
    this.p.mana += got; this.emit({ t: 'mana', amount: got, mana: this.p.mana });
  }

  attack(uid?: number): GameEvent[] {
    return this.run(() => {
      if (!this.inCombat) return;
      const vanish = !!this.p.statuses.evasive;
      this.emit({ t: 'cast', from: 'player', skill: 'attack', name: 'Attack', element: 'steel', targets: [this.target(uid).uid] });
      this.strike(this.target(uid), 1, 'steel', { forceCrit: vanish, sure: vanish });
      if (this.p.cls === 'mage') this.giveMana(4);
      this.endTurn();
    });
  }
  defend(): GameEvent[] {
    return this.run(() => {
      if (!this.inCombat) return;
      this.addStatus('player', 'guard', 1);
      this.charge(6);
      if (this.p.cls === 'mage') this.giveMana(4);
      this.endTurn();
    });
  }

  skill(id: string, uid?: number): GameEvent[] {
    return this.run(() => {
      const why = this.skillBlocked(id);
      if (why) return this.say(why, 'bad');
      const s = SKILLS[id];
      const p = this.p;
      const fighting = this.inCombat;
      const tgt = fighting ? this.target(uid) : null;
      const targets: Who[] = s.target === 'self' ? ['player'] : s.target === 'all' ? this.s.enemies.map((e) => e.uid) : [tgt!.uid];
      const vanish = !!p.statuses.evasive;
      const cost = manaCost(p, s);
      p.mana -= cost;
      if (s.cooldown) p.cooldowns[id] = s.cooldown;
      this.emit({ t: 'cast', from: 'player', skill: id, name: s.name, element: s.element, targets });
      const pow = s.mana ? spellPower(p, id) : 0;
      const all = [...this.s.enemies];
      const zap = (e: Enemy, lo: number, hi: number) => this.hurtEnemy(e, this.int(lo, hi) + pow, s.element, false);
      switch (id) {
        case 'shield_wall': this.addStatus('player', 'shielded', 3); break;
        case 'cleave': for (const e of all) this.strike(e, all.length > 1 ? 0.85 : 1.3, 'steel'); break;
        case 'shield_bash': if (this.strike(tgt!, 1.1, 'steel', { sure: true })) this.stun(tgt!); break;
        case 'second_wind': this.healPlayer(this.stats.maxHp * 0.34); break;
        case 'backstab': this.strike(tgt!, 1.6, 'shadow', { sure: true, crit: 0.25, forceCrit: vanish }); break;
        case 'venom_strike': if (this.strike(tgt!, 0.9, 'poison', { forceCrit: vanish }) && tgt!.hp > 0) this.addStatus(tgt!.uid, 'poisoned', 3); break;
        case 'vanish': this.addStatus('player', 'evasive', 2); break;
        case 'fan_of_knives': for (const e of all) this.strike(e, 0.75, 'steel', { forceCrit: vanish }); break;
        case 'arcane_focus': this.giveMana(8); this.addStatus('player', 'focused', 4); break;
        case 'firebolt': zap(tgt!, 9, 14); break;
        case 'heal': this.healPlayer(this.int(10, 15) + pow); break;
        case 'chain_lightning': for (const e of all) zap(e, 6, 10); break;
        case 'ignite': zap(tgt!, 4, 6); if (tgt!.hp > 0) this.addStatus(tgt!.uid, 'burning', 3); break;
        case 'frost_shard':
          zap(tgt!, 6, 9);
          if (tgt!.hp > 0) {
            this.addStatus(tgt!.uid, 'chilled', 2);
            if (tgt!.winding || tgt!.intent === 'windup') { this.emit({ t: 'interrupt', who: tgt!.uid }); tgt!.winding = false; tgt!.cd = MONSTERS[tgt!.id].skill_cooldown; tgt!.intent = 'attack'; }
          }
          break;
        case 'life_drain': { const before = tgt!.hp; zap(tgt!, 8, 12); this.healPlayer((before - tgt!.hp) * 0.6); break; }
        case 'arcane_barrier': this.addStatus('player', 'shielded', 3); this.addStatus('player', 'regen', 3); break;
      }
      if (s.mana) {
        const r = rankOf(p, id);
        // Healing outside a fight does not teach the spell, or mastery could be farmed at a hearth.
        if (fighting) p.casts[id] = (p.casts[id] ?? 0) + 1;
        if (rankOf(p, id) > r) this.emit({ t: 'mastery', skill: id, rank: rankOf(p, id) });
      }
      if (fighting) this.endTurn();
    });
  }

  canTransform() { return this.inCombat && this.p.charge >= CHARGE_MAX && this.p.transform === 0; }
  transform(): GameEvent[] {
    return this.run(() => {
      if (!this.canTransform()) return;
      this.p.charge = 0; this.p.transform = FORM_ROUNDS;
      this.emit({ t: 'transform' });
      this.say(FORMS[this.p.cls].blurb, 'good');
      this.healPlayer(this.stats.maxHp * 0.15);
      this.emit({ t: 'turn' });
    });
  }

  flee(): GameEvent[] {
    return this.run(() => {
      if (!this.inCombat) return;
      if (this.isBossFight) return this.say('There is no slipping away from this.', 'bad');
      if (this.rand() < (this.p.cls === 'rogue' ? 0.75 : 0.55)) return this.escape();
      this.emit({ t: 'flee', ok: false });
      this.endTurn();
    });
  }
  /** Fleeing leaves fixed enemies where they stand and puts you back where you came from. */
  private escape() {
    this.emit({ t: 'flee', ok: true });
    const back = this.s.encounter === 'room' && this.s.previous ? this.s.previous : null;
    this.clearFight();
    if (back) { this.s.location = back; this.s.previous = null; this.emit({ t: 'room', id: back, first: false }); }
  }
  private clearFight() {
    this.s.enemies = []; this.s.encounter = null; this.p.transform = 0; this.p.cooldowns = {}; this.s.itemUsed = false;
    this.p.statuses = {};
  }

  private kill(e: Enemy) {
    const m = MONSTERS[e.id]; const d = DIFFICULTY[this.p.difficulty];
    this.s.enemies = this.s.enemies.filter((x) => x !== e);
    this.emit({ t: 'death', who: e.uid });
    this.s.tally.slain++;
    const sp = this.s.spoils;
    sp.foes.push(e.id); sp.xp += e.xp; sp.gold += Math.round(this.int(m.gold_drop[0], m.gold_drop[1]) * d.gold);
    const roll = () => m.loot_table.length && this.rand() < Math.min(0.95, 0.5 * d.loot);
    if (roll() || (this.p.cls === 'rogue' && roll())) sp.loot.push(this.pick(m.loot_table));
    if (e.id === 'goblin_chief' && !this.has('moon_key')) sp.loot.push('moon_key');
    if (m.guaranteed_drop) sp.loot.push(m.guaranteed_drop);
    const f = this.s.flags;
    if (e.id === 'goblin_chief') this.achieve('goblin_chief');
    if (e.id === 'cave_troll') this.achieve('troll_slayer');
    if (e.id === 'drowned_king') { f.kingSlain = true; this.achieve('mire_king'); }
    if (e.id === 'frost_warden') { f.wardenSlain = true; this.achieve('frost_warden'); }
  }
  private checkVictory(): boolean {
    if (this.inCombat || !this.s.encounter) return false;
    const sp = this.s.spoils; const boss = this.isBossFight; const flawless = !this.s.tookHit;
    if (this.s.encounter === 'room') {
      this.s.roomEnemies[this.s.location] = [];
      if (this.s.location === 'spider_hollow') { this.s.flags.spidersCleared = true; this.note('The spider nest is silent. Captain Vex mentioned a bounty.'); }
    }
    this.clearFight();
    if (this.p.blessing > 0) { this.p.blessing--; this.clamp(); }
    this.giveMana(3);
    this.emit({ t: 'victory', ...sp, loot: [...sp.loot], foes: [...sp.foes], flawless, boss });
    if (sp.gold) this.addGold(sp.gold);
    for (const id of sp.loot) this.gain(id);
    for (const id of sp.loot) {
      const m = sp.foes.map((x) => MONSTERS[x]).find((x) => x.guaranteed_drop === id);
      if (m?.drop_message) { this.say(m.drop_message, 'story'); this.note(m.drop_message); }
    }
    this.achieve('first_victory');
    this.gainXp(sp.xp);
    return true;
  }
  private gainXp(n: number) {
    const p = this.p;
    p.xp += n;
    while (p.xp >= nextXp(p.level)) {
      p.xp -= nextXp(p.level);
      const a = this.stats; const known = new Set(skillsOf(p).map((s) => s.id));
      p.level++;
      const u = CLASSES[p.cls].level_unlocks[String(p.level)];
      if (u?.spell && !p.spells.includes(u.spell)) p.spells.push(u.spell);
      const b = this.stats;
      p.hp = b.maxHp; p.mana = b.maxMana;
      const pct = (x: number) => `${Math.round(x * 100)}%`;
      const gains = [
        b.maxHp > a.maxHp && `+${b.maxHp - a.maxHp} health`, b.maxMana > a.maxMana && `+${b.maxMana - a.maxMana} mana`,
        b.attack > a.attack && `+${b.attack - a.attack} attack`, b.defense > a.defense && `+${b.defense - a.defense} defense`,
        b.crit > a.crit + 1e-9 && `+${pct(b.crit - a.crit)} critical`, b.dodge > a.dodge + 1e-9 && `+${pct(b.dodge - a.dodge)} dodge`,
        b.critMult > a.critMult && `+${pct(b.critMult - a.critMult)} critical damage`,
      ].filter(Boolean) as string[];
      const unlocks = [...(u?.perk ? [u.perk] : []), ...skillsOf(p).filter((s) => !known.has(s.id)).map((s) => s.name)];
      this.emit({ t: 'levelup', level: p.level, gains, unlocks });
      if (p.level >= 5) this.achieve('level_5');
      if (p.level >= 10) this.achieve('level_10');
    }
  }

  private endTurn() {
    if (this.checkVictory()) return;
    this.enemyPhase();
  }
  private tickDots(who: Who, st: Statuses, hurt: (n: number, k: Status) => void) {
    for (const [k, lo, hi] of [['burning', 2, 4], ['poisoned', 2, 4]] as [Status, number, number][]) {
      if (!st[k]) continue;
      const lvl = who === 'player' ? 0 : Math.floor(this.p.level / 2);
      hurt(this.int(lo, hi) + lvl, k);
      st[k]!--; if (!st[k]) delete st[k];
    }
  }
  private enemyPhase() {
    const p = this.p;
    for (const e of [...this.s.enemies]) {
      if (!this.enemy(e.uid)) continue;
      const m = MONSTERS[e.id];
      this.tickDots(e.uid, e.statuses, (n, status) => {
        if (e.hp <= 0) return;
        e.hp = Math.max(0, e.hp - n);
        this.emit({ t: 'dot', who: e.uid, status, amount: n, hp: e.hp });
        this.afterHurt(e);
      });
      if (e.hp <= 0) continue;
      if (e.statuses.stunned) { delete e.statuses.stunned; }
      else if (e.intent === 'heal') {
        const n = Math.min(e.maxHp - e.hp, m.skill_heal + Math.floor(e.maxHp * 0.08));
        e.hp += n; e.cd = m.skill_cooldown + 1;
        this.emit({ t: 'heal', who: e.uid, amount: n, hp: e.hp });
      } else if (e.intent === 'windup') { e.winding = true; this.emit({ t: 'windup', who: e.uid, name: m.skill_name }); }
      else {
        const heavy = e.intent === 'heavy'; const special = heavy || e.intent === 'skill';
        const element: Element = special ? ({ frost: 'frost', mire: 'poison', moon: 'arcane' } as Record<string, Element>)[this.room.region] ?? 'steel' : 'steel';
        if (special) this.emit({ t: 'cast', from: e.uid, skill: e.intent, name: m.skill_name, element, targets: ['player'] });
        const { power, bonus } = this.enemyHit(e);
        if (special) { e.winding = false; e.cd = m.skill_cooldown + 1; }
        const st = this.stats;
        const dodge = p.statuses.evasive ? 0.9 : Math.min(0.6, Math.max(0, st.dodge));
        if (this.rand() > Math.min(0.99, (m.accuracy ?? 0.88) + 0.06) * (1 - dodge)) this.emit({ t: 'miss', from: e.uid, to: 'player' });
        else {
          let raw = (e.attack * power + bonus) * (0.85 + this.rand() * 0.3);
          const crit = !heavy && this.rand() < (m.crit_chance ?? 0.04) + (e.enraged ? 0.06 : 0);
          if (crit) raw *= 1.5;
          const dmg = this.mitigate(raw, e);
          p.hp = Math.max(0, p.hp - dmg); this.s.tookHit = true;
          this.emit({ t: 'strike', from: e.uid, to: 'player', amount: dmg, crit, heavy, blocked: !!p.statuses.guard, element, hp: p.hp });
          this.charge(heavy ? 14 : 8);
          if (p.hp <= 0) { this.emit({ t: 'death', who: 'player' }); this.s.tally.deaths++; return this.finish('defeat'); }
          if (special && m.inflicts && !p.statuses.guard) this.addStatus('player', m.inflicts[0], m.inflicts[1]);
        }
      }
      if (e.cd > 0) e.cd--;
      for (const k of ['chilled', 'weakened'] as Status[]) if (e.statuses[k]) { e.statuses[k]!--; if (!e.statuses[k]) delete e.statuses[k]; }
      this.plan(e);
    }
    if (this.checkVictory()) return;
    this.tickDots('player', p.statuses, (n, status) => {
      // Lingering wounds hurt, but the killing blow always belongs to an enemy you could read.
      const d = Math.min(n, p.hp - 1);
      if (d > 0) { p.hp -= d; this.emit({ t: 'dot', who: 'player', status, amount: d, hp: p.hp }); }
    });
    if (p.statuses.regen) this.healPlayer(4 + Math.floor(p.level / 2));
    for (const k of ['guard', 'shielded', 'focused', 'regen', 'evasive', 'weakened', 'chilled'] as Status[]) {
      if (p.statuses[k]) { p.statuses[k]!--; if (!p.statuses[k]) delete p.statuses[k]; }
    }
    for (const k of Object.keys(p.cooldowns)) if (p.cooldowns[k] > 0) p.cooldowns[k]--;
    if (p.transform > 0 && --p.transform === 0) { this.emit({ t: 'revert' }); this.clamp(); }
    if (p.cls === 'mage') this.giveMana(1);
    this.s.itemUsed = false; this.s.round++;
    this.emit({ t: 'turn' });
  }

  private finish(id: EndingId) {
    this.s.ending = id;
    if (id !== 'defeat') {
      this.lose('moon_relic');
      this.achieve(`${id}_ending`);
      if (this.s.tally.deaths === 0) this.achieve('no_death_run');
    }
    this.emit({ t: 'ending', id });
  }

  // ---------------------------------------------------------------- journal
  objective(): { text: string; at: string | null } {
    const f = this.s.flags;
    if (!f.questStarted) return { text: 'Speak with Elder Rowan in the village square', at: 'village_square' };
    if (!f.hasMoonKey) return { text: 'Take the Moon Key from the Goblin Chief', at: 'goblin_nest' };
    if (!f.relicFound) return { text: 'Open the Ancient Gate and claim the Moon Relic', at: 'ancient_chamber' };
    return { text: 'Decide the fate of the Moon Relic', at: null };
  }
  quests(): { id: string; state: 'hidden' | 'open' | 'active' | 'done'; next: string }[] {
    const f = this.s.flags;
    const seen = (id: string) => this.s.visited.includes(id);
    return [
      { id: 'moon_relic', state: this.s.ending && this.s.ending !== 'defeat' ? 'done' : f.questStarted ? 'active' : 'open', next: this.objective().text },
      { id: 'spider_hunt', state: f.spiderBounty ? 'done' : f.spidersCleared || seen('watchtower_ruins') || seen('misty_grove') ? 'active' : 'hidden', next: f.spidersCleared ? 'Claim the bounty from Captain Vex at the watchtower' : 'Clear Spider Hollow, north of the Misty Grove' },
      { id: 'frostfall', state: f.moonBlade ? 'done' : f.wardenSlain || seen('frostfall_cave') || seen('smithy') ? 'active' : 'hidden', next: f.wardenSlain ? 'Bring the frost essence to the Hermit at the Moonwell' : 'Defeat the Frost Warden, west of the Misty Grove' },
      { id: 'the_drowned_king', state: f.crownGiven ? 'done' : f.mireQuest || f.kingSlain ? 'active' : 'hidden', next: f.kingSlain ? 'Give the crown to Grissel, or to Priest Halden' : 'Defeat Vorlag beneath the Sunken Crypt' },
    ];
  }
}

export const endingInfo = (id: EndingId) => ENDINGS[id];
