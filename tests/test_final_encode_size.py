"""Files the user gets are small by default; clips between build steps keep full quality.

The framed film measured on two real films (52.6 s and 48.1 s, 1920x1080): CRF 18 + 192k audio
gave 4.8 MB and 2.4 MB; CRF 28 + 96k audio gave 1.8 MB and 1.2 MB with SSIM 0.997.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "assets" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import delivery  # noqa: E402

_spec = importlib.util.spec_from_file_location("apply_brand_output", SCRIPTS / "apply-brand.py")
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)

SMALL = "-c:v libx264 -preset slow -crf 26 -tune stillimage -pix_fmt yuv420p".split()
HIGH = "-c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p".split()


def node(expression, **env):
    code = f"import('{(SCRIPTS / 'delivery.mjs').as_uri()}').then(d => console.log(JSON.stringify({expression})))"
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True, env={**os.environ, **env})
    return json.loads(r.stdout) if r.returncode == 0 else r.stderr


class Settings(unittest.TestCase):
    def test_small_is_the_default_and_high_is_the_old_encode(self):
        self.assertEqual((delivery.video_args("small"), delivery.audio_args("small")), (SMALL, "-c:a aac -b:a 128k".split()))
        self.assertEqual((delivery.video_args("high"), delivery.audio_args("high")), (HIGH, "-c:a aac -b:a 192k".split()))
        self.assertEqual(delivery.quality({}), "small")
        self.assertEqual(delivery.quality({"output": {"quality": "high"}}), "high")

    def test_brand_yaml_output_is_checked(self):
        def cfg(**brand):
            return ab.runtime_config(brand, {"speedup": "1.2", "crossfade": "0.6"}, {})
        self.assertNotIn("output", cfg())
        self.assertEqual(cfg(output={"quality": "high"})["output"], {"quality": "high"})
        for output in ({"quality": "tiny"}, "high", {"quality": ["high"]}):
            with self.subTest(output=output), self.assertRaises(SystemExit) as e:
                cfg(output=output)
            self.assertIn("brand.yaml: output", str(e.exception))

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_node_uses_the_same_clip_settings(self):
        self.assertEqual(node("d.videoArgs('small')"), SMALL)
        self.assertEqual(node("d.videoArgs('high')"), HIGH)
        self.assertEqual(node("d.framedArgs('small')"), "-c:v libx264 -preset slow -crf 28 -pix_fmt yuv420p -c:a aac -b:a 96k".split())
        self.assertEqual(node("d.framedArgs('high')"), HIGH + "-c:a aac -b:a 192k".split())
        for value in ("'tiny'", "['small']", "null"):
            self.assertIn("quality must be one of", node(f"d.videoArgs({value})"), value)


PLAYWRIGHT_STUB = """import { copyFileSync } from 'node:fs';
import { join } from 'node:path';
const page = { goto: async () => {}, waitForTimeout: async () => {} };
export const chromium = { launch: async () => ({ close: async () => {}, newContext: async (o) => ({
  addInitScript: async () => {}, newPage: async () => page,
  close: async () => copyFileSync('in.webm', join(o.recordVideo.dir, 'a.webm')) }) }) };
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Focus(unittest.TestCase):
    CASES = [{}, {"speed": 1}, {"speed": 4}, {"speed": "2"}, {"speed": 0}, {"speed": -1}, {"speed": "fast"},
             {"speed": None}, {"speed": [2]}, {"speed": True}, {"zoom": None}, {"zoom": {}}, {"zoom": {"z": 1}},
             {"zoom": {"z": 0.5}}, {"zoom": {"z": 1.3}}, {"zoom": {"z": "1.3"}}, {"zoom": {"z": "big"}},
             {"zoom": {"z": None}}, {"zoom": 2}, {"zoom": [2]}, {"zoom": True}]

    def test_the_recorder_and_cut_clip_agree_on_what_needs_a_second_encode(self):
        spec = importlib.util.spec_from_file_location("cut_clip_focus", SCRIPTS / "cut-clip.py")
        cut_clip = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cut_clip)
        self.assertEqual(node(f"{json.dumps(self.CASES)}.map(e => d.needsCut([e]))"),
                         [cut_clip.has_work([e]) for e in self.CASES])

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_a_zoom_that_changes_nothing_still_gives_the_small_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in ("record-browser", "chromium_launch", "glow_check", "delivery", "paint_guard"):
                shutil.copy(SCRIPTS / f"{name}.mjs", d)
            stub = d / "node_modules" / "playwright"
            stub.mkdir(parents=True)
            (stub / "package.json").write_text('{"name": "playwright", "type": "module", "main": "i.js"}')
            (stub / "i.js").write_text(PLAYWRIGHT_STUB)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=2",
                            str(d / "in.webm")], check=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith("DEMO_")}
            for z, crf in ((1, b"crf=26.0"), (1.3, b"crf=18.0")):
                (d / "scene.json").write_text(json.dumps({
                    "url": "http://localhost", "output": "out.mp4", "trim_start_ms": 0, "settle_ms": 0, "tail_ms": 0,
                    "actions": [{"wait": 0.01, "zoom": {"z": z}}]}))
                r = subprocess.run(["node", "record-browser.mjs", "scene.json"], cwd=d, env=env,
                                   capture_output=True, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(crf, (d / "out.mp4").read_bytes())


class Pipeline(unittest.TestCase):
    def test_the_frame_is_composed_from_the_full_quality_film(self):
        source = (SCRIPTS / "record-frame.mjs").read_text(encoding="utf-8")
        self.assertIn("'-map', '1:a'", source)
        self.assertIn("'./videos/final-with-captions.mp4'", source)
        build = (SCRIPTS / "build.sh").read_text(encoding="utf-8")
        self.assertLess(build.index("node record-frame.mjs"), build.index('delivery.py" encode'))

    def test_clips_of_a_build_are_recorded_in_full_quality(self):
        source = (SCRIPTS / "build-scenes.sh").read_text(encoding="utf-8")
        self.assertLess(source.index("export DEMO_CLIP_QUALITY=high"), source.index("node record-browser.mjs"))


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Encode(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def clip(self, *args):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=640x360:r=30:d=2,noise=alls=12:allf=t", "-f", "lavfi", "-i", "sine=d=2", *args, "-pix_fmt", "yuv420p",
                        str(self.dir / "in.mp4")], check=True)

    def encode(self, config):
        (self.dir / "config.json").write_text(json.dumps(config), encoding="utf-8")
        return subprocess.run([sys.executable, str(SCRIPTS / "delivery.py"), "encode", "in.mp4", "out.mp4"],
                              cwd=self.dir, capture_output=True, text=True, env={**os.environ, "DEMO_CONFIG": "config.json"})

    def size(self, name):
        return (self.dir / name).stat().st_size

    def test_the_film_shrinks_and_its_size_is_printed(self):
        self.clip("-crf", "14")
        r = self.encode({})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(self.size("out.mp4"), self.size("in.mp4") * 0.7)
        self.assertRegex(r.stdout, r"out\.mp4: \d+\.\d MB")

    def test_a_file_that_would_grow_is_delivered_as_it_is(self):
        self.clip("-crf", "45", "-preset", "veryslow", "-b:a", "32k")
        self.encode({})
        self.assertEqual((self.dir / "out.mp4").read_bytes(), (self.dir / "in.mp4").read_bytes())

    def test_high_delivers_the_full_quality_film(self):
        self.clip("-crf", "14")
        self.encode({"output": {"quality": "high"}})
        self.assertEqual((self.dir / "out.mp4").read_bytes(), (self.dir / "in.mp4").read_bytes())

    def test_a_failure_while_the_film_is_written_keeps_the_last_film(self):
        self.clip("-crf", "14")
        out = self.dir / "out.mp4"
        out.write_bytes(b"the last film")

        def disk_full(args, **_):
            Path(args[-1]).write_bytes(b"half a film")
            return subprocess.CompletedProcess(args, 1)

        with mock.patch.object(delivery.subprocess, "run", disk_full), self.assertRaises(SystemExit):
            delivery.encode(str(self.dir / "in.mp4"), str(out), "small")
        self.assertEqual(out.read_bytes(), b"the last film")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["in.mp4", "out.mp4"])

    def test_a_missing_film_fails(self):
        self.assertNotEqual(self.encode({}).returncode, 0)

    def test_a_focused_quick_capture_is_encoded_once_with_the_settings_of_its_sidecar(self):
        self.clip("-crf", "14")
        meta = {"viewport": {"width": 640, "height": 360}, "events": [{"start": 0, "end": 1, "speed": 2}]}
        sizes = {}
        for crf in ("18", "40"):
            shutil.copy(self.dir / "in.mp4", self.dir / "clip.mp4")
            (self.dir / "clip.mp4.events.json").write_text(json.dumps({**meta, "encode": ["-c:v", "libx264", "-crf", crf]}))
            subprocess.run([sys.executable, str(SCRIPTS / "cut-clip.py"), "clip.mp4"], cwd=self.dir, check=True)
            sizes[crf] = self.size("clip.mp4")
        self.assertLess(sizes["40"], sizes["18"] / 2)


if __name__ == "__main__":
    unittest.main()
