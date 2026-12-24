export interface Settings { master: number; music: number; ambience: number; sfx: number; text: number; speed: number; reduced: boolean; shake: boolean; contrast: boolean }
const DEFAULTS: Settings = { master: 0.8, music: 0.6, ambience: 0.6, sfx: 0.8, text: 1, speed: 1, reduced: false, shake: true, contrast: false };
function load(): Settings {
  const base = { ...DEFAULTS, reduced: matchMedia('(prefers-reduced-motion: reduce)').matches };
  try {
    const o = JSON.parse(localStorage.getItem('dma.settings') ?? '{}') as Record<string, unknown>;
    for (const k of Object.keys(base) as (keyof Settings)[]) if (typeof o[k] === typeof base[k]) (base as Record<string, unknown>)[k] = o[k];
  } catch { /* unreadable settings fall back to defaults */ }
  return base;
}
export const settings = load();
const listeners: (() => void)[] = [];
export const onSettings = (f: () => void) => { listeners.push(f); f(); };
export function setSetting<K extends keyof Settings>(k: K, v: Settings[K]) {
  settings[k] = v;
  try { localStorage.setItem('dma.settings', JSON.stringify(settings)); } catch { /* storage full */ }
  listeners.forEach((f) => f());
}
