"""Restart an otherwise idle local test instance with a synthetic task in flight."""

import subprocess
import time
from pathlib import Path

from bench import api, c

if c.get("/status").json()["active"]:
    raise SystemExit("Wait for running task to finish")
with Path(".fixtures/short.m4a").open("rb") as f:
    r = c.post(
        api,
        files={"file": f},
        headers={"Prefer": "respond-async", "Cache-Control": "no-cache"},
        data={"model": "ane", "response_format": "verbose_json"},
    )
assert r.status_code == 202
i = r.json()["id"]
for _ in range(50):
    if c.get(api + "/" + i).json()["status"] == "processing":
        break
    time.sleep(0.05)
else:
    raise RuntimeError("task did not start")
subprocess.run(["./run", "start"], check=True)
for _ in range(150):
    result = c.get(api + "/" + i).json()
    if result["status"] == "completed":
        break
    assert result["status"] != "failed", result["error"]
    time.sleep(0.5)
assert result["text"] and not Path(".state/job-" + i).exists()
print("Restart recovered same ID, completed and removed audio", result["elapsed"])
