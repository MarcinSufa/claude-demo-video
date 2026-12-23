"""A director film builds only after its storyboard was generated for the same
script: make-storyboard.py records preview_sha in preview.json, --check compares."""
import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts")
sys.path.insert(0, SCRIPTS)

import say_plan as sp  # noqa: E402

_ab_spec = importlib.util.spec_from_file_location("apply_brand_gate", os.path.join(SCRIPTS, "apply-brand.py"))
ab = importlib.util.module_from_spec(_ab_spec)
_ab_spec.loader.exec_module(ab)

_PATH = os.path.join(SCRIPTS, "make-storyboard.py")
_spec = importlib.util.spec_from_file_location("make_storyboard_gate", _PATH)
ms = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ms)

GATE = ("No storyboard for this script. Run: bash scripts/build.sh --preview, "
        "show videos/storyboard.html to the user, and build after their OK.")


def cfg_with_say(text):
    return {
        "director": True,
        "scenes": {"sequence": [{"type": "html_mockup", "source": "mockups/a.html", "say": text},
                                {"type": "screen_recording", "source": "footage/flow.mp4", "say": "Two."}]},
        "voiceover": [{"text": text, "pause_after": 0.5, "scene": 0},
                      {"text": "Two.", "pause_after": 0.5, "scene": 1}],
        "voice": {"voice_id": "en-US-AndrewNeural", "rate": "+0%"},
        "palette": {"bg": "#0a0705"},
    }


class PreviewSha(unittest.TestCase):
    def test_sha_follows_everything_the_viewer_hears_or_sees_cut(self):
        base = cfg_with_say("One.")
        for change in (lambda c: c["voiceover"][0].update(text="One, changed."),
                       lambda c: c["voiceover"][0].update(pause_after=1.5),
                       lambda c: c["voice"].update(rate="+20%"),
                       lambda c: c["scenes"]["sequence"][1].update(fit="speed"),
                       lambda c: c["scenes"].update(crossfade_seconds=1.0)):
            edited = copy.deepcopy(base)
            change(edited)
            self.assertNotEqual(sp.preview_sha(base), sp.preview_sha(edited))
        self.assertEqual(sp.preview_sha(base), sp.preview_sha({**base, "palette": {"bg": "#000000"}}))

    def test_a_new_or_changed_world_needs_a_new_storyboard(self):
        base = cfg_with_say("One.")
        shas = {sp.preview_sha(c) for c in (base, {**base, "world": {"place": "a harbour"}},
                                            {**base, "world": {"place": "a mine"}})}
        self.assertEqual(len(shas), 3)

    def test_a_voice_provider_voice_or_model_change_needs_a_new_storyboard(self):
        subs, _ = ab.build_substitutions({})

        def compiled(**voice):
            brand = {"voice": {"provider": "elevenlabs", "voice_id": "v1",
                               "model_id": "eleven_multilingual_v2", **voice},
                     "scenes": {"sequence": [{"type": "html_mockup", "source": "mockups/a.html", "say": "One."}]}}
            return ab.runtime_config(brand, dict(subs), {})

        base = sp.preview_sha(compiled())
        for change in ({"provider": "edge-tts"}, {"voice_id": "v2"}, {"model_id": "eleven_v3"}):
            with self.subTest(change=change):
                self.assertNotEqual(base, sp.preview_sha(compiled(**change)))


    def test_a_card_text_edit_changes_the_sha_and_a_palette_edit_does_not(self):
        subs, _ = ab.build_substitutions({})

        def compiled(title, bg="#0a0705"):
            brand = {"palette": {"bg": bg},
                     "scenes": {"sequence": [
                         {"type": "html_mockup", "card": "title", "fields": {"title": title}, "say": "One."},
                         {"type": "html_mockup", "source": "mockups/a.html", "say": "Two."}]}}
            return ab.runtime_config(brand, dict(subs), {})

        base = sp.preview_sha(compiled("One order, one truck"))
        self.assertNotEqual(base, sp.preview_sha(compiled("One order, two trucks")))
        self.assertEqual(base, sp.preview_sha(compiled("One order, one truck", bg="#000000")))


class Check(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def _config(self, cfg):
        with open(os.path.join(self.d, "config.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def _check(self):
        env = {k: v for k, v in os.environ.items() if k not in ("DEMO_CONFIG", "DEMO_PLAN")}
        return subprocess.run([sys.executable, os.path.abspath(_PATH), "--check"], cwd=self.d,
                              capture_output=True, text=True, env=env)

    def test_check_exit_codes(self):
        cfg = cfg_with_say("One.")
        self._config(cfg)
        r = self._check()
        self.assertEqual(r.returncode, 3)
        self.assertEqual((r.stdout + r.stderr).strip(), GATE)

        ms.write_preview(cfg, os.path.join(self.d, "preview.json"))
        r = self._check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        self._config(cfg_with_say("One, said differently."))
        r = self._check()
        self.assertEqual(r.returncode, 3)
        self.assertIn(GATE, r.stdout + r.stderr)

        self._config(cfg)
        with open(os.path.join(self.d, "preview.json"), "w", encoding="utf-8") as f:
            f.write("{")
        self.assertEqual(self._check().returncode, 3)

        with open(os.path.join(self.d, "preview.json"), "w", encoding="utf-8") as f:
            f.write("[]")
        self.assertEqual(self._check().returncode, 3)

        os.remove(os.path.join(self.d, "preview.json"))
        self._config({k: v for k, v in cfg.items() if k != "director"})
        self.assertEqual(self._check().returncode, 0)

    def test_preview_json_holds_the_sha_and_a_time(self):
        cfg = cfg_with_say("One.")
        path = os.path.join(self.d, "preview.json")
        ms.write_preview(cfg, path)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["sha"], sp.preview_sha(cfg))
        self.assertTrue(data["time"])


if __name__ == "__main__":
    unittest.main()
