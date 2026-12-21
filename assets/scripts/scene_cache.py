"""scene_cache.py: skip re-capturing unchanged scenes (P0-2).

Each scene's clip is cached with a sidecar `<mp4>.spec.sha` holding a hash of its
plan entry + the contents of its dependent input files (tape / html) + a version
salt. On rebuild, an unchanged scene is reused, so editing only the voiceover
re-runs TTS+mix but skips every capture, and scene durations stay identical
run-to-run (which is what makes the P0-1/P3-1 timing math exact).

  python scene_cache.py check <scene-plan.json> <id>   # exit 0 = fresh (reuse), 1 = stale
  python scene_cache.py save  <scene-plan.json> <id>   # write the sidecar after building

cache_key() / is_fresh() are the pure, unit-tested core; main() is the plan/file glue.
"""
import glob
import hashlib
import json
import os
import sys

# Bump to invalidate ALL caches when a recorder/normalizer/compositor change makes
# old clips wrong. v3: overlay-mascot.py eased/arced moves + render feet-anchoring.
# v4: diorama scene type (canvas composite + zoompan camera).
VERSION = "4"


def cache_key(entry, dep_files=()):
    """Deterministic sha256 over the plan entry + dependent file contents + VERSION.
    mascot_plan is excluded: mascot changes re-OVERLAY (overlay_key), never re-record.
    fit_duration/fit are excluded: a changed voice line re-fits the cached clip."""
    entry = {k: v for k, v in entry.items() if k not in ("mascot_plan", "fit_duration", "fit")}
    h = hashlib.sha256()
    h.update(("scene-cache-v" + VERSION).encode())
    h.update(json.dumps(entry, sort_keys=True).encode())
    for p in sorted(dep_files):
        try:
            with open(p, "rb") as f:
                h.update(b"\x00")
                h.update(os.path.basename(p).encode())
                h.update(b"\x00")
                h.update(f.read())
        except FileNotFoundError:
            h.update(b"\x00MISSING:" + os.path.basename(p).encode() + b"\x00")
    return h.hexdigest()


def is_fresh(mp4_path, sha_path, key):
    """A cached clip is reusable only if the clip exists AND its sidecar matches `key`."""
    if not os.path.exists(mp4_path) or not os.path.exists(sha_path):
        return False
    with open(sha_path, encoding="utf-8") as f:
        return f.read().strip() == key


def overlay_key(capture_path, mascot_json_path, timeline):
    """Cache key for the overlay layer: pristine capture content + mascot data +
    resolved timeline. Any of the three changing re-composites; none re-records."""
    h = hashlib.sha256()
    h.update(("overlay-cache-v" + VERSION).encode())
    for p in (capture_path, mascot_json_path):
        try:
            with open(p, "rb") as f:
                h.update(f.read())
        except FileNotFoundError:
            h.update(b"\x00MISSING:" + os.path.basename(p).encode())
    h.update(json.dumps(timeline, sort_keys=True).encode())
    return h.hexdigest()


def dep_files_for(entry):
    """Input files whose CONTENT should bust the cache for this scene type.
    (browser_capture has none, remote content can't be hashed; use --force.)"""
    t = entry.get("type")
    if t == "terminal":
        tape = entry.get("tape")
        return [tape] if tape else []
    if t == "multi_agent":
        return ["05a_agent_claude.tape", "05b_agent_cursor.tape", "05c_agent_cli.tape"]
    if t == "graph":
        return ["graph.html"]
    if t == "endcards":
        return ["endcards.html"]
    if t == "html_mockup":
        src = entry.get("html_source")
        return [os.path.basename(src)] if src else []
    if t == "before_after":
        # Hash the content of each external source clip so replacing a
        # footage/*.mp4 (same path, new content) busts the cache and recomposes.
        # Capture halves contribute no dep file: their url/actions live in the
        # entry JSON (already hashed), same as browser_capture.
        deps = []
        for role in ("before", "after"):
            half = entry.get(role) or {}
            src = half.get("source")
            if src:
                deps.append(src)
        return deps
    if t == "diorama":
        # Hash local source-window clips so swapping footage (same path, new
        # content) recomposes. url/capture windows carry their url/actions in the
        # entry JSON (already hashed), same as before_after capture halves.
        return [w["source"] for w in entry.get("windows", []) if w.get("source")]
    if t == "blender":
        script = entry["script"]
        kit = os.environ.get("DEMO_BLENDER_KIT")
        deps = {script, *glob.glob(os.path.join(os.path.dirname(script), "*.py"))}
        if kit:
            deps.update(glob.glob(os.path.join(kit, "**", "*.py"), recursive=True))
        return sorted({os.path.normpath(p) for p in deps})
    if t == "remotion":
        # Hash every file under remotion/src (+ package.json) so an edit to the
        # Remotion sources busts the cache the same way a tape/html edit does:
        # the entry JSON alone (composition name/props) can't see inside them.
        root = os.environ.get("DEMO_ROOT", "..")
        remotion_dir = os.path.join(root, "remotion")
        src_dir = os.path.join(remotion_dir, "src")
        deps = []
        for base, _dirs, files in os.walk(src_dir):
            for fn in files:
                deps.append(os.path.join(base, fn))
        package_json = os.path.join(remotion_dir, "package.json")
        if os.path.exists(package_json):
            deps.append(package_json)
        return sorted(p for p in deps if os.path.isfile(p))
    return []


def _find_entry(plan_path, sid):
    with open(plan_path, encoding="utf-8") as f:
        for s in json.load(f).get("scenes", []):
            if s.get("id") == sid:
                return s
    sys.exit(f"scene_cache: no scene '{sid}' in {plan_path}")


def main(argv):
    if len(argv) >= 2 and argv[1] in ("overlay-check", "overlay-save"):
        if len(argv) != 6:
            sys.exit("usage: python scene_cache.py overlay-check|overlay-save "
                     "<clip> <capture> <mascot.json> <timeline.json>")
        clip, capture, mascot, tl_path = argv[2:6]
        with open(tl_path, encoding="utf-8") as f:
            timeline = json.load(f)
        key = overlay_key(capture, mascot, timeline)
        sha = clip + ".overlay.sha"
        if argv[1] == "overlay-check":
            return 0 if is_fresh(clip, sha, key) else 1
        with open(sha, "w", encoding="utf-8", newline="\n") as f:
            f.write(key + "\n")
        return 0

    if len(argv) != 4 or argv[1] not in ("check", "save"):
        sys.exit("usage: python scene_cache.py check|save <scene-plan.json> <id>")
    cmd, plan_path, sid = argv[1], argv[2], argv[3]
    entry = _find_entry(plan_path, sid)
    mp4 = entry["mp4"]
    sha = mp4 + ".spec.sha"
    key = cache_key(entry, dep_files_for(entry))
    if cmd == "check":
        return 0 if is_fresh(mp4, sha, key) else 1
    # save
    os.makedirs(os.path.dirname(sha) or ".", exist_ok=True)
    with open(sha, "w", encoding="utf-8", newline="\n") as f:
        f.write(key + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
