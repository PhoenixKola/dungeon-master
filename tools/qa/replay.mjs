// Plays whole tales through the real interface and checks the result against the engine alone.
import { open } from './lib.mjs';
const jobs = [['warrior', 'hero', 11], ['rogue', 'greed', 12], ['mage', 'power', 13], ['mage', 'cleanse', 14]].filter((_, i) => !process.argv[2] || process.argv[2].split(',').includes(String(i)));
const one = async ([cls, end, seed]) => {
  const { b, p, errors } = await open({ w: 1280, h: 720 }); const t0 = Date.now();
  const r = await p.evaluate(async ([cls, end, seed]) => {
    const { playthrough } = await import('/tests/ts/bot.ts'); const { Game } = await import('/src/engine/engine.ts');
    const make = () => Game.create('Bot', cls, 'story', seed); const g = make(); const acts = [];
    for (const m of ['move', 'take', 'search', 'rest', 'equip', 'use', 'choose', 'buy', 'sell', 'attack', 'defend', 'skill', 'transform']) { const f = g[m].bind(g); g[m] = (...a) => { acts.push([m, a]); return f(...a); }; }
    playthrough(cls, 'story', seed, end, true, 'smart', g);
    const a = window.app; const tick = () => new Promise((r) => requestAnimationFrame(r)); clock.speed = 14; let seen = 0;
    const settle = async () => { for (let i = 0; i < 3000; i++) { if (a.modalUp) { a.dismiss(); } else if (!a.busy) return; await tick(); } throw new Error(`stuck after ${seen} of ${acts.length}: ${JSON.stringify(acts[seen])}`); };
    void a.load(make().s); await tick(); await settle();
    for (const [m, args] of acts) { if (a.mode !== 'play') break; a.act(() => a.game[m](...args)); await settle(); seen++; if (m === 'choose' && a.panelOpen) a.closePanel(); }
    await new Promise((r) => setTimeout(r, 600)); const strip = (s) => { const c = structuredClone(s); c.tally.seconds = 0; return JSON.stringify(c); };
    return { same: strip(a.game.s) === strip(g.s), ending: a.game.s.ending, shown: document.querySelector('.end h1')?.textContent, acts: seen, of: acts.length, children: stage.actors.children.length };
  }, [cls, end, seed]).catch((e) => ({ error: e.message }));
  await b.close(); return { cls, end, s: Math.round((Date.now() - t0) / 1000), ...r, errors: errors.slice(0, 5) };
};
const out = await Promise.all(jobs.map(one)); out.forEach((o) => console.log(JSON.stringify(o))); process.exit(out.every((o) => o.same && !o.errors.length && o.ending === o.end) ? 0 : 1);
