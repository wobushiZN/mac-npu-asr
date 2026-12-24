"""Black-box tests against a local instance. Uses generated synthetic audio only."""

import subprocess

import httpx

from bench import Path, api, c, time

base = str(c.base_url).rstrip("/") + "/"
assert httpx.get(base + "health", trust_env=False).status_code == 200
assert httpx.get(base + "v1/models", trust_env=False).status_code == 401
assert (
    httpx.get(
        base + "v1/models",
        headers={"Authorization": "Bearer " + c.headers["api-key"]},
        trust_env=False,
    ).status_code
    == 200
)
assert c.get(api + "/unknown").status_code == 404
clip = Path(".fixtures/short.m4a").read_bytes()


def post(x=clip, **kwargs):
    return c.post(
        api,
        files={"file": ("clip.m4a", x)},
        data=kwargs,
        headers={"Prefer": "respond-async"},
    )


for k in ("prompt", "response_format", "temperature", "chunking_strategy", "model"):
    r = post(**{k: "wrong"})
    assert r.status_code == 400 and r.json()["error"]["param"] == k, r.text
assert post(b"bad").status_code == 400
assert post(bytes(65 * 1024**2)).status_code == 413


def silence(seconds, fmt):
    return subprocess.check_output(
        f"ffmpeg -v error -f lavfi -i anullsrc=r=16000:cl=mono -t {seconds} -f {fmt} -".split()
    )


assert post(silence(1802, "mp3")).status_code == 413


def wait(i):
    for _ in range(600):
        j = c.get(api + "/" + i).json()
        if j["status"] == "completed":
            return j
        assert j["status"] != "failed", j
        time.sleep(0.5)
    raise TimeoutError


if __name__ == "__main__":
    r = post(model="mlx", response_format="diarized_json")
    i = r.json()["id"]
    assert post(model="mlx", response_format="diarized_json").json()["id"] == i
    time.sleep(0.8)
    assert c.delete(api + "/" + i).json()["status"] == "failed"
    for fmt in ["mp3", "wav"]:
        r = post(silence(2, fmt), model="mlx")
        assert r.status_code == 202, r.text
        j = wait(r.json()["id"])
        assert not j["segments"]
        assert not Path(".state/job-" + j["id"]).exists()
    print("Auth, 404, 400, 413, cancellation, duplicate, codecs, cleanup OK")
