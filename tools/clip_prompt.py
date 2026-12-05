"""Copy one scene's image prompt (or Veo prompt) to the Windows clipboard, for pasting into Flow.

    python tools/clip_prompt.py Stories/<Name> 07          image prompt from 03_scenes.md
    python tools/clip_prompt.py Stories/<Name> 07 --veo    animation prompt from 04_seedance.md

Prints the scene title and which character sheets to attach.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

story, num = Path(sys.argv[1]), int(sys.argv[2])
if "--veo" in sys.argv:
    text = (story / "04_seedance.md").read_text(encoding="utf-8")
    m = re.search(rf"^SCENE {num:02d}: (.+)$", text, re.M)
    prompt, info = m[1].strip(), f"Veo prompt {num:02d}"
else:
    text = (story / "03_scenes.md").read_text(encoding="utf-8")
    m = re.search(rf"^SCENE {num:02d} — (.+?)\s*\[([^\]]*)\]\s*\n(.+?)(?=\n-{{3,}}\n|\n`{{3}})", text, re.M | re.S)
    prompt, info = m[3].strip(), f"Scene {num:02d}: {m[1]}  attach: {m[2]}"
tmp = Path(tempfile.gettempdir()) / "flow_prompt.txt"
tmp.write_text(prompt, encoding="utf-8")
subprocess.run(["powershell", "-NoProfile", "-Command",
                f"Get-Content -Raw -Encoding utf8 '{tmp}' | Set-Clipboard"], check=True)
print(info, f"({len(prompt.split())} words copied)")
