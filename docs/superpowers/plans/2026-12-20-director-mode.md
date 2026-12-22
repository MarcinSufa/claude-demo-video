# Director Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A film where each scene carries its own narration line, scene lengths follow the measured voice, a storyboard with the real voice is shown before anything expensive runs, and 3D shots come from a small Blender kit.

**Architecture:** One pure module (`say_plan.py`) owns all timing math: compiling `say:` lines into the existing `voiceover` list, fitting scene lengths to the voice, and checking that each line plays inside its scene. Thin CLIs (`fit-scenes.py`, `make-storyboard.py`, `render-blender.py`) wire it into `build.sh`, which gains `--preview`. A director film is marked once at compile time (`"director": true` in `config.json`); every new rule keys on that marker.

**Tech Stack:** Python 3.10+ stdlib, bash, ffmpeg/ffprobe, Playwright (already used), Edge TTS (already used), Blender 4.2 or newer (only for `blender` scenes; verified on 5.3 only), unittest. No new Python or npm dependency.

**Spec:** `docs/superpowers/specs/2026-12-20-director-mode-design.md` (revision 2)

**Branch:** `feat/director-mode`. Tests from repo root: `python -m unittest discover -s tests`. Hyphenated scripts are imported in tests with the `_load` helper from `tests/test_cut_clip.py`.

**Order:** Tasks 1 to 5 ship the voice, the fit, the storyboard and the gate with no Blender. Task 6 adds card templates. Tasks 7 and 8 add 3D on top. Tasks 10 and 11 are acceptance.

## Global Constraints

- A `brand.yaml` without `say:` and without a `blender` scene builds through the same commands as on `main`: no new prerequisite, no new prompt, no gate, the same scene cache keys. One intended change: `mix-final.sh` delays the voice by `voice.leading_silence` (it was a fixed 200 ms), which only changes films that set that key to something other than 0.2.
- A director film has `scenes.speedup` 1.0. No function in `say_plan.py` takes a speedup.
- No new dependency. Blender is checked only when the plan contains a `blender` scene.
- Free tools only: Edge TTS voice, CC0 library music. No paid service is called.
- In every task that touches `assets/scripts/`, run `python assets/scripts/scripts_fingerprint.py --write assets/scripts` BEFORE the test run (else `tests/test_scripts_version.py` fails).
- Every new script that a copied script imports or that `build.sh` runs inside `.build/` is added to the `cp` list at `assets/scripts/build.sh:105` (`tests/test_build_copy_list.py` checks it).
- Text in files: no em dash and no en dash; commas, colons, parentheses or a plain hyphen.
- The repo is public: no customer name, product name, ticket id, logo or local path in any committed file, tests included. The reference film's folder is named in the task brief the implementer receives, never in the repo.
- Constants, copied from the spec: `LEAD = 0.3`, `TAIL = 1.5`, minimum scene `2 * crossfade + 0.5` (fitted or silent), binding tolerance `0.25`, in-scene pause `0.35`, scene pause default `0.5` (at least `LEAD`), retime range `0.5` to `4.0`, storyboard flags: over `3.0` words per second, silent over `2.5` s, scene over `12` s.
- Build exit codes: `2` stays "plan WARN"; `3` is new and means "no storyboard for this script".

## Review Focus

1. The voice changed but the text did not (another narrator, another rate, an edited silent `duration`): an old `.build/vo-words.json` must not be used for the fit. Pinned in Task 1 (`timing_sha`, `measured_lines`).
2. An app recording much longer than its line (20 s recording, 4 s line): the storyboard flags it, the build stops and names the scene, nothing plays at 5x. Pinned in Task 3 (`speed_factor`) and Task 4 (flag).
3. A one-word line produces a scene shorter than two crossfades: the error names the scene and says what to do. Pinned in Task 1.
4. Edge TTS returns no word times for one line of a scene (numbers or symbols only), also when the scene's other line is fine: the build stops with the scene number. Pinned in Task 1 (`missing_word_times`).
5. Imported footage: a `screen_recording` source file is byte-identical after two builds. Pinned in Task 3.

## File structure

- Create `assets/scripts/say_plan.py`: pure timing core, no I/O.
- Create `assets/scripts/fit-scenes.py`: CLI, writes `fit_duration`, `fit` (and `frames` for 3D) into `scene-plan.json` from the measured voice.
- Create `assets/scripts/make-storyboard.py`, `assets/scripts/shot-still.mjs`: the preview page, the preview record, one-frame screenshots.
- Create `assets/scripts/render-blender.py`: find Blender, render to a temporary folder, verify, encode.
- Create `assets/blender/dvkit.py`, `assets/blender/examples/{delivery_props.py,problem.py,verified.py}`.
- Create `references/director.md`, `assets/director.example.yaml`.
- Modify `apply-brand.py`, `make-vo.py`, `timing_util.py`, `dry-run-plan.py`, `plan-scenes.py`, `normalize-clip.py`, `build-scenes.sh`, `scene_cache.py`, `check-timing.py`, `mix-final.sh`, `prereqs.py`, `build.sh`, `SKILL.md`, `references/scene-config.md`, `references/workflow.md`, `assets/brand.example.yaml`, `tests/smoke_build.sh`, `.claude-plugin/plugin.json`.

---

### Task 1: Timing core (`say_plan.py`, pure)

**Files:**
- Create: `assets/scripts/say_plan.py`
- Modify: `assets/scripts/timing_util.py` (add `KNOWN_DURATIONS = {"endcards": 15.0}`), `assets/scripts/dry-run-plan.py:25` (use `timing_util.KNOWN_DURATIONS`, delete the local copy; it holds only this one entry)
- Test: `tests/test_say_plan.py`

**Interfaces:**
- Produces (seconds everywhere; `items` is the raw `scenes.sequence` list of built-in name strings or scene dicts):
  - `LEAD = 0.3`, `TAIL = 1.5`, `IN_SCENE_PAUSE = 0.35`, `SCENE_PAUSE = 0.5`
  - `scene_specs(items: list, crossfade: float) -> list[dict]`: per scene `{"say": bool, "duration": float | None}`. Raises `ValueError` naming the scene (1-based, "scene 2") for: `say` with `duration`; a speaking scene whose `pause_after` is under `LEAD`; a silent scene with neither `duration` nor a `timing_util.KNOWN_DURATIONS` type; a silent scene shorter than `2 * crossfade + 0.5`.
  - `voiceover_from_scenes(items: list, crossfade: float, leading_silence: float = 0.2) -> list[dict] | None`: `None` when no item has `say`. Otherwise items `{"text": str, "pause_after": float, "scene": int}` in order (validated through `scene_specs`).
  - `estimate_lines(voiceover: list[dict], wpm: float, leading_offset: float, per_line_overhead: float) -> list[dict]`: lines shaped like `vo-words.json` (`text`, `line_start`, `line_end`, `scene`). An empty-text item moves the clock by its pause and produces no line.
  - `fit(lines: list[dict], scenes: list[dict], crossfade: float, lead: float = LEAD, tail: float = TAIL) -> list[float]`: the length of every scene. Raises `ValueError` naming the scene when a speaking scene has no line, or its length is under `2 * crossfade + 0.5` (message contains "merge this line into a neighbour or lengthen it").
  - `check_binding(lines: list[dict], final_durations: list[float], crossfade: float, tolerance: float = 0.25) -> list[str]`: one message per line that starts before or ends after the window of its own `scene` by more than `tolerance`. Windows come from `timing_util.scene_spans(final_durations, 1.0, crossfade)` and `timing_util.scene_ownership`; the message says "scene N", the line text, and "starts" or "ends" with the overrun in seconds.
  - `timing_sha(voiceover: list[dict], voice: dict) -> str`: sha256 over text, pause_after and scene of every item, plus `voice_id`, `rate`, `pronounce` and `leading_silence` of the voice block.
  - `measured_lines(cfg: dict, words: dict | None) -> list[dict] | None`: `words["lines"]` when `words["timing_sha"]` equals `timing_sha(cfg["voiceover"], cfg.get("voice", {}))` and there is one line per non-empty item; else `None`.
  - `missing_word_times(voiceover: list[dict], word_counts: list[int]) -> list[str]`: one message per item that has `scene`, non-empty text and a count of 0.

