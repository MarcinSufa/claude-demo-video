"""say_plan -- timing core of director films: narration lines bound to scenes.

Pure functions only (no ffmpeg, no TTS, no I/O). Seconds everywhere.
"""
import hashlib
import json
import re

import timing_util

LEAD = 0.3
TAIL = 1.5
IN_SCENE_PAUSE = 0.35
SCENE_PAUSE = 0.5

FAST_WPS = 3.0
SILENT_SECONDS = 2.5
LONG_SECONDS = 12.0
LONG_LINE_WORDS = 20
TARGET_TOLERANCE = 0.15

STOP_WORDS = frozenset("""
a an the and or but if then so of to in on at for with by from into onto over under as
is are was were be been being it its this that these those there here
i you he she we they me us them my your his her our their
do does did has have had can will would should could may might must
not no yes all any some just only very more most than too also
what which who whom when where why how
""".split())
_MARK = re.compile(r"\{#([A-Za-z0-9_-]+)\}\s*")


def _min_scene(crossfade):
    return 2 * crossfade + 0.5


def _entry(item):
    return {"type": item} if isinstance(item, str) else item


def _say_lines(entry):
    say = entry.get("say")
    if say is None:
        return None
    return [say] if isinstance(say, str) else list(say)


def strip_marks(text):
    """(spoken text, {mark name: index of the word after the mark}) for a line
    with `{#name}` marks. A line without marks comes back unchanged."""
    marks = {}
    spoken = ""
    pos = 0
    for m in _MARK.finditer(text):
        spoken += text[pos:m.start()]
        pos = m.end()
        name = m.group(1)
        if name in marks:
            raise ValueError(f"mark {{#{name}}} is used twice in one line: \"{text}\"")
        if not text[pos:].split():
            raise ValueError(f"mark {{#{name}}} has no word after it: \"{text}\"")
        marks[name] = len(spoken.split())
    return spoken + text[pos:], marks


def _norm(word):
    return "".join(c for c in word.lower() if c.isalnum())


def anchor_time(text, words, anchor, scene):
    """Absolute start of the anchored word plus `offset`. `text` is the line as
    written (marks allowed), `words` its measured words from vo-words.json,
    `anchor` is {"word": w, "nth": n} or {"mark": name}, plus an optional
    "offset" in seconds; `scene` is the scene number for the error message."""
    spoken, marks = strip_marks(text)
    tokens = [_norm(w) for w in spoken.split()]
    if "mark" in anchor:
        index = marks.get(anchor["mark"])
        if index is None:
            raise ValueError(f"scene {scene}: anchor {anchor!r}: no mark {{#{anchor['mark']}}} in the line \"{text}\"")
        target = tokens[index]
        nth = tokens[:index + 1].count(target)
    else:
        target = _norm(str(anchor.get("word", "")))
        nth = int(anchor.get("nth", 1))
        if tokens.count(target) < nth:
            raise ValueError(f"scene {scene}: anchor {anchor!r}: the line \"{text}\" does not say it"
                             + (f" {nth} times" if nth > 1 else ""))
    found = [w for w in words if _norm(str(w["text"])) == target]
    if len(found) < nth:
        raise ValueError(f"scene {scene}: anchor {anchor!r}: the voice has no word time for it "
                         f"(run --preview again)")
    return float(found[nth - 1]["start"]) + float(anchor.get("offset", 0.0))


def _stem(word):
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[:-len(suffix)]
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


def _content_words(text):
    return {_stem(w) for w in re.findall(r"[^\W_]+", text.lower()) if w not in STOP_WORDS}


def _strings(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() if k != "image" for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def _picture_text(entry):
    parts = _strings(entry.get("note"))
    if entry.get("card"):
        parts += _strings(entry.get("fields"))
    return " ".join(parts)


def lint(items, lines, owned, target_seconds=None, measured=True):
    """[(scene index or None for the whole film, message)] for a director
    script: the rules the storyboard and --plan both print. Never an error.
    `owned` is the seconds each scene owns the picture; `measured` is False
    when the lines are a word-count estimate: pace is not reported and lengths
    are marked (estimated)."""
    out = []
    estimated = "" if measured else " (estimated)"
    for i, (item, seconds) in enumerate(zip(items, owned)):
        entry = _entry(item)
        own = [ln for ln in lines if ln.get("scene") == i]
        endcards = entry.get("type") == "endcards"
        words = sum(len(str(ln["text"]).split()) for ln in own)
        spoken = sum(float(ln["line_end"]) - float(ln["line_start"]) for ln in own)
        if measured and spoken > 0 and words / spoken > FAST_WPS:
            out.append((i, f"fast: {words / spoken:.1f} words per second"))
        if not own and not endcards and seconds > SILENT_SECONDS:
            out.append((i, f"silent for {seconds:.1f} s"))
        if seconds > LONG_SECONDS:
            out.append((i, f"long: {seconds:.1f} s{estimated}"))
        for ln in own:
            count = len(str(ln["text"]).split())
            if count > LONG_LINE_WORDS:
                out.append((i, f"long line: {count} words"))
        picture = _picture_text(entry)
        if not endcards and not picture.strip():
            out.append((i, "no note: say what is on screen"))
        elif own and not _content_words(" ".join(str(ln["text"]) for ln in own)) & _content_words(picture):
            out.append((i, "line and note share no word: check the picture"))
    if not measured and lines:
        out.append((None, "pace is estimated: run --preview for measured pace"))
    total = sum(owned)
    if target_seconds and abs(total - float(target_seconds)) > TARGET_TOLERANCE * float(target_seconds):
        out.append((None, f"film is {total:.1f} s, target {float(target_seconds):g} s{estimated}"))
    return out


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
            try:
                spoken = strip_marks(text)[0]
            except ValueError as e:
                raise ValueError(f"scene {i + 1}: {e}") from None
            voiceover.append({"text": spoken, "pause_after": pause, "scene": i})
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
    if cfg.get("world"):
        payload["world"] = cfg["world"]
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
