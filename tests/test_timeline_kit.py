"""assets/timeline: the example film and the docs use only what the engine exports,
and (with DEMO_SMOKE_NODE_MODULES pointing at a node_modules that has Playwright)
the example renders: stills that differ over time, every frame, and a loud stop on a broken film."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "assets" / "timeline"
DOC = ROOT / "references" / "timeline.md"
NODE_MODULES = os.environ.get("DEMO_SMOKE_NODE_MODULES")
LINES = ["Three teams share one order board.",
         "A new order lands, and the driver is picked in one click.",
         "Every change is saved, and everyone sees it."]


def read(path):
    return path.read_text(encoding="utf-8")


def exports():
    names = set()
    for m in re.finditer(r"^export (?:async )?(?:const|function) (.+)$", read(KIT / "engine.js"), re.M):
        names.update(re.findall(r"(?:^|, )(\w+)(?= ?=|\()", m.group(1)))
    return names


def vo_words(seconds_per_word=0.12):
    lines, t = [], 0.2
    for text in LINES:
        words = []
        for w in text.split():
            words.append({"text": w.strip(".,"), "start": round(t, 3), "duration": seconds_per_word * 0.8})
            t += seconds_per_word
        lines.append({"text": text, "line_start": words[0]["start"], "line_end": round(t, 3), "words": words})
        t += 0.8
    return {"lines": lines}


class KitFiles(unittest.TestCase):
    def test_example_imports_exist_in_the_engine(self):
        used = re.search(r"import \{([^}]*)\} from './engine.js'", read(KIT / "film.js")).group(1)
        self.assertEqual({n.strip() for n in used.split(",")} - exports(), set())

    def test_documented_calls_exist_in_the_engine(self):
        table = read(DOC).split("## The engine")[1].split("## Real screens")[0]
        rows = "\n".join(r.split("|")[1] for r in table.splitlines() if r.startswith("| `"))
        called = set(re.findall(r"`(\w+)[`(]", rows))
        self.assertGreater(len(called), 12)
        self.assertEqual(called - exports(), set())

    def test_no_em_or_en_dash(self):
        for path in [DOC, *KIT.iterdir()]:
            self.assertIsNone(re.search("[\u2013\u2014]", read(path)), path.name)

    def test_browser_goes_through_the_shared_launch_options(self):
        self.assertIn("launchOptions(", read(KIT / "render.mjs"))


@unittest.skipUnless(NODE_MODULES, "set DEMO_SMOKE_NODE_MODULES to a node_modules with Playwright")
class ExampleRenders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name) / "demo-video"
        shutil.copytree(KIT, self.project / "timeline")
        (self.project / "scripts").mkdir()
        shutil.copy(ROOT / "assets" / "scripts" / "chromium_launch.mjs", self.project / "scripts")
        (self.project / ".build").mkdir()
        self.words = self.project / ".build" / "vo-words.json"
        self.words.write_text(json.dumps(vo_words()), encoding="utf-8")
        modules = self.project / "node_modules"
        modules.mkdir()
        for name in ("playwright", "playwright-core"):
            source = (Path(NODE_MODULES) / name).resolve()
            if not source.exists():
                nested = (Path(NODE_MODULES) / "playwright").resolve().parent / name
                source = nested.resolve()
            shutil.copytree(source, modules / name)

    def render(self, *args):
        return subprocess.run(["node", "timeline/render.mjs", *args], cwd=self.project,
                              capture_output=True, text=True, timeout=300)

    def test_stills_change_over_time(self):
        r = self.render("still", "1.2,3.4,7.0", "out")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len({(self.project / "out" / f"s0{i}.png").read_bytes() for i in range(3)}), 3)

    def test_film_writes_every_frame(self):
        r = self.render("film", "frames", "4")
        self.assertEqual(r.returncode, 0, r.stderr)
        total = vo_words()["lines"][-1]["line_end"] + 3.6
        frames = sorted(p.name for p in (self.project / "frames").iterdir())
        self.assertEqual(frames, [f"{i:05d}.jpg" for i in range(-int(-total * 30 // 1))])

    def test_a_word_that_is_not_spoken_stops_the_render(self):
        film = self.project / "timeline" / "film.js"
        film.write_text(read(film).replace("W(1, 'share')", "W(1, 'absent')"), encoding="utf-8")
        r = self.render("still", "1", "out")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no word absent", r.stderr)

    def test_a_missing_3d_frame_stops_the_film(self):
        film = self.project / "timeline" / "film.js"
        film.write_text(read(film).replace("import { TOTAL", "import { shot3d, TOTAL").replace(
            "scene(1, (el) => {", "scene(1, (el) => { shot3d(el, 'shots/none', 5, 0);"), encoding="utf-8")
        r = self.render("film", "frames", "2")
        self.assertEqual(r.returncode, 1)

    def test_a_folder_with_other_files_is_not_emptied(self):
        (self.project / "frames").mkdir()
        keep = self.project / "frames" / "notes.txt"
        keep.write_text("mine")
        self.assertEqual(self.render("film", "frames").returncode, 1)
        self.assertTrue(keep.exists())


if __name__ == "__main__":
    unittest.main()
