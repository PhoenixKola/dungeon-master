// Usage: node tools/art/generate.mjs [--only substr[,substr]] [--jobs 4]. Skips images that already exist.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { ART } from './manifest.mjs';

const arg = (n, d) => { const i = process.argv.indexOf(`--${n}`); return i < 0 ? d : process.argv[i + 1]; };
const codex = arg('codex', process.env.CODEX_BIN);
const only = arg('only', '').split(',').filter(Boolean);
const style = 'art-source/rooms/village_square.png';
const queue = ART.filter((a) => (!only.length || only.some((o) => a.id.includes(o))) && !fs.existsSync(`art-source/${a.id}.png`));
const total = queue.length;
let done = 0, failed = 0, fatal = '';

function run(a) {
  const out = `art-source/${a.id}.png`;
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const suffix = a.ref ? ' The attached reference image is for painting style only: match its brushwork, palette discipline and moonlight, but do not copy its subject or composition.' : '';
  const args = ['tools/codex-imagegen/imagegen.mjs', '--model', 'gpt-6.1-sol', '--timeout-sec', '420', '--out', out, '--log', `art-source/logs/${a.id.replace('/', '_')}.md`, '--prompt', a.prompt + suffix];
  if (codex) args.push('--codex', codex);
  if (a.ref) args.push('--image', typeof a.ref === 'string' ? `art-source/${a.ref}.png` : style);
  fs.mkdirSync('art-source/logs', { recursive: true });
  return new Promise((res) => {
    const t = Date.now();
    const p = spawn(process.execPath, args, { stdio: ['ignore', 'pipe', 'pipe'] });
    let o = '', e = '';
    p.stdout.on('data', (d) => (o += d)); p.stderr.on('data', (d) => (e += d));
    p.on('close', (code) => res({ code, o, e, s: ((Date.now() - t) / 1000).toFixed(0) }));
  });
}
async function worker() {
  while (queue.length && !fatal) {
    const a = queue.shift();
    let r = await run(a);
    if (r.code) r = await run(a);
    if (r.code) { failed++; if (/limit|quota|usage/i.test(r.o + r.e)) fatal = 'usage limit'; console.log(`FAIL ${a.id} code ${r.code} ${(r.o || r.e).slice(-500)}`); }
    else console.log(`ok ${++done}/${total} ${a.id} ${r.s}s`);
  }
}
await Promise.all(Array.from({ length: Number(arg('jobs', 4)) }, worker));
console.log(`finished: ${done} made, ${failed} failed ${fatal}`);
process.exit(failed ? 1 : 0);
