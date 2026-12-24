import { describe, expect, it } from 'vitest';
import { CLASSES, DIALOGUES, ITEMS, MONSTERS, NPCS, OPPOSITE, ROOMS, SKILLS } from '../../src/engine/content';
import { FORM_ROUNDS, Game, REFORGE_BONUS, sellValue, skillsOf, statsOf } from '../../src/engine/engine';
import type { ClassId, Dir, GameEvent } from '../../src/engine/types';
import { fight, fightTurn } from './bot';

const make = (cls: ClassId = 'warrior', seed = 7) => Game.create('Test', cls, 'normal', seed);
const kinds = (ev: GameEvent[]) => ev.map((e) => e.t);
/** Puts the hero one step from a room and walks in. */
function walkInto(g: Game, from: string, dir: Dir) { g.s.location = from; g.s.flags.hasMoonKey ??= false; return g.move(dir); }
const strong = (g: Game) => { g.p.level = 12; g.p.hp = g.stats.maxHp; };
function randomFight(cls: ClassId = 'warrior', seed = 1): { g: Game; ev: GameEvent[] } {
  for (let s = seed; ; s++) {
    const g = make(cls, s); g.s.location = 'village_square';
    const ev = g.move('north');
    if (g.inCombat) return { g, ev };
  }
}

describe('content', () => {
  it('points only at things that exist', () => {
    for (const [id, r] of Object.entries(ROOMS)) {
      for (const to of Object.values({ ...r.exits, ...r.hidden_exits })) expect(ROOMS[to!], `${id} -> ${to}`).toBeDefined();
      for (const i of r.items) expect(ITEMS[i], i).toBeDefined();
      for (const m of [...r.enemy_ids, ...r.random_monsters]) expect(MONSTERS[m], m).toBeDefined();
      if (r.npc_id) expect(NPCS[r.npc_id]).toBeDefined();
    }
    for (const m of Object.values(MONSTERS)) for (const i of [...m.loot_table, ...(m.guaranteed_drop ? [m.guaranteed_drop] : [])]) expect(ITEMS[i], i).toBeDefined();
    for (const n of Object.values(NPCS)) for (const i of n.shop) expect(ITEMS[i], i).toBeDefined();
    for (const [n, o] of Object.entries(DIALOGUES)) { expect(NPCS[n]).toBeDefined(); expect(new Set(o.map((x) => x.key)).size).toBe(o.length); }
    for (const c of Object.values(CLASSES)) for (const s of c.spells) expect(SKILLS[s]).toBeDefined();
  });
  it('has a way back through every exit, in the opposite direction', () => {
    for (const [id, r] of Object.entries(ROOMS)) for (const [d, to] of Object.entries({ ...r.exits, ...r.hidden_exits }) as [Dir, string][]) {
      const back = { ...ROOMS[to].exits, ...ROOMS[to].hidden_exits };
      const dirs = Object.entries(back).filter(([, t]) => t === id).map(([k]) => k);
      expect(dirs.length, `${to} has no way back to ${id}`).toBeGreaterThan(0);
      if (id !== 'old_bridge' && to !== 'old_bridge') expect(dirs, `${id} ${d} ${to}`).toContain(OPPOSITE[d]);
    }
  });
  it('can reach every room', () => {
    const seen = new Set(['village_square']);
    for (const id of seen) for (const to of Object.values({ ...ROOMS[id].exits, ...ROOMS[id].hidden_exits })) seen.add(to!);
    expect(seen.size).toBe(Object.keys(ROOMS).length);
  });
});

