# Writing the script of a director film

Read this before writing the `say:` and `note:` lines of a director film. It turns
"make me a 60 s film" into a story of five beats, one line per scene, checked by
`bash scripts/build.sh --plan` before any voice is made. A worked 60 s example is
`assets/director.60s.example.yaml`: it shows the format and the pacing, not a look to reuse.

## 1. Ask five questions, once

Ask them in one message; the user answers in any order. Do not ask a second round:
a missing answer gets the default in brackets, and the plan says which default was used.

1. Who watches it, and where (a call, a page, a social feed)? [a sales or demo call]
2. What should they do after watching? [visit the URL in `project.url`]
3. How long (30, 60, 90 s)? [60 s]
4. The one thing the viewer must remember. [the main thing the app does, in one sentence]
5. What real material exists (app recordings, a live URL, screenshots, numbers with a source)? [none: cards, mockups or 3D, no recordings]

Do not ask about the voice or 3D. Decide them and state them in the plan, so the user
can override in one line:

- Voice: free Edge TTS (`en-US-AndrewNeural`), unless the user asked for ElevenLabs or
  a voice id is already in `brand.yaml`.
- 3D: where the story gains from it, from no shot to the whole film. Give its render time as a cost.

## 2. Fit the story to the length

Five beats, in this order. Each beat is one to three scenes.

| Beat | What it does | Share of words | 60 s |
|---|---|---|---|
| **Hook** | States the one thing to remember (answer 4), or its opposite, in under 4 s (at most 10 words). | 10 % | 14 words |
| **Problem** | What it costs the viewer today, in their words. | 20 % | 28 words |
| **Solution** | What the app does about it, one action per scene, shown in the real app. | 35 % | 49 words |
| **Proof** | A number with a source, or the result seen from the user's side. | 20 % | 28 words |
| **Close** | The one thing again, then the action from answer 2. | 15 % | 21 words |

Word budget: about 2.5 spoken words per second of film, pauses included. 30 s is about
70 words, 60 s is about 140 words, 90 s is about 210 words. Count the words before
writing the file; cut a line rather than speed the voice up.

Scene count: about one scene per 7 s (60 s is eight scenes). A scene owns the picture
for at most 12 s; split a longer one.

## 3. Write the lines

- One `say:` per scene, one idea per line, under 20 words. Two short sentences can be a
  list: `say: ["First.", "Second."]`.
- Spoken style: short words, no brackets, no abbreviations the voice would spell out.
  Write numbers as words where the voice would say them ("forty a day", "example dot com").
- Every scene over 2.5 s speaks. Only a short title card may be silent (`duration: 2.5`,
  no `say:`), and only as a breath between beats.
- The line says what the picture shows while it shows it. Do not narrate the next scene.

## 4. Pick a picture per scene

Real UI for what the app does. For every other line the story decides: there is no order of preference
between the rest, and one film can mix them or be told in one of them throughout.

- A real app recording (`screen_recording` of the user's clip, or `browser_capture` of
  a live URL): whenever the line names something the app does and it can be recorded.
- A card template when the line is a claim, a number or a call to action: `title` (the
  hook or a breath), `problem` (what goes wrong today), `metric` (a before and after
  number), `evidence` (a real screenshot, zoomed), `cta` (the close). Fields:
  `references/director.md` (Card templates).
- A `source:` HTML mockup when the screen is private, slow or not built yet.
- A 3D shot (`type: blender`) for a place, an object, a process or an idea, or for the whole story.

## 5. Write the note

`note:` says in plain words what is on screen ("Live map: one truck turns amber, its
arrival time updates."). The lint compares it with the line, and the user reads it on the
storyboard before any picture exists. A card's fields count as its note, but write one
anyway: it is what the storyboard placeholder shows.

## 6. Check before writing the file

- Read the lines alone, top to bottom. Do they tell the whole story?
- Read the notes alone. Do they show it?
- Does the hook carry answer 4, and does the close carry answer 2?
- Is the word count within 15 % of the budget?

Then write `brand.yaml` (scenes with `say:` and `note:`, card fields if the picture is a
card) and the plan for the user: the five answers or their defaults, the voice, 3D or
not, the `world:` if 3D (`references/director.md`, World), and the word count against the budget.

## 7. Lint: `bash scripts/build.sh --plan`

`--plan` makes no voice and records nothing. Under the fitted lengths it prints `lint:`
and one line per finding, `scene N` or `film` first:

```
  lint:
    scene 2: no note: say what is on screen
    scene 3: line and note share no word: check the picture
    scene 4: long line: 23 words
    film: pace is estimated: run --preview for measured pace
    film: film is 78.6 s, target 60 s (estimated)
```

| Message | What to do |
|---|---|
| `silent for X s` | Give the scene a line, or shorten its `duration:` (`endcards` may be silent). |
| `no note: say what is on screen` | Add `note:`. |
| `line and note share no word: check the picture` | The picture may not show what the line says. Look; reword the note or change the picture. It is a word match, not proof: a right pair can trip it. |
| `long line: X words` | Split it into two sentences, or over two scenes. |
| `long: X s` | Split the scene in two, each with its own line. Marked `(estimated)` before `--preview`: check it again on the measured voice first. |
| `fast: X words per second` | Only after `--preview`, on the measured voice: several scenes, lower `voice.rate`; one scene, shorten the line. |
| `film is X s, target Y s` | More than 15 % off `project.target_seconds`: cut or add lines. |
| `pace is estimated: run --preview for measured pace` | Information: pace is not checked until the voice exists. |

Lint never stops the build; the storyboard is the gate. Before the first `--preview` the
lengths come from a typical Edge TTS pace at your `voice.rate` (marked `(estimated)`; an
ElevenLabs voice is guessed at 115 words per minute, which reads long). `--preview` makes the
voice (Edge TTS is free; ElevenLabs asks the spend gate first), measures it, and prints the
same lint on the measured lines under the storyboard; later `--plan` runs use the measured
rate.
