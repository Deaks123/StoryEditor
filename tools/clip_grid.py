"""QA sheet for scene clips: one row per clip, frames at 0.5 s, 2 s, 3.5 s, 5 s, 7.5 s.

    python tools/clip_grid.py Stories/<Name> 01 02 03     (no numbers = every clip that is not a still)
Writes Stories/<Name>/_clips_grid.jpg
"""
import sys
from pathlib import Path

import cv2
import numpy as np

story = Path(sys.argv[1])
clips = story / "scene_clips"
nums = sys.argv[2:]
if not nums:
    marker = clips / "_stills.txt"
    stills = set(marker.read_text().split()) if marker.exists() else set()
    nums = [p.stem[-2:] for p in sorted(clips.glob("Scene*.mp4")) if p.stem not in stills]
rows = []
for n in nums:
    cap = cv2.VideoCapture(str(clips / f"Scene{int(n):02d}.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    row = []
    for t in (0.5, 2, 3.5, 5, 7.5):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, f = cap.read()
        f = cv2.resize(f, (180, 320)) if ok else np.zeros((320, 180, 3), np.uint8)
        row.append(f)
    row = np.hstack(row)
    cv2.rectangle(row, (0, 0), (46, 30), (0, 0, 0), -1)
    cv2.putText(row, f"{int(n):02d}", (4, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
    rows.append(row)
out = story / "_clips_grid.jpg"
cv2.imwrite(str(out), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
print(out, len(rows), "clips")
