# Director film

A director film is a film where at least one `scenes.sequence` item has `say:`.
`apply-brand.py` marks it (`"director": true` in `.build/config.json`) and every rule
below keys on that marker. A film without `say:` builds exactly as before. The steps
are in `SKILL.md` ("Director film"); this file is the reference behind them.
`assets/director.example.yaml` shows the format.

## Which picture when

| The scene shows | Picture | Scene |
|---|---|---|
| Proof that it works | the real app | `browser_capture`, or `screen_recording` of your own clip |
| Evidence (a report, a log, a chart) | the real screenshot, zoomed | `card: evidence` |
| A tool that is private, slow or not built yet | an HTML card | `card: title` / `problem` / `metric` / `cta`, or a `source:` mockup |
| What no screen shows (a place, a process, an idea), up to the whole film | 3D | `type: blender`; state the render time in the plan |

## Narration

- One line per scene: the line says what the picture shows while it shows it.
- At most 3 words per second (the lint flags faster lines). The default Edge voice runs at 3.1 to 3.7 at `+0%`: start a director film at `rate: "-12%"`. Budget and beats: `references/script-writing.md`.
- Every scene over 2.5 s speaks. A silent scene is a breath (a title card), not a pause in the story.
- Spell numbers and symbols out when they stand alone: a line the voice returns no
  word times for stops `make-vo.py` with the scene number.

### An ElevenLabs voice (paid)

Same `say:` lines, same storyboard, same checks: the with-timestamps alignment
becomes the per-word times in `vo-words.json`. Put this in `brand.yaml`
(`rate` is ignored; the key stays in `ELEVENLABS_API_KEY`, never in the file):

```yaml
voice:
  provider: elevenlabs
  voice_id: "<ElevenLabs voice id>"
  model_id: eleven_multilingual_v2   # or eleven_v3 / eleven_v4
  leading_silence: 0.2
  pronounce: { "Acme": "Ack-mee" }   # optional respellings for the voice
```

Command flow:

1. `bash scripts/build.sh --preview` exits 4 before any voice call and prints
   `Billed services` (uncached lines and characters; silent scenes cost nothing)
   and `APPROVAL CODE: <8 hex>`. Show it to the user.
2. After the user's yes: `bash scripts/build.sh --preview --approve-spend <code>`.
   The lines are bought, cached under `.tts-cache/elevenlabs/`, and the storyboard is written.
3. Show `videos/storyboard.html`; after the user's OK: `bash scripts/build.sh`.
   Unchanged lines come from the cache, so this costs nothing unless
   `music.mode: elevenlabs`, which is approved here the same way (exit 4, code, `--approve-spend`).

Editing a line, the voice, `voice_id` or `model_id` changes the request: the
gate asks again for the new lines only, and the storyboard must be made again.

## Keys on a sequence item

| Key | Meaning |
|---|---|
| `say:` | A string or a list of strings, spoken over this scene. Only under `scenes.sequence` (under `scenes.custom_scenes` it is an error). Lines of one scene are 0.35 s apart. |
| `note:` | One line of what the picture shows. Printed on the storyboard and on the placeholder when the picture does not exist yet. Write it on every scene. |
| `duration:` | Only on a silent scene (no `say:`), at least `2 * crossfade + 0.5` s (1.7 s at the default 0.6 crossfade). `endcards` knows its own length (15 s). A scene with `say:` and `duration:` is an error. |
| `pause_after:` | Silence after the scene's last line, default 0.5 s, at least 0.3 s. |
| `fit:` | How the clip meets its fitted length. `trim` freezes the last frame or cuts the end (default for cards, mockups and `blender`). `speed` retimes the whole clip (default for `browser_capture` and `screen_recording`, so an app flow is never cut off); outside 0.5x to 4.0x the build stops and names the scene. |
| `card:` | Fill a card template instead of writing HTML (below). Only on `type: html_mockup`, and instead of `source:`. |

How lengths are found: after the voice is made, `fit-scenes.py` writes each scene's
`fit_duration` into the plan. The cut into a speaking scene lands 0.3 s before its
first word; the last speaking scene holds 1.5 s after its last word. A scene that
fits shorter than the minimum stops the build: merge its line into a neighbour or
lengthen it. The fitted length is not in the scene cache key, so editing a line
refits the cached clip and does not record the app again; a `blender` shot renders
again, because its frame count follows the length. Imported footage is never written
to: a `screen_recording` is fitted on a copy inside `.build/`.

