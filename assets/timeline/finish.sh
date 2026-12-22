#!/usr/bin/env bash
# Joins the rendered frames with the voice and the music of the last build.
#   bash timeline/finish.sh <frames dir> [out.mp4]      (from the demo-video folder)
# Needs .build/ from `build.sh --preview` (vo.mp3, vo-words.json, config.json).
set -euo pipefail
FRAMES="$(cd "${1:?usage: finish.sh <frames dir> [out.mp4]}" && pwd)"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${2:-$ROOT/videos/final-timeline.mp4}"
case "$OUT" in /*|[A-Za-z]:*) ;; *) OUT="$PWD/$OUT" ;; esac
B="$ROOT/.build"
[ -f "$B/vo-words.json" ] || { echo "Missing $B/vo-words.json: run bash scripts/build.sh --preview first"; exit 1; }
[ -f "$FRAMES/00000.jpg" ] || { echo "No frames in $FRAMES: run node timeline/render.mjs film <dir> first"; exit 1; }
if [ "$B/vo-words.json" -nt "$FRAMES/00000.jpg" ]; then echo "The voice is newer than the frames: render the film again"; exit 1; fi
mkdir -p "$B/videos" "$(dirname "$OUT")"
cp "$ROOT"/scripts/*.{py,sh} "$B/"
[ -d "$ROOT/music" ] && cp -r "$ROOT/music" "$B/"
cd "$B"
ffmpeg -y -hide_banner -loglevel error -framerate 30 -start_number 0 -i "$FRAMES/%05d.jpg" \
  -c:v libx264 -preset slow -crf 26 -tune stillimage -pix_fmt yuv420p -movflags +faststart videos/final-rough.mp4
bash make-music.sh
DEMO_TIMELINE=1 bash mix-final.sh
ffmpeg -y -hide_banner -loglevel error -i videos/final-with-audio.mp4 -c:v copy -c:a aac -b:a 128k -movflags +faststart "$OUT"
echo "Done -> $OUT"
