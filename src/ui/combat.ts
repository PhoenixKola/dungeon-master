import { audio } from '../audio/audio';
import { FORMS, MONSTERS, ROOMS } from '../engine/content';
import { CHARGE_MAX, manaCost, skillsOf } from '../engine/engine';
import type { Element, Enemy, GameEvent, Status, Who } from '../engine/types';
import { clock } from '../fx/clock';
import { COLORS, stage, type Actor } from '../fx/stage';
import { settings } from '../settings';
import { app } from '../app';
import { $, h, itemIcon, skillIcon, touch } from './dom';

const LOOK: Record<string, [number, number?]> = {
  goblin: [0.37], wolf: [0.33], cave_bat: [0.27, 0.65], giant_rat: [0.23], skeleton: [0.44], shadow_spider: [0.27], bandit_thug: [0.47], goblin_chief: [0.54], cave_troll: [0.5], moon_guardian: [0.66],
  frost_wraith: [0.48, 0.05], frost_warden: [0.62], bog_lurker: [0.48], marsh_wisp: [0.26, 0.55], crypt_shade: [0.48, 0.04], drowned_king: [0.6], moon_warden: [0.47, 0.03],
};
const HERO: Record<string, [string, number, number?]> = { warrior: ['warrior', 0.46], rogue: ['rogue', 0.41], mage: ['mage', 0.43], warrior_form: ['titan', 0.55], rogue_form: ['nightblade', 0.45], mage_form: ['archmage', 0.55, 0.05] };
export const STATUS: Record<Status, [string, string, boolean]> = {
  guard: ['Guard', 'Blocks most of the next blow.', true], shielded: ['Shielded', 'A third less damage taken.', true], focused: ['Focused', 'Spells hit harder.', true], regen: ['Mending', 'Heals each round.', true], evasive: ['Vanished', 'Nearly impossible to hit. Next blow is critical.', true],
  poisoned: ['Poisoned', 'Loses health each round.', false], burning: ['Burning', 'Loses health each round.', false], weakened: ['Weakened', 'Deals less damage.', false], chilled: ['Chilled', 'Strikes weaker.', false], stunned: ['Stunned', 'Loses the next turn.', false],
};
const MELEE = new Set(['attack', 'cleave', 'shield_bash', 'backstab', 'venom_strike']);
const SOUND: Record<Element, string> = { steel: 'hit1', fire: 'fire', frost: 'frost', lightning: 'lightning', shadow: 'shadow', holy: 'holy', arcane: 'arcane', poison: 'poison' };

interface Plate { el: HTMLElement; hp: HTMLElement; ghost: HTMLElement; num: HTMLElement; intent: HTMLElement; st: HTMLElement; spot: HTMLElement; max: number }
const pct = (a: number, b: number) => `${Math.max(0, Math.min(100, (a / b) * 100))}%`;

export class Combat {
  hero: Actor | null = null; actors = new Map<number, Actor>(); plates = new Map<number, Plate>(); target = 0; active = false;
  private slots = new Map<number, [number, number]>(); private poised: Who | null = null; private element: Element = 'steel'; private combo = 0; private unit0 = 1; private root = h('div', { class: 'fight' }); private bar = h('div', { class: 'bar', role: 'toolbar', 'aria-label': 'Combat actions' });
  private floor = 0.79; private ids = new Map<number, string>();
  private id(uid: number) { return this.ids.get(uid)!; }

