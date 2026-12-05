"""QA contact sheet of a story's scene images, numbered.   python tools/image_grid.py Stories/<Name>
Writes Stories/<Name>/_grid_all.jpg (5 per row)."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

story = Path(sys.argv[1])
files = sorted(story.glob("images/Scene*.png"))
W, H, COLS = 216, 387, 5
rows = (len(files) + COLS - 1) // COLS
sheet = Image.new("RGB", (W * COLS, H * rows), "black")
font = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 30)
for i, f in enumerate(files):
    im = Image.open(f).convert("RGB").resize((W, H))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 52, 38), fill="black")
    d.text((6, 3), f.stem[-2:], fill="yellow", font=font)
    sheet.paste(im, ((i % COLS) * W, (i // COLS) * H))
out = story / "_grid_all.jpg"
sheet.save(out, quality=88)
print(out, len(files), "images")
