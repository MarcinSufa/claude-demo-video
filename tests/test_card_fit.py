"""Card text keeps its designed size in a real browser when optional fields are empty."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from live_browser import requires_live_browser

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts")
sys.path.insert(0, SCRIPTS)

from test_cards import REQUIRED, SUBS, TEMPLATES  # noqa: E402
import cards  # noqa: E402

_MEASURE = """\
import { launchOptions } from './chromium_launch.mjs';
import { chromium } from 'playwright';
const browser = await chromium.launch(launchOptions({ headless: true }));
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
const out = {};
for (const [name, url] of Object.entries(JSON.parse(process.argv[1]))) {
  await page.goto(url);
  await page.evaluate(() => document.fonts.ready);
  out[name] = await page.evaluate(() => {
    const el = document.querySelector('.title') || document.querySelector('.value');
    return parseFloat(getComputedStyle(el).fontSize);
  });
}
await browser.close();
console.log(JSON.stringify(out));
"""


@requires_live_browser
class CardFitInBrowser(unittest.TestCase):
    def test_short_text_with_empty_optional_fields_is_not_shrunk(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        Path(root, "shot.png").write_bytes(b"")
        urls = {}
        for name, fields in REQUIRED.items():
            if name == "evidence":
                continue
            path = Path(root, f"{name}.html")
            path.write_text(cards.render_card(name, fields, SUBS, root, TEMPLATES), encoding="utf-8")
            urls[name] = path.resolve().as_uri()
        result = subprocess.run([shutil.which("node"), "--input-type=module", "-e", _MEASURE, json.dumps(urls)],
                                cwd=SCRIPTS, capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        sizes = json.loads(result.stdout.strip().splitlines()[-1])
        for name, size in sizes.items():
            with self.subTest(card=name):
                self.assertGreater(size, 64, f"{name} title shrank to {size}px")


if __name__ == "__main__":
    unittest.main()
