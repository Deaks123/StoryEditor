"""Expand {TOKENS} in a story's *.src.md files using its cast.json, so every character description,
style block and rule block is repeated word-for-word in every prompt.

    python tools/expand_prompts.py Stories/NikolaTesla

cast.json: {"STYLE": "...", "C1": "...", "RULES": "...", ...}. Writes 03_scenes.src.md -> 03_scenes.md etc.
Fails loudly on any unknown {TOKEN}."""
import json
import re
import sys
from pathlib import Path

folder = Path(sys.argv[1])
cast = json.loads((folder / "cast.json").read_text(encoding="utf-8"))
for src in sorted(folder.glob("*.src.md")):
    text = src.read_text(encoding="utf-8")
    unknown = sorted(set(re.findall(r"\{([A-Z][A-Z0-9_]*)\}", text)) - set(cast))
    if unknown:
        sys.exit(f"{src.name}: unknown tokens {unknown}")
    for _ in range(3):  # tokens may contain tokens (e.g. STYLE inside RULES)
        text = re.sub(r"\{([A-Z][A-Z0-9_]*)\}", lambda m: cast.get(m[1], m[0]), text)
    out = folder / src.name.replace(".src.md", ".md")
    out.write_text(text, encoding="utf-8")
    print(f"{src.name} -> {out.name}  ({len(text.split())} words)")
