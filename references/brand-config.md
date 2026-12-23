# brand.yaml: full schema + tuning guide

The `brand.yaml` is the single source of truth for everything visual + auditory in your demo video.

## Quick recipes

### "I want to swap the orange to teal"
```yaml
palette:
  accent: "#5eb0a0"           # teal instead of brass
  end_card_bg: "#0e1f1c"      # cooler dark bg
```

### "I want a female narrator instead"
```yaml
voice:
  voice_id: "en-US-AriaNeural"      # warm, conversational
  # or: en-US-JennyNeural (newscaster), en-GB-SoniaNeural (UK), en-AU-NatashaNeural (AUS)
```

### "I want it shorter: 30s instead of 50s"
```yaml
scenes:
  speedup: 1.50               # was 1.20
voiceover:
  # cut 5 lines, target ~50 words instead of ~80
  - { text: "Every session starts blank.", pause_after: 0.8 }
  ...
```

### "I want a different backdrop photo"
Browse Unsplash → "workspace by window" / "developer desk" / etc.
Click photo → copy URL → drop into `brand.yaml`:
```yaml
backdrop:
  source: "https://images.unsplash.com/photo-XXXX?w=1920&h=1080&fit=crop&q=85"
```
Or download manually to `assets/backdrop.jpg`.

## Full schema

### `project`
```yaml
project:
  name: "MyProduct"           # used in terminal headers
  url: "myproduct.com"        # used in title bar + end card
  version_tag: "v0.1.mp4"     # shown in title bar (good for iteration tracking)
```

### `palette`
```yaml
palette:
  bg:          "#0a0705"      # terminal bg
  fg:          "#dcd7cf"      # text foreground
  fg_lo:       "#a9a49c"      # dim text (subheadings, paths)
  fg_faint:    "#7a736c"      # faintest (timestamps, labels)
  accent:      "#dbaf71"      # cursor, links, highlights
  rule:        "#29231f"      # subtle dividers
  end_card_bg: "#1e1714"      # end card (can differ from terminal)

  memory_type_colors:         # only used in knowledge graph scene
    fact:        "#c9a471"
    skill:       "#84b385"
    decision:    "#c37b7d"
    preference:  "#d0c3a7"
    constraint:  "#7a8ea8"
    correction:  "#d3896c"
    episodic:    "#a18cc8"
    task:        "#c3b16d"
```

The values above are the format and the defaults, not a recommendation: a user's brand colours win,
otherwise choose them for the film's subject. A director film that keeps a shipped example's palette is flagged.

### `world`
```yaml
world:                        # needed when a film with `say:` has a `type: blender` scene; all text is free
  place:   "..."
  hero:    "..."
  props:   ["...", "..."]     # [] when the place has none
  palette: "..."
  why:     "..."              # how it follows from the scenario
  # reuse: "..."              # the user's reason to reuse scenery of an earlier film (a series)
```
How to derive it, and the reuse check: `references/director.md` (World).

### `output`
```yaml
output:
  quality: small              # small (default) | high
```
| | `small` | `high` |
|---|---|---|
| `final-with-captions.mp4`, `final-timeline.mp4` | CRF 26, tune stillimage, 128k audio | CRF 18, 192k audio |
| `final-framed.mp4` | CRF 28, 96k audio | CRF 18, 192k audio |

Resolution and frame rate stay the same. Steps inside `.build/` always keep full quality, so a film is made
small once. The settings are in `delivery.py` and `delivery.mjs`.

### `logo`
```yaml
logo:
  svg_inline: |
    <svg viewBox="0 0 600 400" width="260" height="170">
      <!-- your SVG markup here -->
    </svg>
  wordmark_italic: "Exo"
  wordmark_roman:  "Vault"
  # OR: wordmark_full: "MyProduct"   (skip italic/roman split)
```

**Logo tips**:
- Use viewBox 600×400 for orbital/atomic logos
- Keep stroke widths between 2.5-4 (looks good at 260px render)
- Use 2 colors max, match `accent` and `fg_hi`
- For complex logos, just paste full SVG into `svg_inline`

