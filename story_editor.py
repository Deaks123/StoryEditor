#!/usr/bin/env python3
"""
story_editor.py - cut AI-animated story clips to a voiceover and export a vertical short.

Project folder layout (names are case-insensitive):
    Clip1.mp4, Clip2.mp4, ...      animated batches, in story order
    Voice.mp3 / Voice.wav / .m4a   the narration

What it does:
  1. Finds every shot inside every clip (hard-cut detection), dropping transition frames.
  2. Finds natural cut points in the narration: Whisper word timings if faster-whisper
     is installed, otherwise pauses found with FFmpeg's silencedetect.
  3. Spreads the shots across the narration in story order, snapping each cut to a pause,
     with gentle speed changes (0.8x-1.15x), trims, or a final-frame hold where needed.
  4. Keeps the clips' own sound effects quietly under the voice (ducked), normalises to
     -14 LUFS / -1 dBTP, and exports 1080x1920 30fps H.264 CRF 18 + AAC 320k 48 kHz.

Output/ gets Final_Video.mp4, timeline.json (editable), transcript.txt and edit_log.txt.
Edit timeline.json and re-render with:  python story_editor.py FOLDER --from-timeline

Requirements: Python 3.9+, and FFmpeg on PATH or `pip install imageio-ffmpeg`.
Optional:     `pip install faster-whisper` for word-accurate cut placement.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

import os
LANDSCAPE = os.environ.get("STORY_ASPECT") == "16:9"     # long-form YouTube/Facebook: 1920x1080
W, H, FPS = (1920, 1080, 30) if LANDSCAPE else (1080, 1920, 30)
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}

LOG: list[str] = []


# ---------------------------------------------------------------- ffmpeg helpers
def find_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg  # type: ignore
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("FFmpeg not found. Install it (winget install Gyan.FFmpeg) "
                 "or run: pip install imageio-ffmpeg")


FFMPEG = ""


def run(args: list[str], capture: bool = True, cwd: Path | None = None) -> str:
    cmd = [FFMPEG, "-hide_banner", "-nostdin"] + args
    LOG.append(subprocess.list2cmdline(cmd))
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd,
                       text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        tail = "\n".join(p.stderr.strip().splitlines()[-15:])
        raise RuntimeError(f"ffmpeg failed:\n{subprocess.list2cmdline(cmd)}\n{tail}")
    return p.stderr if capture else ""


def probe(path: Path) -> tuple[float, bool]:
    """Return (duration_seconds, has_audio) by parsing `ffmpeg -i` output."""
    p = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", p.stderr)
    if not m:
        raise RuntimeError(f"Could not read duration of {path.name}")
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    return dur, bool(re.search(r"Stream #.*Audio:", p.stderr))


# ---------------------------------------------------------------- asset discovery
def find_assets(folder: Path) -> tuple[list[Path], Path]:
    clips = []
    voice = None
    for f in folder.iterdir():
        if not f.is_file():
            continue
        m = re.fullmatch(r"clip\s*_?(\d+)", f.stem, re.I)
        if m and f.suffix.lower() in VIDEO_EXT:
            clips.append((int(m[1]), f))
        elif f.stem.lower() in ("voice", "voiceover", "narration") and f.suffix.lower() in AUDIO_EXT:
            voice = f
    if not clips:
        sys.exit(f"No Clip1.mp4, Clip2.mp4 ... found in {folder}")
    if not voice:
        sys.exit(f"No Voice.mp3 / Voice.wav found in {folder}")
    return [f for _, f in sorted(clips)], voice


# ---------------------------------------------------------------- shot detection
@dataclass
class Shot:
    clip: str
    src_in: float
    src_out: float
    # filled in by planning:
    out_start: float = 0.0
    out_end: float = 0.0
    speed: float = 1.0
    take: float = 0.0       # seconds of source used
    hold: float = 0.0       # seconds of final-frame freeze appended
    whip_in: int = 0        # frames of zoom/blur whip at the start (0 = hard cut in)
    whip_out: int = 0       # frames of zoom/blur whip at the end
    narration: str = ""

    @property
    def length(self) -> float:
        return self.src_out - self.src_in

    @property
    def target(self) -> float:
        return self.out_end - self.out_start


def detect_shots(clip: Path, threshold: float, min_shot: float, edge: float,
                 forced: int | None) -> list[Shot]:
    dur, _ = probe(clip)
    if forced:
        cuts = [dur * i / forced for i in range(1, forced)]
    else:
        err = run(["-i", str(clip), "-an", "-vf",
                   "select='gte(scene,0)',metadata=print:key=lavfi.scene_score",
                   "-f", "null", "-"])
        scores, t = [], None
        for line in err.splitlines():
            m = re.search(r"pts_time:([\d.]+)", line)
            if m:
                t = float(m[1])
            m = re.search(r"scene_score=([\d.]+)", line)
            if m and t is not None and float(m[1]) >= threshold:
                scores.append((t, float(m[1])))
        # a cut often triggers a few high frames in a row: keep the strongest within min_shot
        cuts: list[float] = []
        best: tuple[float, float] | None = None
        for t, sc in scores:
            if best and t - best[0] < min_shot:
                if sc > best[1]:
                    best = (t, sc)
                continue
            if best:
                cuts.append(best[0])
            best = (t, sc)
        if best:
            cuts.append(best[0])
    bounds = [0.0] + [c for c in cuts if 0.2 < c < dur - 0.2] + [dur]
    shots: list[Shot] = []
    for a, b in zip(bounds, bounds[1:]):
        if b - a < min_shot and shots:          # flash / transition frames: fold into previous
            shots[-1].src_out = b
            continue
        shots.append(Shot(clip.name, a, b))
    # shave a couple of frames off each edge to lose blended transition frames
    for s in shots:
        if s.length > 4 * edge:
            s.src_in += edge if s.src_in > 0 else 0
            s.src_out -= edge if s.src_out < dur else 0
    return shots


# ---------------------------------------------------------------- narration analysis
def transcribe(voice: Path, model_size: str):
    """Return list of (start, end, word) or None if faster-whisper is unavailable."""
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError:
        return None
    print(f"  transcribing with faster-whisper ({model_size}) ...")
    model = WhisperModel(model_size, device="auto", compute_type="int8")
    segments, _ = model.transcribe(str(voice), word_timestamps=True, language="en",
                                   vad_filter=True)
    words = []
    for seg in segments:
        for w in seg.words or []:
            words.append((float(w.start), float(w.end), w.word.strip()))
    return words


def cut_candidates(voice: Path, words, voice_delay: float) -> list[tuple[float, float]]:
    """Candidate cut times on the output timeline with a strength weight."""
    cands: list[tuple[float, float]] = []
    if words:
        for (s0, e0, w0), (s1, _, _) in zip(words, words[1:]):
            gap = s1 - e0
            weight = gap
            if w0.endswith((".", "!", "?")):
                weight += 1.0
            elif w0.endswith((",", ";", ":", "Ã¢â‚¬â€")):
                weight += 0.4
            if gap > 0.08 or weight >= 0.4:
                cands.append((voice_delay + (e0 + s1) / 2, weight))
    else:
        err = run(["-i", str(voice), "-af", "silencedetect=noise=-35dB:d=0.18",
                   "-f", "null", "-"])
        starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
        ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
        for a, b in zip(starts, ends):
            cands.append((voice_delay + (a + b) / 2, b - a))
    return cands


# ---------------------------------------------------------------- planning
def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower().replace(",", ""))


def resolve_anchors(path: Path, words, voice_delay: float, n_shots: int):
    """anchors.txt lines `07 | he dreamed of taming electricity` = shot 7 starts on that phrase.
    Returns ({shot_index0: cut_time}, warnings). Phrases are matched fuzzily, in order."""
    from difflib import SequenceMatcher
    anchors, warns = {}, []
    if not path.exists():
        return anchors, warns
    if not words:
        return anchors, ["anchors.txt ignored: needs faster-whisper word timings."]
    toks, owner = [], []                       # token stream with the word index each came from
    for wi, (_, _, w) in enumerate(words):
        for t in _tokens(w):
            toks.append(t)
            owner.append(wi)
    pos, last_t = 0, 0.0
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.split("#")[0].strip()
        if "|" not in line:
            continue
        num, phrase = line.split("|", 1)
        try:
            idx = int(num.strip()) - 1
        except ValueError:
            continue
        p = _tokens(phrase)
        if idx <= 0 or idx >= n_shots or not p:
            continue
        best, best_r = None, 0.0
        for j in range(pos, len(toks) - len(p) + 1):
            r = SequenceMatcher(None, p, toks[j:j + len(p)]).ratio()
            if r > best_r + 1e-9:
                best, best_r = j, r
            if r == 1.0:
                break
        if best is None or best_r < 0.6:
            warns.append(f"anchor for shot {idx + 1} not found in narration: '{phrase.strip()}'")
            continue
        wi = owner[best]
        start = words[wi][0]
        prev_end = words[wi - 1][1] if wi else 0.0
        gap = start - prev_end
        if 0.05 < gap < 0.6:
            t = voice_delay + (prev_end + start) / 2      # middle of the pause before the line
        elif gap >= 0.6:
            t = voice_delay + start - 0.25                # long pause: cut just before speech
        else:
            t = voice_delay + start - 0.03                # no pause: cut on the word onset
        if t <= last_t + 0.5:
            warns.append(f"anchor for shot {idx + 1} is too close to the previous one; skipped")
            continue
        anchors[idx] = t
        last_t, pos = t, best + 1
    return anchors, warns


def _place_cuts(shots: list[Shot], t0: float, t1: float, cands, used: set,
                min_speed: float, min_target: float) -> list[float]:
    """Cuts between consecutive shots inside [t0, t1], snapped to narration pauses."""
    n = len(shots)
    if n < 2:
        return []
    span = t1 - t0
    min_target = min(min_target, span / n * 0.8)
    src_total = sum(s.length for s in shots)
    ideal, acc = [], 0.0
    for s in shots[:-1]:
        acc += s.length
        ideal.append(t0 + acc / src_total * span)   # proportional to each shot's source length
    window = max(0.35, min(1.2, 0.45 * span / n))
    cuts, prev = [], t0
    for i, t in enumerate(ideal):
        remaining = n - 1 - i                        # shots still to place after this cut
        lo = max(prev + min_target, t - window)
        hi = min(t1 - min_target * (remaining + 1) + 1e-6, t + window)
        # don't stretch a shot beyond what slow motion + a short hold can cover
        stretch_cap = prev + shots[i].length / min_speed + 0.25
        if stretch_cap >= lo:
            hi = min(hi, stretch_cap)
        best, best_score = None, -1e9
        for j, (c, wgt) in enumerate(cands):
            if j in used or not (lo <= c <= hi):
                continue
            score = min(wgt, 1.3) - 1.5 * abs(c - t) / window
            if score > best_score:
                best, best_score = j, score
        if best is not None:
            used.add(best)
            cut = cands[best][0]
        else:
            cut = min(max(t, lo), max(lo, hi))
        cuts.append(cut)
        prev = cut
    return cuts


def plan(shots: list[Shot], total: float, cands, words, voice_delay: float,
         min_speed: float, max_speed: float, min_target: float,
         anchors: dict[int, float] | None = None) -> list[str]:
    warnings = []
    n = len(shots)
    src_total = sum(s.length for s in shots)
    # fixed cuts from anchors split the film into segments; free cuts are placed inside each
    fixed = sorted((i, t) for i, t in (anchors or {}).items() if 0 < i < n and 0 < t < total)
    edges = [(0, 0.0)] + fixed + [(n, total)]
    cuts, used = [], set()
    for (i0, a), (i1, b) in zip(edges, edges[1:]):
        if i0 > 0:
            cuts.append(a)
        cuts += _place_cuts(shots[i0:i1], a, b, cands, used, min_speed, min_target)

    bounds = [0.0] + [frame_round(c) for c in cuts] + [total]
    for s, a, b in zip(shots, bounds, bounds[1:]):
        s.out_start, s.out_end = round(a, 3), round(b, 3)
        fit_shot(s, min_speed, max_speed)
        if words:
            s.narration = " ".join(w for ws, we, w in words
                                   if a <= voice_delay + (ws + we) / 2 < b)

    long_holds = [i + 1 for i, s in enumerate(shots) if s.hold > 1.5]
    if long_holds:
        warnings.append(f"Shots {long_holds} have much more narration than footage; they slow down "
                        f"and finish on a slow push-in over the last frame. For a better result, give "
                        f"that narration another scene (tools/narration_chunks.py helps plan this).")
    if src_total < total * min_speed:
        warnings.append(f"Footage ({src_total:.1f}s) is much shorter than the narration "
                        f"({total:.1f}s): some shots end on a held frame.")
    if src_total > total * 2:
        warnings.append(f"Footage ({src_total:.1f}s) is over twice the narration "
                        f"({total:.1f}s): shots are trimmed heavily.")
    return warnings


def frame_round(t: float) -> float:
    """Snap a time to a whole frame so every segment is an exact frame count (true 30 fps CFR)."""
    return round(round(t * FPS) / FPS, 6)


def fit_shot(s: Shot, min_speed: float, max_speed: float) -> None:
    """Decide speed / trim / hold so the shot fills exactly its target duration."""
    target = s.target
    if s.length >= target:
        # gently speed up, then trim whatever is still too long (keep the start: action begins there)
        s.speed = round(min(max_speed, s.length / target), 3)
        s.take = round(min(s.length, target * s.speed), 3)
        s.hold = 0.0
    else:
        s.speed = round(max(min_speed, s.length / target), 3)
        s.take = round(s.length, 3)
        s.hold = round(max(0.0, target - s.take / s.speed), 3)


# ---------------------------------------------------------------- transitions
def assign_whips(shots: list[Shot], mode: str, frames: int) -> None:
    """mode: none | clips (whip only where the source clip changes) | all.
    The whip is split across the join: the outgoing shot zooms/blurs out, the incoming one
    zooms/blurs in, about `frames` frames in total (guide 2: 4-6 frame zoom-whip)."""
    out_f, in_f = (frames + 1) // 2, frames // 2
    for s in shots:
        s.whip_in = s.whip_out = 0
    for a, b in zip(shots, shots[1:]):
        if mode == "all" or (mode == "clips" and a.clip != b.clip):
            a.whip_out, b.whip_in = out_f, in_f


def whip_filters(s: Shot, frames: int) -> str:
    """Zoom punch + blur ramp on the whip frames, and - for shots that had to be stretched past
    their footage - a slow push-in across the whole shot so the held frame never sits frozen."""
    drift = s.hold > 0.3
    if not (s.whip_in or s.whip_out or drift):
        return ""
    wi, wo, last = s.whip_in, s.whip_out, frames - 1
    parts = []
    k_terms = []
    if wi:
        k_terms.append(f"clip(({wi}-on)/{wi},0,1)")
    if wo:
        k_terms.append(f"clip((on-({last}-{wo}))/{wo},0,1)")
    k = "0" if not k_terms else k_terms[0] if len(k_terms) == 1 else f"max({k_terms[0]},{k_terms[1]})"
    z = f"(1+0.5*pow({k},2))"
    if drift:
        amount = 0.04 + 0.03 * min(1.0, s.hold / 3)
        z += f"*(1+{amount:.3f}*on/{max(last, 1)})"
        # zoompan positions are whole pixels: work at 2x so a slow push doesn't shimmer
        parts.append(f"scale={2 * W}:{2 * H}:flags=bicubic")
        parts.append(f"zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'"
                     f":d=1:s={2 * W}x{2 * H}:fps={FPS}")
        parts.append(f"scale={W}:{H}:flags=lanczos")
    else:
        parts.append(f"zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'"
                     f":d=1:s={W}x{H}:fps={FPS}")
    # graded blur: strongest on the frame touching the join
    for i in range(max(wi, wo)):
        sigma = 32 * (1 - i / max(wi, wo, 1)) + 4
        frames_i = []
        if i < wi:
            frames_i.append(f"eq(n,{i})")
        if i < wo:
            frames_i.append(f"eq(n,{last - i})")
        parts.append(f"gblur=sigma={sigma:.1f}:enable='{'+'.join(frames_i)}'")
    return "," + ",".join(parts)


# ---------------------------------------------------------------- film look (guide 2 finish)
def film_look_graph(inp: str, out: str, frames: int, seed: int) -> str:
    """Soft ink + pale rim, chroma bleed and offset, bloom, warm lifted brown blacks,
    vignette, slow drifting mottling and luma-only grain. Fills stay smooth."""
    return (
        f"{inp}gblur=sigma=0.6,unsharp=11:11:0.6:5:5:0,"
        f"gblur=sigma=2.5:planes=6,chromashift=cbh=2:crh=-2,"
        f"curves=r='0/0.075 0.5/0.535 1/1':g='0/0.045 0.5/0.5 1/0.97':b='0/0.03 0.5/0.46 1/0.9',"
        # Glow and mottling must touch brightness only. blend's per-plane opacity is not reliable,
        # so split the frame into its Y, U, V planes, work on Y alone, then merge the planes back.
        f"format=yuv420p,extractplanes=y+u+v[lk_y][lk_u][lk_v];"
        f"[lk_y]split=2[lk_y0][lk_yb];"
        f"[lk_yb]lut=c0='if(gt(val,184),(val-184)*255/71,0)',gblur=sigma=28[lk_bloom];"
        f"[lk_y0][lk_bloom]blend=all_mode=screen:all_opacity=0.22[lk_y1];"
        f"color=c=gray:s=27x48:r={FPS},format=gray,noise=alls=90:allf=t:all_seed={seed},"
        f"tmix=frames=24,scale={W}:{H}:flags=bicubic,trim=end_frame={frames}[lk_m];"
        f"[lk_y1][lk_m]blend=all_mode=softlight:all_opacity=0.05:shortest=1[lk_y2];"
        f"[lk_y2][lk_u][lk_v]mergeplanes=format=yuv420p:map1s=1:map2s=2,"
        f"vignette=angle=PI/5,noise=c0s=4:c0f=t{out}")


# ---------------------------------------------------------------- captions (guide 2)
CAPTION_Y = 900 if LANDSCAPE else 1350   # lower part of the frame, below faces


def fix_caption_words(words, folder: Path):
    """Join Whisper's split numbers ('20' ',000' -> '20,000', 'ex' '-soldiers'), then apply
    captions_fix.txt from the project folder: one 'wrong => right' per line (whole words, any case)."""
    out = []
    for s, e, w in words:
        if out and (re.match(r"^[,\-]\w", w) or                 # 20 ,000 / ex -soldiers
                    re.match(r"^\.[A-Z]", w) and re.search(r"(^|\.)[A-Z]\.?$", out[-1][2])):  # J .L .B.
            ps, _, pw = out[-1]
            out[-1] = (ps, e, pw + w)
        else:
            out.append((s, e, w))
    fix = folder / "captions_fix.txt"
    if not fix.exists():
        return out
    rules = []
    for line in fix.read_text(encoding="utf-8-sig").splitlines():
        if "=>" in line:
            a, b = (x.strip() for x in line.split("=>", 1))
            rules.append((a.lower().split(), b.split()))
    i, res = 0, []
    while i < len(out):
        for src, dst in rules:
            seg = [re.sub(r"[^\w'-]", "", w).lower() for _, _, w in out[i:i + len(src)]]
            if seg == src:
                tail = re.sub(r"^[\w'-]+", "", out[i + len(src) - 1][2])      # keep end punctuation
                s0, e0 = out[i][0], out[i + len(src) - 1][1]
                step = (e0 - s0) / max(len(dst), 1)
                for k, w in enumerate(dst):
                    res.append((s0 + k * step, s0 + (k + 1) * step, w + (tail if k == len(dst) - 1 else "")))
                i += len(src)
                break
        else:
            res.append(out[i])
            i += 1
    return res


def caption_chunks(words, voice_delay: float, total: float) -> list[tuple[float, float, str]]:
    """1-3 words per chunk; break at punctuation and at audible pauses."""
    chunks, cur = [], []
    for i, (s, e, w) in enumerate(words):
        cur.append((s, e, w))
        nxt = words[i + 1] if i + 1 < len(words) else None
        brk = (len(cur) == 3 or w.endswith((".", ",", "!", "?", ";", ":", "Ã¢â‚¬â€"))
               or nxt is None or nxt[0] - e > 0.3 or e - cur[0][0] > 1.1)
        if brk:
            chunks.append(cur)
            cur = []
    out = []
    for i, c in enumerate(chunks):
        start = voice_delay + c[0][0]
        end = voice_delay + c[-1][1] + 0.15
        if i + 1 < len(chunks):
            nstart = voice_delay + chunks[i + 1][0][0]
            end = nstart if nstart - end < 0.4 else end
        text = " ".join(w for _, _, w in c)
        text = re.sub(r"(?<!\d),|,(?!\d)|[;:Ã¢â‚¬â€\"]+", "", text)              # keep 20,000
        text = re.sub(r"(?<![A-Z])\.", "", text).strip()                   # drop dots, keep J.L.B.
        if text:
            out.append((max(0.0, start - 0.03), min(total, end), text))
    return out


def font_family(font_file: Path) -> str:
    try:
        from PIL import ImageFont
        fam, style = ImageFont.truetype(str(font_file), 20).getname()
        return fam if style.lower() in ("regular", "bold", "normal") else f"{fam} {style}"
    except Exception:
        return font_file.stem


# caption fill (ASS &HBBGGRR) and the dimmer shade each word fades in from
CAPTION_COLORS = {"white": ("FFFFFF", "B4B4B4"),   # #ffffff, dim #b4b4b4
                  "yellow": ("1AE2FF", "0E7D8C")}  # #ffe21a, dim #8c7d0e


HOOK_Y = 170 if LANDSCAPE else 330   # hook title sits in the top third, clear of the platform UI


def read_hook(folder: Path) -> str | None:
    """hook.txt: the on-screen hook for the first seconds. Each line is one line on screen;
    wrap a word in *stars* to colour it yellow."""
    f = folder / "hook.txt"
    if not f.exists():
        return None
    lines = [l.strip() for l in f.read_text(encoding="utf-8-sig").splitlines()
             if l.strip() and not l.lstrip().startswith("#")]
    return "\\N".join(lines) or None


def write_ass(chunks, path: Path, family: str, size: int, color: str = "white",
              hook: str | None = None, hook_secs: float = 3.0) -> None:
    def ts(t):
        cs = int(round(t * 100))
        return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"
    # ASS colours are &HAABBGGRR. Ink outline #170b08
    fill, dim = CAPTION_COLORS[color]
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{family},{size},&H00{fill},&H00{fill},&H00080B17,&H64080B17,-1,0,0,0,"
        f"100,100,1,0,1,{max(6, size // 10)},3,5,60,60,0,1",
        f"Style: Hook,{family},{int(size * 1.15)},&H00FFFFFF,&H00FFFFFF,&H00080B17,&H96080B17,-1,0,0,0,"
        f"100,100,0,0,1,{max(8, size // 9)},5,8,70,70,0,1", "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    if hook:
        h = hook.replace("{", "(").replace("}", ")")
        h = re.sub(r"\*(.+?)\*", r"{\\1c&H1AE2FF&}\1{\\1c&HFFFFFF&}", h)
        lines.append(f"Dialogue: 1,{ts(0)},{ts(hook_secs)},Hook,,0,0,0,,"
                     f"{{\\an8\\pos({W // 2},{HOOK_Y})\\fscx72\\fscy72\\t(0,160,\\fscx104\\fscy104)"
                     f"\\t(160,260,\\fscx100\\fscy100)\\fad(0,250)}}{h}")
    dim_ms = int(round(3 * 1000 / FPS))
    chunks = list(chunks)
    for i, (s, e, t) in enumerate(chunks):                 # never show two captions at once
        if i + 1 < len(chunks) and e > chunks[i + 1][0]:
            chunks[i] = (s, chunks[i + 1][0] - 0.01, t)
    for s, e, t in chunks:
        t = t.replace("\\", "").replace("{", "(").replace("}", ")")
        lines.append(f"Dialogue: 0,{ts(s)},{ts(e)},Cap,,0,0,0,,"
                     f"{{\\pos({W // 2},{CAPTION_Y})\\1c&H{dim}&\\t(0,{dim_ms},\\1c&H{fill}&)}}{t}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- sound-effects pack (guide 2)
FX_KINDS = {
    "whoosh": ("whoosh", "whip", "swish", "swoosh", "woosh", "swipe"),
    "hit": ("hit", "impact", "thud", "punch", "boom", "slam", "knock"),
    "sting": ("sting", "shock", "gasp", "stab", "riser"),
    "chime": ("chime", "reveal", "ding", "bell", "sparkle", "glint"),
}


def load_fx_pack(folder: Path) -> dict[str, list[Path]]:
    pack: dict[str, list[Path]] = {k: [] for k in FX_KINDS}
    for f in sorted(folder.rglob("*")):
        if f.suffix.lower() not in AUDIO_EXT:
            continue
        name = f.stem.lower()
        for kind, keys in FX_KINDS.items():
            if any(k in name for k in keys):
                pack[kind].append(f)
                break
    return pack


def fx_peak(path: Path) -> float:
    """Seconds from the start of a sound to its loudest sample, so peaks land on the frame."""
    import numpy as np
    p = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000",
                        "-f", "f32le", "-"], stdout=subprocess.PIPE)
    a = np.frombuffer(p.stdout, dtype=np.float32)
    return float(np.argmax(np.abs(a)) / 8000) if a.size else 0.0


def plan_fx(shots: list[Shot], pack: dict[str, list[Path]], voice_delay: float) -> list[dict]:
    """Default events: sting on the opening hook, whoosh on every whip, hit on hard cuts
    between different clips, chime on the final shot. Edit sfx_events in timeline.json freely."""
    events, used = [], {k: 0 for k in pack}

    def add(t, kind):
        files = pack.get(kind) or []
        if not files:
            return
        f = files[used[kind] % len(files)]
        used[kind] += 1
        events.append({"time": round(t, 3), "kind": kind, "file": str(f)})

    add(voice_delay, "sting")
    for a, b in zip(shots, shots[1:]):
        if a.whip_out or b.whip_in:
            add(b.out_start, "whoosh")
        elif a.clip != b.clip:
            add(b.out_start, "hit")
    if len(shots) > 2:
        add(shots[-1].out_start + 0.2, "chime")
    return events


def sfx_cues(folder: Path, words, voice_delay: float) -> tuple[list[dict], list[str]]:
    """sfx.txt: one cue per line, 'trigger words | kind [| gain dB]', e.g. 'blows a tire | hit'.
    kind = a file in the story's sfx/ folder or the project's sfx/ (hit, sting, stamp, whoosh).
    The sound's peak lands on the first trigger word; cues are searched in order."""
    f = folder / "sfx.txt"
    if not f.exists() or not words:
        return [], []
    norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
    toks = [norm(w) for _, _, w in words]
    events, warn, pos = [], [], 0
    for line in f.read_text(encoding="utf-8-sig").splitlines():
        if "|" not in line or line.lstrip().startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        trig = [norm(w) for w in parts[0].split() if norm(w)]
        kind = parts[1]
        gain = float(parts[2]) if len(parts) > 2 and parts[2] else -3.0
        snd = next((p for d in (folder / "sfx", Path(__file__).resolve().parent / "sfx")
                    for p in sorted(d.glob(f"{kind}.*")) if p.suffix.lower() in AUDIO_EXT), None)
        if not snd:
            warn.append(f"sfx.txt: no sound file for '{kind}'")
            continue
        hit = next((i for i in range(pos, len(toks) - len(trig) + 1)
                    if toks[i:i + len(trig)] == trig), None)
        if hit is None:
            warn.append(f"sfx.txt: words not found in the narration: '{parts[0]}'")
            continue
        pos = hit + 1
        events.append({"time": round(words[hit][0] + voice_delay, 3), "kind": kind, "file": str(snd),
                       "gain": gain, "cue": True, "words": parts[0]})
    return events, warn


