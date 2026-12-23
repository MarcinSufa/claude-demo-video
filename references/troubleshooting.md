# Troubleshooting

## Symptoms → Causes

### White flash mid-video

`verify-final.py` fails only on bright runs shorter than 1 s (`FLASH_MAX_S`); a bright
stretch of 1 s or longer is a light screen, not a flash, and is ignored. A bright transition you
meant is no defect: raise the limit (`references/brand-config.md`, `verify`).

**Most likely:** Playwright captured a white pre-CSS frame in `endcards.mp4` or `graph.mp4`.

**Fix:**
1. Verify HTML has inline bg: `<html lang="en" style="background:#0a0705">`
2. Verify recorder script trims first 500ms: `-ss 0.5` before `-i webm` in ffmpeg conversion
3. Rebuild that scene: `rm videos/endcards.mp4 && node scripts/record-endcards.mjs`

### Video ends abruptly / cut off at ~45s

**Most likely:** audio mix used `-shortest` or `duration=longest` is broken by sidechain.

**Fix in `mix-final.sh`:**
- Voice filter must have `apad` AFTER volume: `[1:a]adelay=${VOICE_DELAY_MS}|${VOICE_DELAY_MS},volume=1.0,apad,asplit=...` (the delay comes from `voice.leading_silence`, default 0.2 s)
- amix must use `duration=first` (music = 60s, so output = 60s)
- Output `-t` flag must equal VIDEO duration, not auto

Verify:
```bash
ffprobe -v error -show_entries stream=codec_type,duration -of default=noprint_wrappers=1 videos/final-with-captions.mp4
# Both video AND audio should be ~50s. If audio is 45s, the mix is broken.
```

### Voice plays during wrong scene

**Most likely:** scene durations changed but VO pauses still target old timing.

**Diagnostic** (run from the project root after a build; works for any scene count):
```bash
cd .build && python3 - <<'PY'
import json, subprocess
data = json.load(open('vo-words.json'))
plan = json.load(open('scene-plan.json'))['scenes']
XF = float(json.load(open('config.json'))['subs']['crossfade'])
durs = [float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', f'.normalized/s{i + 1}.mp4']).decode().strip())
        for i in range(len(plan))]
starts = [0.0]
for d in durs[:-1]:
    starts.append(starts[-1] + d - XF)
scenes = [(st, st + d, s.get('name', s['id'])) for st, d, s in zip(starts, durs, plan)]
def scn(t):
    matches = [n for a, b, n in scenes if a <= t < b]
    return matches[-1] if matches else 'OUT'
for line in data['lines']:
    print(f"{line['line_start']:5.1f}s [{scn(line['line_start']):11}] {line['text']}")
PY
```

If any line lands in wrong scene, adjust `pause_after` in `brand.yaml` for the line BEFORE it, then rebuild.

### Graph scene shows endcards (or vice versa)

**Most likely:** `record-graph.mjs` picked the wrong `.webm` because endcards.webm exists alphabetically first.

**Fix:** The recorder must DELETE its own output files at start, then mtime-sort the leftover webm. Confirm with:
```bash
grep "unlinkSync" scripts/record-graph.mjs    # must exist
grep "mtimeMs" scripts/record-graph.mjs       # must exist
```

If missing, the script was a buggy older version. Re-copy from the skill `assets/scripts/`.

### Embedded video plays in slow motion in frame.html

**Most likely:** You're using the OLD `record-frame.mjs` that embeds `<video>` in the page and lets Playwright record the playback.

**Fix:** Use the NEW version that captures `frame.html?bg=1` (empty rectangle) as ONE static PNG, then ffmpeg-overlays the actual video onto the rectangle. Zero throttling.

Verify:
```bash
grep "scale=.*overlay" scripts/record-frame.mjs    # ffmpeg overlay approach, correct
grep "recordVideo" scripts/record-frame.mjs        # if present → OLD approach, WRONG
```

### Music inaudible

**Most likely:** music volume set too low, or sidechain ratio too aggressive.

**Fix in `mix-final.sh`:**
- Music volume: `[2:a]volume=0.45` (not 0.10 or 0.20, too quiet)
- Sidechain: `ratio=4` (not 8, that crushes too hard)
- Skip `loudnorm`, use `alimiter=limit=0.95` for cleaner output

### "Why you chose Postgres" includes "Again" / wrong word

**Most likely:** old `voiceover` in brand.yaml.

**Fix:** Edit `brand.yaml`, find the line, remove the unwanted word, run `bash scripts/build.sh` (the voiceover is regenerated on every build).

### Captions appear with wrong timing

**Most likely:** `vo.mp3` was regenerated but `captions.ass` wasn't.

**Fix:** `cd .build && rm captions.ass && python3 make-captions.py && bash burn-captions.sh`

### "Multi-agent" displayed instead of "MULTI-AGENT" in spec line

**Most likely:** spec_line in `brand.yaml` is mixed case. Spec line is auto-uppercased by CSS, values are stored as-is.

Just edit `brand.yaml`:
```yaml
end_cards:
  spec_line: "encrypted · multi-agent · mcp-native"   # always lowercase here
```
CSS handles uppercasing for display.

### Backdrop doesn't show in final video

**Most likely:** terminal element is 100% opaque or too large, covering the backdrop entirely.

**Fix in `frame.html`:**
- Terminal `background: rgba(10, 7, 5, 0.86)`, 86% opaque, lets backdrop bleed
- Terminal width 1400px (out of 1920 viewport), leaves 260px breathing room on sides
- `mask-image: radial-gradient(...)` fades terminal edges into backdrop

If still no backdrop, check that `videos/backdrop.jpg` exists and is readable by the python http server (test: `python3 -m http.server 8000` in `.build`, then `curl -I http://localhost:8000/videos/backdrop.jpg`).

