"""The free voice (edge-tts): a line the service answers with no audio is asked
again, and lines voiced side by side stay in script order. edge_tts is faked."""
import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "assets" / "scripts"
sys.path.insert(0, str(SCRIPTS))


class NoAudioReceived(Exception):
    pass


def fake_edge_tts(fail_first):
    """fail_first: {text: how many requests get no audio before one works}."""
    calls = []

    class Communicate:
        def __init__(self, text, voice, rate=None, boundary=None):
            self.text = text
            calls.append(text)

        async def stream(self):
            if calls.count(self.text) <= fail_first.get(self.text, 0):
                raise NoAudioReceived()
            await asyncio.sleep(0.02 if self.text == "First line." else 0)
            yield {"type": "audio", "data": self.text.encode()}
            yield {"type": "WordBoundary", "text": self.text.split()[0], "offset": 1_000_000, "duration": 2_000_000}

    module = types.ModuleType("edge_tts")
    module.Communicate = Communicate
    module.exceptions = types.SimpleNamespace(NoAudioReceived=NoAudioReceived)
    return module, calls


class EdgeVoice(unittest.TestCase):
    def voice(self, fail_first):
        module, calls = fake_edge_tts(fail_first)
        config = {"voice": {"provider": "edge-tts", "name": "en-US-AndrewNeural"},
                  "voiceover": [{"text": "First line."}, {"text": ""}, {"text": "Second line."}]}
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                Path("config.json").write_text(json.dumps(config), encoding="utf-8")
                with mock.patch.dict(sys.modules, {"edge_tts": module}), \
                        mock.patch.dict(os.environ, {"DEMO_CONFIG": "config.json"}), \
                        mock.patch("asyncio.sleep", _no_wait(asyncio.sleep)):
                    spec = importlib.util.spec_from_file_location("make_vo_edge", SCRIPTS / "make-vo.py")
                    vo = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(vo)
                    segments = asyncio.run(vo.gen_segments_edge())
                    audio = [Path(s["path"]).read_bytes() if s["path"] else None for s in segments]
            finally:
                os.chdir(old)
        return segments, audio, calls

    def test_lines_keep_script_order(self):
        segments, audio, _ = self.voice({})
        self.assertEqual([s["text"] for s in segments], ["First line.", "", "Second line."])
        self.assertEqual(audio, [b"First line.", None, b"Second line."])
        self.assertEqual(segments[0]["words"], [{"text": "First", "offset_sec": 0.1, "duration_sec": 0.2}])

    def test_a_line_without_audio_is_asked_again(self):
        _, audio, calls = self.voice({"Second line.": 2})
        self.assertEqual(audio[2], b"Second line.")
        self.assertEqual(calls.count("Second line."), 3)

    def test_a_line_that_never_gets_audio_stops_the_build(self):
        with self.assertRaises(NoAudioReceived):
            self.voice({"Second line.": 99})


def _no_wait(real):
    async def sleep(seconds):
        await real(min(seconds, 0.02))
    return sleep


if __name__ == "__main__":
    unittest.main()