Silence rule for `voiceover_from_scenes` (`XF` = crossfade): lines of one scene are separated by `IN_SCENE_PAUSE`; the scene's last line gets the scene's `pause_after` (default `SCENE_PAUSE`). A silent scene between two speaking scenes adds `len - XF` to the pause of the last line before it. Silent scenes before the first line become one head item `{"text": "", "pause_after": sum(len - XF) + XF / 2 + LEAD - leading_silence, "scene": <first silent index>}` (never below 0). Silent scenes after the last line add nothing.

`fit` algorithm (`T[i]` = first `line_start` of scene i):

```python
start = 0.0
for i, sc in enumerate(scenes):
    if not sc["say"]:
        length = sc["duration"]
    else:
        j = next speaking scene after i, or None
        if j is None:
            end = max(line_end of scene i's lines) + tail
        else:
            silent = sum(scenes[s]["duration"] - XF for s in range(i + 1, j))
            end = (T[j] - lead) + XF / 2 - silent
        length = end - start
    out.append(length)
    start = start + length - XF
```

- [ ] **Step 1: Write the failing tests** in `tests/test_say_plan.py` (`M(src, **kw)` builds `{"type": "html_mockup", "source": src, **kw}`)

```python
def test_no_say_returns_none(self):
    self.assertIsNone(sp.voiceover_from_scenes(["hero", M("a.html")], 0.6))

def test_lines_in_scene_order_with_scene_index(self):
    vo = sp.voiceover_from_scenes([M("a.html", say=["One.", "Two."]), M("b.html", say="Three.", pause_after=0.8)], 0.6)
    self.assertEqual([(v["text"], v["pause_after"], v["scene"]) for v in vo],
                     [("One.", 0.35, 0), ("Two.", 0.5, 0), ("Three.", 0.8, 1)])

def test_silent_scene_between_lines_extends_the_pause(self):
    vo = sp.voiceover_from_scenes([M("a.html", say="One."), M("t.html", duration=2.5), M("b.html", say="Two.")], 0.6)
    self.assertAlmostEqual(vo[0]["pause_after"], 0.5 + 1.9)

def test_leading_silent_scene_puts_the_first_word_lead_after_the_takeover(self):
    for xf, want in ((0.6, 2.3), (1.0, 2.1)):          # first word at 2.5 s and 2.3 s
        vo = sp.voiceover_from_scenes([M("t.html", duration=2.5), M("a.html", say="One.")], xf, 0.2)
        self.assertEqual((vo[0]["text"], vo[0]["scene"]), ("", 0))
        self.assertAlmostEqual(vo[0]["pause_after"], want)

def test_trailing_silent_scene_adds_no_silence(self):
    vo = sp.voiceover_from_scenes([M("a.html", say="One."), "endcards"], 0.6)
    self.assertAlmostEqual(vo[0]["pause_after"], 0.5)

def test_errors_name_the_scene(self):
    for items, word in (
        ([M("a.html", say="x", duration=3)], "scene 1"),
        ([M("a.html", say="x", pause_after=0.1)], "scene 1"),
        ([M("a.html", say="x"), M("b.html")], "scene 2"),
        ([M("a.html", say="x"), M("b.html", duration=1.5), M("c.html", say="y")], "scene 2"),   # under 1.7 s
    ):
        with self.assertRaises(ValueError) as e:
            sp.voiceover_from_scenes(items, 0.6)
        self.assertIn(word, str(e.exception))

SAY, SILENT = {"say": True, "duration": None}, {"say": False, "duration": 2.5}
SC4 = [SAY, SILENT, SAY, SAY]
L4 = [{"scene": 0, "text": "a", "line_start": 0.2, "line_end": 3.4},
      {"scene": 2, "text": "b", "line_start": 6.2, "line_end": 9.1},
      {"scene": 3, "text": "c", "line_start": 10.0, "line_end": 13.0}]

def test_fit_with_a_silent_scene(self):
    for got, want in zip(sp.fit(L4, SC4, 0.6), [4.3, 2.5, 4.4, 5.1]):
        self.assertAlmostEqual(got, want, places=3)

def test_fit_after_a_leading_silent_scene_binds(self):
    lines = [{"scene": 1, "text": "a", "line_start": 2.5, "line_end": 5.0}]
    got = sp.fit(lines, [SILENT, SAY], 0.6)
    self.assertAlmostEqual(got[0], 2.5); self.assertAlmostEqual(got[1], 4.6, places=3)
    self.assertEqual(sp.check_binding(lines, got, 0.6), [])

def test_fit_rejects_a_scene_shorter_than_two_crossfades(self):          # Review Focus 3
    lines = [{"scene": 0, "line_start": 0.2, "line_end": 0.6}, {"scene": 1, "line_start": 1.2, "line_end": 4.0}]
    with self.assertRaises(ValueError) as e:
        sp.fit(lines, [SAY, SAY], 0.6)
    self.assertIn("scene 1", str(e.exception)); self.assertIn("merge", str(e.exception))

def test_fit_rejects_a_speaking_scene_without_a_line(self):
    with self.assertRaises(ValueError) as e:
        sp.fit([{"scene": 0, "line_start": 0.2, "line_end": 3.0}], [SAY, SAY], 0.6)
    self.assertIn("scene 2", str(e.exception))

def test_binding_checks_both_ends_of_a_line(self):
    self.assertEqual(sp.check_binding(L4, [4.3, 2.5, 4.4, 5.1], 0.6), [])
    late = sp.check_binding(L4, [7.3, 2.5, 4.4, 5.1], 0.6)        # scene 1 runs 3 s long
    self.assertEqual(len(late), 2)                                  # lines of scenes 3 and 4 start early
    self.assertIn("scene 3", late[0]); self.assertIn("starts", late[0])
    short = sp.check_binding(L4, [3.3, 2.5, 4.4, 5.1], 0.6)       # scene 1 is cut 1 s short
    self.assertEqual(len(short), 2)                                 # lines of scenes 1 and 3 run past their cut
    self.assertIn("scene 1", short[0]); self.assertIn("ends", short[0])

V = {"voice_id": "en-US-AndrewNeural", "rate": "+0%"}
A = [{"text": "One.", "pause_after": 0.5, "scene": 0}]

def test_timing_sha_follows_pauses_and_the_voice(self):                  # Review Focus 1
    base = sp.timing_sha(A, V)
    self.assertNotEqual(base, sp.timing_sha([{**A[0], "pause_after": 2.4}], V))
    for change in ({"rate": "+20%"}, {"voice_id": "en-GB-RyanNeural"}, {"leading_silence": 0.5}, {"pronounce": {"CG": "see gee"}}):
        self.assertNotEqual(base, sp.timing_sha(A, {**V, **change}))

def test_measured_lines_only_for_a_matching_complete_file(self):         # Review Focus 1
    cfg = {"voiceover": A, "voice": V}
    line = {"scene": 0, "text": "One.", "line_start": 0.2, "line_end": 0.9}
    self.assertEqual(sp.measured_lines(cfg, {"timing_sha": sp.timing_sha(A, V), "lines": [line]}), [line])
    self.assertIsNone(sp.measured_lines({**cfg, "voice": {**V, "rate": "+20%"}}, {"timing_sha": sp.timing_sha(A, V), "lines": [line]}))
    self.assertIsNone(sp.measured_lines(cfg, {"timing_sha": sp.timing_sha(A, V), "lines": []}))
    self.assertIsNone(sp.measured_lines(cfg, None))

def test_a_line_without_word_times_is_reported_with_its_scene(self):     # Review Focus 4
    vo = [{"text": "$42,000.", "pause_after": 0.35, "scene": 2}, {"text": "Saved every month.", "pause_after": 0.5, "scene": 2}]
    msgs = sp.missing_word_times(vo, [0, 3])
    self.assertEqual(len(msgs), 1); self.assertIn("scene 3", msgs[0]); self.assertIn("$42,000.", msgs[0])
    self.assertEqual(sp.missing_word_times([{"text": "x", "pause_after": 0.5}], [0]), [])   # not a director item

def test_estimate_lines(self):
    w23 = " ".join(["word"] * 23)                       # 12.0 s at 115 wpm
    two = sp.estimate_lines([{"text": w23, "pause_after": 0.5, "scene": 0}, {"text": w23, "pause_after": 0.5, "scene": 1}], 115, 0.2, 0.0)
    self.assertAlmostEqual(two[0]["line_end"], 12.2); self.assertAlmostEqual(two[1]["line_start"], 12.7)
    head = sp.estimate_lines([{"text": "", "pause_after": 2.3, "scene": 0}, {"text": w23, "pause_after": 0.5, "scene": 1}], 115, 0.2, 0.0)
    self.assertEqual(len(head), 1); self.assertAlmostEqual(head[0]["line_start"], 2.5)
```