  async enter(uids: number[], boss: boolean, ambush: boolean) {
    this.clear(); this.active = true; this.unit0 = stage.unit; this.poised = null;
    document.body.classList.add('combat');
    $('#world').replaceChildren(this.root); $('#hud').append(this.bar);
    audio.sfx('encounter'); audio.score(boss || app.game.s.enemies.some((e) => MONSTERS[e.id].ai_tag === 'leader') ? 'm_boss' : 'm_battle');
    stage.flash(0xffffff, 0.35, 240); stage.punch(0.07, 520); stage.shake(12);
    app.banner(boss ? MONSTERS[app.game.s.enemies[0].id].name : ambush ? 'Ambush' : 'To arms', boss ? MONSTERS[app.game.s.enemies[0].id].description : '', boss ? 2100 : 850);
    const foes = uids.map((u) => app.game.enemy(u)!).filter(Boolean);
    const xs = foes.length === 1 ? [0.71] : foes.length === 2 ? [0.64, 0.85] : [0.73, 0.565, 0.9];
    const ys = foes.length === 1 ? [0] : foes.length === 2 ? [0.012, -0.018] : [-0.02, 0.02, 0.012];
    foes.forEach((e, i) => this.slots.set(e.uid, [xs[i] ?? 0.6 + i * 0.1, ys[i] ?? 0]));
    this.hero = await this.makeHero();
    const jobs = [this.hero.appear(0xdfe6ff, 420)];
    for (const e of foes) {
      this.ids.set(e.uid, e.id); const [z, hov] = LOOK[e.id]; const a = await stage.actor(e.id, foes.length > 2 ? z * 0.9 : z, hov ?? 0);
      this.actors.set(e.uid, a); this.plate(e); jobs.push(a.appear(0xff8a70, 520));
    }
    this.target = foes[0]?.uid ?? 0; this.layout(); this.select(this.target, false); this.refresh();
    await Promise.all(jobs);
    if (boss) await clock.wait(700);
  }
  private async makeHero() {
    const p = app.game.p; const [n, z, hov] = HERO[p.transform > 0 ? `${p.cls}_form` : p.cls];
    return stage.actor(n, z, hov ?? 0);
  }
  layout() {
    if (!this.active) return;
    const k = stage.unit / this.unit0; const narrow = stage.w / stage.h < 1.15;
    if (this.hero) { this.hero.root.scale.set(k * 1); this.hero.place(stage.w * (narrow ? 0.2 : 0.26), stage.h * (this.floor + (narrow ? -0.08 : 0))); this.hero.root.zIndex = 5; }
    const tags: { el: HTMLElement; x: number; w: number; y: number }[] = [];
    for (const [uid, a] of this.actors) {
      const [x, y] = this.slots.get(uid)!; a.root.scale.set(k); a.place(stage.w * x, stage.h * (this.floor + y + (narrow ? -0.19 : 0))); a.root.zIndex = 10 + y * 100;
      const p = this.plates.get(uid)!; const top = a.root.y - (a.h * (1 + a.hover)) * a.root.scale.y;
      tags.push({ el: p.el, x: a.root.x, w: p.el.offsetWidth, y: Math.max(p.el.offsetHeight + 8, top - 10) });
      Object.assign(p.spot.style, { left: `${a.root.x - a.w * k * 0.42}px`, top: `${top}px`, width: `${a.w * k * 0.84}px`, height: `${a.h * k * (1 + a.hover)}px` });
    }
    tags.sort((a, b) => a.x - b.x); let edge = stage.w - 10;
    for (const t of [...tags].reverse()) { t.x = Math.min(t.x, edge - t.w / 2); edge = t.x - t.w / 2 - 10; }
    for (const t of tags) t.el.style.transform = `translate(-50%,-100%) translate(${t.x}px,${t.y}px)`;
  }
  private plate(e: Enemy) {
    const m = MONSTERS[e.id]; const big = m.ai_tag === 'boss' || m.ai_tag === 'leader';
    const hp = h('i', { class: 'fill' }), ghost = h('i', { class: 'ghost' }), num = h('b', null, `${e.hp}/${e.maxHp}`), intent = h('div', { class: 'intent' }), st = h('div', { class: 'stats' });
    hp.style.width = ghost.style.width = pct(e.hp, e.maxHp);
    const el = h('div', { class: `plate${big ? ' big' : ''}` }, intent, h('div', { class: 'who' }, h('span', null, e.name), num), h('div', { class: 'hp' }, ghost, hp), st);
    const spot = h('button', { class: 'spot', tabindex: '-1', 'aria-label': `Target ${e.name}`, onclick: () => { if (app.busy) return app.hurry(); if (this.target === e.uid) app.act(() => app.game.attack(e.uid)); else this.select(e.uid); }, onpointerenter: () => this.actors.get(e.uid)?.outline(0xffffff), onpointerleave: () => this.mark() });
    this.root.append(spot, el); this.plates.set(e.uid, { el, hp, ghost, num, intent, st, spot, max: e.maxHp });
  }
  select(uid: number, sound = true) { if (!this.actors.has(uid)) return; this.target = uid; if (sound) audio.sfx('hover'); this.mark(); }
  cycle(d: number) { const ids = [...this.actors.keys()].sort((a, b) => this.slots.get(a)![0] - this.slots.get(b)![0]); if (ids.length) this.select(ids[(ids.indexOf(this.target) + d + ids.length) % ids.length]); }
  private mark() { for (const [u, a] of this.actors) a.outline(u === this.target && this.actors.size > 1 ? 0xf0c674 : null); for (const [u, p] of this.plates) p.el.classList.toggle('sel', u === this.target && this.plates.size > 1); }

