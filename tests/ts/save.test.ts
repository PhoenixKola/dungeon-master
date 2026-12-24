import { describe, expect, it } from 'vitest';
import { Game } from '../../src/engine/engine';
import { fromLegacy, parse, SaveError, Saves, validate } from '../../src/save';

class Mem { m = new Map<string, string>(); getItem(k: string) { return this.m.get(k) ?? null; } setItem(k: string, v: string) { this.m.set(k, v); } removeItem(k: string) { this.m.delete(k); } }
const state = () => Game.create('Ada', 'mage', 'hard', 5).s;

describe('saves', () => {
  it('round-trips, in and out of a fight', () => {
    const g = Game.create('Ada', 'rogue', 'normal', 5); g.s.location = 'dark_tunnel'; g.move('east');
    const s = new Saves(new Mem()); expect(s.write('1', g.s)).toBe(true);
    expect(s.read('1')!.state).toEqual(g.s);
    const h = new Game(s.read('1')!.state); h.attack(); g.attack(); expect(h.s).toEqual(g.s);
  });
  it('rejects damaged files with a readable reason and leaves nothing half-applied', () => {
    const bad: [string, (s: any) => void][] = [
      ['item', (s) => s.player.inventory.push('excalibur')], ['room', (s) => { s.location = '__proto__'; }], ['hp', (s) => { s.player.hp = 'lots'; }],
      ['nan', (s) => { s.player.gold = null; }], ['class', (s) => { s.player.cls = 'constructor'; }], ['slot', (s) => { s.player.weapon = 'potion'; }], ['world', (s) => { delete s.roomItems.smithy; }],
    ];
    for (const [n, f] of bad) { const s = structuredClone(state()); f(s); expect(() => validate(s), n).toThrow(SaveError); }
    for (const t of ['', '[]', 'null', '{}', '{"v":3}', '{"player":{}}', 'x']) expect(() => parse(t), t).toThrow(SaveError);
  });
  it('treats a corrupt slot as empty and keeps achievements apart from saves', () => {
    const m = new Mem(); const s = new Saves(m); s.setAchievements(['rich']); m.setItem('dma.save.1', '{oops');
    expect(s.read('1')).toBeNull(); s.write('auto', state()); s.clear('auto'); expect(s.achievements()).toEqual(['rich']);
  });
  it('reports a full disk instead of throwing', () => {
    const s = new Saves({ getItem: () => null, setItem: () => { throw new Error('quota'); }, removeItem: () => {} });
    expect(s.write('1', state())).toBe(false);
  });
  it('imports a save from the original game', () => {
    const old = {
      player: { name: 'Old Hero', class_name: 'Mage', hp: 46, max_hp: 48, level: 5, xp: 11, gold: 83, mana: 32, inventory: ['moon_ring', 'moon_key', 'potion'], accessory: 'moon_ring', weapon: null, armor: null, location: 'smithy', spells: ['firebolt', 'heal'], rooms_visited: ['village_square', 'smithy', 'goblin_nest'], flags: { quest_started: true, moon_key_found: true, spider_bounty_paid: true }, difficulty: 'normal' },
      rooms: { goblin_nest: { enemy_ids: [], items: [] } }, _save_version: 2,
    };
    const s = fromLegacy(old);
    expect(s.player).toMatchObject({ name: 'Old Hero', cls: 'mage', level: 5, gold: 83, accessory: 'moon_ring', inventory: ['moon_key', 'potion'] });
    expect(s.flags).toMatchObject({ hasMoonKey: true, spiderBounty: true }); expect(s.roomEnemies.goblin_nest).toEqual([]);
  });
  it('rescues an old save that lost the Moon Key to the flee bug', () => {
    const s = fromLegacy({ player: { name: 'A', class_name: 'Rogue', hp: 9, level: 2, inventory: [], location: 'village_square', rooms_visited: ['goblin_nest'], flags: {} }, rooms: { goblin_nest: { enemy_ids: [], items: [] } } });
    expect(s.roomEnemies.goblin_nest).toContain('goblin_chief');
  });
});
