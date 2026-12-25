#!/usr/bin/env bash
# /demo-video build orchestrator.
# Everything runs inside a flat .build/ working dir (rendered templates + copied
# scripts), exactly mirroring the proven reference layout. Final video copied to videos/.
#
# Usage (run from project root, where brand.yaml lives):
#   bash scripts/build.sh                 # full build
#   bash scripts/build.sh --plan          # P3-1 dry run: scene/VO length estimate, no render
#   bash scripts/build.sh --preview       # director film: storyboard page with the real voice, no render
#                                         # (a director film's full build needs a storyboard of the same script)
#   bash scripts/build.sh --no-cache      # P0-2: ignore cached scene clips, recapture all
#   bash scripts/build.sh --only c2       # P0-2: force-recapture scene c2, reuse the rest
set -euo pipefail

# P3-2: keep non-Latin VO logs (Polish etc.) readable regardless of the OS console codepage.
export PYTHONIOENCODING=utf-8
export PYTHONUTF8=1

ROOT="$(pwd)"
SKILL_SCRIPTS="$(cd "$(dirname "$0")" && pwd)"   # .../scripts
SKILL_ASSETS="$(dirname "$SKILL_SCRIPTS")"        # .../assets  (mascots live at $SKILL_ASSETS/mascots)
BUILD=".build"

# ─── Progress bar + elapsed/ETA ─────────────────────────────────────────
BUILD_START=$(date +%s)
step() {                       # step <percent> <label...>
  local pct=$1; shift
  local label="$*"
  local width=22
  local filled=$((pct * width / 100))
  local i bar=""
  for ((i = 0; i < width; i++)); do [ "$i" -lt "$filled" ] && bar+="█" || bar+="░"; done
  local el=$(( $(date +%s) - BUILD_START ))
  printf "\n[%s] %3d%%  %-28s %dm%02ds\n" "$bar" "$pct" "$label" $((el / 60)) $((el % 60))
}

# Edge TTS is the only voice provider with a Python package to check; ElevenLabs
# is plain HTTP, and its key is checked by make-vo.py only when a line is uncached.
require_voice() {
  [ "$VOICE_PROVIDER" = "edge-tts" ] || return 0
  "$PY" -c "import edge_tts" 2>/dev/null || { echo "Missing: pip install --user edge-tts"; exit 1; }
}

link_node_modules() {
  [ -e node_modules ] || ln -s "$ROOT/node_modules" node_modules 2>/dev/null || cp -r "$ROOT/node_modules" node_modules
}

# Local server for Playwright HTML scenes (serves .build/). The system picks a free
# port: on a fixed one, a second build would record the first build's pages.
start_server() {
  local port="" i
  : > .server.log
  "$PY" -u -m http.server 0 --bind 127.0.0.1 >.server.log 2>/dev/null &
  SERVER_PID=$!
  trap "kill $SERVER_PID 2>/dev/null || true" EXIT
  for ((i = 0; i < 100; i++)); do
    port=$(sed -n 's/.* port \([0-9][0-9]*\).*/\1/p' .server.log)
    [ -n "$port" ] && break
    sleep 0.1
  done
  [ -n "$port" ] || { echo "The local page server did not start"; exit 1; }
  export DEMO_BASE_URL="http://127.0.0.1:$port/"
}

middle_frame() {               # middle_frame <clip> <out.jpg>
  local dur
  dur=$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$1" 2>/dev/null) || return 1
  ffmpeg -y -v error -ss "$(awk -v d="$dur" 'BEGIN { print d / 2 }')" -i "$1" -frames:v 1 \
    -vf scale=640:-2 "$2" </dev/null 2>/dev/null && [ -s "$2" ]
}

[ -f brand.yaml ] || { echo "Missing brand.yaml, run /demo-video init or copy assets/brand.example.yaml"; exit 1; }

# Stale-artifact guard: a project root can accumulate an OLD vo-words.json
# from a previous skill version or a hand-run script. Nothing in the build
# reads $ROOT/vo-words.json (everything runs inside .build/, which
# regenerates its own copy every build) -- but a human (or a hand-run
# diagnostic script) reading the root file gets silently wrong data. Warn,
# never delete.
if [ -f "$ROOT/vo-words.json" ]; then
  echo "WARNING: stale root artifact found ($ROOT/vo-words.json). The live"
  echo "         copy this build reads/writes lives in .build/ -- this root"
  echo "         file is not used by the build, but hand-run diagnostics"
  echo "         that read it from the project root will get stale data."
