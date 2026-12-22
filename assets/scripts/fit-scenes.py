"""fit-scenes.py -- fit each director-film scene to the measured voice.

Runs inside .build/ after make-vo.py. Writes `fit_duration` and `fit` (plus
`frames` on a blender scene) into scene-plan.json from vo-words.json. A film
without say: lines is left alone. It never estimates: a voice file that does
not match this script stops the build.

  python fit-scenes.py
"""
import json
import os
import sys

import say_plan

CONFIG = os.environ.get("DEMO_CONFIG", "config.json")
PLAN = os.environ.get("DEMO_PLAN", "scene-plan.json")
WORDS = "vo-words.json"
FPS = 30
FIT_MODES = ("speed", "trim")
SPEED_BY_DEFAULT = ("browser_capture", "screen_recording")


def apply(plan, durations, items):
    for i, (entry, length, item) in enumerate(zip(plan, durations, items)):
        default = "speed" if entry.get("type") in SPEED_BY_DEFAULT else "trim"
        mode = item.get("fit", default) if isinstance(item, dict) else default
        if mode not in FIT_MODES:
            raise ValueError(f"scene {i + 1}: fit: {mode!r} is not one of {', '.join(FIT_MODES)}")
        entry["fit_duration"] = round(length, 3)
        entry["fit"] = mode
        if entry.get("type") == "blender":
            entry["frames"] = round(entry["fit_duration"] * FPS)


def _load(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    cfg = _load(CONFIG)
    if not cfg or not cfg.get("director"):
        return 0
    lines = say_plan.measured_lines(cfg, _load(WORDS))
    if lines is None:
        sys.exit(f"fit: {WORDS} does not match this script, run make-vo.py")
    plan_doc = _load(PLAN)
    plan = plan_doc["scenes"]
    items = cfg["scenes"]["sequence"]
    crossfade = float(cfg.get("subs", {}).get("crossfade", "0.6"))
    try:
        durations = say_plan.fit(lines, say_plan.scene_specs(items, crossfade), crossfade)
        apply(plan, durations, items)
    except ValueError as e:
        sys.exit(str(e))
    with open(PLAN, "w", encoding="utf-8") as f:
        json.dump(plan_doc, f, indent=2)
    for entry, item in zip(plan, items):
        spoken = "say" if isinstance(item, dict) and item.get("say") is not None else "silent"
        print(f"  {entry['id']:<6} {entry['type']:<18} {entry['fit_duration']:>7.2f}s  {spoken}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
