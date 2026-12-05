"""Free animation: fill missing scene clips with a camera move on the still, then lay out an edit.

    python tools/still_clips.py Stories/<Name>            make stills for missing scenes + _build/
    python tools/still_clips.py Stories/<Name> --redo 07  remake one still clip (e.g. after a new image)
    python tools/still_clips.py Stories/<Name> --only-build

For every images/SceneNN.png with no scene_clips/SceneNN.mp4 (a real Veo clip), it renders
scene_clips/SceneNN.mp4: 8 s, 720x1280, 24 fps, silent audio, with a smooth eased camera move picked
from that scene's "Camera:" line in 04_seedance.md (push-in, pull-back, tilt up/down, pan/track/arc,
static = slow drift). If tools/models/depth_anything_v2_small.onnx exists the move is 2.5D (depth
parallax + dust motes, tools/depth_move.py); --flat forces the old plain zoom/pan. --redo-stills
re-renders every still. Veo clips are never touched.
Motion layers (tools/motion_layers.py) animate parts of each picture too: fire, smoke, sky, water,
glow, stars, breathing, embers, snow, rain, bubbles, flash. Tags come from Stories/<Name>/motion.txt
("07 | fire smoke embers") or are guessed from the scene prompt; --no-motion turns them off.

Then it builds Stories/<Name>/_build/ with Clip1..ClipN (one per scene, Veo or still), Voice.mp3 and
anchors.txt, ready for:  python story_editor.py Stories/<Name>/_build --shots-per-clip 1
"""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import depth_move  # noqa: E402  free 2.5D parallax (tools/models/depth_anything_v2_small.onnx)
import motion_layers  # noqa: E402  fire / smoke / sky / breathing ... inside the picture

import os as _os
W, H = (1280, 720) if _os.environ.get("STORY_ASPECT") == "16:9" else (720, 1280)
FPS, SECONDS = 24, int(_os.environ.get("STILL_SECONDS", "3"))   # Shorts scenes are ~2-2.6 s; long-form sets STILL_SECONDS
FF = imageio_ffmpeg.get_ffmpeg_exe()


def camera_lines(folder: Path) -> dict[int, str]:
    src = folder / "04_seedance.md"
    if not src.exists():
        return {}
    out = {}
    for m in re.finditer(r"^SCENE (\d+):.*?Camera:\s*([^.]+)\.", src.read_text(encoding="utf-8"), re.M):
        out[int(m[1])] = m[2].lower()
    return out


VARIETY = ["push", "right", "pull", "up", "left", "push", "down", "drift"]


def pick_move(camera: str, n: int) -> str:
    c = camera or ""
    if not c:                                   # no camera note: vary it so no two cuts in a row match
        return VARIETY[(n - 1) % len(VARIETY)]
    if "pull-back" in c or "pull back" in c or "pulls back" in c:
        return "pull"
    if "tilt" in c and "up" in c:
        return "up"
    if "tilt" in c and "down" in c:
        return "down"
    if re.search(r"\b(pan|track|arc|lateral)\b", c):
        return "right" if n % 2 else "left"
    if "static" in c or "rack focus" in c:
        return "drift"
    return "push"


def ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def boxes(move: str, iw: int, ih: int, frames: int):
    """Yield crop boxes (x, y, w, h) in source pixels, keeping 9:16."""
    base_w = min(iw, ih * W / H)
    base_h = base_w * H / W
    for i in range(frames):
        t = ease(i / (frames - 1))
        if move == "push":
            z = 1.0 + 0.14 * t
        elif move == "pull":
            z = 1.14 - 0.14 * t
        elif move == "drift":
            z = 1.0 + 0.05 * t
        else:
            z = 1.14
        z = max(z, 1.0)
        w, h = base_w / z, base_h / z
        cx, cy = iw / 2, ih / 2
        if move in ("push", "drift"):
            cy = ih / 2 - (ih - h) * 0.06 * t          # lean slightly toward faces / horizon
        span_x, span_y = (iw - w) / 2, (ih - h) / 2
        if move == "up":
            cy = ih / 2 + span_y * (0.9 - 1.8 * t)
        elif move == "down":
            cy = ih / 2 - span_y * (0.9 - 1.8 * t)
        elif move == "right":
            cx = iw / 2 - span_x * (0.9 - 1.8 * t)
        elif move == "left":
            cx = iw / 2 + span_x * (0.9 - 1.8 * t)
        x = min(max(cx - w / 2, 0), iw - w)
        y = min(max(cy - h / 2, 0), ih - h)
        yield x, y, w, h