## What a director film refuses

`apply-brand.py` stops with `brand.yaml: a film with say: lines must not have ...` for:

- a top-level `voiceover:` list (the `say:` lines are the narration);
- `scenes.autofit: true`;
- a `scenes.speedup` other than 1.0 (when absent it is set to 1.0; every scene is already fitted to its voice);
- an enabled mascot.

A film that needs one of these keeps the existing path: no `say:`, a `voiceover:` list.

## Card templates

```yaml
- { type: html_mockup, card: metric, say: "From two trucks to one.",
    fields: { label: "Trucks per order", before: { value: "2", caption: "trucks" }, after: { value: "1", caption: "truck" } } }
```

| Card | Needs | May take |
|---|---|---|
| `title` | `title` | `subtitle` |
| `problem` | `title` | `label` (default "Bug report"), `body`, `meta` (a list of at most 4 short items) |
| `metric` | `before: { value, caption }`, `after: { value, caption }` | `label` |
| `evidence` | `image` (png, jpg or webp, path from the folder of `brand.yaml`) | `caption`, `zoom: { x: 0..1, y: 0..1, scale: 1..4 }` |
| `cta` | `title` | `command`, `url` |

The card is rendered in the brand palette and fonts to `.build/card-<N>.html` (N is
the 1-based scene number) and records like any `html_mockup`. Text is escaped and
shrinks to fit its box. An unknown card, an unknown or missing field, or a missing
image stops the compile with `brand.yaml: scene N: ...`, also in
`--preview`: add an `evidence` card once its image exists. Do not name a mockup of
your own `card-<N>.html`: `mockups/` is copied after the cards and would replace one.

## World

Nothing in this skill is ready scenery. A film with a `blender` scene says in `brand.yaml` what it stands on,
after the story is written, in free text:

```yaml
world: { place: "...", hero: "...", props: ["...", "..."], palette: "...", why: "how it follows from the story" }
```

Ask of the story: whose place is it, which object carries it, what changes on screen, and does 3D
add anything at all (if not, no 3D and no `world:`)? Example: "every customer knows when the parcel
arrives" is about waiting at home, so the place is a hallway at dusk, the hero is the doorbell, and
the light under the door is what changes.

- The world is on the storyboard and part of what the user approves; changing it needs a new `--preview`.
  A missing or incomplete one is a flag in `--plan` and `--preview` and stops the full build. `props: []` is fine
  for a place without props. A film without `say:` lines has no storyboard, so there it is only a warning.
- `scenery.py` reads the plan's 3D scripts, the project modules they import, and `timeline/shots/`. It compares the
  code that models geometry by shape (names, colours and sizes do not matter; lights, cameras and materials do not count) with the skill's old example set and with this user's earlier films
  (`~/.demo-video/scenery.json`, local, `DEMO_SCENERY_HISTORY` moves it, a relative path starts at the project). A match stops the build and
  `timeline/finish.sh`: model new scenery, or, when the user agreed to a series, add
  `reuse: "<their reason>"` to `world:`.

## `blender` scenes

```yaml
- { type: blender, script: shots/opening.py, samples: 48, note: "...", say: "..." }
```

`script` is relative to the project folder. `samples` (default 48) and `pct`
(resolution percent, default 100) are optional and have no upper limit. No mascot is drawn on a `blender` scene.
Blender is needed only when the plan has a `blender` scene: `render-blender.py` looks
for `$BLENDER`, then `blender` on PATH, then the default Windows and macOS install
folders. Missing Blender stops the full build with the install line; in `--preview`
the scene gets a placeholder. The shot renders again when the shot script, any `.py`
beside it, any kit file, the frame count or the samples change.

### Shot script contract

```
blender -b --factory-startup --python-exit-code 1 --python-expr "<kit dir and shot dir on sys.path>" \
  -P <script> -- <out_dir> --pct P --samples S [--frames N] [--still f1,f2]
```

- `--frames` is the fitted length times 30. Without it (a film without `say:`) the shot picks its own length.
- An animation writes `<out_dir>/f0001.png` and on, one file per frame; `--still` writes `<out_dir>/s0060.png` per listed frame.
- Blender must exit 0 and every frame must exist and be non-empty, else the scene fails with Blender's last 20 output lines.
- The preview still is one frame from the middle, at 25 % size.

### Writing a shot

