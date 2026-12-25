"""dry-run-plan.py -- P3-1 fast pre-flight (no TTS, no capture, no encode).

Estimates voiceover length from word count and, when every scene
declares a `duration:`, predicts the final video length via the validated model
(timing_util.predict_video_seconds). Prints a per-scene table and a PASS/WARN
verdict so the P0-1 truncation risk surfaces in ~1s, before any heavy work.

  python dry-run-plan.py            # reads config.json + scene-plan.json (.build)
"""
import json
import os
import re
import sys

import say_plan
import scenery
import timing_util

CONFIG = os.environ.get("DEMO_CONFIG", "config.json")
PLAN = os.environ.get("DEMO_PLAN", "scene-plan.json")


CALIBRATION_CACHE = "vo-calibration.json"

# en-US-AndrewNeural at +0%: 188 to 224 wpm over three director scripts (two scaled from -12% and -20%),
# with about 0.5 s of silence per line on top of the pauses.
EDGE_WPM = 190.0
EDGE_LINE_OVERHEAD = 0.5


def _unmeasured_pace(cfg):
    """(wpm, per_line_overhead, label) when this voice was never measured."""
    voice_cfg = cfg.get("voice", {})
    rate = re.fullmatch(r"([+-]\d+)%", str(voice_cfg.get("rate", "+0%")).strip())
    if cfg.get("director") and voice_cfg.get("provider", "edge-tts") == "edge-tts" and rate:
        wpm = EDGE_WPM * (1 + int(rate.group(1)) / 100)
        if wpm > 0:
            return wpm, EDGE_LINE_OVERHEAD, f"typical Edge TTS pace at rate {rate.group(0)}"
    return 115.0, 0.0, "uncalibrated default (115 wpm)"


def scene_duration(entry):
    """(seconds or None, is_default): the pinned `duration:`, else the length
    fitted to the voice, else the recorder's known length for that scene type,
    else None (indeterminate)."""
    for key in ("duration", "fit_duration"):
        if entry.get(key) is not None:
            return float(entry[key]), False
    known = timing_util.KNOWN_DURATIONS.get(entry.get("type"))
    if known is not None:
        return known, True
    return None, False


