# Director mode: design

Date: 2026-12-20 (revision 2, after two outside plan reviews; card templates added on the owner's decision). Branch: `feat/director-mode`. Target version: 0.11.0.

## Why

The reference film (97 s, shown to a customer) was built by hand next to this
plugin: about 853 model turns and 494k output tokens for one series of versions.
Rendering was cheap (0.5 s per 3D frame). The cost was rework:

- Narration and picture were timed by hand (`subs4.py` holds typed offsets), so
  every script change meant re-timing every scene.
- Pictures were made before the story was agreed, so whole versions were thrown away.
- Each 3D shot was a 550-line script, about 430 lines of it copied from the previous shot.
- No script checked that a narration line plays over its own scene.

Director mode moves those four things into scripts. The model writes one file and
answers at most 5 questions; everything else is a command.

## What the user gets

1. One film file (`brand.yaml`) where every scene carries its own narration line (`say:`)
   and a one-line `note:` of what the picture shows.
2. `build.sh --preview`: a storyboard page with the real narrator voice, in about a
   minute. It works before any card, shot or recording exists, so the story is
   agreed first and pictures are made after.
3. A preview gate: a director film does not build until a storyboard was generated
   for exactly that script.
4. A hard check that every narration line plays inside its own scene, start and end.
5. Five card templates (title, problem, metric, evidence, cta) filled from fields in
   `brand.yaml`, so a card is a few lines of YAML and not a hand-written HTML page.
6. A `blender` scene type with a small generic kit, so a 3D shot is about 60 lines.

A director film is a film where at least one `scenes.sequence` item has `say:`.
The compile step marks it (`"director": true` in `config.json`); every new rule
below keys on that marker. Films without `say:` build as before, with one
exception named in "Voice timeline".

## Piece 1: `say:` binds narration to a scene

```yaml
scenes:
  sequence:
    - { type: blender, script: shots/problem.py, note: "two trucks arrive, one was ordered",
        say: "One order, two mixes. The app plans two trucks. The customer wants one." }
    - { type: html_mockup, source: mockups/title.html, duration: 2.5 }      # silent
    - { type: html_mockup, source: mockups/ticket.html,
        say: ["The bug is reported in Jira.", "Nobody has reproduced it yet."] }
    - { type: screen_recording, source: footage/flow.mp4,
        say: "Here is the whole user flow." }
    - { type: html_mockup, source: mockups/outro.html, say: "One command. One proof." }
```

Compile rules (`apply-brand.py`, each error names the scene by its 1-based number):

- `say:` is a string or a list of strings, only under `scenes.sequence`. `say:` under
  `scenes.custom_scenes` is an error ("move the scenes to scenes.sequence").
- A director film must not have a top-level `voiceover:` list, `scenes.autofit: true`,
  an enabled mascot, or `scenes.speedup` other than 1.0. When `scenes.speedup` is
  absent the compile step sets it to 1.0 (the legacy default is 1.20). Reason: every
  scene is already fitted to the voice; a second global speed scaled 3D shots twice
  and let an app recording play faster than the retime limit.
- The `say:` lines are compiled, in scene order, into the same `voiceover` list
  `make-vo.py` already reads. Each item carries `scene` (0-based position).
- A scene with `say:` must not set `duration:`. Its `pause_after` (default 0.5 s)
  must be at least `lead` (0.3 s), so its last word ends before the cut.
- A scene without `say:` is silent. It needs a length: `duration:` or a known
  recorder length (`endcards`: 15 s), at least `2 * crossfade + 0.5` s.
- Silence in the voice track: a silent scene between two speaking scenes adds
  `len - XF` to the pause before the next line. Silent scenes before the first
  line become one head pause of `sum(len - XF) + XF/2 + lead - leading_silence`,
  so the first word lands `lead` after its scene takes over the picture. Silent
  scenes after the last line add nothing.

Fit rules:

- After the voice is generated, `fit-scenes.py` writes each scene's `fit_duration`
  into the plan from the measured voice: the cut to the next speaking scene lands
  `lead` (0.3 s) before that scene's first word; the last speaking scene holds
  `tail` (1.5 s) after the last word.
- The recorded clip is fitted to `fit_duration` on a build-local copy. `fit: trim`
  freezes the last frame or trims (default for cards and 3D); `fit: speed` retimes
  the whole clip (default for `browser_capture` and `screen_recording`, so an app
  flow is never cut off). A retime outside 0.5x to 4.0x is an error that names the
  scene. The storyboard shows the same error earlier, as a flag.
- Imported footage is never written to: in a director film a `screen_recording`
  is always copied to a build-local clip first.
- `fit_duration` is not part of the scene cache key: editing a line re-fits the
  cached recording, it does not record the app again. The cache version is not
  bumped, so existing films keep their cached clips. A 3D shot is the exception:
  its frame count follows the fit, so a changed length renders again.
- A fitted scene shorter than `2 * crossfade + 0.5` s is an error that names the
  scene ("merge this line into a neighbour or lengthen it").
- `check-timing.py`: in a director film, a line that starts before its scene's
  window or ends after it by more than 0.25 s fails the build (for other films
  this check stays a warning).

Timeline math (seconds; `XF` = crossfade; `T[i]` = start of scene i's first word):

```
start[0] = 0
speaking scene i, next speaking scene j, silent scenes s between them:
    end[i] = (T[j] - lead) + XF/2 - sum(len[s] - XF for s)
last speaking scene:  end[i] = speech_end + tail
silent scene s:       len[s] = duration[s] ; end[s] = start[s] + len[s]
every scene:          start[k+1] = end[k] - XF ; len[k] = end[k] - start[k]
window of scene k:    [start[k] + XF/2, end[k] - XF/2], no shrink at the film's first and last edge
```

## Voice timeline

One timeline is used for the fit, the captions, the storyboard and the final mix.

- `mix-final.sh` delays the voice by `voice.leading_silence` (it was a fixed 200 ms
  while `make-vo.py` offset the word times by the configured value). This is the
  one change that also reaches films without `say:`, and only those that set
  `voice.leading_silence` to something other than 0.2: their captions were off by
  the difference and now are not.
- The storyboard player adds the same offset to the audio position.
- `vo-words.json` carries `timing_sha`: text, pause and scene of every item, plus
  voice id, rate, pronunciation map and leading silence. A measurement is used only
  when the sha matches and every non-empty line has word times. `--plan` and the
  fit use one shared function for that test.
- A `say:` line for which Edge TTS returns no word times (numbers or symbols only)
  stops `make-vo.py` with the scene number.
- `make-vo.py` compares its computed track length with the real `vo.mp3` and stops
  when they differ by more than 0.1 s. (Measured on 20 joined segments: 0.0001 s.)

## Piece 2: `--preview` storyboard

`bash scripts/build.sh --preview` runs: compile, plan, voice (Edge TTS, free),
fit, stills, storyboard. It writes `videos/storyboard.html`, one self-contained file:

- A bar of scenes, width by length, coloured by scene type; total length against
  `project.target_seconds` when set.
- Per scene: a still or a placeholder, id, start to end, type, the `note:`, the
  narration lines, words per second from the measured line times.
- A play button: plays the narration and highlights the scene on screen at that
  moment. This replaces a rendered animatic: no video encode.
- Flags, computed on the time a scene owns the picture: line faster than 3.0 words
  per second; silent scene over 2.5 s (not `endcards`); scene over 12 s; a
  recording whose retime is outside 0.5x to 4.0x; a source file that does not exist yet.

A missing card, shot script or recording never fails the preview: the scene gets a
placeholder with its type, file name and `note:`. This is what makes the first
preview a story check with no pictures made.

Still per scene, first that works: middle frame of the scene's cached clip when the
cache says it is current; middle frame of a `screen_recording` source; a Playwright
screenshot for `html_mockup`; one frame at 25 % size for `blender`; else the placeholder.
The real app is not recorded in preview.

## Piece 3: preview gate

- `--preview` ends by writing `.build/preview.json`: the sha256 of the compiled
  `scenes`, `voiceover` and `voice` blocks.
- A full build of a director film exits 3 with one instruction line when that file
  is missing, unreadable or its sha differs. The check runs right after the plan is
  resolved, before anything is generated.
- The user's OK is given in the conversation. `SKILL.md`: build only after the user
  says the storyboard is OK. There is no approval file and no `--approve` flag: a
  file the model writes itself proves nothing, and a narrow hash would have certified
  films nobody looked at.
- The gate proves that the script and scene list were previewed. It does not hash
  the pictures.

## Piece 3b: card templates

```yaml
- { type: html_mockup, card: metric, say: "From two trucks to one.",
    fields: { before: { value: "2", caption: "trucks" }, after: { value: "1", caption: "truck" } } }
```

- `card:` replaces `source:` (both together is an error naming the scene). The compile
  step renders the template with the brand palette and fonts into `.build/` and the
  scene then records like any `html_mockup`.
- Templates: `title`, `problem`, `metric`, `evidence` (a real screenshot embedded,
  optional zoom into a region), `cta`. Every text field is HTML-escaped; unknown and
  missing fields are errors.
- Large type for a phone screen; text shrinks to fit its box and never overflows.
- Works in films with and without `say:`.

## Piece 4: `blender` scene type and kit

```yaml
- { type: blender, script: shots/problem.py, samples: 48, say: "..." }
```

- Shot script contract (the hand-made shots already follow it):
  `blender -b --factory-startup --python-exit-code 1 --python-expr "<add kit dir and shot dir to sys.path>" -P <script> -- <out_dir> --frames N --pct P --samples S [--still f1,f2]`
  writes `f0001.png ...` (animation) or `s0060.png` (stills).
- `--frames` is the fitted length x 30. A shot script keys its motion as fractions of that length.
- `render-blender.py`: finds Blender (`$BLENDER`, then PATH, then the default
  Windows and macOS install folders), renders into an empty temporary folder,
  requires exit code 0 and a complete run of non-empty frames, encodes them to the
  scene clip and deletes the folder. The existing scene cache decides whether a
  shot renders again (shot script, kit files, frames, samples).
- Kit, `assets/blender/dvkit.py`, generic only: argument parsing, scene reset,
  materials, primitives, keyframe helpers, light, orbit camera, render settings,
  and `label(text, location)` (text that faces the camera, so a shot reads without sound).
- `assets/blender/examples/`: two shots (`problem.py`, `verified.py`) and
  `delivery_props.py` (island, road, truck, plant, building, crane, badge). These
  are examples for one subject, copied into a project's `shots/` when wanted. No
  customer names or logos.
- The scaffold copies `assets/blender` into the project. Blender and the kit folder
  are required only when the plan has a `blender` scene.
- No mascot overlay on `blender` scenes.

## Piece 5: skill text

`SKILL.md` gets a short "Director film" path, details in `references/director.md`:

- Interview, at most 5 questions: who watches and where; the one claim to prove;
  target length; voice; 3D or not.
- Order of work: write the film file with `say:` and `note:` only; `--preview`; show
  the storyboard and wait for the user's OK on the story; only then make cards,
  shots and recordings; `--preview` again; wait for the OK; build.
- Which picture when: real app = proof; real report, zoomed = evidence; HTML card =
  a tool that is private, slow or not built; 3D = the problem in the real world and
  the payoff, at most 2 shots and about 10 s in total.
- Narration: one line per scene, at most 3 words per second, every scene over 2.5 s speaks.
- The scope line "Not for pure motion graphics" stays true.

## Out of scope for 0.11.0

- Mascot overlay in a director film.
- A rendered moving animatic; trying out the music in the preview.
- Loading ready 3D models; generic 3D templates (screen slab, node flow).
- Sound effects, speed ramps inside a 3D shot, a paid voice, Remotion.
- Changing the music mix (the film used a flat 13 % bed; the plugin ducks at 45 %).

## Acceptance

- Unit tests and the smoke tiers pass, including a director film fixture built end to end.
- Rebuild: the reference film is rebuilt from its existing footage, cards and two
  example shots. This proves timing and repeatability only: `check-timing` passes,
  no hand-typed time offset anywhere in the project.
- New film: one short film on a different subject, from the first prompt to the
  final build. Reported: model turns and output tokens against the 853 turns and
  494k tokens of the hand-made series.
