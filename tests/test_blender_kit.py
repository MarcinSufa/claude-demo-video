"""assets/blender: the generic kit (dvkit.py) and the two example shots.

The Blender tests render for real and are skipped when Blender is not installed.
Run: python -m unittest discover -s tests
"""
import ast
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
KIT = os.path.join(ROOT, "assets", "blender")
EX = os.path.join(KIT, "examples")

_spec = importlib.util.spec_from_file_location("render_blender", os.path.join(ROOT, "assets", "scripts", "render-blender.py"))
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)
BLENDER = rb.find_blender(os.environ, shutil.which, rb.glob.glob)


def _imports(src):
    tree = ast.parse(src)
    return {n.names[0].name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)} | \
           {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}


class Sources(unittest.TestCase):
    def test_examples_are_short_and_import_only_the_kit(self):
        for name in ("problem.py", "verified.py"):
            with open(os.path.join(EX, name), encoding="utf-8") as f:
                src = f.read()
            self.assertLessEqual(len(src.splitlines()), 80, name)
            self.assertLessEqual(_imports(src), {"dvkit", "delivery_props", "bpy", "mathutils", "math", "random"}, name)

    def test_the_kit_knows_no_subject(self):
        with open(os.path.join(KIT, "dvkit.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertEqual(re.findall(r"truck|drum|plant|crane|island", src, re.IGNORECASE), [])


@unittest.skipUnless(BLENDER, "Blender not installed")
class Renders(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def _run(self, script, **kw):
        cmd = rb.blender_cmd(BLENDER, KIT, script, self.d, **kw)
        return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding="utf-8", errors="replace")

    def test_each_example_renders_one_small_still(self):
        for name in ("problem.py", "verified.py"):
            with self.subTest(name):
                r = self._run(os.path.join(EX, name), frames=30, pct=10, samples=4, stills=[15])
                self.assertEqual(r.returncode, 0, r.stdout[-2000:])
                still = os.path.join(self.d, "s0015.png")
                self.assertTrue(os.path.isfile(still), r.stdout[-2000:])
                self.assertGreater(os.path.getsize(still), 2000)
                os.remove(still)

    def test_frames_flag_sets_the_shot_length(self):
        r = self._run(os.path.join(EX, "verified.py"), frames=12, pct=10, samples=1)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:])
        self.assertEqual(rb.missing_frames(self.d, 12), [])
        self.assertFalse(os.path.exists(os.path.join(self.d, "f0013.png")))

    def test_a_shot_that_raises_fails_the_render(self):
        shot = os.path.join(self.d, "broken.py")
        with open(shot, "w", encoding="utf-8") as f:
            f.write('raise RuntimeError("x")\n')
        r = self._run(shot, frames=2, pct=10, samples=1)
        self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
