"""dry-run-plan.py in a director film: scene lengths come from the fit over the
measured voice when it matches, else over the word-count estimate."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "assets", "scripts"))

_PATH = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts", "dry-run-plan.py")
_spec = importlib.util.spec_from_file_location("dry_run_plan_fit", _PATH)
drp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(drp)

import say_plan  # noqa: E402

SEQ = [{"type": "html_mockup", "source": "a.html", "say": "One two three four five six."},
       {"type": "html_mockup", "source": "t.html", "duration": 2.5},
       {"type": "html_mockup", "source": "b.html", "say": ["Seven eight nine.", "Ten eleven."]}]
VOICE = {"voice_id": "en-US-AndrewNeural", "rate": "+0%"}
VOICEOVER = say_plan.voiceover_from_scenes(SEQ, 0.6)
CFG = {"director": True, "voiceover": VOICEOVER, "voice": VOICE,
       "subs": {"speedup": "1.0", "crossfade": "0.6"}, "scenes": {"sequence": SEQ, "speedup": 1.0}}
PLAN = [{"id": "c1", "type": "html_mockup"}, {"id": "c2", "type": "html_mockup", "duration": 2.5},
        {"id": "c3", "type": "html_mockup"}]
LINES = [{"text": "a", "line_start": 0.2, "line_end": 2.9, "scene": 0, "words": []},
         {"text": "b", "line_start": 6.0, "line_end": 7.2, "scene": 2, "words": []},
         {"text": "c", "line_start": 7.6, "line_end": 8.4, "scene": 2, "words": []}]


def _plan():
    return [dict(p) for p in PLAN]


class SceneDuration(unittest.TestCase):
    def test_fit_duration_is_used_when_nothing_is_pinned(self):
        self.assertEqual(drp.scene_duration({"type": "html_mockup", "fit_duration": 4.3}), (4.3, False))

    def test_pinned_duration_still_wins(self):
        self.assertEqual(drp.scene_duration({"type": "html_mockup", "duration": 2.5, "fit_duration": 4.3}),
                         (2.5, False))


class DirectorLengths(unittest.TestCase):
    def test_without_a_voice_file_the_fit_is_estimated(self):
        lengths, source = drp.director_lengths(CFG, _plan(), words=None, wpm=115,
                                               leading_offset=0.2, per_line_overhead=0.0)
        self.assertEqual(source, "estimated")
        lines = say_plan.estimate_lines(VOICEOVER, 115, 0.2, 0.0)
        self.assertEqual(lengths, say_plan.fit(lines, say_plan.scene_specs(SEQ, 0.6), 0.6))

    def test_a_matching_voice_file_is_measured(self):
        words = {"timing_sha": say_plan.timing_sha(VOICEOVER, VOICE), "lines": LINES}
        lengths, source = drp.director_lengths(CFG, _plan(), words=words, wpm=115,
                                               leading_offset=0.2, per_line_overhead=0.0)
        self.assertEqual(source, "measured")
        self.assertEqual(lengths, say_plan.fit(LINES, say_plan.scene_specs(SEQ, 0.6), 0.6))

    def test_a_stale_voice_file_falls_back_to_the_estimate(self):
        words = {"timing_sha": "stale", "lines": LINES}
        _, source = drp.director_lengths(CFG, _plan(), words=words, wpm=115,
                                         leading_offset=0.2, per_line_overhead=0.0)
        self.assertEqual(source, "estimated")


class DirectorMain(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def _run(self, cfg, plan=PLAN):
        with open("config.json", "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        with open("scene-plan.json", "w", encoding="utf-8") as f:
            json.dump({"scenes": plan}, f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = drp.main()
        return rc, out.getvalue()

    def test_estimated_fit_gives_a_predicted_length(self):
        rc, out = self._run(CFG)
        self.assertEqual(rc, 0, out)
        self.assertIn("fit: estimated, no matching voice file", out)
        self.assertIn("Predicted video length:      ~", out)
        self.assertNotIn("indeterminate", out)

    def test_a_blender_film_without_a_world_is_flagged_and_still_planned(self):
        rc, out = self._run(CFG, [PLAN[0], dict(PLAN[1], type="blender"), PLAN[2]])
        self.assertEqual(rc, 0, out)
        self.assertIn("missing place, hero, props, palette, why", out)

    def test_measured_fit_says_so(self):
        with open("vo-words.json", "w", encoding="utf-8") as f:
            json.dump({"timing_sha": say_plan.timing_sha(VOICEOVER, VOICE), "lines": LINES}, f)
        rc, out = self._run(CFG)
        self.assertEqual(rc, 0, out)
        self.assertIn("fit: measured", out)
        self.assertIn("measured from vo-words.json", out)

    def test_a_fit_error_prints_the_message_and_exits_1(self):
        seq = [dict(SEQ[0], say="One."), {"type": "html_mockup", "source": "b.html", "say": "Two."}]
        cfg = dict(CFG, scenes={"sequence": seq, "speedup": 1.0},
                   voiceover=say_plan.voiceover_from_scenes(seq, 0.6))
        rc, out = self._run(cfg)
        self.assertEqual(rc, 1)
        self.assertIn("scene 1: fits to", out)


if __name__ == "__main__":
    unittest.main()
