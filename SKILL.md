---
name: demo-video
description: Record a real web app as video, or turn it into a polished ~50s narrated feature film. Quick capture drives a running app (localhost or live) with Playwright from a small scene.json and writes an mp4 with no voiceover or music, to verify a UI change or record a click-through. The full film adds real-UI, HTML-mockup or terminal scenes, AI voiceover (free Edge TTS, or paid ElevenLabs behind a cost gate), karaoke captions, a music bed and brand framing. A director film binds one narration line to each scene, shows a storyboard with the real voice before any picture is made, and adds card templates and Blender 3D shots. Use when the user says "record a click-through", "verify UI with video", "make a feature video", "demo video of my app", "record my app with narration", "product launch film", "storyboard the film first", "3D shot in the video", or in Polish "nagraj demo", "nagraj przeklikanie", "zrób film z aplikacji".
argument-hint: "[capture <scene.json> | init | plan | storyboard | build | preview]"
---

# /demo-video (record an app: a quick capture or a ~50s narrated film)

Two ways to use it:

- **Quick capture** (most common): drive the running app through a few clicks and get an mp4. No voiceover, music or brand setup. Use it to verify a UI change or to hand someone a click-through.
- **Full film**: a scaffolded `demo-video/` project with `brand.yaml` → `videos/final-framed.mp4` with voiceover, captions, music and framing.

## Quick capture (verify a UI change, no voiceover, no music)

Needs only **node + Playwright + ffmpeg** (no Python, no brand.yaml).
Node resolves `playwright` from the script's own folder, so run the recorder from a folder
where Playwright is installed: copy the scripts below next to a `node_modules` that has it.

```bash
mkdir -p /tmp/demo-capture && cd /tmp/demo-capture
cp "${CLAUDE_SKILL_DIR}"/assets/scripts/{record-browser,glow_check,paint_guard,chromium_launch,delivery}.mjs .
ln -s /path/to/app/node_modules node_modules       # reuse the app's Playwright, or:
# npm init -y && npm install playwright && npx playwright install chromium   (pnpm works too)
node record-browser.mjs scene.json
```

Minimal `scene.json` (paths are relative to the current folder):

```json
{
  "url": "http://localhost:3000/todos",
  "output": "videos/add-item.mp4",
  "viewport": { "width": 1280, "height": 720 },
  "actions": [
    { "fill": { "selector": "input[name=title]", "text": "Buy milk" } },
    { "click": "button.add", "glow": true },
    { "waitToast": "Saved" },
    { "highlight": "#list li" }
  ]
}
```

- Actions: `hover`, `click`, `fill`, `type`, `press`, `scroll`, `scroll_into_view`, `wait`, `waitToast`, `highlight`; `glow: true` pulses the target. Options: `clip` (crop to one element), `settle_ms`, `tail_ms`, `cursor`, `initScript`. Full list: `references/scene-config.md` → `browser_capture`.
- A `glow`/`highlight` selector (CSS or Playwright: `button:has-text("Save")`, `role=button[name="Save"]`) must match exactly one element, or the recording stops and names the action, selector and count.
- Output: a small mp4 at `output` (default `videos/scene_browser.mp4`) plus `<output>.events.json`. Per-action `speed`/`zoom` are applied only by `python3 cut-clip.py <output>` (copy it too). A clip that goes into a film: `"quality": "high"`.
- Wrong browser build ("Executable doesn't exist", `chromium_headless_shell-12xx`): set `DEMO_CHROMIUM_PATH` to an installed Chromium/Chrome binary (`ls ~/.cache/ms-playwright/`). Do not patch `executablePath` in the scripts. More: `references/troubleshooting.md`.

**Verify the result yourself** before reporting: check the length, then look at frames.

```bash
ffprobe -v error -show_entries format=duration -of csv=p=0 videos/add-item.mp4
ffmpeg -v error -y -i videos/add-item.mp4 -vf "fps=1,scale=640:-1,tile=3x2" -frames:v 1 sheet.png   # 6 frames in one image
ffmpeg -v error -y -sseof -1 -i videos/add-item.mp4 -frames:v 1 last.png                            # final state
```

Open `sheet.png` / `last.png` with the Read tool and confirm the change is on screen. Text drawn as boxes means the machine has no fonts (troubleshooting).

## Full film: what it makes