describe('audited bugs stay fixed', () => {
  it('fleeing the Goblin Chief does not lose the Moon Key', () => {
    const g = make('rogue'); g.s.previous = 'dark_tunnel';
    walkInto(g, 'dark_tunnel', 'east');
    expect(g.inCombat).toBe(true);
    for (let i = 0; g.inCombat && i < 50; i++) { g.p.hp = g.stats.maxHp; g.flee(); }
    expect(g.s.location).toBe('dark_tunnel');
    expect(g.s.roomEnemies.goblin_nest).toContain('goblin_chief');
    strong(g); g.move('east'); g.p.hp = 9999; g.p.level = 40;
    fight(g);
    expect(g.has('moon_key')).toBe(true);
  });
  it('the Moon Guardian cannot be escaped, and the relic cannot be taken past it', () => {
    const g = make('rogue'); g.s.flags.hasMoonKey = true;
    walkInto(g, 'ancient_gate', 'north');
    expect(g.isBossFight).toBe(true);
    g.p.inventory.push('smoke_bomb');
    expect(g.useBlocked('smoke_bomb')).toMatch(/slipping away/);
    g.flee();
    expect(g.inCombat).toBe(true);
    g.take('moon_relic');
    expect(g.has('moon_relic')).toBe(false);
  });
  it('the gate stays shut without the key', () => {
    const g = make(); g.s.location = 'ancient_gate';
    g.move('north');
    expect(g.s.location).toBe('ancient_gate');
  });
  it('random encounters announce themselves', () => {
    expect(kinds(randomFight().ev)).toContain('encounter');
  });
  it('thrown weapons report their damage', () => {
    const { g } = randomFight(); g.p.inventory.push('throwing_knife');
    const ev = g.use('throwing_knife');
    const hit = ev.find((e) => e.t === 'strike');
    expect(hit && hit.t === 'strike' && hit.amount).toBeGreaterThan(0);
  });
  it('a failed escape is reported, and a fatal one ends the tale', () => {
    let failed = false; let fatal = false;
    for (let s = 1; s < 60 && !(failed && fatal); s++) {
      const { g } = randomFight('warrior', s * 50);
      const before = g.s.rng; g.p.hp = 1; const ev = g.flee();
      if (ev.some((e) => e.t === 'flee' && !e.ok)) failed = true;
      if (g.s.ending === 'defeat') { fatal = true; expect(ev.at(-1)).toEqual({ t: 'ending', id: 'defeat' }); }
      expect(g.s.rng).not.toBe(before);
    }
    expect(failed && fatal).toBe(true);
  });
  it('area skills hit distinct targets', () => {
    const g = make('mage'); g.p.spells.push('chain_lightning'); g.s.flags.hasMoonKey = true; strong(g); g.p.mana = 99;
    walkInto(g, 'ancient_gate', 'north');
    const to = g.skill('chain_lightning').flatMap((e) => (e.t === 'strike' && e.from === 'player' ? [e.to] : []));
    expect(new Set(to).size).toBe(3);
  });
  it('defending is worth a turn against a heavy blow', () => {
    const g = make(); g.s.flags.hasMoonKey = true; walkInto(g, 'ancient_gate', 'north');
    const e = g.s.enemies[0]; e.winding = true; e.intent = 'heavy';
    const open = g.forecast(e)!; const guarded = g.forecast(e, true)!;
    expect(guarded[1]).toBeLessThan(open[0] * 0.5);
  });
  it('reforging is capped at two per weapon', () => {
    const g = make(); g.s.location = 'smithy'; g.p.weapon = 'iron_sword'; g.p.gold = 9999;
    const before = g.stats.attack;
    for (let i = 0; i < 10; i++) g.choose('reforge');
    expect(g.stats.attack - before).toBe(2 * REFORGE_BONUS);
  });
  it('spell lessons ask for a level and a price', () => {
    const g = make('mage'); g.s.location = 'abandoned_shrine'; g.p.gold = 500;
    g.choose('teach'); expect(g.p.spells).not.toContain('chain_lightning');
    g.p.level = 2; g.choose('teach'); expect(g.p.spells).toContain('chain_lightning'); expect(g.p.gold).toBe(460);
  });
  it('buying and selling cannot make money, even with a discount', () => {
    for (const npc of ['merchant_shop', 'smithy', 'witch_hut']) {
      const g = make(); g.s.location = npc; g.s.flags.discount = true;
      for (const id of g.shop) { g.p.gold = 1000; g.buy(id); g.sell(id); expect(g.p.gold, id).toBeLessThan(1000); }
    }
  });
});

