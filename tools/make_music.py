"""Original instrumental music bed + sound effects, synthesised locally (free, no licence issues).

    python tools/make_music.py Stories/<Name> heist          -> Stories/<Name>/music.wav (voice length + 2 s)
    python tools/make_music.py Stories/<Name> mystery --seconds 60
    python tools/make_music.py --sfx                          -> sfx/hit.wav sting.wav stamp.wav whoosh.wav

Moods: heist (ticking clock, pulsing bass), mystery, sad, war (drums), wonder, comedy.
The editor puts music.wav under the narration, ducked, and fades it out at the end.
"""
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SR = 44100
ROOT = Path(__file__).resolve().parent.parent
RNG = np.random.default_rng(7)

# bpm, root note (Hz), chord progression (semitones from root, 2 bars each), parts
MOODS = {
    "heist":   dict(bpm=100, root=73.42, chords=[[0, 3, 7], [-4, 0, 3], [-7, -4, 0], [-5, -1, 2]],
                    parts=["pad", "pulse", "tick", "kick", "pluck"]),
    "mystery": dict(bpm=76, root=82.41, chords=[[0, 3, 7], [5, 8, 12], [0, 3, 7], [-4, 0, 3]],
                    parts=["pad", "bass", "pluck", "tick"]),
    "sad":     dict(bpm=66, root=110.0, chords=[[0, 3, 7], [-4, 0, 3], [3, 7, 10], [-2, 2, 5]],
                    parts=["pad", "bass", "piano"]),
    "war":     dict(bpm=90, root=73.42, chords=[[0, 3, 7], [-4, 0, 3], [-2, 2, 5], [-5, -1, 2]],
                    parts=["pad", "pulse", "kick", "snare"]),
    "wonder":  dict(bpm=84, root=98.0, chords=[[0, 4, 7], [-3, 0, 4], [5, 9, 12], [7, 11, 14]],
                    parts=["pad", "bass", "piano", "pluck"]),
    "comedy":  dict(bpm=112, root=98.0, chords=[[0, 4, 7], [5, 9, 12], [7, 11, 14], [0, 4, 7]],
                    parts=["bass", "pluck", "tick", "kick"]),
}


def hz(root, semi):
    return root * 2 ** (semi / 12)


def tone(f, n, harmonics=(1, .5, .33, .25), detune=0.0):
    t = np.arange(n) / SR
    out = np.zeros(n)
    for k, a in enumerate(harmonics, 1):
        out += a * np.sin(2 * np.pi * f * k * (1 + detune) * t + RNG.uniform(0, 6.28))
    return out


def env(n, attack, release, decay=None):
    e = np.ones(n)
    a, r = int(attack * SR), int(release * SR)
    if a:
        e[:a] = np.linspace(0, 1, a)
    if decay:
        e *= np.exp(-np.arange(n) / (decay * SR))
    if r:
        e[-r:] *= np.linspace(1, 0, r)
    return e


def lowpass(x, cutoff):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / (1 + (f / cutoff) ** 4)
    return np.fft.irfft(X, len(x))


def reverb(x, seconds=2.2, mix=0.3):
    n = int(seconds * SR)
    ir = RNG.standard_normal(n) * np.exp(-np.arange(n) / (seconds / 5 * SR))
    ir = lowpass(ir, 5000)
    m = len(x) + n
    wet = np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(ir, m), m)[:len(x)]
    wet *= np.abs(x).max() / (np.abs(wet).max() + 1e-9)
    return (1 - mix) * x + mix * wet


def place(buf, sig, start):
    s = int(start * SR)
    if s >= len(buf):
        return
    e = min(len(buf), s + len(sig))
    buf[s:e] += sig[:e - s]


