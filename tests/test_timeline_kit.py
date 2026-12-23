"""assets/timeline: the example film and the docs use only what the engine exports,
and (with DEMO_SMOKE_NODE_MODULES pointing at a node_modules that has Playwright)
the example renders: stills that differ over time, every frame, and a loud stop on a broken film."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "assets" / "timeline"
DOC = ROOT / "references" / "timeline.md"
sys.path.insert(0, str(ROOT / "assets" / "scripts"))
import say_plan  # noqa: E402
from test_scenery import OLD_SET  # noqa: E402

BASH = shutil.which("bash")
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

    def empty_stage(self, ambient, shot):
        """The first frame of a film with nothing on it, as rgb24 bytes: before any word, so no caption either."""
        timeline = self.project / "timeline"
        (timeline / "film.js").write_text(
            "import { scene, shot3d, ready } from './engine.js';\n"
            f"scene(1, (el) => {{ {'shot3d(el, `shots/a`, 1, 0);' if shot else ''} }});\n"
            "scene(2, () => {}); scene(3, () => {});\nawait ready();\n", encoding="utf-8")
        (timeline / "shots" / "a").mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black@0:s=16x9,format=rgba",
                        "-frames:v", "1", str(timeline / "shots" / "a" / "f0001.png")], check=True)
        page = read(KIT / "index.html")
        self.assertIn("<body>", page)
        (timeline / "index.html").write_text(
            page.replace("<body>", '<body class="ambient">') if ambient else page, encoding="utf-8")
        r = self.render("still", "0", "out")
        self.assertEqual(r.returncode, 0, r.stderr)
        return subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.project / "out" / "s00.png"), "-f", "rawvideo",
                               "-pix_fmt", "rgb24", "-"], check=True, capture_output=True).stdout

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_the_stage_is_only_the_background_colour_unless_the_film_asks(self):
        colour = bytes.fromhex(re.search(r"--bg:#([0-9a-f]{6})", read(KIT / "index.html")).group(1))
        blank = colour * (1920 * 1080)
        for shot in (False, True):
            with self.subTest(shot3d=shot):
                self.assertTrue(self.empty_stage(ambient=False, shot=shot) == blank, "the engine painted something")

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_ambient_brings_the_glows_grid_and_vignette_back(self):
        plain, with_shot = (self.empty_stage(ambient=True, shot=shot) for shot in (False, True))
        colour = bytes.fromhex(re.search(r"--bg:#([0-9a-f]{6})", read(KIT / "index.html")).group(1))
        self.assertGreater(len({plain[i:i + 3] for i in range(0, len(plain), 3)}), 100)
        self.assertLess(sum(plain[-3:]), sum(colour))
        self.assertFalse(plain == with_shot, "no glow behind the 3D shot")

    def test_film_writes_every_frame(self):
        r = self.render("film", "frames", "4")
        self.assertEqual(r.returncode, 0, r.stderr)
        total = vo_words()["lines"][-1]["line_end"] + 3.6
        frames = sorted(p.name for p in (self.project / "frames").iterdir())
        self.assertEqual(frames, [f"{i:05d}.jpg" for i in range(-int(-total * 30 // 1))] + ["voice.sha256"])
        self.assertEqual((self.project / "frames" / "voice.sha256").read_text(),
                         hashlib.sha256(self.words.read_bytes()).hexdigest())
        self.assertEqual(self.render("film", "frames", "4").returncode, 0)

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


@unittest.skipUnless(shutil.which("node"), "needs node")
class RenderRefusals(unittest.TestCase):
    """Refused before a browser starts, so a stub stands in for Playwright."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        shutil.copytree(KIT, self.project / "timeline")
        (self.project / "scripts").mkdir()
        shutil.copy(ROOT / "assets" / "scripts" / "chromium_launch.mjs", self.project / "scripts")
        (self.project / ".build").mkdir()
        (self.project / ".build" / "vo-words.json").write_text(json.dumps(vo_words()), encoding="utf-8")
        stub = self.project / "node_modules" / "playwright"
        stub.mkdir(parents=True)
        (stub / "package.json").write_text('{"name": "playwright", "type": "module", "main": "i.js"}')
        (stub / "i.js").write_text(
            "export const chromium = { launch: async () => { throw new Error('stub browser'); } };")

    def film(self, *args):
        return subprocess.run(["node", "timeline/render.mjs", "film", *args], cwd=self.project,
                              capture_output=True, text=True, timeout=60)

    def test_a_file_in_place_of_the_folder_is_kept(self):
        target = self.project / "final.mp4"
        target.write_bytes(b"mine")
        self.assertEqual(self.film("final.mp4").returncode, 1)
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_bytes(), b"mine")

    def test_a_bad_worker_count_is_refused_before_the_folder_is_emptied(self):
        frame = self.project / "frames" / "00000.jpg"
        frame.parent.mkdir()
        for workers in ("-1", "0", "abc", "1.5"):
            frame.write_bytes(b"old")
            r = self.film("frames", workers)
            self.assertEqual(r.returncode, 1)
            self.assertIn("workers", r.stderr)
            self.assertTrue(frame.exists(), workers)

    def test_a_failed_film_leaves_no_voice_mark(self):
        r = self.film("frames")
        self.assertIn("stub browser", r.stderr)
        self.assertFalse((self.project / "frames" / "voice.sha256").exists())