- [ ] **Step 2: Run** `python -m unittest tests.test_say_plan -v`. Expected: FAIL, `say_plan.py` not found.
- [ ] **Step 3: Implement `say_plan.py`** with the signatures above; move `KNOWN_DURATIONS` into `timing_util.py`.
- [ ] **Step 4: Regenerate** the scripts fingerprint, then **run** `python -m unittest discover -s tests`. Expected: all pass (`test_dry_run_plan_endcards.py` stays green).
- [ ] **Step 5: Commit** `feat: timing core that binds narration lines to scenes`

---

### Task 2: `say:` through compile, voice and `--plan`

**Files:**
- Create: `assets/scripts/fit-scenes.py`
- Modify: `assets/scripts/apply-brand.py:101-114` (`runtime_config`), `assets/scripts/make-vo.py:65-83, 111-153`, `assets/scripts/dry-run-plan.py:28-37, 138-162, 184-229`, `assets/scripts/build.sh:105`, `tests/smoke_build.sh:115` (plan tier)
- Test: `tests/test_apply_brand_say.py`, `tests/test_fit_scenes.py`, `tests/test_dry_run_plan_fit.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `config.json` of a director film: `"director": true`; `voiceover` items carry `scene`; `subs.speedup` is `"1.0"` and `scenes.speedup` is `1.0` (the two places read, at `assemble.sh:20` and `build.sh:117`).
  - `vo-words.json`: each line carries `scene` when its item had one; an empty-text item produces no line; top level carries `timing_sha` (beside the existing `script_sha`).
  - `fit-scenes.py`, run inside `.build/` after `make-vo.py`: exit 0 and no change when the film is not a director film; exit 1 with `fit: vo-words.json does not match this script, run make-vo.py` when `measured_lines` returns `None`; exit 1 with the `ValueError` text on a fit error; else writes the plan and prints one row per scene (id, type, seconds, `say` or `silent`). It never estimates.
  - `fit_scenes.apply(plan: list[dict], durations: list[float], items: list) -> None` (pure, mutates entries): `fit_duration` (3 decimals); `fit` = the item's `fit:` or the default (`speed` for `browser_capture` and `screen_recording`, `trim` otherwise), `ValueError` naming the scene on any other value; `frames = round(fit_duration * 30)` on a `blender` entry.
  - `dry-run-plan.py`, director film: lengths come from `say_plan.fit` over `measured_lines`, else over `estimate_lines` with the values `resolve_wpm` returns; it prints `fit: measured` or `fit: estimated, no matching voice file`; a fit error prints the message and exits 1.

- [ ] **Step 1: Write the failing tests**

`tests/test_apply_brand_say.py` (`subs` values are strings, as `build_substitutions` makes them at `apply-brand.py:206-207`; `SUBS = {"speedup": "1.2", "crossfade": "0.6"}`):

```python
SEQ = [{"type": "html_mockup", "source": "a.html", "say": "One."},
       {"type": "html_mockup", "source": "b.html", "say": "Two."}]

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
        with self.assertRaises(SystemExit) as e:
            ab.runtime_config({"scenes": {"sequence": SEQ}, **extra}, dict(SUBS), {})
        self.assertIn(word, str(e.exception))

def test_film_without_say_is_unchanged(self):
    brand = {"voiceover": [{"text": "x", "pause_after": 0.5}], "scenes": {"arc": "short"}}
    cfg = ab.runtime_config(brand, {}, {})                   # empty subs must not raise
    self.assertEqual(cfg["voiceover"], brand["voiceover"])
    self.assertNotIn("director", cfg); self.assertEqual(cfg["subs"], {})
```

`tests/test_fit_scenes.py`:

```python
def test_apply_writes_length_mode_and_blender_frames(self):
    plan = [{"id": "s1", "type": "blender"}, {"id": "s2", "type": "html_mockup", "duration": 2.5},
            {"id": "s3", "type": "screen_recording"}, {"id": "s4", "type": "screen_recording"}]
    items = [{"type": "blender"}, {"type": "html_mockup"}, {"type": "screen_recording"}, {"type": "screen_recording", "fit": "trim"}]
    fs.apply(plan, [6.0, 2.5, 4.0, 4.0], items)
    self.assertEqual([p["fit_duration"] for p in plan], [6.0, 2.5, 4.0, 4.0])
    self.assertEqual([p["fit"] for p in plan], ["trim", "trim", "speed", "trim"])
    self.assertEqual(plan[0]["frames"], 180); self.assertNotIn("frames", plan[1])

def test_stale_voice_file_stops_the_fit(self):                           # Review Focus 1
    # temp dir: director config.json, scene-plan.json, vo-words.json whose timing_sha is from another rate
    # main() -> exit 1, message contains "does not match"; scene-plan.json is unchanged

def test_a_film_without_say_is_left_alone(self):
    # temp dir: config.json without "director" -> main() exits 0, scene-plan.json byte-identical
