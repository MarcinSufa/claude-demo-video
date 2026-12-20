"""apply-brand.runtime_config compiles scenes.sequence say: lines into the
voiceover of a director film and leaves every other film as it was."""
import importlib.util
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "assets", "scripts"))

_PATH = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts", "apply-brand.py")
_spec = importlib.util.spec_from_file_location("apply_brand_say", _PATH)
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)

SUBS = {"speedup": "1.2", "crossfade": "0.6"}
SEQ = [{"type": "html_mockup", "source": "a.html", "say": "One."},
       {"type": "html_mockup", "source": "b.html", "say": "Two."}]


class RuntimeConfigSay(unittest.TestCase):
    def test_say_compiles_into_voiceover_and_marks_the_film(self):
        cfg = ab.runtime_config({"scenes": {"sequence": SEQ}}, dict(SUBS), {})
        self.assertEqual([v["scene"] for v in cfg["voiceover"]], [0, 1])
        self.assertIs(cfg["director"], True)
        self.assertEqual((cfg["subs"]["speedup"], cfg["scenes"]["speedup"]), ("1.0", 1.0))

    def test_what_a_director_film_refuses(self):
        for extra, word in (
            ({"voiceover": [{"text": "x"}]}, "voiceover"),
            ({"scenes": {"sequence": SEQ, "autofit": True}}, "autofit"),
            ({"scenes": {"sequence": SEQ, "speedup": 1.2}}, "speedup"),
            ({"mascot": {"enabled": True}}, "mascot"),
            ({"scenes": {"arc": "custom", "custom_scenes": SEQ}}, "scenes.sequence"),
        ):
            with self.subTest(word=word):
                with self.assertRaises(SystemExit) as e:
                    ab.runtime_config({"scenes": {"sequence": SEQ}, **extra}, dict(SUBS), {})
                self.assertIn(word, str(e.exception))

    def test_speedup_of_one_is_accepted(self):
        cfg = ab.runtime_config({"scenes": {"sequence": SEQ, "speedup": 1.0}}, dict(SUBS), {})
        self.assertEqual(cfg["scenes"]["speedup"], 1.0)

    def test_a_timing_error_names_the_brand_file(self):
        seq = [dict(SEQ[0], duration=3)]
        with self.assertRaises(SystemExit) as e:
            ab.runtime_config({"scenes": {"sequence": seq}}, dict(SUBS), {})
        self.assertTrue(str(e.exception).startswith("brand.yaml: scene 1"))

    def test_film_without_say_is_unchanged(self):
        brand = {"voiceover": [{"text": "x", "pause_after": 0.5}], "scenes": {"arc": "short"}}
        cfg = ab.runtime_config(brand, {}, {})
        self.assertEqual(cfg["voiceover"], brand["voiceover"])
        self.assertNotIn("director", cfg)
        self.assertEqual(cfg["subs"], {})


if __name__ == "__main__":
    unittest.main()
