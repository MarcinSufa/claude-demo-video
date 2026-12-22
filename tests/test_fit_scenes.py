"""fit-scenes.py writes each director scene's fitted length into the plan
from the measured voice, and never estimates."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "assets", "scripts"))

_PATH = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts", "fit-scenes.py")
_spec = importlib.util.spec_from_file_location("fit_scenes", _PATH)
fs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fs)

import say_plan  # noqa: E402

SEQ = [{"type": "html_mockup", "source": "a.html", "say": "One two three."},
       {"type": "html_mockup", "source": "t.html", "duration": 2.5},
       {"type": "html_mockup", "source": "b.html", "say": "Four five."}]
VOICE = {"voice_id": "en-US-AndrewNeural", "rate": "+0%"}
VOICEOVER = say_plan.voiceover_from_scenes(SEQ, 0.6)
PLAN = {"arc": "sequence[3]", "scenes": [{"id": f"c{i + 1}", "type": "html_mockup"} for i in range(3)]}
LINES = [{"text": "One two three.", "line_start": 0.2, "line_end": 1.8, "scene": 0, "words": []},
         {"text": "Four five.", "line_start": 4.9, "line_end": 5.9, "scene": 2, "words": []}]


class Apply(unittest.TestCase):
    def test_apply_writes_length_mode_and_blender_frames(self):
        plan = [{"id": "s1", "type": "blender"}, {"id": "s2", "type": "html_mockup", "duration": 2.5},
                {"id": "s3", "type": "screen_recording"}, {"id": "s4", "type": "screen_recording"}]
        items = [{"type": "blender"}, {"type": "html_mockup"}, {"type": "screen_recording"},
                 {"type": "screen_recording", "fit": "trim"}]
        fs.apply(plan, [6.0, 2.5, 4.0, 4.0], items)
        self.assertEqual([p["fit_duration"] for p in plan], [6.0, 2.5, 4.0, 4.0])
        self.assertEqual([p["fit"] for p in plan], ["trim", "trim", "speed", "trim"])
        self.assertEqual(plan[0]["frames"], 180)
        self.assertNotIn("frames", plan[1])

    def test_browser_capture_defaults_to_speed_and_lengths_keep_three_decimals(self):
        plan = [{"id": "c1", "type": "browser_capture"}]
        fs.apply(plan, [4.12345], [{"type": "browser_capture"}])
        self.assertEqual((plan[0]["fit_duration"], plan[0]["fit"]), (4.123, "speed"))

    def test_an_unknown_fit_names_the_scene(self):
        with self.assertRaises(ValueError) as e:
            fs.apply([{"id": "c1", "type": "html_mockup"}, {"id": "c2", "type": "html_mockup"}],
                     [3.0, 3.0], [{"type": "html_mockup"}, {"type": "html_mockup", "fit": "stretch"}])
        self.assertIn("scene 2", str(e.exception))


class Main(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def _write(self, name, data):
        with open(name, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def _director_film(self, words_voice):
        self._write("config.json", {"director": True, "voiceover": VOICEOVER, "voice": VOICE,
                                    "subs": {"speedup": "1.0", "crossfade": "0.6"},
                                    "scenes": {"sequence": SEQ, "speedup": 1.0}})
        self._write("scene-plan.json", PLAN)
        self._write("vo-words.json", {"timing_sha": say_plan.timing_sha(VOICEOVER, words_voice),
                                      "lines": LINES})

    def _plan_bytes(self):
        with open("scene-plan.json", "rb") as f:
            return f.read()

    def test_stale_voice_file_stops_the_fit(self):
        self._director_film(dict(VOICE, rate="+10%"))
        before = self._plan_bytes()
        with self.assertRaises(SystemExit) as e:
            fs.main()
        self.assertIn("does not match", str(e.exception.code))
        self.assertEqual(self._plan_bytes(), before)

    def test_a_film_without_say_is_left_alone(self):
        self._write("config.json", {"voiceover": [{"text": "x"}], "subs": {}, "scenes": {}})
        self._write("scene-plan.json", PLAN)
        before = self._plan_bytes()
        self.assertEqual(fs.main(), 0)
        self.assertEqual(self._plan_bytes(), before)

    def test_no_config_is_not_a_director_film(self):
        self.assertEqual(fs.main(), 0)

    def test_matching_voice_writes_the_fit_into_the_plan(self):
        self._director_film(VOICE)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(fs.main(), 0)
        with open("scene-plan.json", encoding="utf-8") as f:
            plan = json.load(f)["scenes"]
        expected = say_plan.fit(LINES, say_plan.scene_specs(SEQ, 0.6), 0.6)
        self.assertEqual([p["fit_duration"] for p in plan], [round(d, 3) for d in expected])
        self.assertEqual([row.split()[-1] for row in out.getvalue().splitlines()[-3:]],
                         ["say", "silent", "say"])

    def test_a_fit_error_stops_with_its_message(self):
        self._director_film(VOICE)
        with open("config.json", encoding="utf-8") as f:
            cfg = json.load(f)
        cfg["scenes"]["sequence"][2]["fit"] = "stretch"
        self._write("config.json", cfg)
        with self.assertRaises(SystemExit) as e:
            fs.main()
        self.assertIn("scene 3", str(e.exception.code))


if __name__ == "__main__":
    unittest.main()
