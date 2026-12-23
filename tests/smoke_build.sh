#!/usr/bin/env bash
# tests/smoke_build.sh — end-to-end integration smoke for /demo-video.
#
# Unit tests cover pure logic; this catches INTEGRATION breaks they can't —
# mockups not copied into .build (404 frames), a vendored-script arg skew that
# ships a mascot-less video, white-flash blank frames, etc.
#
# Two tiers, gracefully degrading:
#   * plan smoke  (always; needs only ffmpeg + python3 + pyyaml): scaffolds a tiny
#     project and runs `build.sh --plan` — exercises config parse, scene-plan
#     resolution and the drift guard.
#   * full smoke  (when node + edge-tts + a Playwright node_modules are present):
#     a real render of 2 html_mockup scenes + endcards + a shaded mascot, then
#     asserts a non-blank video came out.
#
#   bash tests/smoke_build.sh
#   DEMO_SMOKE_NODE_MODULES=/path/to/node_modules bash tests/smoke_build.sh
set -uo pipefail
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
ASSETS="$SKILL/assets"

have() { command -v "$1" >/dev/null 2>&1; }
fail() { echo "SMOKE FAIL: $1"; exit 1; }

# nonblank <video> <t1> [t2 ...] — pass (0) if ANY sampled frame has real colour
# variety (>20 distinct colours at 64x36). Sampling several frames and taking the
# richest catches a genuinely blank / white-flash render without flaking on a
# single dark beat (e.g. a long end-card scene that dominates the timeline).
nonblank() {
  local vid="$1"; shift
  local t best=0 n
  for t in "$@"; do
    ffmpeg -y -v error -ss "$t" -i "$vid" -frames:v 1 "$TMP/nb.png" 2>/dev/null || continue
    n=$("$PY" - "$TMP/nb.png" <<'PY'
import subprocess, sys
try:
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", sys.argv[1],
        "-vf", "scale=64:36", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    print(len({raw[i:i + 3] for i in range(0, len(raw), 3)}))
except Exception:
    print(0)
PY
)
    [ "${n:-0}" -gt "$best" ] && best="$n"
  done
  [ "$best" -gt 20 ]
}