### `vhs` command not found on Windows

VHS doesn't have native Windows binary. Use Docker fallback:
```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd):/vhs" -w /vhs ghcr.io/charmbracelet/vhs tape/01_hero_blank.tape
```

Or install via WSL: `sudo apt install vhs`.

### `edge-tts` command not found

Edge TTS installed with pip may not be on PATH. Use module form:
```bash
python3 -m edge_tts --voice en-US-AndrewNeural --text "hello" --write-media test.mp3
```

The skill's `make-vo.py` uses the Python module directly, so PATH doesn't matter.

### Playwright "Executable doesn't exist" (e.g. `chromium_headless_shell-1208`)

Each Playwright release pins one browser build. Either install the build it wants:
```bash
npx playwright install chromium        # or: pnpm exec playwright install chromium
```
or point the scripts at a Chromium/Chrome you already have. Every `chromium.launch`
in the skill reads `DEMO_CHROMIUM_PATH`, then `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH`:
```bash
ls ~/.cache/ms-playwright/             # installed builds
export DEMO_CHROMIUM_PATH=~/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell
```
Do not patch `executablePath` into the scripts by hand; a re-sync drops the patch.

### Chromium: "error while loading shared libraries: libnspr4.so" (Linux)

The browser's system libraries are missing. With root: `sudo npx playwright install-deps chromium`.
Without root, extract the packages somewhere and point `LD_LIBRARY_PATH` at their `usr/lib/x86_64-linux-gnu`.
Live browser tests skip with this missing-library reason until Chromium's dependencies are installed.

### Build refuses with "APPROVAL CODE" and exit 4

**Cause:** `voice.provider: elevenlabs` or `music.mode: elevenlabs` has an uncached
line/track and no matching `DEMO_APPROVE_SPEND`, this is the cost gate working as
designed, not a bug. See *Cost-gate protocol* in SKILL.md.

**Fix:** run `bash scripts/build.sh --plan`, read the `Billed services` block, get
explicit approval, then build with `bash scripts/build.sh --approve-spend <the printed code>`
(`--plan` only prints the code and never spends; a director film's voice:
`bash scripts/build.sh --preview --approve-spend <code>`). A stale code (from before a script/config
edit, or already used for a paid request) is refused again: re-run `--plan` to get the current one.

### ElevenLabs request "may have been billed"

**Cause:** the request was sent, but the answer was lost or could not be read. The build writes a
line with status `unknown` to `.spend-ledger.jsonl` and drops the approval.

**Fix:** look at the usage page of your ElevenLabs account, then approve a new code to try again.

### `finish.sh` says the frames were not rendered to this voice

**Cause:** `voice.sha256` in the frames folder is missing (the render did not finish, or an older
version made it) or belongs to another `.build/vo-words.json`.

**Fix:** `node timeline/render.mjs film frames`, then `bash timeline/finish.sh frames`.

### `finish.sh` says `scripts/` is older than `timeline/`

Only the timeline kit was updated. Copy all of `assets/scripts` from the skill into the project's `scripts/` too.

### Build refuses citing "voiceover_sha" or "music_cfg_sha" mismatch

**Cause:** the approval record (`.build/.spend-approved.json`) only covers the
EXACT voiceover script / music config it was approved against. Editing
`brand.yaml`'s `voiceover:` or `music:` (anything except `music.volume`)
after running `spend-gate check` but before the real build invalidates that
approval on purpose, otherwise an edit made after approval could ride the
old yes.

**Fix:** re-run `bash scripts/build.sh --plan`, review the new `Billed
services` block (it reflects the edit), and re-approve with the new code.

### Build refuses citing a "stale or unrecognized .spend-approved.json"

**Cause:** `.build/.spend-approved.json` existed but wasn't something
`spend-gate.py` itself wrote (unreadable, or missing every field it expects),
e.g. left over from an interrupted write, a hand-edited file, or an old
pre-upgrade format. `check` removes it and refuses once so this is visible,
rather than silently trusting or silently discarding it.

**Fix:** just run `bash scripts/build.sh --plan` / `check` again, the stale
file is already gone, and this run computes a fresh approval normally.

### `music.mode: elevenlabs` keeps refusing a retry even with `DEMO_RETRY_REJECTED=1`

**Cause:** a previously rejected track's quarantine is only re-billable when
the *approval record* carries `retry_rejected: true`, that's set by
`spend-gate check`, not by the env var alone. Setting `DEMO_RETRY_REJECTED=1`
only for the build/`make-music-elevenlabs.py` step, without having it set
when `spend-gate check` last ran, has no effect.

**Fix:** set `DEMO_RETRY_REJECTED=1` and re-run `bash scripts/build.sh --plan`
so `spend-gate estimate` lists "retry of a rejected music track" as billed,
then approve and re-run the build with the SAME env var still set.

### Final video larger than 10 MB

Files are small by default (framed CRF 28, full-screen and timeline CRF 26), so do not compress them again.
Check that `brand.yaml` has no `output: { quality: high }`. If it still has to be smaller, keep the picture as it is:
build with `quality: high` and encode that file once with a higher CRF
(`ffmpeg -i in.mp4 -c:v libx264 -preset slow -crf 30 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart out.mp4`),
or shorten the film.

## Still stuck?

Open the videos in this order and find where it breaks:
1. `videos/final-rough.mp4`, video only, no audio. Are scenes correct?
2. `videos/final-with-audio.mp4`, adds audio. Is voice synced?
3. `videos/final-with-captions.mp4`, adds captions. Are they aligned with voice?
4. `videos/final-framed.mp4`, adds frame. Is composite right?

The first step where you see the issue tells you which script to debug.
