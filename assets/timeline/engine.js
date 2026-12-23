// Timeline film engine: every animation is paused and placed on one absolute clock, so
// render.mjs can ask for any frame. Scene i plays narration line i (vo-words.json).
export const vo = (await (await fetch('vo-words.json')).json()).lines;
export const TAIL = 3.6, TOTAL = vo.at(-1).line_end + TAIL, FPS = 30;
const norm = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}']/gu, '');
// start time of a spoken word: W(2, 'encrypted') or its n-th repeat
export const W = (line, word, n = 0) => { const h = vo[line - 1].words.filter((x) => norm(x.text) === norm(word)); if (!h[n]) throw new Error(`no word ${word} #${n} in line ${line}`); return h[n].start; };
// start time of scene i
export const S = (i) => (i <= 1 ? 0 : i > vo.length ? TOTAL : (vo[i - 2].line_end + vo[i - 1].line_start) / 2 - 0.12);
export const OUT = 'cubic-bezier(.16,1,.3,1)', IO = 'cubic-bezier(.65,0,.25,1)', BACK = 'cubic-bezier(.34,1.5,.64,1)', LIN = 'linear';
export const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const ease = (u) => 1 - Math.pow(1 - clamp(u), 3);
const film = document.getElementById('film');
// <body class="ambient"> in index.html: drifting glows, dot grid, vignette, a glow behind 3D shots
const ambient = document.body.classList.contains('ambient');
const scenes = [];
let cur;
const XF = 0.4;
export function scene(i, build) {
  const el = h(film, 'div', 'scene'), a = S(i), b = S(i + 1) + (i < vo.length ? XF : 0);
  cur = { el, a, b, anims: [], ticks: [] }; scenes.push(cur);
  if (i > 1) K(el, [[a, { opacity: 0 }], [a + XF, { opacity: 1 }, IO]]);
  if (i < vo.length) K(el, [[a, { scale: 1, filter: 'blur(0px)' }], [b - XF, { scale: 1, filter: 'blur(0px)' }], [b, { scale: 1.05, filter: 'blur(6px)' }, IO]]);
  build(el, a, S(i + 1));
}
export function h(parent, tag, cls = '', style = {}, html = '') {
  const e = document.createElement(tag); if (cls) e.className = cls;
  for (const [k, v] of Object.entries(style)) e.style[k] = typeof v === 'number' && !['opacity', 'zIndex', 'lineHeight', 'fontWeight'].includes(k) ? v + 'px' : v;
  if (html) e.innerHTML = html; parent.append(e); return e;
}
// K: absolute-time keyframes [t, props, easing used to arrive here]. One call per property set per element.
export function K(el, fr) {
  fr = fr.map((x) => [clamp(x[0], 0, TOTAL), x[1], x[2]]);
  for (let i = 1; i < fr.length; i++) if (fr[i][0] < fr[i - 1][0]) { if (fr[i - 1][0] - fr[i][0] > 0.6) throw new Error('keyframes out of order at ' + fr[i][0].toFixed(2) + ' ' + JSON.stringify(fr[i][1])); fr[i][0] = fr[i - 1][0]; }
  const kf = [{ ...fr[0][1], offset: 0 }];
  fr.forEach(([t, p], i) => kf.push({ ...p, offset: t / TOTAL, easing: fr[i + 1]?.[2] || OUT }));
  kf.push({ ...fr.at(-1)[1], offset: 1 });
  const an = el.animate(kf, { duration: TOTAL * 1000, fill: 'both' }); an.pause(); cur.anims.push(an); return el;
}
export const tick = (fn) => cur.ticks.push(fn);
export function pop(el, t, { x = 0, y = 34, s = 0.94, d = 0.6, e = OUT, out = null, od = 0.35, to = {} } = {}) {
  const on = { opacity: 1, translate: '0px 0px', scale: 1 }, off = { opacity: 0, translate: `${x}px ${y}px`, scale: s };
  const f = [[t, off], [t + d, on, e]];
  if (out) f.push([Math.max(out, t + d), on], [Math.max(out, t + d) + od, { opacity: 0, translate: '0px -14px', scale: 0.97, ...to }, IO]);
  return K(el, f);
}
const NS = 'http://www.w3.org/2000/svg';
export function lines(parent) { const s = document.createElementNS(NS, 'svg'); s.setAttribute('class', 'lines'); parent.append(s); return s; }
export function line(svg, d, t, { dur = 0.6, color = 'var(--c)', w = 3, base = true, out = null, outColor = null } = {}) {
  const mk = (c, o) => { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); p.setAttribute('fill', 'none'); p.setAttribute('stroke-width', w); p.setAttribute('stroke-linecap', 'round'); p.style.stroke = c; p.style.opacity = o; p.setAttribute('pathLength', 1); p.style.strokeDasharray = '1 1'; svg.append(p); return p; };
  const p = mk(color, 1);
  const f = [[t, { strokeDashoffset: 1.001 }], [t + dur, { strokeDashoffset: 0 }, IO]];
  if (out) f.push([out, { strokeDashoffset: 0 }], [out + 0.5, { strokeDashoffset: 1.001 }, IO]);
  K(p, f); K(p, [[t, { visibility: 'hidden' }], [t + 0.02, { visibility: 'visible' }, 'step-end'], ...(out ? [[out + 0.47, { visibility: 'visible' }], [out + 0.5, { visibility: 'hidden' }, 'step-end']] : [])]);
  return p;
}
export function packet(parent, d, t, { dur = 0.7, color = 'var(--c)', html = '', size = 18, stop = false, e = IO } = {}) {
  const p = h(parent, 'div', html ? 'abs' : 'dot', { offsetPath: `path("${d}")`, offsetRotate: '0deg', width: size, height: size, left: 0, top: 0 }, html);
  if (!html) { p.style.background = color; p.style.boxShadow = `0 0 24px 6px color-mix(in srgb, ${color} 55%, transparent)`; }
  K(p, [[t, { offsetDistance: '0%' }], [t + dur, { offsetDistance: '100%' }, e]]);
  K(p, [[t, { opacity: 0 }], [t + 0.1, { opacity: 1 }, LIN], [t + dur - (stop ? 0 : 0.08), { opacity: 1 }], [t + dur + (stop ? 0.01 : 0.12), { opacity: stop ? 1 : 0 }, LIN]]);
  return p;
}
const P = {
  key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="M10.7 12.3 20 3m-3.5 3.5 3 3M14 9l2 2"/>',
  file: '<path d="M14 2.5H6a1.5 1.5 0 0 0-1.5 1.5v16A1.5 1.5 0 0 0 6 21.5h12a1.5 1.5 0 0 0 1.5-1.5V8zM14 2.5V8h5.5M8 13h8M8 17h5"/>',
  bot: '<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 8V4M2 14v2M22 14v2M9 13v2M15 13v2"/><circle cx="12" cy="3.4" r="1"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
  users: '<circle cx="9" cy="8" r="3.6"/><path d="M2 20c0-4 3-6.2 7-6.2S16 16 16 20M16 4.6a3.6 3.6 0 0 1 0 6.8M18.5 14.4c2.200.8 3.500 2.700 3.500 5.600"/>',
  check: '<path d="M4.500 12.500 10 18 20 6.500"/>', x: '<path d="M6 6l12 12M18 6 6 18"/>',
  shield: '<path d="M12 2.500 4 5.500v6c0 5 3.400 8.600 8 10 4.600-1.400 8-5 8-10v-6z"/><path d="M8.500 12l2.500 2.500 4.500-5"/>',
  search: '<circle cx="11" cy="11" r="6.500"/><path d="m16 16 5 5"/>', mic: '<rect x="9" y="2.500" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3.500"/>',
  dice: '<rect x="3.500" y="3.500" width="17" height="17" rx="4"/><path d="M8 8h.01M16 8h.01M12 12h.01M8 16h.01M16 16h.01"/>',
  qa: '<path d="M4 4h16v12H11l-5 4.500V16H4z"/><path d="M8.500 10l2.200 2.200L15.500 7.500"/>',
};
export const ic = (n, s = 32, c = 'currentColor', w = 1.7) => `<svg class="ic" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round">${P[n]}</svg>`;
// padlock with a live shackle: returns {el, open(t), close(t)}
export function padlock(parent, x, y, s, { t0 = 0, states = [], color = 'var(--c)' } = {}) {
  const el = h(parent, 'div', 'abs', { left: x - s / 2, top: y - s / 2, width: s, height: s }, `<svg width="${s}" height="${s}" viewBox="0 0 100 100" style="overflow:visible"><g class="sh"><path d="M28 48V32a22 22 0 0 1 44 0v16" fill="none" stroke="var(--fg)" stroke-width="9" stroke-linecap="round"/></g><rect x="14" y="44" width="72" height="50" rx="12" fill="${color}"/><rect x="14" y="44" width="72" height="16" rx="10" fill="#fff" opacity=".18"/><circle cx="50" cy="66" r="7" fill="var(--bg)"/><rect x="47" y="68" width="6" height="14" rx="3" fill="var(--bg)"/></svg>`);
  const sh = el.querySelector('.sh'); sh.style.transformBox = 'view-box'; sh.style.transformOrigin = '72px 48px';
  const st = (o) => ({ transform: o ? 'translateY(-13px) rotate(24deg)' : 'translateY(0px) rotate(0deg)' });
  if (states.length) { const f = [[0, st(states[0][1])]]; states.slice(1).forEach(([t, o]) => f.push([t, f.at(-1)[1]], [t + 0.35, st(o), BACK])); K(sh, f); }
  return el;
}
// window with a camera over real screenshots. imgs: [[path or build(el), time it replaces the last one]],
// iw x ih: the page size in CSS px; views: [[t, [centre x, centre y, zoom], seconds]] in page px
export function win(parent, { x, y, w, h: hh, imgs, iw = 1600, ih = 900, views }) {
  const box = h(parent, 'div', 'win', { left: x, top: y, width: w, height: hh }), cam = h(box, 'div', 'cam', { width: iw, height: ih });
  imgs.forEach(([src, t], i) => { const im = typeof src === 'function' ? h(cam, 'div', 'abs', { left: 0, top: 0, width: iw, height: ih }) : h(cam, 'img', '', { width: iw }); if (typeof src === 'function') src(im); else im.src = src; if (i) K(im, [[t, { opacity: 0 }], [t + 0.12, { opacity: 1 }, LIN]]); });
  const tf = ([cx, cy, z]) => { const s = Math.max((w / iw) * z, w / iw, hh / ih); return { transform: `translate(${clamp(w / 2 - cx * s, w - iw * s, 0)}px,${clamp(hh / 2 - cy * s, hh - ih * s, 0)}px) scale(${s})` }; };
  const f = []; views.forEach(([t, v, d = 1], i) => { if (i) f.push([t, f.at(-1)[1]], [t + d, tf(v), IO]); else f.push([t, tf(v)]); });
  K(cam, f);
  return {
    box, cam,
    hl([rx, ry, rw, rh], t0, t1, { pad = 6, soft = false } = {}) { const e = h(cam, 'div', 'hl' + (soft ? ' soft' : ''), { left: rx - pad, top: ry - pad, width: rw + 2 * pad, height: rh + 2 * pad }); K(e, [[t0, { opacity: 0, scale: 1.08 }], [t0 + 0.35, { opacity: 1, scale: 1 }], [Math.max(t1, t0 + 0.35), { opacity: 1, scale: 1 }], [Math.max(t1, t0 + 0.35) + 0.2, { opacity: 0, scale: 1 }, LIN]]); return e; },
    // moves: [t, x, y, click]: the cursor arrives at t; a click also presses and sends out a ring
    cursor(moves, t0, scale = 1) {
      const c = h(cam, 'div', 'cur', { zIndex: 5 }, `<svg width="${26 * scale}" height="${26 * scale}" viewBox="0 0 24 24"><path d="M4 2l15 11.500-6.800.9L8.800 21z" fill="#fff" stroke="#1a0f0d" stroke-width="1.600" stroke-linejoin="round"/></svg>`);
      const p = (m) => ({ translate: `${m[1] - 4 * scale}px ${m[2] - 2 * scale}px` });
      const f = [[t0, p(moves[0])]]; let last = t0;
      moves.slice(1).forEach((m) => { const s = Math.max(last, m[0] - 0.75); f.push([s, f.at(-1)[1]], [Math.max(m[0], s), p(m), IO]); last = Math.max(m[0], s) + 0.08; });
      K(c, f); K(c, [[t0, { opacity: 0 }], [t0 + 0.25, { opacity: 1 }]]);
      const pr = [[t0, { scale: 1 }]];
      moves.filter((m) => m[3]).forEach((m) => { pr.push([m[0], { scale: 1 }], [m[0] + 0.08, { scale: 0.8 }], [m[0] + 0.24, { scale: 1 }]); const r = h(cam, 'div', 'ring', { left: m[1], top: m[2] }); K(r, [[m[0], { opacity: 0, scale: 0.2 }], [m[0] + 0.05, { opacity: 1, scale: 0.3 }], [m[0] + 0.5, { opacity: 0, scale: 1.7 }]]); });
      K(c, pr);
    },
  };
}
// kinetic headline: words rise one after another; at(i) overrides a word's time
export function words(parent, text, t, style, { gap = 0.07, out = null, times = [] } = {}) {
  const e = h(parent, 'div', 'abs serif', { textAlign: 'center', lineHeight: 1.05, ...style });
  text.split(' ').forEach((w, i) => { const o = h(e, 'span', '', { display: 'inline-block', overflow: 'hidden', padding: '0 .12em .16em', margin: '0 0 -.1em 0', verticalAlign: 'top' }), s = h(o, 'span', '', { display: 'inline-block' }, w); const a = times[i] ?? t + i * gap; K(s, [[a, { translate: '0 115%', opacity: 0 }], [a + 0.6, { translate: '0 0%', opacity: 1 }]]); });
  if (out) K(e, [[out, { opacity: 1, translate: '0 0' }], [out + 0.35, { opacity: 0, translate: '0 -20px' }, IO]]);
  return e;
}
const HEX = '0123456789abcdef', B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
const rnd = (a, b) => { const x = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return x - Math.floor(x); };
// text that settles from noise into `to` (optionally starting from `from`)
export function scramble(el, from, to, t0, dur, { hex = false } = {}) {
  const A = hex ? HEX : B64, n = Math.max(from.length, to.length);
  tick((t) => { const f = Math.floor(t * 15); let o = ''; for (let i = 0; i < n; i++) { const s = t0 + (i / n) * dur * 0.75, a = t < s ? from[i] ?? '' : t > s + dur * 0.25 ? to[i] ?? '' : A[Math.floor(rnd(i, f) * A.length)]; o += a; } el.textContent = o; });
}
// transparent 3D frames (render-blender.py output) played from time a: dir/f0001.png ... n frames
export function shot3d(el, dir, n, a, { x = 0, y = 0 } = {}) {
  if (ambient) h(el, 'div', 'abs', { left: 260, top: 180, width: 1400, height: 900, background: 'radial-gradient(ellipse,var(--glow1),transparent 62%)' });
  const im = h(el, 'img', 'abs', { left: x, top: y, width: 1920 }); let last = 0;
  tick((t) => { const f = clamp(Math.round((t - a) * FPS) + 1, 1, n); if (f === last) return; last = f; im.src = `${dir}/f${String(f).padStart(4, '0')}.png`; return im.decode().catch((e) => { if (!window.LENIENT) throw e; }); });
}
// round icon, centred text and a pulse around a card: the parts of a flow diagram
export const node = (el, x, y, s, inner, t, o = {}) => pop(h(el, 'div', 'disc', { left: x - s / 2, top: y - s / 2, width: s, height: s }, inner), t, { y: 0, s: 0.4, e: BACK, ...o });
export const label = (el, x, y, html, t, o = {}) => pop(h(el, 'div', 'abs', { left: x - 300, top: y, width: 600, textAlign: 'center', ...o.style }, html), t, { y: 14, s: 1, ...o });
export function pulse(el, t0, t1, c = 'var(--c)') { t1 = Math.max(t1, t0 + 0.3); const g = (a, b, r) => ({ boxShadow: `0 0 0 ${r}px color-mix(in srgb, ${c} ${a}%, transparent), 0 0 70px color-mix(in srgb, ${c} ${b}%, transparent)` }); return K(el, [[t0, g(0, 0, 0)], [t0 + 0.3, g(30, 55, 5)], [t1, g(30, 55, 5)], [t1 + 0.5, g(18, 20, 2)]]); }
// ---- captions: short groups from the narration, current word lit
const groups = [];
vo.forEach((l) => { const sp = l.text.trim().split(/\s+/), tx = sp.length === l.words.length ? sp : l.words.map((x) => x.text); let g = []; const flush = () => { if (g.length) groups.push(g); g = []; };
  l.words.forEach((w, i) => { g.push({ t: w.start, e: w.start + w.duration, s: tx[i] }); const len = g.map((x) => x.s).join(' ').length, rest = l.words.length - 1 - i; if (/[.?!]$/.test(tx[i]) || (/[,:]$/.test(tx[i]) && len > 24 && rest > 2) || (len > 40 && rest > 2)) flush(); }); flush(); });