A single `final-framed.mp4` (~50s, 1920×1080) showing **how an application works**:
your scenes in your order (`browser_capture` of the real app, `html_mockup` for an unbuilt
feature or a `card:` template, `before_after` bug to fix, `screen_recording`, `terminal` via VHS,
`diorama`, `blender` 3D shots, built-in `graph`/`endcards`), voiceover, karaoke captions readable on light and dark UI,
a music bed ducked under the voice (CC0 library / procedural / your file / none) and brand
framing. Free tools by default (ffmpeg, Playwright, VHS, Edge TTS). Paid and opt-in: ElevenLabs
voice (`voice.provider: elevenlabs`), ElevenLabs Music (`music.mode: elevenlabs`), both behind the
*Cost-gate protocol* below, and PixelLab mascot art. The bundled `memory-product-default` arc (7 terminal scenes) is just an
example; usually you compose scenes around the real app.

Not for 5-minute tutorials (it targets ~50s). A film may be all 3D when the story suits it; a real
product's UI is always shown from real material, never redrawn in 3D.

## Workflow (full film)

`/demo-video init` (scaffold `demo-video/`) → user edits `brand.yaml` (palette, voice, VO script,
scenes) → `/demo-video plan` (~1s dry run, PASS/WARN) → `/demo-video build` → `/demo-video preview`
(local server + tunnel for phone review).

`bash scripts/build.sh` compiles `brand.yaml` into `.build/`, records scenes, voiceover, captions
and music, mixes, verifies and frames the video. `check-timing.py` **fails the build** if narration
overruns the video (override: `DEMO_ALLOW_TRUNCATE=1`), and `verify-final.py` blocks on duration
drift, silent audio or a white flash. Step list and internals: `references/workflow.md`.

## Director film (one line per scene, story agreed before pictures)

Use it for a narrated film where each scene carries its own line, above all one with cards or
3D shots, so the story is agreed before any picture is made. A film with a mascot or a top-level
`voiceover:` list keeps the path above. Keys, cards, 3D shots and the lint:
`references/director.md`. How to write the script: `references/script-writing.md` (read it first).

1. Ask these five questions in one message, once (a missing answer gets the default in
   `references/script-writing.md`; never ask a second round):
   1. Who watches it, and where (a call, a page, a social feed)?
   2. What should they do after watching?
   3. How long (30, 60, 90 s)?
   4. The one thing the viewer must remember.
   5. What real material exists (app recordings, a live URL, screenshots, numbers with a source)?

   Do not ask about the voice or 3D: decide them, state them in the plan, the user overrides in one line.