# Same resolution as build.sh: $PYTHON, else python3, else python (stock Linux has no `python`).
PY=""
for c in "${PYTHON:-}" python3 python; do [ -n "$c" ] && "$c" -c "" 2>/dev/null && { PY="$c"; break; }; done
[ -n "$PY" ] || fail "python3 not found (or set PYTHON=/path/to/python)"
export PY
have ffmpeg || fail "ffmpeg not found"
"$PY" -c "import yaml" 2>/dev/null || fail "pyyaml not found ($PY -m pip install pyyaml)"

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
export DEMO_SCENERY_HISTORY="$TMP/scenery.json"
PROJ="$TMP/demo-video"; mkdir -p "$PROJ"/{scripts,templates,mascots,mockups,footage}
cp "$ASSETS"/scripts/* "$PROJ/scripts/" 2>/dev/null || true
cp -r "$ASSETS"/templates/* "$PROJ/templates/" 2>/dev/null || true
cp "$ASSETS"/mascots/*.json "$PROJ/mascots/" 2>/dev/null || true
cp "$ASSETS/package.example.json" "$PROJ/package.json"

cat > "$PROJ/mockups/a.html" <<'H'
<!DOCTYPE html><html style="background:#0a0705"><body style="background:#0a0705;margin:0">
<div style="color:#dbaf71;font:48px sans-serif;padding:80px">Smoke scene A</div></body></html>
H
cat > "$PROJ/mockups/b.html" <<'H'
<!DOCTYPE html><html style="background:#0a0705"><body style="background:#0a0705;margin:0">
<div style="color:#dcd7cf;font:48px sans-serif;padding:80px">Smoke scene B</div></body></html>
H

# Diorama source-window clips: colourful testsrc2 → guaranteed non-blank windows.
ffmpeg -y -v error -f lavfi -i "testsrc2=s=1280x720:d=4" "$PROJ/footage/da.mp4"
ffmpeg -y -v error -f lavfi -i "testsrc2=s=1280x720:d=4,hue=h=140" "$PROJ/footage/db.mp4"

cat > "$PROJ/brand.yaml" <<'Y'
project: { name: "Smoke", url: "smoke.test", version_tag: "v0" }
palette: { bg: "#0a0705", fg: "#dcd7cf", accent: "#dbaf71", rule: "#29231f", end_card_bg: "#1e1714" }
logo: { wordmark_italic: "Smo", wordmark_roman: "ke" }
typography: { display: "Newsreader", body: "Inter", mono: "JetBrains Mono" }
voice: { provider: "edge-tts", voice_id: "en-US-AndrewNeural" }
music: { mode: "none" }
backdrop: { type: "color", color: "#0a0705" }
scenes:
  speedup: 1.0
  sequence:
    - { type: html_mockup, source: "mockups/a.html", duration: 4 }
    - { type: html_mockup, source: "mockups/b.html", duration: 4 }
    - type: diorama
      duration: 6
      canvas: { width: 2560, height: 1440, backdrop: "color=c=0x0a0705" }
      windows:
        - { id: a, source: "footage/da.mp4", x: 120, y: 300, w: 1000, chrome: true, title: "worker" }
        - { id: b, source: "footage/db.mp4", x: 1440, y: 600, w: 1000 }
      camera:
        - { focus: a, zoom: 1.7, hold: 2.5 }
        - { focus: b, zoom: 1.7, hold: 2.5, transition: 1.0 }
      mascot:
        keyframes:
          - { at: 0, emotion: idle,  at_window: a, anchor: top }
          - { at: 3, emotion: point, at_window: b, anchor: beside }
    - endcards
voiceover:
  - { text: "Smoke test scene one.", pause_after: 0.4 }
  - { text: "Smoke test scene two.", pause_after: 0.4 }
  - { text: "Windows on a canvas, one camera.", pause_after: 0.4 }
end_cards: { tagline: "Smoke.", spec_line: "a - b - c", url_pill: "smoke.test" }
mascot: { character: octopus, enabled: true, shade: true }
Y

cd "$PROJ"

echo "== plan smoke =="
if ! bash scripts/build.sh --plan > "$TMP/plan.log" 2>&1; then
  cat "$TMP/plan.log"; fail "--plan exited non-zero"
fi
grep -q "html_mockup" "$TMP/plan.log" || { cat "$TMP/plan.log"; fail "--plan did not resolve scenes"; }
echo "   plan OK"

rc=0; bash scripts/build.sh --preview > "$TMP/preview-refused.log" 2>&1 || rc=$?
{ [ "$rc" = "1" ] && grep -qx -- "--preview needs say: lines under scenes.sequence" "$TMP/preview-refused.log"; } \
  || { cat "$TMP/preview-refused.log"; fail "--preview on a film without say: lines exited $rc, expected the refusal"; }
echo "   preview refusal OK"

# Director film: every scene carries its own say: line, so --plan fits the scene
# lengths to the estimated voice and must predict a length.
DIRECTOR="$TMP/director"; mkdir -p "$DIRECTOR/footage"
cp -r "$PROJ"/{scripts,templates,mockups,package.json} "$DIRECTOR/"
# A 6 s recording the build fits to its line on a build-local copy, never in place.
ffmpeg -y -v error -f lavfi -i "testsrc=s=1280x720:d=6" -pix_fmt yuv420p "$DIRECTOR/footage/flow.mp4"
cat > "$DIRECTOR/brand.yaml" <<'Y'
project: { name: "Smoke", url: "smoke.test", version_tag: "v0" }
palette: { bg: "#0a0705", fg: "#dcd7cf", accent: "#dbaf71", rule: "#29231f", end_card_bg: "#1e1714" }
logo: { wordmark_italic: "Smo", wordmark_roman: "ke" }
typography: { display: "Newsreader", body: "Inter", mono: "JetBrains Mono" }
voice: { provider: "edge-tts", voice_id: "en-US-AndrewNeural", leading_silence: 0.5 }
music: { mode: "none" }
backdrop: { type: "color", color: "#0a0705" }
scenes:
  sequence:
    - { type: html_mockup, source: "mockups/a.html", say: "Smoke test scene one, with a spoken line." }
    - { type: screen_recording, source: "footage/flow.mp4", say: "A recorded flow, fitted to its line." }
    - { type: html_mockup, source: "mockups/b.html", duration: 2.5 }
    - { type: html_mockup, source: "mockups/a.html", say: ["A second scene speaks twice.", "This is its last line."] }
    - { type: html_mockup, card: metric, say: "A card from fields, in the brand colours.",
        fields: { before: { value: "2", caption: "steps" }, after: { value: "1", caption: "step" } } }
end_cards: { tagline: "Smoke.", spec_line: "a - b - c", url_pill: "smoke.test" }
Y
if ! (cd "$DIRECTOR" && bash scripts/build.sh --plan) > "$TMP/plan-director.log" 2>&1; then
  cat "$TMP/plan-director.log"; fail "director --plan exited non-zero"
fi
grep -q "fit: estimated" "$TMP/plan-director.log" || { cat "$TMP/plan-director.log"; fail "director --plan did not fit the scenes"; }
grep -q "Predicted video length: *~" "$TMP/plan-director.log" || { cat "$TMP/plan-director.log"; fail "director --plan predicted no length"; }
grep -q "steps" "$DIRECTOR/.build/card-5.html" 2>/dev/null || fail "director --plan did not render the card scene to .build/card-5.html"
echo "   director plan OK (card scene rendered)"

rc=0; (cd "$DIRECTOR" && bash scripts/build.sh) > "$TMP/gate-director.log" 2>&1 || rc=$?
{ [ "$rc" = "3" ] && grep -qx "No storyboard for this script. Run: bash scripts/build.sh --preview, show videos/storyboard.html to the user, and build after their OK." "$TMP/gate-director.log"; } \
  || { cat "$TMP/gate-director.log"; fail "director build without a storyboard exited $rc, expected the gate (3)"; }
echo "   storyboard gate OK"

NM="${DEMO_SMOKE_NODE_MODULES:-}"
[ -z "$NM" ] && [ -d "$SKILL/node_modules/playwright" ] && NM="$SKILL/node_modules"
if ! have node || ! "$PY" -c "import edge_tts" 2>/dev/null || [ -z "$NM" ] || [ ! -d "$NM/playwright" ]; then
  echo "== full build smoke: SKIP =="
  echo "   (needs node + edge-tts + a Playwright node_modules; set DEMO_SMOKE_NODE_MODULES=/path)"
  echo "SMOKE PASS (plan only)"; exit 0
fi

echo "== full build smoke =="
ln -s "$NM" node_modules 2>/dev/null || cp -r "$NM" node_modules
if ! bash scripts/build.sh > "$TMP/build.log" 2>&1; then
  tail -30 "$TMP/build.log"; fail "full build exited non-zero"
fi
OUT="videos/final-with-captions.mp4"
[ -f "$OUT" ] || { tail -30 "$TMP/build.log"; fail "no $OUT produced"; }
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT" 2>/dev/null)
"$PY" -c "import sys; sys.exit(0 if float('${DUR:-0}') > 2 else 1)" || fail "video too short ($DUR s)"
# non-blank render: sample frames across the timeline (fractions of DUR) and
# require at least one with real colour variety. Multi-sample so a long dark
# end-card scene can't blank the single midpoint sample (catches white-flash /
# blank renders without flaking on scene composition).
SAMPLES=$("$PY" -c "d=float('${DUR:-0}');print(' '.join(f'{d*f:.2f}' for f in (0.1,0.25,0.4,0.55,0.7)))")
nonblank "$OUT" $SAMPLES || fail "render looks blank (no colourful frame across the video)"
echo "   full build OK ($OUT, ${DUR}s)"

# The delivered film is a separate encode (record-frame.mjs): it must keep H.264,
# the AAC narration and the full length of the captioned film, and not be blank.
FRAMED="videos/final-framed.mp4"
[ -f "$FRAMED" ] || fail "no $FRAMED produced"
[ "$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of csv=p=0 "$FRAMED")" = "h264" ] || fail "$FRAMED video is not H.264"
[ "$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name -of csv=p=0 "$FRAMED")" = "aac" ] || fail "$FRAMED has no AAC narration track"
FDUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$FRAMED" 2>/dev/null)
"$PY" -c "import sys; sys.exit(0 if abs(float('${FDUR:-0}') - float('${DUR:-0}')) < 0.3 else 1)" || fail "$FRAMED is ${FDUR}s, captioned film is ${DUR}s"
nonblank "$FRAMED" $SAMPLES || fail "$FRAMED looks blank"
echo "   framed film OK ($FRAMED, ${FDUR}s, $(( $(wc -c < "$FRAMED") / 1024 )) KB)"

# Diorama tier: the diorama scene clip must be a non-blank 1920x1080 canvas+camera
# render with the mascot composited on it (the one path the mascot:null isolation
# tests can't reach). Locate it from the plan — sequence dict-items get c<N> ids.
DIO=".build/$("$PY" -c "import json;print(next(s['mp4'] for s in json.load(open('.build/scene-plan.json'))['scenes'] if s['type']=='diorama'))" 2>/dev/null)"
[ -f "$DIO" ] || { tail -30 "$TMP/build.log"; fail "no diorama clip built ($DIO)"; }
DW=$(ffprobe -v error -select_streams v:0 -show_entries stream=width -of csv=p=0 "$DIO")
DH=$(ffprobe -v error -select_streams v:0 -show_entries stream=height -of csv=p=0 "$DIO")
{ [ "$DW" = "1920" ] && [ "$DH" = "1080" ]; } || fail "diorama clip not 1920x1080 (${DW}x${DH})"
nonblank "$DIO" 1 3 5 || fail "diorama clip looks blank (canvas/camera/mascot composite produced no colour)"
# The diorama must normalize window clips on workdir COPIES, never the user's
# source footage in place. The smoke's source windows were generated at 4s and
# the scene is 6s — if make-diorama pad-normalized them in place they'd now be 6s.
for f in footage/da.mp4 footage/db.mp4; do
  fdur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f" 2>/dev/null)
  "$PY" -c "import sys;sys.exit(0 if abs(float('${fdur:-0}')-4.0)<0.3 else 1)" \
    || fail "diorama mutated source footage in place ($f is ${fdur}s, expected ~4s)"
done
echo "   diorama OK ($DIO, ${DW}x${DH}); source footage intact"

# Director tier: every scene fitted to its line, built twice (the second run
# re-fits cached clips). The binding gate must pass, the user's recording must
# stay untouched, and the voice must start at voice.leading_silence.
cd "$DIRECTOR"
ln -s "$NM" node_modules 2>/dev/null || cp -r "$NM" node_modules
sha() { "$PY" -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$1"; }
FLOW_SHA=$(sha footage/flow.mp4)
if ! bash scripts/build.sh --preview > "$TMP/preview-first.log" 2>&1; then
  tail -30 "$TMP/preview-first.log"; fail "director --preview before the build exited non-zero"
fi
for run in 1 2; do
  if ! bash scripts/build.sh > "$TMP/build-director-$run.log" 2>&1; then
    tail -30 "$TMP/build-director-$run.log"; fail "director build $run exited non-zero"
  fi
  grep -q "scene alignment OK" "$TMP/build-director-$run.log" || { tail -30 "$TMP/build-director-$run.log"; fail "director build $run: no scene alignment OK"; }
done
[ "$(sha footage/flow.mp4)" = "$FLOW_SHA" ] || fail "director build wrote to the source recording"
FIRST=$(ffmpeg -hide_banner -i videos/final-framed.mp4 -af silencedetect=noise=-40dB:d=0.1 -f null - 2>&1 \
  | sed -n 's/.*silence_end: *\([0-9.]*\).*/\1/p' | head -1)
