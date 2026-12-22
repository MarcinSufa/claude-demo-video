"""render-blender.py -- render a blender scene's shot script headless into its clip.

Runs inside .build/. Blender renders the shot into an empty temporary folder; the
render counts only when Blender exits 0 and every frame is there and non-empty.
The frames are then encoded to the scene clip and the folder is deleted. Whether a
shot renders again at all is scene_cache.py's decision.

  python render-blender.py --find                               # print Blender's path, or exit 1
  python render-blender.py <scene.json> <out.mp4>               # the whole shot
  python render-blender.py --still <scene.json> <out.jpg> [--pct 25]   # its middle frame

<scene.json> is the plan entry: script, samples, pct and (in a director film) frames.
The kit folder comes from DEMO_BLENDER_KIT.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

FPS = 30
STILL_PCT = 25
WINDOWS_INSTALLS = "C:/Program Files/Blender Foundation/Blender */blender.exe"
MACOS_APP = "/Applications/Blender.app/Contents/MacOS/Blender"
MISSING = "Missing: Blender (winget install BlenderFoundation.Blender, or set BLENDER=/path/to/blender)"


def _version(path):
    return [int(n) for n in re.findall(r"\d+", os.path.basename(os.path.dirname(path)))]


def find_blender(env, which, glob):
    if env.get("BLENDER"):
        return env["BLENDER"]
    on_path = which("blender")
    if on_path:
        return on_path
    installs = glob(WINDOWS_INSTALLS)
    if installs:
        return max(installs, key=_version)
    mac = glob(MACOS_APP)
    return mac[0] if mac else None


def blender_cmd(blender, kit_dir, script, out_dir, frames, pct, samples, stills=None):
    expr = f"import sys; sys.path[:0] = [{kit_dir!r}, {os.path.dirname(script)!r}]"
    cmd = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", expr,
           "-P", script, "--", out_dir, "--pct", str(pct), "--samples", str(samples)]
    if frames is not None:
        cmd += ["--frames", str(frames)]
    if stills:
        cmd += ["--still", ",".join(str(f) for f in stills)]
    return cmd


def middle_frame(frames):
    return max(1, (frames or 1) // 2)


def _written(path):
    return os.path.isfile(path) and os.path.getsize(path) > 0


def missing_frames(out_dir, frames):
    if frames is None:
        numbers = [int(m.group(1)) for m in (re.fullmatch(r"f(\d{4})\.png", n) for n in os.listdir(out_dir)) if m]
        frames = max(numbers, default=1)
    names = (f"f{i:04d}.png" for i in range(1, frames + 1))
    return [n for n in names if not _written(os.path.join(out_dir, n))]


def encode_cmd(frames_dir, fps, out_mp4):
    return ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-framerate", str(fps), "-i", os.path.join(frames_dir, "f%04d.png"),
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", out_mp4]


def _fail(why, output):
    tail = "\n".join(output.splitlines()[-20:])
    print(f"{tail}\nblender: {why}")
    return 1


def _render(blender, entry, out, still, pct, work):
    script = entry["script"]
    if not os.path.isfile(script):
        print(f"blender: shot script not found: {script}")
        return 1
    frames = entry.get("frames")
    stills = [middle_frame(frames)] if still else None
    cmd = blender_cmd(blender, os.environ.get("DEMO_BLENDER_KIT", ""), script, work, frames,
                      pct or (STILL_PCT if still else entry["pct"]), entry["samples"], stills)
    run = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    if run.returncode != 0:
        return _fail(f"exit code {run.returncode} from {os.path.basename(script)}", run.stdout)
    if still:
        frame = os.path.join(work, f"s{stills[0]:04d}.png")
        if not _written(frame):
            return _fail(f"{os.path.basename(script)} wrote no {os.path.basename(frame)}", run.stdout)
        encode = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", frame, "-q:v", "3", out]
    else:
        gaps = missing_frames(work, frames)
        if gaps:
            return _fail(f"{os.path.basename(script)} left out {len(gaps)} frame(s), first {gaps[0]}", run.stdout)
        encode = encode_cmd(work, FPS, out)
    if os.path.dirname(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
    return 0 if subprocess.call(encode) == 0 else _fail(f"ffmpeg could not write {out}", "")


def main(argv):
    ap = argparse.ArgumentParser(description="Render a blender scene's shot script.")
    ap.add_argument("--find", action="store_true", help="print the Blender path, exit 1 when none")
    ap.add_argument("--still", action="store_true", help="render only the middle frame to a jpg")
    ap.add_argument("--pct", type=int, help="resolution percentage (default: the scene's, 25 for --still)")
    ap.add_argument("scene", nargs="?")
    ap.add_argument("out", nargs="?")
    a = ap.parse_args(argv)
    blender = find_blender(os.environ, shutil.which, glob.glob)
    if a.find:
        if not blender:
            return 1
        print(blender)
        return 0
    if not (a.scene and a.out):
        ap.error("needs <scene.json> <out>")
    if not blender:
        print(MISSING)
        return 1
    with open(a.scene, encoding="utf-8") as f:
        entry = json.load(f)
    work = tempfile.mkdtemp(prefix="blender-")
    try:
        return _render(blender, entry, a.out, a.still, a.pct, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
