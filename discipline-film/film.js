// DISCIPLINE — Swiss Motion Graphics. One orange exception (motivation) and a grid of days (discipline).
import { E, clamp, lerp, seg, snap, lin, BEAT, E8, E16 } from './ease.js';

export const DUR = 44.0;
const W = 1920, H = 1080;
const PAGE = '#F2F0EA', INK = '#141414', SIG = '#FF5A00';
const G0 = '#E7E4DC', G1 = '#DDD9D0', G2 = '#C2BDB2', G3 = '#8E897F';
const FONT = 'Archivo';
const colX = i => 96 + i * 146;                       // 12 columns, 122 px + 24 px gutter

// ---------------- the grid of days (world space = the opening spread) ----------------
const P = 165, S = 153, GX = 680, GY = 168;           // module pitch, module size, grid origin
const WEEKS = 53;                                      // 52 full weeks + day 365
const MISSED = new Set(['9,3', '15,6', '22,1', '30,4', '38,2', '46,5']);   // never two in a row
const cellWorld = (w, d) => [GX + d * P, GY + w * P];

// landing time of every day
export const CELLS = [];
for (let w = 0; w < 52; w++) for (let d = 0; d < 7; d++) {
  let T;
  if (w === 0) T = 8.0 + d * BEAT;                     // week 1: one per beat
  else if (w === 1) T = 12.0 + d * E8;                 // week 2: eighths
  else if (w < 4) T = 14.0 + ((w - 2) * 7 + d) * E16;  // weeks 3–4: sixteenths
  else T = 20.0 + (w - 4) * E16 + d / 24;              // the year: one column per sixteenth, a frame per row (diagonal wave)
  CELLS.push({ w, d, T, idx: w * 7 + d, missed: MISSED.has(`${w},${d}`) });
}
const LAST = { w: 52, d: 0, T: 34.0, idx: 364 };      // day 365: the dot lands here
const T_LAND = 34.0;

// ---------------- camera: centre c (world), scale s, rotation r, screen origin o ----------------
const YEAR_S = 0.2, YEAR_R = -Math.PI / 2;
const YEAR_C = [GX + 3 * P + S / 2, GY + 26 * P + S / 2], YEAR_O = [960, 655];
const SPREAD = { c: [960, 540], s: 1, r: 0, o: [960, 540] };
const CELL0 = [GX + S / 2, GY + S / 2];
const PUSH0 = { c: CELL0, s: 1.35, r: 0, o: [1010, 470] };
const YEAR = { c: YEAR_C, s: YEAR_S, r: YEAR_R, o: YEAR_O };
const LASTC = [GX + S / 2, GY + 52 * P + S / 2];
const END = { c: LASTC, s: 15, r: YEAR_R, o: [960, 540] };
const MONTH = [GX + 3 * P + S / 2, GY + 1.5 * P + S / 2];   // centre of the first four weeks
// each move pivots on one world anchor whose screen position travels in a straight eased line
const KEYS = [[0, SPREAD], [9.0, PUSH0, 1.0, CELL0], [12.0, SPREAD, 1.0, CELL0], [20.0, YEAR, 2.0, MONTH], [38.0, END, 2.0, LASTC]];
const mix = (a, b, p, A) => {
  const pa = toScreen(a, A[0], A[1]), pb = toScreen(b, A[0], A[1]);
  return { c: A, s: Math.exp(lerp(Math.log(a.s), Math.log(b.s), p)),  // zoom in log space
    r: lerp(a.r, b.r, p), o: [lerp(pa[0], pb[0], p), lerp(pa[1], pb[1], p)] };
};
export function cam(t) {
  let v = KEYS[0][1];
  for (let i = 1; i < KEYS.length; i++) {
    const [t1, v1, d, A] = KEYS[i];
    if (t < t1 - d) break;
    const p = snap(t, t1, d);
    v = p >= 1 ? v1 : mix(v, v1, p, A);
    if (p < 1) break;
  }
  return v;
}
// one world → screen function for everything that follows the grid
export function toScreen(C, x, y) {
  const dx = (x - C.c[0]) * C.s, dy = (y - C.c[1]) * C.s, cs = Math.cos(C.r), sn = Math.sin(C.r);
  return [C.o[0] + dx * cs - dy * sn, C.o[1] + dx * sn + dy * cs];
}

