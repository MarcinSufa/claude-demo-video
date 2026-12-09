"""The delivered film (record-frame.mjs -> final-framed.mp4) is encoded for upload size.

Measured on two real films (52.6 s and 48.1 s, 1920x1080): CRF 18 + 192k audio gave 4.8 MB and
2.4 MB; CRF 28 + 96k audio gave 1.8 MB and 1.2 MB with SSIM 0.997 against the original.
"""
import re
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "assets" / "scripts" / "record-frame.mjs"


def ffmpeg_arg(name):
    match = re.search(rf"'{re.escape(name)}',\s*'([^']+)'", SCRIPT.read_text(encoding="utf-8"))
    assert match, f"{name} not found in {SCRIPT.name}"
    return match.group(1)


class FinalEncodeSize(unittest.TestCase):
    def test_video_uses_crf_28_or_higher(self):
        self.assertGreaterEqual(int(ffmpeg_arg("-crf")), 28)

    def test_audio_bitrate_is_at_most_96k(self):
        self.assertLessEqual(int(ffmpeg_arg("-b:a").rstrip("k")), 96)

    def test_stays_h264_mp4_for_jira_and_slack_playback(self):
        self.assertEqual(ffmpeg_arg("-c:v"), "libx264")
        self.assertEqual(ffmpeg_arg("-movflags"), "+faststart")

    def test_keeps_the_narration_as_aac(self):
        self.assertIn("'-map', '1:a'", SCRIPT.read_text(encoding="utf-8"))
        self.assertEqual(ffmpeg_arg("-c:a"), "aac")


if __name__ == "__main__":
    unittest.main()
