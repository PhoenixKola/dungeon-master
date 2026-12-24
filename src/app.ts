import { audio } from './audio/audio';
import { ACHIEVEMENTS, ENDINGS, ITEMS, MONSTERS, NPCS, ROOMS } from './engine/content';
import { Game } from './engine/engine';
import type { ClassId, Difficulty, Dir, EndingId, GameEvent, State } from './engine/types';
import { clock } from './fx/clock';
import { moodOf, stage } from './fx/stage';
import { Saves, type SlotId } from './save';
import { settings } from './settings';
import { Combat } from './ui/combat';
import { $, esc, glyph, h, itemIcon, rarity, touch } from './ui/dom';
import { Explore } from './ui/explore';
import { Hud } from './ui/hud';
import { closePanel, openPanel, panelOpen, refreshPanel, type PanelId } from './ui/panels';
import { showCreate, showTitle } from './ui/title';

export const REGION_NAME: Record<string, string> = { village: 'The Village', forest: 'The Greenwood', moon: 'The Moonlands', caves: 'The Hollow Hills', frost: 'Frostfall', mire: 'The Mire' };
type Mode = 'title' | 'create' | 'play' | 'ending';

class App {
  game!: Game; saves = new Saves(localStorage); mode: Mode = 'title'; busy = false;
  hud = new Hud(); combat = new Combat(); explore = new Explore();
  log: { text: string; speaker?: string }[] = [];
  private queued: (() => GameEvent[]) | null = null; private batch: GameEvent[] = []; private modalDone: (() => void) | null = null;

  // ---- lifecycle
  title() {
    this.mode = 'title'; this.combat.reset(); this.explore.clear(); this.hud.hide(); this.closeModal(); closePanel(true); stage.desaturate(false, 300);
    document.documentElement.style.setProperty('--accent', '#c9cdf6'); audio.score('m_title', 1500); audio.ambience('amb_night'); showTitle();
  }
  create() { this.mode = 'create'; showCreate(); }
  async begin(name: string, cls: ClassId, diff: Difficulty) {
    this.log = []; this.game = Game.create(name, cls, diff, undefined, this.saves.achievements());
    $('#screen').replaceChildren(); this.mode = 'play'; this.busy = true;
    await this.prologue(); this.busy = false; await this.resume(true);
  }
  async load(state: State) {
    this.combat.reset(); this.explore.clear(); this.closeModal(); closePanel(true); stage.desaturate(false, 200);
    this.log = []; this.game = new Game(state, this.saves.achievements()); $('#screen').replaceChildren(); this.mode = 'play'; await this.resume(false);
  }
  private async resume(first: boolean) {
    stage.soften(false);
    this.hud.show();
    const g = this.game; await this.play([{ t: 'room', id: g.s.location, first }, ...(g.inCombat ? [{ t: 'encounter', enemies: g.s.enemies.map((e) => e.uid), boss: g.isBossFight, ambush: false } as GameEvent] : [])]);
    if (first) this.hint('move', touch ? 'Choose a road at the edge of the scene. Touch people to speak with them.' : 'Choose a road at the edge of the scene, or press an arrow key. Speak to people with E.');
  }
  private prologue() {
    const lines = ['There was a relic that kept the moon.', 'It was stolen from the shrine and carried down into the hills, and since that night the moon has been coming apart.', `The village has asked for someone brave. It got ${this.game.p.name}.`];
    return new Promise<void>((done) => {
      let i = -1; const p = h('p'); const el = h('div', { class: 'prologue', onclick: () => next() }, p, h('small', null, 'Continue'));
      const next = () => { i++; if (i >= lines.length) { el.classList.add('out'); setTimeout(() => el.remove(), 600); this.anyKey = null; done(); return; } p.classList.remove('in'); void p.offsetWidth; p.textContent = lines[i]; p.classList.add('in'); };
      this.anyKey = next; $('#screen').replaceChildren(el); next();
    });
  }
  anyKey: (() => void) | null = null;

