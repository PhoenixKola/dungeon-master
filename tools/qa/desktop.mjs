// Launches the packaged Windows game with a throwaway profile: node tools/qa/desktop.mjs <output folder>
import { mkdtempSync } from 'node:fs';
import path from 'node:path';
import { _electron } from 'playwright-core';
const out = process.argv[2]; const errors = [];
const a = await _electron.launch({ executablePath: path.resolve('release/win-unpacked/Dungeon Master - The Moon Relic.exe'), args: ['--mute-audio'], env: { ...process.env, DMA_PROFILE: mkdtempSync(path.join(out, 'profile-')) } });
const p = await a.firstWindow(); p.on('console', (m) => ['error', 'warning'].includes(m.type()) && errors.push(m.text())); p.on('pageerror', (e) => errors.push(e.message)); p.on('requestfailed', (r) => r.failure()?.errorText !== 'net::ERR_ABORTED' && errors.push(r.url()));
await p.waitForSelector('body.ready'); await p.waitForTimeout(2600); await p.screenshot({ path: `${out}/90desk.jpg`, type: 'jpeg' });
const menu = await p.locator('.tbtn').allTextContents(); await p.locator('.tbtn', { hasText: 'New tale' }).click(); await p.locator('[data-k=mage]').click(); await p.waitForTimeout(700); await p.screenshot({ path: `${out}/91desk.jpg`, type: 'jpeg' });
await p.locator('input').fill('Ada'); await p.keyboard.press('Enter'); for (let i = 0; i < 3; i++) { await p.waitForTimeout(400); await p.keyboard.press('Enter'); } await p.waitForTimeout(3500); await p.keyboard.press('ArrowUp'); await p.waitForTimeout(3000); await p.screenshot({ path: `${out}/92desk.jpg`, type: 'jpeg' });
const saved = await p.evaluate(() => JSON.parse(localStorage['dma.save.auto']).state.location); const sandboxed = await p.evaluate(() => typeof require === 'undefined' && typeof process === 'undefined');
await p.reload(); await p.waitForSelector('body.ready'); await p.waitForTimeout(800); const again = await p.locator('.tbtn').first().textContent();
console.log(JSON.stringify({ menu, saved, again, sandboxed, errors })); const closed = a.waitForEvent('close', { timeout: 8000 }); await p.locator('.tbtn', { hasText: 'Quit' }).click(); await closed; console.log('quit works');
