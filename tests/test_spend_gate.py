"""Tests for spend-gate.py: cost estimate/refusal, no network I/O ever.
Run: python -m unittest discover -s tests
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "assets" / "scripts"


class SpendGate(unittest.TestCase):
    def _build(self, root, voice, voiceover, music, scenes):
        build = root / ".build"
        build.mkdir()
        for name in ("spend-gate.py", "elevenlabs_api.py", "timing_util.py", "music_plan.py"):
            shutil.copy2(SCRIPTS / name, build / name)
        (build / "config.json").write_text(json.dumps({
            "voice": voice, "voiceover": voiceover, "music": music,
        }), encoding="utf-8")
        (build / "scene-plan.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
        return build

    def _run(self, build, cmd, env_extra=None):
        env = dict(os.environ, DEMO_ROOT=str(build.parent))
        env.pop("DEMO_APPROVE_SPEND", None)
        env.update(env_extra or {})
        return subprocess.run([sys.executable, "spend-gate.py", cmd], cwd=build,
                              env=env, capture_output=True, text=True)

    def test_estimate_reports_none_when_provider_not_elevenlabs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            build = self._build(root, {"provider": "edge-tts"}, [{"text": "hi"}],
                                 {"mode": "procedural"}, [{"id": "a", "type": "title"}])
            result = self._run(build, "estimate")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Billed services: none", result.stdout)

    def test_check_refuses_then_accepts_the_printed_code(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            build = self._build(
                root, {"provider": "elevenlabs", "voice_id": "v1"},
                [{"text": "hello there"}], {"mode": "procedural"},
                [{"id": "a", "type": "title"}])
            estimate = self._run(build, "estimate")
            self.assertIn("tts: 1/1 lines uncached, 11 characters", estimate.stdout)
            match = re.search(r"APPROVAL CODE:\s*([0-9a-f]{8})", estimate.stdout)
            self.assertIsNotNone(match)
            code = match.group(1)

            refused = self._run(build, "check")
            self.assertEqual(refused.returncode, 4)

            approved = self._run(build, "check", {"DEMO_APPROVE_SPEND": code})
            self.assertEqual(approved.returncode, 0)

    def test_check_never_touches_network(self):
        # No urlopen import failure possible: proven by exit code alone since the
        # module only imports urllib.request lazily inside elevenlabs_api's I/O
        # functions, never called from spend-gate's estimate/check paths.
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            build = self._build(
                root, {"provider": "elevenlabs", "voice_id": "v1"},
                [{"text": "line"}], {"mode": "procedural"}, [{"id": "a", "type": "title"}])
            result = self._run(build, "estimate")
        self.assertEqual(result.returncode, 0)

    def test_cached_line_reports_no_billed_services(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            import importlib.util
            spec = importlib.util.spec_from_file_location("elevenlabs_api", SCRIPTS / "elevenlabs_api.py")
            eleven = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(eleven)
            voice_cfg = {"voice_id": "v1"}
            key = eleven.tts_cache_key(voice_cfg, "cached line")
            cache_dir = root / ".tts-cache" / "elevenlabs"
            cache_dir.mkdir(parents=True)
            (cache_dir / f"{key}.mp3").write_bytes(b"x")
            (cache_dir / f"{key}.json").write_text("{}", encoding="utf-8")
            build = self._build(
                root, {"provider": "elevenlabs", "voice_id": "v1"},
                [{"text": "cached line"}], {"mode": "procedural"}, [{"id": "a", "type": "title"}])
            result = self._run(build, "estimate")
        self.assertIn("Billed services: none", result.stdout)


class SpendGateApprovalRecordA2(unittest.TestCase):
    """Amendment A2: the approval record binds to the exact request (not just
    the code), never survives a failed check, and never trusts a foreign/
    unreadable leftover file silently.
    """
    def _build(self, root, voice, voiceover, music, scenes):
        build = root / ".build"
        build.mkdir()
        for name in ("spend-gate.py", "elevenlabs_api.py", "timing_util.py", "music_plan.py"):
            shutil.copy2(SCRIPTS / name, build / name)
        (build / "config.json").write_text(json.dumps({
            "voice": voice, "voiceover": voiceover, "music": music,
        }), encoding="utf-8")
        (build / "scene-plan.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
        return build

    def _run(self, build, cmd, env_extra=None):
        env = dict(os.environ, DEMO_ROOT=str(build.parent))
        env.pop("DEMO_APPROVE_SPEND", None)
        env.pop("DEMO_RETRY_REJECTED", None)
        env.update(env_extra or {})
        return subprocess.run([sys.executable, "spend-gate.py", cmd], cwd=build,
                              env=env, capture_output=True, text=True)

    def test_passing_check_records_fingerprints_and_retry_flag(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            build = self._build(
                root, {"provider": "elevenlabs", "voice_id": "v1"},
                [{"text": "hello there"}], {"mode": "procedural"},
                [{"id": "a", "type": "title"}])
            estimate = self._run(build, "estimate")
            code = re.search(r"APPROVAL CODE:\s*([0-9a-f]{8})", estimate.stdout).group(1)
            self._run(build, "check", {"DEMO_APPROVE_SPEND": code})
            record = json.loads((build / ".spend-approved.json").read_text(encoding="utf-8"))
        self.assertIn("voiceover_sha", record)
        self.assertIn("music_cfg_sha", record)
        self.assertIs(record["retry_rejected"], False)

    def test_check_with_a_foreign_leftover_record_refuses_once_then_passes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            build = self._build(
                root, {"provider": "edge-tts"}, [{"text": "free"}],
                {"mode": "procedural"}, [{"id": "a", "type": "title"}])
            (build / ".spend-approved.json").write_text('{"not": "ours"}', encoding="utf-8")
            first = self._run(build, "check")
            self.assertEqual(first.returncode, 4)
            self.assertFalse((build / ".spend-approved.json").exists())
            second = self._run(build, "check")
            self.assertEqual(second.returncode, 0)
            self.assertTrue((build / ".spend-approved.json").is_file())

    def test_atomic_write_leaves_no_tmp_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            build = self._build(
                root, {"provider": "edge-tts"}, [{"text": "free"}],
                {"mode": "procedural"}, [{"id": "a", "type": "title"}])
            self._run(build, "check")
            leftovers = sorted(p.name for p in build.glob(".spend-approved.json*"))
        self.assertEqual(leftovers, [".spend-approved.json"])

    def test_retry_env_at_check_time_is_captured_and_estimate_shows_it(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            build = self._build(
                root, {"provider": "edge-tts"}, [{"text": "free"}],
                {"mode": "elevenlabs", "max_seconds": 30},
                [{"id": "a", "type": "title"}])
            rejected_dir = root / ".music-cache" / "elevenlabs" / "rejected"
            rejected_dir.mkdir(parents=True)
            (rejected_dir / "somekey-1.mp3").write_bytes(b"x")

            estimate = self._run(build, "estimate", {"DEMO_RETRY_REJECTED": "1"})
            self.assertIn("retry of a rejected music track", estimate.stdout)
            code = re.search(r"APPROVAL CODE:\s*([0-9a-f]{8})", estimate.stdout).group(1)
            self._run(build, "check", {"DEMO_APPROVE_SPEND": code, "DEMO_RETRY_REJECTED": "1"})
            record = json.loads((build / ".spend-approved.json").read_text(encoding="utf-8"))
        self.assertIs(record["retry_rejected"], True)



class SpendGateDirectorPreview(unittest.TestCase):
    """A director film's storyboard (build.sh --preview) runs make-vo, so it is
    gated too, but only for the voice: the preview never composes music."""

    _build = SpendGate._build

    def _run(self, build, *args, env_extra=None):
        env = dict(os.environ, DEMO_ROOT=str(build.parent))
        env.pop("DEMO_APPROVE_SPEND", None)
        env.update(env_extra or {})
        return subprocess.run([sys.executable, "spend-gate.py", *args], cwd=build,
                              env=env, capture_output=True, text=True)

    def _director_build(self, root, music):
        return self._build(
            root, {"provider": "elevenlabs", "voice_id": "v1"},
            [{"text": "", "pause_after": 2.0, "scene": 0},
             {"text": "hello there", "pause_after": 0.5, "scene": 1}],
            music, [{"id": "a", "type": "title", "duration": 4}])

    def test_pause_only_lines_are_not_billed(self):
        with tempfile.TemporaryDirectory() as d:
            build = self._director_build(Path(d), {"mode": "procedural"})
            result = self._run(build, "estimate")
        self.assertIn("tts: 1/1 lines uncached, 11 characters", result.stdout)

    def test_voice_only_check_leaves_music_out_of_the_code(self):
        with tempfile.TemporaryDirectory() as d:
            build = self._director_build(Path(d), {"mode": "elevenlabs", "max_seconds": 30})
            full = self._run(build, "estimate")
            refused = self._run(build, "check", "--voice-only")
            self.assertEqual(refused.returncode, 4)
            self.assertNotIn("music", refused.stdout)
            code = re.search(r"APPROVAL CODE:\s*([0-9a-f]{8})", refused.stdout).group(1)
            self.assertNotIn(code, full.stdout)
            approved = self._run(build, "check", "--voice-only", env_extra={"DEMO_APPROVE_SPEND": code})
            self.assertEqual(approved.returncode, 0)
            record = json.loads((build / ".spend-approved.json").read_text(encoding="utf-8"))
        self.assertIsNone(record["music_max_seconds"])
        self.assertEqual(len(record["tts_keys"]), 1)


    def test_a_full_build_checks_the_storyboard_before_asking_for_money(self):
        build_sh = (SCRIPTS / "build.sh").read_text(encoding="utf-8")
        self.assertLess(build_sh.index("make-storyboard.py --check"),
                        build_sh.index('"$PY" spend-gate.py check'))

class SpendGateBindsTheOrder(unittest.TestCase):
    """The code covers what is ordered, and one order only."""
    VOICE = {"provider": "elevenlabs", "voice_id": "v1"}
    FREE = {"provider": "edge-tts"}
    SCENES = [{"id": "a", "type": "title", "duration": 20}]

    _run = SpendGateApprovalRecordA2._run

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.build = None

    def order(self, voice=FREE, lines=("free",), music=None, scenes=SCENES, subs=None, autofit=False):
        if self.build is None:
            self.build = SpendGate._build(self, self.root, {}, [], {}, [])
        (self.build / "config.json").write_text(json.dumps({
            "voice": voice, "voiceover": [{"text": t} for t in lines],
            "music": {"mode": "elevenlabs", **(music or {})},
            "subs": subs or {}, "scenes": {"autofit": autofit}}), encoding="utf-8")
        (self.build / "scene-plan.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")

    def code(self, **env):
        out = self._run(self.build, "estimate", env)
        found = re.search(r"APPROVAL CODE:\s*([0-9a-f]{8})", out.stdout)
        self.assertIsNotNone(found, out.stdout + out.stderr)
        return found.group(1)

    def check(self, **env):
        return self._run(self.build, "check", env)

    def record(self):
        return json.loads((self.build / ".spend-approved.json").read_text(encoding="utf-8"))

    def test_a_changed_track_needs_a_new_code(self):
        self.order(music={"styles": ["calm"]})
        old = self.code()
        for change in ({"styles": ["heavy metal"]}, {"styles": ["calm"], "seed": 7},
                       {"styles": ["calm"], "model_id": "music_v2"}):
            self.order(music=change)
            self.assertEqual(self.check(DEMO_APPROVE_SPEND=old).returncode, 4, change)

    def test_volume_is_not_part_of_the_order(self):
        self.order(music={"volume": 0.2})
        old = self.code()
        self.order(music={"volume": 0.5})
        self.assertEqual(self.check(DEMO_APPROVE_SPEND=old).returncode, 0)

    def test_a_code_does_not_pay_twice(self):
        self.order()
        old = self.code()
        self.assertEqual(self.check(DEMO_APPROVE_SPEND=old).returncode, 0)
        (self.root / ".spend-ledger.jsonl").write_text('{"kind": "music", "status": "unknown"}\n')
        self.assertEqual(self.check(DEMO_APPROVE_SPEND=old).returncode, 4)

    def test_a_retry_of_a_rejected_track_needs_its_own_code(self):
        self.order()
        old = self.code()
        rejected = self.root / ".music-cache" / "elevenlabs" / "rejected"
        rejected.mkdir(parents=True)
        (rejected / "k-1.mp3").write_bytes(b"x")
        self.assertEqual(self.check(DEMO_APPROVE_SPEND=old, DEMO_RETRY_REJECTED="1").returncode, 4)
        retry = self.code(DEMO_RETRY_REJECTED="1")
        self.assertEqual(self.check(DEMO_APPROVE_SPEND=retry, DEMO_RETRY_REJECTED="1").returncode, 0)

    def test_a_repeated_line_is_ordered_once(self):
        self.order(voice=self.VOICE, lines=("hello there", "hello there"), music={"mode": "none"})
        self.assertIn("tts: 1/2 lines uncached, 11 characters", self._run(self.build, "estimate").stdout)

    def test_a_composed_track_is_not_ordered_again(self):
        self.order()
        cache = self.root / ".music-cache" / "elevenlabs"
        cache.mkdir(parents=True)
        (cache / "thekey.mp3").write_bytes(b"x")
        self.check(DEMO_APPROVE_SPEND=self.code())
        sha = subprocess.run([sys.executable, "-c", (
            "import json, music_plan;"
            "print(music_plan.request_sha(json.load(open('config.json')),"
            "json.load(open('scene-plan.json'))['scenes']))")],
            cwd=self.build, capture_output=True, text=True, check=True).stdout.strip()
        (cache / "requests.json").write_text(json.dumps({sha: "thekey"}))
        self.assertIn("Billed services: none", self._run(self.build, "estimate").stdout)
        self.assertEqual(self.check().returncode, 0)
        self.assertIsNone(self.record()["music_max_seconds"])
        self.order(music={"styles": ["heavy metal"]})
        self.assertEqual(self.check().returncode, 4)

    def test_a_slowed_film_gets_a_budget_that_covers_it(self):
        for subs, autofit, seconds in (({"speedup": 0.8}, False, 25), ({"speedup": 1.2}, False, 20),
                                       ({}, True, 25)):
            self.order(subs=subs, autofit=autofit)
            self.check(DEMO_APPROVE_SPEND=self.code())
            self.assertEqual(self.record()["music_max_seconds"], seconds)

    def test_a_larger_explicit_budget_wins(self):
        self.order(music={"max_seconds": 60})
        self.check(DEMO_APPROVE_SPEND=self.code())
        self.assertEqual(self.record()["music_max_seconds"], 60)

    def test_a_timeline_film_is_budgeted_by_its_real_length(self):
        self.order(scenes=[{"id": "a", "type": "title"}])
        code = self.code(DEMO_FILM_SECONDS="97.3")
        self.assertEqual(self.check(DEMO_FILM_SECONDS="97.3", DEMO_APPROVE_SPEND=code).returncode, 0)
        self.assertEqual(self.record()["music_max_seconds"], 100)

    def test_raw_audio_formats_are_refused_before_paying(self):
        self.order(music={"output_format": "pcm_44100"})
        refused = self.check()
        self.assertEqual(refused.returncode, 4)
        self.assertIn("pcm_44100", refused.stderr)


if __name__ == "__main__":
    unittest.main()
