"""Compare voice takes: length, words that shouldn't be there, and a listening file.

    python tools/compare_voices.py Stories/<Name>

Reads voice_samples/*.wav, transcribes each (faster-whisper), reports duration and any words
that are not in voiceover.txt (e.g. tags read aloud), and writes voice_samples/COMPARE.mp3:
the first 20 s of each take, in alphabetical order, with a short beep between them.
"""
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from faster_whisper import WhisperModel

FF = imageio_ffmpeg.get_ffmpeg_exe()
story = Path(sys.argv[1])
takes = sorted((story / "voice_samples").glob("*.wav"))
script = set(re.findall(r"[a-z']+", (story / "voiceover.txt").read_text(encoding="utf-8").lower()))
model = WhisperModel("small.en", device="cpu", compute_type="int8")

for t in takes:
    segs, info = model.transcribe(str(t), vad_filter=False)
    words = re.findall(r"[a-z']+", " ".join(s.text for s in segs).lower())
    extra = sorted({w for w in words if w not in script})
    print(f"{t.stem:10s} {info.duration:5.1f}s  extra words: {', '.join(extra) or 'none'}")

parts, inputs = [], []
for i, t in enumerate(takes):
    inputs += ["-t", "20", "-i", str(t)]
filters = "".join(f"[{i}:a]aresample=24000,aformat=channel_layouts=mono[a{i}];" for i in range(len(takes)))
beep = f"sine=f=880:d=0.25,aresample=24000,volume=0.2[b];"
seq = "".join(f"[a{i}]" + ("[bb%d]" % i if i < len(takes) - 1 else "") for i in range(len(takes)))
split = f"[b]asplit={max(1, len(takes) - 1)}" + "".join(f"[bb{i}]" for i in range(len(takes) - 1)) + ";"
n = len(takes) * 2 - 1
cmd = [FF, "-v", "error", "-y", *inputs, "-filter_complex",
       filters + beep + split + seq + f"concat=n={n}:v=0:a=1[o]", "-map", "[o]",
       "-b:a", "128k", str(story / "voice_samples" / "COMPARE.mp3")]
subprocess.run(cmd, check=True)
print("order in COMPARE.mp3:", ", ".join(t.stem for t in takes))
