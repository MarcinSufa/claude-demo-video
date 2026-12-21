"""render-blender.py: find Blender, build its command line, check the frame run,
and (when Blender and ffmpeg exist on this machine) render a tiny shot for real.

Run: python -m unittest discover -s tests
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts")


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rb = _load("render_blender", "render-blender.py")
BLENDER = rb.find_blender(os.environ, shutil.which, rb.glob.glob)

TINY_SHOT = '''
import os, sys
import bpy
argv = sys.argv[sys.argv.index("--") + 1:]
out, opts = argv[0], dict(zip(argv[1::2], argv[2::2]))
end = int(opts.get("--frames", 6))
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = int(opts["--pct"])
sc.render.image_settings.file_format = "PNG"
sc.frame_start, sc.frame_end = 1, end
cube = bpy.data.objects["Cube"]
cube.rotation_euler = (0, 0, 0); cube.keyframe_insert("rotation_euler", frame=1)
cube.rotation_euler = (0, 0, 3.14); cube.keyframe_insert("rotation_euler", frame=end)
if "--still" in opts:
    for f in (int(x) for x in opts["--still"].split(",")):
        sc.frame_set(f)
        sc.render.filepath = os.path.join(out, "s%04d.png" % f)
        bpy.ops.render.render(write_still=True)
else:
    sc.render.filepath = os.path.join(out, "f")
    bpy.ops.render.render(animation=True)
'''


class FindBlender(unittest.TestCase):
    def test_find_prefers_env_then_path_then_install_folder(self):
        self.assertEqual(rb.find_blender({"BLENDER": "X:/b.exe"}, lambda n: "P/blender", lambda p: []), "X:/b.exe")
        self.assertEqual(rb.find_blender({}, lambda n: "P/blender", lambda p: []), "P/blender")
        g = lambda p: ["C:/Program Files/Blender Foundation/Blender 4.2/blender.exe",
                       "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe"] if "Blender Foundation" in p else []
        self.assertIn("5.3", rb.find_blender({}, lambda n: None, g))
        self.assertIsNone(rb.find_blender({}, lambda n: None, lambda p: []))

    def test_newest_install_compares_versions_as_numbers(self):
        g = lambda p: ["C:/Program Files/Blender Foundation/Blender 4.10/blender.exe",
                       "C:/Program Files/Blender Foundation/Blender 4.9/blender.exe"] if "Blender Foundation" in p else []
        self.assertIn("4.10", rb.find_blender({}, lambda n: None, g))

    def test_macos_app_is_the_last_resort(self):
        mac = "/Applications/Blender.app/Contents/MacOS/Blender"
        self.assertEqual(rb.find_blender({}, lambda n: None, lambda p: [p] if p == mac else []), mac)


class BlenderCmd(unittest.TestCase):
    def test_cmd_fails_on_a_script_error_and_survives_a_windows_path(self):
        c = rb.blender_cmd("b", "C:\\kit\\", "C:\\p\\shots\\shot.py", "out", 150, 25, 16)
        self.assertEqual(c[c.index("--python-exit-code") + 1], "1")
        self.assertLess(c.index("--python-exit-code"), c.index("-P"))
        compile(c[c.index("--python-expr") + 1], "expr", "exec")
        self.assertEqual(c[c.index("--") + 1:], ["out", "--pct", "25", "--samples", "16", "--frames", "150"])

    def test_cmd_puts_the_kit_then_the_shot_folder_first_on_sys_path(self):
        c = rb.blender_cmd("b", "/kit", "/p/shots/shot.py", "out", None, 100, 48)
        ns = {}
        exec(c[c.index("--python-expr") + 1], ns)
        self.assertEqual(ns["sys"].path[:2], ["/kit", "/p/shots"])
        del ns["sys"].path[:2]
        self.assertEqual(c[:5], ["b", "-b", "--factory-startup", "--python-exit-code", "1"])
        self.assertEqual(c[c.index("-P") + 1], "/p/shots/shot.py")

    def test_no_frames_lets_the_shot_pick_its_length(self):
        c = rb.blender_cmd("b", "/kit", "/p/shot.py", "out", None, 100, 48)
        self.assertNotIn("--frames", c)
        self.assertNotIn("--still", c)

    def test_stills_are_joined_by_commas(self):
        c = rb.blender_cmd("b", "/kit", "/p/shot.py", "out", 300, 25, 48, stills=[60, 150])
        self.assertEqual(c[-2:], ["--still", "60,150"])

    def test_still_frame_is_the_middle_of_the_shot(self):
        self.assertEqual(rb.middle_frame(150), 75)
        self.assertEqual(rb.middle_frame(1), 1)
        self.assertEqual(rb.middle_frame(None), 1)


class MissingFrames(unittest.TestCase):
    def test_a_partial_or_empty_frame_run_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "f0001.png"), "wb") as f:
                f.write(b"0123456789")
            open(os.path.join(d, "f0002.png"), "wb").close()
            self.assertEqual(rb.missing_frames(d, 3), ["f0002.png", "f0003.png"])
            self.assertEqual(rb.missing_frames(d, None), ["f0002.png"])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(rb.missing_frames(d, None), ["f0001.png"])

    def test_a_gap_in_the_run_is_detected_without_frames(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("f0001.png", "f0003.png"):
                with open(os.path.join(d, n), "wb") as f:
                    f.write(b"x")
            self.assertEqual(rb.missing_frames(d, None), ["f0002.png"])


class EncodeCmd(unittest.TestCase):
    def test_encode_reads_the_numbered_frames_at_the_given_rate(self):
        c = rb.encode_cmd("/tmp/fr", 30, "videos/c1.mp4")
        self.assertEqual(c[c.index("-framerate") + 1], "30")
        self.assertEqual(c[c.index("-i") + 1], os.path.join("/tmp/fr", "f%04d.png"))
        self.assertEqual(c[c.index("-c:v") + 1], "libx264")
        self.assertEqual(c[c.index("-crf") + 1], "18")
        self.assertEqual(c[c.index("-pix_fmt") + 1], "yuv420p")
        self.assertEqual(c[-1], "videos/c1.mp4")


@unittest.skipUnless(BLENDER and shutil.which("ffprobe"), "needs Blender and ffmpeg")
class RealRender(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.shot = os.path.join(self.d, "shot.py")
        with open(self.shot, "w", encoding="utf-8") as f:
            f.write(TINY_SHOT)

    def _run(self, *args, entry):
        scene = os.path.join(self.d, "scene.json")
        with open(scene, "w", encoding="utf-8") as f:
            json.dump(entry, f)
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "render-blender.py"), *args],
                              cwd=self.d, capture_output=True, text=True,
                              env={**os.environ, "BLENDER": BLENDER, "DEMO_BLENDER_KIT": self.d})

    def _probe(self, path, entries):
        return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                               "-show_entries", f"stream={entries}", "-of", "csv=p=0", path],
                              capture_output=True, text=True).stdout.strip()

    def test_a_shot_renders_into_a_clip_of_exactly_its_frames(self):
        out = os.path.join(self.d, "c1.mp4")
        r = self._run("scene.json", out, entry={"script": self.shot, "samples": 1, "pct": 10, "frames": 12})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self._probe(out, "width,height,nb_read_frames"), "192,108,12")

    def test_still_writes_one_small_frame(self):
        out = os.path.join(self.d, "c1.jpg")
        r = self._run("--still", "scene.json", out, "--pct", "10",
                      entry={"script": self.shot, "samples": 1, "pct": 100, "frames": 12})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self._probe(out, "width,height"), "192,108")

    def test_a_failing_shot_fails_the_render_with_blenders_output(self):
        with open(self.shot, "a", encoding="utf-8") as f:
            f.write("\nraise RuntimeError('shot broke here')\n")
        out = os.path.join(self.d, "c1.mp4")
        r = self._run("scene.json", out, entry={"script": self.shot, "samples": 1, "pct": 10, "frames": 2})
        self.assertEqual(r.returncode, 1)
        self.assertIn("shot broke here", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
