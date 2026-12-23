"""assets/blender: the generic kit (dvkit.py) and the examples of the shot contract.

The Blender tests render for real and are skipped when Blender is not installed.
Run: python -m unittest discover -s tests
"""
import ast
import glob
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
KIT = os.path.join(ROOT, "assets", "blender")
EXAMPLES = sorted(glob.glob(os.path.join(KIT, "examples", "*.py")))
SUBJECT = re.compile(
    r"truck|drum|crane|island|vehicle|robot|mascot|grass|silo|asphalt|scaffold|concrete|building|house|"
    r"(?<!node_)(?<![a-z])(plants?|trees?|roads?|cars?|bots?|people|persons?|rocks?|soil|leaf|leaves|cab|city|cities|street|"
    r"river|mountains?|clouds?|animals?|badge)(?![a-z])", re.IGNORECASE)

_spec = importlib.util.spec_from_file_location("render_blender", os.path.join(ROOT, "assets", "scripts", "render-blender.py"))
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)
BLENDER = rb.find_blender(os.environ, shutil.which, rb.glob.glob)


def _imports(src):
    tree = ast.parse(src)
    return {n.names[0].name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)} | \
           {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}


KIT_SHOT = """
import bpy
import dvkit as k

k.reset(30, 40)
sc = bpy.context.scene
ob = k.box((1, 1, 1), (0, 0, 0), k.mat('m', '#808080'))
k.pop(ob, 10, 20)
sizes = {}
for f in (1, 10, 16, 20, 40):
    sc.frame_set(f)
    sizes[f] = round(ob.scale.x, 3)
assert sizes[1] == sizes[10] == 0 and sizes[16] > 1 and sizes[20] == sizes[40] == 1, sizes

glass = k.mat('glass', '#ffffff', inputs={'Transmission Weight': 1.0})
assert glass.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value == 1
assert k.box((1, 1, 1), (0, 0, 0), glass, segments=6).modifiers['bevel'].segments == 6
for kind in ('SUN', 'AREA', 'POINT', 'SPOT'):
    k.light(kind, (0, 0, 5), (0, 0, 0), 10, '#ffffff', 0.5)
k.world('#808080', strength=0.3)
assert abs(sc.world.node_tree.nodes['Background'].inputs['Strength'].default_value - 0.3) < 1e-6
flat = k.label('x', (0, 0, 0), m=glass, face_camera=False)
assert flat.data.materials[0] == glass and not flat.constraints
k.orbit_camera((0, 0, 0), (0, -9, 3), 40, 0, 10, 40)

args = k.parse_args()
args.still = [1]
r, view = sc.render, sc.view_settings
k.render(args, 40)
assert r.engine.startswith('BLENDER_EEVEE') and (r.resolution_x, r.resolution_y) == (1920, 1080)
assert view.view_transform == 'AgX' and 'Medium High Contrast' in view.look, view.look
view.view_transform = 'Standard'
k.render(args, 40, engine='CYCLES', size=(640, 800), view=None, look=None)
assert r.engine == 'CYCLES' and sc.cycles.samples == args.samples
assert (r.resolution_x, r.resolution_y) == (640, 800) and view.view_transform == 'Standard'
"""


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Sources(unittest.TestCase):
    def test_there_are_examples_to_check(self):
        self.assertTrue(EXAMPLES)

    def test_our_own_examples_stay_short_and_import_no_props(self):
        for path in EXAMPLES:
            with self.subTest(os.path.basename(path)):
                src = _read(path)
                self.assertLessEqual(len(src.splitlines()), 80)
                self.assertLessEqual(_imports(src), {"dvkit", "bpy", "mathutils", "math", "random", "argparse", "os", "sys"})

    def test_examples_say_what_they_show_and_that_they_set_no_style(self):
        for path in EXAMPLES:
            with self.subTest(os.path.basename(path)):
                doc = " ".join((ast.get_docstring(ast.parse(_read(path))) or "").split())
                self.assertTrue(doc.startswith("Shows: "), doc)
                self.assertIn("not a quality bar or a style to match", doc)
                self.assertIn("scenery is written per film", doc)

    def test_the_kit_and_the_examples_carry_no_subject(self):
        for path in [os.path.join(KIT, "dvkit.py"), *EXAMPLES]:
            with self.subTest(os.path.basename(path)):
                named = [m.group(0) for m in SUBJECT.finditer(os.path.basename(path) + "\n" + _read(path))]
                self.assertEqual(named, [])


@unittest.skipUnless(BLENDER, "Blender not installed")
class Renders(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def _run(self, script, kit=KIT, **kw):
        cmd = rb.blender_cmd(BLENDER, kit, script, self.d, **kw)
        return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding="utf-8", errors="replace")

    def _assert_renders_12_frames(self, script, kit=KIT):
        r = self._run(script, kit, frames=12, pct=10, samples=1)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:])
        self.assertEqual(rb.missing_frames(self.d, 12), [])
        self.assertFalse(os.path.exists(os.path.join(self.d, "f0013.png")))
        for name in os.listdir(self.d):
            if name.startswith("f0"):
                os.remove(os.path.join(self.d, name))

    def test_each_example_renders_one_small_still(self):
        for path in EXAMPLES:
            with self.subTest(os.path.basename(path)):
                r = self._run(path, frames=30, pct=10, samples=4, stills=[15])
                self.assertEqual(r.returncode, 0, r.stdout[-2000:])
                still = os.path.join(self.d, "s0015.png")
                self.assertTrue(os.path.isfile(still), r.stdout[-2000:])
                self.assertGreater(os.path.getsize(still), 2000)
                os.remove(still)

    def test_frames_flag_sets_the_shot_length(self):
        for path in EXAMPLES:
            with self.subTest(os.path.basename(path)):
                self._assert_renders_12_frames(path)

    def test_a_plain_bpy_shot_needs_no_kit(self):
        shot = os.path.join(KIT, "examples", "plain_bpy.py")
        self.assertNotIn("dvkit", _imports(_read(shot)))
        self._assert_renders_12_frames(shot, kit=os.path.join(self.d, "no-kit-here"))

    def test_kit_defaults_hold_and_every_look_setting_can_be_replaced(self):
        shot = os.path.join(self.d, "helpers.py")
        with open(shot, "w", encoding="utf-8") as f:
            f.write(KIT_SHOT)
        r = self._run(shot, frames=2, pct=10, samples=1)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:])

    def test_a_shot_that_raises_fails_the_render(self):
        shot = os.path.join(self.d, "broken.py")
        with open(shot, "w", encoding="utf-8") as f:
            f.write('raise RuntimeError("x")\n')
        r = self._run(shot, frames=2, pct=10, samples=1)
        self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
