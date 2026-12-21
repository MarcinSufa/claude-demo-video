# Director film 2: script to finished film (0.13.0)

Status: draft, revision 3 (user decisions on the open questions folded in; M9 motion scenes added, 2026-12-21). Builds on `2026-12-20-director-mode-design.md` (0.11.0) and assumes the 0.12.0 merge (ElevenLabs voice with timestamps, the spend gate, ElevenLabs music) has landed.

## Why

0.11.0 gives the skill the mechanics of a director film: a `say:` line per scene, a fit to the measured voice, a storyboard, card templates and a small Blender kit. What it does not give is the craft around those mechanics. A hand-made reference film (97 s, built outside this repo) shows the gap:

- The script was written by a person. The skill has no method for turning "make me a 60 s film" into five beats and a line per scene, and nothing checks the result before the voice is paid for.
- Every 3D object in that film (a faceted island, buildings, a crane, a vehicle, a badge, a small robot character) was modeled in code from primitives. The kit has `box`, `cyl`, `cone`, `beam`, but no recipe for a class of object, no way to look at one still before animating, and the render uses AgX, which washed out the brand colors.
- Before the expensive renders, the author watched the film as stills held for each line with the real voice. The storyboard page is not a film.
- The mix had short sound effects on word cues, a speed ramp inside the opening 3D shot, and a flat music bed at 13 %, where the skill offers only a ducked bed at 45 %.
- The director path refuses the mascot.

0.13.0 closes these gaps so that one prompt can end in a film of that kind, and adds a second 3D path (Three.js) for users without Blender.

## What the user gets

1. **A script from five questions** (M1). The skill asks at most five questions, writes the story as `say:` and `note:` lines in `brand.yaml`, picks a picture per scene, and `--plan` lints the script before any voice is made. Usable the day it ships for a 60 s interview film.
2. **3D objects made to order** (M2). Modeling helpers and object recipes in the Blender kit, a modeling guide, a one-still loop to iterate on a model, optional import of a model file the user supplies, and Standard color.
3. **An animatic** (M3). `videos/animatic.mp4`: the stills held for each line, the real voice and the music bed, before any scene is rendered.
4. **Sound effects and speed ramps** (M4). `sfx:` cues on a word or a time; a `ramp:` inside a 3D shot.
5. **The mascot in a director film** (M5).
6. **A flat music bed** (M6), the default for director films; ducking stays the default elsewhere.
7. **A second 3D path** (M8): a `threejs` scene recorded frame by frame, no Blender needed.
8. **Motion-graphics explainer scenes** (M9): a `motion` scene drawn in SVG and HTML, animated by keyframes anchored to the words of its line, with a virtual cursor and a CSS 3D camera, re-timed for another language without touching the scene code.

## Pieces

### M1: Script writing

**Interview.** The Director film section of `SKILL.md` replaces its interview with five questions, asked in one message, answered in any order:

1. Who watches it, and where (a call, a page, a social feed)?
2. What should they do after watching?
3. How long (30, 60, 90 s)?
4. The one thing the viewer must remember.
5. What real material exists (app recordings, a live URL, screenshots, numbers with a source)?

Voice (free Edge TTS or paid ElevenLabs) and 3D are not asked: the skill decides them from the answers and states them in the plan; the user overrides in one line (user decision). A missing answer gets a stated default, never a second round of questions.

**Story.** `references/script-writing.md` holds the method:

- Five beats in order: hook, problem, solution, proof, close. Each beat is one to three scenes. The hook states the remembered thing or its opposite in under 4 s.
- Word budget: about 2.5 spoken words per second of film (60 s is about 140 words). The plan divides the budget across beats (hook 10 %, problem 20 %, solution 35 %, proof 20 %, close 15 %).
- One line per scene, one idea per line, under 20 words, spoken style (numbers as words where the voice would say them).
- A picture per scene, chosen in this order: a real app recording when the line names something the app does; a card template (`problem`, `metric`, `evidence`, `cta`, `title`) when the line is a claim, a number or a call to action; a 3D shot only when the line describes something that has no screen (a place, a physical process, an abstract flow) and the user agreed to 3D.
- `note:` says what is on screen in plain words, so the lint and a reviewer can compare line and picture.
- A self-check before writing the file: read the lines alone (do they tell the story?) and the notes alone (do they show it?).