2. After `init`, write the story in `brand.yaml` by `references/script-writing.md`: five beats (hook,
   problem, solution, proof, close), about 2.5 words per second, `say:` and `note:` on every
   scene, a picture type per scene. No shots or recordings yet (a silent scene gets `duration:`).
   `assets/director*.example.yaml` show the file format only: their colours, fonts and world are not yours.
   Then derive the look from this story: palette, type and card art (a user's brand wins), and with
   3D the `world:` (`references/director.md`, World). `python3 scripts/scenery.py recent` lists the
   worlds of the last films; make a different one.
   Run `bash scripts/build.sh --plan` and fix what its `lint:` lines name (no voice is made).
3. `bash scripts/build.sh --preview` (about a minute: voice, fit, stills; records nothing).
4. Show `videos/storyboard.html` and the printed flags to the user and wait for their OK on
   the story and its world. Change lines, notes or order and preview again until they give it.
5. Make the cards (`card:` fields), the recordings and the 3D shots: every shot's scenery is modelled
   from scratch for this film, with the kit or without it. The build stops on scenery of an earlier film.
6. `bash scripts/build.sh --preview` again, show the storyboard, wait for the OK.
7. `bash scripts/build.sh`. Exit 3 means no storyboard was made for this exact script: go
   back to step 6. A line that plays outside its scene fails the build and names the scene.

## Timeline film (motion tied to words)

When the film needs motion tied to words inside a scene, or the user says a director film looks too
plain: draw it as one HTML timeline rendered frame by frame, with motion tied to spoken words,
a camera over real screenshots, flow diagrams and live labels on 3D shots. Story, voice and mix stay those
of the director film; copy `assets/timeline/` into the project and write `film.js`. Read `references/timeline.md` first.

## Prerequisites

ffmpeg and Node/Playwright are needed for all captures. Full films need Python 3.10+ and pyyaml;
voice needs edge-tts (only for the default `voice.provider: edge-tts`). VHS is only for terminal scenes,
Blender only for `blender` scenes, and an
ElevenLabs key (`ELEVENLABS_API_KEY` or `.env`) only for an uncached ElevenLabs line or track. `build.sh` checks prerequisites and prints
install commands. Full table and venv recipe: `references/setup.md`.

## Configuration: `brand.yaml`

`init` copies `assets/brand.example.yaml` (fully commented). Top-level keys: `project`,
`palette`, `logo`, `typography`, `voice`, `music`, `backdrop`, `scenes`, `voiceover`,
`end_cards`, optional `world`, `output`, `mascot`, `auth`, `verify`. The two that matter most:

```yaml
scenes:
  speedup: 1.20                # 1.0 = realtime
  sequence:                    # any order, any count
    - { type: browser_capture, url: "http://localhost:3000", actions: [ { click: "button.new", glow: true } ] }
    - { type: html_mockup, source: "mockups/example.html", duration: 6 }
    - endcards
voiceover:
  - { text: "Every session starts the same way.", pause_after: 1.1 }
  - { text: "You explain your stack.",            pause_after: 0.3 }
  # ... 12-15 lines targeting ~45s of speech for a 50s video
```

Full schema, voice options and VO writing principles: `references/brand-config.md`.
Scene types and options: `references/scene-config.md`.

## What the agent (Claude) does

1. **Detect intent**. "record / capture / verify this UI" with no narration → Quick capture (above). A story to agree first, a storyboard, cards or 3D shots → Director film (above). "init demo-video" → scaffold mode. "build" → pipeline mode. "plan" / "dry run" / "how long will it be" → plan mode (`bash scripts/build.sh --plan`). If unclear, ask which.

2. **For `init`**: scaffold `<project>/demo-video/` (the layout `build.sh` expects):
   ```bash
   D=<project>/demo-video; A="${CLAUDE_SKILL_DIR}/assets"
   mkdir -p "$D"/{scripts,templates,mascots,music,mockups}
   find "$A/scripts" -maxdepth 1 -type f -exec cp {} "$D/scripts/" \;; cp -r "$A"/templates/* "$D/templates/"
   cp "$A"/mascots/*.json "$D/mascots/"; cp -r "$A"/music/* "$D/music/"     # roster + CC0 manifest
   cp -r "$A/blender" "$D/"                         # 3D shot kit, used only by blender scenes
   cp "$A/brand.example.yaml" "$D/brand.yaml"; cp "$A/mockup.example.html" "$D/mockups/example.html"
   cp "$A/package.example.json" "$D/package.json"   # Playwright installs HERE, not in a parent
   cat "$A/gitignore.example" >> "$D/.gitignore"    # the ElevenLabs key file and paid caches stay out of git
   ```
   - Mascot wanted: pick the best-fit roster character, `mascot_brand.remap_palette` it to the brand colors, write `mascot.json` next to `brand.yaml` (`references/mascot.md`).
   - Interview (3-5 questions: product name, URL, voice gender/tone, what each scene shows) and fill in `brand.yaml`. A director film uses its own interview (Director film, above).
   - Tell the user: "Run `npm install && npx playwright install chromium` in demo-video/, then `/demo-video plan` and `/demo-video build`."

3. **For `build`**: `bash scripts/build.sh` from `demo-video/`. Never run the steps by hand.
   It gates prerequisites arc-aware and STOPs with the install command for anything missing.
   Re-runs reuse unchanged scene clips: `--only <id>` re-records one scene, `--no-cache` all.
   A director film builds only after a storyboard of the same script (exit 3 otherwise).
   With ElevenLabs voice or music, run the *Cost-gate protocol* first.
   Relay its progress lines; on an error show the ffmpeg/Playwright stderr; most are missing fonts or bad palette syntax (`references/troubleshooting.md`).

3b. **For `plan`**: `bash scripts/build.sh --plan` (~1s, no render; needs only ffmpeg + python3 + pyyaml).
   Prints each scene's length, the voiceover length (measured from `.build/vo-words.json` when it
   matches the script, else estimated) and the predicted video length with **PASS/WARN**;
   WARN exits non-zero (narration would be cut). Use it to tune `voiceover`, `duration`, `speedup`.
   A director film prints `fit: measured` or `fit: estimated` and the fitted scene lengths.

3c. **For `storyboard`** (director film): `bash scripts/build.sh --preview`, then Director film steps 4 to 7.

