"""make-storyboard.py -- the --preview storyboard of a director film.

Runs inside .build/ after make-vo.py, fit-scenes.py and the stills step of
build.sh --preview. Writes one self-contained page: a still (or a placeholder)
per scene, the narration lines, flags, and the real voice with a play button
that highlights the scene on screen at each moment.

  python make-storyboard.py [out.html]
  python make-storyboard.py --check    # exit 3 when a director film has no storyboard for this script
"""
import base64
import datetime
import html
import importlib.util
import json
import os
import subprocess
import sys

import say_plan
import scenery
import timing_util

CONFIG = os.environ.get("DEMO_CONFIG", "config.json")
PLAN = os.environ.get("DEMO_PLAN", "scene-plan.json")
WORDS = "vo-words.json"
VOICE = "vo.mp3"
STILLS = ".preview"
OUT = "videos/storyboard.html"
PREVIEW = "preview.json"
GATE = ("No storyboard for this script. Run: bash scripts/build.sh --preview, "
        "show videos/storyboard.html to the user, and build after their OK.")

_nc_spec = importlib.util.spec_from_file_location(
    "normalize_clip", os.path.join(os.path.dirname(os.path.abspath(__file__)), "normalize-clip.py"))
normalize_clip = importlib.util.module_from_spec(_nc_spec)
_nc_spec.loader.exec_module(normalize_clip)

TYPE_COLORS = {
    "html_mockup": "#4f7cac",
    "screen_recording": "#5a9367",
    "browser_capture": "#8a6bb0",
    "endcards": "#b07a3c",
}
OTHER_COLOR = "#7a7a7a"


def _ref(item):
    if isinstance(item, str):
        return item
    if item.get("card"):
        return f"card: {item['card']}"
    for key in ("source", "script", "url"):
        if item.get(key):
            return str(item[key])
    return str(item.get("type", ""))


def scene_rows(plan, items, lines, crossfade, source_info=None):
    info = source_info or {}
    spans = timing_util.scene_spans([float(e["fit_duration"]) for e in plan], 1.0, crossfade)
    windows = timing_util.scene_ownership(spans, crossfade)
    lint = say_plan.lint(items, lines, [w["end"] - w["start"] for w in windows])
    rows = []
    for i, (entry, item, window) in enumerate(zip(plan, items, windows)):
        own = [ln for ln in lines if ln.get("scene") == i]
        words = sum(len(str(ln["text"]).split()) for ln in own)
        spoken = sum(float(ln["line_end"]) - float(ln["line_start"]) for ln in own)
        ref = _ref(item)
        flags = [message for scene, message in lint if scene == i]
        source = info.get(entry["id"], {})
        if entry.get("fit") == "speed" and source.get("seconds"):
            try:
                normalize_clip.speed_factor(float(source["seconds"]), float(entry["fit_duration"]))
            except ValueError as e:
                flags.append(f"retime: {e}")
        if source.get("missing"):
            flags.append(f"missing: {ref}")
        rows.append({
            "id": entry["id"],
            "type": entry["type"],
            "ref": ref,
            "note": item.get("note", "") if isinstance(item, dict) else "",
            "start": window["start"],
            "end": window["end"],
            "lines": [str(ln["text"]) for ln in own],
            "wps": words / spoken if spoken > 0 else None,
            "flags": flags,
        })
    return rows


