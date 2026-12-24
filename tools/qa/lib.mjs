import { chromium } from 'playwright-core';
export const URL_ = process.env.QA_URL ?? 'http://localhost:5317/?qa';
export async function open({ w = 1920, h = 1080, headless = true, save = null } = {}) {
  const b = await chromium.launch({ channel: 'chrome', headless, args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--mute-audio', '--autoplay-policy=no-user-gesture-required'] });
  const p = await b.newPage({ viewport: { width: w, height: h }, bypassCSP: true }); p.setDefaultTimeout(9000); const errors = [];
  p.on('pageerror', (e) => errors.push('pageerror ' + e.message)); p.on('console', (m) => { if (['error', 'warning'].includes(m.type())) errors.push(m.type() + ' ' + m.text()); }); p.on('requestfailed', (r) => r.failure()?.errorText !== 'net::ERR_ABORTED' && errors.push('request ' + r.url())); p.on('response', (r) => { if (r.status() >= 400) errors.push(r.status() + ' ' + r.url()); });
  if (save) await p.addInitScript((s) => { if (!localStorage.getItem('dma.save.auto')) localStorage.setItem('dma.save.auto', s); }, save);
  await p.goto(URL_); await p.waitForSelector('body.ready', { timeout: 20000 });
  return { b, p, errors };
}
export const idle = (p) => p.waitForFunction(() => !window.app.busy || window.app.modalUp, null, { timeout: 25000 });
/** Starts a tale without the prologue, and applies a tweak to the state first. */
export async function start(p, cls = 'warrior', tweak = '') {
  await p.evaluate(async ([c, t]) => { const { Game } = await import('/src/engine/engine.ts').catch(() => ({})); void Game; const a = window.app; a.begin('Ada', c, 'normal'); for (let i = 0; i < 40 && !a.anyKey; i++) await new Promise((r) => setTimeout(r, 25)); while (a.anyKey) a.anyKey(); await new Promise((r) => setTimeout(r, 60)); if (t) new Function('g', 'a', t)(a.game, a); }, [cls, tweak]);
  await idle(p);
}