```

`tests/test_dry_run_plan_fit.py`: `scene_duration({"type": "html_mockup", "fit_duration": 4.3})` returns `(4.3, False)`; a pinned `duration` still wins when both exist; `director_lengths(cfg, plan, words=None, wpm=115, leading_offset=0.2, per_line_overhead=0.0)` returns `(lengths, "estimated")` and with a matching `words` returns `(lengths, "measured")`.

- [ ] **Step 2: Run** the three test modules. Expected: FAIL (`runtime_config` ignores `say`, `fit-scenes.py` missing).
- [ ] **Step 3: Implement**
  - `apply-brand.py` `runtime_config`: when any `scenes.custom_scenes` item has `say`, exit with `brand.yaml: say: works only under scenes.sequence, move the scenes there`. When no `scenes.sequence` item has `say`, return today's dict untouched (do not read `subs`). Otherwise refuse the four cases in the test, compile with `voiceover_from_scenes(items, float(subs.get("crossfade", "0.6")), float(voice.get("leading_silence", 0.2)))`, set the marker and both speedup values; convert `ValueError` to `sys.exit("brand.yaml: " + message)`.
  - `make-vo.py`: an item with empty `text` runs no TTS and adds only its pause (kept out of the calibration lists and out of `lines`); each line gets `scene` when its item has one; call `say_plan.missing_word_times` and exit 1 with its messages; write `timing_sha`; after the concat, probe `vo.mp3` and, in a director film, exit 1 when its length differs from the computed track length by more than 0.1 s (`voice track is X s, word times assume Y s`).
  - `dry-run-plan.py`: `scene_duration` returns the pinned `duration`, else `fit_duration`, else the known length; new `director_lengths(...)` as in the test, called from `main` for a director film to set `fit_duration` on the in-memory plan before the table; `measured_vo` uses `say_plan.measured_lines` for a director film.
  - `build.sh`: add `say_plan.py fit-scenes.py` to the cp list. (`fit-scenes.py` is wired into the build in Task 3.)
  - `tests/smoke_build.sh` plan tier: a second scaffold, the director fixture: `html_mockup` with `say:`, silent `html_mockup` with `duration: 2.5`, `html_mockup` with a two-line `say:`. Assert `--plan` exits 0, prints `fit: estimated` and a predicted length (not "indeterminate").
- [ ] **Step 4: Regenerate** the scripts fingerprint, then **run** `python -m unittest discover -s tests && bash tests/smoke_build.sh`. Expected: all pass, plan tier prints both scaffolds OK.
- [ ] **Step 5: Commit** `feat: say lines per scene, lengths fitted to the voice in --plan`

---

### Task 3: Fit at build time, one voice timeline, the hard binding check

**Files:**
- Modify: `assets/scripts/normalize-clip.py`, `assets/scripts/plan-scenes.py:283-288, 335`, `assets/scripts/build-scenes.sh:180-183` (fit step after the pristine copy), `assets/scripts/scene_cache.py:25-28`, `assets/scripts/check-timing.py` (new gate called from `main`), `assets/scripts/mix-final.sh:39, 47`, `assets/scripts/build.sh:237`, `tests/smoke_build.sh:131` (full tier)
- Test: `tests/test_normalize.py`, `tests/test_scene_cache.py`, `tests/test_check_timing_binding.py`, `tests/test_plan_scenes_director.py`

**Interfaces:**
- Consumes: `fit_duration`, `fit` on plan entries (Task 2), `say_plan.check_binding` (Task 1).
- Produces:
  - `normalize-clip.py <mp4> <seconds> [--mode trim|speed]`; `normalize_clip.speed_factor(src_seconds: float, target_seconds: float) -> float`, raising `ValueError` outside `0.5` to `4.0` with the message `20.0 s recording into 4.0 s (5.0x), limit 0.5x to 4.0x`.
  - `plan-scenes.py`: `retarget_screen_recording(entry, director: bool = False)` retargets when the mascot is enabled or `director` is true; `main` passes `bool(cfg.get("director"))`.
  - `scene_cache.cache_key` ignores `fit_duration` and `fit` when present. `VERSION` stays `"4"`.
  - `check-timing.py`: `binding_failures(words: dict, final_durations: list[float], crossfade: float) -> list[str]`; in a director film a non-empty result prints each message and exits 1.
  - `mix-final.sh`: `adelay` in milliseconds from `voice.leading_silence` in `config.json` (default 0.2).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_normalize.py
def test_speed_factor(self):
    self.assertAlmostEqual(nc.speed_factor(12.0, 6.0), 2.0)

def test_speed_factor_refuses_a_recording_far_longer_than_its_line(self):    # Review Focus 2
    with self.assertRaises(ValueError) as e:
        nc.speed_factor(20.0, 4.0)
    self.assertIn("5.0x", str(e.exception))

# tests/test_scene_cache.py
def test_fit_fields_do_not_change_the_key(self):
    e = {"id": "s1", "type": "html_mockup", "mp4": "videos/s1.mp4"}
    self.assertEqual(sc.cache_key(e), sc.cache_key({**e, "fit_duration": 4.3, "fit": "trim"}))

def test_blender_frames_change_the_key(self):
    e = {"id": "s1", "type": "blender", "mp4": "videos/s1.mp4", "frames": 150}
    self.assertNotEqual(sc.cache_key(e), sc.cache_key({**e, "frames": 180}))

# tests/test_plan_scenes_director.py
def test_director_film_never_points_a_scene_at_the_users_file(self):         # Review Focus 5
    e = {"id": "s2", "type": "screen_recording", "mp4": "/p/footage/flow.mp4", "source": "/p/footage/flow.mp4",
         "mascot_plan": {"enabled": False}}
    ps.retarget_screen_recording(e, director=True)
    self.assertEqual(e["mp4"], "videos/s2_screen.mp4"); self.assertEqual(e["source"], "/p/footage/flow.mp4")
```

`tests/test_check_timing_binding.py`: `binding_failures` with the `L4` lines from Task 1 as `{"lines": L4}`: `[]` for `[4.3, 2.5, 4.4, 5.1]`, two messages for `[7.3, 2.5, 4.4, 5.1]`, two for `[3.3, 2.5, 4.4, 5.1]`, and `[]` when no line has `scene`.

- [ ] **Step 2: Run** the four modules. Expected: FAIL.
- [ ] **Step 3: Implement**
  - `normalize-clip.py`: `--mode speed` retimes with `setpts=PTS/<factor>,fps=30` and `-an` to exactly the target length; `trim` is today's behaviour.
  - `build-scenes.sh`: after the block that ships the pristine clip (`cp "$mp4.capture.mp4" "$mp4"`, line 182), when the entry has `fit_duration`: `normalize-clip.py "$mp4" <fit_duration> --mode <fit>`. The pristine `.capture.mp4` is never fitted, so a changed line re-fits from the original. On a `speed_factor` error print `scene <id>: <message>. Shorten the recording or lengthen the line.` and exit 1.
  - `scene_cache.py`: drop `fit_duration` and `fit` beside `mascot_plan` in `cache_key`.
  - `check-timing.py`: probe `.normalized/s{i}.mp4` as `_check_scene_alignment` does; the new gate is its own function outside that function's catch-all `except`; in a director film a probe failure exits 1.
  - `mix-final.sh`: read the delay once (`"$PY" -c` over `config.json`), use it in both `adelay` filters.
  - `build.sh`: after `make-vo.py` (line 237) run `"$PY" fit-scenes.py`.
  - `tests/smoke_build.sh` full tier: add to the director fixture a `screen_recording` scene with `say:` whose source is a 6 s clip made with `ffmpeg -f lavfi -i testsrc`, plus `voice.leading_silence: 0.5` and `music: { mode: none }`. Build it twice. Assert: the build prints `scene alignment OK`; the sha256 of the source clip is the same before and after both builds; the first sound of `final.mp4` (ffmpeg `silencedetect`, first `silence_end`) is between 0.45 and 0.85 s.
- [ ] **Step 4: Regenerate** the scripts fingerprint, then **run** `python -m unittest discover -s tests && bash tests/smoke_build.sh` on a machine with node, edge-tts and Playwright. Expected: all pass, full tier included.
- [ ] **Step 5: Prove the gate.** In the built smoke project, edit one `fit_duration` in `.build/scene-plan.json` by +3 s, rerun `bash build-scenes.sh && bash assemble.sh && python check-timing.py videos/final-rough.mp4 vo-words.json` inside `.build/`. Expected: exit 1 and a message naming the line. Revert.
- [ ] **Step 6: Commit** `feat: fit scene clips to the voice and fail the build on a misplaced line`

---

### Task 4: `--preview` storyboard

**Files:**
- Create: `assets/scripts/make-storyboard.py`, `assets/scripts/shot-still.mjs`
- Modify: `assets/scripts/build.sh` (flag; cp list; preview branch after the `--plan` branch at 123-126; lines 208, 217 and 228-234 become functions `require_edge_tts`, `link_node_modules`, `start_server` so both paths call them; `require_edge_tts` uses `"$PY"`, line 208 uses bare `python`)
- Test: `tests/test_make_storyboard.py`

**Interfaces:**
- Consumes: fitted `scene-plan.json`, `config.json`, `vo-words.json`, `vo.mp3`.
- Produces:
  - `scene_rows(plan: list[dict], items: list, lines: list[dict], crossfade: float, source_info: dict[str, dict] | None = None) -> list[dict]`: per scene `id`, `type`, `ref` (the item's `source`, `script` or `url` as the user wrote it, or the built-in name), `note`, `start`, `end` (the time the scene owns the picture, from `timing_util.scene_ownership`), `lines: list[str]`, `wps: float | None` (words of the scene's lines over their spoken seconds), `flags: list[str]`. `source_info[id]` is `{"missing": bool, "seconds": float | None}`, gathered by the CLI.
  - Flags, exact strings: `"fast: 5.0 words per second"` (above 3.0); `"silent for 3.4 s"` (silent, above 2.5, not `endcards`); `"long: 13.9 s"` (above 12); `"retime: 20.0 s recording into 4.0 s (5.0x), limit 0.5x to 4.0x"` (a `fit: speed` scene, from `normalize_clip.speed_factor`); `"missing: mockups/title.html"`.
  - `build_html(rows: list[dict], stills: dict[str, str], audio_b64: str, title: str, target_seconds: float | None, leading_offset: float) -> str`: one self-contained UTF-8 page; each scene is `<section id="<scene id>">`; an `<audio>` element with the narration; an inline script holding `leadingOffset = <value>` that adds class `on` to the section whose `start <= currentTime + leadingOffset < end`.
  - `shot-still.mjs <url> <out.jpg> [settle_ms]`: one 1920x1080 screenshot through `chromium_launch.mjs`.
  - `build.sh --preview` writes `videos/storyboard.html` in the project and prints its path, the total length and every flag.

