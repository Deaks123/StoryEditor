"""Read the first lines of a story's voiceover.txt in several free edge-tts voices, so you can pick one.

    python tools/voice_samples.py Stories/NikolaTesla

Writes Stories/<Name>/voice_samples/<n>_<voice>.mp3 plus ALL_VOICES.mp3 (every sample back to back,
in the same order, with a short gap). Then:  python make_voice.py Stories/<Name> --voice <voice>
"""
import asyncio
import subprocess
import sys
from pathlib import Path

import edge_tts
import imageio_ffmpeg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from make_voice import clean  # noqa: E402

# (voice, rate, pitch) - deep / storyteller candidates first
CANDIDATES = [
    ("en-US-ChristopherNeural", "+0%", "-4Hz"),
    ("en-US-AndrewMultilingualNeural", "-4%", "-3Hz"),
    ("en-US-AndrewNeural", "-4%", "-3Hz"),
    ("en-US-BrianMultilingualNeural", "-4%", "-3Hz"),
    ("en-US-GuyNeural", "-6%", "-5Hz"),
    ("en-US-EricNeural", "-4%", "-4Hz"),
    ("en-GB-RyanNeural", "-4%", "-3Hz"),
    ("en-GB-ThomasNeural", "-4%", "-3Hz"),
]


async def main():
    story = Path(sys.argv[1])
    paras = [p for p in (story / "voiceover.txt").read_text(encoding="utf-8").split("\n\n") if p.strip()]
    text = clean("\n\n".join(paras[:2]))
    out = story / "voice_samples"
    out.mkdir(exist_ok=True)
    files = []
    for i, (voice, rate, pitch) in enumerate(CANDIDATES, 1):
        f = out / f"{i}_{voice}.mp3"
        await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(f))
        files.append(f)
        print(f"{i}. {voice}  (rate {rate}, pitch {pitch})")
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    args, graph = [], ""
    for k, f in enumerate(files):
        args += ["-i", str(f)]
        graph += f"[{k}:a]aresample=24000,apad=pad_dur=1.2[a{k}];"
    graph += "".join(f"[a{k}]" for k in range(len(files))) + f"concat=n={len(files)}:v=0:a=1[a]"
    subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", *args, "-filter_complex", graph,
                    "-map", "[a]", str(out / "ALL_VOICES.mp3")], check=True)
    print(f"\nListen: {out / 'ALL_VOICES.mp3'}")


if __name__ == "__main__":
    asyncio.run(main())
