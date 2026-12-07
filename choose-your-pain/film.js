// CHOOSE YOUR PAIN — two balls, two tracks. 1080×1920, deterministic render(t).
export const DUR = 12.0;
const W = 1080, H = 1920;
const R = 24;                                    // ball radius
const GOLD = '#E8B93A', GOLD_T = '#D9AE3F', LINE = '#CFCFCF';
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const seg = (t, a, b) => clamp((t - a) / (b - a));
const eio = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const ei = t => t * t;

// ---------------- tracks ----------------
const SPK_H = 62, SPK_W = 26;
// Track A (top): flat → spike bed → valley (comfort)
const A = { base: 760, x0: 70, spikes: [250, 470], valley: [540, 1000], depth: 230, x1: 1010 };
// Track B (bottom): valley (comfort) → flat → spike bed
const B = { base: 1300, x0: 70, valley: [120, 560], depth: 230, spikes: [650, 930], x1: 1010 };
const spikeXs = ([a, b]) => { const n = 8, out = []; for (let i = 0; i < n; i++) out.push(a + (b - a) * (i + .5) / n); return out; };
const SA = spikeXs(A.spikes), SB = spikeXs(B.spikes);
function trackY(T, x) {                          // height of the line at x
  const [v0, v1] = T.valley;
  if (x > v0 && x < v1) { const u = (x - v0) / (v1 - v0); return T.base + T.depth * (1 - Math.cos(2 * Math.PI * u)) / 2; }
  return T.base;
}
function onTrack(T, x) {                         // ball centre resting on the line at x (offset along the normal)
  const e = 1, y = trackY(T, x), dy = (trackY(T, x + e) - trackY(T, x - e)) / (2 * e);
  const n = Math.hypot(1, dy); return [x + dy / n * R, y - R / n];
}

// ---------------- ball A: pain first ----------------
function ballA(t) {
  let x, y, blood = 0;
  const top = A.base - SPK_H - R + 6;          // riding on the spike tips
  if (t < 1.2) { x = 130; y = A.base - R; }
  else if (t < 1.9) { x = lerp(130, A.spikes[0] - 10, ei(seg(t, 1.2, 1.9))); y = lerp(A.base - R, top, eio(seg(t, 1.6, 1.9))); }
  else if (t < 5.2) {
    const u = seg(t, 1.9, 5.2); x = lerp(A.spikes[0] - 10, A.spikes[1] + 5, u + 0.012 * Math.sin(u * 40));
    const sp = (A.spikes[1] - A.spikes[0]) / 8; y = top - Math.abs(Math.sin(Math.PI * (x - A.spikes[0]) / sp)) * 9;
    blood = u;
  } else if (t < 5.55) { const u = seg(t, 5.2, 5.55); x = lerp(A.spikes[1] + 5, A.valley[0], u); y = lerp(top, A.base - R, ei(u)); blood = 1; }
  else {
    const tau = t - 5.55, c = (A.valley[0] + A.valley[1]) / 2, amp = c - A.valley[0];
    x = c - amp * Math.exp(-0.42 * tau) * Math.cos(2.55 * tau); [x, y] = onTrack(A, x); blood = 1;
  }
  const heal = seg(t, 6.5, 10.0);
  return { x, y, grey: 0, blood: blood * (1 - heal), glow: seg(t, 8.0, 10.0) };
}

