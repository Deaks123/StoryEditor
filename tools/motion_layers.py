"""Free "motion layers" for still shots: make parts of the picture itself move, not just the camera.

Effects (tags), each on an automatic mask found from colour + depth:
    fire     flames flicker and lick upward (orange/gold, very saturated, bright)
    smoke    slow rolling drift in grey haze (low saturation, not the near subject)
    sky      clouds slide slowly (far, upper part of the frame)
    water    fine shimmer + glints (turquoise / blue)
    glow     lamps, screens, dials, windows pulse softly (brightest spots)
    stars    small bright points in dark areas twinkle
    breathe  the near subject (people) rises and falls gently, like breathing
    embers   sparks rise out of the fire          (particles, drawn after the camera move)
    snow / rain / bubbles                          (particles)
    flash    one or two camera-flashbulb pops

Tags come from Stories/<Name>/motion.txt ("07 | fire smoke embers", "08 | none") if it lists the
scene, otherwise from keywords in that scene's prompt in 03_scenes.md (see guess_tags).

    python tools/motion_layers.py Stories/Flopnik 13          print the tags for scene 13
    python tools/motion_layers.py Stories/Flopnik 13 --mask   save the masks as _motion_masks/Scene13.jpg
"""
import re
import sys
from pathlib import Path

import cv2
import numpy as np

ALL = ["fire", "smoke", "sky", "water", "glow", "stars", "breathe",
       "embers", "snow", "rain", "bubbles", "flash"]

KEYWORDS = [   # (regex on the scene prompt, tags)
    (r"\b(fire|fireball|flames?|blaze|burning|explod\w*|blast|torch|bonfire)\b", ["fire", "embers"]),
    (r"\b(candles?|campfire|hearth|fireplace)\b", ["fire", "glow"]),
    (r"\b(smoke|smoky|steam|haze|mist|fog|dust cloud)\b", ["smoke"]),
    (r"\b(sky|skies|clouds?|sunset|sunrise|dawn|dusk|twilight|horizon)\b", ["sky"]),
    (r"\b(water|pool|sea|ocean|river|lake|waves?|harbou?r)\b", ["water"]),
    (r"\b(lamps?|lantern|dials?|radio|screens?|neon|indicator bulbs?|console|spotlit|"
     r"spotlight|city lights)\b", ["glow"]),
    (r"\b(stars?|starry|night sky)\b", ["stars"]),
    (r"\b(snow|snowing|blizzard)\b", ["snow"]),
    (r"\b(rain|raining|storm)\b", ["rain"]),
    (r"\b(underwater|bubbles)\b", ["bubbles"]),
    (r"\b(flashbulbs?|flash cameras?|photographers?)\b", ["flash"]),
    (r"\b(man|men|woman|women|boy|girl|child|children|family|engineers?|reporters?|crowd|"
     r"people|players?|soldiers?|delegates?|traders?|dog|cat|horse)\b", ["breathe"]),
]


def guess_tags(prompt: str) -> list[str]:
    """A rough first guess; motion.txt is the reliable way (write it with the scene prompts)."""
    text = prompt.split("Cinematic 2D animated feature film still")[0]      # skip the style block
    text = text.split("Foreground:")[0]                                      # subject + action only
    tags = []
    for rx, t in KEYWORDS:
        if re.search(rx, text, re.I):
            tags += [x for x in t if x not in tags]
    return tags


def scene_tags(folder: Path) -> dict[int, list[str]]:
    """Scene number -> tags, from motion.txt (wins) or the prompts in 03_scenes.md."""
    tags = {}
    src = folder / "03_scenes.md"
    if src.exists():
        for m in re.finditer(r"SCENE (\d+)\s*[—-][^\n]*\n(.*?)(?=\n---|\n```|\Z)", src.read_text(encoding="utf-8"), re.S):
            tags[int(m[1])] = guess_tags(m[2])
    over = folder / "motion.txt"
    if over.exists():
        for line in over.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*(\d+)\s*\|\s*(.*)", line)
            if m:
                words = m[2].lower().split()
                tags[int(m[1])] = [] if words == ["none"] else [w for w in words if w in ALL]
    return tags


# ---------------------------------------------------------------- noise

def tile_noise(h: int, w: int, wavelength: float, seed: int) -> np.ndarray:
    """Smooth, seamlessly tiling noise in [-1, 1] (low-pass filtered white noise via FFT)."""
    r = np.random.default_rng(seed)
    f = np.fft.rfft2(r.standard_normal((h, w)))
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    f *= np.exp(-((fx ** 2 + fy ** 2) * (wavelength / 2.2) ** 2))
    n = np.fft.irfft2(f, s=(h, w))
    n /= np.abs(n).max() + 1e-9
    return n.astype(np.float32)


