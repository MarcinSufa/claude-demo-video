"""The director film docs: the example file compiles, plans and fits with no
source file present, SKILL.md keeps the director order, and the new docs
carry no em or en dash."""
import importlib.util
import os
import re
import sys
import unittest

import yaml

ROOT = os.path.join(os.path.dirname(__file__), "..")
SCRIPTS = os.path.join(ROOT, "assets", "scripts")
sys.path.insert(0, SCRIPTS)

import say_plan as sp  # noqa: E402

EXAMPLE = os.path.join(ROOT, "assets", "director.example.yaml")
SKILL = os.path.join(ROOT, "SKILL.md")
DIRECTOR_DOC = os.path.join(ROOT, "references", "director.md")


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = _load("apply_brand_director_docs", "apply-brand.py")
ps = _load("plan_scenes_director_docs", "plan-scenes.py")


class DirectorDocs(unittest.TestCase):
    def test_example_file_goes_through_compile_plan_and_fit(self):
        with open(EXAMPLE, encoding="utf-8") as f:
            brand = yaml.safe_load(f)
        cfg = ab.runtime_config(brand, {"crossfade": "0.6"}, {})
        self.assertIs(cfg["director"], True)
        items = cfg["scenes"]["sequence"]
        plan = ps.resolve_sequence(items, None)
        self.assertEqual(len(plan), 6)
        lines = sp.estimate_lines(cfg["voiceover"], 115, 0.2, 0.0)
        lengths = sp.fit(lines, sp.scene_specs(items, 0.6), 0.6)
        self.assertEqual(sp.check_binding(lines, lengths, 0.6), [])
        self.assertTrue(all(isinstance(i, dict) and i.get("note") for i in items))

    def test_example_file_has_the_six_scenes_in_order(self):
        with open(EXAMPLE, encoding="utf-8") as f:
            brand = yaml.safe_load(f)
        items = brand["scenes"]["sequence"]
        self.assertEqual([(i["type"], i.get("card")) for i in items], [
            ("blender", None), ("html_mockup", "title"), ("html_mockup", "problem"),
            ("screen_recording", None), ("blender", None), ("html_mockup", "cta")])
        self.assertNotIn("say", items[1])
        self.assertEqual(items[1]["duration"], 2.5)
        self.assertIn("say", items[5])
        self.assertEqual(brand["music"], {"mode": "library", "style": "calm"})
        self.assertEqual(brand["voice"]["voice_id"], "en-US-AndrewNeural")

    def test_skill_names_every_command_and_keeps_the_order(self):
        with open(SKILL, encoding="utf-8") as f:
            s = f.read()
        i = [s.index(x) for x in ("Director film", "--preview", "storyboard.html")]
        self.assertEqual(i, sorted(i))
        self.assertIn("references/director.md", s)
        self.assertIsNone(re.search(r"--approve(?!-spend)", s), "the storyboard has no approve flag; only the spend gate does")

    def test_no_dashes_in_new_docs(self):
        for path in (DIRECTOR_DOC, EXAMPLE):
            with self.subTest(path=os.path.basename(path)):
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                self.assertNotIn("—", text)
                self.assertNotIn("–", text)


if __name__ == "__main__":
    unittest.main()
