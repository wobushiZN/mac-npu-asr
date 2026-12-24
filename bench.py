import json
import re
import statistics
import sys
import time
from pathlib import Path

import httpx
from rapidfuzz.distance import Levenshtein

c = httpx.Client(
    base_url="http://127.0.0.1:8765",
    headers={"api-key": Path(".state/key").read_text().strip()},
    timeout=1800,
    trust_env=False,
)
api = "/v1/audio/transcriptions"


def score(ref, segments):
    labels = sorted({s["speaker"] for s in segments if s.get("speaker")})
    pairs = []
    for r in ref:
        hits = {
            l: sum(
                max(0, min(r["end"], s["end"]) - max(r["start"], s["start"]))
                for s in segments
                if s.get("speaker") == l
            )
            for l in labels
        }
        pairs.append(
            (r["voice"], max(hits, key=hits.get) if any(hits.values()) else None)
        )
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    mat = np.array([[pairs.count((v, l)) for l in labels] for v in range(4)])
    return {
        "labels": len(labels),
        "matches": int(mat[linear_sum_assignment(-mat)].sum()),
        "matrix": mat.tolist(),
    }


def run(model, name, fmt):
    base = Path(".fixtures") / name
    ref = json.loads(base.with_suffix(".json").read_text())
    t = time.monotonic()
    with base.with_suffix(".m4a").open("rb") as f:
        r = c.post(
            api,
            headers={"Prefer": "respond-async", "Cache-Control": "no-cache"},
            files={"file": f},
            data={
                "model": model,
                "response_format": fmt,
                "temperature": "0",
                "chunking_strategy": "auto",
            },
        )
    assert r.status_code == 202, r.text
    ident = r.json()["id"]
    print(ident, flush=True)
    samples = []
    while True:
        j = c.get(api + "/" + ident).json()
        if j["status"] == "failed":
            raise RuntimeError(j)
        if j["status"] == "completed":
            break
        sample = c.get("/status?sampling=on").json()["power"]
        if sample:
            samples.append(sample)
        time.sleep(0.5)
    dt = time.monotonic() - t
    c.get("/status?sampling=off")
    assert all(0 <= s["start"] <= s["end"] <= j["duration"] for s in j["segments"])

    def clean(s):
        return re.sub(r"[^\w]", "", s.lower())

    truth = clean("".join(x["text"] for x in ref))
    power = (
        {k: round(statistics.mean(x[k] for x in samples), 3) for k in samples[0]}
        if samples and samples[0]
        else {}
    )
    stats = {
        "model": model,
        "fixture": name,
        "format": fmt,
        "seconds": round(dt, 2),
        "cer": round(Levenshtein.distance(truth, clean(j["text"])) / len(truth), 5),
        "rss_GiB": round(j["rss_peak"] / 2**30, 3),
        "power": power,
        "joules": round(power["sys_power"] * dt) if power else None,
        "segments": len(j["segments"]),
        "last": j["segments"][-1]["end"],
        "samples": len(samples),
    }
    if fmt == "diarized_json":
        stats.update(score(ref, j["segments"]))
    print(stats, flush=True)
    with open("results.jsonl", "a") as f:
        print(json.dumps(stats), file=f)


if __name__ == "__main__":
    for name in sys.argv[2:]:
        run(
            sys.argv[1],
            name.split(":")[0],
            name.split(":")[1] if ":" in name else "verbose_json",
        )
