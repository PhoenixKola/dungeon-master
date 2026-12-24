import { app } from '../app';
import { audio } from '../audio/audio';
import { ACHIEVEMENTS, CLASSES, FORMS, ITEMS, NPCS, QUESTS, ROOMS, SKILLS } from '../engine/content';
import { manaCost, nextXp, rankOf, rankProgress, sellValue, skillsOf, statsOf, type Stats } from '../engine/engine';
import type { Slot } from '../engine/types';
import { stage } from '../fx/stage';
import { parse, SaveError, type SlotId } from '../save';
import { setSetting, settings, type Settings } from '../settings';
import { $, esc, glyph, h, itemIcon, rarity, skillIcon, onPhone, touch } from './dom';

export type PanelId = 'bag' | 'shop' | 'hero' | 'journal' | 'map' | 'menu' | 'settings' | 'save' | 'load' | 'feats';
let open: PanelId | null = null; let picked: string | null = null; let tab = ''; let back: PanelId | null = null;
const TITLES: Record<PanelId, string> = { bag: 'Belongings', shop: 'Trade', hero: 'Hero', journal: 'Journal', map: 'The Valley', menu: 'Paused', settings: 'Settings', save: 'Save tale', load: 'Load tale', feats: 'Deeds' };
export const panelOpen = () => open !== null;

export function openPanel(id: PanelId) {
  const nested = open && ['menu', 'hero', 'journal'].includes(open) ? open : null; back = nested && ['settings', 'save', 'load', 'feats'].includes(id) ? nested : null;
  if (!open) stage.soften(true); if (open !== id) { picked = null; tab = ''; }
  open = id; audio.sfx(id === 'map' || id === 'journal' ? 'page' : 'open'); document.body.classList.add('panelled'); draw(true);
}
export function closePanel(quiet = false) {
  if (!open) return; if (back && !quiet) { const b = back; back = null; open = b; draw(true); audio.sfx('close'); return; }
  open = null; back = null; if (!quiet) audio.sfx('close'); document.body.classList.remove('panelled'); $('#panel').replaceChildren(); stage.soften(false, app.mode === 'title' ? 0.9 : 1);
  if (app.mode === 'title') $('#screen').querySelector<HTMLElement>('button')?.focus();
}
export function refreshPanel() { if (open) draw(false); }

function draw(fresh: boolean) {
  const id = open!; const host = $('#panel'); const scroll = [...host.querySelectorAll('[data-scroll]')].map((e) => e.scrollTop); const focus = (document.activeElement as HTMLElement)?.dataset?.f;
  const body = { bag, shop, hero, journal, map, menu, settings: options, save: () => slots(true), load: () => slots(false), feats }[id]();
  const sheet = h('section', { class: `sheet ${id}${fresh ? ' fresh' : ''}`, role: 'dialog', 'aria-label': TITLES[id] }, h('div', { class: 'head' }, h('h2', null, id === 'shop' ? app.npcName() : TITLES[id]), h('button', { class: 'x', 'aria-label': 'Close', onclick: () => closePanel() }, glyph('close'))), body);
  host.replaceChildren(h('div', { class: 'scrim', onclick: () => closePanel() }), sheet);
  [...host.querySelectorAll('[data-scroll]')].forEach((e, i) => { e.scrollTop = scroll[i] ?? 0; });
  const f = (focus && host.querySelector<HTMLElement>(`[data-f="${CSS.escape(focus)}"]`)) || (fresh ? sheet.querySelector<HTMLElement>('.body button, .body input, .btn') : null) || (focus ? sheet.querySelector<HTMLElement>('.body button') : null); f?.focus({ preventScroll: !fresh });
}
const tabs = (list: [string, string][]) => { tab ||= list[0][0]; return h('div', { class: 'tabs', role: 'tablist' }, list.map(([k, n]) => h('button', { role: 'tab', 'aria-selected': tab === k ? 'true' : 'false', class: tab === k ? 'on' : '', 'data-f': `tab-${k}`, onclick: () => { tab = k; picked = null; audio.sfx('click'); draw(false); } }, n))); };