def render(img_path: Path, out: Path, move: str):
    src = Image.open(img_path).convert("RGB")
    frames = FPS * SECONDS
    cmd = [FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
           "-shortest", "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for x, y, w, h in boxes(move, *src.size, frames):
        frame = src.resize((W, H), Image.LANCZOS, box=(x, y, x + w, y + h))
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit(f"ffmpeg failed on {img_path.name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--redo", nargs="*", default=[], help="scene numbers to re-render as stills")
    ap.add_argument("--only-build", action="store_true")
    ap.add_argument("--redo-stills", action="store_true", help="re-render every still clip (not Veo)")
    ap.add_argument("--flat", action="store_true", help="plain zoom/pan instead of 2.5D depth parallax")
    ap.add_argument("--no-motion", action="store_true",
                    help="camera move only, no motion layers (fire, smoke, sky, breathing ...)")
    a = ap.parse_args()
    use_depth = not a.flat and depth_move.available()
    folder = Path(a.folder)
    clips = folder / "scene_clips"
    clips.mkdir(exist_ok=True)
    marker = clips / "_stills.txt"          # remembers which clips are stills (safe to redo)
    stills = set(marker.read_text().split()) if marker.exists() else set()
    images = sorted(folder.glob("images/Scene*.png"))
    if not images:
        sys.exit(f"No images/SceneNN.png in {folder}")
    cams = camera_lines(folder)
    tags = {} if a.no_motion else motion_layers.scene_tags(folder)
    redo = {int(n) for n in a.redo}
    if a.redo_stills:
        redo |= {int(re.search(r"\d+", s)[0]) for s in stills}

    kinds = {}
    for img in images:
        n = int(re.search(r"\d+", img.stem)[0])
        out = clips / f"Scene{n:02d}.mp4"
        if not a.only_build and (not out.exists() or n in redo):
            if out.exists() and out.stem not in stills:
                print(f"Scene{n:02d}: skipping --redo, that is a Veo clip")
            else:
                move = pick_move(cams.get(n, ""), n)
                part = out.with_name(out.stem + "_part.mp4")   # an interrupted render never
                if use_depth:                                   # leaves a broken SceneNN.mp4
                    depth_move.render(img, part, move, tags=tags.get(n, []))
                else:
                    render(img, part, move)
                part.replace(out)
                stills.add(out.stem)
                marker.write_text("\n".join(sorted(stills)))
                kind = "2.5D depth" if use_depth else "flat"
                layers = " ".join(tags.get(n, [])) if use_depth else ""
                print(f"Scene{n:02d}: still ({kind}), {move}  [{layers or 'no motion layers'}]"
                      f"  ({cams.get(n, 'no camera line')})")
        kinds[n] = "still" if out.stem in stills else "veo"
    marker.write_text("\n".join(sorted(stills)))

    build = folder / "_build"
    if build.exists():
        for f in build.glob("Clip*.mp4"):
            f.unlink()
    build.mkdir(exist_ok=True)
    for i, n in enumerate(sorted(kinds), 1):
        shutil.copy2(clips / f"Scene{n:02d}.mp4", build / f"Clip{i}.mp4")
    for name in ("Voice.mp3", "anchors.txt", "captions_fix.txt", "hook.txt", "music.wav",
                 "music.mp3", "sfx.txt"):
        if (folder / name).exists():
            shutil.copy2(folder / name, build / name)
        elif (build / name).exists():
            (build / name).unlink()
    veo = sorted(n for n, k in kinds.items() if k == "veo")
    print(f"\n_build ready: {len(kinds)} clips ({len(veo)} Veo: {veo}, {len(kinds) - len(veo)} stills)")
    print(f"next: python story_editor.py {build} --shots-per-clip 1")


if __name__ == "__main__":
    main()
