"""Generates voiceover MP3 + word-level timing JSON.

Providers (voice.provider in brand.yaml):
  edge-tts    (default): Microsoft Edge TTS, streaming WordBoundary events, free, no API key.
  elevenlabs  ElevenLabs with-timestamps API, paid, per-line content-addressed
              cache. Every uncached line must be pre-approved by spend-gate.py
              (see .spend-approved.json / SKILL.md Cost-gate protocol); this
              script never computes or prints its own approval code.

Both providers return the same segment shape (path, text, pause_after, scene,
words with offset_sec/duration_sec), so a director film (say: lines bound to
scenes) gets the same vo-words.json from either one.

Outputs:
  vo.mp3              concatenated audio
  vo-words.json       word timing for captions and the director fit (per-word abs start + duration)
"""
import asyncio
import json
import os
import re
import subprocess
import sys

import elevenlabs_api
import say_plan
import timing_util
import vo_audio
# `edge_tts` is imported lazily, only inside gen_segments_edge(): importing it
# here would require it even for provider=elevenlabs, which has no use for it.

# Config-driven: read voice + voiceover from .build/config.json
CONFIG_PATH = os.environ.get("DEMO_CONFIG", ".build/config.json")
if not os.path.exists(CONFIG_PATH):
    raise SystemExit(f"Missing {CONFIG_PATH}: run python scripts/apply-brand.py first")
with open(CONFIG_PATH, encoding="utf-8") as _f:
    _cfg = json.load(_f)

_voice = _cfg.get("voice", {})
PROVIDER = _voice.get("provider", "edge-tts")
VOICE = _voice.get("voice_id", "en-US-AndrewNeural")
RATE = _voice.get("rate", "+0%")
LEADING_OFFSET_SEC = float(_voice.get("leading_silence", 0.2))

# Pronunciation map: respell brand terms for the TTS voice (e.g. a Polish voice
# reads "Asistel" as "A-si-stel"; respell to "Assystel" for English-ish sound).
# Captions still show the ORIGINAL spelling: we reverse-map the spoken token back.
# Shared by both providers.
PRONOUNCE = {str(k): str(v) for k, v in (_voice.get("pronounce") or {}).items()}
PRONOUNCE_REV = {v.lower(): k for k, v in PRONOUNCE.items()}


def apply_pronounce(text):
    """Replace whole-word brand terms with their respellings for TTS."""
    out = text
    for original, spoken in PRONOUNCE.items():
        out = re.sub(rf"\b{re.escape(original)}\b", spoken, out)
    return out


def display_word(token):
    """Map a spoken token back to its original spelling for captions."""
    m = re.match(r"^(.*?)([.,!?:;]*)$", token)
    core, punct = m.group(1), m.group(2)
    if core.lower() in PRONOUNCE_REV:
        return PRONOUNCE_REV[core.lower()] + punct
    return token


# voiceover: list of {text, pause_after[, scene]}; an empty text is a pause only
VOICEOVER = _cfg.get("voiceover", [])
SCRIPT = [(item["text"], float(item.get("pause_after", 0.5)), item.get("scene"))
          for item in VOICEOVER]
if not SCRIPT:
    raise SystemExit("config.json has no `voiceover` lines: edit brand.yaml")

WORK = ".vo"
os.makedirs(WORK, exist_ok=True)


def get_duration(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path,
    ])
    return float(out.decode().strip())


def _segment(path, text, pause, scene, words):
    return {"path": path, "text": text, "pause_after": pause, "scene": scene, "words": words}


def _pause_only(i, text, pause, scene):
    print(f"  seg {i:02d}: pause {pause:.2f}s")
    return _segment(None, text, pause, scene, [])


# edge-tts provider
EDGE_PARALLEL = 4
EDGE_ATTEMPTS = 12