// ---------------------------------------------------------------- items
const LABEL: [keyof Stats, string, boolean][] = [['attack', 'Attack', false], ['defense', 'Defense', false], ['maxHp', 'Health', false], ['maxMana', 'Mana', false], ['crit', 'Critical', true], ['dodge', 'Dodge', true]];
const fmt = (v: number, p: boolean) => (p ? `${Math.round(v * 100)}%` : String(Math.round(v)));
function perks(id: string): string[] {
  const i = ITEMS[id]; const o: string[] = []; const add = (v: number | undefined, n: string, p = false) => { if (v) o.push(`+${fmt(v, p)} ${n}`); };
  add(i.attack_bonus, 'attack'); add(i.defense_bonus, 'defense'); add(i.hp_bonus, 'health'); if (app.game.stats.maxMana) add(i.mana_bonus, 'mana'); add(i.crit_bonus, 'critical', true); add(i.dodge_bonus, 'dodge', true);
  if (app.game.p.reforged[id]) o.push(`Reforged ${'I'.repeat(app.game.p.reforged[id])}`);
  if (i.heal) o.push(`Restores ${i.heal} health`); if (i.mana_restore) o.push(`Restores ${i.mana_restore} mana`); if (i.damage) o.push(`${i.damage[0]}\u2013${i.damage[1]} damage, plus your level`); if (i.effect === 'cure') o.push('Cures ailments'); if (i.effect === 'escape') o.push('Escapes a fight'); if (i.effect === 'poison_enemy') o.push('Poisons for 4 rounds');
  return o;
}
function compare(id: string) {
  const slot = ITEMS[id].slot; if (!slot) return ''; const p = app.game.p; const a = statsOf(p), b = statsOf({ ...p, [slot]: id });
  const rows = LABEL.filter(([k]) => Math.abs(b[k] - a[k]) > 1e-6).map(([k, n, pc]) => h('li', { class: b[k] > a[k] ? 'up' : 'down' }, h('span', null, n), h('span', null, `${fmt(a[k], pc)} \u2192 `, h('b', null, fmt(b[k], pc)), b[k] > a[k] ? ' \u25b2' : ' \u25bc')));
  return h('div', { class: 'compare' }, h('small', null, p[slot] ? `Compared with ${ITEMS[p[slot]!].name}` : 'Nothing worn there now'), rows.length ? h('ul', null, rows) : h('p', null, 'No difference.'));
}
function detail(id: string | null, actions: (id: string) => (HTMLElement | string)[], empty: string) {
  if (!id) return h('aside', { class: 'detail empty' }, h('p', null, empty)); const i = ITEMS[id];
  return h('aside', { class: `detail ${rarity(id)}` }, itemIcon(id, 'huge'), h('h3', null, i.name), h('small', { class: 'kind' }, `${i.rarity} ${i.type === 'equipment' ? i.slot : i.type}`), h('p', null, i.description), h('ul', { class: 'perks' }, perks(id).map((t) => h('li', null, t))), app.game.p[i.slot ?? 'weapon'] === id ? '' : compare(id), h('div', { class: 'row' }, actions(id)));
}
const btn = (t: string, f: () => void, cls = '', off: string | null = null, key = t) => h('button', { class: `btn ${cls}`, 'data-f': key, 'aria-disabled': off ? 'true' : null, tip: off ?? undefined, onclick: () => { if (off) { audio.sfx('deny'); app.toast(off, 'bad'); } else f(); } }, t);
function stacks(ids: string[]) { const m = new Map<string, number>(); ids.forEach((i) => m.set(i, (m.get(i) ?? 0) + 1)); const order = ['equipment', 'consumable', 'quest', 'loot']; return [...m].sort((a, b) => order.indexOf(ITEMS[a[0]].type) - order.indexOf(ITEMS[b[0]].type) || ITEMS[a[0]].name.localeCompare(ITEMS[b[0]].name)); }
const cell = (id: string, n: number, o: { price?: number; off?: boolean; dbl?: () => void } = {}) => h('button', { class: `cell ${rarity(id)}${picked === id ? ' on' : ''}${o.off ? ' off' : ''}`, 'data-f': `c-${id}`, 'aria-label': `${ITEMS[id].name}${n > 1 ? `, ${n}` : ''}${o.price !== undefined ? `, ${o.price} gold` : ''}`, onclick: () => { if (picked === id && o.dbl) return o.dbl(); picked = id; audio.sfx('hover'); draw(false); }, ondblclick: null }, itemIcon(id), n > 1 ? h('b', { class: 'n' }, n) : '', h('span', null, ITEMS[id].name), o.price !== undefined ? h('small', { class: 'price' }, o.price) : '');

