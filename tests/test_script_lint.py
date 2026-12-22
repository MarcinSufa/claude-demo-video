"""say_plan.lint checks a director script before the voice is made, and the
word anchors (marks and words) resolve a line's word to its measured time."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts")
sys.path.insert(0, SCRIPTS)
import say_plan as sp  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ms = _load("make_storyboard_lint", "make-storyboard.py")
drp = _load("dry_run_plan_lint", "dry-run-plan.py")


def line(scene, text, start, end):
    return {"scene": scene, "text": text, "line_start": start, "line_end": end}


class Lint(unittest.TestCase):
    def test_silent_scene_over_limit(self):
        items = [{"type": "html_mockup", "note": "map"}]
        self.assertIn((0, "silent for 3.0 s"), sp.lint(items, [], [3.0]))

    def test_endcards_may_be_silent(self):
        self.assertEqual([], sp.lint([{"type": "endcards"}], [], [6.0]))
        self.assertEqual([], sp.lint(["endcards"], [], [6.0]))

    def test_fast_only_on_measured_lines(self):
        items = [{"type": "html_mockup", "say": "one two three four five six seven", "note": "one two"}]
        lines = [line(0, items[0]["say"], 0.0, 2.0)]
        self.assertIn((0, "fast: 3.5 words per second"), sp.lint(items, lines, [3.0]))
        est = sp.lint(items, lines, [3.0], measured=False)
        self.assertFalse(any("fast" in m for _, m in est))
        self.assertIn((None, "pace is estimated: run --preview for measured pace"), est)

    def test_missing_note_but_card_fields_count(self):
        self.assertIn((0, "no note: say what is on screen"),
                      sp.lint([{"type": "html_mockup", "say": "hello"}], [line(0, "hello", 0, 1)], [2.0]))
        card = {"type": "html_mockup", "card": "metric", "source": "card-1.html", "say": "Orders land fast.",
                "fields": {"label": "orders land", "before": {"value": "4 min", "caption": "by hand"},
                           "after": {"value": "4 s", "caption": "with the app"}}}
        out = sp.lint([card], [line(0, card["say"], 0, 2)], [3.0])
        self.assertFalse(any("no note" in m or "share no word" in m for _, m in out), out)

    def test_line_not_matching_picture(self):
        items = [{"type": "html_mockup", "say": "Drivers see the route.", "note": "pricing table"}]
        msgs = [m for _, m in sp.lint(items, [line(0, items[0]["say"], 0, 2)], [3.0])]
        self.assertIn("line and note share no word: check the picture", msgs)

    def test_stem_match_is_enough(self):
        items = [{"type": "html_mockup", "say": "Routes update live.", "note": "the route map"}]
        self.assertFalse(any("share no word" in m for _, m in sp.lint(items, [line(0, items[0]["say"], 0, 2)], [3.0])))

    def test_long_line_and_target(self):
        words = " ".join(["word"] * 21)
        items = [{"type": "html_mockup", "say": words, "note": "word"}]
        out = sp.lint(items, [line(0, words, 0, 9)], [10.0], target_seconds=60)
        self.assertIn((0, "long line: 21 words"), out)
        self.assertIn((None, "film is 10.0 s, target 60 s"), out)
        est = sp.lint(items, [line(0, words, 0, 9)], [10.0], target_seconds=60, measured=False)
        self.assertIn((None, "film is 10.0 s, target 60 s (estimated)"), est)

    def test_long_scene_and_target_within_tolerance(self):
        items = [{"type": "html_mockup", "say": "The route map.", "note": "route map"}]
        out = sp.lint(items, [line(0, items[0]["say"], 0, 1.5)], [13.0], target_seconds=14)
        self.assertEqual([(0, "long: 13.0 s")], out)
        est = sp.lint(items, [line(0, items[0]["say"], 0, 1.5)], [13.0], target_seconds=14, measured=False)
        self.assertIn((0, "long: 13.0 s (estimated)"), est)

    def test_clean_script_has_no_messages(self):
        items = [{"type": "html_mockup", "say": "Every order lands on the map.", "note": "orders on a map"},
                 {"type": "html_mockup", "card": "title", "duration": 2.5, "fields": {"title": "One map"}},
                 "endcards"]
        lines = [line(0, items[0]["say"], 0.2, 2.4)]
        self.assertEqual([], sp.lint(items, lines, [3.0, 2.0, 10.0], target_seconds=15))


class OneRuleSet(unittest.TestCase):
    """The storyboard and --plan print the same lint for the same scene."""

    SEQ = [{"type": "html_mockup", "source": "a.html", "say": "Drivers see the route.", "note": "pricing table"},
           {"type": "html_mockup", "source": "t.html", "duration": 3.0}]

    def test_storyboard_flags_are_the_lint_of_the_scene(self):
        plan = [{"id": "s1", "type": "html_mockup", "fit_duration": 4.0, "fit": "trim"},
                {"id": "s2", "type": "html_mockup", "fit_duration": 3.0, "fit": "trim"}]
        lines = [line(0, "Drivers see the route.", 0.2, 1.0)]
        rows = ms.scene_rows(plan, self.SEQ, lines, 0.6)
        owned = [r["end"] - r["start"] for r in rows]
        lint = sp.lint(self.SEQ, lines, owned)
        for i, row in enumerate(rows):
            self.assertEqual(row["flags"], [m for k, m in lint if k == i])
        self.assertIn("line and note share no word: check the picture", rows[0]["flags"])
        self.assertIn("fast: 5.0 words per second", rows[0]["flags"])
        self.assertIn("no note: say what is on screen", rows[1]["flags"])

    def test_plan_prints_the_lint_with_scene_numbers_and_the_estimate_hint(self):
        voiceover = sp.voiceover_from_scenes(self.SEQ, 0.6)
        cfg = {"director": True, "voiceover": voiceover, "voice": {"voice_id": "v", "rate": "+0%"},
               "subs": {"speedup": "1.0", "crossfade": "0.6"}, "scenes": {"sequence": self.SEQ, "speedup": 1.0},
               "project": {"target_seconds": 60}}
        plan = [{"id": "s1", "type": "html_mockup"}, {"id": "s2", "type": "html_mockup", "duration": 3.0}]
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                with open("config.json", "w", encoding="utf-8") as f:
                    json.dump(cfg, f)
                with open("scene-plan.json", "w", encoding="utf-8") as f:
                    json.dump({"scenes": plan}, f)
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    rc = drp.main()
            finally:
                os.chdir(cwd)
        text = out.getvalue()
        self.assertEqual(rc, 0, text)
        self.assertIn("  lint:\n", text)
        self.assertIn("    scene 1: line and note share no word: check the picture", text)
        self.assertIn("    scene 2: no note: say what is on screen", text)
        self.assertIn("    film: pace is estimated: run --preview for measured pace", text)
        self.assertRegex(text, r"    film: film is \d+\.\d s, target 60 s \(estimated\)")
        self.assertNotIn("fast:", text)


class Anchors(unittest.TestCase):
    W = [{"text": w, "start": s} for w, s in [("Every", 1.0), ("order", 1.3), ("lands,", 1.6), ("order", 2.2)]]

    def test_marks_are_not_spoken(self):
        self.assertEqual(("Every order lands.", {"o": 1}), sp.strip_marks("Every {#o}order lands."))
        self.assertEqual(("Every order lands.", {"o": 1}), sp.strip_marks("Every {#o} order lands."))

    def test_text_without_marks_is_unchanged(self):
        self.assertEqual(("Two  spaces {stay}.", {}), sp.strip_marks("Two  spaces {stay}."))

    def test_duplicate_mark_fails(self):
        with self.assertRaises(ValueError):
            sp.strip_marks("{#a}one {#a}two")

    def test_mark_with_no_word_after_fails(self):
        with self.assertRaises(ValueError):
            sp.strip_marks("one two {#end}")

    def test_voice_speaks_the_line_without_marks(self):
        vo = sp.voiceover_from_scenes([{"type": "html_mockup", "say": "Every {#o}order lands."}], 0.6)
        self.assertEqual("Every order lands.", vo[0]["text"])

    def test_duplicate_mark_in_say_names_the_scene(self):
        with self.assertRaisesRegex(ValueError, "scene 2"):
            sp.voiceover_from_scenes([{"type": "html_mockup", "say": "One."},
                                      {"type": "html_mockup", "say": "{#a}one {#a}two"}], 0.6)

    def test_word_first_then_nth_and_offset(self):
        t = "Every order lands, order"
        self.assertEqual(1.3, sp.anchor_time(t, self.W, {"word": "Order"}, 2))
        self.assertEqual(2.2, sp.anchor_time(t, self.W, {"word": "order", "nth": 2}, 2))
        self.assertAlmostEqual(1.4, sp.anchor_time(t, self.W, {"word": "lands", "offset": -0.2}, 2))

    def test_mark_resolves_to_its_word(self):
        t = "Every order lands, {#second}order"
        self.assertEqual(2.2, sp.anchor_time(t, self.W, {"mark": "second"}, 2))

    def test_missing_anchor_names_scene(self):
        with self.assertRaisesRegex(ValueError, "scene 3.*'route'"):
            sp.anchor_time("Every order lands", self.W[:3], {"word": "route"}, 3)
        with self.assertRaisesRegex(ValueError, "scene 3.*'gone'"):
            sp.anchor_time("Every order lands", self.W[:3], {"mark": "gone"}, 3)
        with self.assertRaisesRegex(ValueError, "scene 3.*'order'"):
            sp.anchor_time("Every order lands", self.W[:3], {"word": "order", "nth": 2}, 3)


if __name__ == "__main__":
    unittest.main()