- [ ] **Step 1: Write the failing tests**

```python
PLAN = [{"id": "s1", "type": "blender", "fit_duration": 4.3, "fit": "trim"},
        {"id": "s2", "type": "html_mockup", "fit_duration": 4.0, "duration": 4.0, "fit": "trim"},
        {"id": "s3", "type": "html_mockup", "fit_duration": 14.2, "fit": "trim"}]
ITEMS = [{"type": "blender", "script": "shots/problem.py", "note": "two trucks arrive", "say": "..."},
         {"type": "html_mockup", "source": "mockups/title.html", "duration": 4.0},
         {"type": "html_mockup", "source": "mockups/t.html", "say": "..."}]
LINES = [{"scene": 0, "line_start": 0.2, "line_end": 3.4,       # 16 words in 3.2 s
          "text": "One order, two mixes. The app plans two trucks. The customer wants one. Nobody noticed it."},
         {"scene": 2, "line_start": 7.7, "line_end": 9.7, "text": "Zażółć gęślą jaźń."}]

def test_rows_carry_owned_times_lines_notes_and_flags(self):
    r = ms.scene_rows(PLAN, ITEMS, LINES, 0.6)
    self.assertEqual([(x["id"], x["ref"]) for x in r],
                     [("s1", "shots/problem.py"), ("s2", "mockups/title.html"), ("s3", "mockups/t.html")])
    self.assertEqual(r[0]["note"], "two trucks arrive")
    self.assertEqual(r[0]["flags"], ["fast: 5.0 words per second"])
    self.assertEqual(r[1]["flags"], ["silent for 3.4 s"])          # owns 4.0 to 7.4
    self.assertEqual(r[2]["flags"], ["long: 13.9 s"])              # owns 7.4 to 21.3

def test_endcards_are_never_flagged_silent(self):
    r = ms.scene_rows([PLAN[0], {"id": "s2", "type": "endcards", "fit_duration": 15.0, "fit": "trim"}],
                      [ITEMS[0], "endcards"], LINES[:1], 0.6)
    self.assertEqual(r[1]["flags"], ["long: 14.7 s"])

def test_missing_sources_and_bad_retimes_are_flags_not_errors(self):         # Review Focus 2
    plan = [{"id": "s1", "type": "screen_recording", "fit_duration": 4.0, "fit": "speed"}, PLAN[2]]
    items = [{"type": "screen_recording", "source": "footage/flow.mp4", "say": "..."}, ITEMS[2]]
    lines = [{"scene": 0, "line_start": 0.2, "line_end": 2.2, "text": "Here is the flow."}, {**LINES[1], "scene": 1}]
    info = {"s1": {"missing": False, "seconds": 20.0}, "s3": {"missing": True, "seconds": None}}
    r = ms.scene_rows(plan, items, lines, 0.6, info)
    self.assertEqual(r[0]["flags"], ["retime: 20.0 s recording into 4.0 s (5.0x), limit 0.5x to 4.0x"])
    self.assertIn("missing: mockups/t.html", r[1]["flags"])

def test_html_is_self_contained_and_keeps_non_ascii(self):
    html = ms.build_html(ms.scene_rows(PLAN, ITEMS, LINES, 0.6), {"s1": "QUJD"}, "QUJD", "Demo", 60, 0.2)
    for needle in ('<meta charset="utf-8">', 'id="s1"', 'id="s3"', "Zażółć gęślą jaźń.", "two trucks arrive",
                   "data:audio/mpeg;base64,QUJD", "leadingOffset = 0.2"):
        self.assertIn(needle, html)
    self.assertNotIn("http://", html); self.assertNotIn("https://", html)

def test_scene_without_a_still_gets_a_placeholder(self):
    html = ms.build_html(ms.scene_rows(PLAN, ITEMS, LINES, 0.6), {}, "QUJD", "Demo", None, 0.2)
    self.assertIn("shots/problem.py", html); self.assertIn("placeholder", html)
```

- [ ] **Step 2: Run** `python -m unittest tests.test_make_storyboard -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Preview branch in `build.sh`: refuse a film that is not a director film (`--preview needs say: lines under scenes.sequence`, exit 1); `require_edge_tts`; copy mockups; `make-vo.py`; `fit-scenes.py`; then per scene one still into `.preview/<id>.jpg`, first that works: middle frame of the scene's clip when the scene cache says it is current (the same check `build-scenes.sh` makes before recording); middle frame of a `screen_recording` source (ffmpeg, 640 wide); `shot-still.mjs` for an `html_mockup` whose file exists (only when node and Playwright exist; then `link_node_modules` and `start_server`). A failed or unavailable still prints one `preview: no still for <id> (<reason>)` line and is skipped. Then `make-storyboard.py` (probes each source for `source_info`), copy to `$ROOT/videos/storyboard.html`. Preview never records `browser_capture` scenes and never fails because a source file is missing.
- [ ] **Step 4: Regenerate** the scripts fingerprint, then **run** `python -m unittest discover -s tests`. Then, in the director fixture from Task 2 with one mockup file deleted, run `bash scripts/build.sh --preview`. Expected: exit 0, a `missing:` flag for that scene. Open `videos/storyboard.html`, press play: the highlighted scene changes at each cut and each line is heard over its own scene.
- [ ] **Step 5: Commit** `feat: storyboard preview with the real narration`

---

### Task 5: Preview gate

**Files:**
- Modify: `assets/scripts/say_plan.py` (one function), `assets/scripts/make-storyboard.py` (write and check), `assets/scripts/build.sh` (gate right after the `--plan` branch, before the mockup copy and mascot generation), `tests/smoke_build.sh`
- Test: `tests/test_preview_gate.py`

**Interfaces:**
- Produces:
  - `say_plan.preview_sha(cfg: dict) -> str`: sha256 of the `scenes`, `voiceover` and `voice` blocks (`json.dumps(..., sort_keys=True)`).
  - `make-storyboard.py` ends by writing `preview.json` (`{"sha": ..., "time": ...}`) in `.build/`; `make-storyboard.py --check` exits 0 when the film is not a director film or the sha matches, exit 3 when the file is missing, unreadable or differs.
  - Gate message, exact: `No storyboard for this script. Run: bash scripts/build.sh --preview, show videos/storyboard.html to the user, and build after their OK.`

- [ ] **Step 1: Write the failing tests**

```python
def test_sha_follows_everything_the_viewer_hears_or_sees_cut(self):
    base = cfg_with_say("One.")                       # helper: 2-scene director config
    for change in (lambda c: c["voiceover"][0].update(text="One, changed."),
                   lambda c: c["voiceover"][0].update(pause_after=1.5),
                   lambda c: c["voice"].update(rate="+20%"),
                   lambda c: c["scenes"]["sequence"][1].update(fit="speed"),
                   lambda c: c["scenes"].update(crossfade_seconds=1.0)):
        edited = copy.deepcopy(base); change(edited)
        self.assertNotEqual(sp.preview_sha(base), sp.preview_sha(edited))
    self.assertEqual(sp.preview_sha(base), sp.preview_sha({**base, "palette": {"bg": "#000000"}}))

def test_check_exit_codes(self):
    # temp dir: director config.json, no preview.json -> 3; after a write -> 0; after a say edit -> 3;
    # preview.json holding "{" -> 3; a config without "director" and no preview.json -> 0