// ---------------- ball B: comfort first ----------------
function ballB(t) {
  const c = (B.valley[0] + B.valley[1]) / 2, amp = c - B.valley[0];
  let x, y, sink = 0;
  if (t < 1.2) { x = B.valley[0] - 20; y = B.base - R; }
  else if (t < 1.35) { x = lerp(B.valley[0] - 20, B.valley[0], seg(t, 1.2, 1.35)); [x, y] = onTrack(B, x); }
  else {
    const tau = t - 1.35, w = 2.6, tExit = 3 * Math.PI / w;         // 1.5 swings, arriving at the right lip
    if (tau < tExit) { x = c - amp * Math.cos(w * tau); [x, y] = onTrack(B, x); }
    else {
      const t2 = tau - tExit, stop = 1.5;                              // drifts on, slowly, then into the spikes
      x = lerp(B.valley[1], SB[2], ei(clamp(t2 / stop))); y = B.base - R;
      const k = seg(t2, stop - 0.45, stop);
      y = lerp(B.base - R, B.base - SPK_H - R + 6, eio(k));             // lifted onto the spikes
      sink = seg(t2, stop, stop + 0.35);
      y += eio(sink) * 22;                                              // impaled
    }
  }
  const tHit = 1.35 + 3 * Math.PI / 2.6 + 1.5;
  return { x, y, grey: seg(t, tHit + 0.2, tHit + 2.4), blood: seg(t, tHit, tHit + 0.6), glow: 0, tHit };
}
export const T_HIT_B = ballB(0).tHit;

// ---------------- drawing ----------------
function drawTrack(g, T, spikeX, bloodAt) {
  g.strokeStyle = LINE; g.lineWidth = 4; g.lineCap = 'round'; g.beginPath();
  for (let x = T.x0; x <= T.x1; x += 4) { const y = trackY(T, x); x === T.x0 ? g.moveTo(x, y) : g.lineTo(x, y); }
  g.stroke();
  for (const sx of spikeX) {
    const b = bloodAt(sx);
    const gr = g.createLinearGradient(sx, T.base, sx, T.base - SPK_H);
    gr.addColorStop(0, '#6d6d6d'); gr.addColorStop(.55, '#e6e6e6'); gr.addColorStop(1, '#ffffff');
    g.fillStyle = gr; g.beginPath(); g.moveTo(sx - SPK_W / 2, T.base); g.lineTo(sx, T.base - SPK_H); g.lineTo(sx + SPK_W / 2, T.base); g.closePath(); g.fill();
    if (b > 0) {                                  // blood running down from the tip
      const L = SPK_H * (0.18 + 0.32 * b);
      g.fillStyle = '#B3121B'; g.beginPath();
      g.moveTo(sx, T.base - SPK_H); g.lineTo(sx + SPK_W / 2 * L / SPK_H, T.base - SPK_H + L); g.lineTo(sx - SPK_W / 2 * L / SPK_H, T.base - SPK_H + L); g.closePath(); g.fill();
    }
  }
}
function drawBall(g, s, t) {
  if (s.glow > 0) {
    const h = g.createRadialGradient(s.x, s.y, R, s.x, s.y, R * 4);
    h.addColorStop(0, `rgba(255,205,80,${0.35 * s.glow})`); h.addColorStop(1, 'rgba(255,205,80,0)');
    g.fillStyle = h; g.beginPath(); g.arc(s.x, s.y, R * 4, 0, Math.PI * 2); g.fill();
  }
  const mixc = (a, b) => a.map((v, i) => Math.round(lerp(v, b[i], s.grey)));
  const c0 = mixc([255, 236, 140], [190, 190, 190]), c1 = mixc([230, 176, 30], [120, 120, 120]), c2 = mixc([150, 100, 10], [60, 60, 60]);
  const gr = g.createRadialGradient(s.x - R * .35, s.y - R * .4, R * .1, s.x, s.y, R);
  gr.addColorStop(0, `rgb(${c0})`); gr.addColorStop(.6, `rgb(${c1})`); gr.addColorStop(1, `rgb(${c2})`);
  g.fillStyle = gr; g.beginPath(); g.arc(s.x, s.y, R, 0, Math.PI * 2); g.fill();
  if (s.blood > 0.02) {                          // scratches, rotating with the ball
    const rot = s.x / R;
    g.save(); g.beginPath(); g.arc(s.x, s.y, R, 0, Math.PI * 2); g.clip();
    g.fillStyle = `rgba(170,15,25,${0.85 * clamp(s.blood * 1.5)})`;
    for (let i = 0; i < 4; i++) {
      const a = rot + i * 1.9, rr = R * (0.45 + 0.12 * i);
      g.beginPath(); g.ellipse(s.x + Math.cos(a) * rr, s.y + Math.sin(a) * rr, 7 - i, 3.5, a, 0, Math.PI * 2); g.fill();
    }
    g.restore();
  }
}
function label(g, text, x, y, align = 'left') {
  g.font = '500 30px Archivo'; g.fillStyle = GOLD_T; g.textAlign = align; g.fillText(text, x, y); g.textAlign = 'left';
}

