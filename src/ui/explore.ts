import { app } from '../app';
import { audio } from '../audio/audio';
import { ITEMS, NPCS, ROOMS } from '../engine/content';
import type { Dir } from '../engine/types';
import { stage, type Actor } from '../fx/stage';
import { $, glyph, h, itemIcon, rarity } from './dom';

const ARROW: Record<Dir, string> = { north: '\u2191', south: '\u2193', east: '\u2192', west: '\u2190' };
export class Explore {
  talking = false;
  private npc: Actor | null = null; private npcRoom = ''; private box: HTMLElement | null = null; private typing: number | null = null; private full = ''; private seq = 0;
  private cap = h('div', { class: 'caption' }); private things = h('div', { class: 'things' }); private sig = '';

  clear() { this.seq++; this.hush(false); if (this.npc) { const a = this.npc; this.npc = null; this.npcRoom = ''; void a.fade(0, 260).then(() => stage.remove(a)); } this.sig = ''; this.things = h('div', { class: 'things' }); $('#world').replaceChildren(); }
  caption(text: string, fresh: boolean, tone = 'story') {
    if (fresh) this.cap = h('div', { class: 'caption' });
    while (this.cap.children.length > 2) this.cap.children[1].remove();
    this.cap.append(h('p', { class: tone }, text)); if (this.cap.parentElement !== $('#world')) $('#world').append(this.cap);
  }
  render() {
    const g = app.game; const w = $('#world'); if (app.combat.active || app.mode !== 'play') return;
    if (this.things.parentElement !== w) w.append(this.things); if (this.cap.parentElement !== w) w.append(this.cap); if (this.talking && this.box && this.box.parentElement !== w) w.append(this.box);
    if (this.talking) this.options();
    const p = g.p; const sig = JSON.stringify([g.s.location, g.exits(), g.items, g.s.flags, p.rations, p.hp < g.stats.maxHp || p.mana < g.stats.maxMana]); if (sig === this.sig) return; if (this.sig) this.things.classList.add('settled'); this.sig = sig;
    const kids: HTMLElement[] = [];
    for (const e of g.exits()) {
      const seen = g.s.visited.includes(e.to) || g.s.flags.mapKnown; const boss = g.s.roomEnemies[e.to].length > 0 && g.s.visited.includes(e.to);
      kids.push(h('button', { class: `exit ${e.dir}${e.locked ? ' locked' : ''}${boss ? ' danger' : ''}`, 'aria-label': `Go ${e.dir} to ${seen ? ROOMS[e.to].name : 'somewhere unexplored'}`, onclick: () => app.move(e.dir), onpointerenter: () => audio.sfx('hover', 0.5) },
        h('span', { class: 'arrow' }, e.locked ? glyph('lock') : ARROW[e.dir]), h('span', { class: 'to' }, seen ? ROOMS[e.to].name : 'Unexplored', e.locked ? h('small', null, 'Sealed') : boss ? h('small', null, 'Danger') : '')));
    }
    g.items.forEach((id, i) => {
      const relic = id === 'moon_relic'; const x = relic ? 50 : 30 + ((i * 37 + id.length * 11) % 30), y = relic ? 53 : 71 + ((i * 5) % 7);
      kids.push(h('button', { class: `pick ${rarity(id)}${relic ? ' relic' : ''}`, style: `left:${x}%;top:${y}%`, 'aria-label': `Take ${ITEMS[id].name}`, onclick: () => app.act(() => g.take(id)) }, itemIcon(id), h('span', null, ITEMS[id].name)));
    });
    const npc = g.npcId;
    if (npc) kids.push(h('button', { class: 'npc', onclick: () => this.talk(), onpointerenter: () => this.npc?.outline(0xf5e3b8), onpointerleave: () => this.npc?.outline(null), 'aria-label': `Talk to ${NPCS[npc].name}` }, h('span', null, glyph('talk'), NPCS[npc].name, h('kbd', null, 'E'))));
    const secret = g.secretHere(); const st = g.stats; const tired = g.p.hp < st.maxHp || g.p.mana < st.maxMana; const safe = !!g.room.safe;
    kids.push(h('div', { class: 'deeds' },
      secret ? h('button', { class: 'deed lure', onclick: () => { audio.sfx('search'); app.act(() => g.search()); } }, glyph('search'), secret === 'lever' ? 'Pull the lever' : 'Search the rubble', h('kbd', null, 'F')) : '',
      tired || (safe && g.p.rations < 3) ? h('button', { class: 'deed', onclick: () => app.act(() => g.rest()), tip: safe ? 'A safe place. Restores everything and your rations.' : `Restores 60%. Uses one of ${g.p.rations} rations, and something may find you.` }, glyph('rest'), safe ? 'Rest' : `Make camp (${g.p.rations})`, h('kbd', null, 'R')) : ''));
    this.things.replaceChildren(...kids);
    if (npc && this.npcRoom !== g.s.location) void this.summon(npc, g.s.location);
  }
  private async summon(id: string, room: string) {
    this.npcRoom = room; const s = this.seq; const a = await stage.actor(id, 0.8);
    if (s !== this.seq || this.npc) { stage.remove(a); return; }
    this.npc = a; a.shadow.visible = false; this.layout(); a.set('uAlpha', 0); void a.fade(1, 450);
  }
  layout() { const a = this.npc; if (!a) return; const z = this.talking ? 1.1 : 1; a.root.scale.set((stage.unit * 0.8 * z) / a.h); a.place(stage.w * (stage.w / stage.h < 1 ? 0.66 : 0.77), this.talking && this.box && stage.w / stage.h < 1.3 ? stage.h - this.box.offsetHeight + 10 : stage.h * (this.talking ? 1.07 : 1.01)); }

