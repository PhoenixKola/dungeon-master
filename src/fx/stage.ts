import 'pixi.js/unsafe-eval';
import { Application, Assets, Container, Graphics, Mesh, MeshGeometry, PlaneGeometry, Shader, Sprite, Texture, UniformGroup, type WebGLRenderer } from 'pixi.js';
import type { Element } from '../engine/types';
import { clock, ease } from './clock';
import { ACTOR_FRAG, ACTOR_VERT, SCENE_FRAG, SCENE_VERT } from './shaders';

export const art = (n: string) => `./art/${n}.webp`;
type V3 = [number, number, number];
export interface Mood { fog: V3; fogAmt: number; water: number; glow: number; flicker: number; tint: V3; motes: Mote; accent: string }
export type Mote = 'ember' | 'firefly' | 'dust' | 'silver' | 'snow' | 'wisp';
const M = (fog: V3, fogAmt: number, water: number, glow: number, flicker: number, tint: V3, motes: Mote, accent: string): Mood => ({ fog, fogAmt, water, glow, flicker, tint, motes, accent });
export const MOODS: Record<string, Mood> = {
  village: M([0.2, 0.24, 0.38], 0.55, 0.6, 0.5, 0.55, [1, 0.95, 0.9], 'dust', '#f0b35c'),
  forest: M([0.17, 0.29, 0.31], 0.95, 0.2, 0.45, 0.4, [0.86, 0.98, 0.98], 'firefly', '#79c9a4'),
  moon: M([0.36, 0.36, 0.56], 0.7, 0.6, 0.55, 0.3, [0.95, 0.94, 1.08], 'silver', '#c9cdf6'),
  caves: M([0.13, 0.1, 0.12], 0.6, 0.3, 0.5, 0.85, [1.05, 0.9, 0.8], 'ember', '#f08a4b'),
  frost: M([0.34, 0.55, 0.68], 0.65, 0.5, 0.4, 0.3, [0.86, 1, 1.12], 'snow', '#7fd8f2'),
  mire: M([0.13, 0.26, 0.19], 1.05, 1, 0.5, 0.5, [0.86, 1.02, 0.9], 'wisp', '#8fdc86'),
};
const INDOOR = new Set(['merchant_shop', 'smithy']);
export const moodOf = (region: string, room = ''): Mood => (INDOOR.has(room) ? { ...MOODS.village, fogAmt: 0.12, water: 0, motes: room === 'smithy' ? 'ember' : 'dust', flicker: 0.8 } : MOODS[region]);