const TEXTS = [];
export function render(g, t) {
  TEXTS.length = 0;
  g.setTransform(1, 0, 0, 1, 0, 0);
  const bg = g.createLinearGradient(0, 0, 0, H);
  bg.addColorStop(0, '#050505'); bg.addColorStop(.45, '#1f1f1f'); bg.addColorStop(1, '#060606');
  g.fillStyle = bg; g.fillRect(0, 0, W, H);

  // header
  const hIn = eio(seg(t, 0.2, 0.9));
  g.globalAlpha = hIn; g.font = '800 64px Archivo'; g.fillStyle = '#F4F1EA'; g.textAlign = 'center';
  g.fillText('Pain now,', W / 2, 330 - (1 - hIn) * 20); g.fillText('or pain later?', W / 2, 410 - (1 - hIn) * 20);
  g.textAlign = 'left'; g.globalAlpha = 1;
  TEXTS.push({ id: 'h', text: 'Pain now, or pain later?', x0: 200, y0: 270, x1: 880, y1: 430 });

  const a = ballA(t), b = ballB(t);
  const lIn = seg(t, 0.4, 1.0);
  g.globalAlpha = lIn;
  drawTrack(g, A, SA, sx => (a.x > sx - 4 || t > 5.2) ? clamp((a.x - sx) / 40 + 0.3) : 0);
  drawTrack(g, B, SB, sx => Math.abs(sx - SB[2]) < 40 ? b.blood : 0);
  label(g, '5 years of pain', A.spikes[0] - 20, A.base + 50);
  label(g, 'for 50 years of comfort', A.valley[1] - 20, A.base - 30, 'right');
  label(g, '5 years of comfort', (B.valley[0] + B.valley[1]) / 2, B.base + B.depth + 60, 'center');
  label(g, 'for 50 years of pain', B.spikes[1] + 20, B.base + 50, 'right');
  g.globalAlpha = 1;

  drawBall(g, a, t); drawBall(g, b, t);

  // ending
  const eIn = eio(seg(t, 9.2, 9.9)), sIn = eio(seg(t, 9.7, 10.4));
  if (eIn > 0) {
    g.textAlign = 'center';
    g.globalAlpha = eIn; g.font = '800 72px Archivo'; g.fillStyle = '#F4F1EA'; g.fillText('Choose your pain.', W / 2, 1740 - (1 - eIn) * 20);
    g.globalAlpha = sIn; g.font = '500 34px Archivo'; g.fillStyle = GOLD; g.fillText('Discipline now. Freedom later.', W / 2, 1812 - (1 - sIn) * 14);
    g.globalAlpha = 1; g.textAlign = 'left';
  }
}
export const texts = () => TEXTS.slice();

// per-frame samples for the sound: positions of both balls
export function buildEvents() {
  const ev = [];
  for (let f = 0; f <= DUR * 30; f++) { const t = f / 30, a = ballA(t), b = ballB(t); ev.push({ t, type: 'pos', ax: a.x, ay: a.y, bx: b.x, by: b.y }); }
  const top = A.base - SPK_H - R + 6;
  // a tick each time ball A rolls over a spike tip
  let prev = null;
  for (let f = 0; f <= DUR * 30 * 4; f++) { const t = f / 120, x = ballA(t).x;
    for (const sx of SA) if (prev !== null && prev < sx && x >= sx && t < 5.3) ev.push({ t, type: 'spike' });
    prev = x; }
  ev.push({ t: T_HIT_B, type: 'impale' });
  ev.push({ t: 9.2, type: 'end' });
  return ev.sort((p, q) => p.t - q.t);
}
