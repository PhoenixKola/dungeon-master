import { app } from '../app';
import { audio } from '../audio/audio';
import { CLASSES, DIFFICULTY, FORMS } from '../engine/content';
import type { ClassId, Difficulty } from '../engine/types';
import { MOODS, stage } from '../fx/stage';
import { $, h } from './dom';
import { openPanel } from './panels';

export function showTitle() {
  void stage.show('title', { ...MOODS.moon, fogAmt: 0.45, water: 0 }, 1600); stage.soften(false, 0.95);
  const auto = app.saves.read('auto'); const any = auto || (['1', '2', '3'] as const).some((s) => app.saves.read(s));
  const b = (t: string, f: () => void, cls = '', sub = '') => h('button', { class: `tbtn ${cls}`, onclick: () => { audio.sfx('click'); f(); }, onpointerenter: () => audio.sfx('hover', 0.5) }, t, sub ? h('small', null, sub) : '');
  $('#screen').replaceChildren(h('div', { class: 'title' }, h('div', { class: 'logo' }, h('h1', null, 'Dungeon Master'), h('p', null, 'The Moon Relic')),
    h('div', { class: 'tmenu' }, auto ? b('Continue', () => void app.load(auto.state), 'first', `${auto.state.player.name}, level ${auto.state.player.level}`) : '', b('New tale', () => app.create(), auto ? '' : 'first'), any ? b('Load tale', () => openPanel('load')) : b('Import tale', () => openPanel('load')), b('Deeds', () => openPanel('feats')), b('Settings', () => openPanel('settings')), 'desktop' in window ? b('Quit', () => window.close()) : '')));
  setTimeout(() => $('#screen').querySelector<HTMLElement>('.tbtn')?.focus({ preventScroll: true }), 80);
}
const BLURB: Record<ClassId, [string, string]> = { warrior: ['Stand and endure', 'Heavy armour, a shield that stuns, and the patience to outlast anything.'], rogue: ['Strike and vanish', 'Critical blows, poison, and never being where the axe lands.'], mage: ['Burn and mend', 'Fire, frost and lightning. Fragile, until the mana runs hot.'] };
export function showCreate() {
  let cls: ClassId = 'warrior'; let diff: Difficulty = 'normal';
  const name = h('input', { type: 'text', maxlength: 20, placeholder: 'Your name', 'aria-label': 'Your name', autocomplete: 'off', spellcheck: 'false' });
  const go = () => { audio.sfx('levelup', 0.7); void app.begin(name.value, cls, diff); };
  const draw = () => {
    const c = CLASSES[cls]; const max = { hp: 40, attack: 8, mana: 20, crit: 0.2 };
    const meter = (n: string, v: number, m: number) => h('li', null, h('span', null, n), h('i', null, h('b', { style: `width:${(v / m) * 100}%` })));
    $('#screen').replaceChildren(h('div', { class: 'create' }, h('h1', null, 'Who answers the call?'),
      h('div', { class: 'heroes', role: 'radiogroup', 'aria-label': 'Calling' }, (Object.keys(CLASSES) as ClassId[]).map((k) => h('button', { class: `pickhero ${k}${k === cls ? ' on' : ''}`, role: 'radio', 'aria-checked': k === cls ? 'true' : 'false', 'data-k': k, onclick: () => { if (cls !== k) { cls = k; audio.sfx({ warrior: 'guard', rogue: 'shadow', mage: 'arcane' }[k], 0.6); const v = name.value; draw(); name.value = v; $('#screen').querySelector<HTMLElement>(`[data-k=${k}]`)?.focus({ preventScroll: true }); } } }, h('img', { src: `./art/${k}.webp`, alt: '' }), h('span', null, k)))),
      h('div', { class: 'choose' }, h('div', { class: 'about' }, h('h2', null, BLURB[cls][0]), h('p', null, BLURB[cls][1]), h('p', { class: 'form' }, 'Beneath the full moon: ', h('b', null, FORMS[cls].name))), h('ul', { class: 'meters' }, meter('Health', c.hp, max.hp), meter('Attack', c.attack, max.attack), meter('Critical', c.crit_chance, max.crit), meter('Mana', c.mana, max.mana)),
        h('div', { class: 'setup' }, name, h('div', { class: 'seg', role: 'radiogroup', 'aria-label': 'Difficulty' }, (Object.keys(DIFFICULTY) as Difficulty[]).map((d) => h('button', { class: d === diff ? 'on' : '', role: 'radio', 'aria-checked': d === diff ? 'true' : 'false', 'data-d': d, onclick: () => { diff = d; audio.sfx('click'); const v = name.value; draw(); name.value = v; $('#screen').querySelector<HTMLElement>(`[data-d=${d}]`)?.focus({ preventScroll: true }); } }, DIFFICULTY[d].label))), h('small', null, DIFFICULTY[diff].desc), h('div', { class: 'row' }, h('button', { class: 'btn', onclick: () => app.title() }, 'Back'), h('button', { class: 'btn primary', onclick: go }, 'Begin the tale'))))));
  };
  name.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
  draw(); stage.soften(true, 0.5); $('#screen').querySelector<HTMLElement>('.pickhero.on')?.focus({ preventScroll: true });
}
