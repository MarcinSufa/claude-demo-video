#!/usr/bin/env bash
# build-scenes.sh: build every scene mp4 listed in scene-plan.json, by type.
# Run from the .build working dir (after apply-brand.py + plan-scenes.py).
set -e
cd "$(dirname "$0")"

# Python interpreter: $PY (exported by build.sh), else $PYTHON, else the first of
# python3 / python that actually runs. Stock Linux ships only python3; on Windows a
# python3 Store alias can exist without working, hence the probe instead of command -v.
if [ -z "${PY:-}" ]; then
  for PY in "${PYTHON:-}" python3 python ""; do [ -n "$PY" ] && "$PY" -c "" 2>/dev/null && break; done
fi
[ -n "$PY" ] || { echo "Missing: python3 (or set PYTHON=/path/to/python)"; exit 1; }
mkdir -p videos

PLAN="scene-plan.json"
[ -f "$PLAN" ] || { echo "Missing $PLAN, run plan-scenes.py first"; exit 1; }

run_vhs() {
  if command -v vhs >/dev/null; then vhs "$1"
  else MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd):/vhs" -w /vhs ghcr.io/charmbracelet/vhs "$1"; fi
}

# Iterate plan entries as TSV: id<TAB>type<TAB>mp4<TAB>extra(json)
"$PY" - "$PLAN" > .scene-rows.tsv <<'PY'
import json, sys
plan = json.load(open(sys.argv[1]))["scenes"]
for s in plan:
    extra = json.dumps({k: v for k, v in s.items() if k not in ("id", "type", "mp4")})
    print("\t".join([s["id"], s["type"], s["mp4"], extra]))
PY

# P0-2 cache controls (passed through by build.sh)
NO_CACHE="${DEMO_NO_CACHE:-0}"
ONLY="${DEMO_ONLY:-}"