function useItem(id: string) {
  const g = app.game; if (id === 'moon_relic') { void app.modal(h('div', { class: 'ask' }, h('h2', null, 'Claim the relic for yourself?'), h('p', null, 'This will end your tale. There is no taking it back.'), h('div', { class: 'row' }, h('button', { class: 'btn', onclick: () => app.dismiss() }, 'Not yet'), h('button', { class: 'btn fate', onclick: () => { app.dismiss(); closePanel(true); app.act(() => g.use(id)); } }, 'I am certain'))), { cls: 'dark choice' }); return; }
  if (app.combat.active) { const t = app.combat.target; closePanel(true); app.act(() => g.use(id, t)); } else app.act(() => g.use(id));
}
function bag() {
  const g = app.game; const p = g.p; const fight = app.combat.active; const list = stacks(p.inventory).filter(([id]) => !fight || ITEMS[id].type === 'consumable');
  if (picked && !p.inventory.includes(picked) && ![p.weapon, p.armor, p.accessory].includes(picked)) picked = null;
  const primary = (id: string) => (ITEMS[id].slot ? () => { audio.sfx('equip'); app.act(() => g.equip(id)); } : () => { const w = g.useBlocked(id); if (w) { audio.sfx('deny'); app.toast(w, 'bad'); } else useItem(id); });
  const slot = (s: Slot, n: string) => h('button', { class: `slot ${p[s] ? rarity(p[s]!) : 'none'}${picked && picked === p[s] ? ' on' : ''}`, 'data-f': `s-${s}`, 'aria-label': `${n}: ${p[s] ? ITEMS[p[s]!].name : 'empty'}`, onclick: () => { if (p[s]) { picked = p[s]; audio.sfx('hover'); draw(false); } } }, p[s] ? itemIcon(p[s]!) : '', h('small', null, n), h('span', null, p[s] ? ITEMS[p[s]!].name : 'Empty'));
  return h('div', { class: 'body cols' },
    fight ? '' : h('div', { class: 'doll' }, h('div', { class: 'figure', style: `background-image:url(./art/${p.cls}.webp)` }), h('div', { class: 'slots' }, slot('weapon', 'Weapon'), slot('armor', 'Armor'), slot('accessory', 'Trinket')), statline()),
    h('div', { class: 'grid', 'data-scroll': '1' }, list.length ? list.map(([id, n]) => cell(id, n, { off: fight && !!g.useBlocked(id), dbl: primary(id) })) : h('p', { class: 'none' }, fight ? 'You carry nothing to use in a fight.' : 'Your bag is empty.')),
    detail(picked, (id) => {
      const worn = (['weapon', 'armor', 'accessory'] as Slot[]).find((s) => p[s] === id); if (worn && !p.inventory.includes(id)) return [btn('Take off', () => { audio.sfx('equip'); app.act(() => g.unequip(worn)); })];
      const i = ITEMS[id]; const o: HTMLElement[] = []; if (i.slot) o.push(btn('Equip', primary(id), 'primary')); else if (i.type === 'consumable' || id === 'moon_relic') o.push(btn(id === 'moon_relic' ? 'Claim its power' : i.effect === 'damage' ? 'Throw' : 'Use', primary(id), 'primary', g.useBlocked(id), 'use'));
      if (!fight && i.type !== 'quest') o.push(btn('Drop', () => app.act(() => g.drop(id)))); return o;
    }, fight ? 'Choose an item. Using one does not end your turn.' : 'Choose something to look at it closely.'));
}
function statline() { const s = app.game.stats; return h('ul', { class: 'mini' }, LABEL.filter(([k]) => k !== 'maxMana' || s.maxMana).map(([k, n, p]) => h('li', null, h('span', null, n), h('b', null, fmt(s[k], p))))); }
function shop() {
  const g = app.game; const p = g.p; const t = tabs([['buy', 'Buy'], ['sell', 'Sell']]); const buying = tab === 'buy';
  const sale = (id: string) => (g.shop.includes(id) ? Math.min(sellValue(id), Math.floor(g.price(id) * 0.6)) : sellValue(id));
  const list = buying ? stacks(g.shop) : stacks(p.inventory.filter((i) => ITEMS[i].type !== 'quest')); if (picked && !list.some(([i]) => i === picked)) picked = null;
  const buy = (id: string) => () => { audio.sfx('coin'); app.act(() => g.buy(id)); }; const sell = (id: string) => () => app.act(() => g.sell(id));
  const short = (id: string) => (p.gold < g.price(id) ? `You need ${g.price(id) - p.gold} more gold.` : null);
  return h('div', { class: 'body cols shopb' }, h('div', { class: 'left' }, h('div', { class: 'bar2' }, t, h('span', { class: 'purse' }, itemIcon('gold'), `${p.gold}`), g.s.flags.discount ? h('span', { class: 'chip good' }, 'A fifth off') : ''),
    h('div', { class: 'grid', 'data-scroll': '1' }, list.length ? list.map(([id, n]) => cell(id, n, { price: buying ? g.price(id) : sale(id), off: buying && !!short(id), dbl: buying ? (short(id) ? undefined : buy(id)) : sell(id) })) : h('p', { class: 'none' }, 'You have nothing to sell.'))),
    detail(picked, (id) => (buying ? [btn(`Buy for ${g.price(id)}`, buy(id), 'primary', short(id), 'buy'), h('small', null, `You carry ${p.inventory.filter((x) => x === id).length}`)] : [btn(`Sell for ${sale(id)}`, sell(id), 'primary', null, 'sell')]), buying ? `${NPCS[g.npcId!].name.split(' ')[0]} waits. Choose something to see how it compares.` : 'Choose something to sell.'));
}

