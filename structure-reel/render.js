#!/usr/bin/env node
/*
 * Renders index.html frame by frame to MP4.
 *
 *   node render.js                      -> out/structure-reel.mp4 (with audio if audio/soundtrack.wav exists)
 *   node render.js --stills 0.5,2.6,5.6 -> out/still_<t>.png for quick checks
 *   node render.js --scale 0.5          -> half resolution (fast draft)
 *
 * Needs: playwright (with a Chromium) and ffmpeg on PATH.
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const { chromium } = require('playwright');

const ROOT = __dirname;
const args = process.argv.slice(2);
const opt = (name, def) => { const i = args.indexOf('--' + name); return i >= 0 ? args[i + 1] : def; };
const stills = opt('stills', null);
const scale = parseFloat(opt('scale', '1'));
const outFile = opt('out', path.join(ROOT, 'out', 'structure-reel.mp4'));
fs.mkdirSync(path.join(ROOT, 'out'), { recursive: true });

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.woff2': 'font/woff2', '.wav': 'audio/wav', '.svg': 'image/svg+xml' };
const server = http.createServer((req, res) => {
  const p = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]));
  if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': MIME[path.extname(p)] || 'application/octet-stream' });
  fs.createReadStream(p).pipe(res);
});

(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const port = server.address().port;
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: scale });
  page.on('pageerror', e => console.error('PAGE ERROR', e.message));
  await page.goto(`http://127.0.0.1:${port}/index.html?render`);
  await page.evaluate(() => window.fontsReady);
  const { DUR, FPS } = await page.evaluate(() => ({ DUR: window.DUR, FPS: window.FPS }));
  const frameEl = await page.$('#frame');

  if (stills) {
    for (const t of stills.split(',').map(Number)) {
      await page.evaluate(t => window.render(t), t);
      await frameEl.screenshot({ path: path.join(ROOT, 'out', `still_${t.toFixed(2)}.png`) });
      console.log('still', t);
    }
    await browser.close(); server.close(); return;
  }

  const total = Math.round(DUR * FPS);
  const wav = path.join(ROOT, 'audio', 'soundtrack.wav');
  const hasAudio = fs.existsSync(wav);
  const ff = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'png', '-i', '-',
    ...(hasAudio ? ['-i', wav, '-c:a', 'aac', '-b:a', '192k', '-shortest'] : []),
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', outFile], { stdio: ['pipe', 'inherit', 'inherit'] });

  const t0 = Date.now();
  for (let f = 0; f < total; f++) {
    await page.evaluate(t => window.render(t), f / FPS);
    const buf = await frameEl.screenshot({ type: 'png' });
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    if (f % 30 === 0) process.stdout.write(`\rframe ${f}/${total}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
  }
  ff.stdin.end();
  await new Promise(r => ff.on('close', r));
  console.log(`\nwrote ${outFile}`);
  await browser.close(); server.close();
})().catch(e => { console.error(e); process.exit(1); });