// ---------------- the exception: motivation ----------------
// linear only, with pauses; screen space
const PATH_A = [[0.4, -60, 640], [2.3, 520, 470], [2.75, 520, 470], [4.5, 1170, 690], [4.875, 1170, 690], [6.6, 1990, 360]];
const PATH_D0 = [[28.0, 1990, 250], [29.75, 1330, 380], [30.25, 1330, 380], [31.9, 760, 300], [32.25, 760, 300]];
function along(path, t) {
  if (t < path[0][0] || t > path[path.length - 1][0]) return null;
  for (let i = 1; i < path.length; i++) if (t <= path[i][0]) {
    const [a, x0, y0] = path[i - 1], [b, x1, y1] = path[i], p = b > a ? (t - a) / (b - a) : 1;
    return [lerp(x0, x1, p), lerp(y0, y1, p)];
  }
  return null;
}
const DOT_R = 20;
export function dot(t) {
  if (t >= 0.4 && t <= 6.6) return { x: along(PATH_A, t)[0], y: along(PATH_A, t)[1], r: DOT_R, sq: 0, on: false };
  if (t >= 28.0 && t < T_LAND) {
    if (t <= 32.25) { const [x, y] = along(PATH_D0, t); return { x, y, r: DOT_R, sq: 0, on: false }; }
    // the approach: linear across, then the only eased move it ever makes — it snaps on grid on the downbeat
    const C = cam(t), [tx, ty] = toScreen(C, LASTC[0], LASTC[1]);
    const pl = lin(t, 32.25, 33.5), ps = snap(t, T_LAND, E8 * 2);
    const mx = lerp(760, tx, pl), my = lerp(300, ty - 250, pl);   // above the strip, then down the empty 53rd column
    const x = lerp(mx, tx, ps), y = lerp(my, ty, ps);
    return { x, y, r: lerp(DOT_R, S * C.s / 2, ps), sq: ps, on: false };
  }
  return null;
}

// ---------------- voice / subtitles ----------------
let LINES = [], DURS = {}, WORDS = {};
export function setLines(l, d, w) { LINES = l; DURS = d; WORDS = w; }
export function subs() {
  return LINES.filter(L => L.id !== 'L7').map((L, i, a) => {
    const end = L.t + Math.max(1.8, DURS[L.id] + 0.6);
    const next = a[i + 1] ? a[i + 1].t - 0.05 : 1e9;
    const t1 = Math.min(Math.max(end, Math.min(L.t + DURS[L.id] + 1.2, next)), next);
    if (t1 - L.t < Math.max(1.8, DURS[L.id] + 0.6) - 1e-6) throw new Error('subtitle too short: ' + L.id);
    return { id: L.id, t0: L.t, t1, text: L.text };
  });
}

// ---------------- drawing helpers ----------------
function font(g, w, px) { g.font = `${w} ${px}px ${FONT}`; g.letterSpacing = px >= 90 ? `${-0.02 * px}px` : '0px'; }
function wrap(g, text, maxW) {
  const out = []; let cur = '';
  for (const w of text.split(' ')) { const tryS = cur ? cur + ' ' + w : w; if (g.measureText(tryS).width > maxW && cur) { out.push(cur); cur = w; } else cur = tryS; }
  if (cur) out.push(cur); return out;
}
// clip-reveal: rises from below the baseline over 1/16, leaves upward over 1/8
function riseText(g, text, x, y, px, t, t0, t1, color = INK) {
  if (t < t0 - E16 || t > t1) return;
  const pin = snap(t, t0, E16), pout = snap(t, t1, E8);
  g.save(); g.beginPath(); g.rect(x - 8, y - px * 1.05, 4000, px * 1.32); g.clip();
  g.fillStyle = color; g.fillText(text, x, y + (1 - pin) * px * 1.25 - pout * px * 1.3); g.restore();
}
function hline(g, x0, y, x1, color = INK, w = 1) { g.fillStyle = color; g.fillRect(x0, y, x1 - x0, w); }

