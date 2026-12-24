import { app } from '../app';
import { FORMS } from '../engine/content';
import { CHARGE_MAX, nextXp } from '../engine/engine';
import type { Status } from '../engine/types';
import type { PanelId } from './panels';
import { $, glyph, h } from './dom';

export class Hud {
  last: Partial<Record<Status, number>> = {};
  private el: Record<string, HTMLElement> = {};
  private built = false; private maxHp = 1; private maxMana = 1;
  private build() {
    const e = this.el; const span = (k: string, tag: 'span' | 'i' | 'b' | 'div' = 'span', cls = '') => (e[k] = h(tag, { class: cls }));
    const tab = (id: PanelId, icon: string, name: string, key: string) => h('button', { class: 'tab', 'aria-label': name, tip: `<b>${name}</b> <kbd>${key}</kbd>`, onclick: () => (app.panelOpen ? app.closePanel() : app.openPanel(id)) }, glyph(icon));
    e.moon = h('button', { class: 'moon', 'aria-label': 'Moon charge', onclick: () => { if (app.busy) return app.hurry(); if (app.game.canTransform()) app.act(() => app.game.transform()); } }, h('span', { class: 'disc' }), h('span', { class: 'shade' }), h('kbd', null, 'Q'));
    const root = h('div', { class: 'hud' },
      h('header', null, h('div', { class: 'place' }, span('region', 'span', 'region'), h('h1', null, span('name')), h('button', { class: 'goal', onclick: () => app.openPanel('journal') }, span('goal'))),
        h('nav', { 'aria-label': 'Menus' }, tab('map', 'map', 'Map', 'M'), tab('bag', 'bag', 'Belongings', 'B'), tab('hero', 'hero', 'Hero', 'C'), tab('journal', 'book', 'Journal', 'J'), tab('menu', 'menu', 'Menu', 'Esc'))),
      h('div', { class: 'vitals' }, e.moon, h('div', { class: 'stack' },
        h('div', { class: 'line' }, span('who', 'b'), span('lvl', 'span', 'lvl'), span('gold', 'span', 'purse')),
        (e.hpBar = h('div', { class: 'meter hp', role: 'img' }, span('hpGhost', 'i', 'ghost'), span('hpFill', 'i', 'fill'), span('hpNum', 'b'))),
        (e.mpBar = h('div', { class: 'meter mana', role: 'img' }, span('mpFill', 'i', 'fill'), span('mpNum', 'b'))),
        h('div', { class: 'meter xp', tip: 'Experience' }, span('xpFill', 'i', 'fill')), span('chips', 'div', 'chips'))));
    $('#hud').replaceChildren(root); this.built = true;
  }
  show() { if (!this.built) this.build(); $('#hud').classList.add('on'); this.sync(); }
  hide() { $('#hud').classList.remove('on'); }
  place(name: string, region: string) { this.el.name.textContent = name; this.el.region.textContent = region; }
  hp(v: number) { this.el.hpFill.style.width = this.el.hpGhost.style.width = `${(v / this.maxHp) * 100}%`; this.el.hpNum.textContent = `${v} / ${this.maxHp}`; this.el.hpBar.classList.toggle('low', v / this.maxHp < 0.3); this.el.hpBar.setAttribute('aria-label', `Health ${v} of ${this.maxHp}`); }
  mana(v: number) { this.el.mpFill.style.width = `${(v / this.maxMana) * 100}%`; this.el.mpNum.textContent = `${v} / ${this.maxMana}`; this.el.mpBar.setAttribute('aria-label', `Mana ${v} of ${this.maxMana}`); }
  pulse(k: 'hp') { const b = this.el[`${k}Bar`]; b.classList.remove('pulse'); void b.offsetWidth; b.classList.add('pulse'); }
  charge(v: number) {
    const m = this.el.moon; const p = app.game.p; const on = p.transform > 0; const k = on ? p.transform / 4 : v / CHARGE_MAX; m.style.setProperty('--k', String(k)); m.classList.toggle('full', k >= 1 && !on); m.classList.toggle('form', on);
    m.dataset.tip = on ? `<b>${FORMS[p.cls].name}</b><p>${p.transform} rounds left. ${FORMS[p.cls].perks}.</p>` : `<b>Moon charge ${Math.round(v)}%</b><p>Fills as blows land. When the moon is full, become the ${FORMS[p.cls].name} for 4 rounds: ${FORMS[p.cls].perks}.</p>`;
  }
  chips(s: Partial<Record<Status, number>>) { this.last = s; app.combat.chips(this.el.chips, s); if (app.game.p.blessing > 0) this.el.chips.prepend(h('span', { class: 'chip good', tip: '<b>Blessed</b><p>+1 attack and defense for this many fights.</p>' }, 'Blessed', h('i', null, app.game.p.blessing))); }
  sync() {
    if (!this.built || !app.game) return;
    const g = app.game; const p = g.p; const st = g.stats; const e = this.el; this.maxHp = st.maxHp; this.maxMana = Math.max(1, st.maxMana);
    e.who.textContent = p.name; e.lvl.textContent = `Level ${p.level}`; e.gold.textContent = `${p.gold} gold`; this.hp(p.hp); e.mpBar.hidden = !st.maxMana; this.mana(p.mana); e.xpFill.style.width = `${(p.xp / nextXp(p.level)) * 100}%`;
    this.charge(p.charge); this.chips(p.statuses); e.goal.textContent = g.objective().text;
  }
}