# ---------------------------------------------------------------- rendering
def render_shot(s: Shot, folder: Path, has_audio: bool, out: Path, crf: int, preset: str,
                look: str = "none", captions: bool = False, cwd: Path | None = None,
                seed: int = 0):
    src = folder / s.clip
    vf = (f"setpts=(PTS-STARTPTS)/{s.speed},"
          f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={W}:{H},setsar=1,fps={FPS}")
    frames = max(1, round(s.target * FPS))
    # always pad with the last frame, then cut to an exact frame count (no dropped frames at joins)
    vf += (f",tpad=stop_mode=clone:stop_duration={s.hold + 0.2:.3f}"
           f",trim=end_frame={frames},setpts=PTS-STARTPTS")
    dur = frames / FPS
    tempo = min(2.0, max(0.5, s.speed))
    fade = min(0.06, dur / 4)
    af = (f"aresample=48000,atempo={tempo},apad,atrim=end_sample={round(dur * 48000)},"
          f"afade=t=in:d={fade},afade=t=out:st={dur - fade:.4f}:d={fade}")
    args = ["-y", "-ss", f"{s.src_in}", "-t", f"{s.take}", "-i", str(src)]
    if has_audio:
        amap = "[0:a]"
    else:
        args += ["-f", "lavfi", "-t", f"{dur + 0.1:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        amap = "[1:a]"
    vf += whip_filters(s, frames)
    graph = f"[0:v]{vf}[base];"
    cur = "[base]"
    if look == "film":
        graph += film_look_graph(cur, "[look]", frames, seed) + ";"
        cur = "[look]"
    if captions:
        # shift to the global timeline so the shared caption file lines up, then shift back
        graph += (f"{cur}setpts=PTS+{s.out_start}/TB,ass=captions.ass:fontsdir=fonts,"
                  f"setpts=PTS-STARTPTS[cap];")
        cur = "[cap]"
    graph += f"{cur}null[v];{amap}{af}[a]"
    args += ["-filter_complex", graph,
             "-map", "[v]", "-map", "[a]",
             "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
             "-profile:v", "high", "-r", str(FPS), "-video_track_timescale", "15360",
             "-c:a", "pcm_s16le", "-ac", "2", "-ar", "48000", str(out)]
    run(args, cwd=cwd)


def final_mix(segments: Path, voice: Path, out: Path, total: float, voice_delay: float,
              sfx_gain_db: float, use_sfx: bool, fx_events: list[dict] | None = None,
              fx_gain_db: float = -4.0, music: Path | None = None, music_gain_db: float = -16.0):
    delay_ms = int(voice_delay * 1000)
    vchain = (f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
              f"adelay={delay_ms}|{delay_ms},apad,atrim=duration={total}")
    fx_inputs: list[str] = []
    fx_chains, fx_labels = "", ""
    cue_chains, cue_labels = "", ""          # sound-effect cues: on top, not ducked
    if music:
        fx_inputs += ["-stream_loop", "-1", "-i", str(music)]
        fx_chains += (f"[2:a]aresample=48000,aformat=channel_layouts=stereo,"
                      f"volume={music_gain_db}dB,atrim=duration={total},"
                      f"afade=t=in:d=0.6,afade=t=out:st={max(0.0, total - 2.0):.3f}:d=2.0[mus];")
        fx_labels += "[mus]"
    n_in = 3 if music else 2                    # next ffmpeg input index
    n_duck, n_cue = (1 if music else 0), 0
    for i, ev in enumerate(fx_events or []):
        f = Path(ev["file"])
        if not f.exists():
            print(f"  WARNING: sound effect missing, skipped: {f}")
            continue
        idx = n_in
        n_in += 1
        fx_inputs += ["-i", str(f)]
        start = ev["time"] - fx_peak(f)            # put the loudest moment on the event frame
        trim = max(0.0, -start)
        ms = int(max(0.0, start) * 1000)
        chain = (f"[{idx}:a]atrim=start={trim:.3f},asetpts=PTS-STARTPTS,aresample=48000,"
                 f"aformat=channel_layouts=stereo,volume={ev.get('gain', fx_gain_db)}dB,"
                 f"adelay={ms}|{ms},apad,atrim=duration={total}[fx{i}];")
        if ev.get("cue"):
            cue_chains += chain
            cue_labels += f"[fx{i}]"
            n_cue += 1
        else:
            fx_chains += chain
            fx_labels += f"[fx{i}]"
            n_duck += 1
    if use_sfx or n_duck:
        bus = f"[0:a]volume={sfx_gain_db if use_sfx else -90}dB[clipfx];{fx_chains}"
        bus += (f"[clipfx]{fx_labels}amix=inputs={n_duck + 1}:normalize=0:duration=first[sfx];"
                if n_duck else "[clipfx]anull[sfx];")
        graph = (f"{bus}{vchain},asplit=2[vo][sc];"
                 f"[sfx][sc]sidechaincompress=threshold=0.03:ratio=3:attack=20:release=300[duck];"
                 f"[vo][duck]amix=inputs=2:normalize=0:duration=first")
    else:
        graph = f"{vchain}"
    if n_cue:
        graph = (f"{cue_chains}{graph}[mixed];"
                 f"[mixed]{cue_labels}amix=inputs={n_cue + 1}:normalize=0:duration=first")
    inputs = ["-i", str(segments), "-i", str(voice)] + fx_inputs
    # pass 1: measure loudness
    err = run([*inputs, "-filter_complex",
               graph + ",loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json[a]",
               "-map", "[a]", "-t", f"{total}", "-f", "null", "-"])
    m = json.loads(err[err.rfind("{"): err.rfind("}") + 1])
    ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
          f"offset={m['target_offset']}:linear=true,aresample=48000")
    # pass 2: write the file (video stream copied - encoded once, at final quality)
    run(["-y", *inputs, "-filter_complex", graph + "," + ln + "[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", f"{total}",
         "-movflags", "+faststart", str(out)])


# ---------------------------------------------------------------- main
STYLE_PRESETS = {
    "seedance": {"whips": "none", "look": "none", "captions": False},
    "ink": {"whips": "all", "look": "film", "captions": True},
}


def main():
    global FFMPEG
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?", default=".", help="project folder (default: current)")
    ap.add_argument("--from-timeline", action="store_true",
                    help="skip analysis, re-render from Output/timeline.json")
    ap.add_argument("--scene-threshold", type=float, default=0.15,
                    help="hard-cut sensitivity, lower = more cuts (default 0.15)")
    ap.add_argument("--shots-per-clip", type=int, default=None,
                    help="skip cut detection and split each clip evenly into N shots")
    ap.add_argument("--voice-delay", type=float, default=0.3, help="seconds before narration starts")
    ap.add_argument("--end-hold", type=float, default=1.2, help="seconds of picture after narration ends")
    ap.add_argument("--sfx-gain", type=float, default=-10.0, help="clip sound-effects level in dB")
    ap.add_argument("--no-sfx", action="store_true", help="drop the clips' own audio")
    ap.add_argument("--whisper-model", default="base.en", help="faster-whisper model size")
    ap.add_argument("--no-whisper", action="store_true", help="use pause detection only")
    g = ap.add_argument_group("finishing (guide 2)")
    g.add_argument("--style", choices=list(STYLE_PRESETS), default="seedance",
                   help="seedance = clean hard cuts, no captions (default); "
                        "ink = whips on every cut + film look + yellow captions")
    g.add_argument("--whips", choices=["none", "clips", "all"], default=None,
                   help="zoom/blur whip transitions: none, only where the clip changes, or every cut")
    g.add_argument("--whip-frames", type=int, default=5, help="whip length in frames (4-6)")
    g.add_argument("--look", choices=["none", "film"], default=None,
                   help="film = old-cel finish: soft ink, chroma bleed, bloom, warm blacks, grain")
    g.add_argument("--captions", dest="captions", action="store_true", default=None,
                   help="burn in 1-3 word captions (needs faster-whisper)")
    g.add_argument("--no-captions", dest="captions", action="store_false")
    g.add_argument("--caption-font-file", default=r"C:\Windows\Fonts\ariblk.ttf",
                   help="bold .ttf/.otf for captions; a rounded font suits the style best")
    g.add_argument("--caption-size", type=int, default=96)
    g.add_argument("--caption-color", choices=sorted(CAPTION_COLORS), default="white",
                   help="caption fill colour (default white; yellow = the old look)")
    g.add_argument("--music", default=None,
                   help="music bed file (default: music.wav/.mp3 in the story folder, if any)")
    g.add_argument("--music-gain", type=float, default=-13.0, help="music bed level in dB")
    g.add_argument("--no-music", action="store_true", help="no music bed")
    g.add_argument("--hook-secs", type=float, default=3.0,
                   help="how long the hook.txt title stays on screen at the start")
    g.add_argument("--no-hook", action="store_true", help="ignore hook.txt")
    g.add_argument("--fx-pack", default=None,
                   help="folder of sound effects named whoosh*/hit*/sting*/chime* to place automatically")
    g.add_argument("--fx-gain", type=float, default=-4.0, help="sound-effects pack level in dB")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--preset", default="slow")
    a = ap.parse_args()

    FFMPEG = find_ffmpeg()
    folder = Path(a.folder).resolve()
    outdir = folder / "Output"
    outdir.mkdir(exist_ok=True)
    clips, voice = find_assets(folder)
    voice_dur, _ = probe(voice)
    total = frame_round(a.voice_delay + voice_dur + a.end_hold)
    print(f"Voice: {voice.name} ({voice_dur:.1f}s)  ->  final length {total:.1f}s")

    tl_path = outdir / "timeline.json"
    if a.from_timeline:
        data = json.loads(tl_path.read_text(encoding="utf-8"))
        shots = [Shot(**{k: v for k, v in d.items() if k in Shot.__dataclass_fields__})
                 for d in data["shots"]]
        # re-derive speed/take/hold from whatever in/out times were edited, keep shots contiguous
        t = 0.0
        for s in shots:
            dur = frame_round(s.out_end - s.out_start)
            s.out_start, s.out_end = frame_round(t), frame_round(t + dur)
            t = s.out_end
            fit_shot(s, data.get("min_speed", 0.8), data.get("max_speed", 1.15))
        voice_delay = data.get("voice_delay", a.voice_delay)
        warnings = []
        needed = frame_round(voice_delay + voice_dur + 0.5)
        if t < needed:   # never cut the narration off: stretch the last shot
            shots[-1].out_end = needed
            fit_shot(shots[-1], data.get("min_speed", 0.8), data.get("max_speed", 1.15))
            warnings.append(f"Edited timeline was shorter than the narration; last shot "
                            f"extended by {needed - t:.2f}s.")
            t = needed
        total = frame_round(t)
    else:
        shots: list[Shot] = []
        for c in clips:
            found = detect_shots(c, a.scene_threshold, min_shot=0.5, edge=2 / FPS,
                                 forced=a.shots_per_clip)
            print(f"  {c.name}: {len(found)} shot(s)")
            if len(found) == 1 and found[0].length > 8 and not a.shots_per_clip:
                print(f"    WARNING: no hard cuts found in {c.name}. If it holds several shots, "
                      f"try --scene-threshold 0.08 or --shots-per-clip 5")
            shots += found
        words = None if a.no_whisper else transcribe(voice, a.whisper_model)
        if words is None:
            print("  using pause detection for cut points"
                  + ("" if a.no_whisper else " (faster-whisper not installed)"))
        voice_delay = a.voice_delay
        cands = cut_candidates(voice, words, voice_delay)
        anchors, warnings = resolve_anchors(folder / "anchors.txt", words, voice_delay, len(shots))
        if anchors:
            print(f"  {len(anchors)} narration anchors from anchors.txt")
        warnings += plan(shots, total, cands, words, voice_delay,
                         min_speed=0.8, max_speed=1.15, min_target=1.0, anchors=anchors)
        if words:
            (outdir / "transcript.txt").write_text(" ".join(w for _, _, w in words),
                                                   encoding="utf-8")

        (outdir / "words.json").write_text(json.dumps(words or []), encoding="utf-8")
        data = {}

    # ---- resolve guide-2 finishing: explicit flag > saved in timeline > --style preset
    preset = STYLE_PRESETS[a.style]
    saved = data.get("render", {}) if a.from_timeline else {}
    whips = a.whips or saved.get("whips") or preset["whips"]
    look = a.look or saved.get("look") or preset["look"]
    captions = a.captions if a.captions is not None else saved.get("captions", preset["captions"])
    if not a.from_timeline or a.whips:
        assign_whips(shots, whips, a.whip_frames)

    words_path = outdir / "words.json"
    words_all = json.loads(words_path.read_text(encoding="utf-8")) if words_path.exists() else []
    if captions and not words_all:
        warnings.append("Captions need word timings: install faster-whisper (captions skipped).")
        captions = False

    fx_events = data.get("sfx_events", []) if a.from_timeline else []
    if a.fx_pack:
        pack = load_fx_pack(Path(a.fx_pack))
        found = {k: len(v) for k, v in pack.items() if v}
        print(f"  sound-effects pack: {found or 'no whoosh/hit/sting/chime files recognised'}")
        fx_events = plan_fx(shots, pack, voice_delay)
    fx_events = [e for e in fx_events if not e.get("cue")]
    cues, cue_warn = sfx_cues(folder, words_all, voice_delay)
    fx_events += cues
    warnings += cue_warn
    for e in cues:
        print(f"  sfx cue: {e['kind']} at {e['time']:.2f}s ('{e['words']}')")
    music = None if a.no_music else (Path(a.music) if a.music else
                                     next((folder / f"music{x}" for x in (".wav", ".mp3")
                                           if (folder / f"music{x}").exists()), None))
    if music:
        print(f"  music bed: {music.name} at {a.music_gain:+.0f} dB, ducked under the voice")
    if fx_events:
        per10 = len(fx_events) / total * 10
        print(f"  {len(fx_events)} sound effects ({per10:.1f} per 10s)")

    has_audio = {c.name: probe(c)[1] for c in clips}
    use_sfx = not a.no_sfx and any(has_audio.values())
    print(f"  finish: whips={whips}  look={look}  captions={'on' if captions else 'off'}")

    with tempfile.TemporaryDirectory(prefix="story_edit_") as tmp:
        tmp = Path(tmp)
        if captions:
            font = Path(a.caption_font_file)
            (tmp / "fonts").mkdir()
            shutil.copy(font, tmp / "fonts" / font.name)
            chunks = caption_chunks(fix_caption_words([tuple(w) for w in words_all], folder),
                                    voice_delay, total)
            hook = None if a.no_hook else read_hook(folder)
            if hook:
                print(f"  hook: {hook.replace(chr(92) + 'N', ' / ')}  (0-{a.hook_secs:.1f}s)")
            write_ass(chunks, tmp / "captions.ass", font_family(font), a.caption_size, a.caption_color,
                      hook, a.hook_secs)
            shutil.copy(tmp / "captions.ass", outdir / "captions.ass")
        lst = []
        for i, s in enumerate(shots, 1):
            seg = tmp / f"seg{i:03d}.mov"
            print(f"  rendering shot {i}/{len(shots)}  {s.clip} "
                  f"{s.src_in:.2f}-{s.src_in + s.take:.2f}s x{s.speed} -> {s.target:.2f}s")
            render_shot(s, folder, has_audio.get(s.clip, False), seg, a.crf, a.preset,
                        look=look, captions=captions, cwd=tmp, seed=i)
            lst.append(f"file '{seg.as_posix()}'")
        (tmp / "list.txt").write_text("\n".join(lst), encoding="utf-8")
        joined = tmp / "joined.mov"
        run(["-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-c", "copy", str(joined)])
        print("  mixing narration + sound effects, loudness -14 LUFS ...")
        final = outdir / "Final_Video.mp4"
        final_mix(joined, voice, final, total, voice_delay, a.sfx_gain, use_sfx,
                  fx_events, a.fx_gain, music, a.music_gain)

    tl_path.write_text(json.dumps({
        "note": "Edit src_in/src_out (source seconds) or out_end-out_start (screen time), "
                "whip_in/whip_out (frames), reorder or delete shots, edit sfx_events "
                "(time = where the sound's peak lands), then run with --from-timeline.",
        "voice": voice.name, "voice_delay": voice_delay, "total": total,
        "min_speed": 0.8, "max_speed": 1.15,
        "render": {"whips": whips, "look": look, "captions": captions},
        "sfx_events": fx_events,
        "shots": [asdict(s) for s in shots]}, indent=2), encoding="utf-8")
    (outdir / "edit_log.txt").write_text("\n\n".join(LOG), encoding="utf-8")

    dur, _ = probe(final)
    print(f"\nDone: {final}  ({dur:.1f}s, {len(shots)} shots)")
    for w in warnings:
        print("WARNING:", w)


if __name__ == "__main__":
    main()
