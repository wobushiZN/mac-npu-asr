"""Send an authorized file to loopback and print only non-content metrics."""

import json
import sys
import time
from collections import Counter
from pathlib import Path

from bench import api, c

with Path(sys.argv[1]).open("rb") as f:
    r = c.post(
        api,
        files={"file": ("input.mp3", f)},
        data={
            "model": "ane",
            "response_format": "diarized_json",
            "temperature": "0",
            "chunking_strategy": "auto",
        },
        headers={"Prefer": "respond-async"},
    )
assert r.status_code == 202, r.status_code
i = r.json()["id"]
print(i, flush=True)
while True:
    j = c.get(api + "/" + i).json()
    if j["status"] == "failed":
        raise RuntimeError(j["error"])
    if j["status"] == "completed":
        break
    time.sleep(1)
s = j["segments"]
assert all(0 <= t["start"] <= t["end"] <= j["duration"] for t in s)
assert all(u["end"] <= v["start"] for u, v in zip(s, s[1:]))
print(
    json.dumps(
        dict(
            seconds=j["elapsed"],
            duration=j["duration"],
            count=len(s),
            chars=len(j["text"]),
            first=s[0]["start"] if s else None,
            last=s[-1]["end"] if s else None,
            labels=Counter(t["speaker"] or "unknown" for t in s),
            audio_removed=not Path(".state/job-" + i).exists(),
        )
    )
)
