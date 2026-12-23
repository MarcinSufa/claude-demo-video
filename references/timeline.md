# Timeline film

A timeline film is one HTML page with every scene on one clock, rendered frame by frame.
The voice, the word times, the music and the mix come from a director film's build; only the
picture is made differently. It costs more work per scene than `scenes.sequence` and buys:

- motion that starts on the spoken word, inside a scene, not only at a cut;
- real screenshots with a camera, a cursor, clicks and highlights, sharp at any zoom;
- flow diagrams with moving packets, locks that open, text that turns into cipher text;
- 3D shots with live labels on top of them;
- no dropped frames: a slow machine renders longer, the film is the same.

For "show me the feature" the director film is enough.

## Steps

1. Write and agree the story as a director film (`SKILL.md`, steps 1 to 4). Its preview leaves
   `.build/vo.mp3`, `.build/vo-words.json` and `.build/config.json`. Scenes that will be drawn
   on the timeline can stay `card: title` in `brand.yaml`: only their `say:` is used.
2. `cp -r "${CLAUDE_SKILL_DIR}/assets/timeline" demo-video/`, replace the colours, fonts and background in
   `timeline/index.html` (placeholders) with this film's own, and collect the real screens (below) in `timeline/shots-app/`.
   The stage is empty: only `--bg` is painted (Background, below).
3. Write `timeline/film.js`: `scene(n, build)` for each narration line n, `await ready()` last.
   Check layouts with stills, a few seconds per picture:
   `node timeline/render.mjs still 1.5,4,7.2 out`
4. Render, about 1 minute for 90 s on a 24-core laptop, longer on a smaller one: `node timeline/render.mjs film frames`
5. `bash timeline/finish.sh frames` encodes, fits the music, mixes and writes
   `videos/final-timeline.mp4`. It refuses frames rendered to another voice (`voice.sha256` in the
   frames folder). With `music.mode: elevenlabs` it first prints an approval code; after the user's
   yes run `DEMO_APPROVE_SPEND=<code> bash timeline/finish.sh frames`. It reads `brand.yaml` again: new
   music or output settings apply at once, but a script, voice or world the storyboard did not show is refused until a new
   `--preview`. It cannot see that the pictures follow the new world: render the film again after such a change.
   It stops on reused scenery (`references/director.md`, World); the file is small unless `output: { quality: high }`.
   Captions are already in the picture: do not burn them again.
6. Watch it all: a sheet with one frame per second, plus every cut at 5 frames per second.

A changed narration line changes the times: run the preview again, then step 4. Everything keyed
to `W()` and `S()` moves by itself.

## The engine (`timeline/engine.js`)

Times are absolute film seconds; positions are px on a 1920x1080 stage. Captions take y 950 to
1040, so keep the picture above 930.

| Call | Gives |
|---|---|
| `S(n)`, `TOTAL` | start of scene n, length of the film |
| `W(n, 'word', k)` | the second that word is spoken in line n (k-th repeat); an unknown word is an error |
| `scene(n, (el, a, b) => ...)` | a scene with a crossfade, `a` and `b` are its start and end |
| `h(parent, tag, cls, style, html)` | an element |
| `K(el, [[t, props, easing], ...])` | keyframes at absolute times; one call per property set per element |
| `pop(el, t, { x, y, s, e, out })` | an entrance, and an exit at `out` |
| `words(el, text, t, style, { times })` | a headline that rises word by word |
| `win(el, { x, y, w, h, imgs, iw, ih, views })` | screenshots with a camera; returns `hl(rect, from, to)` and `cursor(moves, from)` |
| `lines(el)`, `line(svg, path, t, { out })`, `packet(el, path, t)` | a connector that draws itself, and a dot that travels along it |
| `node`, `label`, `pulse`, `ic(name, size, colour)`, `padlock` | parts of a diagram |
| `scramble(node, from, to, t, seconds)` | text that turns into other text through noise |
| `shot3d(el, 'shots/open', frames, a)` | transparent 3D frames (path relative to `timeline/`) |
| `tick((t) => ...)` | anything computed per frame |

`translate`, `scale`, `rotate` and `opacity` are separate properties: give each its own `K` call
when their timing differs. Two `K` calls on the same property of one element fight, and the later one wins.

## Background

The engine paints nothing behind the scenes. Draw what this story needs: in `index.html`, in `#bg`, or in a scene.
`<body class="ambient">` in `timeline/index.html` turns on one ready background: three drifting glows
(`--glow1` to `--glow3`), a dot grid, a vignette, and a glow behind every `shot3d`.

A film keeps its own copy of the engine, so it changes only when you copy a newer `engine.js` into it. In
0.12.0 that background was always on: to keep it after the copy, add `class="ambient"` to the film's `<body>`.
A film that keeps its old `index.html` without the class still has the vignette: delete its `#vig` rule to lose it.

## Real screens

- Capture with Playwright at `deviceScaleFactor: 2`, 1600 px wide (`iw`), with made-up data,
  never a customer's. The camera can then zoom to 2x and stay sharp.
- Save the boxes to highlight in the same run (`locator.boundingBox()` into a `rects.json`)
  instead of measuring them on the picture.
- Capture each state (before the click, after the click) and list both in `imgs` with the time of the change.
- Read every sentence visible on a screen: the film repeats the claims the app makes.
- Claims need a source: check each spoken sentence against the code or a measurement before the voice is made.

## Pitfalls

- 3D first, frames after. Blender and several headless browsers on one laptop GPU overheat it: measured
  2 s per 3D frame alone, 8 to 11 s with browser stills running beside it.
- A faster voice makes scenes shorter. Tie the end of a move to `b` or `S(n)`, not to a fixed number of
  seconds after a word: `K` stops the render ("keyframes out of order") when an end lies before its start.
- `still` tolerates 3D frames that do not exist yet; `film` stops on them.
- Do not use `transition`, `setTimeout`, `requestAnimationFrame` or `<video>`: they run on the wall clock, not on the film clock.
- Text that fits at the start can overflow when a camera zooms: take a still at the end of each camera move.