// ---------------------------------------------------------------- hero, journal
function hero() {
  const g = app.game; const p = g.p; const c = CLASSES[p.cls]; const s = g.stats;
  return h('div', { class: 'body herob' }, h('div', { class: 'figure tall', style: `background-image:url(./art/${p.cls}.webp)` }), h('div', { class: 'info', 'data-scroll': '1' },
    h('h3', null, `${p.name}, level ${p.level} ${p.cls}`), h('p', null, c.passive), h('div', { class: 'xpline' }, h('i', { style: `width:${(p.xp / nextXp(p.level)) * 100}%` }), h('span', null, `${p.xp} of ${nextXp(p.level)} experience`)),
    h('ul', { class: 'stats6' }, LABEL.filter(([k]) => k !== 'maxMana' || s.maxMana).map(([k, n, pc]) => h('li', null, h('b', null, fmt(s[k], pc)), n))),
    h('h4', null, 'Skills'), h('ul', { class: 'skills' }, skillsOf(p).map((k) => { const r = rankProgress(p, k.id); return h('li', null, skillIcon(k.id), h('div', null, h('b', null, k.name), h('small', null, k.mana ? `${manaCost(p, k)} mana` : `Ready every ${k.cooldown} rounds`), h('p', null, k.desc), k.mana ? h('small', { class: 'gold' }, `Rank ${rankOf(p, k.id)}${r ? `, ${r.need - r.into} casts to the next` : ', mastered'}`) : '')); })),
    h('h4', null, 'The moon within'), h('p', null, h('b', null, FORMS[p.cls].name), ` \u2014 ${FORMS[p.cls].perks}. ${FORMS[p.cls].blurb}`),
    h('h4', null, 'The road ahead'), h('ol', { class: 'perkline' }, Object.entries(c.level_unlocks).map(([l, u]) => h('li', { class: Number(l) <= p.level ? 'got' : '' }, h('b', null, l), h('span', null, u.spell ? SKILLS[u.spell].name : u.perk!, h('small', null, u.spell ? SKILLS[u.spell].desc : u.detail!)))))));
}
function journal() {
  const g = app.game; const t = tabs([['quests', 'Quests'], ['notes', 'Notes'], ['log', 'What was said'], ['deeds', 'Deeds']]);
  const at = g.objective().at; const reach = at && at !== g.s.location && g.route(at);
  const views: Record<string, () => HTMLElement> = {
    quests: () => h('div', { class: 'quests', 'data-scroll': '1' }, g.quests().filter((q) => q.state !== 'hidden').map((q) => h('article', { class: q.state }, h('h3', null, QUESTS[q.id].title, h('span', { class: 'chip' }, { open: 'Rumour', active: 'Under way', done: 'Finished' }[q.state as 'open'])), h('p', null, QUESTS[q.id].intro), q.state !== 'done' ? h('p', { class: 'next' }, q.next) : '', q.id === 'moon_relic' && reach && g.s.visited.includes(at!) ? btn('Travel there', () => app.travel(at!)) : ''))),
    notes: () => h('div', { class: 'notes', 'data-scroll': '1' }, g.s.notes.length ? g.s.notes.map((n) => h('p', null, n)) : h('p', { class: 'none' }, 'Nothing written yet. What you learn from people and places will be kept here.')),
    log: () => h('div', { class: 'notes log', 'data-scroll': '1' }, [...app.log].reverse().map((l) => h('p', null, l.speaker ? h('b', null, `${l.speaker}  `) : '', l.text))), deeds: () => feats(),
  };
  return h('div', { class: 'body col' }, t, views[tab]());
}
function feats() { const got = new Set(app.game?.achievements ?? app.saves.achievements()); app.saves.achievements().forEach((a) => got.add(a)); return h('div', { class: 'body feats', 'data-scroll': '1' }, h('p', { class: 'count' }, `${Object.keys(ACHIEVEMENTS).filter((k) => got.has(k)).length} of ${Object.keys(ACHIEVEMENTS).length} deeds done`), h('ul', null, Object.entries(ACHIEVEMENTS).map(([k, [n, d]]) => h('li', { class: got.has(k) ? 'got' : '' }, h('i', { class: 'moonlet' }), h('div', null, h('b', null, n), h('small', null, d)))))); }