Any script that keeps the contract is a shot: plain `bpy`, geometry nodes, simulations, any engine.
Frames made by another tool go in as a clip (`screen_recording`). The kit in `demo-video/blender/`
is optional: `dvkit.py` has helpers, `examples/` show the contract and timing on plain primitives, not scenery or a look.

- Key every motion at a fraction of the length: it follows the voice.
- Kit helpers: `parse_args`, `reset`, `rgb`, `mat`, `box`, `cyl`, `cone`, `empty`,
  `beam`, `label` (text that faces the camera),
  `key`, `route` (drive an object along keys and turn its wheels), `world`, `light`,
  `orbit_camera`, `render`.
- Try a shot alone from `demo-video/`, then look at the frames in `out/`:
  `blender -b --factory-startup --python-exit-code 1 --python-expr "import sys; sys.path[:0] = ['blender', 'shots']" -P shots/x.py -- out --frames 60 --pct 25 --samples 8`

## Storyboard (`build.sh --preview`)

Runs compile, plan, voice (Edge TTS), fit, stills and the storyboard, records
nothing, and writes `videos/storyboard.html`: a bar of scenes by length (against
`project.target_seconds` when set), per scene a still or a placeholder, its time
span, type, `note:`, lines and words per second, and a play button that plays the
real voice and highlights the scene on screen at that moment.

Still per scene, first that works: the middle frame of the scene's cached clip when
the cache says it is current; the middle frame of a `screen_recording` source; a
Playwright screenshot of an `html_mockup` or card; one `blender` frame; else a
placeholder, with a `preview: no still for <id> (<reason>)` line in the build output.

Flags per scene: the lint (below) on the measured voice, plus two checks of the files:

| Flag | What to do |
|---|---|
| `retime: ... limit 0.5x to 4.0x` | Cut the recording closer to its line, lengthen the line, or set `fit: trim`. |
| `missing: <file>` | The `source:` does not exist yet. Fine on the first preview; record or write it before the build. |

A missing shot script gets a placeholder and a `shot script not found` line, not a flag.

## Lint

One rule set (`say_plan.lint`), printed in two places: `bash scripts/build.sh --plan`
under `lint:` (`scene N:` or `film:` first), and the storyboard (per scene on the page,
`<scene id>:` or `film:` in the build output). Lint never stops a build; the storyboard is
the gate. Times are the seconds a scene owns the picture.

| Message | Rule | What to do |
|---|---|---|
| `silent for X s` | over 2.5 s with no line, not `endcards` | Give the scene a `say:` line, or shorten its `duration:`. |
| `fast: X words per second` | over 3.0, measured voice only | Several scenes: lower `voice.rate` (`-12%`, then `-20%`). One scene: shorten the line, or split it over two scenes. |
| `long: X s` | over 12 s; `(estimated)` before a voice exists | Split the scene in two, each with its own line. |
| `long line: X words` | a line over 20 words | Split it into two sentences or two scenes. |
| `no note: say what is on screen` | no `note:`, and not a card with fields | Add `note:`. |
| `line and note share no word: check the picture` | no content word in common (small stop-word list, a trailing s, es, ed, ing or e ignored) | Look at the picture; reword the note or change the picture. A heuristic, not proof. |
| `film is X s, target Y s` | over 15 % off `project.target_seconds`; `(estimated)` before a voice exists | Cut or add lines. |
| `pace is estimated: run --preview for measured pace` | `--plan` without a voice file for this script | Information only. |

Before the first `--preview`, `--plan` assumes a typical Edge TTS pace at your `voice.rate`
(115 words per minute for ElevenLabs, which reads long); `--preview` measures the voice
and later `--plan` runs use that rate.
How to write lines that pass: `references/script-writing.md`.

## Gate and build checks

- `--preview` ends by writing `.build/preview.json`: the sha256 of the compiled
  `scenes`, `voiceover`, `voice` and `world` (card text included, pictures not).
- A full build of a director film exits 3 with `No storyboard for this script. ...`
  when that file is missing or its sha differs. Run `--preview` again and show the storyboard.
- The user's OK is given in the conversation. Build only after it.
- `check-timing.py` fails the build when a line starts before its scene's window or
  ends after it by more than 0.25 s (`scene N: line "..." starts X s before its scene (...)`).
  For other films this check stays a warning.
- `fit: vo-words.json does not match this script, run make-vo.py` means the voice
  file is stale; the build makes it again, so this shows only when a step is run by hand.