@unittest.skipUnless(BASH and shutil.which("ffmpeg"), "needs bash and ffmpeg")
class Finish(unittest.TestCase):
    VOICE = {"provider": "edge-tts", "leading_silence": 0.2}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        shutil.copytree(KIT, self.project / "timeline")
        shutil.copytree(ROOT / "assets" / "scripts", self.project / "scripts",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.build = self.project / ".build"
        self.build.mkdir()
        self.frames = self.project / "frames"
        self.frames.mkdir()
        self.ffmpeg("-f", "lavfi", "-i", "color=c=navy:s=64x36:r=30:d=4", "-start_number", "0",
                    str(self.frames / "%05d.jpg"))
        self.ffmpeg("-f", "lavfi", "-i", "sine=frequency=300:duration=3", str(self.build / "vo.mp3"))
        self.brand = {"voice": self.VOICE, "music": {"mode": "none"}, "scenes": {"sequence": [
            {"type": "html_mockup", "source": "mockups/a.html", "note": "One line.", "say": "One line."}]}}
        cfg = self.preview()
        words = {"lines": [{"text": "One line.", "line_start": 0.2, "line_end": 1.0, "words": [
            {"text": "One", "start": 0.2, "duration": 0.3}, {"text": "line.", "start": 0.6, "duration": 0.4}]}],
            "leading_offset": 0.2, "timing_sha": say_plan.timing_sha(cfg["voiceover"], cfg["voice"])}
        self.words = self.build / "vo-words.json"
        self.words.write_text(json.dumps(words), encoding="utf-8")
        (self.build / "scene-plan.json").write_text('{"scenes": [{"id": "a", "type": "title"}]}')
        self.mark()

    def ffmpeg(self, *args):
        subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)

    def edit(self, **brand):
        self.brand.update(brand)
        (self.project / "brand.yaml").write_text(json.dumps(self.brand), encoding="utf-8")

    def preview(self, **brand):
        """What `build.sh --preview` leaves for the current brand.yaml, without the voice."""
        self.edit(**brand)
        subprocess.run([sys.executable, "scripts/apply-brand.py"], cwd=self.project, check=True, capture_output=True)
        cfg = json.loads((self.build / "config.json").read_text(encoding="utf-8"))
        (self.build / "preview.json").write_text(json.dumps({"sha": say_plan.preview_sha(cfg)}), encoding="utf-8")
        return cfg

    def mark(self):
        (self.frames / "voice.sha256").write_text(hashlib.sha256(self.words.read_bytes()).hexdigest())

    def finish(self, **env):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("DEMO_") and k != "ELEVENLABS_API_KEY"}
        return subprocess.run([BASH, "timeline/finish.sh", "frames"], cwd=self.project, timeout=300,
                              env={**base, "PYTHON": sys.executable,
                                   "DEMO_SCENERY_HISTORY": str(self.project / "history.json"), **env}, capture_output=True, text=True)

    def encoded(self):
        return (self.build / "videos" / "final-rough.mp4").exists()

    def test_matching_voice_and_frames_make_a_film(self):
        r = self.finish()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.project / "videos" / "final-timeline.mp4").exists())

    def test_frames_of_another_voice_are_refused_whatever_their_date(self):
        words = json.loads(self.words.read_text(encoding="utf-8"))
        words["lines"][0]["words"][1]["start"] = 0.7
        self.words.write_text(json.dumps(words), encoding="utf-8")
        os.utime(self.words, (1, 1))
        r = self.finish()
        self.assertEqual(r.returncode, 1)
        self.assertIn("render the film again", r.stdout + r.stderr)
        self.assertFalse(self.encoded())

    def test_frames_of_an_unfinished_render_are_refused(self):
        (self.frames / "voice.sha256").unlink()
        self.assertEqual(self.finish().returncode, 1)
        self.assertFalse(self.encoded())

    def refused(self, *says, code=1, **env):
        r = self.finish(**env)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        for text in says:
            self.assertIn(text, r.stdout + r.stderr)
        self.assertFalse(self.encoded())
        self.assertFalse((self.project / "videos" / "final-timeline.mp4").exists())

    def test_a_script_or_world_the_storyboard_did_not_show_is_refused(self):
        scene = self.brand["scenes"]["sequence"][0]
        for change in ({"scenes": {"sequence": [{**scene, "say": "Another line."}]}},
                       {"world": {"place": "a harbour"}}):
            with self.subTest(change=change):
                approved = dict(self.brand)
                self.edit(**change)
                self.refused("bash scripts/build.sh --preview", "storyboard")
                self.brand = approved
        self.assertFalse((self.build / ".current").exists())

    def test_a_storyboard_older_than_the_compiled_world_is_refused(self):
        self.edit(world={"place": "a harbour"})
        subprocess.run([sys.executable, "scripts/apply-brand.py"], cwd=self.project, check=True, capture_output=True)
        self.refused("bash scripts/build.sh --preview")

    def test_a_film_without_a_storyboard_is_refused(self):
        (self.build / "preview.json").unlink()
        self.refused("bash scripts/build.sh --preview")

    def test_a_voice_made_for_another_script_is_refused(self):
        words = json.loads(self.words.read_text(encoding="utf-8"))
        words["timing_sha"] = "0" * 64
        self.words.write_text(json.dumps(words), encoding="utf-8")
        self.mark()
        self.refused("--preview", "the voice was made")

    def test_scripts_older_than_the_timeline_kit_are_refused_before_a_copy(self):
        for name in ("delivery.py", "scenery.py", "scenery_known.json"):
            (self.project / "scripts" / name).unlink()
        self.refused("update scripts/ too")
        self.assertFalse((self.build / "say_plan.py").exists())

    def test_an_unknown_quality_is_refused_before_the_encode(self):
        self.edit(output={"quality": "tiny"})
        self.refused("output.quality")

    def test_failing_encode_settings_stop_the_film(self):
        script = self.project / "scripts" / "delivery.py"
        script.write_text(read(script).replace("def main(argv):\n", "def main(argv):\n    sys.exit('no settings')\n"),
                          encoding="utf-8")
        self.refused("no settings")

    def probe(self, path, entries):
        return subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", entries,
                                        "-of", "csv=p=0", str(path)], text=True).split()

    def test_the_sound_is_encoded_once_at_the_quality_of_the_current_plan(self):
        self.ffmpeg("-f", "lavfi", "-i", "anoisesrc=d=3:a=0.3:seed=1", str(self.build / "vo.mp3"))
        rates = {}
        for quality in ("small", "high"):
            self.edit(output={"quality": quality})
            r = self.finish()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            film = self.project / "videos" / "final-timeline.mp4"
            sizes = [self.probe(f, "packet=size") for f in (self.build / "videos" / "final-with-audio.mp4", film)]
            self.assertEqual(*sizes)
            rates[quality] = int(self.probe(film, "stream=bit_rate")[0])
        self.assertLess(rates["small"], rates["high"])

    def test_reused_scenery_is_refused_until_the_plan_says_why(self):
        shots = self.project / "timeline" / "shots"
        shots.mkdir(exist_ok=True)
        (shots / "yard.py").write_text(OLD_SET, encoding="utf-8")
        r = self.finish()
        self.assertEqual(r.returncode, 1)
        self.assertIn("reused scenery: timeline/shots/yard.py", r.stderr)
        self.assertFalse(self.encoded())
        self.preview(world={"place": "a yard", "reuse": "part two of a series"})
        r = self.finish()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        film = json.loads((self.project / "history.json").read_text(encoding="utf-8"))["films"][0]
        self.assertEqual(film["world"]["place"], "a yard")

    def test_paid_music_is_approved_before_the_encode(self):
        self.edit(music={"mode": "elevenlabs"})
        r = self.finish()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertFalse(self.encoded())
        code = re.search(r"APPROVAL CODE: ([0-9a-f]{8})", r.stdout).group(1)
        r = self.finish(DEMO_APPROVE_SPEND=code)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("no API key found", r.stderr)


if __name__ == "__main__":
    unittest.main()
