"""Verify an Output folder: stream specs, loudness, detected cuts vs planned. Usage: python check_output.py PROJECT"""
import json, re, subprocess, sys
from pathlib import Path
import imageio_ffmpeg

ff = imageio_ffmpeg.get_ffmpeg_exe()
out = Path(sys.argv[1]) / "Output"
f = str(out / "Final_Video.mp4")
run = lambda *a: subprocess.run([ff, "-hide_banner", *a], capture_output=True, text=True,
                                encoding="utf-8", errors="replace").stderr

info = run("-i", f)
for line in info.splitlines():
    if "Duration" in line or "Stream" in line:
        print(line.strip())
lu = run("-i", f, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-")
summary = lu[lu.rfind("Summary:"):]
print("Integrated:", re.search(r"I:\s+(-?[\d.]+) LUFS", summary)[1], "LUFS   True peak:",
      re.search(r"Peak:\s+(-?[\d.]+) dBFS", summary)[1], "dBTP")
sc = run("-i", f, "-an", "-vf", "select='gt(scene,0.15)',showinfo", "-f", "null", "-")
found = [round(float(t), 2) for t in re.findall(r"pts_time:([\d.]+)", sc)]
tl = json.loads((out / "timeline.json").read_text(encoding="utf-8"))
planned = [s["out_start"] for s in tl["shots"][1:]]
print("planned cuts:", planned)
print("found cuts:  ", found)
miss = [p for p in planned if not any(abs(p - x) < 0.07 for x in found)]
print("planned cuts not found in video:", miss or "none")
black = run("-i", f, "-an", "-vf", "blackdetect=d=0.1:pix_th=0.05", "-f", "null", "-")
print("black segments:", re.findall(r"black_start:[\d.]+ black_end:[\d.]+", black) or "none")
for s in tl["shots"]:
    print(f"{s['out_start']:6.2f}-{s['out_end']:6.2f}  x{s['speed']:<5} hold {s['hold']:<5} | {s['narration']}")