```

- [ ] **Step 2: Run** `python -m unittest tests.test_preview_gate -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the function, the two `make-storyboard.py` paths and the `build.sh` gate. `--plan` and `--preview` never run the gate.
- [ ] **Step 4: Regenerate** the scripts fingerprint, then **run** `python -m unittest discover -s tests && bash tests/smoke_build.sh`. Smoke: in the plan tier a plain `bash scripts/build.sh` on the director fixture exits 3 with the message (the gate fires before any prerequisite check); the full tier runs `--preview` before its build.
- [ ] **Step 5: Commit** `feat: a director film builds only after its storyboard was generated`

---

### Task 6: Card templates filled from `brand.yaml`

Cards were 65% of the reference film and the largest hand-made cost. A scene can name a card template and its fields instead of an HTML file; the compile step renders it with the brand palette.

**Files:**
- Create: `assets/scripts/cards.py` (pure), `assets/templates/cards/{title,problem,metric,evidence,cta}.html`
- Modify: `assets/scripts/apply-brand.py` (compile step), `assets/scripts/make-storyboard.py` (a card scene is never `missing:`, its `ref` is `card: <name>`), `assets/scripts/build.sh:105` (cp list), `SKILL.md:118` (scaffold already copies `templates/*` recursively: check), `assets/brand.example.yaml` (one commented card example)
- Test: `tests/test_cards.py`

**Interfaces:**
- Produces:
  - Scene item form: `{ type: html_mockup, card: <name>, fields: {...}, say: ... }`. `card:` and `source:` together is an error naming the scene. Works in films with and without `say:`.
  - `cards.CARDS: dict[str, dict]`: per template the required and optional fields:
    - `title`: required `title`; optional `subtitle`
    - `problem`: required `title`; optional `label` (default `"Bug report"`), `body`, `meta` (list of short strings, at most 4)
    - `metric`: required `before`, `after` (each `{value: str, caption: str}`); optional `label`
    - `evidence`: required `image` (path relative to the project root); optional `caption`, `zoom` (`{x: 0..1, y: 0..1, scale: 1..4}`, default no zoom)
    - `cta`: required `title`; optional `command`, `url`
  - `cards.render_card(name: str, fields: dict, subs: dict, project_root: str, template_dir: str) -> str`: the filled HTML. Every text field is HTML-escaped. `evidence.image` is embedded as a `data:` URI (png, jpg, webp by extension). Raises `ValueError` for an unknown card (message lists the known names), a missing required field, an unknown field, a `meta` list over 4, a missing image file, or a zoom value out of range.
  - Templates use the existing `{{placeholder}}` substitution from `apply-brand.py` for palette and fonts (the same keys `templates/endcards.html` uses) plus `{{card_*}}` keys for fields. Each template is 1920x1080, has the inline background guard of `assets/mockup.example.html`, and an inline script that shrinks a text block's font size until it fits its box (no text overflow at any field length up to 400 characters).
  - Compile step in `apply-brand.py`: for each `scenes.sequence` or `scenes.custom_scenes` item with `card:`, writes `.build/card-<1-based index>.html` and sets the compiled item's `source` to that file name; `ValueError` becomes `sys.exit("brand.yaml: scene N: " + message)`. Rendered before `plan-scenes.py` runs, so the plan sees an ordinary `html_mockup`. A card scene goes through the scene cache unchanged: the cache key covers the rendered file (check `scene_cache.dep_files_for` reads `html_source`; if it resolves against the project and not `.build/`, make it find the rendered card).

- [ ] **Step 1: Write the failing tests** in `tests/test_cards.py`

```python
SUBS = {"palette_bg": "#0a0705", "palette_fg": "#dcd7cf", "palette_accent": "#dbaf71"}   # plus whatever keys the templates use

def test_each_card_renders_with_only_its_required_fields(self):
    req = {"title": {"title": "One order, one truck"}, "problem": {"title": "Two trucks for one order"},
           "metric": {"before": {"value": "2", "caption": "trucks"}, "after": {"value": "1", "caption": "truck"}},
           "evidence": {"image": "shot.png"}, "cta": {"title": "One command"}}
    for name, fields in req.items():
        html = cards.render_card(name, fields, SUBS, self.root, TEMPLATES)      # self.root holds a 1x1 shot.png
        self.assertIn('<meta charset="utf-8">', html); self.assertNotIn("{{", html)

def test_text_is_escaped(self):
    html = cards.render_card("title", {"title": "<script>x</script> & co"}, SUBS, self.root, TEMPLATES)
    self.assertIn("&lt;script&gt;x&lt;/script&gt; &amp; co", html); self.assertNotIn("<script>x", html)

def test_errors_name_the_problem(self):
    for name, fields, word in (("poster", {}, "title, problem, metric, evidence, cta"),
                               ("title", {}, "title"),
                               ("title", {"title": "x", "colour": "red"}, "colour"),
                               ("problem", {"title": "x", "meta": ["a", "b", "c", "d", "e"]}, "meta"),
                               ("evidence", {"image": "nope.png"}, "nope.png"),
                               ("evidence", {"image": "shot.png", "zoom": {"x": 0.5, "y": 0.5, "scale": 9}}, "scale")):
        with self.assertRaises(ValueError) as e:
            cards.render_card(name, fields, SUBS, self.root, TEMPLATES)
        self.assertIn(word, str(e.exception))

def test_evidence_image_is_embedded(self):
    html = cards.render_card("evidence", {"image": "shot.png", "caption": "Zażółć"}, SUBS, self.root, TEMPLATES)
    self.assertIn("data:image/png;base64,", html); self.assertIn("Zażółć", html)
    self.assertNotIn("shot.png", html)

def test_compile_writes_the_card_and_points_the_scene_at_it(self):
    # runtime_config / main of apply-brand on a temp project with
    # sequence [{type: html_mockup, card: title, fields: {title: "x"}, say: "One."}]
    # -> .build/card-1.html exists, compiled item source == "card-1.html", no "card" error
    # and {type: html_mockup, card: title, source: a.html} exits with "scene 1"
```