4. **For `preview`** (phone review of a built film, not the storyboard): check for a `cloudflared` binary in the project (offer to download it from
   https://github.com/cloudflare/cloudflared/releases/latest, ~50 MB), write a simple `index.html` with a
   `<video>` per output, serve that folder with `python3 -m http.server 8765`, run `./cloudflared tunnel --url http://localhost:8765` and print the trycloudflare URL.

## Cost-gate protocol (ElevenLabs voice or music)

Every uncached ElevenLabs line or track is paid, so `build.sh` refuses it (exit 4, no network call)
until the user approves that exact request. Cached lines (`.tts-cache/`, `.music-cache/`) cost nothing.

1. Run `bash scripts/build.sh --plan` (a director film: `bash scripts/build.sh --preview`). It prints a
   `Billed services` block and an `APPROVAL CODE: <8 hex>`, or `Billed services: none`.
2. Show the block to the user and wait for an explicit yes. Never generate or guess a code, and never
   reuse a printed one on your own: a refusal with a code is the gate saying no, not approval.
3. After the yes, run `bash scripts/build.sh --approve-spend <code>` (a director film's voice:
   `bash scripts/build.sh --preview --approve-spend <code>`; music for a timeline film:
   `DEMO_APPROVE_SPEND=<code> bash timeline/finish.sh frames`). `--plan` never spends. A code pays for
   one order: a script or config edit, or a request already sent, makes the build refuse with a new code.

Record lifecycle, ledger and rejected-track retries: `references/brand-config.md` (Cost gate details).

## Demo content for features that don't exist yet

**Do NOT add a view to the real codebase just for the recording**: that leaves cruft in
production code. Use an **`html_mockup` scene**: a standalone HTML file in `mockups/` (brand
palette/fonts), captured by the same Playwright engine. Reserve `browser_capture` for routes
that genuinely exist.

## Special scenes, pronunciation, gotchas

- **`before_after`**: the bug, then the fix, as two labeled clips (sequential or side by side). Read `references/before-after.md` when a scene uses it or the user asks for a bug→fix demo.
- **`diorama`**: several windows on one canvas, a moving camera, the mascot hopping between them. Read `references/diorama.md` when a scene uses it.
- **Mascot**: optional animated pixel mascot (`mascot:` in brand.yaml; grid, sprite sheet or paid PixelLab art). Read `references/mascot.md` when the user wants one or a build prints a mascot warning.
- **Brand names**: a non-English voice reads an English name phonetically (e.g. a Polish voice misreads an English product name). Add a `voice.pronounce` map in brand.yaml (respelling for the voice; captions keep the original).
- **Gotchas**: the bundled scripts already handle white flashes, audio truncation, WordBoundary timing and caption contrast. Read `references/gotchas.md` before editing any script or template by hand.

## Output

After `build` completes, the user has:
Both films are small by default (`output: { quality: high }` in `brand.yaml` for a big master).

- `videos/final-framed.mp4`: share this on Twitter / LinkedIn / landing page
- `videos/final-with-captions.mp4`: same but full-screen (no terminal frame)
- `videos/captions.srt`: upload to YouTube for accessibility / SEO
- `.build/vo.mp3`: standalone voice track if they want to re-edit in another tool

## Testing & maintenance

Re-copy all of `assets/scripts/*`, `assets/music/` and `assets/blender/` (and `engine.js`, `render.mjs`, `finish.sh` of `assets/timeline/`) after every skill update. `build.sh` warns on
drift; `DEMO_STRICT_SCRIPTS=1` makes it fatal.

## References (read on demand)

- `references/script-writing.md`: the five questions, the five beats, the word budget, the picture per scene, the self-check and the lint messages. Read before writing the `say:` lines of a director film.
- `references/director.md`: director film keys, picture table, card templates, the world, 3D shots, the lint, an ElevenLabs-voiced director film. Read when a scene has `say:`, `card:` or `type: blender`.
- `references/timeline.md`: the frame-by-frame HTML film: steps, engine calls, capturing real screens, pitfalls. Read before a timeline film.
- `references/scene-config.md`: every scene type and option (`browser_capture` actions, auth, `duration`, `clip`, autofit). Read when writing `scenes:` or a quick-capture scene.json beyond the minimal example.
- `references/brand-config.md`: full `brand.yaml` schema, voices (Edge TTS, ElevenLabs), music, cost gate details, and VO writing principles (short sentences, at most 3 words per second). Read when filling in `brand.yaml` or writing the voiceover.
- `references/setup.md`: install table, PEP 668 venv recipe, and Python resolution. Read when setting up or troubleshooting prerequisites.
- `references/workflow.md`: what each pipeline step does, caching, file map, vendored scripts. Read when a step fails or before editing a script.
- `references/troubleshooting.md`: white flashes, sync drift, audio truncation, browser build/library errors. Read when a build or capture misbehaves.
- `references/gotchas.md`, `references/before-after.md`, `references/diorama.md`, `references/mascot.md`: see *Special scenes* above for when.
