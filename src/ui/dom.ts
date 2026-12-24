import { ITEMS } from '../engine/content';
type Child = Node | string | number | null | undefined | false | Child[];
type Props = { class?: string; html?: string; tip?: string; style?: string; [k: string]: unknown };
export function h<K extends keyof HTMLElementTagNameMap>(tag: K, props: Props | null = null, ...kids: Child[]): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') e.className = String(v); else if (k === 'html') e.innerHTML = String(v); else if (k === 'tip') e.dataset.tip = String(v);
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v as EventListener); else e.setAttribute(k, v === true ? '' : String(v));
  }
  const add = (c: Child) => { if (Array.isArray(c)) c.forEach(add); else if (c instanceof Node) e.append(c); else if (c !== null && c !== undefined && c !== false) e.append(String(c)); };
  kids.forEach(add); return e;
}
export const $ = (s: string) => document.querySelector<HTMLElement>(s)!;
export const itemIcon = (id: string, cls = '') => h('img', { class: `icon ${cls}`, src: `./art/i_${id}.webp`, alt: '', draggable: 'false' });
export const skillIcon = (id: string) => h('img', { class: 'icon', src: `./art/sk_${id}.webp`, alt: '', draggable: 'false' });
export const rarity = (id: string) => `r-${ITEMS[id].rarity}`;
const P: Record<string, string> = {
  map: '<path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2zM9 4v14M15 6v14"/>', bag: '<path d="M5 9h14l1 11H4zM8 9V7a4 4 0 018 0v2M9 13h6"/>', hero: '<path d="M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c1-5 4-7 8-7s7 2 8 7"/>',
  book: '<path d="M12 6c-2-2-5-2-8-2v14c3 0 6 0 8 2 2-2 5-2 8-2V4c-3 0-6 0-8 2zM12 6v14"/>', menu: '<path d="M4 7h16M4 12h16M4 17h16"/>', close: '<path d="M6 6l12 12M18 6L6 18"/>',
  search: '<path d="M10.5 17a6.5 6.5 0 100-13 6.5 6.5 0 000 13zM15.5 15.5L21 21"/>', rest: '<path d="M4 20h16M7 20l5-7 5 7M12 13V9M12 9c-3-1-2-4 0-6 2 2 3 5 0 6z"/>', lock: '<path d="M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 017 0v3"/>',
  talk: '<path d="M4 5h16v11h-9l-5 4v-4H4z"/>', hand: '<path d="M8 12V5.500a1.500 1.500 0 013 0V11m0-1V4.500a1.500 1.500 0 013 0V11m0-.500V6a1.500 1.500 0 013 0v8c0 4-2 7-6 7-3 0-4-1-6-4l-2.500-4c-.700-1.400 1.200-2.500 2.200-1.300L8 14"/>',
};
export const glyph = (n: string) => h('span', { class: 'glyph', html: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n]}</svg>` });

const tip = h('div', { id: 'tip', role: 'tooltip' });
export const touch = matchMedia('(hover: none) and (pointer: coarse)').matches;
export const onPhone = 'Capacitor' in window;
export function initTips() {
  document.body.append(tip);
  let cur: HTMLElement | null = null;
  const show = (e: Event) => {
    const t = (e.target as HTMLElement).closest?.<HTMLElement>('[data-tip]') ?? null;
    if (t === cur) return; cur = t;
    if (!t) { tip.classList.remove('on'); return; }
    tip.innerHTML = t.dataset.tip!; tip.classList.add('on');
    const r = t.getBoundingClientRect(), b = tip.getBoundingClientRect();
    tip.style.left = `${Math.max(8, Math.min(innerWidth - b.width - 8, r.left + r.width / 2 - b.width / 2))}px`;
    tip.style.top = `${r.top - b.height - 10 > 8 ? r.top - b.height - 10 : r.bottom + 10}px`;
  };
  document.addEventListener('pointerover', (e) => { if (e.pointerType === 'mouse') show(e); }); document.addEventListener('focusin', (e) => { if (document.body.classList.contains('keys')) show(e); });
  document.addEventListener('pointerdown', () => hideTip());
  let press = 0; let held = false;
  document.addEventListener('pointerdown', (e) => { held = false; clearTimeout(press); if (e.pointerType === 'touch') press = window.setTimeout(() => { show(e); held = cur !== null; }, 380); });
  for (const n of ['pointerup', 'pointercancel']) document.addEventListener(n, () => { clearTimeout(press); if (held) hideTip(); });
  document.addEventListener('click', (e) => { if (held) { held = false; e.preventDefault(); e.stopPropagation(); } }, true);
  document.addEventListener('contextmenu', (e) => e.preventDefault());
  new MutationObserver(() => { if (cur && !cur.isConnected) hideTip(); }).observe(document.body, { childList: true, subtree: true });
  function hideTip() { cur = null; tip.classList.remove('on'); }
}
export const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!);

/** Moves focus to the nearest control in a direction, for arrow keys and gamepads. */
export function focusMove(root: HTMLElement, dx: number, dy: number) {
  const all = [...root.querySelectorAll<HTMLElement>('button:not(:disabled),input,select,[tabindex="0"]')].filter((e) => e.offsetParent !== null && getComputedStyle(e).visibility !== 'hidden');
  const cur = document.activeElement as HTMLElement | null;
  if (!cur || !root.contains(cur)) { all[0]?.focus(); return; }
  const c = cur.getBoundingClientRect(); const cx = c.left + c.width / 2, cy = c.top + c.height / 2; let best: HTMLElement | null = null, score = 1e9;
  for (const e of all) {
    if (e === cur) continue; const r = e.getBoundingClientRect(); const x = r.left + r.width / 2 - cx, y = r.top + r.height / 2 - cy; const along = x * dx + y * dy, off = Math.abs(x * dy) + Math.abs(y * dx);
    if (along < 4) continue; const s = along + off * 2.4; if (s < score) { score = s; best = e; }
  }
  best?.focus(); best?.scrollIntoView({ block: 'nearest' });
}
