"""say_plan -- timing core of director films: narration lines bound to scenes.

Pure functions only (no ffmpeg, no TTS, no I/O). Seconds everywhere.
"""
import hashlib
import json

import timing_util

LEAD = 0.3
TAIL = 1.5
IN_SCENE_PAUSE = 0.35
SCENE_PAUSE = 0.5


def _min_scene(crossfade):
    return 2 * crossfade + 0.5


def _entry(item):
    return {"type": item} if isinstance(item, str) else item


def _say_lines(entry):
    say = entry.get("say")
    if say is None:
        return None
    return [say] if isinstance(say, str) else list(say)


def scene_specs(items, crossfade):
    specs = []
    for i, item in enumerate(items):
        entry = _entry(item)
        name = f"scene {i + 1}"
        if _say_lines(entry) is not None:
            if entry.get("duration") is not None:
                raise ValueError(f"{name}: a scene with say: must not set duration: (its length follows the voice)")
            pause = float(entry.get("pause_after", SCENE_PAUSE))
            if pause < LEAD:
                raise ValueError(f"{name}: pause_after {pause:g} s is under the {LEAD:g} s lead, so its last word would run past the cut")
            specs.append({"say": True, "duration": None})
            continue
        duration = entry.get("duration")
        if duration is None:
            duration = timing_util.KNOWN_DURATIONS.get(entry.get("type"))
        if duration is None:
            raise ValueError(f"{name}: a silent scene needs duration: (or say: to narrate it)")
        duration = float(duration)
        if duration < _min_scene(crossfade):
            raise ValueError(f"{name}: a silent scene of {duration:g} s is under the {_min_scene(crossfade):g} s minimum")
        specs.append({"say": False, "duration": duration})
    return specs


def voiceover_from_scenes(items, crossfade, leading_silence=0.2):
    entries = [_entry(item) for item in items]
    if not any(_say_lines(e) is not None for e in entries):
        return None
    specs = scene_specs(items, crossfade)
    voiceover = []
    pending = 0.0
    first_silent = None
    for i, (entry, spec) in enumerate(zip(entries, specs)):
        if not spec["say"]:
            pending += spec["duration"] - crossfade
            if first_silent is None:
                first_silent = i
            continue
        if voiceover:
            voiceover[-1]["pause_after"] += pending
        elif first_silent is not None:
            head = pending + crossfade / 2 + LEAD - leading_silence
            voiceover.append({"text": "", "pause_after": max(0.0, head), "scene": first_silent})
        pending = 0.0
        lines = _say_lines(entry)
        for k, text in enumerate(lines):
            last = k == len(lines) - 1
            pause = float(entry.get("pause_after", SCENE_PAUSE)) if last else IN_SCENE_PAUSE
            voiceover.append({"text": text, "pause_after": pause, "scene": i})
    return voiceover


def estimate_lines(voiceover, wpm, leading_offset, per_line_overhead):
    lines = []
    clock = leading_offset
    for item in voiceover:
        text = str(item.get("text", ""))
        if not text.strip():
            clock += float(item.get("pause_after", 0.0))
            continue
        end = clock + len(text.split()) / wpm * 60
        lines.append({"text": text, "line_start": clock, "line_end": end, "scene": item.get("scene")})
        clock = end + per_line_overhead + float(item.get("pause_after", 0.0))
    return lines


def fit(lines, scenes, crossfade, lead=LEAD, tail=TAIL):
    by_scene = {}
    for line in lines:
        by_scene.setdefault(line["scene"], []).append(line)
    for i, sc in enumerate(scenes):
        if sc["say"] and i not in by_scene:
            raise ValueError(f"scene {i + 1}: has say: but no measured line")
    first_word = {i: min(ln["line_start"] for ln in lns) for i, lns in by_scene.items()}
    out = []
    start = 0.0
    for i, sc in enumerate(scenes):
        if not sc["say"]:
            length = sc["duration"]
        else:
            j = next((k for k in range(i + 1, len(scenes)) if scenes[k]["say"]), None)
            if j is None:
                end = max(ln["line_end"] for ln in by_scene[i]) + tail
            else:
                silent = sum(scenes[s]["duration"] - crossfade for s in range(i + 1, j))
                end = (first_word[j] - lead) + crossfade / 2 - silent
            length = end - start
            if length < _min_scene(crossfade):
                raise ValueError(
                    f"scene {i + 1}: fits to {length:.2f} s, under the {_min_scene(crossfade):g} s minimum: "
                    f"merge this line into a neighbour or lengthen it")
        out.append(length)
        start = start + length - crossfade
    return out


def check_binding(lines, final_durations, crossfade, tolerance=0.25):
    windows = timing_util.scene_ownership(timing_util.scene_spans(final_durations, 1.0, crossfade), crossfade)
    messages = []
    for line in lines:
        window = windows[line["scene"]]
        early = window["start"] - line["line_start"]
        late = line["line_end"] - window["end"]
        overruns = []
        if early > tolerance:
            overruns.append(f"starts {early:.2f} s before")
        if late > tolerance:
            overruns.append(f"ends {late:.2f} s after")
        if overruns:
            messages.append(
                f"scene {line['scene'] + 1}: line \"{line.get('text', '')}\" {' and '.join(overruns)} "
                f"its scene ({window['start']:.2f}-{window['end']:.2f} s)")
    return messages


TIMING_VOICE_KEYS = ("provider", "voice_id", "model_id", "rate", "settings", "output_format",
                     "language_code", "pronounce", "leading_silence")


def timing_sha(voiceover, voice):
    payload = {
        "items": [[it.get("text", ""), it.get("pause_after"), it.get("scene")] for it in voiceover],
        "voice": {k: voice.get(k) for k in TIMING_VOICE_KEYS},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def preview_sha(cfg):
    payload = {k: cfg.get(k) for k in ("scenes", "voiceover", "voice")}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def measured_lines(cfg, words):
    if not words:
        return None
    voiceover = cfg["voiceover"]
    if words.get("timing_sha") != timing_sha(voiceover, cfg.get("voice", {})):
        return None
    lines = words.get("lines") or []
    spoken = sum(1 for it in voiceover if str(it.get("text", "")).strip())
    return lines if len(lines) == spoken else None


def missing_word_times(voiceover, word_counts):
    return [
        f"scene {it['scene'] + 1}: no word times for \"{it['text']}\" (the voice returned no words; "
        f"spell numbers and symbols out, or add a pronounce: entry)"
        for it, count in zip(voiceover, word_counts)
        if "scene" in it and str(it.get("text", "")).strip() and count == 0
    ]
