import { playthrough, staged, type Style } from './bot';
import type { ClassId, Slot } from '../../src/engine/types';

const N = 300; const classes: ClassId[] = ['warrior', 'rogue', 'mage'];
const T1: Record<ClassId, Partial<Record<Slot, string>>> = { warrior: { weapon: 'iron_sword' }, rogue: { weapon: 'iron_sword' }, mage: {} };
const T2: Record<ClassId, Partial<Record<Slot, string>>> = { warrior: { weapon: 'steel_blade', armor: 'chain_mail' }, rogue: { weapon: 'shadow_dagger', armor: 'leather_armor' }, mage: { weapon: 'arcane_staff' } };
const T3: Record<ClassId, Partial<Record<Slot, string>>> = { warrior: { weapon: 'war_axe', armor: 'plate_armor', accessory: 'chain_charm' }, rogue: { weapon: 'assassins_kiss', armor: 'shadow_cloak' }, mage: { weapon: 'arcane_staff', armor: 'mage_robe' } };
const stages: [string, number, typeof T1][] = [['spider_hollow', 2, T1], ['watchtower_cellar', 2, T1], ['goblin_nest', 1, T1], ['goblin_nest', 3, T2], ['troll_den', 4, T2], ['drowned_causeway', 4, T2], ['frostfall_cave', 4, T2], ['sunken_crypt', 5, T2], ['frostfall_depths', 5, T3], ['crypt_depths', 6, T3], ['ancient_chamber', 6, T3]];
console.log('room@level'.padEnd(24), classes.map((c) => c.padEnd(26)).join(''), '(win% smart / masher, rounds, hp left)');
for (const [room, lvl, kit] of stages) {
  const cells = classes.map((c) => {
    const run = (style: Style, d: 'normal' | 'hard' = 'normal') => Array.from({ length: N }, (_, i) => staged(c, d, i * 7919 + 1, room, lvl, style, kit[c]));
    const s = run('smart'); const m = run('masher'); const w = (r: typeof s) => Math.round((r.filter((x) => x.won).length / N) * 100);
    const avg = (f: (x: (typeof s)[0]) => number) => s.reduce((a, x) => a + f(x), 0) / N;
    return `${w(s)}/${w(m)} r${avg((x) => x.rounds).toFixed(1)} hp${Math.round(avg((x) => x.left) * 100)}% h${w(run('smart', 'hard'))}`.padEnd(26);
  });
  console.log(`${room}@${lvl}`.padEnd(24), cells.join(''));
}
for (const full of [true, false]) for (const d of ['story', 'normal', 'hard'] as const) for (const c of classes) {
  const M = 60; const rs = Array.from({ length: M }, (_, i) => playthrough(c, d, i * 104729 + 3, 'hero', full).r);
  const fell: Record<string, number> = {}; rs.forEach((r) => { if (r.fell) fell[r.fell] = (fell[r.fell] ?? 0) + 1; });
  console.log(`${full ? 'full ' : 'rush '} ${d} ${c}: win ${Math.round((rs.filter((r) => r.ending === 'hero').length / M) * 100)}% level ${(rs.reduce((a, r) => a + r.level, 0) / M).toFixed(1)} actions ${Math.round(rs.reduce((a, r) => a + r.actions, 0) / M)} fell ${JSON.stringify(fell)}`);
}