"$PY" -c "import sys; sys.exit(0 if 0.45 <= float('${FIRST:-0}') <= 0.85 else 1)" \
  || fail "director film's first sound at ${FIRST:-none} s, expected 0.45-0.85 s (voice.leading_silence 0.5)"
echo "   director build OK (built twice, source intact, first sound ${FIRST} s)"

rm mockups/b.html
# A blender scene without a world: the preview works and flags it, the full build stops.
mkdir -p shots
cat > shots/cube.py <<'SHOT'
import os, sys
import bpy
argv = sys.argv[sys.argv.index("--") + 1:]
out, opts = argv[0], dict(zip(argv[1::2], argv[2::2]))
end = int(opts.get("--frames", 6))
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = int(opts["--pct"])
sc.render.image_settings.file_format = "PNG"
sc.frame_start, sc.frame_end = 1, end
for f in (int(x) for x in opts["--still"].split(",")):
    sc.frame_set(f)
    sc.render.filepath = os.path.join(out, "s%04d.png" % f)
    bpy.ops.render.render(write_still=True)
SHOT
"$PY" - <<'PY'
import yaml
brand = yaml.safe_load(open("brand.yaml", encoding="utf-8"))
brand["scenes"]["sequence"].append({"type": "blender", "script": "shots/cube.py", "duration": 3, "samples": 1})
yaml.safe_dump(brand, open("brand.yaml", "w", encoding="utf-8"), sort_keys=False)
PY
if ! bash scripts/build.sh --preview > "$TMP/preview.log" 2>&1; then
  tail -30 "$TMP/preview.log"; fail "director --preview exited non-zero with a mockup file missing"
