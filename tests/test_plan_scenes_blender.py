"""plan-scenes.py turns a blender scene into a plan entry: the shot script by
absolute path, the render defaults, and no corner mascot."""
import importlib.util
import os
import unittest
from unittest import mock


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts", filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ps = _load("plan_scenes", "plan-scenes.py")


class BlenderEntry(unittest.TestCase):
    def test_blender_entry_no_mascot_and_no_file_check(self):
        with mock.patch.dict(os.environ, {"DEMO_ROOT": "/proj"}):
            [e] = ps.custom_arc([{"type": "blender", "script": "shots/nope.py"}])
        self.assertEqual(e["type"], "blender")
        self.assertEqual(e["mp4"], "videos/c1.mp4")
        self.assertEqual(e["samples"], 48)
        self.assertEqual(e["pct"], 100)
        self.assertTrue(os.path.isabs(e["script"]))
        self.assertTrue(e["script"].endswith("/proj/shots/nope.py"))
        stub = ps.mascot_stub({"enabled": True}, e, None)
        self.assertFalse(stub["enabled"])

    def test_relative_script_without_a_project_root_is_made_absolute(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DEMO_ROOT", None)
            [e] = ps.custom_arc([{"type": "blender", "script": "shots/a.py", "samples": 8, "pct": 25}])
        self.assertEqual(e["script"], os.path.abspath("shots/a.py").replace("\\", "/"))
        self.assertEqual((e["samples"], e["pct"]), (8, 25))

    def test_a_scene_override_cannot_turn_the_corner_mascot_on(self):
        [e] = ps.custom_arc([{"type": "blender", "script": "/s/a.py", "mascot": {"enabled": True}}])
        self.assertFalse(ps.mascot_stub({"enabled": True}, e, e.pop("_mascot_override"))["enabled"])


if __name__ == "__main__":
    unittest.main()
