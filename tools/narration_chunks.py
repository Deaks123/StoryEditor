"""Split a story's Voice.mp3 into N roughly equal narration chunks at natural pauses: one chunk per
scene. Use it BEFORE writing scene prompts so each scene has ~3 s of narration to cover.

    python tools/narration_chunks.py Stories/NikolaTesla            (scene count = seconds / 3, x5)
    python tools/narration_chunks.py Stories/NikolaTesla --scenes 25

Prints the chunk table and writes anchors.txt (scene | first words of its chunk) for the editor.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import story_editor as se  # noqa: E402


def best_cuts(words, n: int, target: float) -> list[float]:
    """Choose n-1 cut points between words: chunks close to `target` seconds, preferring sentence
    ends, then commas, then pauses; never inside a word. Dynamic programming over word gaps."""
    gaps = []                                   # (time, penalty) between word i and i+1
    for (s0, e0, w0), (s1, _, _) in zip(words, words[1:]):
        if w0.endswith((".", "!", "?")):
            pen = 0.0
        elif w0.endswith((",", ";", ":", "—")):
            pen = 0.6
        elif s1 - e0 > 0.15:
            pen = 2.0
        else:
            pen = 4.0
        gaps.append(((e0 + s1) / 2, pen))
    end = words[-1][1]
    pts = [(0.0, 0.0)] + gaps + [(end, 0.0)]
    B = len(pts)
    INF = float("inf")

    def cost(a, b):
        d = pts[b][0] - pts[a][0]
        c = (d - target) ** 2
        if d < 1.2:
            c += 50
        if d > 5.0:
            c += 10 * (d - 5.0)
        return c + pts[b][1]

    dp = [[INF] * B for _ in range(n + 1)]
    back = [[-1] * B for _ in range(n + 1)]
    dp[0][0] = 0.0
    for k in range(1, n + 1):
        for b in range(1, B):
            best, arg = INF, -1
            for a in range(b):
                if dp[k - 1][a] < INF:
                    v = dp[k - 1][a] + cost(a, b)
                    if v < best:
                        best, arg = v, a
            dp[k][b], back[k][b] = best, arg
    cuts, b = [], B - 1
    for k in range(n, 0, -1):
        a = back[k][b]
        if k > 1:
            cuts.append(pts[a][0])
        b = a
    return sorted(cuts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("story")
    ap.add_argument("--scenes", type=int, default=None)
    ap.add_argument("--model", default="base.en")
    a = ap.parse_args()
    se.FFMPEG = se.find_ffmpeg()
    story = Path(a.story)
    voice = next((f for f in story.iterdir() if f.stem.lower() == "voice"), None)
    if not voice:
        sys.exit(f"No Voice.mp3 in {story}")
    words = se.transcribe(voice, a.model)
    if not words:
        sys.exit("Needs faster-whisper:  pip install faster-whisper")
    dur = words[-1][1]
    n = a.scenes or max(5, int(dur / 3) // 5 * 5)
    cuts = best_cuts(words, n, dur / n)
    bounds = [0.0] + cuts + [dur + 0.01]
    lines = ["# scene | first words of its narration chunk (made by tools/narration_chunks.py)"]
    print(f"{dur:.1f}s of narration -> {n} scenes ({dur / n:.1f}s each on average)\n")
    for i, (s, e) in enumerate(zip(bounds, bounds[1:]), 1):
        chunk = [w for ws, we, w in words if s <= (ws + we) / 2 < e]
        text = " ".join(chunk)
        flag = "  <- long" if e - s > 4.5 else "  <- short" if e - s < 1.5 else ""
        print(f"{i:02d}  {s:5.1f}-{min(e, dur):5.1f}s ({e - s:3.1f}s)  {text}{flag}")
        if i > 1 and chunk:
            lines.append(f"{i:02d} | {' '.join(chunk[:6])}")
    (story / "anchors.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (story / "words.json").write_text(json.dumps(words), encoding="utf-8")
    print(f"\nWrote {story / 'anchors.txt'} - write one scene per chunk, in this order.")


if __name__ == "__main__":
    main()