# Read the plan on FD 3, NOT stdin: tools inside the loop (ffmpeg especially)
# read stdin and would otherwise swallow the remaining scene rows, silently
# building only the first scene. (Caught by the CI full-render smoke.)
while IFS=$'\t' read -r id type mp4 extra <&3; do
  echo "[scene] $id ($type) -> $mp4"

  # P0-2: reuse a scene's clip when nothing affecting it changed (skip capture).
  # --no-cache forces all; --only <id> forces just that scene. screen_recording is
  # never cached (it just references the user's external file).
  force=0
  [ "$NO_CACHE" = "1" ] && force=1
  [ -n "$ONLY" ] && [ "$ONLY" = "$id" ] && force=1

  # ── Capture phase ──
  # Cached when a pristine pre-mascot copy exists AND the capture fingerprint
  # matches (mascot_plan changes don't invalidate the capture layer).
  if [ "$type" != "screen_recording" ] && [ "$force" = "0" ] \
     && [ -f "$mp4.capture.mp4" ] \
     && "$PY" scene_cache.py check "$PLAN" "$id" 2>/dev/null; then
    echo "  -> capture cached (unchanged)"
  else
  case "$type" in
    terminal)
      tape=$(echo "$extra" | "$PY" -c "import json,sys;print(json.load(sys.stdin).get('tape',''))")
      if [ -n "$tape" ]; then run_vhs "$tape"; else echo "  (custom terminal scenes need a tape; skipping)"; fi
      ;;
    graph)
      node record-graph.mjs ;;
    endcards)
      node record-endcards.mjs ;;
    multi_agent)
      run_vhs 05a_agent_claude.tape
      run_vhs 05b_agent_cursor.tape
      run_vhs 05c_agent_cli.tape
      ffmpeg -y -hide_banner -loglevel error \
        -i 05a_agent_claude.mp4 -i 05b_agent_cursor.mp4 -i 05c_agent_cli.mp4 \
        -filter_complex "[0:v][1:v][2:v]hstack=inputs=3,pad=ceil(iw/2)*2:ceil(ih/2)*2" \
        -c:v libx264 -crf 20 -pix_fmt yuv420p "$mp4" ;;
    browser_capture)
      echo "$extra" | "$PY" -c "import json,sys;json.dump(json.load(sys.stdin)['scene_spec'],open('.scene-$id.json','w'))"
      node record-browser.mjs ".scene-$id.json"
      "$PY" cut-clip.py "$mp4" ;;        # focus: speed-ramp + zoom (no-op if unused)
    html_mockup)
      # html_source already rendered into .build by apply-brand OR copied by build.sh
      echo "$extra" | "$PY" -c "import json,sys;json.dump(json.load(sys.stdin)['scene_spec'],open('.scene-$id.json','w'))"
      node record-browser.mjs ".scene-$id.json"
      "$PY" cut-clip.py "$mp4" ;;
    screen_recording)
      src=$(echo "$extra" | "$PY" -c "import json,sys;print(json.load(sys.stdin)['source'])")
      [ -f "$src" ] || { echo "  missing screen_recording source: $src"; exit 1; }
      if [ "$src" != "$mp4" ]; then
        # Mascot retargeted this scene to a build-local clip. Keep the pristine
        # source as the .capture.mp4 sidecar (NOT as $mp4) so the overlay layer
        # can cache: copying onto $mp4 would clobber the previous overlaid clip
        # and bust the overlay cache on every run.
        cmp -s "$src" "$mp4.capture.mp4" 2>/dev/null || cp "$src" "$mp4.capture.mp4"
        echo "  pristine copy for overlay: $mp4.capture.mp4"
      else echo "  using existing: $src"; fi ;;
    before_after)
      # Record any capture halves (record-browser writes to each half's capture.output),
      # then make-before-after.py labels + composes the two clips into one scene mp4.
      echo "$extra" > ".scene-$id.json"
      for role in before after; do
        cap=$("$PY" -c "import json;h=json.load(open('.scene-$id.json')).get('$role',{});print(json.dumps(h['capture']) if isinstance(h,dict) and 'capture' in h else '')")
        if [ -n "$cap" ]; then
          echo "  recording $role half..."
          echo "$cap" > ".scene-$id-$role.json"
          node record-browser.mjs ".scene-$id-$role.json"
          # focus the half before it is labeled + composed (no-op without speed/zoom)
          half_mp4=$("$PY" -c "import json;print(json.load(open('.scene-$id-$role.json'))['output'])")
          "$PY" cut-clip.py "$half_mp4"
        fi
      done
      "$PY" make-before-after.py ".scene-$id.json" "$mp4"
      rm -f ".scene-$id.json" ".scene-$id-before.json" ".scene-$id-after.json" ;;
    remotion)
      # remotion_props -> a generated JSON FILE (Windows quoting-safe), then render
      # from $DEMO_ROOT/remotion. prereqs.py/build.sh already verified node_modules.
      # $id is passed as an argv, never interpolated into the python source string
      # (a scene id with a quote/backslash would otherwise corrupt the script).
      PROPS_FILE=".remotion-$id.json"
      echo "$extra" | "$PY" -c "import json,sys;json.dump(json.load(sys.stdin)['remotion_props'],open(sys.argv[1],'w'))" "$PROPS_FILE"
      REMOTION_DIR="${DEMO_ROOT:-..}/remotion"
      COMPOSITION=$(echo "$extra" | "$PY" -c "import json,sys;print(json.load(sys.stdin)['composition'])")
      mkdir -p "$(dirname "$mp4")"
      # `pwd -W` (Git Bash/MSYS on Windows) gives a Windows-style absolute path;
      # the Remotion CLI is a Node process and doesn't understand MSYS /c/... paths.
      # Fall back to plain `pwd` on platforms without -W (Linux/macOS).
      ABS_BASE="$(pwd -W 2>/dev/null || pwd)"
      ABS_MP4="$ABS_BASE/$mp4"
      ABS_PROPS="$ABS_BASE/$PROPS_FILE"
      (cd "$REMOTION_DIR" && pnpm exec remotion render src/index.ts "$COMPOSITION" "$ABS_MP4" "--props=$ABS_PROPS" --muted --codec=h264)
      rm -f "$PROPS_FILE" ;;
    diorama)
      # N windows composited on a big canvas + an eased camera tour + the mascot
      # moving window-to-window (composited in canvas space by make-diorama, NOT
      # the corner overlay phase). Record any url windows like before_after halves.
      echo "$extra" > ".scene-$id.json"
      "$PY" - "$id" <<'PY'
import importlib.util, json, os, subprocess, sys
sid = sys.argv[1]
dps = importlib.util.spec_from_file_location("diorama_plan", "diorama_plan.py")
dp = importlib.util.module_from_spec(dps); dps.loader.exec_module(dp)
e = json.load(open(f".scene-{sid}.json"))
clips = {}
for w in e["windows"]:
    if "capture" in w:                       # a live url window, record it now
        cap = w["capture"]
        json.dump(cap, open(f".scene-{sid}-{w['id']}.json", "w"))
        subprocess.check_call(["node", "record-browser.mjs", f".scene-{sid}-{w['id']}.json"])
        subprocess.check_call([sys.executable, "cut-clip.py", cap["output"]])  # focus (no-op if unused)
        clips[w["id"]] = cap["output"]
    else:
        clips[w["id"]] = w["source"]
