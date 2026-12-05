"""Sanity-check a story's expanded prompts.   python tools/check_prompts.py Stories/<Name>

Counts scenes, style blocks, sheet lines, leftover {TOKENS}, and checks every Seedance clip runs
00:00-00:15 in 3 s steps."""
import json
import re
import sys
from pathlib import Path

FENCE = "`" * 3
folder = Path(sys.argv[1])
scenes = (folder / "03_scenes.md").read_text(encoding="utf-8")
motion = (folder / "04_seedance.md").read_text(encoding="utf-8")
block = scenes.split(FENCE + "text", 1)[1].rsplit(FENCE, 1)[0]
parts = [p for p in re.split(r"\n-{3,}\n", block) if "SCENE" in p]
nums = [int(n) for n in re.findall(r"SCENE (\d+) —", block)]
print("scenes:", len(parts), "numbered", nums[0], "to", nums[-1], "in order:", nums == list(range(1, len(nums) + 1)))
cast = folder / "cast.json"
marker = (json.loads(cast.read_text(encoding="utf-8"))["STYLE"][:45] if cast.exists()
          else "Premium hand-inked 2D cinematic animation still")
print("style block in", sum(marker in p for p in parts), "of", len(parts))
with_chars = [p for p in parts if re.search(r"\[(C\d)", p)]
print("sheet line in", sum("character sheets, not frames" in p for p in with_chars), "of", len(with_chars),
      "scenes that attach sheets")
print("leftover tokens:", re.findall(r"\{[A-Z][A-Z0-9_]*\}", scenes + motion) or "none")
print("Veo scene prompts:", len(re.findall(r"^SCENE \d+:", motion, re.M)))
for clip in re.split(r"^### ", motion, flags=re.M)[1:]:
    times = re.findall(r"^SHOT \d+ — 00:(\d\d)–00:(\d\d)", clip, re.M)
    ok = times == [(f"{i:02d}", f"{i + 3:02d}") for i in range(0, 15, 3)]
    print(clip.split("—")[0].strip(), "timestamps ok" if ok else f"BAD {times}")
words = [len(p.split()) for p in parts]
print("words per scene prompt: min", min(words), "max", max(words))
