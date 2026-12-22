"""check-timing.py's hard binding gate: in a director film a line that runs
outside its scene fails the build, and a clip it cannot probe fails it too."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

_SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts")
sys.path.insert(0, _SCRIPTS)

_spec = importlib.util.spec_from_file_location("check_timing", os.path.join(_SCRIPTS, "check-timing.py"))
ct = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ct)

L4 = [{"scene": 0, "text": "a", "line_start": 0.2, "line_end": 3.4},
      {"scene": 2, "text": "b", "line_start": 6.2, "line_end": 9.1},
      {"scene": 3, "text": "c", "line_start": 10.0, "line_end": 13.0}]


class BindingFailures(unittest.TestCase):
    def test_fitted_lengths_bind(self):
        self.assertEqual(ct.binding_failures({"lines": L4}, [4.3, 2.5, 4.4, 5.1], 0.6), [])

    def test_a_long_first_scene_pushes_scene_3_late(self):
        late = ct.binding_failures({"lines": L4}, [7.3, 2.5, 4.4, 5.1], 0.6)
        self.assertEqual(len(late), 2)
        self.assertIn("scene 3", late[0])

    def test_a_short_first_scene_cuts_its_line(self):
        short = ct.binding_failures({"lines": L4}, [3.3, 2.5, 4.4, 5.1], 0.6)
        self.assertEqual(len(short), 2)
        self.assertIn("scene 1", short[0])

    def test_lines_without_scene_are_not_checked(self):
        lines = [{k: v for k, v in ln.items() if k != "scene"} for ln in L4]
        self.assertEqual(ct.binding_failures({"lines": lines}, [7.3, 2.5, 4.4, 5.1], 0.6), [])


class GateFolder(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        self._env = {k: os.environ.pop(k) for k in ("DEMO_PLAN", "DEMO_CONFIG") if k in os.environ}

    def tearDown(self):
        os.chdir(self._cwd)
        os.environ.update(self._env)
        self._tmp.cleanup()

    def _write(self, director):
        cfg = {"subs": {"crossfade": "0.6"}}
        if director:
            cfg["director"] = True
        with open("config.json", "w") as f:
            json.dump(cfg, f)
        with open("scene-plan.json", "w") as f:
            json.dump({"scenes": [{"id": f"c{i}"} for i in range(1, 5)]}, f)


class BindingGate(GateFolder):
    def _run(self, durations):
        probed = iter(durations)

        def probe(path):
            value = next(probed)
            if value is None:
                raise RuntimeError(f"cannot probe {path}")
            return value

        out = io.StringIO()
        original = ct._probe_duration
        ct._probe_duration = probe
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = ct._check_scenes({"lines": L4})
        finally:
            ct._probe_duration = original
        return code, out.getvalue()

    def _touch_clips(self):
        os.makedirs(".normalized")
        for i in range(1, 5):
            open(f".normalized/s{i}.mp4", "wb").close()

    def test_director_film_with_a_misplaced_line_fails(self):
        self._write(director=True)
        self._touch_clips()
        code, out = self._run([7.3, 2.5, 4.4, 5.1])
        self.assertEqual(code, 1)
        self.assertIn("scene 3", out)

    def test_director_film_that_binds_passes_without_the_warn_only_check(self):
        self._write(director=True)
        self._touch_clips()
        code, out = self._run([4.3, 2.5, 4.4, 5.1])
        self.assertEqual(code, 0)
        self.assertIn("scene alignment OK", out)
        self.assertNotIn("WARNING", out)

    def test_director_film_with_a_clip_it_cannot_probe_fails(self):
        self._write(director=True)
        self._touch_clips()
        code, out = self._run([4.3, None, 4.4, 5.1])
        self.assertEqual(code, 1)
        self.assertIn("cannot probe", out)

    def test_director_film_with_a_missing_clip_fails(self):
        self._write(director=True)
        code, out = self._run([])
        self.assertEqual(code, 1)
        self.assertIn(".normalized/s1.mp4", out)

    def test_other_films_only_warn(self):
        self._write(director=False)
        self._touch_clips()
        code, out = self._run([7.3, 2.5, 4.4, 5.1])
        self.assertEqual(code, 0)
        self.assertIn("WARNING scene alignment", out)


class TimelineFilm(GateFolder):
    """DEMO_TIMELINE=1 (timeline/finish.sh): no scene clips, and the voice may be hours old."""

    def _main(self, video_seconds, timeline=True):
        self._write(director=True)
        with open("vo-words.json", "w") as f:
            json.dump({"lines": [{**ln, "words": [{"text": "x", "start": ln["line_end"] - 0.3, "duration": 0.3}]}
                                 for ln in L4]}, f)
        open("film.mp4", "wb").close()
        old = os.path.getmtime("film.mp4") - 5 * 3600
        os.utime("vo-words.json", (old, old))
        out = io.StringIO()
        with mock.patch.object(ct, "_probe_duration", lambda _: video_seconds), \
                mock.patch.dict(os.environ, {"DEMO_TIMELINE": "1"} if timeline else {}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return ct.main(["check-timing.py", "film.mp4"]), out.getvalue()

    def test_passes_without_scene_clips_and_with_an_old_voice(self):
        code, out = self._main(16.6)
        self.assertEqual(code, 0, out)

    def test_a_cut_off_voice_still_fails(self):
        self.assertEqual(self._main(11.0)[0], 1)

    def test_a_director_film_still_rejects_an_old_voice(self):
        self.assertEqual(self._main(16.6, timeline=False)[0], 1)


if __name__ == "__main__":
    unittest.main()
