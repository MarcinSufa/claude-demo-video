"""A director film voiced by ElevenLabs: make-vo.py turns the with-timestamps
alignment into scene-bound word times in vo-words.json, the same file the
Edge TTS path writes, and a rebuild from the line cache costs nothing.
HTTP is mocked with a response in the API's with-timestamps shape
(tests/fixtures/elevenlabs-with-timestamps.json). Needs ffmpeg/ffprobe.
Run: python -m unittest discover -s tests
"""
import base64
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "assets" / "scripts"
FIXTURE = HERE / "fixtures" / "elevenlabs-with-timestamps.json"
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")

sys.path.insert(0, str(SCRIPTS))
import say_plan  # noqa: E402
import timing_util  # noqa: E402

VOICE = {"provider": "elevenlabs", "voice_id": "v1", "model_id": "eleven_multilingual_v2",
         "leading_silence": 0.2}
SCENES = [{"type": "html_mockup", "duration": 3.0},
          {"type": "html_mockup", "say": "One order, one truck."},
          {"type": "html_mockup", "say": "One order, one truck again."}]


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return self._payload

    def getheaders(self):
        return [("character-cost", "21")]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@unittest.skipUnless(FFMPEG and FFPROBE, "needs ffmpeg + ffprobe")
class DirectorFilmWithElevenLabs(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.build = self.root / ".build"
        self.build.mkdir()
        self._old_cwd = os.getcwd()
        self._env = mock.patch.dict(os.environ, {
            "DEMO_CONFIG": "config.json", "DEMO_ROOT": str(self.root),
            "ELEVENLABS_API_KEY": "test-key"})
        self._env.start()
        os.environ.pop("DEMO_ELEVENLABS_ENV_FILE", None)
        self.voiceover = say_plan.voiceover_from_scenes(SCENES, 0.6, VOICE["leading_silence"])
        self.cfg = {"director": True, "voice": VOICE, "voiceover": self.voiceover,
                    "scenes": {"sequence": SCENES}}
        (self.build / "config.json").write_text(json.dumps(self.cfg), encoding="utf-8")
        os.chdir(self.build)

    def tearDown(self):
        os.chdir(self._old_cwd)
        self._env.stop()
        self._tmp.cleanup()

    def _tone_b64(self):
        path = self.root / "tone.mp3"
        subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                        "-i", "sine=frequency=300:duration=1.4", "-ar", "44100", "-ac", "1",
                        "-c:a", "libmp3lame", "-b:a", "128k", str(path)], check=True)
        return base64.b64encode(path.read_bytes()).decode()

    def _response(self):
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        payload["audio_base64"] = self._tone_b64()
        return FakeResponse(json.dumps(payload).encode())

    def _approve(self):
        api = _load("elevenlabs_api", "elevenlabs_api.py")
        keys = [api.tts_cache_key(VOICE, it["text"]) for it in self.voiceover if it["text"].strip()]
        (self.build / ".spend-approved.json").write_text(json.dumps({
            "code": "deadbeef", "tts_keys": keys, "music_max_seconds": None,
            "voiceover_sha": timing_util.voiceover_sha(self.voiceover)}), encoding="utf-8")

    def _make_vo(self):
        _load("elevenlabs_api", "elevenlabs_api.py")
        _load("vo_audio", "vo_audio.py")
        return _load("make_vo_director_el", "make-vo.py")

    def _words(self):
        return json.loads((self.build / "vo-words.json").read_text(encoding="utf-8"))

    def test_alignment_reaches_vo_words_bound_to_scenes(self):
        self._approve()
        mod = self._make_vo()
        with mock.patch("urllib.request.urlopen", return_value=self._response()) as urlopen:
            mod.main()
        self.assertEqual(urlopen.call_count, 2, "the pause-only line must not be synthesized")
        words = self._words()
        self.assertEqual([ln["scene"] for ln in words["lines"]], [1, 2])
        self.assertEqual([w["text"] for w in words["lines"][0]["words"]],
                         ["One", "order,", "one", "truck."])
        self.assertEqual(words["timing_sha"], say_plan.timing_sha(self.voiceover, VOICE))
        self.assertIsNotNone(say_plan.measured_lines(self.cfg, words))
        first = words["lines"][0]
        lead = self.voiceover[0]["pause_after"] + VOICE["leading_silence"]
        self.assertAlmostEqual(first["line_start"], lead + 0.07, places=3)

    def test_rebuild_from_the_line_cache_costs_nothing(self):
        self._approve()
        mod = self._make_vo()
        with mock.patch("urllib.request.urlopen", return_value=self._response()):
            mod.main()
        first = self._words()
        os.remove(self.build / ".spend-approved.json")
        os.environ.pop("ELEVENLABS_API_KEY")
        mod = self._make_vo()
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network call")):
            mod.main()
        self.assertEqual(self._words(), first)
        ledger = (self.root / ".spend-ledger.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(ledger), 2)

    def test_unapproved_line_refuses_before_any_request(self):
        mod = self._make_vo()
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network call")):
            with self.assertRaises(SystemExit) as caught:
                mod.main()
        self.assertEqual(caught.exception.code, 4)


    def _refused(self, **urlopen):
        self._approve()
        mod = self._make_vo()
        with mock.patch("urllib.request.urlopen", **urlopen) as net:
            with self.assertRaises(SystemExit) as caught:
                mod.main()
        path = self.root / ".spend-ledger.jsonl"
        statuses = [json.loads(l)["status"] for l in path.read_text().splitlines()] if path.exists() else []
        return caught.exception.code, net.call_count, statuses

    def _answer(self, **changes):
        payload = {**json.loads(self._response().read()), **changes}
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    def test_an_answer_without_word_times_or_sound_is_recorded_but_not_cached(self):
        for changes in ({"alignment": None}, {"alignment": {}},
                        {"audio_base64": base64.b64encode(b"not audio").decode()}):
            with self.subTest(changes=changes):
                (self.root / ".spend-ledger.jsonl").unlink(missing_ok=True)
                code, calls, statuses = self._refused(return_value=self._answer(**changes))
                self.assertNotIn(code, (0, None))
                self.assertEqual((calls, statuses), (1, ["unusable"]))
                self.assertEqual(list((self.root / ".tts-cache" / "elevenlabs").glob("*.mp3")), [])
                self.assertFalse((self.build / ".spend-approved.json").exists())

    def test_a_lost_answer_is_recorded(self):
        code, calls, statuses = self._refused(side_effect=TimeoutError("read timed out"))
        self.assertNotIn(code, (0, None))
        self.assertEqual((calls, statuses), (1, ["unknown"]))

    def test_a_repeated_line_is_paid_once(self):
        self.voiceover[2]["text"] = self.voiceover[1]["text"]
        self.cfg["voiceover"] = self.voiceover
        (self.build / "config.json").write_text(json.dumps(self.cfg), encoding="utf-8")
        self._approve()
        mod = self._make_vo()
        with mock.patch("urllib.request.urlopen", return_value=self._response()) as net:
            mod.main()
        self.assertEqual(net.call_count, 1)


if __name__ == "__main__":
    unittest.main()