fi
# vo.mp3 at the project root is a documented user deliverable (SKILL.md,
# "standalone voice track if they want to re-edit in another tool"), and the
# build never writes one to the root (only videos/ and captions.srt get
# copied out) -- so a root vo.mp3 is never stale. It used to share the
# WARNING above, which meant anyone who kept it got a permanent false-positive
# "stale" warning on every build. Note its presence without
# calling it stale, so it stays visibly distinct from the real diagnostic
# hazard (vo-words.json) above.
if [ -f "$ROOT/vo.mp3" ]; then
  echo "  note: $ROOT/vo.mp3 found -- this is the documented voice-track"
  echo "        deliverable (SKILL.md), not read by the build, and not stale."
fi

# ─── Flags ──────────────────────────────────────────────────────────────
PLAN_ONLY=0; PREVIEW=0; NO_CACHE=0; ONLY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --plan)            PLAN_ONLY=1 ;;
    --preview)         PREVIEW=1 ;;
    --no-cache|--force) NO_CACHE=1 ;;
    --only)            shift; ONLY="${1:-}" ;;
    --only=*)          ONLY="${1#--only=}" ;;
    --approve-spend)   shift; export DEMO_APPROVE_SPEND="${1:-}" ;;
    --approve-spend=*) export DEMO_APPROVE_SPEND="${1#--approve-spend=}" ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
  shift
done

# ─── 0. Base prerequisites (needed just to compile + resolve the plan) ──
step 4 "Verifying prerequisites"
for cmd in ffmpeg ffprobe; do command -v $cmd >/dev/null || { echo "Missing: $cmd"; exit 1; }; done
# Resolve the Python interpreter ONCE and export it as $PY for every sub-script:
# $PYTHON wins, else the first of python3 / python that actually runs. Stock Linux
# ships only python3; on Windows a python3 Store alias can exist without working.
if [ -z "${PY:-}" ]; then
  for PY in "${PYTHON:-}" python3 python ""; do [ -n "$PY" ] && "$PY" -c "" 2>/dev/null && break; done
fi
[ -n "$PY" ] || { echo "Missing: python3 (or set PYTHON=/path/to/python)"; exit 1; }
export PY
"$PY" -c "import yaml" 2>/dev/null || { echo "Missing: pyyaml ($PY -m pip install pyyaml, inside a venv on PEP 668 distros)"; exit 1; }

# Vendored-script drift guard (after the python prereq so a missing interpreter
# reports "Missing: python3", not a misleading drift warning). A project keeps a
# COPY of these scripts; a partial re-sync silently mixes old + new and fails in
# confusing ways. Warn by default; DEMO_STRICT_SCRIPTS=1 makes drift a hard error.
if [ -f "$SKILL_SCRIPTS/scripts_fingerprint.py" ]; then
  if ! "$PY" "$SKILL_SCRIPTS/scripts_fingerprint.py" --check "$SKILL_SCRIPTS"; then
    if [ "${DEMO_STRICT_SCRIPTS:-0}" = "1" ]; then
      echo "ERROR: demo-video scripts are out of sync (DEMO_STRICT_SCRIPTS=1). Re-copy assets/scripts/*."; exit 1
    fi
    echo "WARNING: demo-video scripts are out of sync (see above). The build may"
    echo "         misbehave; re-copy assets/scripts/* from the skill to fix."
  fi
fi