`assets/director.60s.example.yaml` is a 60 s, eight-scene example written by this method, with generic subject matter.

**Lint.** A pure `say_plan.lint(scenes, lines, target_seconds, measured)` returns a list of `(scene_index, level, message)`. It owns the storyboard flags that today live in `make-storyboard.py` (`FAST_WPS`, `SILENT_SECONDS`, `LONG_SECONDS`, the retime range), so the storyboard and `--plan` print the same list (one rule set, not two). New rules:

| Rule | Level |
|---|---|
| Scene over 2.5 s with no `say:` (endcards excepted) | warn |
| Over 3.0 words per second (measured lines only; on estimated lines `--plan` prints "run --preview for measured pace") | warn |
| Scene without `note:` (and not a card, whose fields serve as its note) | warn |
| Line that shares no content word (stop words removed, simple stem) with its note or card fields | warn |
| Line over 20 words | warn |
| Total length off `project.target_seconds` by more than 15 % | warn |

Lint never fails the build, and no rule ever becomes an error (user decision); the preview gate stays the only stop. The "line matches picture" rule is a heuristic and is meant to make the author look, not to prove a match.

### M2: Making 3D models

The goal is that the skill can model what a script asks for, not that it ships a library of finished models.

- **Kit helpers** (`assets/blender/dvkit.py`, subject-free as today): `sphere`, `ico`, `torus`, `hemisphere`, `bevel(obj, width, segments)`, `array(obj, count, offset)`, `join(objs)`, `smooth(obj, on)`, `jitter_slab(radius, depth, sides, amp, seed)` (a faceted slab from a cylinder whose rim is displaced by a sum of sines), `scatter_free(count, area, min_gap, seed)` (rejection sampling, deterministic), `import_model(path, loc, height)`.
- **Recipes** (`assets/blender/recipes.py`, new): one function per common object class, built only from kit helpers: `vehicle` (chassis, cab with bevel, glass, lamps with emission, wheels that spin by distance over radius, an optional rotating body part), `building` (a frame of columns per floor and slabs, or a gabled house), `lattice_tower` (diagonal beams, a jib on an empty keyed in rotation), `tree`, `rock`, `tuft`, `badge` (disc, check mark from two boxes, glow, scale pop and bob), `character` (sphere head, hemisphere body, bevelled boxes, arm pivots as empties, hop and wave keys), `island` (`jitter_slab` with soil and grass layers). Each takes a palette and a seed. The kit test that keeps `dvkit.py` free of subject words still holds; `recipes.py` holds the subjects.
- **Guide** (`references/modeling.md`): for each object class, the primitives it is made of, the proportions that read well at 1920x1080 from an orbiting camera, the materials (Principled roughness, metal, coat, emission; colors through `rgb()`), and the common failure (too many small parts, z fighting, a part hidden by the camera path). A "describe, block out, still, refine, animate" loop.
- **Still loop.** `render-blender.py --still <scene.json> <out.jpg> [--pct 25]` exists. The guide makes it step 3 of the loop, and adds `--frame N` so a still can be taken at any time in the shot, not only the middle.
- **Import.** A `blender` scene may list `assets: [models/thing.glb]`. `import_model` loads `.glb`/`.gltf` through the bundled glTF importer and `.blend` objects through `bpy.data.libraries.load`, places the root at `loc` and scales it to `height`. The files listed in `assets:` join the scene cache key (today the key hashes only `*.py`, so a changed model would replay a stale clip). A missing file fails compile with the scene number.
- **Color.** `render()` defaults to View Transform Standard, look None. `render(view="AgX")` keeps the old look for a shot that wants it. This changes the look of existing blender shots; the change is noted in README.md.