  // ---- actions
  /** Runs an action now, or right after the current animation, which is hurried along. */
  act(fn: () => GameEvent[]) {
    if (this.mode !== 'play') return;
    if (this.modalDone) return;
    if (this.busy) { this.queued = fn; this.hurry(); return; }
    void this.play(fn());
  }
  hurry() { clock.rush = true; }
  async play(events: GameEvent[]) {
    this.busy = true; this.batch = events; document.body.classList.add('busy');
    try { for (const e of events) await this.handle(e); } finally { this.busy = false; clock.rush = false; document.body.classList.remove('busy'); }
    if (this.mode !== 'play') { this.queued = null; return; }
    this.refresh(); this.autosave();
    const q = this.queued; this.queued = null;
    if (q && !this.modalDone) void this.play(q());
  }
  refresh() { this.hud.sync(); if (this.combat.active) this.combat.refresh(); else this.explore.render(); refreshPanel(); }
  private autosave() { const s = this.game.s; if (!this.game.inCombat && !s.ending && !this.saves.write('auto', s)) this.toast('Your progress could not be saved. Storage is full.', 'bad'); }
  saveTo(id: SlotId) { if (this.game.inCombat) { this.toast('You cannot save during a fight.', 'bad'); return false; } const ok = this.saves.write(id, this.game.s); this.toast(ok ? 'Tale saved.' : 'That could not be saved. Storage is full.', ok ? 'good' : 'bad'); return ok; }
  move(dir: Dir) {
    if (this.combat.active) return;
    if (!this.busy && !this.game.exits().some((e) => e.dir === dir)) return;
    this.act(() => { audio.sfx('step'); return this.game.move(dir); });
  }
  /** Walks a known route, stopping the moment anything happens. */
  travel(to: string) {
    const path = this.game.route(to); if (!path?.length || this.busy) return;
    closePanel(); audio.sfx('step');
    this.act(() => {
      let ev: GameEvent[] = [];
      for (const d of path) { ev = this.game.move(d); if (this.game.inCombat || ev.some((e) => e.t !== 'room')) break; }
      return ev;
    });
  }

  private async handle(e: GameEvent) {
    if (e.t === 'say') { this.log.push({ text: e.text, speaker: e.speaker }); if (this.log.length > 200) this.log.shift(); $('#live').textContent = e.text; }
    if (this.combat.active && (await this.combat.handle(e))) return;
    switch (e.t) {
      case 'room': {
        const r = ROOMS[e.id]; closePanel(true); this.explore.clear(); document.documentElement.style.setProperty('--accent', moodOf(r.region, e.id).accent); audio.room(e.id, r.region);
        this.hud.place(r.name, REGION_NAME[r.region]); const done = stage.show(e.id, moodOf(r.region, e.id), 950); if (e.first) this.banner(r.name, REGION_NAME[r.region], 1900);
        this.explore.caption(r.description, true); await Promise.race([done, clock.wait(700)]);
        stage.prefetch(this.game.exits(e.id).map((x) => x.to)); return;
      }
      case 'encounter': document.querySelector('.hint')?.remove(); this.explore.clear(); closePanel(true); await this.combat.enter(e.enemies, e.boss, e.ambush); this.hint('fight', 'Every enemy shows its next move above its head. Guard when a heavy blow is coming.'); return;
      case 'say': if (e.speaker && this.explore.talking) this.explore.speak(e.text); else if (this.combat.active) this.toast(e.text, e.tone); else this.explore.caption(e.text, false, e.tone); return;
      case 'item': { const v = this.batch.find((x) => x.t === 'victory'); if (v && v.t === 'victory' && v.loot.includes(e.id)) return; audio.sfx(ITEMS[e.id].type === 'quest' ? 'achievement' : 'item'); this.toast(`<span class="${rarity(e.id)}">${ITEMS[e.id].name}</span>`, 'item', e.id); return; }
      case 'lost': if (ITEMS[e.id].type === 'consumable') audio.sfx('potion'); return;
      case 'gold': if (this.batch.some((x) => x.t === 'victory')) return; audio.sfx('coin'); this.toast(`${e.amount} gold`, 'item', 'gold'); return;
      case 'heal': audio.sfx('heal', 0.7); this.hud.hp(e.hp); this.hud.pulse('hp'); return;
      case 'mana': this.hud.mana(e.mana); return;
      case 'reveal': audio.sfx('unlock'); stage.shake(16); await clock.wait(400); return;
      case 'rest': audio.sfx('rest'); stage.soften(true, 0.05); await clock.wait(1100); stage.soften(false); return;
      case 'shop': setTimeout(() => this.openPanel('shop')); return;
      case 'levelup': await this.levelUp(e); return;
      case 'mastery': this.toast('A spell grows stronger in your hands.', 'good'); return;
      case 'achievement': this.saves.setAchievements(this.game.achievements); audio.sfx('achievement'); this.toast(`<b>${ACHIEVEMENTS[e.id][0]}</b><br>${ACHIEVEMENTS[e.id][1]}`, 'trophy', 'moon_relic'); return;
      case 'victory': await this.spoils(e); return;
      case 'ending': await this.ending(e.id); return;
    }
  }