def _safe_float(value, default=0.0):
    """float() that tolerates missing/None/non-numeric cache values instead of
    raising -- a hand-edited or partially-written vo-calibration.json must
    degrade gracefully, never crash --plan."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _cached_wpm(entry):
    """Validate a calibration-cache wpm value. None if missing, non-numeric,
    or <= 0 -- a null or zero wpm must never reach estimate_vo_seconds, where
    it would crash (float(None)) or divide by zero."""
    if not entry:
        return None
    wpm = _safe_float(entry.get("wpm"), default=None)
    return wpm if wpm and wpm > 0 else None


def resolve_wpm(cfg):
    """Which wpm --plan should use, and where it came from.

    Resolution order: explicit voice.wpm always wins > a calibration-cache
    hit for this exact (voice_id, rate) > the unmeasured pace (_unmeasured_pace). --plan
    prints the source so a stale/absent cache is never mistaken for a
    calibrated estimate.

    The leading_offset / per_line_overhead calibration terms come from the
    cache entry for this exact (voice_id, rate) whenever one exists -- even
    on the explicit-wpm path. Pinning voice.wpm (our own recommended
    workflow, printed by make-vo.py) only overrides the RATE; it says nothing
    about leading silence or per-segment padding, and forcing those to 0.0
    made following our advice strictly worse than leaving the cache alone.

    Without a cache entry (fresh checkout, no .build/vo-calibration.json),
    leading_offset falls back to voice.leading_silence -- a real, documented
    brand.yaml key (see brand-config.md, read by make-vo.py as
    LEADING_OFFSET_SEC) -- instead of a bare 0.0. per_line_overhead has no
    such brand.yaml key (it's segment padding, only ever measured from a
    real build), so it comes from _unmeasured_pace until a cache entry exists.

    Returns (wpm, leading_offset, per_line_overhead, source_label).
    """
    voice_cfg = cfg.get("voice", {})
    fallback_wpm, fallback_overhead, fallback_source = _unmeasured_pace(cfg)

    entry = None
    if os.path.exists(CALIBRATION_CACHE):
        try:
            cache = json.load(open(CALIBRATION_CACHE, encoding="utf-8"))
        except (OSError, ValueError):
            cache = {}
        entry = cache.get(timing_util.calibration_key(voice_cfg))

    if entry:
        cached_leading = _safe_float(entry.get("leading_offset"))
        cached_overhead = _safe_float(entry.get("per_line_overhead"))
    else:
        # Same default make-vo.py itself uses for LEADING_OFFSET_SEC.
        cached_leading = _safe_float(voice_cfg.get("leading_silence"), default=0.2)
        cached_overhead = fallback_overhead

    explicit = voice_cfg.get("wpm")
    if explicit is not None:
        explicit_wpm = _safe_float(explicit, default=None)
        if explicit_wpm and explicit_wpm > 0:
            source = "explicit voice.wpm"
            if entry:
                source += " (+ cached leading offset/overhead for this voice/rate)"
            return explicit_wpm, cached_leading, cached_overhead, source
        # An explicit voice.wpm <= 0 is the same crash class as a cached
        # zero/negative wpm: it would reach estimate_vo_seconds
        # and either divide by zero or produce a nonsensical estimate. It
        # must still carry cached_leading/cached_overhead --
        # only the RATE is invalid, not the leading-silence/overhead terms.
        return (fallback_wpm, cached_leading, cached_overhead,
                f"{fallback_source} -- voice.wpm invalid")

    cached_wpm = _cached_wpm(entry)
    if cached_wpm is not None:
        return cached_wpm, cached_leading, cached_overhead, "calibration cache"

    if entry is not None:
        # entry exists for this voice/rate but its wpm is missing/invalid --
        # don't crash or silently divide by zero downstream, label it
        # clearly. Still carry that entry's own leading_offset/overhead:
        # only the wpm field in it is unusable.
        return (fallback_wpm, cached_leading, cached_overhead,
                f"{fallback_source} -- cached wpm invalid")

    # No cache entry at all -- the common case (fresh checkout, nothing built
    # yet). cached_leading already fell back to voice.leading_silence (or its
    # 0.2 default) above; return it rather than discarding it.
    return fallback_wpm, cached_leading, cached_overhead, fallback_source


def load_words(path="vo-words.json"):
    """vo-words.json data, or None when it is missing or unreadable."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def director_lengths(cfg, plan, words=None, wpm=115, leading_offset=0.2, per_line_overhead=0.0):
    """(scene lengths, "measured" | "estimated") of a director film, fitted to
    the voice file when it matches this script, else to the word-count
    estimate. Sets each plan entry's fit_duration. Raises ValueError on a fit
    error."""
    items = cfg["scenes"]["sequence"]
    crossfade = float(cfg.get("subs", {}).get("crossfade", "0.6"))
    lines, source = director_lines(cfg, words, wpm, leading_offset, per_line_overhead)
    lengths = say_plan.fit(lines, say_plan.scene_specs(items, crossfade), crossfade)
    for entry, length in zip(plan, lengths):
        entry["fit_duration"] = length
    return lengths, source


def director_lines(cfg, words, wpm, leading_offset, per_line_overhead):
    """(lines, "measured" | "estimated"): the voice file's lines when it matches
    this script, else the word-count estimate."""
    lines = say_plan.measured_lines(cfg, words)
    if lines is not None:
        return lines, "measured"
    return say_plan.estimate_lines(cfg["voiceover"], wpm, leading_offset, per_line_overhead), "estimated"


def print_lint(cfg, lengths, lines, measured):
    crossfade = float(cfg.get("subs", {}).get("crossfade", "0.6"))
    windows = timing_util.scene_ownership(timing_util.scene_spans(lengths, 1.0, crossfade), crossfade)
    target = cfg.get("project", {}).get("target_seconds")
    found = say_plan.lint(cfg["scenes"]["sequence"], lines, [w["end"] - w["start"] for w in windows],
                          float(target) if target else None, measured)
    print("  lint:" if found else "  lint: clean")
    for scene, message in found:
        print(f"    {'film' if scene is None else f'scene {scene + 1}'}: {message}")


def measured_vo(cfg, path="vo-words.json"):
    """(speech_end_seconds, source) from a vo-words.json that matches the
    current voiceover, else None so the caller falls back to the estimate.

    A director film's file must pass say_plan.measured_lines. Otherwise a file
    written by make-vo.py carries script_sha; older files are trusted only
    when their line count matches the voiceover."""
    data = load_words(path)
    if data is None:
        return None
    voiceover = cfg.get("voiceover", [])
    if cfg.get("director"):
        lines = say_plan.measured_lines(cfg, data)
        if lines is None:
            return None
        return timing_util.speech_end_seconds(data), f"measured from {path} ({len(lines)} lines)"
    lines = data.get("lines") or []
    sha = data.get("script_sha")
    if sha:
        if sha != timing_util.voiceover_sha(voiceover):
            return None
        source = f"measured from {path} ({len(lines)} lines)"
    else:
        if len(lines) != len(voiceover):
            return None
        source = f"measured from {path} ({len(lines)} lines, unverified, no script_sha)"
    return timing_util.speech_end_seconds(data), source


