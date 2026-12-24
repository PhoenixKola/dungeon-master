import { app } from './app';
import { audio } from './audio/audio';
import type { Dir } from './engine/types';
import { openPanel, type PanelId } from './ui/panels';
import { $, focusMove } from './ui/dom';

const DIRS: Record<string, Dir> = { ArrowUp: 'north', KeyW: 'north', ArrowDown: 'south', KeyS: 'south', ArrowLeft: 'west', KeyA: 'west', ArrowRight: 'east', KeyD: 'east' };
const PANELS: Record<string, PanelId> = { KeyM: 'map', KeyB: 'bag', KeyI: 'bag', KeyC: 'hero', KeyJ: 'journal' };
const layer = () => (app.modalUp ? $('#modal') : app.panelOpen ? $('#panel') : app.mode !== 'play' ? $('#screen') : app.explore.talking ? $('#world .talk') : app.combat.active ? app.combat.toolbar : $('#world'));

function escape() {
  if (app.modalUp) { if ($('#modal .modal').classList.contains('choice')) app.dismiss(); return; }
  if (app.panelOpen) return app.closePanel(); if (app.explore.talking) return app.explore.hush(); if (app.mode === 'create') return app.title(); if (app.mode === 'play') openPanel_('menu');
}
const openPanel_ = (id: PanelId) => (app.mode === 'play' ? app.openPanel(id) : openPanel(id));
function primary() { // E, Enter or gamepad A when nothing is focused
  if (app.explore.talking) { app.explore.finish(); return; } if (app.game.npcId) return app.explore.talk();
  const item = document.querySelector<HTMLElement>('.pick'); if (item) item.click();
}

export function initInput() {
  window.addEventListener('pointerdown', () => document.body.classList.remove('keys'));
  window.addEventListener('keydown', (e) => {
    const typing = (e.target as HTMLElement).matches?.('input[type=text]'); if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.code === 'Escape') { e.preventDefault(); return escape(); } if (typing) return;
    document.body.classList.add('keys');
    const dir = DIRS[e.code]; const go = e.code === 'Enter' || e.code === 'Space'; const range = (e.target as HTMLElement).matches?.('input[type=range]');
    if (app.anyKey) { if (go || e.code === 'KeyE') { e.preventDefault(); if (!e.repeat) app.anyKey(); } return; }
    if (app.modalUp) { if (go && !$('#modal .modal').classList.contains('choice')) { e.preventDefault(); if (!e.repeat) app.dismiss(); } else if (dir) focusMove($('#modal'), dir === 'east' ? 1 : dir === 'west' ? -1 : 0, dir === 'south' ? 1 : dir === 'north' ? -1 : 0); return; }
    if (app.panelOpen || app.mode !== 'play') {
      if (app.mode === 'play' && PANELS[e.code] && !e.repeat) { app.closePanel(); return; }
      if (dir && e.code.startsWith('Arrow') && !(range && (dir === 'east' || dir === 'west'))) { e.preventDefault(); focusMove(layer(), dir === 'east' ? 1 : dir === 'west' ? -1 : 0, dir === 'south' ? 1 : dir === 'north' ? -1 : 0); } return;
    }
    if (app.explore.talking) {
      const n = /^Digit(\d)$/.exec(e.code); if (n) { document.querySelector<HTMLElement>(`.choice[data-n="${n[1]}"]`)?.click(); return; }
      if (go && app.explore.finish()) { e.preventDefault(); return; } if (dir) { e.preventDefault(); focusMove(layer(), 0, dir === 'south' || dir === 'east' ? 1 : -1); } return;
    }
    if (e.repeat) { if (go || dir || e.code === 'Tab') e.preventDefault(); return; }
    if (app.combat.active) {
      const n = /^Digit(\d)$/.exec(e.code);
      if (n) { app.combat.press(n[1]); return; } if (e.code === 'KeyX') { app.combat.press('X'); return; }
      if (e.code === 'KeyQ') { if (app.game.canTransform()) app.act(() => app.game.transform()); else { audio.sfx('deny'); app.toast('The moon is not full yet.', 'bad'); } return; }
      if (e.code === 'Tab' || dir === 'west' || dir === 'east') { e.preventDefault(); app.combat.cycle(dir === 'west' || e.shiftKey ? -1 : 1); return; }
      if (go) { e.preventDefault(); if (app.busy) app.hurry(); else app.combat.press('1'); return; } if (PANELS[e.code] === 'bag') app.openPanel('bag'); return;
    }
    if (go && document.activeElement?.matches('button') && document.activeElement !== document.body) return;
    if (go) { e.preventDefault(); if (app.busy) app.hurry(); else primary(); return; }
    if (dir) { e.preventDefault(); app.move(dir); return; } if (PANELS[e.code]) return app.openPanel(PANELS[e.code]);
    if (e.code === 'KeyE') return primary(); if (e.code === 'KeyF') { if (app.game.secretHere()) { audio.sfx('search'); app.act(() => app.game.search()); } return; } if (e.code === 'KeyR') app.act(() => app.game.rest());
  });
}

let held = new Set<number>(); let axis = '';
export function pollPad() {
  const p = navigator.getGamepads?.().find((g) => g && g.mapping === 'standard'); if (!p) return;
  const now = new Set(p.buttons.flatMap((b, i) => (b.pressed ? [i] : []))); const [x, y] = p.axes; const ax = Math.abs(x) > 0.6 ? (x > 0 ? 'E' : 'W') : Math.abs(y) > 0.6 ? (y > 0 ? 'S' : 'N') : '';
  const hit = (i: number) => now.has(i) && !held.has(i); const d = hit(12) || (ax === 'N' && axis !== 'N') ? 'north' : hit(13) || (ax === 'S' && axis !== 'S') ? 'south' : hit(14) || (ax === 'W' && axis !== 'W') ? 'west' : hit(15) || (ax === 'E' && axis !== 'E') ? 'east' : null;
  const v: Record<string, [number, number]> = { north: [0, -1], south: [0, 1], west: [-1, 0], east: [1, 0] }; const world = app.mode === 'play' && !app.panelOpen && !app.modalUp && !app.explore.talking && !app.anyKey;
  if (d || now.size) document.body.classList.add('keys');
  if (d) { if (world && !app.combat.active) app.move(d as Dir); else focusMove(layer(), ...v[d]); }
  if (hit(0)) { const f = document.activeElement as HTMLElement | null; if (app.anyKey) app.anyKey(); else if (app.modalUp && !$('#modal .modal').classList.contains('choice')) app.dismiss(); else if (world && app.busy) app.hurry(); else if (f && f !== document.body && layer().contains(f)) f.click(); else if (world && app.combat.active) app.combat.press('1'); else if (world) primary(); }
  if (hit(1)) { if (app.combat.active && !app.panelOpen) app.combat.press('2'); else escape(); }
  if (world && hit(2)) app.openPanel('bag'); if (world && hit(3)) { if (app.combat.active) { if (app.game.canTransform()) app.act(() => app.game.transform()); } else if (app.game.secretHere()) app.act(() => app.game.search()); else app.act(() => app.game.rest()); }
  if (world && app.combat.active && (hit(4) || hit(5))) app.combat.cycle(hit(4) ? -1 : 1); if (hit(8) && world) app.openPanel('map'); if (hit(9)) escape();
  held = now; axis = ax;
}
