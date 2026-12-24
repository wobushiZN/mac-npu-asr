"""Check if times follow an acoustic shift inside the same alignment window."""

import io
import statistics
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from bench import api, c

s = Path(".fixtures/short.m4a")
x = np.frombuffer(
    subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            s,
            "-ar",
            "16000",
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ]
    ),
    dtype="f4",
)
# Insert 300ms of silence before the second clause, shorter than the VAD split threshold.
frame = 320
energy = np.mean(x[: len(x) // frame * frame].reshape(-1, frame) ** 2, axis=1)
k = (100 + int(energy[100:160].argmin())) * frame


def align(y):
    f = io.BytesIO()
    sf.write(f, y, 16000, format="WAV")
    r = c.post(
        api,
        files={"file": ("shift.wav", f.getvalue())},
        data={"response_format": "verbose_json", "timestamp_granularities[]": "word"},
    )
    assert r.status_code == 200, r.status_code
    return r.json()["words"]


a, b = align(x), align(np.insert(x, k, np.zeros(4800, "f")))
print(k / 16000, len(a), len(b))
assert [w["word"] for w in a] == [w["word"] for w in b]
d = [v["start"] - u["start"] for u, v in zip(a, b)]
print(statistics.median(d[:8]), statistics.median(d[-8:]))
assert (
    abs(statistics.median(d[:8])) < 0.1 and abs(statistics.median(d[-8:]) - 0.3) < 0.1
)
