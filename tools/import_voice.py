"""Use a voiceover made elsewhere (Google AI Studio, ElevenLabs, your own recording) as Voice.mp3.

    python tools/import_voice.py Stories/<Name>              newest .wav/.mp3/.m4a in ~/Downloads
    python tools/import_voice.py Stories/<Name> path/to/file
    python tools/import_voice.py Stories/<Name> Stories/<Name>/Voice_source.wav --max-pause 0.4
Pauses between lines are capped at 0.28 s by default (tight, Shorts pacing).
--speed 1.12 (default) speeds the voice up without changing pitch (energetic Shorts pace); --speed 1 = as recorded.

Keeps the old voice as Voice_old.mp3, trims silence at the start and end, makes Voice.mp3 (192k) and
prints its real length. Then:  python tools/finish_story.py Stories/<Name>
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
args = sys.argv[1:]
MAX_PAUSE = 0.28     # seconds; longer gaps between lines are shortened to this (--max-pause 0.5)
if "--max-pause" in args:
    i = args.index("--max-pause")
    MAX_PAUSE = float(args[i + 1])
    del args[i:i + 2]
SPEED = 1.12         # pitch-kept speed-up (atempo); 1.0 = as recorded
if "--speed" in args:
    i = args.index("--speed")
    SPEED = float(args[i + 1])
    del args[i:i + 2]
story = Path(args[0])
if len(args) > 1:
    src = Path(args[1])
else:
    dl = Path.home() / "Downloads"
    hits = sorted((p for p in dl.iterdir() if p.suffix.lower() in (".wav", ".mp3", ".m4a")),
                  key=lambda p: p.stat().st_mtime)
    if not hits:
        sys.exit("No .wav/.mp3/.m4a in Downloads")
    src = hits[-1]
voice = story / "Voice.mp3"
if voice.exists() and not (story / "Voice_old.mp3").exists():
    shutil.copy2(voice, story / "Voice_old.mp3")
det = subprocess.run([FF, "-hide_banner", "-i", str(src), "-af", f"silencedetect=n=-40dB:d={MAX_PAUSE}",
                      "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8",
                     errors="replace").stderr
starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", det)]
ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", det)]
cuts = []                                # drop the middle of each long gap, keep MAX_PAUSE of it
for a, b in zip(starts, ends):
    extra = (b - a) - MAX_PAUSE
    if extra > 0.05:
        mid = a + MAX_PAUSE / 2
        cuts.append(f"between(t,{mid:.3f},{mid + extra:.3f})")
select = f"aselect='not({'+'.join(cuts)})',asetpts=N/SR/TB," if cuts else ""
trim = (select + "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
        "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
        + (f"atempo={SPEED}," if abs(SPEED - 1) > 0.001 else "") + "apad=pad_dur=0.4")
subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-af", trim,
                "-ar", "48000", "-b:a", "192k", str(voice)], check=True)
err = subprocess.run([FF, "-hide_banner", "-i", str(voice), "-f", "null", "-"], capture_output=True,
                     text=True, encoding="utf-8", errors="replace").stderr
length = re.findall(r"time=(\d+):(\d+):([\d.]+)", err)[-1]
secs = int(length[0]) * 3600 + int(length[1]) * 60 + float(length[2])
print(f"Voice.mp3 <- {src.name}  ({secs:.1f}s, pauses capped at {MAX_PAUSE}s, speed x{SPEED})")
if src.parent == Path.home() / "Downloads":
    keep = story / f"Voice_source{src.suffix.lower()}"
    shutil.move(str(src), keep)
    print(f"original kept as {keep.name}")
if secs > 60:
    print("Over 60 s: aim for 40-60 s (about 130-150 words). Trim the script or raise --speed.")

