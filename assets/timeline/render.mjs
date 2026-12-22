// Renders timeline/index.html frame by frame: no recording, so no dropped or late frames.
//   node timeline/render.mjs still 1.5,3 OUTDIR       stills at those seconds, for checking a layout
//   node timeline/render.mjs film OUTDIR [workers]    every frame as OUTDIR/00000.jpg ... (OUTDIR is emptied)
//                                                     and voice.sha256, the voice they were rendered to
// The word times come from .build/vo-words.json; DEMO_VO_WORDS names another file.
import { createHash } from 'node:crypto';
import { createServer } from 'node:http';
import { mkdir, readdir, readFile, rm, writeFile } from 'node:fs/promises';
import { extname, join, resolve, sep } from 'node:path';
import { chromium } from 'playwright';
import { launchOptions } from '../scripts/chromium_launch.mjs';

const [mode, a, b] = process.argv.slice(2);
if (!['still', 'film'].includes(mode) || !a || (mode === 'still' && !b)) {
  console.error('usage: render.mjs still <t1,t2,...> <outdir> | film <outdir> [workers]');
  process.exit(1);
}
if (mode === 'film' && b !== undefined && !/^[1-9]\d*$/.test(b)) {
  console.error(`ERROR: workers must be a whole number from 1, got ${b}`);
  process.exit(1);
}
const root = resolve(import.meta.dirname, '..');
const words = process.env.DEMO_VO_WORDS || join(root, '.build', 'vo-words.json');
// Read once: a preview run during a long render must not change the times half way.
const voice = await readFile(words).catch(() => null);
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };

const server = createServer(async (req, res) => {
  const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const file = path === '/timeline/vo-words.json' ? words : join(root, path);
  try {
    if (file !== words && !file.startsWith(root + sep)) throw new Error('outside the project');
    if (file === words && !voice) throw new Error('no voice');
    const body = file === words ? voice : await readFile(file);
    res.setHeader('content-type', TYPES[extname(file)] || 'application/octet-stream');
    res.end(body);
  } catch {
    res.statusCode = 404;
    res.end();
  }
}).listen(0, '127.0.0.1');
await new Promise((r) => server.once('listening', r));
const url = `http://127.0.0.1:${server.address().port}/timeline/index.html`;

async function open() {
  const browser = await chromium.launch(launchOptions({ headless: true, args: ['--force-color-profile=srgb'] }));
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('response', (r) => r.status() >= 400 && !r.url().includes('favicon') && errors.push(`${r.status()} ${new URL(r.url()).pathname}`));
  await page.goto(url);
  const failed = new Promise((_, no) => page.once('pageerror', no));
  failed.catch(() => {});
  try {
    if (errors.length) throw new Error();
    await Promise.race([page.waitForFunction(() => window.ready, null, { timeout: 30000 }), failed]);
  } catch {
    await browser.close();
    throw new Error('the film page did not load: ' + (errors.join('; ') || 'not ready after 30 s'));
  }
  return { browser, page, errors };
}

async function stills() {
  const times = a.split(',').map(Number);
  await mkdir(b, { recursive: true });
  const { browser, page, errors } = await open();
  await page.evaluate(() => { window.LENIENT = true; });
  for (const [i, t] of times.entries()) {
    await page.evaluate((s) => window.seek(s), t);
    await page.screenshot({ path: join(b, `s${String(i).padStart(2, '0')}.png`) });
  }
  console.log(`${times.length} stills, film length ${(await page.evaluate(() => window.TOTAL)).toFixed(2)} s`);
  await browser.close();
  return errors;
}

async function film() {
  const old = await readdir(a).catch((e) => {
    if (e.code === 'ENOENT') return [];
    throw e;
  });
  if (old.some((f) => !/^(\d{5}\.jpg|voice\.sha256)$/.test(f))) throw new Error(`${a} holds other files: give an empty folder`);
  await rm(a, { recursive: true, force: true });
  await mkdir(a, { recursive: true });
  const started = Date.now(), CHUNK = 30, errors = [];
  let next = 0, done = 0, total = Infinity;
  await Promise.all(Array.from({ length: Number(b) || 6 }, async () => {
    const tab = await open();
    const fps = await tab.page.evaluate(() => window.FPS);
    total = Math.ceil((await tab.page.evaluate(() => window.TOTAL)) * fps);
    while (next < total) {
      const first = next;
      next += CHUNK;
      for (let f = first; f < Math.min(first + CHUNK, total); f++) {
        await tab.page.evaluate((s) => window.seek(s), f / fps);
        await tab.page.screenshot({ path: join(a, `${String(f).padStart(5, '0')}.jpg`), type: 'jpeg', quality: 96 });
        done++;
      }
    }
    errors.push(...tab.errors);
    await tab.browser.close();
  }));
  if (!errors.length) await writeFile(join(a, 'voice.sha256'), createHash('sha256').update(voice).digest('hex'));
  console.log(`${done}/${total} frames in ${Math.round((Date.now() - started) / 1000)} s`);
  return errors;
}

try {
  const errors = await (mode === 'still' ? stills() : film());
  if (errors.length) throw new Error(errors.slice(0, 5).join('; '));
} catch (e) {
  console.error('ERROR: ' + e.message);
  process.exitCode = 1;
}
server.close();
if (process.exitCode) process.exit();