def soft(mask: np.ndarray, blur: float) -> np.ndarray:
    m = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), blur)
    return np.clip(m, 0, 1)


# ---------------------------------------------------------------- masks

def masks(rgb: np.ndarray, depth: np.ndarray, tags: list[str]) -> dict[str, np.ndarray]:
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h, s, v = [hsv[..., i].astype(np.float32) for i in range(3)]
    H, W = depth.shape
    rows = np.linspace(0, 1, H, dtype=np.float32)[:, None] * np.ones((1, W), np.float32)
    out = {}
    if "fire" in tags or "embers" in tags:
        fire = (((h <= 26) | (h >= 172)) & (s > 140) & (v > 170)).astype(np.float32)
        fire = cv2.morphologyEx(fire, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        out["fire"] = soft(fire, 6)
    if "smoke" in tags:
        grey = (s < 80) & (v > 40) & (v < 215) & (depth < 0.7)          # grey haze, far-ish
        white = (s < 70) & (v >= 215) & (rows > 0.5)                       # white billows, low down
        dark = (v < 110) & (s < 200) & (rows < 0.55) & (depth < 0.8)       # black smoke columns, high up
        sm = (grey | white | dark).astype(np.float32)
        sm = cv2.morphologyEx(sm, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
        out["smoke"] = soft(sm, 14)
    if "sky" in tags:
        sky = ((depth < 0.14) & (rows < 0.62) & (cv2.Laplacian(v, cv2.CV_32F, ksize=5).__abs__() < 600))
        sky = cv2.morphologyEx(sky.astype(np.float32), cv2.MORPH_OPEN, np.ones((15, 15), np.uint8))
        out["sky"] = soft(sky, 18)
    if "water" in tags:
        wa = ((h >= 80) & (h <= 110) & (s > 60) & (v > 70)).astype(np.float32)
        wa = cv2.morphologyEx(wa, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
        out["water"] = soft(wa, 8)
    if "glow" in tags:
        g = cv2.morphologyEx((v > 232).astype(np.float32), cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
        out["glow"] = soft(cv2.dilate(g, np.ones((9, 9), np.uint8)), 10) * 0.9
    if "stars" in tags:
        top = cv2.morphologyEx(v, cv2.MORPH_TOPHAT, np.ones((9, 9), np.uint8))
        st = ((top > 45) & (v > 150) & (cv2.blur(v, (31, 31)) < 110)).astype(np.float32)
        out["stars"] = soft(cv2.dilate(st, np.ones((3, 3), np.uint8)), 1.2)
    if "breathe" in tags:
        near = (depth > 0.62).astype(np.float32)
        if "fire" in out:
            near *= 1 - (out["fire"] > 0.3)
        out["breathe"] = soft(near, 10)
    return out


# ---------------------------------------------------------------- in-picture motion

class Motion:
    """Animates a still canvas. frame(sec) -> warped + relit canvas (same size)."""

    def __init__(self, canvas: np.ndarray, depth: np.ndarray, tags: list[str], seed: int = 1):
        self.c = canvas.astype(np.float32)
        self.tags = tags
        self.m = masks(canvas, depth, tags)
        H, W = depth.shape
        self.H, self.W = H, W
        self.xs, self.ys = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
        n = lambda wl, k: tile_noise(H, W, wl, seed * 31 + k)            # noqa: E731
        self.n = {}
        if "fire" in self.m:
            self.n["fire"] = (n(26, 1), n(26, 2), n(60, 3))
            # only warp at the fire's own depth: not the fire-lit ground in front, nor objects
            # (a satellite, a rocket, people) silhouetted in front of the flames
            fd = depth[self.m["fire"] > 0.5]
            limit = min(0.68, float(np.percentile(fd, 90)) + 0.18) if fd.size else 0.68
            front = cv2.dilate((depth >= limit).astype(np.float32), np.ones((15, 15), np.uint8))
            self.fire_warp = self.m["fire"] * (1 - soft(front, 6))
        if "smoke" in self.m:
            self.n["smoke"] = (n(140, 4), n(140, 5))
        if "sky" in self.m:
            self.n["sky"] = (n(200, 6),)
        if "water" in self.m:
            self.n["water"] = (n(18, 7), n(18, 8), n(9, 9))
        if "glow" in self.m:
            self.n["glow"] = (n(80, 10),)
        if "stars" in self.m:
            self.n["stars"] = (n(6, 11),)
        if "breathe" in self.m:
            ys = np.nonzero(self.m["breathe"].max(1) > 0.5)[0]
            self.base = float(ys.max()) if len(ys) else H
            self.top = float(ys.min()) if len(ys) else 0
        r = np.random.default_rng(seed)
        self.flashes = sorted(r.uniform(0.3, 2.2, 2)) if "flash" in tags else []   # clips are 3 s
        self.phase = r.uniform(0, 6.28)

    def _scroll(self, noise, dx, dy):
        """Sample tiling noise shifted by (dx, dy) pixels."""
        return cv2.remap(noise, self.xs + dx, self.ys + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)

    def frame(self, sec: float) -> np.ndarray:
        if not self.m and not self.flashes:
            return self.c.astype(np.uint8)
        dx = np.zeros((self.H, self.W), np.float32)
        dy = np.zeros_like(dx)
        gain = np.ones_like(dx)
        m = self.m
        if "fire" in m:                                     # flames: upward-scrolling turbulence
            a, b, c = self.n["fire"]
            na = self._scroll(a, 3 * sec, 70 * sec)
            nb = self._scroll(b, -4 * sec, 95 * sec)
            fw = self.fire_warp                             # not the fire-lit ground in front
            dx += fw * 5 * na
            dy += fw * 9 * nb
            gain += m["fire"] * 0.16 * self._scroll(c, 0, 140 * sec)
        if "smoke" in m:                                    # smoke: slow rolling billows
            a, b = self.n["smoke"]
            dx += m["smoke"] * 9 * self._scroll(a, 7 * sec, 17 * sec)
            dy += m["smoke"] * 9 * self._scroll(b, -6 * sec, 21 * sec)
        if "sky" in m:                                      # clouds: slide sideways + slow churn
            (a,) = self.n["sky"]
            dx += m["sky"] * (4 * sec + 4 * self._scroll(a, 6 * sec, 0))
        if "water" in m:                                    # shimmer + glints
            a, b, c = self.n["water"]
            dx += m["water"] * 2.2 * self._scroll(a, 22 * sec, 6 * sec)
            dy += m["water"] * 1.6 * self._scroll(b, -16 * sec, 9 * sec)
            gain += m["water"] * 0.10 * np.clip(self._scroll(c, 30 * sec, 12 * sec), 0, 1) ** 2
        if "breathe" in m:                                  # breathing: lift the top of the subject
            k = np.sin(2 * np.pi * sec / 3.6 + self.phase)        # calm breathing
            span = max(self.base - self.top, 1)
            lift = np.clip((self.base - self.ys) / span, 0, 1)
            dy += m["breathe"] * lift * 3.2 * k
            dx += m["breathe"] * lift * 1.0 * np.sin(2 * np.pi * sec / 6.1 + self.phase)
        if "glow" in m:
            (a,) = self.n["glow"]
            pulse = 0.5 + 0.5 * np.sin(2 * np.pi * sec / 2.3 + self.phase)
            gain += m["glow"] * (0.05 + 0.07 * pulse + 0.04 * self._scroll(a, 0, 25 * sec))
        if "stars" in m:
            (a,) = self.n["stars"]
            gain += m["stars"] * 0.9 * self._scroll(a, 35 * sec, 20 * sec)
        if dx.any() or dy.any():
            out = cv2.remap(self.c, self.xs - dx, self.ys + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        else:
            out = self.c
        out = out * gain[..., None]
        for f in self.flashes:                              # flashbulb: quick white pop, fast decay
            if f <= sec < f + 0.5:
                k = np.exp(-(sec - f) / 0.09)
                out = out + (255 - out) * 0.45 * k
        return np.clip(out, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- particles (output space)

class Particles:
    def __init__(self, tags: list[str], W: int, H: int, seconds: float, fire_mask=None, seed: int = 1):
        self.W, self.H, self.T = W, H, seconds
        r = np.random.default_rng(seed + 7)
        self.sets = []
        if "embers" in tags and fire_mask is not None and fire_mask.max() > 0.3:
            fm = cv2.resize(fire_mask, (W, H))
            ys, xs = np.nonzero(fm > 0.4)
            if len(xs):
                n = 110
                i = r.integers(0, len(xs), n)
                self.sets.append(dict(kind="ember", x=xs[i].astype(float), y=ys[i].astype(float),
                                      vx=r.uniform(-18, 18, n), vy=r.uniform(-150, -55, n),
                                      life=r.uniform(1.0, 2.8, n), t0=r.uniform(0, 3, n),
                                      size=r.uniform(1.6, 3.6, n), ph=r.uniform(0, 6.3, n)))
        if "snow" in tags:
            n = 120
            self.sets.append(dict(kind="snow", x=r.uniform(0, W, n), y=r.uniform(0, H, n),
                                  vx=r.uniform(-8, 12, n), vy=r.uniform(30, 75, n),
                                  size=r.uniform(1.5, 4, n), ph=r.uniform(0, 6.3, n)))
        if "rain" in tags:
            n = 160
            self.sets.append(dict(kind="rain", x=r.uniform(0, W, n), y=r.uniform(0, H, n),
                                  vx=np.full(n, -60.0), vy=r.uniform(900, 1300, n),
                                  size=r.uniform(14, 26, n), ph=np.zeros(n)))
        if "bubbles" in tags:
            n = 40
            self.sets.append(dict(kind="bubble", x=r.uniform(0, W, n), y=r.uniform(0, H, n),
                                  vx=np.zeros(n), vy=r.uniform(-90, -35, n),
                                  size=r.uniform(2.5, 7, n), ph=r.uniform(0, 6.3, n)))

    def draw(self, frame: np.ndarray, sec: float) -> np.ndarray:
        if not self.sets:
            return frame
        W, H = self.W, self.H
        add = np.zeros((H, W, 3), np.float32)
        over = np.zeros((H, W), np.float32)
        for p in self.sets:
            k = p["kind"]
            for i in range(len(p["x"])):
                if k == "ember":
                    age = (sec + p["t0"][i]) % p["life"][i]
                    life = age / p["life"][i]
                    x = p["x"][i] + p["vx"][i] * age + 8 * np.sin(age * 5 + p["ph"][i])
                    y = p["y"][i] + p["vy"][i] * age
                    a = (1 - life) * (0.6 + 0.4 * np.sin(sec * 23 + p["ph"][i]))
                    cv2.circle(add, (int(x), int(y)), max(1, int(p["size"][i] * (1 - 0.5 * life))),
                               (255 * a, 200 * a, 110 * a), -1, cv2.LINE_AA)
                    continue
                x = (p["x"][i] + p["vx"][i] * sec + 10 * np.sin(sec * 1.3 + p["ph"][i])) % W
                y = (p["y"][i] + p["vy"][i] * sec) % H
                if k == "snow":
                    cv2.circle(over, (int(x), int(y)), int(p["size"][i]), 0.75, -1, cv2.LINE_AA)
                elif k == "rain":
                    L = p["size"][i]
                    cv2.line(over, (int(x), int(y)), (int(x - L * 0.05), int(y - L)), 0.35, 1, cv2.LINE_AA)
                elif k == "bubble":
                    cv2.circle(over, (int(x), int(y)), int(p["size"][i]), 0.55, 1, cv2.LINE_AA)
        out = frame.astype(np.float32)
        if add.any():
            glow = cv2.GaussianBlur(add, (0, 0), 3)
            out = out + add + glow * 0.8
        if over.any():
            o = cv2.GaussianBlur(over, (0, 0), 0.8)[..., None]
            out = out * (1 - o) + 245 * o
        return np.clip(out, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    folder, n = Path(sys.argv[1]), int(sys.argv[2])
    tags = scene_tags(folder).get(n, [])
    print(f"Scene{n:02d}: {' '.join(tags) or 'none'}")
    if "--mask" in sys.argv:
        sys.path.insert(0, str(Path(__file__).parent))
        import depth_move
        rgb = cv2.cvtColor(cv2.imread(str(folder / f"images/Scene{n:02d}.png")), cv2.COLOR_BGR2RGB)
        rgb = cv2.resize(rgb, (720, int(720 * rgb.shape[0] / rgb.shape[1])))
        ms = masks(rgb, depth_move.depth_map(rgb), tags)
        tiles = [rgb] + [cv2.cvtColor((m * 255).astype(np.uint8), cv2.COLOR_GRAY2RGB) for m in ms.values()]
        outd = folder / "_motion_masks"
        outd.mkdir(exist_ok=True)
        cv2.imwrite(str(outd / f"Scene{n:02d}.jpg"), cv2.cvtColor(np.hstack(tiles), cv2.COLOR_RGB2BGR))
        print("masks:", ", ".join(ms), "->", outd / f"Scene{n:02d}.jpg")