### M3: Animatic

`bash scripts/build.sh --preview --animatic` runs the existing preview (voice, fit, stills, storyboard) and then `make-animatic.py`, which writes `videos/animatic.mp4`:

- One still per scene (the same still the storyboard shows; placeholders become a dark card with the scene number and note, rendered by the existing still shooter), held for the scene's fitted length, joined with the film's crossfade, no zoom or pan.
- The real voice from the preview, and the music bed from `make-music.sh` in a free mode (`none`, `file`, `library`, `procedural`). An `elevenlabs` music mode in the animatic goes through the spend gate like the full build; with no approval the animatic uses no music and says so.
- The mix is the same `mix-final.sh` with its input and output paths overridden by environment variables (one mixer, not two).
- The animatic is not a gate. It never renders a scene and never calls Blender or a browser recording.

### M4: Sound effects and speed ramps

**SFX.** A scene may carry `sfx:` cues:

```yaml
- card: metric
  say: "Orders land in four seconds."
  sfx:
    - {sound: pop, at: {word: four}}  # a word anchor in this scene's line
    - {sound: chime, at: 1.2}       # seconds from the scene start
```

- A word or mark cue resolves through the shared word anchors (below) after the fit; an unknown word or a time past the scene end fails compile with the scene number.
- Three sources, chosen per cue by the `sound:` value:
  - a built-in name (`chime` 1.6 s, `click` 0.05 s, `pop` 0.18 s, `thud` 0.6 s): synthesized by `make-sfx.sh` with ffmpeg `lavfi` at build time, so there is no audio file in the repo and no licence question;
  - a user file (`sound: sfx/whoosh.wav`);
  - a generated effect (`sound: {prompt: "soft whoosh", seconds: 1.0}`): the ElevenLabs sound-generation API, behind the existing spend gate. Each effect has a content-addressed cache key (sha256 of prompt, seconds, prompt influence, output format), stored under `.sfx-cache/elevenlabs/<key>.mp3`. `spend-gate.py estimate` lists uncached effects beside uncached voice lines and the music budget, and the same approval code covers them (`--approve-spend <code>`); a cached effect is never billed and never needs approval. Without approval the build stops with exit 4, as for voice. `--preview` (`check --voice-only`) never generates an effect; the animatic plays cached effects only.
- `mix-final.sh` places each cue with `adelay` at its absolute time and mixes it at `sfx.volume` (default 0.85) with `amix normalize=0`, before the limiter.
- No test makes a paid call: tests use a recorded response fixture.

**Speed ramp.** A `blender` or `threejs` scene may carry `ramp:` segments over its own animation, for example `[{frames: [1, 118], seconds: 5.5}, {frames: [119, 192], seconds: 1.9}]`. The renderer renders the source frames once, then retimes each segment to its seconds (frame blending for a slow segment, frame drop for a fast one) and concatenates. The sum of segment seconds must equal the fitted length within one frame, else compile fails and names the scene. A ramp on any other scene type fails compile.

### M5: Mascot in a director film

`apply-brand.py` stops refusing an enabled mascot when the film is a director film. Mascot keyframes gain a word anchor (`at: {word: "orders"}` or `at: {mark: name}`, see Word anchors) beside the existing seconds, resolved after the fit against the voice timeline, so a keyframe stays on its word when the voice changes. The overlay runs on `screen_recording`, `html_mockup` and card scenes; a keyframe that lands in a `blender` or `threejs` scene fails compile (the character belongs inside the 3D shot via the `character` recipe; user decision).

### M6: Music mix option

`music.mix: duck | flat` in `brand.yaml`:

- `flat` (default for a director film): no sidechain, `music.volume` default 0.13, fade in 1 s, fade out 2.5 s at the film end.
- `duck` (default for every other film, unchanged): `music.volume` default 0.45, sidechain compression under the voice. A director film opts in with `music.mix: duck`.

The default is chosen at compile time from the director marker, so a film without `say:` mixes exactly as in 0.12.0.

