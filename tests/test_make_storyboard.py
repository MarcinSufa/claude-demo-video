"""make-storyboard.py turns the fitted plan and the measured voice into scene rows
with flags, and the rows into one self-contained storyboard page."""
import importlib.util
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "assets", "scripts"))

_PATH = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts", "make-storyboard.py")
_spec = importlib.util.spec_from_file_location("make_storyboard", _PATH)
ms = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ms)

PLAN = [{"id": "s1", "type": "blender", "fit_duration": 4.3, "fit": "trim"},
        {"id": "s2", "type": "html_mockup", "fit_duration": 4.0, "duration": 4.0, "fit": "trim"},
        {"id": "s3", "type": "html_mockup", "fit_duration": 14.2, "fit": "trim"}]
ITEMS = [{"type": "blender", "script": "shots/problem.py", "note": "two trucks arrive", "say": "..."},
         {"type": "html_mockup", "source": "mockups/title.html", "duration": 4.0, "note": "title card"},
         {"type": "html_mockup", "source": "mockups/t.html", "say": "...", "note": "Zażółć gęślą jaźń on a page"}]
LINES = [{"scene": 0, "line_start": 0.2, "line_end": 3.4,
          "text": "One order, two mixes. The app plans two trucks. The customer wants one. Nobody noticed it."},
         {"scene": 2, "line_start": 7.7, "line_end": 9.7, "text": "Zażółć gęślą jaźń."}]


class SceneRows(unittest.TestCase):
    def test_rows_carry_owned_times_lines_notes_and_flags(self):
        r = ms.scene_rows(PLAN, ITEMS, LINES, 0.6)
        self.assertEqual([(x["id"], x["ref"]) for x in r],
                         [("s1", "shots/problem.py"), ("s2", "mockups/title.html"), ("s3", "mockups/t.html")])
        self.assertEqual(r[0]["note"], "two trucks arrive")
        self.assertEqual(r[0]["flags"], ["fast: 5.0 words per second"])
        self.assertEqual(r[1]["flags"], ["silent for 3.4 s"])
        self.assertEqual(r[2]["flags"], ["long: 13.9 s"])

    def test_rows_hold_the_owned_window_the_lines_and_their_pace(self):
        r = ms.scene_rows(PLAN, ITEMS, LINES, 0.6)
        self.assertEqual([(round(x["start"], 2), round(x["end"], 2)) for x in r],
                         [(0.0, 4.0), (4.0, 7.4), (7.4, 21.3)])
        self.assertEqual(r[2]["lines"], ["Zażółć gęślą jaźń."])
        self.assertAlmostEqual(r[0]["wps"], 5.0)
        self.assertIsNone(r[1]["wps"])
        self.assertEqual(r[1]["lines"], [])

    def test_endcards_are_never_flagged_silent(self):
        r = ms.scene_rows([PLAN[0], {"id": "s2", "type": "endcards", "fit_duration": 15.0, "fit": "trim"}],
                          [ITEMS[0], "endcards"], LINES[:1], 0.6)
        self.assertEqual(r[1]["ref"], "endcards")
        self.assertEqual(r[1]["flags"], ["long: 14.7 s"])

    def test_missing_sources_and_bad_retimes_are_flags_not_errors(self):
        plan = [{"id": "s1", "type": "screen_recording", "fit_duration": 4.0, "fit": "speed"}, PLAN[2]]
        items = [{"type": "screen_recording", "source": "footage/flow.mp4", "say": "...", "note": "the app flow"}, ITEMS[2]]
        lines = [{"scene": 0, "line_start": 0.2, "line_end": 2.2, "text": "Here is the flow."},
                 {**LINES[1], "scene": 1}]
        info = {"s1": {"missing": False, "seconds": 20.0}, "s3": {"missing": True, "seconds": None}}
        r = ms.scene_rows(plan, items, lines, 0.6, info)
        self.assertEqual(r[0]["flags"], ["retime: 20.0 s recording into 4.0 s (5.0x), limit 0.5x to 4.0x"])
        self.assertIn("missing: mockups/t.html", r[1]["flags"])

    def test_a_card_scene_shows_its_card_name_and_is_never_missing(self):
        items = [ITEMS[0], {"type": "html_mockup", "source": "card-2.html", "card": "metric", "duration": 4.0}, ITEMS[2]]
        with tempfile.TemporaryDirectory() as root:
            info = ms.source_info(PLAN, items, root)
        r = ms.scene_rows(PLAN, items, LINES, 0.6, info)
        self.assertEqual(r[1]["ref"], "card: metric")
        self.assertNotIn("missing", " ".join(r[1]["flags"]))
        self.assertIn("missing: mockups/t.html", r[2]["flags"])

    def test_a_retime_inside_the_limits_is_not_flagged(self):
        plan = [{"id": "s1", "type": "screen_recording", "fit_duration": 4.0, "fit": "speed"}, PLAN[2]]
        items = [{"type": "screen_recording", "source": "footage/flow.mp4", "say": "...", "note": "the app flow"}, ITEMS[2]]
        lines = [{"scene": 0, "line_start": 0.2, "line_end": 2.2, "text": "Here is the flow."}]
        r = ms.scene_rows(plan, items, lines, 0.6, {"s1": {"missing": False, "seconds": 6.0}})
        self.assertEqual(r[0]["flags"], [])


class BuildHtml(unittest.TestCase):
    def test_html_is_self_contained_and_keeps_non_ascii(self):
        html = ms.build_html(ms.scene_rows(PLAN, ITEMS, LINES, 0.6), {"s1": "QUJD"}, "QUJD", "Demo", 60, 0.2)
        for needle in ('<meta charset="utf-8">', 'id="s1"', 'id="s3"', "Zażółć gęślą jaźń.", "two trucks arrive",
                       "data:audio/mpeg;base64,QUJD", "leadingOffset = 0.2"):
            self.assertIn(needle, html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)

    def test_scene_without_a_still_gets_a_placeholder(self):
        html = ms.build_html(ms.scene_rows(PLAN, ITEMS, LINES, 0.6), {}, "QUJD", "Demo", None, 0.2)
        self.assertIn("shots/problem.py", html)
        self.assertIn("placeholder", html)

    def test_text_from_the_film_file_is_escaped(self):
        items = [dict(ITEMS[0], note="<script>alert(1)</script>"), ITEMS[1], ITEMS[2]]
        html = ms.build_html(ms.scene_rows(PLAN, items, LINES, 0.6), {}, "QUJD", "A & B", None, 0.2)
        self.assertNotIn("<script>alert(1)", html)
        self.assertIn("&lt;script&gt;alert(1)", html)
        self.assertIn("A &amp; B", html)

    def test_the_world_and_the_film_flags_stand_above_the_scenes_escaped(self):
        rows = ms.scene_rows(PLAN, ITEMS, LINES, 0.6)
        world = {"place": "a <b>harbour</b>", "hero": "a lighthouse", "props": ["buoy", "rope & hook"],
                 "why": "it is about the way in", "reuse": "part two"}
        page = ms.build_html(rows, {}, "QUJD", "Demo", None, 0.2, world, ["world: is missing palette"])
        for text in ("a &lt;b&gt;harbour&lt;/b&gt;", "buoy, rope &amp; hook", "part two", "world: is missing palette"):
            self.assertIn(text, page)
        self.assertLess(page.index("a lighthouse"), page.index('<section id="s1"'))
        self.assertEqual(ms.build_html(rows, {}, "QUJD", "Demo", None, 0.2),
                         ms.build_html(rows, {}, "QUJD", "Demo", None, 0.2, {}, []))


if __name__ == "__main__":
    unittest.main()
