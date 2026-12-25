// record-browser.mjs — capture a REAL app/UI as a demo scene.
//
// Drives a real URL with Playwright (click/type/scroll/hover), records video,
// injects a smooth fake cursor (headless Chrome has none), trims the pre-paint
// white frame, and emits an mp4 ready for assemble.sh.
//
// Usage:  node record-browser.mjs <scene.json>
//
// scene.json shape:
// {
//   "url": "http://localhost:3000/dashboard",
//   "output": "videos/scene_dashboard.mp4",
//   "viewport": { "width": 1920, "height": 1080 },
//   "deviceScaleFactor": 1,
//   "cursor": true,
//   "warmup": true,               // P2-2: warm the route first (non-recording pass)
//   "bg": "#0a0705",              // P2-3: paint this before first paint (anti white-flash)
//   "settle_ms": 1200,            // wait after load before acting
//   "tail_ms": 1500,              // hold at end
//   "initScript": "…",            // optional addInitScript (e.g. force an XHR to fail)
//   "clip": ".schedules-dialog",  // SHOW THE PART YOU'RE CHANGING: crop+zoom the output
//                                 //   to this element so the viewer sees the control the
//                                 //   change touches, not the whole page. Measured at the
//                                 //   END of the scene (so a dialog opened mid-scene is on
//                                 //   screen). Also accepts { "selector": "…", "pad": 40 }
//                                 //   or an explicit { "x":.., "y":.., "width":.., "height":.. }.
//   "quality": "small",           // or "high": CRF 18 instead of the small file
//   "actions": [
//     { "hover": ".sidebar-item" },
//     { "click": "button.new", "glow": true },             // glow: pulse the target
//     { "fill": { "selector": "input[name=title]", "text": "My note" } },
//     { "type": "hello world" },
//     { "press": "Enter" },
//     { "scroll": 500 },
//     { "scroll_into_view": ".load-row" },   // bring an off-screen element into view
//     { "wait": 1.5, "speed": 4 },                         // speed: ramp this span in the cut
//     { "waitToast": "Error", "zoom": { "fx": 0.84, "fy": 0.10, "z": 1.3 } },
//     { "highlight": ".total-row" }                        // pulse without clicking
//   ]
// }
//
// Beyond the scene-wide `clip` (a static crop to one region for the WHOLE scene),
// actions take optional time-windowed extras, written to `<output>.events.json`
// and applied by cut-clip.py:
//   "speed": <n>   playback rate for this action's span (e.g. 4 = 4x, hides loading)
//   "zoom":  { "fx": 0..1, "fy": 0..1, "z": >1 }   Ken Burns focal point + factor
//   "label": "..."  human label for the span (timeline readability)
//   "glow":  true   pulse a brass highlight around a click/fill/hover target

import { chromium } from 'playwright';
import { launchOptions } from './chromium_launch.mjs';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, unlinkSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, basename } from 'node:path';
import { actionLabel, glowTarget, selectorCountError } from './glow_check.mjs';
import { needsCut, videoArgs } from './delivery.mjs';
import { KEEPALIVE_JS, isBlankWhite } from './paint_guard.mjs';

const sceneFile = process.argv[2];
if (!sceneFile || !existsSync(sceneFile)) {
  console.error('Usage: node record-browser.mjs <scene.json>');
  process.exit(1);
}
const scene = JSON.parse(readFileSync(sceneFile, 'utf-8'));
scene.url = new URL(scene.url, process.env.DEMO_BASE_URL).href;

const W = scene.viewport?.width ?? 1920;
const H = scene.viewport?.height ?? 1080;
const OUTPUT = scene.output ?? 'videos/scene_browser.mp4';
const OUT_DIR = dirname(OUTPUT);
const VID_DIR = join(OUT_DIR, '.webm-tmp');
const SETTLE = scene.settle_ms ?? 1200;
const TAIL = scene.tail_ms ?? 1500;
const WANT_CURSOR = scene.cursor !== false;
// A build sets DEMO_CLIP_QUALITY=high: its clips are compressed once, in the finished film.
const QUALITY = process.env.DEMO_CLIP_QUALITY ?? scene.quality ?? 'small';
const ENCODE = videoArgs(QUALITY);
const CLIP = scene.clip ?? null;   // crop+zoom the output to the changed UI region

