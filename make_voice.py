#!/usr/bin/env python3
"""
make_voice.py - turn a story folder's voiceover.txt into Voice.mp3 with a free Microsoft
neural voice (edge-tts). The script text is sent to Microsoft's speech service.

    python make_voice.py Stories\\NikolaTesla
    python make_voice.py Stories\\NikolaTesla --voice en-GB-RyanNeural --rate -5%
    python make_voice.py --list

Lines starting with # are ignored, as is anything in [square brackets] (stage notes).
Blank lines become a longer pause. Requires: pip install edge-tts
"""
import argparse
import asyncio
import re
import sys
from pathlib import Path

try:
    import edge_tts
except ImportError:
    sys.exit("Install edge-tts first:  pip install edge-tts")

DEFAULT_VOICE = "en-US-ChristopherNeural"   # deep, authoritative storyteller


def clean(text: str) -> str:
    lines = [l for l in text.splitlines() if not l.strip().startswith("#")]
    text = "\n".join(lines)
    text = re.sub(r"\[[^\]]*\]", "", text)          # [pause], [whisper] notes
    text = re.sub(r"[*_`]", "", text)               # markdown leftovers
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    return " ... ".join(p for p in paras if p)      # paragraph break = longer pause


async def list_voices():
    for v in await edge_tts.list_voices():
        if v["Locale"].startswith("en-"):
            tags = ", ".join(v.get("VoiceTag", {}).get("VoicePersonalities", []))
            print(f"{v['ShortName']:34} {v['Gender']:7} {tags}")


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?", help="story folder containing voiceover.txt")
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--rate", default="+0%", help="speed, e.g. -10%% or +5%%")
    ap.add_argument("--pitch", default="-4Hz", help="pitch, e.g. -6Hz")
    ap.add_argument("--list", action="store_true", help="list English voices")
    a = ap.parse_args()
    if a.list:
        return await list_voices()
    if not a.folder:
        ap.error("give a story folder, or --list")
    folder = Path(a.folder)
    src = folder / "voiceover.txt"
    if not src.exists():
        sys.exit(f"No voiceover.txt in {folder}")
    text = clean(src.read_text(encoding="utf-8"))
    out = folder / "Voice.mp3"
    await edge_tts.Communicate(text, a.voice, rate=a.rate, pitch=a.pitch).save(str(out))
    words = len(text.split())
    print(f"Wrote {out}  ({words} words, voice {a.voice}, rate {a.rate}, pitch {a.pitch})")


if __name__ == "__main__":
    asyncio.run(main())
