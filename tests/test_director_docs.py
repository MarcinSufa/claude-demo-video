"""The director film docs: the example file compiles, plans and fits with no
source file present, SKILL.md keeps the director order, and the new docs
carry no em or en dash."""
import glob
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
EXAMPLE_60 = os.path.join(ROOT, "assets", "director.60s.example.yaml")
SCRIPT_DOC = os.path.join(ROOT, "references", "script-writing.md")
SKILL = os.path.join(ROOT, "SKILL.md")
DIRECTOR_DOC = os.path.join(ROOT, "references", "director.md")


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = _load("apply_brand_director_docs", "apply-brand.py")
ps = _load("plan_scenes_director_docs", "plan-scenes.py")
drp = _load("dry_run_plan_director_docs", "dry-run-plan.py")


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

    def test_script_writing_names_the_beats_and_the_five_questions(self):
        with open(SCRIPT_DOC, encoding="utf-8") as f:
            doc = f.read()
        beats = [doc.index(f"**{b}**") for b in ("Hook", "Problem", "Solution", "Proof", "Close")]
        self.assertEqual(beats, sorted(beats))
        for question in ("Who watches it, and where", "What should they do after watching",
                         "How long", "The one thing the viewer must remember", "What real material exists"):
            self.assertIn(question, doc)
        for anchor in ("2.5 spoken words per second", "140 words", "under 20 words", "--plan"):
            self.assertIn(anchor, doc)

    def test_skill_director_film_links_script_writing(self):
        with open(SKILL, encoding="utf-8") as f:
            s = f.read()
        director = s[s.index("## Director film"):s.index("## Prerequisites")]
        self.assertIn("references/script-writing.md", director)
        self.assertIn("What should they do after watching", director)
        refs = s[s.index("## References"):]
        self.assertIn("`references/script-writing.md`", refs)

    def test_60s_example_has_eight_scenes_near_60_seconds_and_a_clean_lint(self):
        with open(EXAMPLE_60, encoding="utf-8") as f:
            brand = yaml.safe_load(f)
        cfg = ab.runtime_config(brand, {"crossfade": "0.6"}, {})
        self.assertIs(cfg["director"], True)
        items = cfg["scenes"]["sequence"]
        plan = ps.resolve_sequence(items, None)
        self.assertEqual(len(plan), 8)
        words = sum(len(v["text"].split()) for v in cfg["voiceover"])
        self.assertLessEqual(abs(words - 140) / 140, sp.TARGET_TOLERANCE, words)
        # 175 wpm and 0.5 s per line: what make-vo.py measures for an Edge TTS voice at +0%,
        # where --plan's uncalibrated 115 wpm reads a 140-word script as about 78 s.
        lengths, source = drp.director_lengths(cfg, plan, None, 175, 0.2, 0.5)
        self.assertEqual(source, "estimated")
        total = sum(lengths) - 0.6 * (len(lengths) - 1)
        self.assertLessEqual(abs(total - 60) / 60, sp.TARGET_TOLERANCE, total)
        lines = sp.estimate_lines(cfg["voiceover"], 175, 0.2, 0.5)
        self.assertEqual(sp.check_binding(lines, lengths, 0.6), [])
        windows = sp.timing_util.scene_ownership(sp.timing_util.scene_spans(lengths, 1.0, 0.6), 0.6)
        owned = [w["end"] - w["start"] for w in windows]
        self.assertEqual(sp.lint(items, lines, owned, brand["project"]["target_seconds"], measured=False),
                         [(None, "pace is estimated: run --preview for measured pace")])

    def test_the_docs_do_not_hand_out_scenery_or_limit_3d(self):
        docs = [SKILL, EXAMPLE, EXAMPLE_60] + sorted(glob.glob(os.path.join(ROOT, "references", "*.md")))
        for path in docs:
            with self.subTest(path=os.path.basename(path)), open(path, encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"delivery_props|problem\.py|verified\.py|(?i:at most (2|two) shots)"
                                              r"|(?i:copy (an example|it and replace|`?blender/examples))")

    def test_the_docs_do_not_rank_pictures_or_promise_one_look(self):
        docs = [SKILL, os.path.join(ROOT, "README.md")] + sorted(glob.glob(os.path.join(ROOT, "references", "*.md")))
        for path in docs:
            with self.subTest(path=os.path.basename(path)), open(path, encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"(?i:first that fits:|in the polished aesthetic|produced look"
                                              r"|avoid pure (black|white)|grain,\s+noise and constant motion)")

    def test_the_example_world_is_complete(self):
        with open(EXAMPLE, encoding="utf-8") as f:
            brand = yaml.safe_load(f)
        world = ab.runtime_config(brand, {"crossfade": "0.6"}, {})["world"]
        self.assertEqual(set(world), {"place", "hero", "props", "palette", "why"})

    def test_no_dashes_in_new_docs(self):
        for path in (DIRECTOR_DOC, EXAMPLE, EXAMPLE_60, SCRIPT_DOC, SKILL):
            with self.subTest(path=os.path.basename(path)):
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                self.assertNotIn("—", text)
                self.assertNotIn("–", text)


if __name__ == "__main__":
    unittest.main()