- [ ] **Step 2: Run** `python -m unittest tests.test_cards -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `cards.py`, the five templates and the compile step. Design: one shared look (palette, the brand fonts, generous margins, large type: title 96 px or more, body 40 px or more, readable on a phone in a Slack thread); `metric` shows before and after side by side with the after value in the accent colour; `evidence` shows the image large with an optional zoom into a region and a short caption; `cta` shows the command in a monospace box.
- [ ] **Step 4: Look at each card.** Render each of the five with short fields and with 400-character fields, take a 1920x1080 screenshot of each (`shot-still.mjs` from Task 4), open the ten images and check: no text outside its box, no text under 32 px, contrast of text on background at least 4.5:1. Fix and repeat until all ten pass.
- [ ] **Step 5: Regenerate** the scripts fingerprint, then **run** `python -m unittest discover -s tests && bash tests/smoke_build.sh`. Add one card scene to the director fixture in the smoke plan and full tiers.
- [ ] **Step 6: Commit** `feat: card templates filled from brand.yaml`

---

### Task 7: `blender` scene type

**Files:**
- Create: `assets/scripts/render-blender.py`
- Modify: `assets/scripts/plan-scenes.py:157-280` (`custom_arc`), `assets/scripts/build-scenes.sh:112-146`, `assets/scripts/scene_cache.py:67-100`, `assets/scripts/prereqs.py`, `assets/scripts/build.sh:105, 111, 210-214` and the preview branch, `SKILL.md:118-120` (scaffold), `references/workflow.md:220` (re-copy line)
- Test: `tests/test_render_blender.py`, `tests/test_prereqs.py`, `tests/test_scene_cache.py`, `tests/test_plan_scenes_blender.py`

**Interfaces:**
- Consumes: `frames` on a blender plan entry (Task 2); absent in a film without `say:`, then `--frames` is not passed and the shot uses its own default.
- Produces:
  - Plan entry: `{"id", "type": "blender", "mp4": "videos/<id>.mp4", "script": <absolute path>, "samples": 48, "pct": 100}`. A missing script file is not a plan error. Mascot disabled, like `diorama`.
  - `find_blender(env: Mapping, which: Callable[[str], str | None], glob: Callable[[str], list[str]]) -> str | None`: `env["BLENDER"]`, then `which("blender")`, then the newest match of `C:/Program Files/Blender Foundation/Blender */blender.exe`, then `/Applications/Blender.app/Contents/MacOS/Blender`.
  - `blender_cmd(blender: str, kit_dir: str, script: str, out_dir: str, frames: int | None, pct: int, samples: int, stills: list[int] | None = None) -> list[str]`, exactly: `[blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", "import sys; sys.path[:0] = [<repr(kit_dir)>, <repr(dirname(script))>]", "-P", script, "--", out_dir, "--pct", str(pct), "--samples", str(samples)]` plus `["--frames", str(frames)]` when set and `["--still", "<frame numbers joined by commas>"]` when stills are given (`[60, 150]` gives `"60,150"`).
  - `missing_frames(out_dir: str, frames: int | None) -> list[str]`: the names among `f0001.png .. f{frames:04d}.png` that are absent or empty; with `frames=None`, `["f0001.png"]` when the folder has no frame, plus any empty file or gap in the run.
  - `encode_cmd(frames_dir: str, fps: int, out_mp4: str) -> list[str]`: `-framerate fps -i <dir>/f%04d.png`, libx264 crf 18, yuv420p.
  - CLI: `render-blender.py --find` (print path, exit 0, or exit 1); `render-blender.py <scene.json> <out.mp4>`; `render-blender.py --still <scene.json> <out.jpg> [--pct 25]` (one frame at the middle of the shot).
  - Env `DEMO_BLENDER_KIT` (exported by `build.sh` as `$SKILL_ASSETS/blender`; in a scaffolded project that is `<project>/demo-video/blender`).
  - `prereqs.py needs-blender <scene-plan.json>`: exit 0 when the plan has a `blender` scene.

- [ ] **Step 1: Write the failing tests**

```python
def test_find_prefers_env_then_path_then_install_folder(self):
    self.assertEqual(rb.find_blender({"BLENDER": "X:/b.exe"}, lambda n: "P/blender", lambda p: []), "X:/b.exe")
    self.assertEqual(rb.find_blender({}, lambda n: "P/blender", lambda p: []), "P/blender")
    g = lambda p: ["C:/Program Files/Blender Foundation/Blender 4.2/blender.exe",
                   "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe"] if "Blender Foundation" in p else []
    self.assertIn("5.3", rb.find_blender({}, lambda n: None, g))
    self.assertIsNone(rb.find_blender({}, lambda n: None, lambda p: []))

def test_cmd_fails_on_a_script_error_and_survives_a_windows_path(self):
    c = rb.blender_cmd("b", "C:\\kit\\", "C:\\p\\shots\\shot.py", "out", 150, 25, 16)
    self.assertEqual(c[c.index("--python-exit-code") + 1], "1")
    self.assertLess(c.index("--python-exit-code"), c.index("-P"))
    compile(c[c.index("--python-expr") + 1], "expr", "exec")           # a trailing backslash must not break it
    self.assertEqual(c[c.index("--") + 1:], ["out", "--pct", "25", "--samples", "16", "--frames", "150"])

def test_a_partial_or_empty_frame_run_is_detected(self):
    # temp dir with f0001.png (10 bytes), f0002.png (0 bytes): missing_frames(d, 3) == ["f0002.png", "f0003.png"]
    # missing_frames(d, None) == ["f0002.png"]; empty dir: missing_frames(d, None) == ["f0001.png"]

# tests/test_plan_scenes_blender.py
def test_blender_entry_no_mascot_and_no_file_check(self): ...   # custom_arc([{type: blender, script: shots/nope.py}]) -> samples 48, pct 100, mascot stub disabled, no exit
# tests/test_prereqs.py: needs_blender(["html_mockup", "blender"]) is True; needs_blender(["html_mockup"]) is False
# tests/test_scene_cache.py: dep_files_for a blender entry returns the script, every *.py beside it, and every *.py under DEMO_BLENDER_KIT
```

- [ ] **Step 2: Run** the modules. Expected: FAIL.
- [ ] **Step 3: Implement.** `render-blender.py` renders into a fresh temporary folder (`tempfile.mkdtemp`), and on a non-zero Blender exit or a non-empty `missing_frames` prints the last 20 lines of Blender's output and exits 1; else encodes and deletes the folder. No frames cache of its own: `scene_cache.py` already skips an unchanged shot. `build-scenes.sh` gets a `blender)` case that writes `.scene-$id.json` and calls it. `build.sh`: cp list, export `DEMO_BLENDER_KIT`, and a gate after the VHS gate: when `prereqs.py needs-blender` is true, `Missing: Blender (winget install BlenderFoundation.Blender, or set BLENDER=/path/to/blender)` when `--find` fails and `Missing: blender kit folder (copy assets/blender from the skill into demo-video/blender)` when `$DEMO_BLENDER_KIT/dvkit.py` is absent, exit 1. Preview branch: a `blender` scene whose script exists gets `render-blender.py --still ... --pct 25` when Blender is found, else the placeholder line. `SKILL.md` scaffold and the re-copy line gain `blender`.
- [ ] **Step 4: Regenerate** the scripts fingerprint, then **run** `python -m unittest discover -s tests`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: blender scene type`

---

### Task 8: Blender kit and two example shots

**Files:**
- Create: `assets/blender/dvkit.py`, `assets/blender/examples/delivery_props.py`, `assets/blender/examples/problem.py`, `assets/blender/examples/verified.py`
- Modify: `tests/smoke_build.sh` (Blender tier)
- Test: `tests/test_blender_kit.py`

Source material: the two hand-made shot scripts of the reference film, `diorama5.py` and `finale5.py` (their folder is in the task brief, outside the repo).

**Interfaces:**
- Consumes: the shot contract and `render-blender.py` from Task 7.
- Produces:
  - `dvkit.py`, generic only, signatures as in `diorama5.py`: `rgb` (19-22), `mat` (28-43), `finish` (46-55), `box` (58), `cyl` (65), `cone` (76), `empty` (84), `beam` (121-131), `key` (319-328), `route` (331-340), `light` (384-393). The top-level code becomes four functions: `parse_args(argv=None)` returning `out, frames, pct, samples, still` (from 3-7, plus `--frames`), `reset(fps: int, end: int)` (13-16), `orbit_camera(target, rig_loc, lens: float, from_deg: float, to_deg: float, end: int)` (400-417), `render(args, end: int)` (419-443, EEVEE under whichever engine id the running Blender has, AgX "Medium High Contrast", stills to `s%04d.png`, animation to `f####.png`). New: `label(text: str, loc, size: float = 0.5, color=(1, 1, 1)) -> object`, a text object that faces the camera.
  - `examples/delivery_props.py` (one subject, example material): `palette()`, `island()`, `road()`, `plant()`, `building_with_crane()`, `scatter(seed: int)`, `truck(name, color)` returning `root, spin, wheels`, `spin_drum(...)`, `badge()`, from `diorama5.py:95-316, 343-350` and `finale5.py:383-402`. The chibi bot (`finale5.py:406-425`) is left out.
  - `examples/problem.py`: two red trucks arrive, one teal truck leaves (choreography `diorama5.py:353-374`), one `label`. `examples/verified.py`: green road, one truck, the badge, camera push-in (`finale5.py:355-402, 517-523`). Each example keys motion at fractions of `end = args.frames or <default>` (defaults 240 and 100) and is at most 80 lines.

- [ ] **Step 1: Write the failing tests** in `tests/test_blender_kit.py`

```python
def test_examples_are_short_and_import_only_the_kit(self):
    for name in ("problem.py", "verified.py"):
        src = open(os.path.join(EX, name), encoding="utf-8").read()
        self.assertLessEqual(len(src.splitlines()), 80)
        mods = {n.names[0].name.split(".")[0] for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import)} | \
               {n.module.split(".")[0] for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)}
        self.assertLessEqual(mods, {"dvkit", "delivery_props", "bpy", "mathutils", "math", "random"})

def test_the_kit_knows_no_subject(self):           # dvkit.py: none of "truck", "drum", "plant", "crane", "island" (case-insensitive)

@unittest.skipUnless(BLENDER, "Blender not installed")
def test_each_example_renders_one_small_still(self):
    # run rb.blender_cmd(BLENDER, KIT, example, tmp, frames=30, pct=10, samples=4, stills=[15])
    # assert returncode 0 and tmp/s0015.png exists and is over 2000 bytes

@unittest.skipUnless(BLENDER, "Blender not installed")
def test_frames_flag_sets_the_shot_length(self):
    # frames=12, pct=10, samples=1, no stills -> rb.missing_frames(tmp, 12) == [] and no f0013.png

@unittest.skipUnless(BLENDER, "Blender not installed")
def test_a_shot_that_raises_fails_the_render(self):
    # a temp shot file holding `raise RuntimeError("x")` -> blender_cmd returncode is 1
```

- [ ] **Step 2: Run** `python -m unittest tests.test_blender_kit -v`. Expected: FAIL (files missing).
- [ ] **Step 3: Implement** the four files by extraction; the only new code is `label` and the engine choice in `render`.
- [ ] **Step 4: Run** the module on a machine with Blender. Expected: 5 tests pass, none skipped. Render both examples at full size (`--still` at the middle frame) and look at the two images: island, trucks, label and badge are in frame and lit like the reference film's stills.
- [ ] **Step 5: Smoke from a scaffold.** New tier in `tests/smoke_build.sh`, skipped without Blender: scaffold a project exactly as `SKILL.md` says, copy the two examples and `delivery_props.py` into `shots/`, a director film with one `blender` scene (`samples: 4`, `pct: 10`), `--preview` then build; assert the scene clip exists and its length equals `fit_duration` within 0.05 s.
- [ ] **Step 6: Names check (manual, nothing committed).** `grep -rniE -f <names file kept outside the repo> assets/blender docs tests` prints nothing. The names file lists the customer, product and ticket id of the reference film; it is given in the task brief.
- [ ] **Step 7: Commit** `feat: Blender kit and two example shots`

---

### Task 9: Skill text, example file, version

**Files:**
- Create: `references/director.md`, `assets/director.example.yaml`
- Modify: `SKILL.md` (description, argument hint, scene list at 63, scope line at 70, workflow at 125-135), `references/scene-config.md`, `assets/brand.example.yaml` (scene type list at 181-188), `references/workflow.md` (cached layers), `.claude-plugin/plugin.json` (`0.11.0`)
- Test: `tests/test_director_docs.py`

REQUIRED SUB-SKILL for this task: `writing-for-agents` (it edits a skill).

**Interfaces:**
- Consumes: every command and key from Tasks 2 to 8, by its exact name.
- Produces:
  - `SKILL.md` "Director film" section, at most 25 lines, in this order: when to use it (and that a film with a mascot or a top-level `voiceover:` keeps the existing path); interview (at most 5 questions: who watches and where, the one claim to prove, target length, voice, 3D or not); write the film file from `assets/director.example.yaml` with `say:` and `note:` only; `build.sh --preview`; show `videos/storyboard.html` and wait for the user's OK on the story; make the cards, shots and recordings; `build.sh --preview` again and wait for the OK; `build.sh`. Pointer to `references/director.md`.
  - `references/director.md`: the picture table and narration rules from the spec (Piece 5), the `say:`, `note:`, `fit:`, `card:` and `blender` keys, the five card templates and their fields, what a director film refuses, the shot script contract, how to write a new shot on the kit, every storyboard flag and what to do about it.
  - `assets/director.example.yaml`: a complete 6-scene director film (3D problem, silent `card: title` of 2.5 s, `card: problem`, screen recording, 3D verified, `card: cta` with `say:`), every scene with `note:`, `music: { mode: library, style: calm }`, `voice.voice_id: en-US-AndrewNeural`.

- [ ] **Step 1: Write the failing tests** in `tests/test_director_docs.py`

```python
def test_example_file_goes_through_compile_plan_and_fit(self):
    brand = yaml.safe_load(open(EXAMPLE, encoding="utf-8"))
    cfg = ab.runtime_config(brand, {"crossfade": "0.6"}, {})
    self.assertIs(cfg["director"], True)
    items = cfg["scenes"]["sequence"]
    plan = ps.resolve_sequence(items, None)                      # no source file exists here: must not exit
    self.assertEqual(len(plan), 6)
    lines = sp.estimate_lines(cfg["voiceover"], 115, 0.2, 0.0)
    lengths = sp.fit(lines, sp.scene_specs(items, 0.6), 0.6)
    self.assertEqual(sp.check_binding(lines, lengths, 0.6), [])
    self.assertTrue(all(isinstance(i, dict) and i.get("note") for i in items))

def test_skill_names_every_command_and_keeps_the_order(self):
    s = open(SKILL, encoding="utf-8").read()
    i = [s.index(x) for x in ("Director film", "--preview", "storyboard.html")]
    self.assertEqual(i, sorted(i)); self.assertIn("references/director.md", s); self.assertNotIn("--approve", s)

def test_no_dashes_in_new_docs(self):   # director.md, director.example.yaml: no U+2014, no U+2013
```

- [ ] **Step 2: Run** `python -m unittest tests.test_director_docs -v`. Expected: FAIL.
- [ ] **Step 3: Write** the docs and the example; bump the version.
- [ ] **Step 4: Run** `python -m unittest discover -s tests && bash tests/smoke_build.sh && bash -n assets/scripts/*.sh`. Expected: all pass.
- [ ] **Step 5: Commit** `docs: director film path, example file, version 0.11.0`

---

### Task 10: Acceptance A, rebuild the reference film (outside the repo, nothing committed)

Proves timing and repeatability only. It reuses finished cards, recordings and shots, so it says nothing about the cost of a new film.

**Interfaces:**
- Consumes: the finished plugin from Tasks 1 to 9; the reference film's existing material (the app recording, the cards file, the narration text), in the folder named in the task brief.

- [ ] **Step 1:** Scaffold the project as `SKILL.md` describes; write `brand.yaml` with the film's scenes and lines as `say:`; split the cards file into one mockup per card; copy the two example shots into `shots/`.
- [ ] **Step 2:** `bash scripts/build.sh --preview`. Record wall time. Fix every flag it prints by editing `brand.yaml` only.
- [ ] **Step 3:** Show the storyboard to the owner. Stop here until they approve or edit.
- [ ] **Step 4:** `bash scripts/build.sh`. Record wall time and the `check-timing` output. Build a second time: the scene cache must skip every recording and render.
- [ ] **Step 5:** Watch the result (`watch-video` skill), compare with the hand-made film.
- [ ] **Step 6:** Report: `check-timing` result; wall times; whether any time offset was typed by hand (expected: none); what the rebuilt film lacks (expected: sound effects, the speed ramp in the opening shot).

---

### Task 11: Acceptance B, one new short film (outside the repo, nothing committed)

Measures what the goal is about: the cost of a film nobody has made yet.

- [ ] **Step 1:** The owner names a subject that is not the reference film's (30 to 45 s, 5 to 7 scenes). Start from the first prompt, following only `SKILL.md` and `references/director.md`.
- [ ] **Step 2:** Interview, film file with `say:` and `note:` only, `--preview`, owner's OK on the story.
- [ ] **Step 3:** Make the cards, any recording and at most one 3D shot; `--preview`; owner's OK; `bash scripts/build.sh`.
- [ ] **Step 4:** Watch the result (`watch-video` skill).
- [ ] **Step 5:** Report: model turns and output tokens from the first prompt to the final build (from the session transcript) against 853 turns and 494k tokens; split by phase (story, cards, 3D, recording, build fixes); the phase that cost the most is the input for the next release.

## Out of scope

Mascot in a director film, a moving animatic, loading ready 3D models, generic 3D templates, sound effects, speed ramps inside a 3D shot, a paid voice, Remotion, changes to the music mix. Each is listed in the spec.
