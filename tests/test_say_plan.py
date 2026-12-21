"""Tests for say_plan.py, the pure timing core of director films.

Run: python -m unittest discover tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "assets", "scripts"))
import say_plan as sp  # noqa: E402


def M(src, **kw):
    return {"type": "html_mockup", "source": src, **kw}


SAY, SILENT = {"say": True, "duration": None}, {"say": False, "duration": 2.5}
SC4 = [SAY, SILENT, SAY, SAY]
L4 = [{"scene": 0, "text": "a", "line_start": 0.2, "line_end": 3.4},
      {"scene": 2, "text": "b", "line_start": 6.2, "line_end": 9.1},
      {"scene": 3, "text": "c", "line_start": 10.0, "line_end": 13.0}]

V = {"voice_id": "en-US-AndrewNeural", "rate": "+0%"}
A = [{"text": "One.", "pause_after": 0.5, "scene": 0}]


class VoiceoverFromScenes(unittest.TestCase):
    def test_no_say_returns_none(self):
        self.assertIsNone(sp.voiceover_from_scenes(["hero", M("a.html")], 0.6))

    def test_lines_in_scene_order_with_scene_index(self):
        vo = sp.voiceover_from_scenes([M("a.html", say=["One.", "Two."]), M("b.html", say="Three.", pause_after=0.8)], 0.6)
        self.assertEqual([(v["text"], v["pause_after"], v["scene"]) for v in vo],
                         [("One.", 0.35, 0), ("Two.", 0.5, 0), ("Three.", 0.8, 1)])

    def test_silent_scene_between_lines_extends_the_pause(self):
        vo = sp.voiceover_from_scenes([M("a.html", say="One."), M("t.html", duration=2.5), M("b.html", say="Two.")], 0.6)
        self.assertAlmostEqual(vo[0]["pause_after"], 0.5 + 1.9)

    def test_leading_silent_scene_puts_the_first_word_lead_after_the_takeover(self):
        for xf, want in ((0.6, 2.3), (1.0, 2.1)):
            vo = sp.voiceover_from_scenes([M("t.html", duration=2.5), M("a.html", say="One.")], xf, 0.2)
            self.assertEqual((vo[0]["text"], vo[0]["scene"]), ("", 0))
            self.assertAlmostEqual(vo[0]["pause_after"], want)

    def test_trailing_silent_scene_adds_no_silence(self):
        vo = sp.voiceover_from_scenes([M("a.html", say="One."), "endcards"], 0.6)
        self.assertAlmostEqual(vo[0]["pause_after"], 0.5)

    def test_errors_name_the_scene(self):
        for items, word in (
            ([M("a.html", say="x", duration=3)], "scene 1"),
            ([M("a.html", say="x", pause_after=0.1)], "scene 1"),
            ([M("a.html", say="x"), M("b.html")], "scene 2"),
            ([M("a.html", say="x"), M("b.html", duration=1.5), M("c.html", say="y")], "scene 2"),
        ):
            with self.assertRaises(ValueError) as e:
                sp.voiceover_from_scenes(items, 0.6)
            self.assertIn(word, str(e.exception))


class Fit(unittest.TestCase):
    def test_fit_with_a_silent_scene(self):
        for got, want in zip(sp.fit(L4, SC4, 0.6), [4.3, 2.5, 4.4, 5.1]):
            self.assertAlmostEqual(got, want, places=3)

    def test_fit_after_a_leading_silent_scene_binds(self):
        lines = [{"scene": 1, "text": "a", "line_start": 2.5, "line_end": 5.0}]
        got = sp.fit(lines, [SILENT, SAY], 0.6)
        self.assertAlmostEqual(got[0], 2.5)
        self.assertAlmostEqual(got[1], 4.6, places=3)
        self.assertEqual(sp.check_binding(lines, got, 0.6), [])

    def test_fit_rejects_a_scene_shorter_than_two_crossfades(self):
        lines = [{"scene": 0, "line_start": 0.2, "line_end": 0.6}, {"scene": 1, "line_start": 1.2, "line_end": 4.0}]
        with self.assertRaises(ValueError) as e:
            sp.fit(lines, [SAY, SAY], 0.6)
        self.assertIn("scene 1", str(e.exception))
        self.assertIn("merge", str(e.exception))

    def test_fit_rejects_a_speaking_scene_without_a_line(self):
        with self.assertRaises(ValueError) as e:
            sp.fit([{"scene": 0, "line_start": 0.2, "line_end": 3.0}], [SAY, SAY], 0.6)
        self.assertIn("scene 2", str(e.exception))


class CheckBinding(unittest.TestCase):
    def test_binding_checks_both_ends_of_a_line(self):
        self.assertEqual(sp.check_binding(L4, [4.3, 2.5, 4.4, 5.1], 0.6), [])
        late = sp.check_binding(L4, [7.3, 2.5, 4.4, 5.1], 0.6)
        self.assertEqual(len(late), 2)
        self.assertIn("scene 3", late[0])
        self.assertIn("starts", late[0])
        short = sp.check_binding(L4, [3.3, 2.5, 4.4, 5.1], 0.6)
        self.assertEqual(len(short), 2)
        self.assertIn("scene 1", short[0])
        self.assertIn("ends", short[0])


class MeasuredTiming(unittest.TestCase):
    def test_timing_sha_follows_pauses_and_the_voice(self):
        base = sp.timing_sha(A, V)
        self.assertNotEqual(base, sp.timing_sha([{**A[0], "pause_after": 2.4}], V))
        for change in ({"rate": "+20%"}, {"voice_id": "en-GB-RyanNeural"}, {"leading_silence": 0.5}, {"pronounce": {"CG": "see gee"}},
                       {"provider": "elevenlabs"}, {"model_id": "eleven_v3"}, {"settings": {"stability": 0.4}},
                       {"output_format": "mp3_22050_32"}, {"language_code": "pl"}):
            self.assertNotEqual(base, sp.timing_sha(A, {**V, **change}))

    def test_measured_lines_only_for_a_matching_complete_file(self):
        cfg = {"voiceover": A, "voice": V}
        line = {"scene": 0, "text": "One.", "line_start": 0.2, "line_end": 0.9}
        self.assertEqual(sp.measured_lines(cfg, {"timing_sha": sp.timing_sha(A, V), "lines": [line]}), [line])
        self.assertIsNone(sp.measured_lines({**cfg, "voice": {**V, "rate": "+20%"}}, {"timing_sha": sp.timing_sha(A, V), "lines": [line]}))
        self.assertIsNone(sp.measured_lines(cfg, {"timing_sha": sp.timing_sha(A, V), "lines": []}))
        self.assertIsNone(sp.measured_lines(cfg, None))

    def test_a_line_without_word_times_is_reported_with_its_scene(self):
        vo = [{"text": "$42,000.", "pause_after": 0.35, "scene": 2}, {"text": "Saved every month.", "pause_after": 0.5, "scene": 2}]
        msgs = sp.missing_word_times(vo, [0, 3])
        self.assertEqual(len(msgs), 1)
        self.assertIn("scene 3", msgs[0])
        self.assertIn("$42,000.", msgs[0])
        self.assertEqual(sp.missing_word_times([{"text": "x", "pause_after": 0.5}], [0]), [])

    def test_estimate_lines(self):
        w23 = " ".join(["word"] * 23)
        two = sp.estimate_lines([{"text": w23, "pause_after": 0.5, "scene": 0}, {"text": w23, "pause_after": 0.5, "scene": 1}], 115, 0.2, 0.0)
        self.assertAlmostEqual(two[0]["line_end"], 12.2)
        self.assertAlmostEqual(two[1]["line_start"], 12.7)
        head = sp.estimate_lines([{"text": "", "pause_after": 2.3, "scene": 0}, {"text": w23, "pause_after": 0.5, "scene": 1}], 115, 0.2, 0.0)
        self.assertEqual(len(head), 1)
        self.assertAlmostEqual(head[0]["line_start"], 2.5)


if __name__ == "__main__":
    unittest.main()
