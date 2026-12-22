"""plan-scenes.py never points a director film's screen_recording at the
user's own footage: the build fits a build-local copy instead."""
import importlib.util
import os
import unittest


def _load(name, filename):
    path = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts", filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ps = _load("plan_scenes", "plan-scenes.py")


def _recording():
    return {"id": "s2", "type": "screen_recording", "mp4": "/p/footage/flow.mp4",
            "source": "/p/footage/flow.mp4", "mascot_plan": {"enabled": False}}


class RetargetScreenRecording(unittest.TestCase):
    def test_director_film_never_points_a_scene_at_the_users_file(self):
        e = _recording()
        ps.retarget_screen_recording(e, director=True)
        self.assertEqual(e["mp4"], "videos/s2_screen.mp4")
        self.assertEqual(e["source"], "/p/footage/flow.mp4")

    def test_other_films_without_mascot_keep_the_source_path(self):
        e = _recording()
        ps.retarget_screen_recording(e)
        self.assertEqual(e["mp4"], "/p/footage/flow.mp4")

    def test_mascot_still_retargets(self):
        e = {**_recording(), "mascot_plan": {"enabled": True}}
        ps.retarget_screen_recording(e)
        self.assertEqual(e["mp4"], "videos/s2_screen.mp4")


if __name__ == "__main__":
    unittest.main()
