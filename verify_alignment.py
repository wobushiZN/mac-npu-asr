
from bench import Path, api, c, time

with Path(".fixtures/short.m4a").open("rb") as f:
    r = c.post(
        api,
        files={"file": f},
        data={"response_format": "verbose_json", "timestamp_granularities[]": "word"},
        headers={"Cache-Control": "no-cache", "Prefer": "respond-async"},
    )
assert r.status_code == 202, r.text
i = r.json()["id"]
print(i, flush=True)
for _ in range(1200):
    j = c.get(api + "/" + i).json()
    if j["status"] == "completed":
        break
    assert j["status"] != "failed", j
    time.sleep(1)
assert j["words"] and all(
    0 <= w["start"] <= w["end"] <= j["duration"] for w in j["words"]
)
print("Aligned units",len(j["words"]))