### `typography`
```yaml
typography:
  display: "Newsreader"          # end-card wordmark serif
  body:    "Geist"               # UI sans (only used in HUD overlays)
  mono:    "JetBrains Mono"      # terminals + spec line
```

Choose them for the film, like the palette. All fonts are auto-loaded from Google Fonts.

### `voice`
```yaml
voice:
  provider: "edge-tts"
  voice_id: "en-US-AndrewNeural"
  rate: "+0%"                    # -10% slower, +10% faster
  leading_silence: 0.2           # seconds of silence before first word
  wpm: 190                       # example rate: see make-vo.py output for your real measurement
```

**`provider: "elevenlabs"`** (optional, **paid**), higher-fidelity narration via the
ElevenLabs `with-timestamps` API instead of the free Edge TTS default:

```yaml
voice:
  provider: "elevenlabs"
  voice_id: "21m00Tcm4TlvDq8ikWAM"   # ElevenLabs voice id, not an edge-tts name
  model_id: "eleven_multilingual_v2" # optional default; eleven_v3 and eleven_v4 also work if your key has them
  # output_format / language_code / settings: optional, see elevenlabs_api.py
```

- **Key**: never in brand.yaml (refused, see below): set `ELEVENLABS_API_KEY`,
  or point `DEMO_ELEVENLABS_ENV_FILE` at a file containing
  `ELEVENLABS_API_KEY=...`, or drop a `.env` next to `brand.yaml`. No default
  path into another project.
- **`rate` is edge-tts only** and is ignored (with a warning) for elevenlabs.
- **Cost gate (mandatory workflow)**: every line is cached per (voice, model,
  settings, format, language, text) under `.tts-cache/elevenlabs/`; an
  unchanged line is never re-billed. Before the FIRST request for any
  uncached line, the build refuses and prints the `Billed services` block
  (uncached line/character counts) plus an 8-hex **approval code**, see
  *Cost-gate protocol* in SKILL.md and *Cost gate details* below.
  `spend-gate.py` makes this refusal with **no network call**.
- **Never** put an API key in `brand.yaml`: `apply-brand.py` refuses any
  key that matches `api[_-]?key|secret|token|password|xi[_-]?api`
  (case-insensitive) anywhere in the file, naming the dotted path but never
  the value.

#### Cost gate details

Applies to `voice.provider: elevenlabs` and `music.mode: elevenlabs`.

- `spend-gate.py estimate` (run by `--plan`) prints the `Billed services` block
  (uncached TTS lines and characters, music budget in seconds) and an 8-hex
  code hashed from the uncached lines, the music budget and config, a retry, and the
  number of paid requests in the ledger, so a code pays for one order. `check` (full build) and
  `check --voice-only` (`--preview`, voice lines only, no music) refuse with
  exit 4 unless `--approve-spend <code>` or `DEMO_APPROVE_SPEND=<code>` matches.
