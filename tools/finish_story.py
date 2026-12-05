"""One command from "images done" to a checked, finished video.

    python tools/finish_story.py Stories/<Name>
    python tools/finish_story.py Stories/<Name> --style ink        (extra args go to story_editor.py)

Steps:
  1. tools/still_clips.py  - free camera-move clip for every scene without a Veo clip, then _build/
  2. story_editor.py       - edit _build/ to the voiceover (--shots-per-clip 1)
  3. tools/check_output.py - specs, loudness, cuts vs plan, black frames
  4. contact sheet         - 8 frames across the video -> Output/_strip.jpg
  5. copy                  - Stories/<Name>/Output/Final_Video.mp4
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PY = [sys.executable, "-W", "ignore"]
FF = imageio_ffmpeg.get_ffmpeg_exe()


def step(title, cmd):
    print(f"\n=== {title} ===", flush=True)
    t = time.time()
    if subprocess.run(cmd).returncode:
        sys.exit(f"FAILED at: {title}")
    print(f"({time.time() - t:.0f}s)", flush=True)


def duration(video: Path) -> float:
    err = subprocess.run([FF, "-hide_banner", "-i", str(video)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stderr
    h, m, s = err.split("Duration: ")[1].split(",")[0].split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def contact_sheet(video: Path, out: Path, n=8):
    length = duration(video)
    tiles = []
    for i in range(n):
        t = length * (i + 0.5) / n
        frame = out.with_name(f"_f{i}.jpg")
        subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", "scale=270:-1", str(frame)], check=True)
        tiles.append(Image.open(frame).convert("RGB"))
        frame.unlink()
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * n, h))
    for i, tile in enumerate(tiles):
        sheet.paste(tile, (i * w, 0))
    sheet.save(out, quality=85)
    return length


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    story = Path(sys.argv[1]).resolve()
    extra = sys.argv[2:]
    if not (story / "Voice.mp3").exists():
        sys.exit(f"No Voice.mp3 in {story} - run make_voice.py first")
    build = story / "_build"
    start = time.time()

    step("1/3 scene clips + build", PY + [str(ROOT / "tools" / "still_clips.py"), str(story)])
    step("2/3 edit", PY + [str(ROOT / "story_editor.py"), str(build), "--shots-per-clip", "1", *extra])
    step("3/3 check", PY + [str(ROOT / "tools" / "check_output.py"), str(build)])

    final = build / "Output" / "Final_Video.mp4"
    length = contact_sheet(final, build / "Output" / "_strip.jpg")
    dest = story / "Output"
    dest.mkdir(exist_ok=True)
    shutil.copy2(final, dest / "Final_Video.mp4")
    print(f"\nDONE in {time.time() - start:.0f}s: {dest / 'Final_Video.mp4'}  ({length:.1f}s)")
    print(f"frames: {build / 'Output' / '_strip.jpg'}")


if __name__ == "__main__":
    main()
