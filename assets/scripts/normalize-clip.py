"""normalize-clip.py -- pin a scene clip to an exact duration (P0-3).

browser_capture / VHS clip lengths jitter run-to-run, which makes VO<->video
alignment a guessing game. When a scene declares `duration:`, build-scenes.sh
calls this to trim (if long) or freeze-frame pad (if short) to EXACTLY that.

  python normalize-clip.py <clip.mp4> <target_seconds> [--mode trim|speed]

--mode trim (default) trims or freeze-pads; --mode speed retimes the whole clip
to the target length (a director film's screen recording fitted to its line).

decide_normalization() is the pure, unit-tested core; main() is ffprobe/ffmpeg glue.
"""
import argparse
import os
import subprocess
import sys

SPEED_RANGE = (0.5, 4.0)
OUT_OF_RANGE_EXIT = 3


def decide_normalization(measured, target, epsilon=0.05):
    """Pick the action to hit `target` seconds from a `measured`-second clip.

    Returns (action, value):
      ("none", target)          when |measured - target| <= epsilon
      ("trim", target)          when measured > target + epsilon  (value = final length)
      ("pad",  target-measured) when measured < target - epsilon  (value = seconds to add)
    """
    if abs(measured - target) <= epsilon:
        return "none", target
    if measured > target:
        return "trim", target
    return "pad", target - measured


def speed_factor(src_seconds, target_seconds):
    factor = src_seconds / target_seconds
    low, high = SPEED_RANGE
    if not low <= factor <= high:
        raise ValueError(f"{src_seconds:.1f} s recording into {target_seconds:.1f} s ({factor:.1f}x), "
                         f"limit {low:.1f}x to {high:.1f}x")
    return factor


def _probe_duration(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path,
    ])
    return float(out.decode().strip())


def _encode(clip, args, tmp):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", clip, *args,
                    "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp], check=True)


def main(argv):
    parser = argparse.ArgumentParser(prog="normalize-clip.py")
    parser.add_argument("clip")
    parser.add_argument("target", type=float)
    parser.add_argument("--mode", choices=("trim", "speed"), default="trim")
    opts = parser.parse_args(argv[1:])
    clip, target = opts.clip, opts.target
    measured = _probe_duration(clip)
    action, value = decide_normalization(measured, target)
    if action == "none":
        print(f"  normalize {clip}: {measured:.2f}s ~= {target:.2f}s (ok)")
        return 0
    tmp = clip + ".norm.mp4"
    if opts.mode == "speed":
        try:
            factor = speed_factor(measured, target)
        except ValueError as e:
            print(e, file=sys.stderr)
            return OUT_OF_RANGE_EXIT
        _encode(clip, ["-vf", f"setpts=PTS/{factor:.6f},fps=30,tpad=stop_mode=clone:stop_duration=1",
                       "-t", f"{target:.3f}", "-an"], tmp)
        print(f"  normalize {clip}: {measured:.2f}s -> retime {factor:.2f}x to {target:.2f}s")
    elif action == "trim":
        _encode(clip, ["-t", f"{value:.3f}"], tmp)
        print(f"  normalize {clip}: {measured:.2f}s -> trim to {target:.2f}s")
    else:  # pad: freeze the last frame for `value` extra seconds
        _encode(clip, ["-vf", f"tpad=stop_mode=clone:stop_duration={value:.3f}"], tmp)
        print(f"  normalize {clip}: {measured:.2f}s -> pad +{value:.2f}s to {target:.2f}s")
    os.replace(tmp, clip)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
