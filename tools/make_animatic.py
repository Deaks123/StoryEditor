"""Free full-length preview of a story before paying for images and Seedance.

    python tools/make_animatic.py Stories/NikolaTesla            (ink style: captions, whips, film look)
    python tools/make_animatic.py Stories/NikolaTesla --style seedance

Makes one storyboard card per scene from 03_scenes.md, groups them 5 per 15 s clip with a slow
push-in (like the real Seedance clips), copies Voice.mp3, and runs story_editor.py on the result.
Output: Stories/<Name>/_animatic/Output/Final_Video.mp4. Extra arguments go to story_editor.py.
"""
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS, SHOT = 1080, 1920, 30, 3
ROOT = Path(__file__).resolve().parent.parent
FF = imageio_ffmpeg.get_ffmpeg_exe()
FONT_DIR = Path(r"C:\Windows\Fonts")
# muted ink-style palette, alternated so every card change is a clear hard cut
PALETTE = [(222, 205, 170), (58, 74, 104), (196, 140, 92), (92, 70, 58), (160, 172, 160),
           (120, 64, 58), (210, 186, 140), (44, 52, 70)]


def font(name, size):
    try:
        return ImageFont.truetype(str(FONT_DIR / name), size)
    except OSError:
        return ImageFont.load_default()


def parse_scenes(text: str):
    block = text.split("```text", 1)[1].rsplit("```", 1)[0]
    scenes = []
    for part in re.split(r"\n-{3,}\n", block):
        m = re.search(r"SCENE (\d+) — (.+)", part)
        if not m:
            continue
        body = part[m.end():].strip()
        body = body.split("Premium hand-inked")[0]                       # drop style block
        body = re.sub(r"C\d+(?: aged to \d+)? \(([^:]+):[^)]*\)", r"\1", body)  # short names
        sentences = re.split(r"(?<=[.!?])\s+", body.strip())
        scenes.append((int(m[1]), m[2].strip(), " ".join(sentences[:2])))
    return scenes


def card(num, title, desc, out: Path):
    bg = PALETTE[num % len(PALETTE)]
    dark = sum(bg) / 3 < 120
    ink = (240, 228, 200) if dark else (23, 11, 8)
    soft = (200, 186, 160) if dark else (77, 20, 10)
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    # paper grain + vignette
    noise = Image.effect_noise((W // 4, H // 4), 18).resize((W, H)).convert("RGB")
    img = Image.blend(img, noise, 0.06)
    vig = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vig).ellipse((-300, -200, W + 300, H + 200), fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(220))
    img = Image.composite(img, Image.new("RGB", (W, H), tuple(int(c * 0.55) for c in bg)), vig)
    d = ImageDraw.Draw(img)
    d.rectangle((60, 60, W - 60, H - 60), outline=ink, width=4)
    d.rectangle((76, 76, W - 76, H - 76), outline=soft, width=1)
    d.text((W // 2, 170), "ANIMATIC", font=font("georgia.ttf", 34), fill=soft, anchor="mm")
    d.text((W // 2, 420), f"{num:02d}", font=font("georgiab.ttf", 220), fill=ink, anchor="mm")
    y = 600
    for line in textwrap.wrap(title, 18):
        d.text((W // 2, y), line, font=font("georgiab.ttf", 76), fill=ink, anchor="mm")
        y += 92
    y += 50
    d.line((W // 2 - 120, y, W // 2 + 120, y), fill=soft, width=3)
    y += 70
    lines = textwrap.wrap(desc, 34)
    for i, line in enumerate(lines):                   # captions sit around y=1350: stop above them
        if y > 1200 and i < len(lines) - 1:
            d.text((W // 2, y), "…", font=font("georgia.ttf", 44), fill=ink, anchor="mm")
            break
        d.text((W // 2, y), line, font=font("georgia.ttf", 44), fill=ink, anchor="mm")
        y += 58
    img.save(out)


def main():
    story = Path(sys.argv[1]).resolve()
    extra = sys.argv[2:] or ["--style", "ink"]
    out = story / "_animatic"
    if out.exists():
        shutil.rmtree(out)
    (out / "cards").mkdir(parents=True)
    scenes = parse_scenes((story / "03_scenes.md").read_text(encoding="utf-8"))
    print(f"{len(scenes)} scenes")
    for num, title, desc in scenes:
        card(num, title, desc, out / "cards" / f"Scene{num:02d}.png")
    for c, i in enumerate(range(0, len(scenes), 5), 1):
        group = scenes[i:i + 5]
        args, chains = [], []
        for k, (num, _, _) in enumerate(group):
            args += ["-i", str(out / "cards" / f"Scene{num:02d}.png")]
            chains.append(f"[{k}:v]zoompan=z='1+0.0006*on':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'"
                          f":d={SHOT * FPS}:s={W}x{H}:fps={FPS},format=yuv420p[v{k}]")
        graph = ";".join(chains) + ";" + "".join(f"[v{k}]" for k in range(len(group))) \
            + f"concat=n={len(group)}:v=1:a=0[v]"
        subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", *args, "-filter_complex", graph,
                        "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        str(out / f"Clip{c}.mp4")], check=True)
        print(f"  Clip{c}.mp4  scenes {group[0][0]:02d}-{group[-1][0]:02d}")
    shutil.copy(story / "Voice.mp3", out / "Voice.mp3")
    if (story / "anchors.txt").exists():
        shutil.copy(story / "anchors.txt", out / "anchors.txt")
    cmd = [sys.executable, "-W", "ignore", str(ROOT / "story_editor.py"), str(out),
           "--shots-per-clip", "5", "--preset", "veryfast", *extra]
    print("running:", " ".join(cmd[3:]))
    sys.exit(subprocess.run(cmd).returncode)


if __name__ == "__main__":
    main()
