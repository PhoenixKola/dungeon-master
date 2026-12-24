import { Howl, Howler } from 'howler';
import { onSettings, settings } from '../settings';

const url = (n: string) => [`./audio/${n}.ogg`];
const ROOM_AMB: Record<string, string> = { smithy: 'amb_fire', merchant_shop: 'amb_fire', goblin_nest: 'amb_fire', troll_den: 'amb_fire', ancient_chamber: 'amb_moon', moonwell: 'amb_moon', ancient_gate: 'amb_cave', sunken_crypt: 'amb_cave', crypt_depths: 'amb_cave', watchtower_cellar: 'amb_cave' };
const REGION: Record<string, [string, string]> = { village: ['m_village', 'amb_night'], forest: ['m_forest', 'amb_night'], moon: ['m_title', 'amb_night'], caves: ['m_caves', 'amb_cave'], frost: ['m_frost', 'amb_ice'], mire: ['m_mire', 'amb_marsh'] };

class Channel {
  name = ''; private howl: Howl | null = null; private level = 0;
  constructor(private kind: 'music' | 'ambience') {}
  play(name: string, fade = 1400) {
    if (name === this.name) return;
    const old = this.howl; this.name = name; this.howl = null;
    if (old) { old.fade(old.volume(), 0, fade); setTimeout(() => old.unload(), fade + 80); }
    if (!name) return;
    const h = new Howl({ src: url(name), loop: true, volume: 0 }); this.howl = h; h.play(); h.fade(0, this.target(), fade);
  }
  private target() { return settings[this.kind] * (1 - this.level); }
  duck(by: number) { this.level = by; this.howl?.fade(this.howl.volume(), this.target(), 350); }
  refresh() { this.howl?.volume(this.target()); }
}
class Audio {
  private music = new Channel('music'); private amb = new Channel('ambience'); private fx = new Map<string, Howl>(); private last = new Map<string, number>();
  constructor() {
    onSettings(() => { Howler.volume(settings.master); this.music?.refresh(); this.amb?.refresh(); });
    document.addEventListener('visibilitychange', () => Howler.mute(document.hidden));
  }
  sfx(name: string, vol = 1, rate = 1) {
    if (!settings.sfx) return;
    const now = performance.now(); if (now - (this.last.get(name) ?? -99) < 35) return; this.last.set(name, now);
    let h = this.fx.get(name); if (!h) { h = new Howl({ src: url(name) }); this.fx.set(name, h); }
    const id = h.play(); h.volume(vol * settings.sfx, id); h.rate(rate * (0.96 + Math.random() * 0.08), id);
  }
  preload(names: string[]) { for (const n of names) if (!this.fx.has(n)) this.fx.set(n, new Howl({ src: url(n) })); }
  room(id: string, region: string) { const [m, a] = REGION[region]; this.music.play(m); this.amb.play(ROOM_AMB[id] ?? a); }
  score(name: string, fade = 500) { this.music.play(name, fade); }
  ambience(name: string) { this.amb.play(name); }
  duck(by: number) { this.music.duck(by); }
}
export const audio = new Audio();
