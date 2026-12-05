"""Move Flow downloads into a story's images folder as SceneNN.png.

    python tools/import_downloads.py Stories/<Name> 24=Snowy_mountain 25=Two_pilots ...

Each NN=prefix picks the newest *_2K.jpg (or .jpg/.png) in ~/Downloads whose name starts with prefix.
"""
import sys
from pathlib import Path

from PIL import Image

folder = Path(sys.argv[1]) / "images"
folder.mkdir(parents=True, exist_ok=True)
downloads = Path.home() / "Downloads"
for pair in sys.argv[2:]:
    num, prefix = pair.split("=", 1)
    hits = sorted((p for p in downloads.iterdir() if p.name.startswith(prefix) and p.suffix.lower() in (".jpg", ".jpeg", ".png")),
                  key=lambda p: p.stat().st_mtime)
    if not hits:
        print(f"Scene{int(num):02d}: no file starting with {prefix!r}")
        continue
    src = hits[-1]
    dst = folder / f"Scene{int(num):02d}.png"
    with Image.open(src) as im:
        im.convert("RGB").save(dst)
        size = im.size
    src.unlink()
    print(f"Scene{int(num):02d}.png  <- {src.name}  {size[0]}x{size[1]}")