  // ---- overlays
  toast(html: string, tone = 'info', icon?: string) {
    const box = $('#toasts'); const el = h('div', { class: `toast ${tone}` }, icon ? itemIcon(icon) : '', h('span', { html: tone === 'item' || tone === 'trophy' ? html : esc(html) }));
    while (box.children.length > 4) box.firstElementChild!.remove();
    box.append(el); setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 400); }, tone === 'trophy' ? 4600 : 2900);
  }
  hint(id: string, text: string) { const k = `dma.hint.${id}`; if (localStorage.getItem(k)) return; localStorage.setItem(k, '1'); document.querySelector('.hint')?.remove(); const el = h('div', { class: 'hint' }, text); $('#game').append(el); setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 600); }, 7500); }
  banner(title: string, sub = '', ms = 1500) { document.querySelector('.banner')?.remove(); const el = h('div', { class: 'banner', style: `animation-duration:${ms + 500}ms` }, h('h2', null, title), sub ? h('p', null, sub) : ''); $('#game').append(el); setTimeout(() => el.remove(), ms + 500); }
  callout(text: string, foe: boolean) { document.querySelector('.callout')?.remove(); const el = h('div', { class: `callout ${foe ? 'foe' : ''}` }, text); $('#world').append(el); setTimeout(() => el.remove(), 1100); }
  hurt(big: boolean) { const el = h('div', { class: `hurt ${big ? 'big' : ''}` }); $('#game').append(el); setTimeout(() => el.remove(), 520); }
  modal(body: HTMLElement, o: { close?: string; auto?: number; cls?: string } = {}): Promise<void> {
    return new Promise((done) => {
      clock.rush = false;
      const finish = () => { if (this.modalDone !== finish) return; this.modalDone = null; box.classList.add('out'); setTimeout(() => box.remove(), 260); done(); };
      const box = h('div', { class: `modal ${o.cls ?? ''}`, role: 'dialog', 'aria-modal': 'true' }, body, o.close ? h('button', { class: 'btn primary', onclick: finish }, o.close) : '');
      this.modalDone = finish; $('#modal').replaceChildren(box); setTimeout(() => box.querySelector<HTMLElement>('.btn.primary')?.focus({ preventScroll: true }), 60);
      if (o.auto) setTimeout(finish, o.auto);
    });
  }
  /** Enter, Space or a click anywhere dismisses the message on top. */
  dismiss(): boolean { if (!this.modalDone) return false; this.modalDone(); return true; }
  get modalUp() { return !!this.modalDone; }
  private closeModal() { this.modalDone = null; $('#modal').replaceChildren(); }
  async spoils(e: Extract<GameEvent, { t: 'victory' }>) {
    const loot = e.loot.map((id) => h('div', { class: `spoil ${rarity(id)}` }, itemIcon(id), h('span', null, ITEMS[id].name)));
    const body = h('div', { class: 'spoils' }, h('h2', null, e.boss ? `${MONSTERS[e.foes.find((f) => MONSTERS[f].ai_tag === 'boss')!].name} has fallen` : 'Victory'), h('p', { class: 'gains' }, h('span', null, `${e.xp} experience`), e.gold ? h('span', null, `${e.gold} gold`) : '', e.flawless ? h('span', { class: 'gold' }, 'Untouched') : ''), loot.length ? h('div', { class: 'loot' }, loot) : '');
    const special = e.boss || e.loot.some((id) => ['quest', 'equipment'].includes(ITEMS[id].type));
    await this.modal(body, { close: special ? 'Continue' : undefined, auto: special ? undefined : 1900 / settings.speed, cls: special ? 'dark' : 'light' });
  }
  private async levelUp(e: Extract<GameEvent, { t: 'levelup' }>) {
    audio.sfx('levelup'); stage.flash(0xf2d38a, 0.3, 700); this.hud.sync();
    await this.modal(h('div', { class: 'level' }, h('div', { class: 'num-big' }, e.level), h('h2', null, 'You have grown stronger'), h('ul', null, e.gains.map((g) => h('li', null, g))), e.unlocks.length ? h('p', { class: 'unlocks' }, 'New: ', h('b', null, e.unlocks.join(', '))) : ''), { close: 'Continue', cls: 'dark' });
  }
  private async ending(id: EndingId) {
    this.mode = 'ending'; const t = this.game.s.tally; const e = ENDINGS[id]; closePanel(true); this.explore.clear(); this.hud.hide(); this.queued = null;
    if (id === 'defeat') {
      audio.sfx('defeat'); const last = this.saves.read('auto'); if (last) { last.state.tally.deaths = t.deaths; this.saves.write('auto', last.state); }
      await clock.wait(900); this.combat.reset();
      $('#screen').replaceChildren(h('div', { class: 'end defeat' }, h('h1', null, e.title), h('p', null, e.text), h('div', { class: 'row' }, last ? h('button', { class: 'btn primary', onclick: () => void this.load(this.saves.read('auto')!.state) }, 'Rise again') : '', h('button', { class: 'btn', onclick: () => this.title() }, 'Leave the valley'))));
    } else {
      this.saves.clear('auto'); this.combat.reset(); audio.score('m_ending', 1200); stage.flash(id === 'power' ? 0xa070ff : 0xffffff, 0.9, 2600);
      void stage.show({ hero: 'abandoned_shrine', greed: 'title', power: 'ancient_chamber', cleanse: 'moonwell' }[id], moodOf('moon'), 2200); stage.soften(false, 0.55);
      const m = Math.max(1, Math.round(t.seconds / 60));
      $('#screen').replaceChildren(h('div', { class: 'end' }, h('small', null, 'An ending'), h('h1', null, e.title), h('p', null, e.text), h('dl', null, ...[['Level', this.game.p.level], ['Foes slain', t.slain], ['Places found', `${this.game.s.visited.length} of ${Object.keys(ROOMS).length}`], ['Time', m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`]].map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v)))), h('button', { class: 'btn primary', onclick: () => this.title() }, 'Return to the title')));
    }
    setTimeout(() => $('#screen').querySelector<HTMLElement>('.btn')?.focus(), 400);
  }
  openPanel(id: PanelId) {
    if (this.mode !== 'play' && id !== 'settings' && id !== 'load' && id !== 'feats') return;
    if (this.modalDone || (this.busy && this.mode === 'play')) return;
    if (this.combat.active && !['bag', 'menu', 'settings'].includes(id)) return;
    if (id !== 'shop') this.explore.hush(); openPanel(id);
  }
  get panelOpen() { return panelOpen(); }
  closePanel() { closePanel(); }
  npcName() { return this.game.npcId ? NPCS[this.game.npcId].name : ''; }
}
export const app = new App();
export { glyph };
