"""Move Flow/Veo video downloads into a story's scene_clips/, named by scene.

    python tools/import_veo.py Stories/<Name> "Emus_sprinting=02" "Gunner_firing=01" ...

Each argument is  <start of the Downloads file name>=<scene number>. The newest matching .mp4 in
~/Downloads is moved to scene_clips/SceneNN.mp4 (replacing a still clip) and the scene is removed
from scene_clips/_stills.txt so it is treated as a real Veo clip from then on.
"""
import shutil
import sys
from pathlib import Path

story = Path(sys.argv[1])
clips = story / "scene_clips"
clips.mkdir(exist_ok=True)
marker = clips / "_stills.txt"
stills = set(marker.read_text().split()) if marker.exists() else set()
downloads = Path.home() / "Downloads"
for arg in sys.argv[2:]:
    prefix, num = arg.rsplit("=", 1)
    found = sorted(downloads.glob(f"{prefix}*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not found:
        print(f"NOT FOUND: {prefix}*.mp4")
        continue
    dest = clips / f"Scene{int(num):02d}.mp4"
    shutil.move(str(found[0]), dest)
    stills.discard(dest.stem)
    print(f"{found[0].name} -> {dest}")
marker.write_text("\n".join(sorted(stills)))