mkdirSync(OUT_DIR, { recursive: true });
mkdirSync(VID_DIR, { recursive: true });
for (const f of readdirSync(VID_DIR)) unlinkSync(join(VID_DIR, f));

// Fake-cursor init script — a soft dot that follows real mousemove events.
// Playwright's click/hover dispatch mousemove, so the dot tracks interactions.
const CURSOR_JS = `
  (() => {
    const dot = document.createElement('div');
    dot.id = '__demo_cursor';
    dot.style.cssText = [
      'position:fixed','top:0','left:0','width:22px','height:22px',
      'margin:-11px 0 0 -11px','border-radius:50%','pointer-events:none',
      'z-index:2147483647','background:rgba(255,255,255,0.9)',
      'box-shadow:0 0 0 2px rgba(0,0,0,0.25), 0 2px 8px rgba(0,0,0,0.35)',
      'transition:transform 0.08s ease-out','transform:translate(-100px,-100px)'
    ].join(';');
    const click = document.createElement('div');
    click.style.cssText = 'position:fixed;top:0;left:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;pointer-events:none;z-index:2147483646;background:transparent;';
    document.documentElement.appendChild(dot);
    document.documentElement.appendChild(click);
    let x = -100, y = -100;
    window.addEventListener('mousemove', e => { x = e.clientX; y = e.clientY; dot.style.transform = 'translate(' + x + 'px,' + y + 'px)'; }, true);
    window.addEventListener('mousedown', () => {
      click.style.transition='none'; click.style.transform='translate('+x+'px,'+y+'px) scale(0.4)';
      click.style.background='rgba(255,255,255,0.35)';
      requestAnimationFrame(()=>{ click.style.transition='transform 0.4s ease-out, background 0.4s ease-out'; click.style.transform='translate('+x+'px,'+y+'px) scale(2.2)'; click.style.background='rgba(255,255,255,0)'; });
    }, true);
  })();
`;

// Pulse a soft brass outline around an element so the viewer's eye lands on it.
// Injected separately so it works even when the fake cursor is disabled.
const GLOW_JS = `
  window.__demoGlow = (sel) => {
    const el = typeof sel === 'string' ? document.querySelector(sel) : sel;
    if (!el) return;
    const prev = el.style.boxShadow, prevT = el.style.transition;
    el.style.transition = 'box-shadow .25s';
    el.style.boxShadow = '0 0 0 3px rgba(219,175,113,.95), 0 0 18px 4px rgba(219,175,113,.5)';
    setTimeout(() => { el.style.boxShadow = prev; el.style.transition = prevT; }, 1300);
  };
`;

// Move the mouse smoothly to an element's center before interacting (so the
// fake cursor glides instead of teleporting). Scrolls the target into view first
// so an off-screen field is never acted on below the fold.
async function glideTo(page, selector) {
  const el = await page.waitForSelector(selector, { timeout: 8000 });
  await el.scrollIntoViewIfNeeded().catch(() => {});
  const box = await el.boundingBox();
  if (!box) return;
  const tx = box.x + box.width / 2;
  const ty = box.y + box.height / 2;
  await page.mouse.move(tx, ty, { steps: 25 });
  await page.waitForTimeout(150);
  return { tx, ty };
}

// The selector goes through page.locator, so Playwright syntax (":has-text(...)",
// "role=button[name=...]", "text=") works as well as CSS; the page gets the element handle.
async function glow(page, selector) {
  const el = await page.locator(selector).elementHandle({ timeout: 2000 }).catch(() => null);
  if (el) await page.evaluate((node) => window.__demoGlow && window.__demoGlow(node), el).catch(() => {});
  await page.waitForTimeout(400);
}