// ---------------------------------------------------------------- map
export const NODES: Record<string, [number, number, ('l' | 'r' | 't' | 'b')?]> = {
  village_square: [61.3, 81, 'b'], merchant_shop: [71, 77, 'r'], smithy: [65.5, 92, 'r'], forest_path: [54, 51, 'r'], misty_grove: [41, 38, 'b'], spider_hollow: [45, 23, 'r'], old_bridge: [40.5, 71, 'b'],
  watchtower_ruins: [77, 39, 'r'], watchtower_cellar: [81, 50, 'r'], abandoned_shrine: [25.5, 47, 't'], moonwell: [29, 58, 'r'], cave_entrance: [58.5, 17, 'l'], dark_tunnel: [69, 13, 'b'], goblin_nest: [81.5, 15, 'r'], troll_den: [90, 27, 'b'], ancient_gate: [74, 5.5, 'r'], ancient_chamber: [86.5, 4.5, 'r'],
  frostfall_cave: [22, 27, 'b'], frostfall_depths: [25, 9, 'r'], blighted_marsh: [15, 57, 't'], drowned_causeway: [4.5, 63, 'r'], witch_hut: [15, 86, 'b'], sunken_crypt: [13.2, 71, 'r'], crypt_depths: [5.5, 79, 'b'],
};
function map() {
  const g = app.game; const seen = new Set(g.s.visited); const known = new Set(seen); for (const id of seen) for (const e of g.exits(id)) known.add(e.to); if (g.s.flags.mapKnown) Object.keys(ROOMS).forEach((r) => known.add(r));
  const roads: string[] = []; const done = new Set<string>();
  for (const id of known) for (const e of g.exits(id)) { const k = [id, e.to].sort().join(); if (done.has(k) || !known.has(e.to)) continue; done.add(k); const [x, y] = NODES[id], [u, v] = NODES[e.to]; const mx = (x + u) / 2 + (v - y) * 0.12, my = (y + v) / 2 - (u - x) * 0.12; roads.push(`<path class="${seen.has(id) && seen.has(e.to) ? 'walked' : ''}${e.locked ? ' sealed' : ''}" d="M${x} ${y}Q${mx} ${my} ${u} ${v}" vector-effect="non-scaling-stroke"/>`); }
  const goal = g.objective().at;
  requestAnimationFrame(() => document.querySelector('.node.here')?.scrollIntoView({ block: 'nearest', inline: 'center' }));
  return h('div', { class: 'body mapb' }, h('div', { class: 'chart' }, h('img', { src: './art/map.webp', alt: '', draggable: 'false' }), h('div', { class: 'roads', html: `<svg viewBox="0 0 100 100" preserveAspectRatio="none">${roads.join('')}</svg>` }),
    [...known].map((id) => { const [x, y, side] = NODES[id]; const here = id === g.s.location; const path = here ? null : g.route(id); const v = seen.has(id);
      return h('button', { class: `node ${side}${here ? ' here' : ''}${v ? ' seen' : ''}${goal === id ? ' goal' : ''}`, style: `left:${x}%;top:${y}%`, 'data-f': `n-${id}`, 'aria-disabled': path || here ? null : 'true', 'aria-label': `${ROOMS[id].name}${here ? ', you are here' : ''}`, tip: `<b>${v || g.s.flags.mapKnown ? esc(ROOMS[id].name) : 'Unexplored'}</b><p>${here ? 'You are here.' : path ? `${path.length === 1 ? 'One road' : `${path.length} roads`} away. Click to travel.` : 'No open road that you know.'}</p>${goal === id ? '<p class="cost">Your quest leads here.</p>' : ''}`, onclick: () => { if (path) app.travel(id); else audio.sfx('deny'); } }, h('i'), h('span', null, v || g.s.flags.mapKnown ? ROOMS[id].name : '?')); })),
    h('p', { class: 'legend' }, `${seen.size} of ${Object.keys(ROOMS).length} places found. Choose a place to travel there.`));
}