def music(mood, seconds):
    m = MOODS[mood]
    beat = 60 / m["bpm"]
    bar = 4 * beat
    n = int(seconds * SR)
    L, R = np.zeros(n), np.zeros(n)
    nchords = int(np.ceil(seconds / (2 * bar))) + 1
    for i in range(nchords):
        chord = m["chords"][i % len(m["chords"])]
        t0 = i * 2 * bar
        if "pad" in m["parts"]:
            ln = int((2 * bar + 1.0) * SR)
            for s in chord:
                f = hz(m["root"] * 2, s)
                e = env(ln, 0.8, 1.0)
                place(L, 0.10 * tone(f, ln, (1, .4, .2, .1), -0.002) * e, t0)
                place(R, 0.10 * tone(f, ln, (1, .4, .2, .1), 0.002) * e, t0)
        if "bass" in m["parts"]:
            ln = int(2 * bar * SR)
            b = 0.22 * tone(hz(m["root"], chord[0]), ln, (1, .3)) * env(ln, 0.05, 0.4)
            place(L, b, t0); place(R, b, t0)
        if "pulse" in m["parts"]:                       # driving 8th-note bass
            for k in range(16):
                ln = int(beat / 2 * SR)
                b = 0.16 * tone(hz(m["root"], chord[0]), ln, (1, .6, .3)) * env(ln, 0.005, 0.05, 0.12)
                place(L, b, t0 + k * beat / 2); place(R, b, t0 + k * beat / 2)
        if "pluck" in m["parts"]:                       # sparse arpeggio
            for k in range(8):
                if RNG.random() < 0.35:
                    continue
                s = chord[k % len(chord)] + 12 * (1 + (k // 3) % 2)
                ln = int(0.9 * SR)
                p = 0.06 * tone(hz(m["root"] * 2, s), ln, (1, .5, .2)) * env(ln, 0.003, 0.2, 0.25)
                pan = RNG.uniform(0.3, 0.7)
                place(L, p * (1 - pan) * 2, t0 + k * beat); place(R, p * pan * 2, t0 + k * beat)
        if "piano" in m["parts"]:
            for k in range(0, 8, 2):
                s = chord[(k // 2) % len(chord)] + 24
                ln = int(2.0 * SR)
                p = 0.07 * tone(hz(m["root"], s), ln, (1, .35, .15, .08)) * env(ln, 0.004, 0.4, 0.7)
                place(L, p, t0 + k * beat); place(R, p, t0 + k * beat)
    nbeats = int(seconds / beat) + 1
    for k in range(nbeats):
        t = k * beat
        if "tick" in m["parts"]:                        # clock tick-tock
            ln = int(0.03 * SR)
            c = np.diff(RNG.standard_normal(ln + 1)) * env(ln, 0.0005, 0.0, 0.004)
            c *= 0.05 if k % 2 else 0.035
            place(L, c, t); place(R, c, t)
        if "kick" in m["parts"] and k % 2 == 0:
            ln = int(0.35 * SR)
            tt = np.arange(ln) / SR
            f = 45 + 80 * np.exp(-tt * 25)
            kk = 0.35 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 9)
            place(L, kk, t); place(R, kk, t)
        if "snare" in m["parts"] and k % 4 == 2:
            ln = int(0.25 * SR)
            sn = 0.12 * lowpass(RNG.standard_normal(ln), 4000) * env(ln, 0.001, 0.0, 0.06)
            place(L, sn, t); place(R, sn, t)
    L, R = reverb(L), reverb(R)
    fade_in, fade_out = int(1.0 * SR), int(2.5 * SR)
    for ch in (L, R):
        ch[:fade_in] *= np.linspace(0, 1, fade_in)
        ch[-fade_out:] *= np.linspace(1, 0, fade_out)
    return np.stack([L, R], 1)


def sfx():
    out = {}
    # hit: deep boom + crack
    ln = int(1.6 * SR); t = np.arange(ln) / SR
    boom = np.sin(2 * np.pi * np.cumsum(38 + 90 * np.exp(-t * 14)) / SR) * np.exp(-t * 3.5)
    crack = lowpass(RNG.standard_normal(ln), 2500) * np.exp(-t * 40)
    out["hit"] = reverb(0.9 * boom + 0.5 * crack, 2.0, 0.25)
    # sting: rising whoosh into a dissonant stab
    ln = int(2.2 * SR); t = np.arange(ln) / SR
    rise = lowpass(RNG.standard_normal(ln), 3000) * np.clip(t / 0.7, 0, 1) ** 2 * (t < 0.7)
    stab = sum(tone(f, ln, (1, .6, .4, .3)) for f in (146.8, 155.6, 220.0, 311.1)) * 0.25
    stab *= (t >= 0.7) * np.exp(-(t - 0.7).clip(0) * 2.2)
    out["sting"] = reverb(0.5 * rise + stab, 2.5, 0.35)
    # stamp: short thud + slap
    ln = int(0.6 * SR); t = np.arange(ln) / SR
    thud = np.sin(2 * np.pi * np.cumsum(70 + 120 * np.exp(-t * 40)) / SR) * np.exp(-t * 18)
    slap = lowpass(RNG.standard_normal(ln), 6000) * np.exp(-t * 60)
    out["stamp"] = reverb(thud + 0.6 * slap, 0.8, 0.15)
    # whoosh: noise swelling up and down through a sweeping filter
    ln = int(0.9 * SR); t = np.arange(ln) / SR
    chunks, step = [], int(0.03 * SR)
    noise = RNG.standard_normal(ln)
    for s in range(0, ln, step):
        c = noise[s:s + step]
        chunks.append(lowpass(c, 300 + 5000 * np.sin(np.pi * s / ln)))
    w = np.concatenate(chunks) * np.sin(np.pi * t / t[-1]) ** 2
    out["whoosh"] = reverb(w, 0.8, 0.2)
    return out


def write(path, x):
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    x = x / (np.abs(x).max() + 1e-9) * 0.89
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def voice_seconds(story):
    import imageio_ffmpeg
    err = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(story / "Voice.mp3"), "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    h, m_, s = re.findall(r"time=(\d+):(\d+):([\d.]+)", err)[-1]
    return int(h) * 3600 + int(m_) * 60 + float(s)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "--sfx":
        d = ROOT / "sfx"; d.mkdir(exist_ok=True)
        for k, x in sfx().items():
            write(d / f"{k}.wav", x)
        print("wrote", ", ".join(f"sfx/{k}.wav" for k in ("hit", "sting", "stamp", "whoosh")))
        sys.exit()
    story, mood = Path(a[0]), a[1]
    if mood not in MOODS:
        sys.exit(f"mood must be one of {list(MOODS)}")
    secs = float(a[a.index("--seconds") + 1]) if "--seconds" in a else voice_seconds(story) + 2.0
    write(story / "music.wav", music(mood, secs))
    print(f"wrote {story / 'music.wav'}  ({mood}, {secs:.1f}s)")