// ---------------- the film ----------------
const TEXTS = [];
function T(id, text, box, pass = false) { TEXTS.push({ id, text, x0: box[0], y0: box[1], x1: box[2], y1: box[3], ...(pass ? { pass } : {}) }); }

export function renderFilm(g, t, opt = {}) {
  TEXTS.length = 0;
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.fillStyle = PAGE; g.fillRect(0, 0, W, H);
  const C = cam(t);

  // 1. the frame grid: 12 column lines drawn top to bottom on sixteenths, then left as a faint page grid
  for (let i = 0; i <= 12; i++) {
    const x = i < 12 ? colX(i) : W - 96, t0 = 0.25 + i * E16, p = lin(t, t0, t0 + 1.0);
    const fade = t > 36 ? 1 - seg(t, 36, 37.5) : 1;   // the push carries us off the page
    if (p <= 0 || fade <= 0) continue;
    g.globalAlpha = fade; g.fillStyle = G0; g.fillRect(Math.round(x) - (i === 12 ? 0 : 0), 0, 1, H * p); g.globalAlpha = 1;
  }

  // 2. the grid of days, in world space
  g.save();
  g.translate(C.o[0], C.o[1]); g.rotate(C.r); g.scale(C.s, C.s); g.translate(-C.c[0], -C.c[1]);
  const vis = (x, y, m) => { const [sx, sy] = toScreen(C, x + m / 2, y + m / 2), rr = m * C.s; return sx > -rr && sx < W + rr && sy > -rr && sy < H + rr; };
  // empty slots: weeks 1–4 wipe in row by row as the dot leaves; the rest of the year arrives with the pull-out
  for (let w = 0; w < WEEKS; w++) for (let d = 0; d < 7; d++) {
    if (w === 52 && d > 0) continue;
    const ts = w < 4 ? 6.9 + w * E8 + d / 24 : (w < 52 ? 18.4 + (w - 4) * 0.025 : 19.75);
    const p = snap(t, ts, E16); if (p <= 0) continue;
    const [x, y] = cellWorld(w, d); if (!vis(x, y, S)) continue;
    g.fillStyle = G1; g.fillRect(x, y, S, S * p);
  }
  // filled days
  for (const c of CELLS) {
    const p = snap(t, c.T, c.idx === 0 ? E8 : E16); if (p <= 0) continue;
    const [x, y] = cellWorld(c.w, c.d); if (!vis(x, y, S)) continue;
    g.fillStyle = c.missed ? G2 : INK; g.fillRect(x - 0.5, y - 0.5, S + 1, (S + 1) * p);
  }
  // day 365: outlined during the gap, then held by the exception
  if (t >= 26.5 && t < T_LAND) {
    const [x, y] = cellWorld(52, 0), p = lin(t, 26.5, 27.0), lw = 2 / C.s;
    g.fillStyle = INK; const L = (S + lw) * 4 * p, side = S + lw;
    g.fillRect(x - lw, y - lw, Math.min(L, side) + lw, lw);
    if (L > side) g.fillRect(x + S, y - lw, lw, Math.min(L - side, side) + lw);
    if (L > 2 * side) g.fillRect(x + S - Math.min(L - 2 * side, side), y + S, Math.min(L - 2 * side, side) + lw, lw);
    if (L > 3 * side) g.fillRect(x - lw, y + S - Math.min(L - 3 * side, side), lw, Math.min(L - 3 * side, side) + lw);
  }
  if (t >= T_LAND) { const [x, y] = cellWorld(52, 0); g.fillStyle = SIG; g.fillRect(x - 0.5, y - 0.5, S + 1, S + 1); }
  g.restore();

  // 3. the exception
  const D = dot(t);
  if (D) {
    g.fillStyle = SIG; g.beginPath();
    const r = D.r, k = D.sq;                               // k: circle → square
    if (k <= 0) g.arc(D.x, D.y, r, 0, Math.PI * 2); else g.roundRect(D.x - r, D.y - r, 2 * r, 2 * r, r * (1 - k));
    g.fill();
    // coordinate readout: off grid
    if (k < 0.5 && D.y < 470) {
      font(g, 500, 17); g.fillStyle = G3;
      const s = `x ${D.x.toFixed(1)}   y ${D.y.toFixed(1)}`, left = D.x > 1500, tx = left ? D.x - r - 16 - 230 : D.x + r + 16, ty = D.y - 4;
      g.fillText('motivation', tx, ty - 22); g.fillText(s, tx, ty); g.fillStyle = INK; g.fillText('· off grid', tx + g.measureText(s + '  ').width, ty);
      T('readout', 'motivation ' + s + ' off grid', [tx, ty - 40, tx + 360, ty + 6], true);
    }
  }
  // after landing: on grid
  if (t >= T_LAND && t < 36.0) {
    const [sx, sy] = toScreen(C, LASTC[0], LASTC[1]);
    font(g, 500, 17); const s2 = 'on grid', w2 = g.measureText(s2).width, tx = sx + 15.3 - w2;
    riseText(g, s2, tx, sy + 48, 17, t, T_LAND, 36.0, INK);
    T('landed', s2, [tx, sy + 30, tx + w2, sy + 54]);
  }
  if (t >= 27.0 && t < T_LAND) {
    const [sx, sy] = toScreen(C, LASTC[0], LASTC[1]); font(g, 500, 17);
    const w = g.measureText('day 365 ·  empty').width;
    riseText(g, 'day 365 ·  empty', sx + 15.3 - w, sy + 48, 17, t, 27.0, T_LAND - E16, G3);
    T('n365', 'day 365 · empty', [sx + 15 - w, sy + 30, sx + 16, sy + 54]);
  }

  // 4. the programme (left page): counter, notes
  if (t >= 7.75 && t < 36.25) {
    let n = 0; for (const c of CELLS) if (t >= c.T) n = c.idx + 1; if (t >= T_LAND) n = 365;
    const on = snap(t, 8.0, E8), off = snap(t, 36.0, E8);
    font(g, 500, 19);
    g.save(); g.beginPath(); g.rect(colX(0) - 10, 64, 760, 40); g.clip();
    g.fillStyle = G3; g.fillText('day', colX(0), 92 + (1 - on) * 30 - off * 30); g.restore();
    hline(g, colX(0), 62, colX(0) + 560 * lin(t, 7.75, 8.0) * (1 - off), INK);
    if (t >= 8.0 - E8) {
      font(g, 800, 330); const txt = String(n);
      const m = g.measureText(txt), bear = m.actualBoundingBoxLeft;       // optical flush-left
      g.save(); g.beginPath(); g.rect(colX(0) - 20, 110, 900, 380); g.clip();
      g.fillStyle = INK; g.fillText(txt, colX(0) + bear, 450 + (1 - on) * 360 - off * 380); g.restore();
      T('counter', txt, [colX(0), 120, colX(0) + 760, 460], true);
    }
    // technical notes, top right
    font(g, 500, 17);
    const notes = t < 18.4 ? ['7 days × 4 weeks', 'module 153 px'] : ['7 days × 52 weeks + 1', 'module 33 px'];
    const nx = colX(9);
    hline(g, nx, 62, nx + (W - 96 - nx) * lin(t, 7.75, 8.0) * (1 - off), INK);
    notes.forEach((s, i) => { const t0 = t < 18.4 ? 8.0 : 18.5; riseText(g, s, nx, 92 + i * 24, 17, t, t0 + i * E16, t < 18.4 ? 18.25 : 36.0, G3); T('note' + i + (t < 18.4 ? 'a' : 'b'), s, [nx, 72 + i * 24, nx + 300, 98 + i * 24], true); });
    const bar = Math.floor(t / 2) + 1; const bs = `bar ${String(bar).padStart(2, '0')} / 22`;
    g.fillStyle = G3; g.fillText(bs, colX(11), 92); T('bar', bs, [colX(11), 72, W - 96, 98], true);
    const missed = CELLS.filter(c => c.missed && t >= c.T).length;
    if (t >= 20.0) {
      const s = `missed  ${missed}    missed twice  0`;
      riseText(g, s, nx, 92 + 48, 17, t, 20.0, 36.0, G3); T('missed', s, [nx, 120, nx + 300, 146], true);
    }
  }

  // 5. subtitles: part of the layout, bottom of the left page, words clip-revealed on their spoken times
  if (!opt.nosub) for (const sb of subs()) {
    if (t < sb.t0 - E16 || t > sb.t1 + E8) continue;
    const ws = WORDS[sb.id]; font(g, 700, 44);
    const lines = wrap(g, sb.text, 5 * 146 - 24);
    const y0 = 1000 - (lines.length - 1) * 54;
    // grey lead-in: a rule and the line number
    font(g, 500, 17); g.fillStyle = G3;
    const k = LINES.findIndex(L => L.id === sb.id) + 1;
    hline(g, colX(0), y0 - 70, colX(0) + 122 * (1 - snap(t, sb.t1, E8)) * snap(t, sb.t0, E8), INK);
    riseText(g, `voice  0${k}`, colX(0), y0 - 46, 17, t, sb.t0, sb.t1, G3);
    font(g, 700, 44);
    let wi = 0;
    lines.forEach((ln, li) => {
      let x = colX(0);
      for (const w of ln.split(' ')) {
        const tw = sb.t0 + (ws[wi] ?? 0); wi++;
        riseText(g, w, x, y0 + li * 54, 44, t, Math.max(sb.t0, tw), sb.t1, INK);
        x += g.measureText(w + ' ').width;
      }
    });
    T('sub_' + sb.id, sb.text, [colX(0), y0 - 50, colX(0) + 710, y0 + (lines.length - 1) * 54 + 12], true);
  }

  // 6. end card: black overprinted on the orange module
  if (t >= 37.5) {
    font(g, 800, 250);
    const m = g.measureText('discipline.'); const bear = m.actualBoundingBoxLeft;
    riseText(g, 'discipline.', colX(0) + bear, 600, 250, t, 38.0, 99, INK);
    T('title', 'discipline.', [colX(0), 400, colX(0) + m.width, 640]);
    font(g, 500, 21);
    const rows = ['365 / 365 days', 'missed 6  ·  missed twice 0', 'motivation follows the work'];
    rows.forEach((s, i) => {
      const x = colX(i * 3);
      hline(g, x, 820, x + 390 * lin(t, 38.5 + i * E8, 38.75 + i * E8), INK);
      riseText(g, s, x, 852, 21, t, 38.75 + i * E8, 99, INK);
      if (t >= 38.75 + i * E8) T('end' + i, s, [x, 830, x + 400, 858]);
    });
  }
}
export const texts = () => TEXTS.slice();