Both keep loudnorm and the timing gate. `mix-final.sh` also reads `MIX_VIDEO`, `MIX_VO`, `MIX_MUSIC`, `MIX_OUT` (defaults are today's paths) so M3 reuses it.

### Shared: word anchors and the frame recorder

Two pieces are used by several features, so each is built once.

**Word anchors** (in `say_plan.py`, pure). An anchor names a moment in the scene's line instead of a number of seconds:

- `{word: "orders"}`: the first occurrence of the word (case and punctuation ignored); `{word: "orders", nth: 2}` for a later one.
- `{mark: order}`: a mark written in the line as `{#order}` before a word, for example `say: "Every {#order}order lands on the {#map}map."`. Marks are removed before the text is spoken. A mark survives translation (the translated line carries the same marks), a word does not.
- Either form takes `offset:` in seconds (may be negative).

The time comes from the measured words in `.build/vo-words.json` after the fit. SFX cues (M4), mascot keyframes (M5) and motion keyframes (M9) all resolve through the same function. A missing anchor fails compile with the scene number and the anchor; a mark name used twice in one line fails.

**Frame recorder** (`record-frames.mjs`, new). One recorder for every page drawn frame by frame (M8 and M9): it opens a page with Playwright at 1920x1080, awaits `window.ready`, and for `i` in `0..frames-1` calls `window.seek(i / 30)` and screenshots, then encodes with the same `encode_cmd` the Blender path uses. A page without `seek` or a `ready` that never resolves fails within a timeout, naming the scene. It is built and tested on its own before either scene type uses it.

### M8: Three.js scenes

A `threejs` scene is a page that draws one shot with Three.js and is recorded deterministically, frame by frame:

- The page imports `three.module.min.js` from the same folder and exposes `window.seek(t)` (draw the state at `t` seconds, synchronously) and `window.ready` (a promise that resolves when models and textures are loaded). No `requestAnimationFrame` loop drives time.
- The shared frame recorder records it. `frames` comes from `fit-scenes.py` exactly as for `blender` (`round(fit * 30)`), so the fit, `--plan`, the storyboard still (middle frame) and the scene cache work unchanged. The cache key hashes the page, its sibling `*.js` and the files in `assets:`.
- A starter page and a tiny kit (`assets/three/dvkit.js`: scene, camera orbit, lights, palette, Standard-like color) mirror the Blender kit, so a recipe ported from Blender reads the same.
- Three.js is vendored, not fetched: `assets/three/three.module.min.js` pinned to one release, with its `LICENSE` (MIT) beside it and the version in `assets/three/VERSION`. The build copies it into `.build/`; no CDN is contacted at build time.

Why a vendored dependency is acceptable here: it is MIT, one file, has no install step and no transitive packages, runs inside the Chromium that Playwright already provides, and removes the largest prerequisite (Blender, several hundred MB to install) for simple shots (icons, flows, diagrams). It is used only when a `threejs` scene exists. It ships as planned; one shot is built both ways and compared (render time, look, lines of code), and the user makes the final keep or drop call on that comparison.

### M9: Motion-graphics explainer scenes

A SaaS explainer made without a video editor: everything is source code, so camera moves, design, timing and language versions are changed in text and re-rendered.

```yaml
- type: motion
  page: motion/dashboard.html
  say: "Every {#order}order lands on the {#map}map in four seconds."
  note: dashboard; the cursor clicks an order row, the camera tilts to the map
  keyframes:
    - {at: 0.3, target: cursor, to: {x: 640, y: 380}, dur: 0.6, ease: out-cubic}
    - {at: {mark: order}, target: cursor, do: click}
    - {at: {mark: order}, target: "#row-3", to: {opacity: 1, scale: 1.04}, dur: 0.3, ease: out-back}
    - {at: {mark: map, offset: -0.2}, target: camera, to: {tilt: 12, zoom: 1.4, x: -200}, dur: 0.8, ease: in-out-cubic}
```

- **Page.** Plain SVG and HTML (app UI, icons, cursor), styled with CSS gradients, shadows and SVG filters. It loads `assets/motion/timeline.js` and calls `timeline.mount()`, which provides `window.seek(t)` and `window.ready` (the frame recorder contract).
- **Timeline** (`assets/motion/timeline.js`, own code, MIT like the repo, no vendored library). It reads the resolved keyframes (seconds, not anchors) that the build writes next to the page, and at `seek(t)` sets each target's properties by interpolating between keyframes: `x`, `y`, `scale`, `rotate`, `opacity`, any CSS custom property, and the camera's `tilt`, `pan`, `zoom`. Easing presets: `linear`, `in-`, `out-`, `in-out-` for `quad` and `cubic`, `out-back`, `spring`. It is a pure function of `t`, so a frame never depends on the previous one.
- **Camera.** The page body sits in a stage with CSS `perspective`; the camera keyframes drive `rotateX`, `rotateY`, `scale` and `translate` on it (2.5D tilt and zoom, no WebGL).
- **Cursor.** A built-in SVG cursor target; `do: click` plays a pulse ring at the cursor position for 0.35 s and can add a pressed state to the element under it.
- **Timing.** Keyframe `at` is seconds from the scene start or a word anchor. Anchors are resolved after the fit, so a changed voice moves the keyframes with the words. The scene cache key hashes the page, its sibling files, `timeline.js`, the resolved keyframes and `frames`; a voice change re-renders only the scenes whose keyframe times moved.
- **Language versions.** `translations: {de: {voice: {...}, say: ["...", "..."]}}` in `brand.yaml` gives one line per `say:` scene, in order, carrying the same `{#marks}`. `bash scripts/build.sh --lang de` swaps the lines and voice at compile time, builds in `.build-de/`, and writes `videos/final-de.mp4`. Keyframes anchored by mark re-time from the new word timings; the scene code is untouched. A wrong line count, or a mark that the default line has and the translation lacks, fails compile with the scene number. A `{word:}` anchor in a translated build fails with a hint to use a mark.
- **Edge rules.** Two keyframes on one anchor are allowed when they set different properties or targets (applied in declaration order); two that set the same property of the same target at the same time fail compile. A keyframe that starts at or after the scene end fails compile with the scene number, its time and the scene length; one whose tween runs past the scene end is kept, and the last frame shows the tween at the scene end, with a warning.
- **Example and recipe.** `assets/motion/examples/dashboard.html`, a fake SaaS dashboard (generic name, no real brand) with a sidebar, a chart, an order table and a map card, driven by a matching example scene in `assets/director.example.yaml`; `references/motion.md` has the recipe: page structure, target ids, the keyframe keys, easing choice, camera moves, the cursor, marks for translation, and the still check (`--preview` shows the middle frame).

No new dependency: the timeline is our own code, the recorder reuses Playwright.

## Constraints

- A `brand.yaml` without the new keys builds as in 0.12.0, except the Blender color default (M2), which is noted in README.md.
- No new Python or npm dependency. One vendored file (Three.js, MIT) with its licence.
- Blender is checked only when a `blender` scene exists; Node and Playwright only when a scene needs a browser.
- Paid services only behind the existing spend gate.
- The repo is public: no private names, logos or local paths in any committed file.

## Out of scope for 0.13.0

- A library of finished 3D models.
- Physics, rigs with bones, or imported animation clips.
- Realtime recording of WebGL or motion pages.
- A visual timeline editor; keyframes are text.
- Any Remotion work.

## Acceptance

A. **Rebuild the reference film** (outside the repo, nothing committed): same story, scene count within one, length within 5 %, 3D shots made only with the kit, recipes and Standard color, SFX on the same cues, a speed ramp in the opening shot, a flat bed at 13 %. A side-by-side of five frames and the audio levels goes to the user.

B. **A new film from the first prompt** (outside the repo): a 60 s film about a generic product, from the five questions to the final mp4, with an animatic shown before render. Report model turns and output tokens against the reference effort (853 turns, 494k output tokens).
