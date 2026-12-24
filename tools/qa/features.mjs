// Exercises saves, settings, gamepad, endings and shops through the real interface.
// node tools/qa/features.mjs <output folder> <saves|comfort|pad|shop>
import { readFileSync, writeFileSync } from 'node:fs';
import { idle, open, start } from './lib.mjs';

const [out, part] = process.argv.slice(2);
const { b, p, errors } = await open({ w: 1600, h: 900 });
const shot = (n) => p.screenshot({ path: `${out}/${n}.jpg`, type: 'jpeg', quality: 78 });
const wait = (n) => p.waitForTimeout(n);
const results = [];
const check = (name, ok, got = '') => results.push(`${ok ? 'ok  ' : 'FAIL'} ${name}${ok ? '' : ` ${JSON.stringify(got)}`}`);
const btn = (t) => p.locator('button:visible', { hasText: t }).first().click();
const go = (room) => p.evaluate((r) => { app.explore.hush(false); app.game.s.location = r; app.game.s.visited.push(r); void app.play([{ t: 'room', id: r, first: false }]); }, room);

if (part === 'saves') {
  await start(p, 'rogue', `g.p.gold=77;g.p.level=3`);
  await p.keyboard.press('Escape'); await btn('Save tale'); await p.locator('.tale').first().click(); await wait(200); await shot('50save');
  check('slot 1 written', await p.evaluate(() => app.saves.read('1')?.state.player.gold === 77));
  const [dl] = await Promise.all([p.waitForEvent('download'), btn('Export to a file')]); const file = `${out}/export.json`; await dl.saveAs(file);
  check('export holds the hero', JSON.parse(readFileSync(file, 'utf8')).state.player.gold === 77);
  await p.keyboard.press('Escape'); await p.evaluate(() => { app.game.p.gold = 5; app.refresh(); });
  await btn('Load tale'); await wait(200); await shot('51load'); await p.locator('.tale', { hasNotText: 'Autosave' }).first().click(); await idle(p);
  check('slot 1 restored', await p.evaluate(() => app.game.p.gold === 77));
  writeFileSync(`${out}/bad.json`, '{"v":3,"player":{"name":"x"}}'); const before = await p.evaluate(() => app.game.p.name);
  await p.keyboard.press('Escape'); await btn('Load tale'); await p.setInputFiles('input[type=file]', `${out}/bad.json`); await wait(300);
  check('bad file refused, game untouched', (await p.locator('.toast.bad').count()) > 0 && (await p.evaluate(() => app.game.p.name)) === before);
  await p.evaluate(() => { app.game.p.gold = 1; }); await p.setInputFiles('input[type=file]', file); await wait(900); await idle(p);
  check('import restored', await p.evaluate(() => app.game.p.gold === 77));
  await p.reload(); await p.waitForSelector('body.ready'); await wait(1800); await shot('52title'); await btn('Continue'); await wait(900); await idle(p);
  check('continue after a reload', await p.evaluate(() => app.game.p.gold === 77 && app.mode === 'play'));
  for (const id of ['hero', 'greed', 'power', 'cleanse']) {
    await p.evaluate((e) => { app.game.s.ending = null; app.mode = 'play'; void app.play([{ t: 'ending', id: e }]); }, id); await wait(2900); await shot(`53end_${id}`);
    check(`ending ${id} shown`, await p.locator('.end h1').isVisible());
  }
  await btn('Return to the title'); await wait(400); check('back at the title', await p.evaluate(() => app.mode === 'title'));
} else if (part === 'comfort') {
  await start(p, 'warrior', `g.p.level=5;g.p.inventory=['steel_blade','potion','fire_bomb']`);
  await p.keyboard.press('Escape'); await btn('Settings'); await wait(300); await shot('60settings');
  await p.locator('input[type=range]').first().fill('30'); check('volume kept', await p.evaluate(() => JSON.parse(localStorage['dma.settings']).master === 0.3));
  await btn('Largest'); await p.locator('.opt', { hasText: 'Reduced motion' }).getByRole('radio', { name: 'On' }).click(); await p.locator('.opt', { hasText: 'High contrast' }).getByRole('radio', { name: 'On' }).click(); await wait(200); await shot('61large');
  check('classes applied', await p.evaluate(() => document.documentElement.matches('.calm.contrast')));
  await p.keyboard.press('Escape'); await p.keyboard.press('Escape'); await wait(300); await shot('62calm');
  for (const [k, n] of [['b', 'bag'], ['c', 'hero'], ['j', 'journal'], ['m', 'map']]) {
    await p.keyboard.press(k); await wait(300); await shot(`63${n}`);
    const over = await p.evaluate(() => { const s = document.querySelector('.sheet').getBoundingClientRect(); return [...document.querySelectorAll('.sheet button,.sheet .mini li')].filter((e) => { let q = e.parentElement; while (q && !q.matches('.sheet')) { if (['auto', 'scroll'].includes(getComputedStyle(q).overflowY)) return false; q = q.parentElement; } const r = e.getBoundingClientRect(); return r.bottom > s.bottom + 1 || r.right > s.right + 1; }).map((e) => e.textContent.slice(0, 30)); });
    check(`${n} stays inside its frame`, !over.length, over); await p.keyboard.press('Escape'); await wait(120);
  }
  await p.evaluate(() => { app.game.s.location = 'dark_tunnel'; void app.play(app.game.move('east')); }); await wait(2400); await idle(p); await shot('64fight');
  await p.keyboard.press('1'); await wait(500); await shot('65hit'); await idle(p);
  check('fight works with reduced motion', await p.evaluate(() => app.game.s.round > 0 || !app.combat.active));
} else if (part === 'pad') {
  await p.evaluate(() => { const g = { mapping: 'standard', axes: [0, 0], buttons: Array.from({ length: 17 }, () => ({ pressed: false })) }; window.pad = g; navigator.getGamepads = () => [g]; });
  const press = async (i) => { await p.evaluate((n) => { window.pad.buttons[n].pressed = true; }, i); await wait(60); await p.evaluate((n) => { window.pad.buttons[n].pressed = false; }, i); await wait(90); };
  await wait(300); await press(0); await wait(400); check('A starts a new tale', await p.evaluate(() => app.mode === 'create'));
  await press(15); check('d-pad moves between heroes', await p.evaluate(() => document.activeElement.dataset.k === 'rogue'), await p.evaluate(() => document.activeElement.outerHTML.slice(0, 80))); await press(0);
  for (let i = 0; i < 6 && !(await p.evaluate(() => document.activeElement.textContent === 'Begin the tale')); i++) await press(i < 4 ? 13 : 15);
  check('d-pad reaches Begin', await p.evaluate(() => document.activeElement.textContent === 'Begin the tale'), await p.evaluate(() => document.activeElement.textContent)); await shot('70pad'); await press(0); await wait(300);
  for (let i = 0; i < 4; i++) await press(0); await wait(900); await idle(p); check('A walks through the prologue', await p.evaluate(() => app.mode === 'play' && app.game.p.cls === 'rogue'));
  await press(0); await wait(300); check('A talks', await p.evaluate(() => app.explore.talking)); await press(13); await press(0); await wait(200); await press(1); await wait(200); check('B leaves the talk', await p.evaluate(() => !app.explore.talking));
  await press(2); await wait(250); check('X opens the bag', await p.locator('.sheet.bag').isVisible()); await press(1); await wait(300); check('B closes it', await p.evaluate(() => !app.panelOpen));
  await press(8); await wait(250); check('Select opens the map', await p.locator('.sheet.map').isVisible()); await press(1); await wait(200);
  await press(12); await wait(1500); await idle(p); check('d-pad travels', await p.evaluate(() => app.game.s.location !== 'village_square'), await p.evaluate(() => app.game.s.location));
  await p.evaluate(() => { app.game.p.hp = 40; app.game.s.location = 'dark_tunnel'; void app.play(app.game.move('east')); }); await wait(2200); await idle(p);
  const t0 = await p.evaluate(() => app.combat.target); await press(5); check('RB changes target', (await p.evaluate(() => app.combat.target)) !== t0); const hp = await p.evaluate(() => app.game.s.enemies.reduce((s, e) => s + e.hp, 0));
  await p.evaluate(() => document.activeElement?.blur()); await press(0); await wait(200); await idle(p); await press(0); await wait(200); await idle(p); await press(0); await wait(200); await idle(p);
  check('A attacks', (await p.evaluate(() => app.game.s.enemies.reduce((s, e) => s + e.hp, 0))) < hp); await shot('71padfight');
} else {
  await start(p, 'warrior', `g.p.gold=400;g.p.level=4;g.p.inventory=['potion','potion','iron_sword'].filter((i)=>i)`); await go('merchant_shop'); await wait(1100); await idle(p);
  await p.keyboard.press('e'); await wait(300); await p.keyboard.press('Enter'); await shot('80talk'); const n = await p.locator('.choice', { hasText: /ware|buy|trade|shop|browse/i }).first(); await n.click(); await wait(500); await shot('81buy');
  check('shop opened', await p.locator('.sheet.shop').isVisible()); const g0 = await p.evaluate(() => app.game.p.gold);
  await p.locator('.cell').first().click(); await btn('Buy for'); await wait(200); const g1 = await p.evaluate(() => app.game.p.gold); check('buying costs gold', g1 < g0, [g0, g1]);
  await p.locator('.tabs button', { hasText: 'Sell' }).click(); await p.locator('.cell').first().click(); await wait(100); await shot('82sell'); await btn('Sell for'); await wait(200); check('selling pays', (await p.evaluate(() => app.game.p.gold)) > g1);
  await p.keyboard.press('Escape'); await wait(200); check('shop closes', await p.evaluate(() => !app.panelOpen));
  await p.keyboard.press('Escape'); await p.keyboard.press('b'); await wait(300); await p.locator('.cell').first().dblclick(); await wait(300); await shot('83bag');
}
console.log([part, ...results, `console errors: ${errors.length}`, ...errors.slice(0, 6)].join('\n'));
await b.close();
if (errors.length || results.some((r) => r.startsWith('FAIL'))) process.exitCode = 1;
