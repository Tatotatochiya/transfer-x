"""Put the recordings into their device frames, in time with the narration, and
write the MP4. Reads out/shots.json (record.mjs), out/stills (stills.mjs) and
out/voice (voice.py)."""
import bisect
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import soundfile as sf

FPS, W, H, FADE, ZOOM_MS, RATE = 30, 1920, 1080, 10, 750, 48_000
HERE = Path(__file__).parent
OUT = HERE / "out"
script = json.loads((HERE / "script.json").read_text())
layouts = json.loads((HERE / "layouts.json").read_text())
take = json.loads((OUT / "shots.json").read_text())
voice = json.loads((OUT / "voice/durations.json").read_text())
filmed = {s["id"]: s for s in take["shots"]}
cv2.setNumThreads(4)

smooth = lambda t: t * t * t * (t * (t * 6 - 15) + 10)  # noqa: E731


class Screen:
    """One device's recording: the frame showing at any moment."""

    def __init__(self, name):
        self.files = sorted((OUT / "take" / name).glob("*.jpg"), key=lambda p: int(p.stem))
        self.times = [int(p.stem) for p in self.files]
        self.at = None

    def frame(self, ms):
        i = max(0, bisect.bisect_right(self.times, ms) - 1)
        if self.at != i:
            self.at, self.image = i, cv2.imread(str(self.files[i]))
        return i, self.image


screens = {n: Screen(n) for n in take["viewports"]}


def mask(w, h, r):
    m = np.zeros((h * 4, w * 4), np.uint8)
    r *= 4
    cv2.rectangle(m, (r, 0), (w * 4 - r, h * 4), 255, -1)
    cv2.rectangle(m, (0, r), (w * 4, h * 4 - r), 255, -1)
    for x, y in ((r, r), (w * 4 - r - 1, r), (r, h * 4 - r - 1), (w * 4 - r - 1, h * 4 - r - 1)):
        cv2.circle(m, (x, y), r, 255, -1)
    return cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32)[..., None] / 255


class Filmed:
    def __init__(self, spec):
        self.shot = filmed[spec["id"]]
        self.canvas = cv2.imread(str(OUT / "stills" / f"{spec['id']}.png"))
        self.slots = [{**d, "mask": mask(d["w"], d["h"], d["r"]), "key": None} for d in layouts[spec["layout"]]]
        self.frames = round((self.shot["end"] - self.shot["start"]) / 1000 * FPS)
        if self.frames / FPS < take["lead"] / 1000 + voice[spec["id"]]:
            sys.exit(f"The line for '{spec['id']}' is now longer than its filming: run render.sh in full.")

    def zoom(self, slot, ms):
        now = np.array(slot.get("zoom", [1, 0.5, 0.5]), float)
        for z in (z for z in self.shot["zooms"] if z["device"] == slot["device"]):
            if ms <= z["at"]:
                break
            k = smooth(min(1, (ms - z["at"]) / ZOOM_MS))
            now = now + (np.array([z["scale"], z["x"], z["y"]]) - now) * k
        return now

    def draw(self, n):
        ms = self.shot["start"] + min(n, self.frames + FADE) * 1000 / FPS
        out = self.canvas.copy()
        for s in self.slots:
            i, image = screens[s["device"]].frame(ms)
            scale, fx, fy = self.zoom(s, ms)
            key = (i, round(scale, 4), round(fx, 4), round(fy, 4))
            if key != s["key"]:
                ih, iw = image.shape[:2]
                cw, ch = iw / scale, ih / scale
                x, y = np.clip(fx * iw - cw / 2, 0, iw - cw), np.clip(fy * ih - ch / 2, 0, ih - ch)
                # Drawn at twice the size, then halved: smooth while it moves, sharp when still.
                k = 2 * s["w"] / cw
                big = cv2.warpAffine(image, np.float32([[k, 0, -x * k], [0, 2 * s["h"] / ch, -y * 2 * s["h"] / ch]]), (2 * s["w"], 2 * s["h"]),
                                     flags=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
                s["key"], s["image"] = key, cv2.resize(big, (s["w"], s["h"]), interpolation=cv2.INTER_AREA)
            spot = out[s["y"]:s["y"] + s["h"], s["x"]:s["x"] + s["w"]]
            spot[:] = (s["image"] * s["mask"] + spot * (1 - s["mask"])).astype(np.uint8)
        return out


class Card:
    def __init__(self, spec):
        self.files = sorted((OUT / "stills").glob(f"{spec['id']}-*.png"))
        self.frames = round((take["lead"] / 1000 + voice[spec["id"]] + 1.4) * FPS)

    def draw(self, n):
        return cv2.imread(str(self.files[min(n, len(self.files) - 1)]))


parts = [(spec, (Filmed if spec.get("layout") else Card)(spec)) for spec in script["shots"]]
total = sum(p.frames for _, p in parts)

sound = np.zeros(int(total / FPS * RATE) + 1, np.float32)
begin, starts = 0, {}
for spec, part in parts:
    starts[spec["id"]] = round(begin / FPS, 2)
    said, rate = sf.read(OUT / "voice" / f"{spec['id']}.wav", dtype="float32")
    said = np.interp(np.arange(int(len(said) * RATE / rate)) * rate / RATE, np.arange(len(said)), said)
    i = int((begin / FPS + take["lead"] / 1000) * RATE)
    sound[i:i + len(said)] += said[: len(sound) - i]
    begin += part.frames
sf.write(OUT / "narration.wav", sound, RATE)
(OUT / "timeline.json").write_text(json.dumps(starts, indent=1))

film = OUT / "transferex-demo.mp4"
ffmpeg = subprocess.Popen([
    "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
    "-i", str(OUT / "narration.wav"), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", str(RATE), "-c:a", "aac", "-b:a", "192k",
    "-vf", "scale=in_range=pc:out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
    "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", str(film)], stdin=subprocess.PIPE)
last, done = None, 0
for spec, part in parts:
    for n in range(part.frames):
        image = part.draw(n)
        if last is not None and n < FADE:
            k = smooth((n + 1) / (FADE + 1))
            image = cv2.addWeighted(image, k, last, 1 - k, 0)
        ffmpeg.stdin.write(image.tobytes())
    last, done = part.draw(part.frames), done + part.frames
    print(f"  {spec['id']:16} to {done / FPS:6.1f}s", flush=True)
ffmpeg.stdin.close()
if ffmpeg.wait():
    sys.exit("ffmpeg failed")
print(f"{film.relative_to(HERE)}: {total / FPS:.1f}s")
