"""Copy character sheet N (1-based) from 02_characters.md to the clipboard.   python tools/clip_sheet.py Stories/<Name> 1"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

story, n = Path(sys.argv[1]), int(sys.argv[2])
blocks = re.findall(r"```text\n(.+?)\n```", (story / "02_characters.md").read_text(encoding="utf-8"), re.S)
tmp = Path(tempfile.gettempdir()) / "flow_prompt.txt"
tmp.write_text(blocks[n - 1].strip(), encoding="utf-8")
subprocess.run(["powershell", "-NoProfile", "-Command",
                f"Get-Content -Raw -Encoding utf8 '{tmp}' | Set-Clipboard"], check=True)
print(f"sheet {n}: {blocks[n - 1][:60]}...")