# chrome bar colours come from the scene entry (plan-scenes put them there from the
# palette, so a palette change is part of the cache fingerprint); raw #RRGGBB.
style = e.get("chrome_style") or {"bar_bg": "#17171a", "rule": "#2c2c32", "fg": "#f4efe3"}
# Mascot RUNTIME enrichment (filesystem-derived) stays here, not in pure build_plan:
mascot = None
if e.get("mascot") and os.path.isdir("mascot"):
    mfps = json.load(open("mascot/mascot-meta.json")).get("fps", 12)
    mascot = {"keyframes": e["mascot"]["keyframes"], "frames_dir": "mascot", "fps": mfps}
json.dump(dp.build_plan(e, clips, style, mascot=mascot), open(f".diorama-{sid}.json", "w"))
PY
      "$PY" make-diorama.py ".diorama-$id.json" "$mp4"
      rm -f ".scene-$id.json" ".scene-$id"-*.json ".diorama-$id.json" ;;
    blender)
      echo "$extra" > ".scene-$id.json"
      "$PY" render-blender.py ".scene-$id.json" "$mp4"
      rm -f ".scene-$id.json" ;;
    *)
      echo "  unknown scene type: $type"; exit 1 ;;
  esac

  # P0-3: pin the clip to an explicit duration when the scene declares one.
  dur=$(echo "$extra" | "$PY" -c "import json,sys;d=json.load(sys.stdin).get('duration');print(d if d is not None else '')")
  if [ -n "$dur" ]; then
    "$PY" normalize-clip.py "$mp4" "$dur"
  fi

  # Keep a pristine pre-mascot copy + record the capture fingerprint of the
  # finished (normalized) clip. screen_recording is never cached/copied.
  if [ "$type" != "screen_recording" ]; then
    cp "$mp4" "$mp4.capture.mp4"
    "$PY" scene_cache.py save "$PLAN" "$id"
  fi
  fi  # end capture phase

  # ── Overlay phase (mascot) ──
  enabled=$(echo "$extra" | "$PY" -c "import json,sys;print(1 if json.load(sys.stdin).get('mascot_plan',{}).get('enabled') else 0)")
  if [ "$enabled" = "1" ] && [ -d mascot ]; then
    src="$mp4"; [ -f "$mp4.capture.mp4" ] && src="$mp4.capture.mp4"
    "$PY" resolve-mascot-timeline.py "$PLAN" "$id"
    if [ "$force" = "0" ] \
       && "$PY" scene_cache.py overlay-check "$mp4" "$src" mascot.json "$src.mascot.json" 2>/dev/null; then
      echo "  -> overlay cached"
    else
      "$PY" overlay-mascot.py "$src" "$mp4.tmp.mp4" mascot "$src.mascot.json" --speedup "${DEMO_SPEEDUP:-1.0}"
      if [ -f "$mp4.tmp.mp4" ]; then
        mv -f "$mp4.tmp.mp4" "$mp4"
      elif [ "$src" != "$mp4" ]; then
        cp "$src" "$mp4"   # empty timeline: ship the pristine clip, not last build's overlay
      fi
      "$PY" scene_cache.py overlay-save "$mp4" "$src" mascot.json "$src.mascot.json"
    fi
  elif [ -f "$mp4.capture.mp4" ]; then
    # Mascot disabled (possibly after a previous overlaid build): ship pristine.
    cp "$mp4.capture.mp4" "$mp4"
  fi

  # Director film: fit the shipped clip to its voice line. The pristine
  # .capture.mp4 is never fitted, so a changed line re-fits from the original.
  fit=$(echo "$extra" | "$PY" -c "import json,sys;d=json.load(sys.stdin);print(f\"{d['fit_duration']} {d['fit']}\" if 'fit_duration' in d else '')")
  if [ -n "$fit" ]; then
    read -r fit_dur fit_mode <<< "$fit"
    rc=0
    { err=$("$PY" normalize-clip.py "$mp4" "$fit_dur" --mode "$fit_mode" 2>&1 >&5) || rc=$?; } 5>&1
    if [ "$rc" = 3 ]; then
      echo "scene $id: $err. Shorten the recording or lengthen the line."; exit 1
    elif [ "$rc" != 0 ]; then
      echo "$err"; exit 1
    fi
  fi
done 3< .scene-rows.tsv

rm -f .scene-rows.tsv
echo "[scenes] all built"