  chips(el: HTMLElement, s: Partial<Record<Status, number>>) {
    el.replaceChildren(...(Object.entries(s) as [Status, number][]).filter(([, n]) => n > 0).map(([k, n]) => h('span', { class: `chip s-${k} ${STATUS[k][2] ? 'good' : 'bad'}`, tip: `<b>${STATUS[k][0]}</b><p>${STATUS[k][1]}</p>` }, STATUS[k][0], h('i', null, n))));
  }
  /** Redraws everything that depends on settled state. Called when the player may act. */
  refresh() {
    if (!this.active) return;
    const g = app.game;
    if (!this.plates.has(this.target) || !g.enemy(this.target)) { const n = g.s.enemies[0]; if (n) this.target = n.uid; }
    for (const e of g.s.enemies) {
      const p = this.plates.get(e.uid); if (!p) continue;
      const m = MONSTERS[e.id]; const f = g.forecast(e); const dmg = f ? (f[0] === f[1] ? `${f[0]}` : `${f[0]}\u2013${f[1]}`) : '';
      const [cls, label, tip] = {
        attack: ['', 'Attack', 'A plain strike.'], skill: ['hot', m.skill_name, m.inflicts ? `A special attack. If it lands unguarded: ${STATUS[m.inflicts[0]][0].toLowerCase()}.` : 'A special attack.'],
        windup: ['warn', `Readying ${m.skill_name}`, 'No attack this round. A heavy blow comes next. A stun or frost breaks it.'], heavy: ['danger', m.skill_name, 'A heavy blow is about to land. Guard, vanish or stun.'],
        heal: ['calm', 'Recovering', 'It will heal itself.'], stunned: ['calm', 'Stunned', 'It loses this turn.'],
      }[e.intent];
      p.intent.className = `intent ${cls}`; p.intent.dataset.tip = `<b>${label}</b><p>${tip}</p>${g.forecast(e, true) && f ? `<p>Guarded: ${g.forecast(e, true)!.join('\u2013')}</p>` : ''}`;
      p.intent.replaceChildren(h('span', null, label), dmg ? h('b', null, dmg) : '');
      this.chips(p.st, e.statuses); this.hp(e.uid, e.hp);
    }
    this.mark(); this.actions();
  }
  private actions() {
    const g = app.game; const p = g.p; let n = 0;
    const btn = (key: string, icon: HTMLElement, name: string, desc: string, fn: () => void, o: { why?: string | null; cost?: string; cd?: number; cls?: string } = {}) => h('button', {
      class: `act ${o.cls ?? ''}`, 'data-key': key, 'aria-label': name, 'aria-disabled': o.why ? 'true' : null, tip: `<b>${name}</b><p>${desc}</p>${o.cost ? `<p class="cost">${o.cost}</p>` : ''}${o.why ? `<p class="why">${o.why}</p>` : ''}`,
      onclick: () => { if (o.why) { audio.sfx('deny'); app.toast(o.why, 'bad'); return; } fn(); },
    }, icon, h('kbd', null, key), o.cd ? h('em', null, o.cd) : '', o.cost && !o.cd ? h('small', null, o.cost.split(' ')[0]) : '');
    const st = g.stats; const key = () => String(++n % 10);
    const kept = this.bar.contains(document.activeElement) ? (document.activeElement as HTMLElement).dataset.key : null;
    this.bar.replaceChildren(
      h('div', { class: 'grp' },
        btn(key(), skillIcon('attack'), 'Attack', `Strike for about ${Math.round(st.attack)}.${p.cls === 'mage' ? ' Restores 3 mana.' : ''}`, () => app.act(() => g.attack(this.target)), { cls: 'main' }),
        btn(key(), skillIcon('defend'), 'Guard', `Take about a third of the damage this round.${p.cls === 'mage' ? ' Restores 4 mana.' : ''} Guarded blows cannot poison, chill or weaken you.`, () => app.act(() => g.defend()), { cls: 'main' })),
      h('div', { class: 'grp' }, skillsOf(p).map((s) => btn(key(), skillIcon(s.id), s.name, s.desc, () => app.act(() => g.skill(s.id, this.target)), { why: g.skillBlocked(s.id), cost: s.mana ? `${manaCost(p, s)} mana` : '', cd: p.cooldowns[s.id] || 0, cls: s.mana ? 'spell' : '' }))),
      h('div', { class: 'grp' },
        btn('B', itemIcon('potion'), 'Bag', g.s.itemUsed ? 'You have used an item this round.' : 'Use one item without ending your turn.', () => app.openPanel('bag')),
        btn('X', skillIcon('flee'), 'Flee', g.isBossFight ? 'There is no slipping away from this.' : `${p.cls === 'rogue' ? 75 : 55}% chance to escape.`, () => app.act(() => g.flee()), { why: g.isBossFight ? 'There is no slipping away from this.' : null })));
    document.body.style.setProperty('--bar', `${this.bar.offsetHeight}px`); this.layout();
    if (kept) this.bar.querySelector<HTMLElement>(`[data-key="${kept}"]`)?.focus({ preventScroll: true });
  }
  hp(who: Who, v: number) {
    if (who === 'player') return app.hud.hp(v);
    const p = this.plates.get(who); if (!p) return;
    p.hp.style.width = p.ghost.style.width = pct(v, p.max); p.num.textContent = `${v}/${p.max}`;
  }
  private who(w: Who) { return w === 'player' ? this.hero : this.actors.get(w) ?? null; }
  float(w: Who, text: string, cls = '') {
    const a = this.who(w); if (!a) return; const m = a.mid;
    const e = h('span', { class: `num ${cls}`, style: `left:${m.x + (Math.random() - 0.5) * 60}px;top:${m.y - a.h * 0.16 + (Math.random() - 0.5) * 34}px;animation-duration:${(cls.includes('crit') ? 1250 : 1000) / Math.max(1, clock.rush ? 2.2 : clock.speed * 0.8)}ms` }, text);
    this.root.append(e); e.addEventListener('animationend', () => e.remove());
  }
  private async approach(from: Who, to: Who) {
    const a = this.who(from), b = this.who(to); if (!a || !b) return;
    const dir = Math.sign(b.root.x - a.root.x) || 1; const z = a.root.scale.x;
    audio.sfx(`slash${1 + Math.floor(Math.random() * 3)}`, 0.8);
    await a.lunge(((b.root.x - a.root.x) - dir * (a.w * 0.34 + b.w * 0.3) * z) / z);
  }
  private async cast(e: Extract<GameEvent, { t: 'cast' }>) {
    this.poised = e.from; this.element = e.element; this.combo = 0;
    const a = this.who(e.from); if (!a) return; const foe = e.from !== 'player'; const dir = foe ? -1 : 1;
    if (e.skill !== 'attack') { app.callout(e.name, foe); if (foe) this.plates.get(e.from as number)?.intent.classList.add('go'); }
    const [, c2] = COLORS[e.element];
    if (e.targets[0] === 'player' && !foe) {
      audio.sfx({ shield_wall: 'guard', arcane_barrier: 'arcane', vanish: 'shadow', arcane_focus: 'arcane' }[e.skill] ?? SOUND[e.element]);
      await a.raise(dir); void a.flash(c2, 380, 0.55); stage.pillar(a, e.element); if (['shield_wall', 'arcane_barrier'].includes(e.skill)) stage.shield(a, c2);
      await clock.wait(240); return;
    }
    const caster = foe && (['caster'].includes(MONSTERS[this.id(e.from as number)]?.ai_tag ?? '') || (e.element !== 'steel' && e.skill === 'skill'));
    if ((!foe && MELEE.has(e.skill)) || (foe && !caster)) {
      if (e.skill === 'heavy') { void a.flash(0xff5a3c, 300, 0.6); stage.gather(a, 0xff7a52, 22); await clock.wait(260); }
            if (e.skill === 'backstab') { void a.fade(0.15, 110); stage.burst(a.mid.x, a.mid.y, 'shadow', 0.6); audio.sfx('shadow', 0.6); await clock.wait(130); void a.fade(1, 120); }
      await this.approach(e.from, e.targets[0]); return;
    }
    stage.gather(a, c2, 18); await a.raise(dir);
    const m = a.mid; const src = { x: m.x + dir * a.w * 0.3, y: m.y - a.h * 0.12 };
    const goals = e.targets.map((t) => this.who(t)).filter((x): x is Actor => !!x);
    if (e.element === 'lightning') { audio.sfx('lightning'); stage.flash(0xbfd0ff, 0.3, 200); stage.lightning([src, ...goals.map((g) => g.mid)]); await clock.wait(60); return; }
    audio.sfx(e.element === 'steel' ? 'slash3' : SOUND[e.element], 0.9);
    await Promise.all(goals.map((g) => stage.bolt(src, g.mid, e.element)));
  }
  private impact(e: Extract<GameEvent, { t: 'strike' }>) {
    const a = this.who(e.to); if (!a) return; const m = a.mid; const mine = e.to === 'player'; const dir = mine ? -1 : 1; const big = e.crit || e.heavy;
    const el = e.element === 'steel' ? this.element : e.element;
    if (el === 'steel' || el === 'poison' || el === 'shadow') stage.slash(m.x, m.y, a.h * a.root.scale.y * (big ? 1.15 : 0.9), dir, el, this.combo > 0);
    stage.burst(m.x, m.y, e.blocked ? 'steel' : el, big ? 1.35 : 0.8);
    void a.flash(e.blocked ? 0x9fc0ff : 0xffffff, big ? 240 : 160); a.recoil(dir, e.blocked ? 0.35 : big ? 1.5 : 1);
    if (e.blocked) { stage.shield(a, 0xa9c4ff); audio.sfx('block'); } else audio.sfx(e.heavy ? 'heavy' : e.crit ? 'crit' : el === 'steel' ? `hit${1 + Math.floor(Math.random() * 3)}` : el === 'fire' || el === 'frost' ? 'hit2' : 'hit3', mine ? 1 : 0.9);
    stage.shake(e.blocked ? 5 : big ? 20 : mine ? 10 : 7); if (big) { stage.punch(0.045, 320); stage.flash(mine ? 0xff3a3a : 0xffffff, 0.22, 200); }
    clock.hitStop(settings.reduced ? 0 : big ? 105 : 45);
    this.float(e.to, `${e.amount}`, `${mine ? 'mine' : ''} ${e.crit ? 'crit' : ''} ${e.heavy ? 'crit heavy' : ''} ${e.blocked ? 'blocked' : ''}`);
    this.hp(e.to, e.hp); if (mine && !e.blocked) app.hurt(e.heavy || e.crit);
  }