const cap = document.getElementById('cap'); let shown = -2;
function captions(t) {
  let i = groups.findIndex((g, k) => t >= g[0].t - 0.12 && t < Math.min(g.at(-1).e + 0.45, (groups[k + 1]?.[0].t ?? 1e9) - 0.12));
  if (i !== shown) { shown = i; cap.innerHTML = i < 0 ? '' : `<span class="box">${groups[i].map((w) => `<i>${w.s}</i>`).join(' ')}</span>`; }
  if (i >= 0) [...cap.querySelectorAll('i')].forEach((e, k) => { const w = groups[i][k], nx = groups[i][k + 1]; e.className = t < w.t - 0.03 ? '' : t < (nx?.t ?? w.e + 9) - 0.03 ? 'now' : 'on'; });
}
// ---- background
const bg = document.getElementById('bg');
const blobs = !ambient ? [] : [['var(--glow1)', 0, 300, 100], ['var(--glow2)', 2, 1250, 700], ['var(--glow3)', 4, 1500, -200]].map(([c, ph, x, y]) => [h(bg, 'div', 'blob', { background: `radial-gradient(circle,${c},transparent 65%)` }), ph, x, y]);
const grid = ambient && h(bg, 'div', 'grid');
export async function seek(t) {
  blobs.forEach(([e, ph, x, y]) => { e.style.transform = `translate(${x - 750 + 160 * Math.sin(t * 0.16 + ph)}px,${y - 750 + 110 * Math.cos(t * 0.13 + ph)}px)`; });
  if (grid) grid.style.transform = `translate(${-((t * 7) % 40)}px,${-((t * 4) % 40)}px)`;
  const wait = [];
  for (const s of scenes) { const on = t >= s.a - 0.01 && t <= s.b + 0.01; s.el.style.display = on ? '' : 'none'; if (!on) continue; s.anims.forEach((a) => { a.currentTime = Math.min(t, TOTAL - 1e-4) * 1000; }); s.ticks.forEach((f) => { const p = f(t); if (p) wait.push(p); }); }
  captions(t); await Promise.all(wait);
}
// Call last in film.js: a missing scene, font or picture stops the render here.
export async function ready() {
  if (scenes.length !== vo.length) throw new Error(`${scenes.length} scenes for ${vo.length} narration lines`);
  await document.fonts.ready; await Promise.all([...document.fonts].map((f) => f.load()));
  await Promise.all([...document.images].map((i) => i.src && i.decode().catch(() => { throw new Error('image ' + i.src); })));
  Object.assign(window, { TOTAL, FPS, S, seek, ready: true });
}
