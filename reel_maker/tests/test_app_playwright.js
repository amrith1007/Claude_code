// Headless end-to-end test of the web app: upload, generate, wait, check preview + download.
// Usage: node tests/test_app_playwright.js http://127.0.0.1:7860 VIDEO SONG [LOGO] [SCREENSHOT_DIR]
const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const [url, video, song, logo, shots = '.'] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 1000 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(url);
  await page.screenshot({ path: `${shots}/app_1_empty.png`, fullPage: true });
  await page.setInputFiles('input[name=video]', video);
  await page.setInputFiles('input[name=song]', song);
  if (logo) await page.setInputFiles('input[name=logo]', logo);
  const brollDisabled = await page.isDisabled('#broll');
  await page.click('#go');
  await page.waitForSelector('#prog:not(.hidden)');
  let seen = new Set();
  const t0 = Date.now();
  while (true) {
    const done = await page.isVisible('#res');
    const err = await page.isVisible('#error');
    seen.add(await page.textContent('#stage'));
    if (seen.size === 4) await page.screenshot({ path: `${shots}/app_2_progress.png`, fullPage: true });
    if (done || err) break;
    if (Date.now() - t0 > 15 * 60 * 1000) throw new Error('timeout');
    await page.waitForTimeout(2000);
  }
  if (await page.isVisible('#error')) throw new Error('job failed: ' + await page.textContent('#error'));
  // wait until the preview video has metadata
  const dur = await page.evaluate(() => new Promise(res => {
    const v = document.getElementById('vid');
    if (v.readyState >= 1) return res(v.duration);
    v.onloadedmetadata = () => res(v.duration); setTimeout(() => res(-1), 20000);
  }));
  await page.evaluate(() => { const v = document.getElementById('vid'); v.currentTime = 6; });
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${shots}/app_3_done.png`, fullPage: true });
  const href = await page.getAttribute('#dl', 'href');
  const resp = await page.request.get(url + href);
  const body = await resp.body();
  fs.writeFileSync(`${shots}/downloaded.mp4`, body);
  const nSent = await page.locator('.sent').count();
  console.log(JSON.stringify({ stages: [...seen], previewDuration: dur, download: { status: resp.status(),
    type: resp.headers()['content-type'], disposition: resp.headers()['content-disposition'], bytes: body.length },
    brollDisabled, transcriptSentences: nSent, meta: await page.textContent('#meta'), bite: await page.textContent('#bite'),
    pageErrors: errors }, null, 1));
  // rerun with a manual soundbite: click "start" on sentence 2 and "end" on sentence 3
  await page.locator('.sent').nth(3).locator('button', { hasText: 'start' }).click();
  await page.locator('.sent').nth(4).locator('button', { hasText: 'end' }).click();
  console.log('override start/end:', await page.inputValue('#start'), await page.inputValue('#end'));
  await page.click('#again');
  await page.waitForSelector('#res:not(.hidden), #error:not(.hidden)', { timeout: 15 * 60 * 1000 });
  console.log('rerun bite:', await page.textContent('#bite'), '| error:', await page.isVisible('#error'));
  await page.screenshot({ path: `${shots}/app_4_rerun.png`, fullPage: true });
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
