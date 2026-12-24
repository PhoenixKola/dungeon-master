import '@fontsource-variable/grenze-gotisch';
import '@fontsource-variable/alegreya';
import '@fontsource-variable/alegreya/wght-italic.css';
import '@fontsource/alegreya-sans/latin-400.css';
import '@fontsource/alegreya-sans/latin-500.css';
import '@fontsource/alegreya-sans/latin-700.css';
import './style.css';
import { app } from './app';
import { audio } from './audio/audio';
import { clock } from './fx/clock';
import { stage } from './fx/stage';
import { initInput, pollPad } from './input';
import { onSettings, settings } from './settings';
import { $, h, initTips } from './ui/dom';

async function boot() {
  try { await stage.init($('#stage')); } catch (e) {
    console.error(e); $('#screen').replaceChildren(h('div', { class: 'end' }, h('h1', null, 'The moon will not rise'), h('p', null, 'This game needs WebGL 2. Turn on hardware acceleration in your browser or update your graphics driver, then try again.'))); return;
  }
  onSettings(() => { clock.speed = settings.speed; stage.options.reduced = settings.reduced; stage.options.shake = settings.shake; const r = document.documentElement; r.style.setProperty('--text', String(settings.text)); r.classList.toggle('calm', settings.reduced); r.classList.toggle('contrast', settings.contrast); });
  await Promise.all([document.fonts.load('40px "Grenze Gotisch Variable"'), document.fonts.load('18px "Alegreya Variable"'), stage.load('title')]).catch(() => {});
  initTips(); initInput(); stage.onFrame = (ms) => { pollPad(); if (app.mode === 'play' && app.game) app.game.s.tally.seconds += ms / 1000; };
  window.addEventListener('resize', () => requestAnimationFrame(() => { app.combat.layout(); app.explore.layout(); }));
  audio.preload(['hover', 'click', 'open', 'close', 'slash1', 'slash2', 'slash3', 'hit1', 'hit2', 'hit3', 'crit', 'block', 'miss', 'step', 'encounter']);
  app.title(); document.body.classList.add('ready');
}
void boot();
if (import.meta.env.DEV || new URLSearchParams(location.search).has('qa')) Object.assign(window, { app, stage, clock });