describe('combat', () => {
  it('shows intents that always come true', () => {
    for (let s = 1; s < 40; s++) {
      const g = make('warrior', s); g.s.flags.hasMoonKey = true; g.p.level = 8; g.p.hp = g.stats.maxHp;
      walkInto(g, 'ancient_gate', 'north');
      for (let i = 0; g.inCombat && i < 12; i++) {
        const before = g.s.enemies.map((e) => ({ uid: e.uid, intent: e.intent, winding: e.winding }));
        const ev = g.defend();
        for (const b of before) {
          if (g.s.ending || !g.enemy(b.uid)) continue;
          const acted = ev.some((e) => (e.t === 'strike' || e.t === 'miss') && e.from === b.uid);
          if (b.intent === 'windup') expect(ev.some((e) => e.t === 'windup' && e.who === b.uid)).toBe(true);
          if (b.intent === 'attack' || b.intent === 'heavy' || b.intent === 'skill') expect(acted).toBe(true);
          if (b.intent === 'heal') expect(acted).toBe(false);
        }
      }
    }
  });
  it('deals damage inside the forecast unless it is a critical hit', () => {
    for (let s = 1; s < 60; s++) {
      const { g } = randomFight('warrior', s * 31); const e = g.s.enemies[0]; const f = g.forecast(e);
      const ev = g.attack(e.uid);
      const hit = ev.find((x) => x.t === 'strike' && x.from === e.uid);
      if (f && hit?.t === 'strike' && !hit.crit) { expect(hit.amount).toBeGreaterThanOrEqual(f[0]); expect(hit.amount).toBeLessThanOrEqual(f[1]); }
    }
  });
  it('stuns break a wind-up', () => {
    const g = make(); g.p.level = 5; g.p.hp = g.stats.maxHp; walkInto(g, 'dark_tunnel', 'south');
    const e = g.s.enemies[0]; e.intent = 'windup';
    expect(kinds(g.skill('shield_bash', e.uid))).toContain('interrupt');
    expect(e.winding).toBe(false);
  });
  it('allows one item each round', () => {
    const g = make(); g.s.flags.hasMoonKey = true; walkInto(g, 'ancient_gate', 'north');
    g.p.inventory = ['potion', 'potion']; g.p.hp = 5;
    g.use('potion'); expect(g.useBlocked('potion')).toMatch(/one item/);
    g.p.level = 9; g.p.hp = 60; g.defend(); expect(g.useBlocked('potion')).toBeNull();
  });
  it('transforms for a fixed number of rounds and returns every stat', () => {
    const g = make(); g.p.level = 20; g.p.hp = g.stats.maxHp; g.s.flags.hasMoonKey = true; walkInto(g, 'ancient_gate', 'north');
    const base = statsOf(g.p); g.p.charge = 100;
    expect(kinds(g.transform())).toContain('transform');
    expect(g.stats.attack).toBe(base.attack + 5);
    let ev: GameEvent[] = [];
    for (let i = 0; i < FORM_ROUNDS; i++) ev = g.defend();
    expect(kinds(ev)).toContain('revert');
    expect(g.stats).toEqual(base);
  });
  it('reports the health the UI should show after every hit', () => {
    for (let s = 1; s < 30; s++) {
      const { g } = randomFight('rogue', s * 17); const shown = new Map(g.s.enemies.map((e) => [e.uid, e.hp]));
      while (g.inCombat && !g.s.ending) for (const e of fightTurn(g, 'smart')) if (e.t === 'strike' && typeof e.to === 'number') { shown.set(e.to, shown.get(e.to)! - e.amount); expect(e.hp).toBe(Math.max(0, shown.get(e.to)!)); }
        else if (e.t === 'dot' && typeof e.who === 'number') shown.set(e.who, e.hp);
        else if (e.t === 'heal' && typeof e.who === 'number') shown.set(e.who, e.hp);
    }
  });
  it('replays identically from the same seed', () => {
    const play = () => { const g = make('mage', 99); g.move('north'); fight(g); return JSON.stringify(g.s); };
    expect(play()).toBe(play());
  });
});

describe('world', () => {
  it('opens the cellar and the gorge road by searching', () => {
    const g = make(); g.s.location = 'watchtower_ruins';
    expect(g.exits().some((e) => e.to === 'watchtower_cellar')).toBe(false);
    g.search(); expect(g.exits().some((e) => e.to === 'watchtower_cellar')).toBe(true);
    g.s.location = 'old_bridge'; g.search();
    expect(g.exits().some((e) => e.to === 'cave_entrance')).toBe(true);
    expect(g.exits('cave_entrance').some((e) => e.to === 'old_bridge')).toBe(true);
  });
  it('restores a hero at a hearth and spends rations in the wild', () => {
    const g = make(); g.p.hp = 3; g.p.rations = 0; g.rest();
    expect(g.p.hp).toBe(g.stats.maxHp); expect(g.p.rations).toBe(3);
    g.s.location = 'ancient_gate'; g.p.hp = 3; g.rest(); expect(g.p.rations).toBe(2); expect(g.p.hp).toBeGreaterThan(20);
  });
  it('never drops or sells quest items', () => {
    const g = make(); g.p.inventory.push('moon_key'); g.drop('moon_key'); g.s.location = 'smithy'; g.sell('moon_key');
    expect(g.has('moon_key')).toBe(true); expect(sellValue('wolf_pelt')).toBeGreaterThan(0);
  });
  it('unlocks class skills by level', () => {
    const g = make('rogue'); expect(skillsOf(g.p).map((s) => s.id)).toEqual(['backstab', 'venom_strike']);
    g.p.level = 5; expect(skillsOf(g.p)).toHaveLength(4);
  });
});