async def _edge_line(edge_tts, slots, i, text, pause, scene):
    """One voiced line. The service at times answers a valid request with no
    audio; the same request usually works a second later."""
    path = f"{WORK}/seg_{i:02d}.mp3"
    async with slots:
        for attempt in range(1, EDGE_ATTEMPTS + 1):
            comm = edge_tts.Communicate(apply_pronounce(text), VOICE, rate=RATE, boundary="WordBoundary")
            audio, words = b"", []
            try:
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        audio += chunk["data"]
                    elif chunk["type"] == "WordBoundary":
                        words.append({
                            "text": display_word(chunk["text"]),   # caption shows original spelling
                            "offset_sec": chunk["offset"] / 10_000_000,
                            "duration_sec": chunk["duration"] / 10_000_000,
                        })
                break
            except edge_tts.exceptions.NoAudioReceived:
                if attempt == EDGE_ATTEMPTS:
                    raise
                print(f"  seg {i:02d}: no audio from the service, attempt {attempt + 1}", flush=True)
                await asyncio.sleep(1)
    with open(path, "wb") as f:
        f.write(audio)
    print(f"  seg {i:02d}: {len(words)} words - {text[:55]}", flush=True)
    return _segment(path, text, pause, scene, words)


async def gen_segments_edge():
    """Voice the lines a few at a time; the result keeps the script order."""
    import edge_tts

    slots = asyncio.Semaphore(EDGE_PARALLEL)

    async def one(i, text, pause, scene):
        if not text.strip():
            return _pause_only(i, text, pause, scene)
        return await _edge_line(edge_tts, slots, i, text, pause, scene)

    return list(await asyncio.gather(*(one(i, *line) for i, line in enumerate(SCRIPT))))


APPROVAL_RECORD = ".spend-approved.json"