// ---------------- events for the mixer ----------------
export function buildEvents() {
  const ev = [];
  for (let i = 0; i <= 12; i++) ev.push({ t: 0.25 + i * E16, type: 'rule', g: 0.6 });
  for (let w = 0; w < 4; w++) ev.push({ t: 6.9 + w * E8, type: 'slide', g: 0.5 });
  for (const c of CELLS) {
    if (c.idx === 0) ev.push({ t: c.T, type: 'clackBig' });
    else if (c.w < 4) ev.push({ t: c.T, type: 'snap', g: c.w < 2 ? 1 : 0.7, d: c.d });
    else if (c.d === 0) ev.push({ t: c.T, type: 'snap', g: 0.45, d: c.w % 7 });
  }
  for (let t = 8.5; t < 16; t += BEAT) if (CELLS.some(c => c.w < 1 && Math.abs(c.T - t) < 1e-6)) ev.push({ t, type: 'thunk', g: 0.6 });
  ev.push({ t: 18.0, type: 'slide', g: 1.2, d: 0.6 });
  ev.push({ t: 26.5, type: 'rule', g: 1.0 });
  ev.push({ t: T_LAND, type: 'thump' });
  ev.push({ t: 36.0, type: 'slide', g: 0.8 });
  ev.push({ t: 38.0, type: 'paper' });
  for (let i = 0; i < 3; i++) ev.push({ t: 38.75 + i * E8, type: 'clack', g: 0.6 });
  // the exception sings: its height, sampled every frame
  for (let f = 0; f < DUR * 24; f++) { const t = f / 24, D = dot(t); if (D) ev.push({ t, type: 'dot', x: +D.x.toFixed(1), y: +D.y.toFixed(1), sq: +D.sq.toFixed(3) }); }
  return ev.sort((a, b) => a.t - b.t);
}