fi
grep -q "missing: mockups/b.html" "$TMP/preview.log" || { cat "$TMP/preview.log"; fail "--preview did not flag the missing mockup"; }
grep -q 'data:audio/mpeg;base64,' videos/storyboard.html 2>/dev/null || fail "no videos/storyboard.html with the narration"
scene_id() { "$PY" -c "import json,sys;print(next(s['id'] for s in json.load(open('.build/scene-plan.json'))['scenes'] if s['type']==sys.argv[1] and sys.argv[2] in s.get('html_source', s.get('script', ''))))" "$1" "$2"; }
CARD=$(scene_id html_mockup card-)
grep -q "card: metric" videos/storyboard.html || fail "storyboard does not name the card scene"
grep -q "missing: card-" "$TMP/preview.log" && { cat "$TMP/preview.log"; fail "--preview flagged the card scene missing"; }
[ -s ".build/.preview/$CARD.jpg" ] || { cat "$TMP/preview.log"; fail "--preview made no still for the card scene $CARD"; }
SHOT_ID=$(scene_id blender cube.py)
if "$PY" scripts/render-blender.py --find >/dev/null; then
  [ -s ".build/.preview/$SHOT_ID.jpg" ] || { cat "$TMP/preview.log"; fail "--preview made no still for the blender scene $SHOT_ID"; }
