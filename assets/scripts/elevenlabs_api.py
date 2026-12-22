"""elevenlabs_api.py -- ElevenLabs TTS/music HTTP client (stdlib only).

Pure functions (load_key, redact, alignment_to_words, tts_cache_key,
approval_code) have no side effects beyond the documented key lookup;
tts_request/music_request, the ledger and the track map are the I/O boundary. Callers
(make-vo.py, make-music-elevenlabs.py, spend-gate.py) own all caching and
approval-gating -- this module only talks to the API and never persists a key.
"""
import base64
import hashlib
import http.client
import json
import os
import re
import urllib.error
import urllib.request

API_BASE = "https://api.elevenlabs.io"

_KEY_LINE = re.compile(r"^\s*(?:export\s+)?ELEVENLABS_API_KEY\s*=\s*(.*?)\s*$")


_SENDABLE_KEY = re.compile(r"[\x21-\x7e]+")


class ElevenLabsError(Exception):
    """`maybe_billed`: the request reached the API, so it may have been charged."""

    def __init__(self, message, maybe_billed=False):
        super().__init__(message)
        self.maybe_billed = maybe_billed


def _strip_quotes(v):
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def _key_from_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return None
    for line in lines:
        m = _KEY_LINE.match(line.rstrip("\n"))
        if m:
            return _strip_quotes(m.group(1)).strip()
    return None


def load_key(env=None, root="."):
    env = os.environ if env is None else env
    direct = (env.get("ELEVENLABS_API_KEY") or "").strip()
    if direct:
        return direct
    configured = env.get("DEMO_ELEVENLABS_ENV_FILE")
    if configured:
        return _key_from_file(configured)
    return _key_from_file(os.path.join(root, ".env"))


def redact(text, key):
    if not key:
        return text
    return text.replace(key, "<redacted>")


def character_cost(headers):
    """Case-insensitive lookup of the character-cost header.

    HTTP headers should be case-insensitive. When dict(resp.getheaders()) converts
    response headers to a dict, the case depends on what the server sends. This helper
    checks both the documented "character-cost" and legacy "xi-character-cost" spellings,
    returning "unknown" if neither is found.
    """
    if not headers:
        return "unknown"
    # Try exact lookups for both documented and legacy variants
    for key in ("character-cost", "xi-character-cost"):
        if key in headers:
            return headers[key]
    # Try case-insensitive lookup
    headers_lower = {k.lower(): v for k, v in headers.items()}
    for key in ("character-cost", "xi-character-cost"):
        if key in headers_lower:
            return headers_lower[key]
    return "unknown"


def alignment_to_words(alignment):
    chars = alignment.get("characters") if isinstance(alignment, dict) else None
    starts = alignment.get("character_start_times_seconds") if isinstance(alignment, dict) else None
    ends = alignment.get("character_end_times_seconds") if isinstance(alignment, dict) else None
    if not chars or not starts or not ends or not (len(chars) == len(starts) == len(ends)):
        raise ValueError(
            "alignment_to_words: characters/character_start_times_seconds/"
            "character_end_times_seconds must be non-empty and equal length")

    tokens = []
    cur_text, cur_start, cur_end = [], None, None
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if cur_text:
                tokens.append(("".join(cur_text), cur_start, cur_end))
                cur_text, cur_start = [], None
            continue
        if cur_start is None:
            cur_start = s
        cur_text.append(ch)
        cur_end = e
    if cur_text:
        tokens.append(("".join(cur_text), cur_start, cur_end))

    words, ends_list = [], []
    for text, start, end in tokens:
        is_punct = not any(c.isalnum() for c in text)
        if is_punct and words:
            words[-1]["text"] += text
            ends_list[-1] = end
        else:
            words.append({"text": text, "offset_sec": start})
            ends_list.append(end)
    for w, e in zip(words, ends_list):
        w["duration_sec"] = e - w["offset_sec"]
    return words


