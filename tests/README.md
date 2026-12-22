# Tests

Unit tests for the pure logic behind the timing-safety and scene-duration features.
No extra dependencies — Python stdlib `unittest` only (Python is already a skill prereq).

```bash
python3 -m unittest discover -s tests
```

| Test file | Covers |
|---|---|
| `test_timing_util.py` | `speech_end_seconds`, `check_alignment` (P0-1 gate), `predict_video_seconds` (validated Σraw/speedup−crossfade model), `estimate_vo_seconds` (P3-1 dry run) |
| `test_normalize.py` | `decide_normalization` — trim/pad/none decision for `duration:` (P0-3) |
| `test_fetch_music.py` | `fetch-music.py`: manifest lookup, per-user cache, sha256 rejection, alternate fallback (file:// fixtures, no network) |
| `test_make_music.py` | `make-music.sh`: bed length follows the video in every mode, library failure falls back with a WARNING (needs ffmpeg + bash) |
| `test_glow_check.py` | `glow_check.mjs`: glow/highlight selector must match exactly one node (needs node) |
| `test_paint_guard.py` | `paint_guard.mjs`: static page repaint keepalive and blank-white frame detection |
| `live_browser.py` | Shared node, ffmpeg, Playwright and Chromium launch probe; `DEMO_REQUIRE_LIVE=1` makes missing prerequisites fail live test classes |
| `test_live_browser.py` | Live browser skip/required behavior and shared-library message |
| `test_record_browser_glow.py` | `record-browser.mjs`: live glow recording and selector integration |
| `test_record_browser_paint.py` | `record-browser.mjs`: live paint guard keepalive and retry integration |
| `test_make_vo_edge.py` | `make-vo.py` free voice: script order, retry when the service returns no audio |
| `test_timeline_kit.py` | `assets/timeline/`: docs and example match the engine; live stills and frames of the example film (set `DEMO_SMOKE_NODE_MODULES`) |
| `test_build_copy_list.py` | Build and quick-capture script copy lists include their sibling imports (Python stdlib only) |
| `test_dry_run_plan_measured.py` | `dry-run-plan.measured_vo`: `--plan` prefers a current `vo-words.json` over the word-count estimate |
| `test_verify_final.py` | `verify-final.py`: duration, audio, white-flash and caption checks (real clips need ffmpeg) |

These cover the decision logic; the ffmpeg/Playwright/TTS glue around them is smoke-tested
manually (see the spec's verification plan). Run the suite before committing changes to
`timing_util.py`, `check-timing.py`, `dry-run-plan.py`, or `normalize-clip.py`.
