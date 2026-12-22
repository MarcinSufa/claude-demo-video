// Example film: three scenes for three narration lines. Replace the scenes, keep the last line.
// brand.yaml: say "Three teams share one order board." / "A new order lands, and the driver is
// picked in one click." / "Every change is saved, and everyone sees it."
import { TOTAL, W, S, BACK, scene, h, K, pop, lines, line, packet, node, label, pulse, ic, win, words, ready } from './engine.js';

// A stand-in for a screenshot. In a real film: imgs: [['timeline/shots-app/orders.png', 0], ...]
const board = (picked) => (el) => {
  Object.assign(el.style, { background: '#f4f6fb', color: '#1c2333', padding: '60px 80px', fontSize: '30px' });
  el.innerHTML = '<b style="font-size:46px">Orders</b>' + ['Order 1041', 'Order 1042', 'Order 1043'].map((n, i) => `<div style="margin-top:34px;padding:34px 40px;background:#fff;border:1px solid #d5dbe8;border-radius:14px;display:flex;justify-content:space-between"><span>${n}</span><span style="color:${i === 1 && picked ? '#1f8a55' : '#5b657c'}">${i === 1 ? (picked ? 'Driver: Kim' : 'Pick a driver') : 'Driver: Lee'}</span></div>`).join('');
};

// 1: a flow diagram, one packet per team
scene(1, (el) => {
  words(el, 'One board, three teams', S(1) + 0.2, { left: 210, top: 90, width: 1500, fontSize: 104 });
  const svg = lines(el), t = W(1, 'share');
  [420, 960, 1500].forEach((x, i) => {
    const d = `M${x} 420 C${x} 580 960 520 960 690`;
    node(el, x, 370, 120, ic('users', 58, 'var(--c)'), W(1, 'teams') + i * 0.12);
    line(svg, d, t + i * 0.1);
    packet(el, d, t + 0.6 + i * 0.15);
  });
  const hub = node(el, 960, 760, 150, ic('file', 72, 'var(--g)'), t);
  pulse(hub, t + 1.2, S(2), 'var(--g)');
});

// 2: the screen, with a camera, a cursor and a highlight tied to the words
scene(2, (el, a, b) => {
  const click = W(2, 'click');
  const screen = win(el, { x: 180, y: 60, w: 1560, h: 850, imgs: [[board(false), 0], [board(true), click + 0.05]], views: [[a, [800, 450, 1]], [W(2, 'driver') - 0.6, [1100, 380, 1.5], 1.2]] });
  screen.hl([80, 293, 1440, 108], W(2, 'driver'), b - 0.3, { soft: true });
  screen.cursor([[0, 700, 760], [click, 1380, 348, true]], a + 0.5, 1.3);
});

// 3: the payoff
scene(3, (el, a) => {
  const card = pop(h(el, 'div', 'card', { left: 560, top: 300, width: 800, height: 400 }), a + 0.2, { s: 0.85, e: BACK });
  node(card, 400, 140, 130, ic('check', 70, 'var(--g)', 2.4), W(3, 'saved'));
  label(card, 400, 250, '<span class="serif" style="font-size:72px">Saved for everyone</span>', W(3, 'everyone'));
  K(card, [[a, { rotate: '-1deg' }], [TOTAL, { rotate: '1deg' }, 'linear']]);
});

await ready();