- On a pass, `check` writes `.build/.spend-approved.json`, the one record
  `make-vo.py` and `make-music-elevenlabs.py` read. They never compute or print
  a code of their own. Music is approved as a budget (`music_max_seconds`, from
  the scenes' `duration:` or `music.max_seconds`, the larger one), checked against the real
  track when it is composed.
- The record is single use: `check` deletes any old record first and writes a
  new one only after passing. It holds `voiceover_sha` and `music_cfg_sha`
  (music config minus `volume`), so an edit after approval refuses (exit 4)
  instead of billing what the user never saw. A record `spend-gate.py` did not
  write (unreadable, or no expected field) is removed and refused once.
- A music track rejected for a silence dropout, or because it cannot be played, stays in
  `.music-cache/elevenlabs/rejected/<key>-<n>.mp3` and the build refuses
  (exit 5) naming it. A retry needs `DEMO_RETRY_REJECTED=1` set when
  `spend-gate.py check` runs (stamped as `retry_rejected: true`; `estimate`
  lists it as a billed retry). Setting it only for the music step does nothing.
- Lines and tracks are cached (`.tts-cache/elevenlabs/`, `.music-cache/elevenlabs/`),
  so an approved rebuild never bills unchanged content; `requests.json` in the music
  cache lets the gate see that a track exists before the film is assembled. Each request
  that was or may have been billed appends one line to `.spend-ledger.jsonl` (kind, cache
  key, characters or seconds, status, the `character-cost` header when present), never the
  key or the text. Status: `success`, `unusable` (a line without word times or sound),
  `rejected_dropout`, `rejected_unreadable`, or `unknown` (the answer was lost).
- `pcm_`, `ulaw_` and `alaw_` output formats are refused before paying: the build cannot
  read raw audio back.
- `prereqs` and the build never call the subscription endpoint, so a key that
  can synthesize but gets 401 on `/v1/user/subscription` works.

**`voice.wpm`** calibrates `--plan`'s narration-length estimate to how THIS
voice actually speaks. The value shown above (190) is an illustration only.
To measure the real rate: after your first full build, `make-vo.py` prints
the actual rate your voice achieves at the given rate setting, plus the exact
line to paste here. The measurement is cached per-project in 
`.build/vo-calibration.json` (keyed on `voice_id`+`rate` pair) so later 
`--plan` runs pick it up automatically. Set it explicitly only to override
that measurement or cache.

This is your voice's PURE articulation rate (word count over spoken-word
time only, excluding pauses and edge-tts's per-segment silence padding) --
it reads noticeably higher than a rate that folds padding in. `--plan` adds
the leading offset, internal pauses, and per-line padding back separately
(also from the cache), so the final estimate still lands on the real
speech-end; don't compare this number against an estimate that includes
those terms already baked in.

**Top voice picks**:
| voice_id | Tone | Best for |
|---|---|---|
| `en-US-AndrewNeural` | Warm, confident, authentic | Default |
| `en-US-ChristopherNeural` | Reliable, authority | Enterprise / B2B |
| `en-US-EricNeural` | Rational, calm | Technical demos |
| `en-US-AriaNeural` | Friendly, conversational | Consumer apps |
| `en-US-JennyNeural` | Newscaster | Polished announcements |
| `en-US-SteffanNeural` | Storyteller | Long-form |
| `en-GB-RyanNeural` | UK male, refined | International polish |

Full list: https://gist.github.com/BettyJJ/17cbaa1de96235a7f5773b8690a20462

### `music`
```yaml
music:
  mode: "library"                # "library" | "procedural" | "file" | "none"
  style: "calm"                  # "calm" | "uplift" | "tech" | "bugfix"
  volume: 0.45
  # file: "assets/track.mp3"     # mode: file only
```

`library` fetches one CC0 / public-domain track per mood from
`music/manifest.yaml` (primary, then alternate) into a per-user cache
(`XDG_CACHE_HOME` or `~/.cache`, `%LOCALAPPDATA%` on Windows, override with
`DEMO_MUSIC_CACHE`) and verifies its sha256 on every use. A failed fetch prints a
WARNING and uses the `procedural` preset of the same mood, so an offline build
still completes. `file` with a missing path fails the build. Whatever the mode,
the bed is looped or trimmed to the final video length and faded out.

**`mode: "elevenlabs"`** (optional, **paid**), a composed original track from
ElevenLabs Music, built from the REAL assembled scene spans (not an
estimate) so sections line up with what actually plays:

```yaml
music:
  mode: "elevenlabs"
  styles: ["instrumental", "cinematic ambient electronic", "warm analog"]  # optional
  negative_styles: ["harsh"]        # optional, "vocals"/"silence"/"drops out" always added
  model_id: "music_v1"              # pinned default; only change if you know why
  # seed: 42                        # optional, for reproducibility
  # max_seconds: 60                 # only needed if any scene has no `duration:`,
                                     # spend-gate otherwise predicts it from scene durations
```

Same cost gate as `voice.provider: elevenlabs` above, approved as a
**budget** (`music_max_seconds`), not a hash of the exact composition plan;
`spend-gate` predicts it from every scene's `duration:` (longer when `speedup` is
below 1 or `scenes.autofit` is on, rounded up to 5s); a larger `music.max_seconds`
wins, and it is required when any scene has no `duration:`, set it explicitly then, or `estimate`/`check` refuse naming it. The real track is
cached under `.music-cache/elevenlabs/` and checked against that budget when
it's actually composed. After a successful (uncached) request, the build
runs `ffmpeg silencedetect` on the result; a detected silence dropout, or a file that cannot be played,
quarantines the file to `.music-cache/elevenlabs/rejected/<key>-<n>.mp3`
(each attempt numbered, so nothing overwrites the evidence) and **fails the
build with no fallback**, a paid call that produced a bad track is retried
explicitly, never silently swapped for `procedural`/`library`. Retrying is a
two-step opt-in: set `DEMO_RETRY_REJECTED=1` when running `spend-gate
check` (not just at build time), it stamps the approval record, and only
that record's flag, not the env var alone, authorizes the retry.