# ─── 1. Compile brand → .build/ + copy runtime scripts ──────────────────
step 10 "Compiling brand.yaml"
"$PY" "$SKILL_SCRIPTS/apply-brand.py" --brand brand.yaml --templates templates --out "$BUILD"
cp "$SKILL_SCRIPTS"/{make-vo.py,make-captions.py,make-music.sh,plan-scenes.py,build-scenes.sh,assemble.sh,mix-final.sh,burn-captions.sh,record-frame.mjs,record-graph.mjs,record-endcards.mjs,record-browser.mjs,cut-clip.py,make-before-after.py,make-auth.mjs,timing_util.py,say_plan.py,fit-scenes.py,check-timing.py,dry-run-plan.py,normalize-clip.py,scene_cache.py,prereqs.py,autofit.py,mascot_data.py,render-mascot.py,resolve-mascot-timeline.py,overlay-mascot.py,mascot_brand.py,shade_sprite.py,import-spritesheet.py,gen-pixellab.py,diorama_layout.py,make-diorama.py,diorama_plan.py,fetch-music.py,glow_check.mjs,paint_guard.mjs,chromium_launch.mjs,verify-final.py,make-storyboard.py,shot-still.mjs,render-blender.py,elevenlabs_api.py,vo_audio.py,spend-gate.py,music_plan.py,make-music-elevenlabs.py,scenery.py,scenery_known.json,delivery.py,delivery.mjs} "$BUILD/"
mkdir -p "$BUILD/videos"

cd "$BUILD"
export DEMO_CONFIG=config.json
# Library music: the CC0 manifest lives with the skill assets, not the vendored scripts.
export DEMO_MUSIC_MANIFEST="$SKILL_ASSETS/music/manifest.yaml"
export DEMO_BLENDER_KIT="$SKILL_ASSETS/blender"
# The pipeline runs from .build; export the project root so plan-scenes can
# resolve user-relative scene source clips (e.g. before_after footage/*.mp4)
# against it: same as the backdrop handling above.
export DEMO_ROOT="$ROOT"
# Mascot overlay phase needs the global speedup to time its timeline correctly.
export DEMO_SPEEDUP=$("$PY" -c "import json;print(json.load(open('config.json')).get('scenes',{}).get('speedup',1.0))")
VOICE_PROVIDER=$("$PY" -c "import json;print(json.load(open('config.json')).get('voice',{}).get('provider','edge-tts'))")
VO_LABEL="Edge TTS"; [ "$VOICE_PROVIDER" = "elevenlabs" ] && VO_LABEL="ElevenLabs"

# Resolve the scene plan early (cheap): drives both --plan and the arc-aware gate.
"$PY" plan-scenes.py

# A director film builds only the script its storyboard was made from, checked
# before the spend gate so a stale script is never offered for approval.
[ "$PLAN_ONLY" = "1" ] || [ "$PREVIEW" = "1" ] || { "$PY" make-storyboard.py --check && "$PY" scenery.py check; } || exit $?

# ─── ElevenLabs spend gate: cost estimate/refusal, no network I/O ──────
# --plan shows what WOULD be billed (estimate); a real build refuses any
# uncached billed call before any render/network I/O (check) unless the
# operator has approved the exact code shown, via --approve-spend/DEMO_APPROVE_SPEND.
if [ "$PLAN_ONLY" = "1" ]; then
  "$PY" spend-gate.py estimate
elif [ "$PREVIEW" = "1" ]; then
  "$PY" spend-gate.py check --voice-only
else
  "$PY" spend-gate.py check
fi

# ─── --plan: dry run (estimate VO + video length), then exit ────────────
if [ "$PLAN_ONLY" = "1" ]; then
  rc=0; "$PY" dry-run-plan.py || rc=$?
  exit $rc
fi