else
  grep -q "preview: no still for $SHOT_ID (needs Blender)" "$TMP/preview.log" || { cat "$TMP/preview.log"; fail "--preview did not say why the blender scene has no still"; }
fi
grep -q "film: world: in brand.yaml is missing place" "$TMP/preview.log" || { cat "$TMP/preview.log"; fail "--preview did not flag the missing world"; }
rc=0; bash scripts/build.sh > "$TMP/world.log" 2>&1 || rc=$?
{ [ "$rc" = "1" ] && grep -q "^world: in brand.yaml is missing place" "$TMP/world.log"; } \
  || { tail -30 "$TMP/world.log"; fail "a 3D film without a world exited $rc, expected the stop (1)"; }
echo "   director preview OK (videos/storyboard.html, missing mockup and world flagged, card and blender stills)"

# Blender tier: a fresh scaffold laid out exactly as SKILL.md's init step, the
# example shots copied into shots/, one blender scene per shot (after a mockup) fitted to its line.
if ! "$PY" "$ASSETS/scripts/render-blender.py" --find >/dev/null; then
  echo "== blender smoke: SKIP (Blender not installed) =="
  echo "SMOKE PASS"; exit 0
fi
echo "== blender smoke =="
D="$TMP/blender-film"; A="$ASSETS"
mkdir -p "$D"/{scripts,templates,mascots,music,mockups}
find "$A/scripts" -maxdepth 1 -type f -exec cp {} "$D/scripts/" \; ; cp -r "$A"/templates/* "$D/templates/"
cp "$A"/mascots/*.json "$D/mascots/"; cp -r "$A"/music/* "$D/music/"
cp -r "$A/blender" "$D/"
cp "$A/brand.example.yaml" "$D/brand.yaml"; cp "$A/mockup.example.html" "$D/mockups/example.html"
cp "$A/package.example.json" "$D/package.json"
mkdir -p "$D/shots"; cp "$A"/blender/examples/*.py "$D/shots/"
cat > "$D/brand.yaml" <<'Y'
project: { name: "Smoke", url: "smoke.test", version_tag: "v0" }
palette: { bg: "#0a0705", fg: "#dcd7cf", accent: "#dbaf71", rule: "#29231f", end_card_bg: "#1e1714" }
logo: { wordmark_italic: "Smo", wordmark_roman: "ke" }
typography: { display: "Newsreader", body: "Inter", mono: "JetBrains Mono" }
voice: { provider: "edge-tts", voice_id: "en-US-AndrewNeural" }
music: { mode: "none" }
backdrop: { type: "color", color: "#0a0705" }
scenes:
  sequence:
    - { type: html_mockup, source: "mockups/example.html", say: "A plain page opens the film." }
SHOTS
end_cards: { tagline: "Smoke.", spec_line: "a - b - c", url_pill: "smoke.test" }
world: { place: "a test bench", hero: "a cube", props: ["a ramp"], palette: "grey", why: "it is a test", reuse: "the test builds the shipped examples" }
Y
"$PY" - "$D" <<'PY'
import pathlib, sys
film = pathlib.Path(sys.argv[1])
shots = [p.name for p in sorted((film / "shots").glob("*.py")) if "sys.argv" in (t := p.read_text(encoding="utf-8")) or "parse_args" in t]
rows = "\n".join(f'    - {{ type: blender, script: "shots/{s}", samples: 4, pct: 10, say: "One example shot follows the plain page." }}' for s in shots)
assert shots, "no shot among the kit examples"
brand = film / "brand.yaml"
brand.write_text(brand.read_text(encoding="utf-8").replace("SHOTS", rows), encoding="utf-8")
PY
cd "$D"
ln -s "$NM" node_modules 2>/dev/null || cp -r "$NM" node_modules
if ! bash scripts/build.sh --preview > "$TMP/preview-blender.log" 2>&1; then
  tail -30 "$TMP/preview-blender.log"; fail "blender --preview exited non-zero"
fi
[ -f videos/storyboard.html ] || fail "blender --preview wrote no videos/storyboard.html"
if ! bash scripts/build.sh > "$TMP/build-blender.log" 2>&1; then
  tail -30 "$TMP/build-blender.log"; fail "blender build exited non-zero"
fi
"$PY" -c "import json;[print(s['mp4'], s['fit_duration']) for s in json.load(open('.build/scene-plan.json'))['scenes'] if s['type']=='blender']" | tr -d '\r' > "$TMP/blender-clips"
while read -r BCLIP BFIT <&3; do
  [ -f ".build/$BCLIP" ] || { tail -30 "$TMP/build-blender.log"; fail "no blender clip built (.build/$BCLIP)"; }
  BDUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 ".build/$BCLIP" 2>/dev/null)
  "$PY" -c "import sys; sys.exit(0 if abs(float('${BDUR:-0}') - float('${BFIT:-0}')) <= 0.05 else 1)" \
    || fail "blender clip $BCLIP is ${BDUR}s, its fit_duration is ${BFIT}s"
  nonblank ".build/$BCLIP" 0.5 || fail "blender clip $BCLIP looks blank"
  echo "   blender OK (.build/$BCLIP, ${BDUR}s, fit ${BFIT}s)"
done 3< "$TMP/blender-clips"
grep -q "a test bench" "$DEMO_SCENERY_HISTORY" || fail "the finished film is not in the scenery history"
echo "SMOKE PASS"
