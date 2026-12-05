"""Free 2.5D animation of a still: a depth map splits the picture into near / far, then a camera move
shifts near things more than far ones (real parallax), plus slow drifting dust motes.

    python tools/depth_move.py Stories/<Name>/images/Scene07.png out.mp4 push   (test one image)

Used by still_clips.py automatically when tools/models/depth_anything_v2_small.onnx exists.
Moves: push, pull, up, down, left, right, drift.
"""
import subprocess
import sys
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

import os as _os
W, H = (1280, 720) if _os.environ.get("STORY_ASPECT") == "16:9" else (720, 1280)
FPS, SECONDS = 24, int(_os.environ.get("STILL_SECONDS", "3"))   # Shorts scenes are ~2-2.6 s; long-form sets STILL_SECONDS
OVER = 1.16                                     # canvas overscan so moves never show an edge
MODEL = Path(__file__).parent / "models" / "depth_anything_v2_small.onnx"
FF = imageio_ffmpeg.get_ffmpeg_exe()
_session = None


def available() -> bool:
    return MODEL.exists()


def depth_map(rgb: np.ndarray) -> np.ndarray:
    """0 = far, 1 = near, same size as rgb, edges of near objects slightly grown (hides tearing)."""
    global _session
    if _session is None:
        import onnxruntime as ort
        _session = ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])
    h, w = rgb.shape[:2]
    ih = 644
    iw = int(round(ih * w / h / 14)) * 14
    x = cv2.resize(rgb, (iw, ih), interpolation=cv2.INTER_CUBIC).astype(np.float32) / 255
    x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    d = _session.run(None, {"pixel_values": x})[0][0]
    lo, hi = np.percentile(d, 2), np.percentile(d, 98)
    d = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)
    d = cv2.dilate(d, np.ones((5, 5), np.uint8))          # near edges win over background
    d = cv2.GaussianBlur(d, (0, 0), 3)
    return cv2.resize(d.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)


def ease(t):
    """Gentle: already drifting on the first frame, a soft settle at the end (no fast start)."""
    return 0.5 * (t + (1 - (1 - t) ** 2))


def camera(move: str, t: float, ph: float = 0.0):
    """-> (zoom, tx, ty) at time t. zoom scales near more than far; tx/ty in output px for d=1.
    A slow two-frequency sway on top makes it feel hand-held rather than a robotic zoom."""
    e = ease(t)
    sec = t * SECONDS
    sx = 2.2 * np.sin(2 * np.pi * 0.18 * sec + ph)
    sy = 1.8 * np.sin(2 * np.pi * 0.13 * sec + 1.7 * ph)
    if move == "push":
        z, tx, ty = 0.065 * e, 0.0, -6 * e
    elif move == "pull":
        z, tx, ty = 0.065 * (1 - e), 0.0, -6 * (1 - e)
    elif move == "up":
        z, tx, ty = 0.025 * e, 0.0, 16 * (2 * e - 1)
    elif move == "down":
        z, tx, ty = 0.025 * e, 0.0, -16 * (2 * e - 1)
    elif move == "right":
        z, tx, ty = 0.03, -16 * (2 * e - 1), 0.0
    elif move == "left":
        z, tx, ty = 0.03, 16 * (2 * e - 1), 0.0
    else:                                              # drift: gentle breathing parallax
        z, tx, ty = 0.035 * e, 7 * np.sin(np.pi * e), 0.0
    return z, tx + sx, ty + sy


class Dust:
    def __init__(self, n=34, seed=1):
        r = np.random.default_rng(seed)
        self.x, self.y = r.uniform(0, W, n), r.uniform(0, H, n)
        self.vx, self.vy = r.uniform(4, 14, n), r.uniform(-10, -2, n)
        self.size, self.a = r.uniform(1.2, 3.2, n), r.uniform(0.18, 0.5, n)
        self.ph = r.uniform(0, 6.28, n)

    def draw(self, frame: np.ndarray, t: float):
        layer = np.zeros_like(frame, dtype=np.float32)
        alpha = np.zeros(frame.shape[:2], np.float32)
        sec = t * SECONDS
        for i in range(len(self.x)):
            x = (self.x[i] + self.vx[i] * sec + 6 * np.sin(sec * 0.8 + self.ph[i])) % W
            y = (self.y[i] + self.vy[i] * sec) % H
            cv2.circle(alpha, (int(x), int(y)), int(round(self.size[i])), float(self.a[i]), -1, cv2.LINE_AA)
        alpha = cv2.GaussianBlur(alpha, (0, 0), 1.2)[..., None]
        layer[:] = (255, 228, 190)
        return (frame * (1 - alpha) + layer * alpha).astype(np.uint8)


def render(img_path: Path, out: Path, move: str = "push", dust: bool = True, tags=None):
    """tags: motion layers for tools/motion_layers.py (fire, smoke, sky, breathe, embers ...)."""
    import motion_layers
    src = cv2.cvtColor(cv2.imread(str(img_path)), cv2.COLOR_BGR2RGB)
    cw, ch = int(W * OVER), int(H * OVER)
    sh, sw = src.shape[:2]                                       # cover-crop to 9:16 canvas
    s = max(cw / sw, ch / sh)
    big = cv2.resize(src, (int(sw * s + 1), int(sh * s + 1)), interpolation=cv2.INTER_AREA)
    y0, x0 = (big.shape[0] - ch) // 2, (big.shape[1] - cw) // 2
    canvas = np.ascontiguousarray(big[y0:y0 + ch, x0:x0 + cw])
    depth = depth_map(canvas)

    xs, ys = np.meshgrid(np.arange(W, dtype=np.float32) - W / 2, np.arange(H, dtype=np.float32) - H / 2)
    d = depth[(ch - H) // 2:(ch - H) // 2 + H, (cw - W) // 2:(cw - W) // 2 + W]   # first guess
    seed = sum(map(ord, img_path.stem))
    motes = Dust(seed=seed)
    tags = list(tags or [])
    motion = motion_layers.Motion(canvas, depth, tags, seed) if tags else None
    fire = None
    if motion is not None and "fire" in motion.m:
        fire = motion.m["fire"][(ch - H) // 2:(ch - H) // 2 + H, (cw - W) // 2:(cw - W) // 2 + W]
    parts = motion_layers.Particles(tags, W, H, SECONDS, fire, seed)
    frames = FPS * SECONDS
    cmd = [FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
           "-shortest", "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(frames):
        t = i / (frames - 1)
        z, tx, ty = camera(move, t, seed % 7)
        dd = d
        for _ in range(3):                                       # find depth where each pixel came from
            scale = 1 + z * (0.45 + 0.9 * dd)                    # near grows faster than far
            mx = ((xs - tx * (dd - 0.35)) / scale + cw / 2).astype(np.float32, copy=False)
            my = ((ys - ty * (dd - 0.35)) / scale + ch / 2).astype(np.float32, copy=False)
            dd = cv2.remap(depth, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        src_t = motion.frame(t * SECONDS) if motion is not None else canvas
        frame = cv2.remap(src_t, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        frame = parts.draw(frame, t * SECONDS)
        if dust:
            frame = motes.draw(frame, t)
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit(f"ffmpeg failed on {img_path.name}")


if __name__ == "__main__":
    # python tools/depth_move.py in.png out.mp4 push fire smoke embers
    render(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "push",
           tags=sys.argv[4:])
    print("wrote", sys.argv[2])

