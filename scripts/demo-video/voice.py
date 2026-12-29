"""Speak each shot's line of script.json with Kokoro (offline, Apache 2.0) and
record how long it takes, which sets the pace of the recording.

  voice.py                 every line, into out/voice/
  voice.py --samples       the first two lines in each British voice, to choose from
"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

HERE = Path(__file__).parent
script = json.loads((HERE / "script.json").read_text())
kokoro = Kokoro(str(HERE / ".cache/kokoro-v1.0.onnx"), str(HERE / ".cache/voices-v1.0.bin"))


def speak(text: str, voice: str):
    # Written as one word, it's read as "transferrex".
    audio, rate = kokoro.create(text.replace("TransferEx", "Transfer Ex").replace(" FC", " F C"), voice=voice, speed=script["speed"], lang="en-gb")
    loud = np.flatnonzero(np.abs(audio) > 0.01)
    audio = audio[max(0, loud[0] - rate // 50): loud[-1] + rate // 8]
    return audio * (0.7 / np.abs(audio).max()), rate


if "--samples" in sys.argv:
    out = HERE / "out/voice-samples"
    out.mkdir(parents=True, exist_ok=True)
    text = " ".join(s["say"] for s in script["shots"][:2])
    for voice in ("bf_emma", "bf_isabella", "bm_george", "bm_fable"):
        sf.write(out / f"{voice}.wav", *speak(text, voice))
    sys.exit()

out = HERE / "out/voice"
out.mkdir(parents=True, exist_ok=True)
durations = {}
for shot in script["shots"]:
    audio, rate = speak(shot["say"], script["voice"])
    sf.write(out / f"{shot['id']}.wav", audio, rate)
    durations[shot["id"]] = round(len(audio) / rate, 2)
(out / "durations.json").write_text(json.dumps(durations, indent=1))
words = sum(len(s["say"].split()) for s in script["shots"])
print(durations, f"\n{words} words, {sum(durations.values()):.0f}s of speech")