// Wait until a toast/alert containing `text` is on screen. UI-kit-agnostic:
// matches any [class*=toast] / [role=alert] node. Guarantees an error/success
// toast is actually captured instead of scrolling past.
async function waitToast(page, text, timeout) {
  await page.waitForFunction(
    (t) => {
      const nodes = document.querySelectorAll('[class*="toast"], [class*="Toast"], [role="alert"], [class*="notification"]');
      return [...nodes].some((n) => n.innerText && (!t || n.innerText.includes(t)));
    },
    text || '',
    { timeout: timeout ?? 15000 },
  );
}

console.log(`Launching Chromium for ${scene.url}`);
const browser = await chromium.launch(launchOptions({ headless: true }));

// P2-1: reuse the saved login session for authed scenes (make-auth.mjs wrote auth.json).
const storageState = (scene.auth && existsSync('auth.json')) ? 'auth.json' : undefined;
if (scene.auth && !storageState) {
  console.warn('  scene wants auth but auth.json is missing — recording unauthenticated');
}

// P2-2: warm the route FIRST in a throwaway (non-recording) context. Dev servers
// (Next etc.) compile routes on first hit, so without this the recorded pass can
// catch a "Rendering..." / compile overlay. recordVideo starts at context creation,
// so the warmup MUST be a separate context or its frames land in the tape.
if (scene.warmup) {
  console.log('  warming route (non-recording pass)...');
  const warm = await browser.newContext({ viewport: { width: W, height: H }, storageState });
  const wp = await warm.newPage();
  await wp.goto(scene.url, { waitUntil: 'networkidle' }).catch(() => {});
  await wp.waitForTimeout(500);
  await warm.close();
}

const recStart = Date.now();   // recording starts at context creation
const context = await browser.newContext({
  viewport: { width: W, height: H },
  deviceScaleFactor: scene.deviceScaleFactor ?? 1,
  recordVideo: { dir: VID_DIR, size: { width: W, height: H } },
  storageState,
});
// Optional scene init script (e.g. force an XHR to fail so an error path is
// recordable). Runs before any page script on every navigation.
if (scene.initScript) await context.addInitScript(scene.initScript);
// P2-3: paint the palette bg before first paint so an html_mockup that forgets an
// inline <html> background never records as a white flash.
if (scene.bg) {
  await context.addInitScript((bg) => { document.documentElement.style.background = bg; }, scene.bg);
}
if (WANT_CURSOR) await context.addInitScript(CURSOR_JS);
await context.addInitScript(GLOW_JS);
await context.addInitScript(KEEPALIVE_JS);

const page = await context.newPage();
let navOk = true;
await page.goto(scene.url, { waitUntil: 'networkidle' }).catch(e => {
  navOk = false;   // timeout/error → readyAt is unreliable (≈ the goto timeout)
  console.warn('navigation warning:', e.message);
});
// networkidle ≈ the app finished its boot/auth splash and rendered. Remember how long
// that took (only meaningful when nav succeeded) so we can trim most of the splash.
const readyAt = (Date.now() - recStart) / 1000;

// Compute the head trim up-front (all inputs known after goto) so per-action event
// times can be expressed relative to the FINAL, trimmed clip. Same formula reused
// for the ffmpeg trim below.
const KEEP_LOADING_S = 1.0;
const MAX_AUTO_TRIM_S = 12;   // guard: never cut into real content on a slow/timed-out load
let trimStart = 0.3;          // safe default (just the pre-paint frame)
if (scene.trim_start_ms != null) {
  trimStart = scene.trim_start_ms / 1000;
} else if (navOk && Number.isFinite(readyAt) && readyAt > KEEP_LOADING_S) {
  trimStart = Math.min(MAX_AUTO_TRIM_S, readyAt - KEEP_LOADING_S);
}

await page.waitForTimeout(SETTLE);

// Record each action's span in OUTPUT-clip time (wall-time since recStart, minus the
// head trim). cut-clip.py uses these to speed-ramp / zoom the right moments.
const events = [];
const stamp = () => Math.max(0, (Date.now() - recStart) / 1000 - trimStart);

