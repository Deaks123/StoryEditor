"""Build a fake MyStory folder: 3 Seedance-like clips (5 hard-cut shots x 3s, 720x1280, with
a tone as 'SFX') plus a Windows text-to-speech Voice.wav. Usage: python make_test_project.py OUTDIR"""
import subprocess, sys
from pathlib import Path
import imageio_ffmpeg

ff = imageio_ffmpeg.get_ffmpeg_exe()
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)

for c in range(1, 4):
    inputs, parts = [], []
    for s in range(5):
        hue = (c * 5 + s) * 23 % 360
        freq = 200 + (c * 5 + s) * 40
        src = ["testsrc2=s=720x1280:r=24", "mandelbrot=s=720x1280:r=24",
               "smptehdbars=s=720x1280:r=24", "life=s=720x1280:r=24:mold=10:ratio=0.5",
               "cellauto=s=720x1280:r=24:rule=110"][(s + c) % 5]
        inputs += ["-f", "lavfi", "-t", "3", "-i", src,
                   "-f", "lavfi", "-t", "3", "-i", f"sine=f={freq}:r=48000"]
        parts.append(f"[{2*s}:v]format=yuv420p,hue=h={hue}[v{s}];[{2*s+1}:a]volume=0.3[a{s}]")
    graph = ";".join(parts) + ";" + "".join(f"[v{s}][a{s}]" for s in range(5)) + "concat=n=5:v=1:a=1[v][a]"
    subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", graph,
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(out / f"Clip{c}.mp4")], check=True)

text = ("Nikola Tesla was born during a lightning storm in eighteen fifty six. "
        "As a boy, he dreamed of machines powered by the forces of nature. "
        "He crossed an ocean with almost nothing, carrying only his ideas. "
        "Edison hired him, then refused to pay him what he had promised. "
        "Tesla built the alternating current system that lights the world today. "
        "But his greatest dream, free wireless power for everyone, collapsed when the money ran out. "
        "He died alone in a hotel room, feeding pigeons, almost forgotten. "
        "Yet every time you switch on a light, his idea is still alive.")
wav = (out / "Voice.wav").resolve()
ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
      f"$s.Rate = 0; $s.SetOutputToWaveFile('{wav}'); $s.Speak(@'\n{text}\n'@); $s.Dispose()")
subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
print("made", sorted(p.name for p in out.iterdir()))