def tts_cache_key(voice_cfg, spoken_text):
    payload = {
        "provider": "elevenlabs",
        "voice_id": voice_cfg.get("voice_id"),
        "model_id": voice_cfg.get("model_id", "eleven_multilingual_v2"),
        "output_format": voice_cfg.get("output_format", "mp3_44100_128"),
        "language_code": voice_cfg.get("language_code"),
        "settings": voice_cfg.get("settings", {}),
        "text": spoken_text,
    }
    canonical = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _post(url, key, body, timeout):
    # urllib would quote the whole header value, key included, in its own error.
    if not _SENDABLE_KEY.fullmatch(key):
        raise ElevenLabsError("the ElevenLabs API key holds a space, a line end or a "
                              "non-ASCII character: copy it again. No network call made.")
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST",
        headers={"xi-api-key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(), dict(resp.getheaders())
    except urllib.error.HTTPError as e:
        try:
            body_bytes = e.read()
        except Exception:
            body_bytes = b""
        detail = redact(body_bytes.decode("utf-8", "replace"), key)[:300]
        raise ElevenLabsError(f"HTTP {e.code}: {detail}", maybe_billed=e.code >= 500) from None
    except urllib.error.URLError as e:
        raise ElevenLabsError(redact(str(e), key)) from None
    except (OSError, http.client.HTTPException) as e:
        raise ElevenLabsError(f"the answer was lost: {redact(repr(e), key)}", maybe_billed=True) from None


def tts_request(key, voice_cfg, spoken_text, timeout=60):
    voice_id = voice_cfg["voice_id"]
    model_id = voice_cfg.get("model_id", "eleven_multilingual_v2")
    output_format = voice_cfg.get("output_format", "mp3_44100_128")
    language_code = voice_cfg.get("language_code")
    settings = voice_cfg.get("settings") or {}
    body = {"text": spoken_text, "model_id": model_id}
    if settings:
        body["voice_settings"] = settings
    if language_code:
        body["language_code"] = language_code
    url = f"{API_BASE}/v1/text-to-speech/{voice_id}/with-timestamps?output_format={output_format}"
    raw, headers = _post(url, key, body, timeout)
    try:
        payload = json.loads(raw.decode("utf-8"))
        return base64.b64decode(payload["audio_base64"], validate=True), payload.get("alignment"), headers
    except (ValueError, KeyError, TypeError) as e:
        raise ElevenLabsError(f"unreadable answer ({type(e).__name__})", maybe_billed=True) from None


def music_request(key, composition_plan, model_id="music_v1",
                   output_format="mp3_44100_192", seed=None, timeout=300):
    body = {"composition_plan": composition_plan, "model_id": model_id}
    if seed is not None:
        body["seed"] = seed
    url = f"{API_BASE}/v1/music?output_format={output_format}"
    return _post(url, key, body, timeout)


def approval_code(uncached_keys, music_key, paid_requests=0):
    """`paid_requests` (ledger_lines) makes a code good for one order: the first
    request it pays for changes the code."""
    keys = sorted(set(uncached_keys or []))
    blob = "\n".join(keys) + "\nmusic:" + (music_key or "") + f"\npaid:{paid_requests}"
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:8]


def ledger_lines(root):
    try:
        with open(os.path.join(root, ".spend-ledger.jsonl"), encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
    except FileNotFoundError:
        return 0


def ledger_append(root, record):
    path = os.path.join(root, ".spend-ledger.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, sort_keys=True) + "\n")


def _track_map_path(root):
    return os.path.join(root, ".music-cache", "elevenlabs", "requests.json")


def track_map(root):
    """{music_plan.request_sha: cache key} of the tracks already composed."""
    try:
        with open(_track_map_path(root), encoding="utf-8") as f:
            tracks = json.load(f)
    except (OSError, ValueError):
        return {}
    return tracks if isinstance(tracks, dict) else {}


def save_track_map(root, tracks):
    path = _track_map_path(root)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(tracks, f, indent=2, sort_keys=True)
    os.replace(path + ".tmp", path)