// Validate every glow/highlight target right before its action runs (a dialog opened
// by an earlier action does not exist at page load), and stop the recording on a
// selector that does not match exactly one node.
async function assertGlowTarget(action) {
  const selector = glowTarget(action);
  if (!selector) return;
  let count = null;
  try {
    const target = page.locator(selector);
    await target.first().waitFor({ state: 'attached', timeout: 5000 }).catch(() => {});
    count = await target.count();
  } catch { count = null; }   // unparseable selector
  const problem = selectorCountError(actionLabel(action), selector, count);
  if (!problem) return;
  console.error(problem);
  await context.close();
  await browser.close();
  process.exit(1);
}

for (const action of scene.actions ?? []) {
  await assertGlowTarget(action);
  const start = stamp();
  let label = action.label;
  let kind = null;
  let toastText = null;
  try {
    if (action.hover) { if (action.glow) await glow(page, action.hover); await glideTo(page, action.hover); await page.hover(action.hover); label = label || 'hover'; }
    else if (action.click) { await glideTo(page, action.click); if (action.glow) await glow(page, action.click); await page.click(action.click); label = label || 'click'; }
    else if (action.fill) { await glideTo(page, action.fill.selector); if (action.glow) await glow(page, action.fill.selector); await page.fill(action.fill.selector, action.fill.text); label = label || 'fill'; }
    else if (action.type) { await page.keyboard.type(action.type, { delay: 55 }); label = label || 'type'; }
    else if (action.press) { await page.keyboard.press(action.press); label = label || 'press'; }
    else if (action.highlight) { await glideTo(page, action.highlight); await glow(page, action.highlight); label = label || 'highlight'; }
    else if (action.waitToast !== undefined) {
      const spec = typeof action.waitToast === 'object' ? action.waitToast : { text: action.waitToast };
      await waitToast(page, spec.text, spec.timeout); label = label || 'waitToast';
      kind = 'waitToast'; toastText = spec.text ?? null;
    }
    else if (typeof action.scroll === 'number') { await page.mouse.wheel(0, action.scroll); label = label || 'scroll'; }
    else if (action.scroll_into_view) { await page.locator(action.scroll_into_view).first().scrollIntoViewIfNeeded().catch(() => {}); label = label || 'scroll_into_view'; }
    else if (action.wait) { await page.waitForTimeout(action.wait * 1000); label = label || 'wait'; }
    await page.waitForTimeout(250);
  } catch (e) {
    console.warn(`action failed (${JSON.stringify(action)}): ${e.message}`);
  }
  const ev = { label: label || 'action', start, end: stamp(), speed: action.speed ?? 1, zoom: action.zoom ?? null, kind, text: toastText };
  if (ev.kind === null) delete ev.kind;
  if (ev.text === null) delete ev.text;
  events.push(ev);
}

// `clip` — resolve the crop-to-region NOW (after actions), so the element you're
// changing (e.g. a dialog opened mid-scene) is on screen when we measure it.
let cropFilter = '';
if (CLIP) {
  // Round DOWN to even: rounding up could push cx+cw / cy+ch past the frame
  // edge when the remaining span is odd, and ffmpeg rejects such crops.
  const even = (n) => Math.max(2, Math.floor(n / 2) * 2);
  let rect = null;
  if (typeof CLIP === 'string' || CLIP.selector) {
    const sel = typeof CLIP === 'string' ? CLIP : CLIP.selector;
    const pad = (typeof CLIP === 'object' && CLIP.pad != null) ? CLIP.pad : 32;
    const box = await page.locator(sel).first().boundingBox().catch(() => null);
    if (box) rect = { x: box.x - pad, y: box.y - pad, width: box.width + pad * 2, height: box.height + pad * 2 };
    else console.warn(`  clip selector "${sel}" not found — recording the full frame`);
  } else if (CLIP.width && CLIP.height) {
    rect = { x: CLIP.x ?? 0, y: CLIP.y ?? 0, width: CLIP.width, height: CLIP.height };
  }
  if (rect) {
    const cx = Math.max(0, Math.min(W - 2, Math.round(rect.x)));
    const cy = Math.max(0, Math.min(H - 2, Math.round(rect.y)));
    const cw = even(Math.min(rect.width, W - cx));
    const ch = even(Math.min(rect.height, H - cy));
    // Crop to the region, then upscale back to the scene size so every scene keeps
    // identical dimensions for assemble.sh's crossfade/concat.
    cropFilter = `crop=${cw}:${ch}:${cx}:${cy},scale=${W}:${H}:flags=lanczos`;
    console.log(`  clip -> crop ${cw}x${ch}+${cx}+${cy}, rescaled to ${W}x${H}`);
  }
}

