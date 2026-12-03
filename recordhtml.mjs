#!/usr/bin/env node
// Record an HTML/canvas animation to video, frame-exact and free.
//
//   node recordhtml.mjs page.html out.mp4 [--seconds 6] [--fps 30] [--size 720x720]
//
// The page runs on a virtual clock: requestAnimationFrame, performance.now, Date.now, setTimeout and setInterval
// all read a time this script moves forward exactly 1/fps per frame, and each frame is captured with Chrome's own
// screenshot call (the headless Chrome that @remotion/renderer downloads). So a slow machine never drops or doubles a frame,
// and the recording shows exactly what the page draws at 0, 1/30, 2/30 ... seconds. The page itself is not edited.
import {openBrowser} from '@remotion/renderer';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {execFileSync} from 'node:child_process';

const args = process.argv.slice(2);
const opt = (k, d) => (args.includes(k) ? args[args.indexOf(k) + 1] : d);
const [src, dst] = args.filter((a, i) => !a.startsWith('--') && !(i > 0 && args[i - 1].startsWith('--')));
if (!src || !dst) { console.error('usage: node recordhtml.mjs page.html out.mp4 [--seconds 6] [--fps 30] [--size 720x720]'); process.exit(2); }
const seconds = Number(opt('--seconds', 6)), fps = Number(opt('--fps', 30));
const [W, H] = opt('--size', '720x720').split('x').map(Number);

const SHIM = `(() => {
  window.__errs = []; window.addEventListener('error', (e) => window.__errs.push(String(e.message)));
  let T = 0; const base = 1767225600000; let q = []; let timers = []; let id = 1;
  performance.now = () => T; Date.now = () => base + T;
  const D = Date; window.Date = class extends D { constructor(...a) { super(...(a.length ? a : [base + T])); } static now() { return base + T; } };
  window.requestAnimationFrame = (cb) => { q.push([id, cb]); return id++; };
  window.cancelAnimationFrame = (k) => { q = q.filter(([i]) => i !== k); };
  window.setTimeout = (cb, ms = 0, ...a) => { timers.push({id, at: T + ms, cb, a}); return id++; };
  window.setInterval = (cb, ms = 0, ...a) => { timers.push({id, at: T + ms, every: Math.max(1, ms), cb, a}); return id++; };
  window.clearTimeout = window.clearInterval = (k) => { timers = timers.filter((t) => t.id !== k); };
  window.__step = (ms) => {
    const end = T + ms;
    for (;;) { // timers due before the frame, in order
      timers.sort((x, y) => x.at - y.at); const t = timers[0];
      if (!t || t.at > end) break;
      T = t.at; if (t.every) t.at += t.every; else timers.shift();
      try { typeof t.cb === 'function' && t.cb(...t.a); } catch (e) { window.__errs.push(String(e && e.stack || e)); }
    }
    T = end; const run = q; q = [];
    for (const [, cb] of run) { try { cb(T); } catch (e) { window.__errs.push(String(e && e.stack || e)); } }
  };
})();`;

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'recordhtml-'));
const browser = await openBrowser('chrome');
try {
  const page = await browser.newPage({context: () => null, logLevel: 'error', indent: false, pageIndex: 0, onBrowserLog: null, onLog: () => {}});
  await page.setViewport({width: W, height: H, deviceScaleFactor: 1});
  // --no-shim: real time, only to check whether an error comes from the page itself or from the virtual clock
  await page.evaluateOnNewDocument(args.includes('--no-shim') ? `window.__errs = []; window.addEventListener('error', (e) => window.__errs.push(String(e.message))); window.__step = () => {};` : SHIM);
  await page.goto({url: 'file://' + path.resolve(src), timeout: 30000});
  const client = page._client();
  await page.evaluate('window.__step(0)');
  const n = Math.round(seconds * fps);
  for (let f = 0; f < n; f++) {
    const shot = await client.send('Page.captureScreenshot', {format: 'png'});
    fs.writeFileSync(path.join(tmp, `f${String(f).padStart(5, '0')}.png`), Buffer.from(shot.value.data, 'base64'));
    await page.evaluate(`window.__step(${1000 / fps})`);
  }
  const errs = await page.evaluate('window.__errs.slice(0, 5)');
  if (errs && errs.length) console.error('page errors (first 5):\n  ' + errs.join('\n  '));
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-framerate', String(fps), '-i', path.join(tmp, 'f%05d.png'), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '16', dst]);
  console.log(`${dst}: ${n} frames at ${fps} fps, ${W}x${H}, from ${src}`);
} finally {
  await browser.close({silent: true});
  fs.rmSync(tmp, {recursive: true, force: true});
}
