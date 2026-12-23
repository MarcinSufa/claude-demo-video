#!/usr/bin/env python3
"""delivery.py: encode settings of the files the user receives (small by default).

brand.yaml `output: { quality: high }` brings back the big encode. Clips between build
steps do not come through here: they keep full quality, so a film is compressed once.
delivery.mjs holds the same settings for the Node scripts.

Usage (DEMO_CONFIG, default config.json):
  delivery.py encode <src> <dst>   write the deliverable; never larger than src
  delivery.py args video|audio     ffmpeg arguments, for a shell script
  delivery.py size <file>...       print the sizes
"""
import json
import os
import shutil
import subprocess
import sys

VIDEO = {
    "small": ["-c:v", "libx264", "-preset", "slow", "-crf", "26", "-tune", "stillimage", "-pix_fmt", "yuv420p"],
    "high": ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p"],
}
AUDIO = {"small": ["-c:a", "aac", "-b:a", "128k"], "high": ["-c:a", "aac", "-b:a", "192k"]}


def parse_output(output):
    """Check the brand.yaml `output:` map. Raises ValueError."""
    if not isinstance(output, dict):
        raise ValueError(f"output: must be a map such as {{ quality: high }}, got {output!r}")
    value = output.get("quality", "small")
    if not isinstance(value, str) or value not in VIDEO:
        raise ValueError(f"output.quality: must be one of {', '.join(VIDEO)}, got {value!r}")
    return {"quality": value}


def quality(cfg):
    return parse_output(cfg.get("output", {}))["quality"]


def video_args(q):
    return list(VIDEO[q])


def audio_args(q):
    return list(AUDIO[q])


def print_size(path):
    print(f"  {path}: {os.path.getsize(path) / 1e6:.1f} MB")


def encode(src, dst, q):
    if not os.path.isfile(src):
        sys.exit(f"delivery: missing {src}")
    # Beside dst, so the replace stays on one disk; the suffix tells ffmpeg the format.
    tmp = f"{dst}.{os.getpid()}.tmp{os.path.splitext(dst)[1]}"
    try:
        _write(src, tmp, q)
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    print_size(dst)


def _write(src, dst, q):
    if q == "small":
        r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src,
                            *video_args(q), *audio_args(q), "-movflags", "+faststart", dst],
                           stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            sys.exit(f"delivery: ffmpeg failed on {src}")
    if q == "high" or os.path.getsize(dst) >= os.path.getsize(src):
        shutil.copyfile(src, dst)


def main(argv):
    command, args = (argv[0] if argv else ""), argv[1:]
    if command == "size" and args:
        for path in args:
            print_size(path)
        return
    if (command, len(args)) != ("encode", 2) and (command, args) not in (("args", ["video"]), ("args", ["audio"])):
        sys.exit(__doc__)
    with open(os.environ.get("DEMO_CONFIG", "config.json"), encoding="utf-8") as f:
        q = quality(json.load(f))
    if command == "encode":
        encode(args[0], args[1], q)
    else:
        print(*(video_args(q) if args == ["video"] else audio_args(q)), end="")


if __name__ == "__main__":
    main(sys.argv[1:])