CSS = """
body { margin: 0; background: #101114; color: #e8e6e1; font: 15px/1.45 system-ui, sans-serif; }
header { position: sticky; top: 0; z-index: 1; background: #101114; padding: 16px 24px 12px; border-bottom: 1px solid #2a2b30; }
h1 { margin: 0 0 4px; font-size: 20px; }
.total { color: #a9a7a2; margin: 0 0 10px; }
.bar { display: flex; height: 26px; border-radius: 4px; overflow: hidden; margin-bottom: 10px; }
.bar a { color: #fff; text-decoration: none; font-size: 12px; padding: 4px 6px; overflow: hidden;
         white-space: nowrap; border-right: 1px solid #101114; opacity: .75; }
.bar a.on { opacity: 1; outline: 2px solid #fff; outline-offset: -2px; }
audio { width: 100%; }
main { padding: 16px 24px 48px; }
section { display: grid; grid-template-columns: 384px 1fr; gap: 20px; padding: 14px; margin-bottom: 12px;
          border: 1px solid #2a2b30; border-left: 6px solid var(--type); border-radius: 6px; scroll-margin-top: 200px; }
section.on { background: #1d2026; border-color: #e8e6e1; border-left-color: var(--type); }
.still img, .placeholder { width: 384px; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 4px; display: block; }
.placeholder { box-sizing: border-box; padding: 16px; background: repeating-linear-gradient(45deg, #1a1b1f, #1a1b1f 10px, #202127 10px, #202127 20px);
               display: flex; flex-direction: column; justify-content: center; gap: 6px; color: #a9a7a2; }
.placeholder b { color: #e8e6e1; }
h2 { margin: 0 0 6px; font-size: 17px; }
h2 span { font-weight: normal; color: #a9a7a2; margin-left: 8px; }
.ref, .note, .pace { margin: 0 0 6px; }
.ref { font-family: ui-monospace, monospace; color: #a9a7a2; }
.note { font-style: italic; }
.lines { margin: 0 0 6px; padding-left: 18px; }
.world { margin: 0 0 16px; }
.world dt { float: left; clear: left; width: 80px; color: #a9a7a2; }
.world dd { margin: 0 0 4px 92px; }
.flags { margin: 0; padding: 0; list-style: none; }
.flags li { display: inline-block; margin: 0 6px 6px 0; padding: 2px 8px; border-radius: 10px; background: #5c2b22; color: #ffd9cf; }
"""

SCRIPT = """
const audio = document.getElementById('vo');
const scenes = [...document.querySelectorAll('section[data-start]')];
function mark() {
  const t = audio.currentTime + leadingOffset;
  for (const s of scenes) {
    const on = Number(s.dataset.start) <= t && t < Number(s.dataset.end);
    if (on && !s.classList.contains('on') && !audio.paused) s.scrollIntoView({block: 'center', behavior: 'smooth'});
    s.classList.toggle('on', on);
    document.querySelector('.bar a[href="#' + s.id + '"]').classList.toggle('on', on);
  }
  if (!audio.paused) requestAnimationFrame(mark);
}
audio.addEventListener('play', mark);
audio.addEventListener('seeked', mark);
audio.addEventListener('pause', mark);
"""


def _seconds(value):
    return f"{value:.1f} s"


def _section(row, still):
    e = html.escape
    if still:
        picture = f'<div class="still"><img alt="{e(row["id"])}" src="data:image/jpeg;base64,{still}"></div>'
    else:
        note = f'<span>{e(row["note"])}</span>' if row["note"] else ""
        picture = (f'<div class="placeholder"><b>{e(row["type"])}</b>'
                   f'<span>{e(row["ref"])}</span>{note}</div>')
    parts = [
        f'<h2>{e(row["id"])}<span>{row["start"]:.1f} to {row["end"]:.1f} s</span>'
        f'<span>{e(row["type"])}</span></h2>',
        f'<p class="ref">{e(row["ref"])}</p>',
    ]
    if row["note"]:
        parts.append(f'<p class="note">{e(row["note"])}</p>')
    if row["lines"]:
        parts.append('<ul class="lines">' + "".join(f"<li>{e(t)}</li>" for t in row["lines"]) + "</ul>")
        parts.append(f'<p class="pace">{row["wps"]:.1f} words per second</p>')
    if row["flags"]:
        parts.append('<ul class="flags">' + "".join(f"<li>{e(f)}</li>" for f in row["flags"]) + "</ul>")
    color = TYPE_COLORS.get(row["type"], OTHER_COLOR)
    return (f'<section id="{e(row["id"])}" data-start="{row["start"]:.3f}" data-end="{row["end"]:.3f}" '
            f'style="--type: {color}">{picture}<div class="meta">{"".join(parts)}</div></section>')


def _world(world, flags):
    e = html.escape
    values = [(k, ", ".join(world[k]) if k == "props" else world[k])
              for k in (*scenery.KEYS, "reuse") if world.get(k)]
    parts = []
    if values:
        parts.append('<dl class="world">' + "".join(f"<dt>{k}</dt><dd>{e(v)}</dd>" for k, v in values) + "</dl>")
    if flags:
        parts.append('<ul class="flags">' + "".join(f"<li>{e(f)}</li>" for f in flags) + "</ul>")
    return "".join(f"{p}\n" for p in parts)


