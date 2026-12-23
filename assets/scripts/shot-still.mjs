// shot-still.mjs: one 1920x1080 still of a page, for the --preview storyboard.
//
// Run: node shot-still.mjs <url> <out.jpg> [settle_ms]

import { chromium } from 'playwright';
import { launchOptions } from './chromium_launch.mjs';

const [url, out, settle = '800'] = process.argv.slice(2);
if (!url || !out) {
  console.error('usage: node shot-still.mjs <url> <out.jpg> [settle_ms]');
  process.exit(1);
}

const browser = await chromium.launch(launchOptions({ headless: true }));
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  await page.goto(new URL(url, process.env.DEMO_BASE_URL).href, { waitUntil: 'networkidle' });
  await page.waitForTimeout(Number(settle));
  await page.screenshot({ path: out, type: 'jpeg', quality: 70 });
} finally {
  await browser.close();
}