export const COLORS: Record<Element, [number, number]> = {
  steel: [0xf2f5ff, 0x9fb2dd], fire: [0xffd27a, 0xff6a2b], frost: [0xe6fbff, 0x62c8f5], lightning: [0xffffff, 0x7fa8ff],
  shadow: [0xe0b0ff, 0x7a3df0], holy: [0xfff3c4, 0xf2bd4e], arcane: [0xf0dcff, 0xa06bff], poison: [0xe2ff9c, 0x77c93a],
};
const rgb = (n: number): V3 => [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
const rnd = (a: number, b: number) => a + Math.random() * (b - a);

function paint(w: number, h: number, f: (c: CanvasRenderingContext2D) => void): Texture {
  const c = document.createElement('canvas'); c.width = w; c.height = h; f(c.getContext('2d')!); return Texture.from(c);
}
const T = {} as Record<'dot' | 'smoke' | 'streak' | 'shard' | 'arc' | 'ring' | 'ray' | 'shadow', Texture>;
function makeTextures() {
  const radial = (stops: [number, string][]) => (c: CanvasRenderingContext2D) => { const g = c.createRadialGradient(64, 64, 0, 64, 64, 64); stops.forEach(([o, s]) => g.addColorStop(o, s)); c.fillStyle = g; c.fillRect(0, 0, 128, 128); };
  T.dot = paint(128, 128, radial([[0, 'rgba(255,255,255,1)'], [0.12, 'rgba(255,255,255,.85)'], [0.35, 'rgba(255,255,255,.22)'], [1, 'rgba(255,255,255,0)']]));
  T.smoke = paint(128, 128, (c) => { for (let i = 0; i < 26; i++) { const x = rnd(34, 94), y = rnd(34, 94), r = rnd(14, 34); const g = c.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, 'rgba(255,255,255,.13)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(0, 0, 128, 128); } });
  T.streak = paint(128, 16, (c) => { const g = c.createLinearGradient(0, 0, 128, 0); g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(0.75, 'rgba(255,255,255,.9)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.beginPath(); c.ellipse(64, 8, 64, 5, 0, 0, 7); c.fill(); });
  T.shard = paint(48, 48, (c) => { c.fillStyle = '#fff'; c.beginPath(); c.moveTo(24, 0); c.lineTo(33, 26); c.lineTo(24, 48); c.lineTo(16, 24); c.fill(); });
  T.arc = paint(512, 512, (c) => {
    for (let i = 0; i < 46; i++) { const k = i / 46; c.strokeStyle = `rgba(255,255,255,${0.028 + 0.1 * k ** 5})`; c.lineWidth = 2 + 60 * (1 - k); c.beginPath(); c.arc(256, 256, 205 + k * 26, -1.15 + (1 - k) * 0.25, 1.15 - (1 - k) * 0.55); c.stroke(); }
    c.globalCompositeOperation = 'destination-in'; const g = c.createLinearGradient(0, 60, 0, 450); g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(0.55, 'rgba(0,0,0,1)'); g.addColorStop(1, 'rgba(0,0,0,.2)'); c.fillStyle = g; c.fillRect(0, 0, 512, 512);
  });
  T.ring = paint(256, 256, (c) => { const g = c.createRadialGradient(128, 128, 84, 128, 128, 127); g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(0.72, 'rgba(255,255,255,.75)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(0, 0, 256, 256); });
  T.ray = paint(64, 256, (c) => { const g = c.createLinearGradient(0, 0, 0, 256); g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(0.4, 'rgba(255,255,255,.55)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(0, 0, 64, 256); c.globalCompositeOperation = 'destination-in'; const w = c.createLinearGradient(0, 0, 64, 0); w.addColorStop(0, 'rgba(0,0,0,0)'); w.addColorStop(0.5, '#000'); w.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = w; c.fillRect(0, 0, 64, 256); });
  T.shadow = paint(256, 64, (c) => { c.scale(1, 0.25); const g = c.createRadialGradient(128, 128, 10, 128, 128, 126); g.addColorStop(0, 'rgba(0,0,0,.72)'); g.addColorStop(0.6, 'rgba(0,0,0,.34)'); g.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = g; c.fillRect(0, 0, 256, 256); });
}

interface Bit { s: Sprite; vx: number; vy: number; g: number; drag: number; life: number; age: number; a: number; s0: number; s1: number; spin: number; face: boolean }
export interface BitOpts { tex?: keyof typeof T; color?: number; vx?: number; vy?: number; g?: number; drag?: number; life?: number; a?: number; s0?: number; s1?: number; spin?: number; rot?: number; add?: boolean; sx?: number; face?: boolean }

export class Actor {
  root = new Container();
  mesh: Mesh<MeshGeometry, Shader>;
  shadow: Sprite;
  u: UniformGroup;
  x = 0; y = 0; w: number; h: number; hover = 0; seed = Math.random() * 20; dead = false;
  private light = 1;
  constructor(tex: Texture, height: number, tint: V3, hover = 0) {
    this.h = height; this.w = (height * tex.width) / tex.height; this.hover = hover;
    const g = new PlaneGeometry({ width: this.w, height: this.h, verticesX: 12, verticesY: 16 });
    this.u = new UniformGroup({
      uTime: { value: 0, type: 'f32' }, uSeed: { value: this.seed, type: 'f32' }, uSway: { value: 1, type: 'f32' }, uBreath: { value: 1, type: 'f32' }, uLean: { value: 0, type: 'f32' },
      uAlpha: { value: 1, type: 'f32' }, uDissolve: { value: 0, type: 'f32' }, uLight: { value: 1, type: 'f32' }, uSize: { value: new Float32Array([this.w, this.h]), type: 'vec2<f32>' },
      uFlashC: { value: new Float32Array(4), type: 'vec4<f32>' }, uOutline: { value: new Float32Array(4), type: 'vec4<f32>' }, uTintC: { value: new Float32Array(tint), type: 'vec3<f32>' }, uEdge: { value: new Float32Array([0.8, 0.85, 1]), type: 'vec3<f32>' },
    });
    this.mesh = new Mesh({ geometry: g, shader: Shader.from({ gl: { vertex: ACTOR_VERT, fragment: ACTOR_FRAG }, resources: { uTexture: tex.source, uSampler: tex.source.style, actor: this.u } }) });
    this.mesh.pivot.set(this.w / 2, this.h);
    this.shadow = new Sprite(T.shadow); this.shadow.anchor.set(0.5); this.shadow.width = this.w * 0.95; this.shadow.height = this.h * 0.12;
    this.root.addChild(this.shadow, this.mesh);
  }
  set(k: string, v: number) { (this.u.uniforms as Record<string, unknown>)[k] = v; }
  vec(k: string, v: number[]) { ((this.u.uniforms as Record<string, unknown>)[k] as Float32Array).set(v); }
  place(x: number, y: number) { this.x = x; this.y = y; this.root.position.set(x, y); }
  get mid() { const z = this.root.scale.y; return { x: this.root.x + this.mesh.x * z, y: this.root.y + (this.mesh.y - this.h * 0.52 - this.lift) * z }; }
  private get lift() { return this.hover * this.h; }
  update(t: number) {
    this.set('uTime', t / 1000);
    this.mesh.pivot.y = this.h + this.lift + (this.hover ? Math.sin(t / 620 + this.seed) * this.h * 0.035 : 0);
    this.shadow.alpha = (this.dead ? 0 : 1) * (this.hover ? 0.55 : 1) * (this.u.uniforms as { uAlpha: number }).uAlpha;
  }
  outline(color: number | null) { this.vec('uOutline', color === null ? [0, 0, 0, 0] : [...rgb(color), 1]); }
  flash(color = 0xffffff, ms = 170, a = 0.5) { return clock.tween(ms, (k) => this.vec('uFlashC', [...rgb(color), a * (1 - k)]), ease.linear); }
  dim(on: boolean) { const from = this.light; this.light = on ? 0.62 : 1; clock.tween(200, (k) => this.set('uLight', from + (this.light - from) * k)); }
  /** Resolves at the moment of contact; the return happens on its own. */
  async lunge(dist: number) {
    const dir = Math.sign(dist);
    await clock.tween(110, (k) => { this.mesh.x = -dir * 26 * k; this.set('uLean', -dir * 0.045 * k); });
    await clock.tween(105, (k) => { this.mesh.x = -dir * 26 + (dist + dir * 26) * k; this.set('uLean', dir * (-0.045 + 0.15 * k)); }, ease.in);
    void clock.tween(260, (k) => { this.mesh.x = dist * (1 - k); this.set('uLean', dir * 0.105 * (1 - k)); }, ease.inOut);
  }
  async raise(dir: number) {
    await clock.tween(170, (k) => { this.set('uLean', -dir * 0.05 * k); this.mesh.y = -10 * k; });
    clock.tween(280, (k) => { this.set('uLean', dir * (-0.05 + 0.11 * ease.hump(k)) * (1 - k * 0.3) * (k < 1 ? 1 : 0)); this.mesh.y = -10 * (1 - k); }, ease.linear);
  }
  recoil(dir: number, force = 1) { clock.tween(330, (k) => { const e = Math.sin(k * Math.PI) * (1 - k); this.mesh.x = dir * 62 * force * e; this.set('uLean', dir * 0.13 * force * e); this.mesh.scale.set(1 + 0.07 * e * force, 1 - 0.07 * e * force); }, ease.linear); }
  dodge(dir: number) { clock.tween(360, (k) => { const e = ease.hump(k); this.mesh.x = dir * 95 * e; this.set('uLean', dir * 0.08 * e); this.set('uAlpha', 1 - 0.45 * e); }, ease.linear); }
  async dissolve(color: number, ms = 850) { this.dead = true; this.vec('uEdge', rgb(color)); await clock.tween(ms, (k) => this.set('uDissolve', k), ease.linear); }
  async appear(color: number, ms = 520) { this.vec('uEdge', rgb(color)); this.set('uDissolve', 1); await clock.tween(ms, (k) => this.set('uDissolve', 1 - k), ease.linear); }
  fade(to: number, ms = 300) { const from = (this.u.uniforms as { uAlpha: number }).uAlpha; return clock.tween(ms, (k) => this.set('uAlpha', from + (to - from) * k)); }
  destroy() { this.root.destroy({ children: true }); }
}

export class Stage {
  app = new Application();
  world = new Container(); actors = new Container(); fx = new Container(); motes = new Container();
  mood: Mood = MOODS.moon;
  options = { reduced: false, shake: true };
  private scene!: UniformGroup; private sceneShader!: Shader;
  private bits: Bit[] = []; private pool: Sprite[] = []; private moteList: (Bit & { kind: Mote; phase: number })[] = [];
  private all = new Set<Actor>();
  private mouse = { x: 0, y: 0, tx: 0, ty: 0 };
  private shakeAmt = 0; private zoom = 0; private real = 0; private token = 0;
  onFrame: ((ms: number) => void) | null = null;
  frames: number[] = [];

  async init(host: HTMLElement) {
    await this.app.init({ preference: 'webgl', resizeTo: window, antialias: false, resolution: Math.min(window.devicePixelRatio || 1, 2), autoDensity: true, backgroundColor: 0x05060c, powerPreference: 'high-performance' });
    // Pixi only fills 16 texture units, and phones that offer more warn about the empty ones.
    const r = this.app.renderer as WebGLRenderer; for (let i = 16; i < r.limits.maxTextures; i++) r.texture.bind(Texture.EMPTY, i);
    host.append(this.app.canvas);
    this.app.canvas.setAttribute('aria-hidden', 'true');
    makeTextures();
    const n3 = () => new Float32Array(3);
    this.scene = new UniformGroup({
      uMix: { value: 0, type: 'f32' }, uTime: { value: 0, type: 'f32' }, uFog: { value: 0, type: 'f32' }, uWater: { value: 0, type: 'f32' }, uDim: { value: 0, type: 'f32' }, uGlow: { value: 0.4, type: 'f32' }, uFlicker: { value: 0.4, type: 'f32' }, uSoft: { value: 0, type: 'f32' }, uDesat: { value: 0, type: 'f32' },
      uPar: { value: new Float32Array(2), type: 'vec2<f32>' }, uFit: { value: new Float32Array([1, 1]), type: 'vec2<f32>' }, uPan: { value: new Float32Array(2), type: 'vec2<f32>' }, uFogColor: { value: n3(), type: 'vec3<f32>' }, uFlash: { value: new Float32Array(4), type: 'vec4<f32>' },
    });
    const e = Texture.EMPTY.source;
    this.sceneShader = Shader.from({ gl: { vertex: SCENE_VERT, fragment: SCENE_FRAG }, resources: { uA: e, uAd: e, uB: e, uBd: e, scene: this.scene } });
    const quad = new MeshGeometry({ positions: new Float32Array([0, 0, 1, 0, 1, 1, 0, 1]), uvs: new Float32Array([0, 0, 1, 0, 1, 1, 0, 1]), indices: new Uint32Array([0, 1, 2, 0, 2, 3]) });
    const bg = new Mesh({ geometry: quad, shader: this.sceneShader });
    this.world.addChild(this.motes, this.actors, this.fx);
    this.actors.sortableChildren = true;
    this.app.stage.addChild(bg, this.world);
    window.addEventListener('pointermove', (ev) => { this.mouse.tx = (ev.clientX / innerWidth - 0.5) * 2; this.mouse.ty = (ev.clientY / innerHeight - 0.5) * 2; }, { passive: true });
    this.app.ticker.add((t) => this.frame(t.elapsedMS));
  }
  get w() { return this.app.screen.width; }
  get h() { return this.app.screen.height; }
  /** Characters are sized from the screen height, held back on narrow screens. */
  get unit() { return Math.min(this.h, this.w * 0.72); }
  private u<K extends string>(k: K) { return (this.scene.uniforms as Record<string, unknown>)[k] as Float32Array; }
  private n(k: string, v: number) { (this.scene.uniforms as Record<string, unknown>)[k] = v; }
  private gn(k: string) { return (this.scene.uniforms as Record<string, unknown>)[k] as number; }

  private frame(ms: number) {
    this.frames.push(ms); if (this.frames.length > 600) this.frames.shift();
    this.real += ms;
    const dt = clock.tick(ms);
    const s = Math.min(3, ms / 16.7);
    const m = this.mouse; const calm = this.options.reduced;
    m.x += (m.tx - m.x) * 0.045 * s; m.y += (m.ty - m.y) * 0.045 * s;
    const t = this.real / 1000;
    this.n('uTime', t % 3600);
    this.u('uPar').set(calm ? [0, 0] : [(m.x * 0.02 + Math.sin(t * 0.21) * 0.007), (m.y * 0.009 + Math.cos(t * 0.17) * 0.003)]);
    const aspect = this.w / this.h / (16 / 9); const z = 1.055 + this.zoom;
    this.u('uFit').set(aspect > 1 ? [1 / z, 1 / aspect / z] : [aspect / z, 1 / z]);
    this.shakeAmt *= 0.88 ** s; const sh = this.options.shake && !calm ? this.shakeAmt : 0;
    const sx = Math.sin(t * 71) * sh, sy = Math.cos(t * 83) * sh;
    this.u('uPan').set([-sx / this.w, -sy / this.h + (aspect > 1 ? 0.035 * (aspect - 1) : 0)]);
    const wz = 1 + this.zoom;
    this.world.scale.set(wz); this.world.position.set(sx + this.w / 2 * (1 - wz) + (calm ? 0 : -m.x * 5), sy + this.h * 0.6 * (1 - wz));
    for (const a of this.all) a.update(calm ? 0 : this.real);
    this.stepBits(dt / 1000); this.stepMotes(ms / 1000);
    this.onFrame?.(ms);
  }

  // ---- scenes
  async load(name: string): Promise<[Texture, Texture]> {
    const [a, d] = await Promise.all([Assets.load<Texture>({ src: art(name), data: { autoGenerateMipmaps: true } }), Assets.load<Texture>(art(`${name}_d`)).catch(() => Texture.WHITE)]);
    return [a, d];
  }
  prefetch(names: string[]) { for (const n of names) void this.load(n).catch(() => {}); }
  async show(name: string, mood: Mood, ms = 1000) {
    const mine = ++this.token;
    const [a, d] = await this.load(name);
    if (mine !== this.token) return;
    const r = this.sceneShader.resources as Record<string, unknown>;
    if (this.gn('uMix') >= 0.5) { r.uA = r.uB; r.uAd = r.uBd; }
    r.uB = a.source; r.uBd = d.source; this.n('uMix', 0);
    this.mood = mood; this.setMotes(mood.motes);
    const fog0 = [...this.u('uFogColor')]; const from = ['uFog', 'uWater', 'uGlow', 'uFlicker', 'uDim'].map((k) => this.gn(k)); const to = [mood.fogAmt, mood.water, mood.glow, mood.flicker, 1];
    const push = this.options.reduced ? 0 : 0.05;
    await clock.tween(this.options.reduced ? 250 : ms, (k) => {
      if (mine !== this.token) return;
      this.n('uMix', k); this.zoom = push * ease.hump(k);
      this.u('uFogColor').set(mood.fog.map((v, i) => fog0[i] + (v - fog0[i]) * k));
      ['uFog', 'uWater', 'uGlow', 'uFlicker', 'uDim'].forEach((n, i) => this.n(n, from[i] + (to[i] - from[i]) * k));
    }, ease.inOut);
  }
  soften(on: boolean, dim = on ? 0.62 : 1) { const a = this.gn('uSoft'), b = this.gn('uDim'); clock.tween(320, (k) => { this.n('uSoft', a + ((on ? 0.75 : 0) - a) * k); this.n('uDim', b + (dim - b) * k); }); }
  desaturate(on: boolean, ms = 1400) { const a = this.gn('uDesat'); clock.tween(ms, (k) => this.n('uDesat', a + ((on ? 0.92 : 0) - a) * k)); }
  flash(color: number, a = 0.4, ms = 260) { if (this.options.reduced) a *= 0.3; const c = rgb(color); clock.tween(ms, (k) => this.u('uFlash').set([...c, a * (1 - k)]), ease.linear); }
  shake(px: number) { this.shakeAmt = Math.min(34, Math.max(this.shakeAmt, px)); }
  punch(z = 0.03, ms = 260) { if (!this.options.reduced) clock.tween(ms, (k) => { this.zoom = z * (1 - k); }); }

  // ---- actors
  async actor(tex: string, height: number, hover = 0): Promise<Actor> {
    const t = await Assets.load<Texture>({ src: art(tex), data: { autoGenerateMipmaps: true } });
    const a = new Actor(t, height * this.unit, this.mood.tint, hover);
    this.actors.addChild(a.root); this.all.add(a); return a;
  }
  remove(a: Actor) { this.all.delete(a); if (!a.root.destroyed) a.destroy(); }

  // ---- particles
  bit(x: number, y: number, o: BitOpts) {
    if (this.bits.length > 520) return;
    const s = this.pool.pop() ?? new Sprite(); s.texture = T[o.tex ?? 'dot']; s.anchor.set(0.5); s.blendMode = o.add === false ? 'normal' : 'add'; s.tint = o.color ?? 0xffffff; s.position.set(x, y); s.rotation = o.rot ?? 0; s.visible = true;
    const s0 = o.s0 ?? 0.3; s.scale.set(s0 * (o.sx ?? 1), s0); s.alpha = 0; this.fx.addChild(s);
    this.bits.push({ s, vx: o.vx ?? 0, vy: o.vy ?? 0, g: o.g ?? 0, drag: o.drag ?? 0, life: o.life ?? 0.6, age: 0, a: o.a ?? 1, s0, s1: o.s1 ?? 0, spin: o.spin ?? 0, face: !!o.face });
  }
  private stepBits(dt: number) {
    if (!dt) return;
    for (let i = this.bits.length - 1; i >= 0; i--) {
      const b = this.bits[i]; b.age += dt; const k = b.age / b.life;
      if (k >= 1) { b.s.visible = false; b.s.removeFromParent(); this.pool.push(b.s); this.bits.splice(i, 1); continue; }
      const d = Math.exp(-b.drag * dt); b.vx *= d; b.vy = b.vy * d + b.g * dt; b.s.x += b.vx * dt; b.s.y += b.vy * dt;
      const z = b.s0 + (b.s1 - b.s0) * k; b.s.scale.set(z * (b.s.scale.x / (b.s.scale.y || 1)) || z, z); if (b.face) b.s.rotation = Math.atan2(b.vy, b.vx); else b.s.rotation += b.spin * dt;
      b.s.alpha = b.a * Math.min(1, k * 9) * (1 - k) ** 0.8;
    }
  }
  private setMotes(kind: Mote) {
    for (const m of this.moteList) { m.life = Math.min(m.life, m.age + 1.2); }
    const n = this.options.reduced ? 8 : { ember: 34, firefly: 26, dust: 26, silver: 40, snow: 70, wisp: 24 }[kind];
    for (let i = 0; i < n; i++) this.mote(kind, true);
  }
  private mote(kind: Mote, spread = false) {
    const P = {
      ember: { c: 0xff9a4a, s: [0.04, 0.12], vx: [-14, 26], vy: [-70, -24], a: 0.9 }, firefly: { c: 0xbdf5b0, s: [0.07, 0.17], vx: [-14, 14], vy: [-10, 10], a: 0.8 },
      dust: { c: 0xffe2b0, s: [0.03, 0.08], vx: [-8, 12], vy: [-8, 5], a: 0.45 }, silver: { c: 0xdfe3ff, s: [0.04, 0.12], vx: [-7, 7], vy: [-22, -6], a: 0.75 },
      snow: { c: 0xffffff, s: [0.04, 0.12], vx: [-46, -12], vy: [26, 70], a: 0.75 }, wisp: { c: 0x9dff9a, s: [0.1, 0.28], vx: [-12, 12], vy: [-12, 4], a: 0.6 },
    }[kind];
    const s = new Sprite(T.dot); s.anchor.set(0.5); s.blendMode = 'add'; s.tint = P.c; const z = rnd(P.s[0], P.s[1]) * (kind === 'snow' && Math.random() < 0.1 ? 2.2 : 1);
    s.scale.set(z); s.position.set(rnd(-0.05, 1.08) * this.w, spread || kind !== 'snow' ? rnd(kind === 'ember' || kind === 'firefly' || kind === 'wisp' ? 0.35 : 0, 0.98) * this.h : -20); s.alpha = 0;
    this.motes.addChild(s);
    this.moteList.push({ s, vx: rnd(P.vx[0], P.vx[1]), vy: rnd(P.vy[0], P.vy[1]), g: 0, drag: 0, life: rnd(5, 12), age: spread ? rnd(0, 4) : 0, a: P.a, s0: z, s1: z, spin: 0, face: false, kind, phase: rnd(0, 9) });
  }
  private stepMotes(dt: number) {
    for (let i = this.moteList.length - 1; i >= 0; i--) {
      const m = this.moteList[i]; m.age += dt; const k = m.age / m.life;
      if (k >= 1) { m.s.destroy(); this.moteList.splice(i, 1); if (m.kind === this.mood.motes) this.mote(m.kind); continue; }
      const w = Math.sin(m.age * 1.3 + m.phase); m.s.x += (m.vx + w * 12) * dt; m.s.y += (m.vy + Math.cos(m.age * 0.9 + m.phase) * 7) * dt;
      const blink = m.kind === 'firefly' || m.kind === 'wisp' ? 0.35 + 0.65 * Math.max(0, Math.sin(m.age * 1.7 + m.phase)) : 0.75 + 0.25 * w;
      m.s.alpha = m.a * blink * Math.min(1, k * 6, (1 - k) * 6);
    }
  }

  // ---- effects
  burst(x: number, y: number, el: Element, power = 1) {
    const [a, b] = COLORS[el]; const n = Math.round(16 * power);
    this.bit(x, y, { color: b, s0: 2.4 * power, s1: 3.6 * power, life: 0.26, a: 0.75 }); this.bit(x, y, { tex: 'ring', color: a, s0: 0.25, s1: 1.5 * power, life: 0.34, a: 0.8 });
    for (let i = 0; i < n; i++) { const g = rnd(0, 6.28), v = rnd(180, 760) * power; this.bit(x, y, { tex: 'streak', color: i % 2 ? a : b, vx: Math.cos(g) * v, vy: Math.sin(g) * v, drag: 4, g: 500, life: rnd(0.25, 0.6), s0: rnd(0.4, 0.95), s1: 0.1, face: true }); }
    if (el === 'fire') for (let i = 0; i < 14; i++) this.bit(x + rnd(-30, 30), y + rnd(-20, 20), { tex: 'smoke', color: i % 3 ? 0xff7a2e : 0xffd070, vx: rnd(-120, 120), vy: rnd(-240, -40), drag: 2, life: rnd(0.4, 0.95), s0: rnd(0.4, 0.8), s1: rnd(1.1, 2), spin: rnd(-2, 2), a: 0.8 });
    if (el === 'frost') for (let i = 0; i < 16; i++) { const g = rnd(0, 6.28); this.bit(x, y, { tex: 'shard', color: i % 2 ? 0xcff4ff : 0x74d2ff, vx: Math.cos(g) * rnd(120, 560), vy: Math.sin(g) * rnd(120, 520) - 120, g: 1100, drag: 1.2, life: rnd(0.5, 0.95), s0: rnd(0.3, 0.85), s1: 0.15, spin: rnd(-9, 9), rot: g }); }
    if (el === 'poison') for (let i = 0; i < 16; i++) this.bit(x + rnd(-50, 50), y + rnd(-60, 60), { color: i % 2 ? 0xb8f060 : 0x5fb52e, vy: rnd(-140, -30), life: rnd(0.5, 1.1), s0: rnd(0.12, 0.3), s1: 0.02 });
    if (el === 'shadow') for (let i = 0; i < 12; i++) this.bit(x + rnd(-40, 40), y + rnd(-60, 60), { tex: 'smoke', color: 0x7a3df0, vx: rnd(-90, 90), vy: rnd(-130, 30), life: rnd(0.5, 1), s0: 0.6, s1: 1.9, spin: rnd(-2, 2), a: 0.7 });
  }
  slash(x: number, y: number, size: number, dir: number, el: Element = 'steel', wide = false) {
    const [a, b] = COLORS[el]; const s = new Sprite(T.arc); s.anchor.set(0.86, 0.5); s.blendMode = 'add'; s.position.set(x, y); this.fx.addChild(s);
    const t = new Sprite(T.arc); t.anchor.set(0.86, 0.5); t.blendMode = 'add'; t.position.copyFrom(s.position); t.tint = b; this.fx.addChild(t); s.tint = a;
    const r0 = rnd(-0.6, 0.35); const z = size / 330;
    clock.tween(wide ? 300 : 235, (k) => { const e = ease.out(k); for (const [q, m] of [[s, 1], [t, 1.13]] as const) { q.scale.set(dir * z * m * (0.75 + 0.5 * e) * (wide ? 1.5 : 1), z * m * (0.55 + 0.6 * e)); q.rotation = dir * (r0 - 0.75 + 1.35 * e); q.alpha = (1 - k) ** 0.7; } }, ease.linear).then(() => { s.destroy(); t.destroy(); });
  }
  async bolt(from: { x: number; y: number }, to: { x: number; y: number }, el: Element) {
    const [a, b] = COLORS[el]; const len = Math.hypot(to.x - from.x, to.y - from.y); const rot = Math.atan2(to.y - from.y, to.x - from.x);
    const head = new Sprite(el === 'frost' ? T.shard : T.dot); head.anchor.set(0.5); head.blendMode = 'add'; head.tint = a; head.rotation = el === 'frost' ? rot + Math.PI / 2 : rot; head.scale.set(el === 'frost' ? 1.6 : 1.2, el === 'frost' ? 2.6 : 1.2);
    const halo = new Sprite(T.dot); halo.anchor.set(0.5); halo.blendMode = 'add'; halo.tint = b; halo.scale.set(2.6); this.fx.addChild(halo, head);
    const arc = el === 'frost' || el === 'steel' ? 0 : -Math.min(90, len * 0.12);
    await clock.tween(Math.min(330, 140 + len * 0.2), (k) => {
      const x = from.x + (to.x - from.x) * k, y = from.y + (to.y - from.y) * k + Math.sin(Math.PI * k) * arc; head.position.set(x, y); halo.position.set(x, y);
      for (let i = 0; i < 3; i++) this.bit(x + rnd(-10, 10), y + rnd(-10, 10), { tex: el === 'fire' || el === 'shadow' ? 'smoke' : 'dot', color: i ? b : a, vx: rnd(-70, 70) - Math.cos(rot) * 130, vy: rnd(-70, 50), life: rnd(0.25, 0.55), s0: el === 'fire' ? 0.75 : 0.35, s1: 0.05, a: 0.85, spin: rnd(-3, 3) });
    }, ease.in);
    head.destroy(); halo.destroy();
  }
  lightning(pts: { x: number; y: number }[]) {
    const g = new Graphics(); g.blendMode = 'add'; this.fx.addChild(g);
    const draw = () => {
      g.clear();
      for (let i = 0; i + 1 < pts.length; i++) for (const [w, c, al] of [[16, 0x3a62ff, 0.22], [6, 0x86a8ff, 0.65], [2.4, 0xffffff, 1]] as const) {
        const p = pts[i], q = pts[i + 1]; const n = 11; g.moveTo(p.x, p.y);
        for (let j = 1; j <= n; j++) { const k = j / n; const o = j === n ? 0 : rnd(-26, 26); g.lineTo(p.x + (q.x - p.x) * k + o * 0.4, p.y + (q.y - p.y) * k + o); if (w === 2.4 && Math.random() < 0.16) { const bx = p.x + (q.x - p.x) * k, by = p.y + (q.y - p.y) * k; g.lineTo(bx + rnd(-60, 60), by + rnd(-80, 80)); g.moveTo(bx, by + o); } }
        g.stroke({ width: w, color: c, alpha: al });
      }
    };
    let last = -1; clock.tween(330, (k) => { const f = Math.floor(k * 7); if (f !== last) { last = f; draw(); } g.alpha = 1 - k * k; }, ease.linear).then(() => g.destroy());
  }
  pillar(a: Actor, el: Element) {
    const [c, d] = COLORS[el]; const base = a.root.y;
    for (let i = 0; i < 5; i++) this.bit(a.root.x + rnd(-a.w * 0.25, a.w * 0.25), base - a.h * 0.5, { tex: 'ray', color: i % 2 ? c : d, s0: a.h / 210, s1: a.h / 170, sx: rnd(0.7, 1.6), life: rnd(0.55, 0.95), a: 0.5 });
    for (let i = 0; i < 26; i++) this.bit(a.root.x + rnd(-a.w * 0.36, a.w * 0.36), base - rnd(0, a.h * 0.4), { color: i % 3 ? d : c, vy: rnd(-330, -90), drag: 1, life: rnd(0.6, 1.25), s0: rnd(0.08, 0.26), s1: 0.02 });
    this.bit(a.root.x, base - 6, { tex: 'ring', color: d, s0: 0.3, s1: 2.2, sx: 2.6, life: 0.6, a: 0.7 });
  }
  shield(a: Actor, color: number) { const m = a.mid; this.bit(m.x, m.y, { tex: 'ring', color, s0: a.h / 330, s1: a.h / 215, life: 0.55, a: 0.95 }); this.bit(m.x, m.y, { color, s0: a.h / 80, s1: a.h / 70, life: 0.4, a: 0.35 }); }
  gather(a: Actor, color: number, n = 26) { const m = a.mid; for (let i = 0; i < n; i++) { const g = rnd(0, 6.28), r = rnd(0.5, 0.95) * a.h, l = rnd(0.4, 0.8); this.bit(m.x + Math.cos(g) * r, m.y + Math.sin(g) * r, { tex: 'streak', color, vx: (-Math.cos(g) * r) / l, vy: (-Math.sin(g) * r) / l, life: l, s0: rnd(0.4, 0.9), s1: 0.2, face: true }); } }
  dust(x: number, y: number, n = 12) { for (let i = 0; i < n; i++) this.bit(x + rnd(-60, 60), y + rnd(-8, 8), { tex: 'smoke', color: 0x9aa2bf, add: false, vx: rnd(-190, 190), vy: rnd(-70, -8), drag: 3, life: rnd(0.4, 0.9), s0: 0.4, s1: 1.4, a: 0.35, spin: rnd(-1, 1) }); }
}
export const stage = new Stage();
