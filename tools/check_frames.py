"""Report frame count and any timestamp gaps in PROJECT/Output/Final_Video.mp4."""
import re, subprocess, sys
from collections import Counter
from pathlib import Path
import imageio_ffmpeg

f = Path(sys.argv[1]) / "Output" / "Final_Video.mp4"
err = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(f), "-an", "-vf",
                      "showinfo", "-f", "null", "-"], capture_output=True, text=True,
                     encoding="utf-8", errors="replace").stderr
t = [float(x) for x in re.findall(r"pts_time:([\d.]+)", err)]
gaps = Counter(round(b - a, 3) for a, b in zip(t, t[1:]))
print(f"frames {len(t)}  last {t[-1]:.3f}s  spacing {dict(gaps)}")