def _load_approval():
    """spend-gate.py's .spend-approved.json, written on a passing `check`:
    the single source of truth for what's approved. Never computed or
    regenerated here."""
    if not os.path.exists(APPROVAL_RECORD):
        return None
    try:
        with open(APPROVAL_RECORD, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# elevenlabs provider
def _cached(p):
    return os.path.exists(p["audio_path"]) and os.path.exists(p["json_path"])


def _pay_for_line(root, key, voice_cfg, p):
    """One paid request. Whatever happens after it is sent, the ledger gets its
    line; only sound that plays, with word times, reaches the cache."""
    record = {"kind": "tts", "cache_key": p["cache_key"], "characters": len(p["spoken"]),
              "status": "unknown", "character_cost": "unknown"}
    tmp_audio = p["audio_path"] + ".tmp"
    try:
        audio, alignment, headers = elevenlabs_api.tts_request(key, voice_cfg, p["spoken"])
        record["character_cost"] = elevenlabs_api.character_cost(headers)
        with open(tmp_audio, "wb") as f:
            f.write(audio)
        try:
            elevenlabs_api.alignment_to_words(alignment)
            get_duration(tmp_audio)
        except (ValueError, TypeError, subprocess.CalledProcessError):
            record["status"] = "unusable"
            rejected = os.path.join(os.path.dirname(p["audio_path"]), "rejected")
            os.makedirs(rejected, exist_ok=True)
            kept = os.path.join(rejected, os.path.basename(p["audio_path"]))
            os.replace(tmp_audio, kept)
            sys.exit(f"elevenlabs sent no word times or no playable sound for: {p['text'][:55]!r} "
                     f"(kept in {kept}). It was billed; a new try needs a new approval.")
        tmp_json = p["json_path"] + ".tmp"
        with open(tmp_json, "w", encoding="utf-8") as f:
            json.dump({"alignment": alignment, "character_cost": record["character_cost"]}, f)
        os.replace(tmp_audio, p["audio_path"])
        os.replace(tmp_json, p["json_path"])
        record["status"] = "success"
    except elevenlabs_api.ElevenLabsError as e:
        if not e.maybe_billed:
            record = None
        sys.exit(f"elevenlabs voice request failed: {e}"
                 + (" It may have been billed: check your ElevenLabs usage before a new approval."
                    if e.maybe_billed else ""))
    finally:
        if record:
            elevenlabs_api.ledger_append(root, record)
            if record["status"] != "success" and os.path.exists(APPROVAL_RECORD):
                os.remove(APPROVAL_RECORD)


def gen_segments_elevenlabs():
    root = os.environ.get("DEMO_ROOT", "..")

    if _voice.get("rate"):
        print("WARNING: voice.rate is ignored for provider=elevenlabs (edge-tts only)")

    cache_dir = os.path.join(root, ".tts-cache", "elevenlabs")
    os.makedirs(cache_dir, exist_ok=True)

    voice_cfg = {k: v for k, v in _voice.items()
                 if k in ("voice_id", "model_id", "output_format", "language_code", "settings")}

    planned = []
    for text, pause, scene in SCRIPT:
        if not text.strip():
            planned.append({"text": text, "pause": pause, "scene": scene, "pause_only": True})
            continue
        spoken = apply_pronounce(text)
        cache_key = elevenlabs_api.tts_cache_key(voice_cfg, spoken)
        planned.append({"text": text, "pause": pause, "scene": scene, "pause_only": False,
                        "spoken": spoken, "cache_key": cache_key,
                        "audio_path": os.path.join(cache_dir, f"{cache_key}.mp3"),
                        "json_path": os.path.join(cache_dir, f"{cache_key}.json")})

    # Approval is checked BEFORE the key: an uncached line unapproved must
    # exit 4 whether or not a key exists (an unapproved request can never be
    # attempted, so a missing key isn't the reason it's refused).
    uncached = [p for p in planned if not p["pause_only"] and not _cached(p)]
    if uncached:
        approved = _load_approval()
        # An approval only covers the EXACT voiceover it was computed against:
        # a script edited after `spend-gate check` must never ride the old one.
        if approved is not None:
            live_sha = timing_util.voiceover_sha(VOICEOVER)
            if approved.get("voiceover_sha") != live_sha:
                print(
                    "voiceover changed since the spend-gate approval (voiceover_sha "
                    "mismatch) - run spend-gate again (see SKILL.md Cost-gate "
                    "protocol). No network call made.", file=sys.stderr)
                sys.exit(4)
        approved_keys = set((approved or {}).get("tts_keys") or [])
        missing = [p for p in uncached if p["cache_key"] not in approved_keys]
        if missing:
            print(
                f"{len(missing)} uncached elevenlabs TTS line(s) are not in the approved "
                "spend record - run spend-gate first (see SKILL.md Cost-gate protocol). "
                "No network call made.", file=sys.stderr)
            sys.exit(4)

    key = None
    if uncached:
        key = elevenlabs_api.load_key(root=root)
        if not key:
            print(
                "voice.provider=elevenlabs but no API key found - set ELEVENLABS_API_KEY "
                "or DEMO_ELEVENLABS_ENV_FILE (or a key file at the project root)", file=sys.stderr)
            sys.exit(3)

    segments = []
    for i, p in enumerate(planned):
        if p["pause_only"]:
            segments.append(_pause_only(i, p["text"], p["pause"], p["scene"]))
            continue
        cached = _cached(p)
        if not cached:
            _pay_for_line(root, key, voice_cfg, p)
        with open(p["json_path"], encoding="utf-8") as f:
            sidecar = json.load(f)
        try:
            words_raw = elevenlabs_api.alignment_to_words(sidecar.get("alignment"))
        except (ValueError, TypeError):
            sys.exit(f"the cached voice line {p['text'][:55]!r} has no word times: delete "
                     f"{p['json_path']} to order it again (paid)")
        words = [{"text": display_word(w["text"]), "offset_sec": w["offset_sec"],
                  "duration_sec": w["duration_sec"]} for w in words_raw]
        segments.append(_segment(p["audio_path"], p["text"], p["pause"], p["scene"], words))
        print(f"  seg {i:02d}: {len(words)} words {'(cached) ' if cached else ''}- {p['text'][:55]}")
    return segments


def main():
    print(f"[1/3] Generating {len(SCRIPT)} segments via {PROVIDER}"
          + (f" ({VOICE})" if PROVIDER == "edge-tts" else ""))
    if PROVIDER == "edge-tts":
        segments = asyncio.run(gen_segments_edge())
    elif PROVIDER == "elevenlabs":
        segments = gen_segments_elevenlabs()
    else:
        sys.exit(f"Unknown voice.provider '{PROVIDER}' - use edge-tts or elevenlabs")
    missing = say_plan.missing_word_times(VOICEOVER, [len(seg["words"]) for seg in segments])
    if missing:
        sys.exit("\n".join(missing))

    print("[2/3] Concatenating with pacing pauses")
    vo_audio.concat_with_pauses(
        [(seg["path"], seg["pause_after"]) for seg in segments], "vo.mp3")

    print(f"[3/3] Computing absolute word timings (offset by {LEADING_OFFSET_SEC}s for mix delay)")
    cursor = LEADING_OFFSET_SEC
    all_lines = []
    seg_durs = []  # aligned 1:1 with all_lines (segments with no words are skipped)
    for seg in segments:
        seg_dur = get_duration(seg["path"]) if seg["path"] else 0.0
        line_words = []
        for w in seg["words"]:
            line_words.append({
                "text": w["text"],
                "start": round(cursor + w["offset_sec"], 4),
                "duration": round(w["duration_sec"], 4),
            })
        if line_words:
            line = {
                "text": seg["text"],
                "line_start": line_words[0]["start"],
                "line_end": round(line_words[-1]["start"] + line_words[-1]["duration"], 4),
                "words": line_words,
            }
            if seg["scene"] is not None:
                line["scene"] = seg["scene"]
            all_lines.append(line)
            seg_durs.append(seg_dur)
        cursor += seg_dur + seg["pause_after"]

    vo_dur = get_duration("vo.mp3")
    track = cursor - LEADING_OFFSET_SEC
    if _cfg.get("director") and abs(vo_dur - track) > 0.1:
        sys.exit(f"voice track is {vo_dur:.2f} s, word times assume {track:.2f} s")

    words_data = {"leading_offset": LEADING_OFFSET_SEC,
                  "script_sha": timing_util.voiceover_sha(VOICEOVER),
                  "timing_sha": say_plan.timing_sha(VOICEOVER, _voice),
                  "lines": all_lines}
    with open("vo-words.json", "w") as f:
        json.dump(words_data, f, indent=2)

    word_count = sum(len(line["words"]) for line in all_lines)
    print(f"\nDone -> vo.mp3 ({vo_dur:.1f}s) + vo-words.json ({word_count} words, {len(all_lines)} lines)")

    # Self-calibration: this run just told us, for real, how fast this exact
    # voice speaks. Cache it keyed on timing_util.calibration_key() (verbatim per
    # provider, voice and rate/model, no rate-neutral extrapolation) so the NEXT
    # `--plan` on this project uses a measured rate instead of the 115 wpm default.
    spoken = [seg for seg in segments if seg["path"]]
    internal_pauses = [seg["pause_after"] for seg in spoken[:-1]]
    measured = timing_util.measure_voice_rate(words_data, internal_pauses, seg_durs)
    cache_path = "vo-calibration.json"
    try:
        cache = json.load(open(cache_path, encoding="utf-8")) if os.path.exists(cache_path) else {}
    except (OSError, ValueError):
        cache = {}
    cal_key = timing_util.calibration_key(_voice)
    cache[cal_key] = measured
    with open(cache_path, "w") as f:
        json.dump(cache, f, indent=2)
    print(f"  calibration: {cal_key} measured ~{measured['wpm']:.0f} wpm "
          f"(per-line overhead {measured['per_line_overhead']:.2f}s) -> {cache_path}")
    for line in timing_util.calibration_paste_lines(measured):
        print(line)


if __name__ == "__main__":
    main()