await page.waitForTimeout(TAIL);
await context.close();
await browser.close();

// webm → mp4. Trim the head: 300ms by default (pre-paint white), or `trim_start_ms`
// to skip a slow app boot/auth splash so the loading reads as ~1-2s instead of ~5s.
const webms = readdirSync(VID_DIR).filter(f => f.endsWith('.webm'))
  .map(f => ({ f, m: statSync(join(VID_DIR, f)).mtimeMs })).sort((a, b) => b.m - a.m);
if (!webms.length) { console.error('No video recorded'); process.exit(1); }
const webm = join(VID_DIR, webms[0].f);

// trimStart was computed up-front (right after goto) so the action events could be
// expressed relative to the trimmed clip. Reuse it for the ffmpeg head trim.
const readyLabel = (navOk && Number.isFinite(readyAt)) ? `~${readyAt.toFixed(1)}s` : '(nav incomplete)';
console.log(`  ready ${readyLabel} · trimming first ${trimStart.toFixed(1)}s`);
// cut-clip.py encodes again when an action asks for speed or zoom: leave the small encode to it.
const focused = needsCut(events);
const res = spawnSync('ffmpeg', [
  '-y', '-hide_banner', '-loglevel', 'error',
  '-ss', String(trimStart), '-i', webm,
  ...(cropFilter ? ['-vf', cropFilter] : []),
  ...(focused ? videoArgs('high') : ENCODE), '-movflags', '+faststart',
  OUTPUT,
], { stdio: 'inherit' });
if (res.status !== 0) { console.error('ffmpeg failed'); process.exit(1); }

// Inspect only OUTPUT's first decoded frame. A dark scene that is still white
// here likely missed its sole paint before recording began, so retry once.
const firstFrame = spawnSync('ffmpeg', [
  '-hide_banner', '-loglevel', 'error', '-i', OUTPUT,
  '-vf', 'select=eq(n\\,0),signalstats,metadata=print:file=-',
  '-frames:v', '1', '-f', 'null', '-',
], { encoding: 'utf8' });
const yavgMatch = `${firstFrame.stdout ?? ''}\n${firstFrame.stderr ?? ''}`
  .match(/lavfi\.signalstats\.YAVG=([\d.]+)/);
const firstYavg = yavgMatch ? Number(yavgMatch[1]) : null;
if (isBlankWhite(firstYavg, scene.bg)) {
  if (process.env.DEMO_RB_ATTEMPT !== '2') {
    console.warn(`record-browser: first frame is blank white (YAVG ${firstYavg}) - re-recording once`);
    const retry = spawnSync(process.execPath, [process.argv[1], sceneFile], {
      stdio: 'inherit', env: { ...process.env, DEMO_RB_ATTEMPT: '2' },
    });
    process.exit(retry.status ?? 1);
  }
  console.error(`record-browser: first frame is blank white after retry for ${scene.url}; output: ${OUTPUT}`);
  process.exit(3);
}

// Emit the events sidecar next to the clip (cut-clip.py reads <output>.events.json).
// Times are relative to the trimmed OUTPUT clip. Inert unless an action set speed/zoom.
writeFileSync(`${OUTPUT}.events.json`, JSON.stringify(
  { output: OUTPUT, viewport: { width: W, height: H }, trimStart, encode: ENCODE, events }, null, 1));

if (focused && !process.env.DEMO_CLIP_QUALITY) {
  console.log(`  speed/zoom are applied, and the file made small, by: cut-clip.py ${OUTPUT}`);
}
console.log(`Done -> ${OUTPUT} (${(statSync(OUTPUT).size / 1e6).toFixed(2)} MB)`);