def build_html(rows, stills, audio_b64, title, target_seconds, leading_offset, world=None, flags=()):
    e = html.escape
    total = rows[-1]["end"] if rows else 0.0
    target = f" (target {_seconds(float(target_seconds))})" if target_seconds else ""
    bar = "".join(
        f'<a href="#{e(r["id"])}" style="flex: {r["end"] - r["start"]:.3f}; '
        f'background: {TYPE_COLORS.get(r["type"], OTHER_COLOR)}">{e(r["id"])}</a>'
        for r in rows)
    sections = "\n".join(_section(r, stills.get(r["id"])) for r in rows)
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(title)}: storyboard</title>",
        f"<style>{CSS}</style></head><body>",
        f"<header><h1>{e(title)}</h1>",
        f'<p class="total">{len(rows)} scenes, {_seconds(total)}{target}</p>',
        f'<div class="bar">{bar}</div>',
        f'<audio id="vo" controls preload="auto" src="data:audio/mpeg;base64,{audio_b64}"></audio></header>',
        f"<main>\n{_world(world or {}, flags)}{sections}\n</main>",
        f"<script>\nconst leadingOffset = {json.dumps(float(leading_offset))};{SCRIPT}</script>",
        "</body></html>",
        "",
    ])


def _probe_seconds(path):
    try:
        out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                       "-of", "default=noprint_wrappers=1:nokey=1", path])
        return float(out.decode().strip())
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None


def source_info(plan, items, root):
    info = {}
    for entry, item in zip(plan, items):
        source = item.get("source") if isinstance(item, dict) else None
        if not source or item.get("card"):
            continue
        path = source if os.path.isabs(source) else os.path.join(root, source)
        exists = os.path.isfile(path)
        seconds = _probe_seconds(path) if exists and entry["type"] == "screen_recording" else None
        info[entry["id"]] = {"missing": not exists, "seconds": seconds}
    return info


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def write_preview(cfg, path=PREVIEW):
    stamp = {"sha": say_plan.preview_sha(cfg),
             "time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(stamp, f, indent=2)


def preview_current(cfg, path=PREVIEW):
    if not cfg.get("director"):
        return True
    try:
        stamp = _load(path)
    except (OSError, ValueError):
        return False
    return isinstance(stamp, dict) and stamp.get("sha") == say_plan.preview_sha(cfg)


def main(argv):
    if argv[1:] == ["--check"]:
        if preview_current(_load(CONFIG)):
            return 0
        print(GATE, file=sys.stderr)
        return 3
    out = argv[1] if len(argv) > 1 else OUT
    cfg = _load(CONFIG)
    plan = _load(PLAN)["scenes"]
    items = cfg["scenes"]["sequence"]
    words = _load(WORDS)
    lines = say_plan.measured_lines(cfg, words)
    if lines is None:
        sys.exit(f"storyboard: {WORDS} does not match this script, run make-vo.py")
    crossfade = float(cfg.get("subs", {}).get("crossfade", "0.6"))
    root = os.environ.get("DEMO_ROOT", ".")
    info = source_info(plan, items, root)
    film_flags = scenery.film_flags(cfg, plan, root)
    rows = scene_rows(plan, items, lines, crossfade, info)
    stills = {r["id"]: _b64(os.path.join(STILLS, f"{r['id']}.jpg")) for r in rows
              if os.path.isfile(os.path.join(STILLS, f"{r['id']}.jpg"))}
    project = cfg.get("project", {})
    target = project.get("target_seconds")
    page = build_html(rows, stills, _b64(VOICE), project.get("name") or "Storyboard",
                      float(target) if target else None, float(words.get("leading_offset", 0.2)),
                      cfg.get("world"), film_flags)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    write_preview(cfg)
    total = rows[-1]["end"] if rows else 0.0
    target_note = f" (target {_seconds(float(target))})" if target else ""
    print(f"  storyboard: {len(rows)} scenes, {_seconds(total)}{target_note}")
    flagged = [(r["id"], flag) for r in rows for flag in r["flags"]]
    owned = [r["end"] - r["start"] for r in rows]
    flagged += [("film", m) for scene, m in say_plan.lint(items, lines, owned, target) if scene is None]
    flagged += [("film", m) for m in film_flags]
    for sid, flag in flagged:
        print(f"  {sid}: {flag}")
    if not flagged:
        print("  no flags")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