  async handle(e: GameEvent): Promise<boolean> {
    switch (e.t) {
      case 'cast': await this.cast(e); return true;
      case 'strike': case 'miss': {
        if (this.poised !== e.from) { this.poised = e.from; this.element = 'steel'; this.combo = 0; await this.approach(e.from, e.to); }
        if (e.t === 'strike') this.impact(e); else { this.who(e.to)?.dodge(e.to === 'player' ? -1 : 1); audio.sfx('miss'); this.float(e.to, 'Miss', 'miss'); }
        this.combo++; if (e.from !== 'player') this.poised = null;
        await clock.wait(e.from === 'player' && this.combo > 0 && e.t === 'strike' ? 150 : 270); return true;
      }
      case 'heal': { const a = this.who(e.who); if (!a) return false; stage.pillar(a, 'holy'); void a.flash(0xb9ffcf, 340, 0.4); audio.sfx('heal', 0.8); this.float(e.who, `+${e.amount}`, 'heal'); this.hp(e.who, e.hp); await clock.wait(240); return true; }
      case 'dot': { const a = this.who(e.who); if (!a) return true; const el: Element = e.status === 'burning' ? 'fire' : 'poison'; stage.burst(a.mid.x, a.mid.y, el, 0.5); void a.flash(COLORS[el][1], 220, 0.6); audio.sfx(el === 'fire' ? 'fire' : 'poison', 0.45); this.float(e.who, `${e.amount}`, `dot ${el}`); this.hp(e.who, e.hp); await clock.wait(190); return true; }
      case 'status': {
        const [name, , good] = STATUS[e.status]; const a = this.who(e.who); if (!a) return true;
        if (e.status === 'guard') { audio.sfx('guard'); stage.shield(a, 0xa9c4ff); await clock.wait(150); }
        this.float(e.who, name, `tag ${good ? 'good' : 'bad'}`);
        if (e.who === 'player') app.hud.chips({ ...app.hud.last, [e.status]: e.turns }); else { const p = this.plates.get(e.who); const x = app.game.enemy(e.who); if (p && x) this.chips(p.st, { ...x.statuses, [e.status]: e.turns }); }
        await clock.wait(110); return true;
      }
      case 'windup': { const a = this.who(e.who)!; audio.sfx('windup'); void a.flash(0xff7043, 700, 0.5); stage.gather(a, 0xff8a5c, 34); stage.shake(6); app.callout(`${MONSTERS[this.id(e.who)].name} gathers its strength`, true); await a.raise(-1); await clock.wait(380); return true; }
      case 'interrupt': { audio.sfx('interrupt'); this.float(e.who, 'Interrupted', 'tag good'); const a = this.who(e.who); if (a) stage.burst(a.mid.x, a.mid.y, 'lightning', 0.9); await clock.wait(200); return true; }
      case 'enrage': { const a = this.who(e.who)!; audio.sfx('enrage'); stage.flash(0xff2a1a, 0.35, 500); stage.shake(24); void a.flash(0xff3020, 900, 0.8); stage.gather(a, 0xff4a30, 40); app.banner('Enraged', '', 1100); this.plates.get(e.who)?.el.classList.add('rage'); a.vec('uTintC', [1.25, 0.82, 0.78]); await clock.wait(700); return true; }
      case 'death': {
        const a = this.who(e.who); if (!a) return true;
        if (e.who === 'player') { audio.score('', 700); stage.desaturate(true); clock.hitStop(260); await a.dissolve(0xff4a4a, 1300); return true; }
        const boss = MONSTERS[this.id(e.who)].ai_tag === 'boss'; const p = this.plates.get(e.who)!; p.el.classList.add('gone'); p.spot.remove();
        audio.sfx('death', boss ? 1 : 0.8, boss ? 0.7 : 1); if (boss) { clock.hitStop(settings.reduced ? 0 : 320); stage.flash(0xffffff, 0.6, 900); stage.shake(30); }
        const c = COLORS[this.element][1]; stage.dust(a.root.x, a.root.y, 14); this.actors.delete(e.who); this.plates.delete(e.who);
        void a.dissolve(c, boss ? 1900 : 780).then(() => { stage.remove(a); p.el.remove(); }); await clock.wait(boss ? 1500 : 330); return true;
      }
      case 'charged': audio.sfx('charged'); app.toast(`${FORMS[app.game.p.cls].name} is ready. ${touch ? 'Touch the moon.' : 'Press Q.'}`, 'good'); app.hud.charge(CHARGE_MAX); return true;
      case 'transform': case 'revert': {
        const old = this.hero!; const on = e.t === 'transform'; const c = FORMS[app.game.p.cls].color;
        if (on) { audio.sfx('transform'); stage.gather(old, c, 60); void old.flash(c, 900, 1); await clock.wait(620); stage.flash(c, 0.75, 700); stage.shake(28); stage.punch(0.09, 700); app.banner(FORMS[app.game.p.cls].name, FORMS[app.game.p.cls].perks, 1500); }
        const n = await this.makeHero(); if (this.hero !== old) { stage.remove(n); return true; }
        this.hero = n; void old.dissolve(c, 320).then(() => stage.remove(old)); this.layout(); stage.pillar(n, app.game.p.cls === 'warrior' ? 'holy' : app.game.p.cls === 'rogue' ? 'poison' : 'arcane'); await n.appear(c, on ? 520 : 320); return true;
      }
      case 'flee': if (e.ok) { audio.sfx('flee'); if (this.hero) { stage.dust(this.hero.root.x, this.hero.root.y, 22); void this.hero.fade(0, 260); } await clock.wait(320); this.leave(); } else { app.toast('You cannot break away.', 'bad'); audio.sfx('deny'); await clock.wait(220); } return true;
      case 'turn': this.poised = null; this.refresh(); app.hud.sync(); return true;
      case 'mana': app.hud.mana(e.mana); if (e.amount > 1) this.float('player', `+${e.amount}`, 'mana'); return true;
      case 'victory': {
        this.bar.replaceChildren(); audio.sfx('victory', e.boss ? 1 : 0.7); await clock.wait(e.boss ? 500 : 180); await app.spoils(e); this.leave(); return true;
      }
      default: return false;
    }
  }
  private clear() { this.active = false; for (const a of this.actors.values()) stage.remove(a); if (this.hero) stage.remove(this.hero); this.actors.clear(); this.plates.clear(); this.slots.clear(); this.hero = null; this.root.replaceChildren(); this.bar.replaceChildren(); this.bar.remove(); }
  leave() { if (!this.active) return; const a = this.hero; this.hero = null; if (a) void a.fade(0, 240).then(() => stage.remove(a)); this.clear(); document.body.classList.remove('combat'); const r = app.game.s.location; audio.room(r, ROOMS[r].region); }
  reset() { this.clear(); document.body.classList.remove('combat'); }
  press(key: string) { const b = this.bar.querySelector<HTMLButtonElement>(`[data-key="${key}"]`); if (!b) return false; b.classList.remove('hit'); void b.offsetWidth; b.classList.add('hit'); b.click(); return true; }
  get toolbar() { return this.bar; }
}