  // ---- conversation
  talk() {
    const id = app.game.npcId; if (!id || app.busy || this.talking) return;
    this.talking = true; document.body.classList.add('talking'); audio.sfx('open'); audio.duck(0.35);
    this.box = h('section', { class: 'talk', 'aria-label': `Conversation with ${NPCS[id].name}` }, h('h2', null, NPCS[id].name), h('p', { class: 'speech', onclick: () => this.finish() }), h('div', { class: 'choices' }));
    this.render(); this.speak(NPCS[id].dialogue); this.layout();
  }
  private options() {
    const g = app.game; const c = this.box?.querySelector('.choices'); if (!c) return;
    const known = JSON.stringify(g.dialogue().map((o) => o.label)); if (c.getAttribute('data-k') === known) return; c.setAttribute('data-k', known);
    c.replaceChildren(...g.dialogue().map((o, i) => h('button', { class: `choice${o.effect?.endsWith('_ending') ? ' fate' : ''}`, 'data-n': i + 1, onclick: () => { audio.sfx('click'); if (o.effect?.endsWith('_ending')) this.confirm(o.label, o.key); else app.act(() => g.choose(o.key)); } }, h('kbd', null, i + 1), o.label)),
      h('button', { class: 'choice bye', 'data-n': 0, onclick: () => this.hush() }, h('kbd', null, 'Esc'), 'Farewell'));
    (c.firstElementChild as HTMLElement)?.focus({ preventScroll: true });
  }
  private confirm(label: string, key: string) {
    void app.modal(h('div', { class: 'ask' }, h('h2', null, label), h('p', null, 'This will end your tale. There is no taking it back.'), h('div', { class: 'row' }, h('button', { class: 'btn', onclick: () => app.dismiss() }, 'Not yet'), h('button', { class: 'btn fate', onclick: () => { app.dismiss(); app.act(() => app.game.choose(key)); } }, 'I am certain'))), { cls: 'dark choice' });
  }
  speak(text: string) {
    const p = this.box?.querySelector<HTMLElement>('.speech'); if (!p) return;
    if (this.typing) cancelAnimationFrame(this.typing); this.full = text; const t0 = performance.now(); let shown = 0;
    p.replaceChildren(h('span'), h('span', { class: 'rest' }, text));
    const step = () => { const n = Math.min(text.length, Math.floor((performance.now() - t0) / 13)); if (n !== shown) { if (n % 4 === 0) audio.sfx('text', 0.25); shown = n; p.children[0].textContent = text.slice(0, n); p.children[1].textContent = text.slice(n); } this.typing = n < text.length ? requestAnimationFrame(step) : null; };
    this.typing = requestAnimationFrame(step); this.options();
  }
  finish(): boolean { if (!this.typing) return false; cancelAnimationFrame(this.typing); this.typing = null; const p = this.box!.querySelector('.speech')!; p.replaceChildren(this.full); return true; }
  hush(sound = true) { if (!this.talking) return; this.talking = false; if (this.typing) cancelAnimationFrame(this.typing); this.typing = null; this.box?.remove(); this.box = null; document.body.classList.remove('talking'); audio.duck(0); if (sound) audio.sfx('close'); this.layout(); }
}
