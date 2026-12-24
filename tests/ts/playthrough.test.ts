import { describe, expect, it } from 'vitest';
import type { ClassId, EndingId } from '../../src/engine/types';
import { validate } from '../../src/save';
import { playthrough, staged } from './bot';

const classes: ClassId[] = ['warrior', 'rogue', 'mage'];
const rate = (n: number, f: (seed: number) => boolean) => Array.from({ length: n }, (_, i) => f(i * 7919 + 1)).filter(Boolean).length / n;

describe('whole tales', () => {
  for (const cls of classes) for (const end of ['hero', 'greed', 'power', 'cleanse'] as EndingId[]) {
    it(`${cls} can reach the ${end} ending`, () => {
      const { g, r } = playthrough(cls, 'story', 11, end, true);
      expect(r.ending).toBe(end);
      expect(g.achievements.has(`${end}_ending`)).toBe(true);
      expect(g.s.visited).toHaveLength(24);
      expect(() => validate(g.s)).not.toThrow();
    });
  }
});

describe('balance', () => {
  const gear = { warrior: { weapon: 'war_axe', armor: 'plate_armor' }, rogue: { weapon: 'assassins_kiss', armor: 'shadow_cloak' }, mage: { weapon: 'arcane_staff', armor: 'mage_robe' } };
  for (const cls of classes) {
    it(`the final fight rewards a ${cls} who thinks`, () => {
      expect(rate(120, (s) => staged(cls, 'normal', s, 'ancient_chamber', 7, 'smart', gear[cls]).won)).toBeGreaterThan(0.6);
      expect(rate(120, (s) => staged(cls, 'normal', s, 'ancient_chamber', 7, 'masher', gear[cls]).won)).toBeLessThan(0.35);
    });
    it(`a ${cls} can finish on normal and story`, () => {
      expect(rate(25, (s) => playthrough(cls, 'normal', s, 'hero', true).r.ending === 'hero')).toBeGreaterThan(0.75);
      expect(rate(25, (s) => playthrough(cls, 'story', s, 'hero', true).r.ending === 'hero')).toBeGreaterThan(0.95);
    });
  }
});