def mascot_note_for(entry):
    """Return a short mascot annotation string for a plan entry, or ''."""
    m = entry.get("mascot_plan", {})
    if not m.get("enabled"):
        return ""
    char = m.get("character", "octopus")
    kf = m.get("keyframes")
    if kf:
        return f"  mascot: {char} ({len(kf)} keyframes)"
    emo = m.get("emotion") or f"{m.get('before')}->{m.get('after')}"
    return f"  mascot: {char} ({emo})"


def main():
    if not os.path.exists(CONFIG):
        sys.exit(f"dry-run: missing {CONFIG} -- run apply-brand.py first")
    if not os.path.exists(PLAN):
        sys.exit(f"dry-run: missing {PLAN} -- run plan-scenes.py first")

    cfg = json.load(open(CONFIG, encoding="utf-8"))
    plan = json.load(open(PLAN, encoding="utf-8"))["scenes"]

    subs = cfg.get("subs", {})
    speedup = float(subs.get("speedup", 1.20))
    crossfade = float(subs.get("crossfade", 0.6))
    wpm, leading_offset, per_line_overhead, wpm_source = resolve_wpm(cfg)

    vo_est = timing_util.estimate_vo_seconds(
        cfg.get("voiceover", []), wpm=wpm,
        leading_offset=leading_offset, per_line_overhead=per_line_overhead)
    measured = measured_vo(cfg)
    if measured:
        vo_est, vo_source = measured
    else:
        vo_source = "estimated from word count, no TTS"
    n = len(plan)
    fit_note = None
    if cfg.get("director"):
        words = load_words()
        try:
            lengths, fit_source = director_lengths(cfg, plan, words, wpm, leading_offset, per_line_overhead)
        except ValueError as e:
            print(f"\n  fit: {e}\n")
            return 1
        fit_note = "fit: measured" if fit_source == "measured" else "fit: estimated, no matching voice file"

    print(f"\n  Dry run -- {n} scenes, speedup {speedup}x, crossfade {crossfade}s, "
          f"~{wpm:.0f} wpm ({wpm_source})")
    if fit_note:
        print(f"  {fit_note}")
        lines, _ = director_lines(cfg, words, wpm, leading_offset, per_line_overhead)
        print_lint(cfg, lengths, lines, fit_source == "measured")
    for message in scenery.film_flags(cfg, plan, os.environ.get("DEMO_ROOT", ".")):
        print(f"  film: {message}")
    print()
    print(f"  {'scene':<22} {'type':<16} {'raw dur':>9} {'~final':>9}")
    print(f"  {'-'*22} {'-'*16} {'-'*9} {'-'*9}")

    raws = []
    all_pinned = True
    any_default = False
    for s in plan:
        name = s.get("name", s["id"])
        dur, is_default = scene_duration(s)
        if dur is None:
            all_pinned = False
            raw_s, fin_s = "  (auto)", "        ?"
        else:
            raws.append(dur)
            any_default = any_default or is_default
            raw_s = f"{dur:>7.2f}s" + ("*" if is_default else "")
            fin_s = f"{dur/speedup:>7.2f}s"
        print(f"  {name:<22} {s['type']:<16} {raw_s:>9} {fin_s:>9}{mascot_note_for(s)}")
    if any_default:
        print("  * recorder default length (no `duration:` set)")

    print(f"\n  Voiceover length: {vo_est:.1f}s ({vo_source})")

    if all_pinned and n >= 1:
        video = timing_util.predict_video_seconds(raws, speedup, crossfade)
        ok, msg = timing_util.check_alignment(vo_est, video)
        verdict = "PASS" if ok else "WARN"
        print(f"  Predicted video length:      ~{video:.1f}s")
        print(f"\n  [{verdict}] {msg}\n")
        return 0 if ok else 2

    missing = [s.get("name", s["id"]) for s in plan if scene_duration(s)[0] is None]
    print(f"  Predicted video length:      indeterminate "
          f"({len(missing)} scene(s) without `duration:`: {', '.join(missing)})")
    print("  Tip: add `duration:` to those scenes for deterministic alignment, "
          "or run a full build -- mix-final.sh still gates truncation.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