### `verify`
```yaml
verify:
  white_threshold: 120           # absolute brightness (signalstats YAVG) a flash must exceed
  flash_margin: 60               # and how far above the file's median brightness it must be
```

`verify-final.py` runs after the mux: duration equals the rough cut within 0.5 s,
an audio stream exists and is not silent where the narration ends, no frame is
brighter than both `white_threshold` and the file median plus `flash_margin`
(so a light-themed app passes while a one-off white frame fails; a bright run of
1 s or longer counts as a light screen and is ignored, `FLASH_MAX_S` in the script), and the
captions are printed next to each scene.

An intended bright transition shorter than 1 s fails too: the check cannot tell it from a capture defect.
Look at the frame the message names, and if it is meant, do one of these, never cut the transition for the check:

- set `white_threshold` just above the brightness in the message (`frame at 12.4s has YAVG 171`: use 175).
  Both limits must be exceeded to fail, so raising one is enough, and a brighter stray white frame still fails;
- a transition to full white leaves no room above it: `white_threshold: 255` turns the flash check off for this
  film, so look at the cuts yourself;
- `flash_margin` does the same job relative to the film's median brightness (the message prints that too).

Only the first flash is named: build again after a change. `timeline/finish.sh` does not run this check.

### `backdrop`
```yaml
backdrop:
  type:   "image"                # "image" | "color" | "gradient"
  source: "assets/backdrop.jpg"  # path or Unsplash URL
  blur:    4                     # 0-10 (depth-of-field)
  darken:  0.55                  # 0-1 (darkening overlay)
```

### `scenes`
```yaml
scenes:
  speedup:           1.20        # 1.0 realtime, 1.30 fast, 0.85 slow
  crossfade_seconds: 0.6         # transition time between scenes
  arc:              "memory-product-default"
```

Available arcs:
- `memory-product-default`, hero → typing → amnesia → graph → recall → multi-agent → endcards (memory/persistence narrative)
- `feature-launch`, hero → before → problem → reveal → benefit → cta → endcards (single-feature spotlight) [TODO]
- `tutorial-quickstart`, install → setup → first-run → result (how-to flow) [TODO]
- `custom`, define your own in `scenes/custom.yaml`

### `voiceover`
```yaml
voiceover:
  - { text: "Every session starts the same way.", pause_after: 1.1 }
  - { text: "You explain your stack.",            pause_after: 0.3 }
  # ...
```

**Writing principles**:
- **Short sentences.** 8-12 words max. Pauses do the work of commas.
- **Pace at most 3 words per second.** Edge TTS at `+0%` runs at 3.1 to 3.7; `-12%` to `-20%` brings it under.
- **Pauses are emotional beats.** `pause_after: 2.0` = "let it land".
- **Last line = thesis, not CTA.** "Memory that compounds." > "Try MyProduct today!"
- **Total ~75-90 words** for a 50s video, leaving ~5s outro hold.

### `end_cards`
```yaml
end_cards:
  tagline:   "Memory that compounds."           # italic serif, large
  spec_line: "encrypted · multi-agent · mcp-native"  # 3 dots, uppercase, small mono
  url_pill:  "myproduct.com"                    # at bottom, in pill border
```

**Tagline patterns that work**:
- `<Noun> that <verb>.` (e.g. "Memory that compounds.")
- `<Outcome>, without <pain>.` (e.g. "Persistent context, without prompts.")
- `<Action>. <Result>.` (e.g. "Save. Recall. Build.")

Keep it under 5 words.