# html_mockup scenes: the http server serves THIS dir (.build), so user mockups
# must be copied in (record-browser opens $DEMO_BASE_URL<basename>).
if [ -d "$ROOT/mockups" ]; then
  cp "$ROOT"/mockups/*.html . 2>/dev/null || true
fi

# ─── --preview: storyboard with the real voice, then exit ───────────────
# Never records a scene: a still comes from a current cached clip, a screen
# recording's own file or a mockup screenshot, else the page shows a placeholder.
if [ "$PREVIEW" = "1" ]; then
  [ "$("$PY" -c "import json;print(bool(json.load(open('config.json')).get('director')))")" = "True" ] \
    || { echo "--preview needs say: lines under scenes.sequence"; exit 1; }
  require_voice
  step 30 "Voiceover ($VO_LABEL)";  "$PY" make-vo.py
  "$PY" fit-scenes.py
  step 60 "Stills"
  rm -rf .preview; mkdir -p .preview
  HAVE_BROWSER=0
  command -v node >/dev/null && [ -d "$ROOT/node_modules/playwright" ] && HAVE_BROWSER=1
  SERVER_UP=0
  # Empty fields are "-": read collapses runs of tabs.
  "$PY" - > .preview/rows.tsv <<'PY'
import json, os
root = os.environ["DEMO_ROOT"]
for s in json.load(open("scene-plan.json", encoding="utf-8"))["scenes"]:
    src, url, settle = "-", "-", "800"
    if s["type"] == "screen_recording":
        src = s["source"]
    elif s["type"] == "html_mockup":
        src = os.path.join(root, s["html_source"]).replace("\\", "/")
        # A card scene's page is rendered into .build, not the project.
        if not os.path.isfile(src) and os.path.isfile(s["html_source"]):
            src = s["html_source"]
        url, settle = s["scene_spec"]["url"], str(s["scene_spec"]["settle_ms"])
    elif s["type"] == "blender":
        src = s["script"]
        with open(f".scene-{s['id']}.json", "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in s.items() if k not in ("id", "type", "mp4")}, f)
    print("\t".join([s["id"], s["type"], s["mp4"], src, url, settle]))
PY
  while IFS=$'\t' read -r id type mp4 src url settle <&3; do
    still=".preview/$id.jpg"; reason=""
    if [ "$type" != "screen_recording" ] && [ -f "$mp4.capture.mp4" ] \
       && "$PY" scene_cache.py check scene-plan.json "$id" 2>/dev/null; then
      middle_frame "$mp4.capture.mp4" "$still" || reason="frame grab failed"
    elif [ "$type" = "screen_recording" ] || [ "$type" = "html_mockup" ]; then
      if [ ! -f "$src" ]; then
        reason="source file not found"
      elif [ "$type" = "screen_recording" ]; then
        middle_frame "$src" "$still" || reason="frame grab failed"
      elif [ "$HAVE_BROWSER" = "0" ]; then
        reason="needs node and Playwright"
      else
        if [ "$SERVER_UP" = "0" ]; then link_node_modules; start_server; SERVER_UP=1; fi
        node shot-still.mjs "$url" "$still" "$settle" </dev/null >/dev/null 2>&1 || reason="screenshot failed"
      fi
    elif [ "$type" = "blender" ]; then
      if [ ! -f "$src" ]; then
        reason="shot script not found"
      elif ! "$PY" render-blender.py --find >/dev/null; then
        reason="needs Blender"
      else
        "$PY" render-blender.py --still ".scene-$id.json" "$still" --pct 25 </dev/null >/dev/null 2>&1 || reason="render failed"
      fi
    else
      reason="no current clip; $type is not recorded in preview"
    fi
    rm -f ".scene-$id.json"
    if [ -n "$reason" ]; then rm -f "$still"; echo "preview: no still for $id ($reason)"; fi
  done 3< .preview/rows.tsv
  step 90 "Storyboard";             "$PY" make-storyboard.py; "$PY" scenery.py recent
  cd "$ROOT"; mkdir -p videos
  cp "$BUILD/videos/storyboard.html" videos/
  echo ""
  echo "Storyboard -> $ROOT/videos/storyboard.html"
  exit 0
fi

# Mascot: resolve the art SOURCE into sprite frames in ./mascot. Three sources,
# all converging on the same frames_dir contract the overlay reads:
#   grid (default): hand-authored pixel-grid mascot.json -> (optional shade) -> render
#   sheet: import an external sprite sheet + Aseprite-style frames JSON
#   pixellab: generate frames via the PixelLab API (paid; needs PIXELLAB_API_KEY)
MASCOT_ENABLED=$("$PY" -c "import json;m=json.load(open('config.json')).get('mascot',{});print(1 if m.get('enabled', bool(m)) else 0)")
if [ "$MASCOT_ENABLED" = "1" ]; then
  # Clean slate every run: a prior build's sprites must never linger and overlay
  # silently when this run's source is skipped/missing (would render the wrong
  #, or a "mascot-less", scene with stale grid frames). Each source repopulates.
  rm -rf mascot mascot.json
  MASCOT_SOURCE=$("$PY" -c "import json;print(json.load(open('config.json')).get('mascot',{}).get('source','grid'))")
  case "$MASCOT_SOURCE" in
    grid|sheet|pixellab) ;;
    *) echo "WARNING: unknown mascot.source '$MASCOT_SOURCE' - using grid"; MASCOT_SOURCE=grid ;;
  esac
  if [ "$MASCOT_SOURCE" = "sheet" ]; then
    SHEET=$("$PY" -c "import json;print(json.load(open('config.json')).get('mascot',{}).get('sheet',''))")
    TAGS=$("$PY" -c "import json;print(json.load(open('config.json')).get('mascot',{}).get('tags',''))")
    if [ -f "$ROOT/$SHEET" ] && [ -f "$ROOT/$TAGS" ]; then
      "$PY" import-spritesheet.py "$ROOT/$SHEET" "$ROOT/$TAGS" mascot \
        && echo "  mascot: imported sprite sheet ($SHEET)" \
        || { echo "WARNING: sprite-sheet import failed - building mascot-less"; rm -rf mascot; }
    else
      echo "WARNING: mascot.source=sheet but sheet/tags not found ($SHEET / $TAGS) - building mascot-less"
    fi
  elif [ "$MASCOT_SOURCE" = "pixellab" ]; then
    # Key resolution (env var or ~/.pixellab/credentials.json) is gen-pixellab's
    # job: it fails soft with a clear message if absent, caught here as mascot-less.
    PROMPT=$("$PY" -c "import json;print(json.load(open('config.json')).get('mascot',{}).get('prompt',''))")
    NF=$("$PY" -c "import json;print(json.load(open('config.json')).get('mascot',{}).get('n_frames',6))")
    if [ -n "$PROMPT" ]; then
      "$PY" gen-pixellab.py mascot --prompt "$PROMPT" --n-frames "$NF" \
        && echo "  mascot: generated via PixelLab" \
        || { echo "WARNING: pixellab generation failed (no key / API error) - building mascot-less"; rm -rf mascot; }
    else
      echo "WARNING: mascot.source=pixellab but no mascot.prompt - building mascot-less"
    fi
  else
    # grid (default): hand-authored pixel-grid mascot.json -> (optional shade) -> render
    if [ -f "$ROOT/mascot.json" ]; then
      cp "$ROOT/mascot.json" mascot.json
    else
      CHAR=$("$PY" -c "import json;print(json.load(open('config.json')).get('mascot',{}).get('character','octopus'))")
      if [ -f "$SKILL_ASSETS/mascots/$CHAR.json" ]; then
        cp "$SKILL_ASSETS/mascots/$CHAR.json" mascot.json
      else
        echo "WARNING: mascot character '$CHAR' not found and no mascot.json - building mascot-less"
      fi
    fi
    if [ -f mascot.json ]; then
      # Optional procedural shading (mascot.shade: true): rim light + shadow +
      # eye catch-lights on a flat character, no art rework. In-place, reproducible.
      MASCOT_SHADE=$("$PY" -c "import json;print(1 if json.load(open('config.json')).get('mascot',{}).get('shade') else 0)")
      if [ "$MASCOT_SHADE" = "1" ]; then
        "$PY" shade_sprite.py mascot.json mascot.shaded.json && mv -f mascot.shaded.json mascot.json \
          && echo "  mascot: procedural shading applied" \
          || echo "WARNING: mascot shading failed - using flat mascot"
      fi
      MASCOT_SCALE=$("$PY" -c "import json;s=json.load(open('config.json')).get('mascot',{}).get('scale');print(s if s else '')")
      "$PY" render-mascot.py mascot.json mascot ${MASCOT_SCALE:+--scale "$MASCOT_SCALE"} \
        || { echo "WARNING: mascot render failed - building mascot-less"; rm -rf mascot mascot.json; }
    fi
  fi
fi

# Rough ETA from the scene count (TTS + captures + assemble/encode dominate).
N_SCENES=$("$PY" -c "import json;print(len(json.load(open('scene-plan.json'))['scenes']))")
EST_LO=$(( (45 + N_SCENES * 18) / 60 )); EST_HI=$(( (75 + N_SCENES * 30) / 60 + 1 ))
echo "  Estimated build time: ~${EST_LO}-${EST_HI} min ($N_SCENES scenes). Live progress below."

# ─── 0b. Arc-aware prerequisite gate (full build) ───────────────────────
# Playwright is always needed (end-card / graph / terminal-on-desk composite use it).
command -v node >/dev/null || { echo "Missing: node"; exit 1; }
require_voice
[ -d "$ROOT/node_modules/playwright" ] || { echo "Missing: pnpm add playwright && pnpm exec playwright install chromium"; exit 1; }
# VHS/Docker is needed ONLY for terminal / multi-agent scenes.
if "$PY" prereqs.py needs-vhs scene-plan.json; then
  command -v vhs >/dev/null || command -v docker >/dev/null || {
    echo "Missing: VHS (winget install charmbracelet.vhs) or Docker, required for terminal/multi-agent scenes"; exit 1; }
fi
if "$PY" prereqs.py needs-blender scene-plan.json; then
  "$PY" render-blender.py --find >/dev/null || {
    echo "Missing: Blender (winget install BlenderFoundation.Blender, or set BLENDER=/path/to/blender)"; exit 1; }
  [ -f "$DEMO_BLENDER_KIT/dvkit.py" ] ||
    echo "Note: no blender kit folder, a shot that imports dvkit needs assets/blender from the skill in demo-video/blender"
fi

# ─── node_modules + backdrop into .build/ ───────────────────────────────
link_node_modules
BACKDROP_SRC="$("$PY" -c "import json;print(json.load(open('config.json'))['subs']['backdrop_source'])")"
if [[ "$BACKDROP_SRC" == http* ]]; then
  echo "  downloading backdrop..."
  curl -L -s -o videos/backdrop.jpg "$BACKDROP_SRC" || echo "  (backdrop download failed, frame uses bg color)"
elif [ -f "$ROOT/$BACKDROP_SRC" ]; then
  cp "$ROOT/$BACKDROP_SRC" videos/backdrop.jpg
elif [ -f "$BACKDROP_SRC" ]; then
  cp "$BACKDROP_SRC" videos/backdrop.jpg
fi

start_server

# ─── 2-8. Pipeline ──────────────────────────────────────────────────────
step 26 "Voiceover ($VO_LABEL)";    "$PY" make-vo.py
"$PY" fit-scenes.py
step 34 "Captions";                 "$PY" make-captions.py
# P2-1: log in once if an auth block is configured (authed scenes reuse the session)
if [ "$("$PY" -c "import json;print(bool(json.load(open('config.json')).get('auth',{}).get('login_url')))")" = "True" ]; then
  step 46 "Auth login (storageState)"; node make-auth.mjs
fi
step 52 "Recording scenes";         DEMO_NO_CACHE="$NO_CACHE" DEMO_ONLY="$ONLY" bash build-scenes.sh
# P0-1 (opt-in): fit playback speed to the voiceover length
if [ "$("$PY" -c "import json;print(json.load(open('config.json')).get('scenes',{}).get('autofit',False))")" = "True" ]; then
  step 76 "Auto-fit speed to voiceover"; "$PY" autofit.py
fi
step 80 "Assembling crossfade";     bash assemble.sh
# Always regenerate, after assemble so the bed is fitted to the real video length.
step 84 "Music bed";                bash make-music.sh
step 90 "Mixing audio + captions";  bash mix-final.sh; bash burn-captions.sh
step 94 "Verifying final";          "$PY" verify-final.py videos/final-with-captions.mp4 --rough videos/final-rough.mp4 \
  --threshold "$("$PY" -c "import json;print(json.load(open('config.json')).get('verify',{}).get('white_threshold',120))")" \
  --margin "$("$PY" -c "import json;print(json.load(open('config.json')).get('verify',{}).get('flash_margin',60))")"
step 96 "Compositing frame";        node record-frame.mjs
step 100 "Done"

# ─── Copy out ───────────────────────────────────────────────────────────
cd "$ROOT"; mkdir -p videos
cp "$BUILD/videos/final-framed.mp4" videos/
DEMO_CONFIG="$BUILD/config.json" "$PY" "$BUILD/delivery.py" encode "$BUILD/videos/final-with-captions.mp4" videos/final-with-captions.mp4
"$PY" "$BUILD/delivery.py" size videos/final-framed.mp4
cp "$BUILD/captions.srt" videos/ 2>/dev/null || true
(cd "$BUILD" && "$PY" scenery.py record)

echo ""
echo "Done -> videos/final-framed.mp4"
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 videos/final-framed.mp4 | awk '{printf "Duration: %.1fs\n", $1}'
