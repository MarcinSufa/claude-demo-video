#!/usr/bin/env bash
# Joins the rendered frames with the voice and the music of the last build.
#   bash timeline/finish.sh <frames dir> [out.mp4]      (from the demo-video folder)
# Needs brand.yaml as the storyboard showed it, and .build/ from `build.sh --preview`.
# Paid music (music.mode: elevenlabs) stops with an approval code before the encode;
# after the user's yes: DEMO_APPROVE_SPEND=<code> bash timeline/finish.sh <frames dir>
set -euo pipefail
if [ -z "${PY:-}" ]; then
  for PY in "${PYTHON:-}" python3 python ""; do [ -n "$PY" ] && "$PY" -c "" 2>/dev/null && break; done
fi
[ -n "$PY" ] || { echo "Missing: python3 (or set PYTHON=/path/to/python)"; exit 1; }
export PY
FRAMES="$(cd "${1:?usage: finish.sh <frames dir> [out.mp4]}" && pwd)"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${2:-$ROOT/videos/final-timeline.mp4}"
case "$OUT" in /*|[A-Za-z]:*) ;; *) OUT="$PWD/$OUT" ;; esac
B="$ROOT/.build"
[ -f "$B/vo-words.json" ] || { echo "Missing $B/vo-words.json: run bash scripts/build.sh --preview first"; exit 1; }
[ -f "$FRAMES/00000.jpg" ] || { echo "No frames in $FRAMES: run node timeline/render.mjs film <dir> first"; exit 1; }
for f in delivery.py scenery.py scenery_known.json; do
  [ -f "$ROOT/scripts/$f" ] || { echo "scripts/ is older than timeline/ (no $f): update scripts/ too, copy all of assets/scripts from the skill"; exit 1; }
done
mkdir -p "$B/videos" "$(dirname "$OUT")"
cp "$ROOT"/scripts/*.{py,sh,json} "$B/"
[ -d "$ROOT/music" ] && cp -r "$ROOT/music" "$B/"
cd "$B"
trap 'rm -rf "$B/.current"' EXIT
(cd "$ROOT" && "$PY" scripts/apply-brand.py --out .build/.current >/dev/null)
"$PY" - "$FRAMES/voice.sha256" <<'EOF_PY'
import hashlib, json, os, sys
import say_plan
raw = open("vo-words.json", "rb").read()
mark = open(sys.argv[1]).read().strip() if os.path.exists(sys.argv[1]) else ""
if mark != hashlib.sha256(raw).hexdigest():
    sys.exit("The frames were not rendered to this voice: render the film again")
cfg = json.load(open(".current/config.json", encoding="utf-8"))
preview = json.load(open("preview.json", encoding="utf-8")) if os.path.exists("preview.json") else {}
if say_plan.preview_sha(cfg) != preview.get("sha"):
    sys.exit("The storyboard did not show the script, voice or world that brand.yaml has now: "
             "run bash scripts/build.sh --preview, show videos/storyboard.html to the user, and finish after their OK "
             "(render the film again first if its picture has to change)")
if say_plan.timing_sha(cfg.get("voiceover", []), cfg.get("voice", {})) != json.loads(raw).get("timing_sha"):
    sys.exit("The script or the voice settings changed after the voice was made: "
             "run bash scripts/build.sh --preview, then render the film again")
EOF_PY
cp .current/config.json config.json
VIDEO_ARGS=$("$PY" delivery.py args video)
export DEMO_ROOT="$ROOT"
FRAME_COUNT=$(find "$FRAMES" -name '*.jpg' | wc -l)
DEMO_FILM_SECONDS=$(awk "BEGIN{print $FRAME_COUNT/30}"); export DEMO_FILM_SECONDS
"$PY" scenery.py check-reuse
"$PY" spend-gate.py check
ffmpeg -y -hide_banner -loglevel error -framerate 30 -start_number 0 -i "$FRAMES/%05d.jpg" \
  $VIDEO_ARGS -movflags +faststart videos/final-rough.mp4
bash make-music.sh
DEMO_TIMELINE=1 bash mix-final.sh
ffmpeg -y -hide_banner -loglevel error -i videos/final-with-audio.mp4 -c copy -movflags +faststart "$OUT"
"$PY" scenery.py record
"$PY" delivery.py size "$OUT"
echo "Done -> $OUT"