// ---------------------------------------------------------------- system
function menu() { const go = (id: PanelId) => () => openPanel(id); return h('div', { class: 'body menub' }, btn('Return to the valley', () => closePanel(), 'primary'), btn('Save tale', go('save'), '', app.combat.active ? 'You cannot save during a fight.' : null), btn('Load tale', go('load')), btn('Settings', go('settings')), btn('Leave to the title', () => { closePanel(true); app.title(); }), h('small', null, app.combat.active ? 'Leaving now returns you to the moment before this fight.' : 'Your tale is saved as you go.')); }
const when = (t: number) => new Date(t).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
function slots(saving: boolean) {
  const row = (id: SlotId) => {
    const s = app.saves.read(id); const p = s?.state.player; if (saving && id === 'auto') return '';
    return h('button', { class: `tale${s ? '' : ' free'}`, 'data-f': `sv-${id}`, 'aria-disabled': !saving && !s ? 'true' : null, onclick: () => { if (saving) { app.saveTo(id); draw(false); } else if (s) { audio.sfx('click'); void app.load(s.state); } else audio.sfx('deny'); } },
      s ? h('span', { class: 'thumb', style: `background-image:url(./art/${s.state.location}.webp)` }) : h('span', { class: 'thumb' }), h('span', { class: 'txt' }, h('b', null, p ? `${p.name}, level ${p.level} ${p.cls}` : 'Empty'), h('small', null, s ? `${id === 'auto' ? 'Autosave. ' : ''}${ROOMS[s.state.location].name}. ${when(s.at)}` : saving ? 'Save here' : 'Nothing saved here')));
  };
  const file = h('input', { type: 'file', accept: '.json,application/json', hidden: true, onchange: async () => { const f = (file as HTMLInputElement).files?.[0]; if (!f) return; try { await app.load(parse(await f.text())); app.toast('Tale loaded.', 'good'); } catch (e) { app.toast(e instanceof SaveError ? e.message : 'That file could not be read.', 'bad'); } } });
  return h('div', { class: 'body saves' }, (['auto', '1', '2', '3'] as SlotId[]).map(row), h('div', { class: 'row' }, saving && onPhone ? '' : saving ? btn('Export to a file', () => { const a = h('a', { href: URL.createObjectURL(new Blob([JSON.stringify({ v: 3, at: Date.now(), state: app.game.s })], { type: 'application/json' })), download: `${app.game.p.name.replace(/[^\w-]+/g, '_') || 'hero'}-moon-relic.json` }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); }) : [btn('Import from a file', () => file.click()), file, h('small', null, 'Saves from the original game work too.')]));
}
function options() {
  const slide = (k: 'master' | 'music' | 'ambience' | 'sfx', n: string) => h('label', { class: 'opt' }, h('span', null, n), h('input', { type: 'range', min: 0, max: 100, value: Math.round(settings[k] * 100), 'data-f': k, oninput: (e: Event) => { setSetting(k, Number((e.target as HTMLInputElement).value) / 100); }, onchange: () => audio.sfx('click') }));
  const pick = <K extends keyof Settings>(k: K, n: string, vals: [Settings[K], string][]) => h('div', { class: 'opt' }, h('span', null, n), h('div', { class: 'seg', role: 'radiogroup', 'aria-label': n }, vals.map(([v, t]) => h('button', { role: 'radio', 'aria-checked': settings[k] === v ? 'true' : 'false', class: settings[k] === v ? 'on' : '', 'data-f': `${k}-${t}`, onclick: () => { setSetting(k, v); audio.sfx('click'); draw(false); } }, t))));
  return h('div', { class: 'body options', 'data-scroll': '1' }, h('h4', null, 'Sound'), slide('master', 'Everything'), slide('music', 'Music'), slide('ambience', 'Surroundings'), slide('sfx', 'Effects'), h('h4', null, 'Combat'), pick('speed', 'Speed', [[1, 'Normal'], [1.6, 'Fast'], [2.6, 'Fastest']]),
    h('h4', null, 'Comfort'), pick('text', 'Text size', [[0.9, 'Small'], [1, 'Normal'], [1.15, 'Large'], [1.3, 'Largest']]), pick('shake', 'Screen shake', [[true, 'On'], [false, 'Off']]), pick('reduced', 'Reduced motion', [[false, 'Off'], [true, 'On']]), pick('contrast', 'High contrast', [[false, 'Off'], [true, 'On']]),
    onPhone ? '' : h('div', { class: 'opt' }, h('span', null, 'Fullscreen'), h('div', { class: 'seg' }, h('button', { 'data-f': 'fs', onclick: () => void (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => app.toast('Fullscreen is not available here.', 'bad')) }, 'Switch'))),
    touch ? '' : h('h4', null, 'Keys'), touch ? '' : h('dl', { class: 'keys' }, ...[['Travel', 'Arrows or WASD'], ['Talk, take', 'E'], ['Search / Rest', 'F / R'], ['Map, bag, hero, journal', 'M B C J'], ['Combat actions', '1 to 9'], ['Become your moon form', 'Q'], ['Change target', 'Tab'], ['Hurry animations', 'Space']].map(([a, b]) => h('div', null, h('dt', null, a), h('dd', null, b)))));
}
