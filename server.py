import asyncio
from collections import deque
from email.utils import formatdate
import hashlib
import ipaddress
import json
import os
import secrets
import shutil
import signal
import sqlite3
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

import psutil
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from preferences import TAIL, settings

os.umask(0o077)
root = Path(".state")
root.mkdir(exist_ok=True)
keyfile = root / "key"
if not keyfile.exists():
    keyfile.write_text(secrets.token_urlsafe(32))
key = keyfile.read_bytes().strip()
if len(key) < 24:
    raise RuntimeError("Invalid .state/key")
db = sqlite3.connect(root / "jobs.db", isolation_level=None)
db.execute("pragma secure_delete=ON")
db.execute(
    "create table if not exists jobs(id text primary key, fingerprint text, updated real, data text)"
)


def today():
    return time.strftime("%Y-%m-%d")


def characters(text):
    return sum(not c.isspace() for c in text)


def add_count(n):
    day = today()
    inserted = db.execute("insert or ignore into daily values(?,?)", (day, n))
    if inserted.rowcount:
        db.execute("delete from daily where day<>?", (day,))
    else:
        db.execute("update daily set chars=chars+? where day=?", (n, day))


def migrate():
    db.execute("create table if not exists daily(day text primary key, chars integer)")
    db.execute("begin immediate")
    try:
        total = 0
        for ident, stamp, data in db.execute(
            "select id, updated,data from jobs"
        ).fetchall():
            row = json.loads(data)
            if row["status"] in ("completed", "failed"):
                if (
                    row["status"] == "completed"
                    and time.strftime("%Y-%m-%d", time.localtime(stamp)) == today()
                ):
                    total += characters(row.get("text", ""))
                db.execute("delete from jobs where id=?", (ident,))
        add_count(total)
        db.execute("delete from daily where day<>?", (today(),))
        db.execute("commit")
    except Exception:
        db.execute("rollback")
        raise


migrate()
jobs = {
    i: json.loads(d) for i, d in db.execute("select id,data from jobs order by rowid")
}
idle = settings()["idle"]
default_mode = settings()["mode"]
addresses = {}
loaded = False
proc = backend = current = None
last = 0
work_available = asyncio.Event()
power = {}
api = "/v1/audio/transcriptions"
limit = 64 * 1024**2
message = "Maximum file size 64 MiB, duration 1800 seconds"


def error(msg, param=None, code="invalid_request"):
    return {"error": {"message": msg, "param": param, "code": code, "type": code}}


def bad(msg, param=None, status=400):
    return JSONResponse(error(msg, param), status)


completion = {}
expiry = {}


def discard(ident):
    timer = expiry.pop(ident, None)
    if timer:
        timer.cancel()
    jobs.pop(ident, None)


def retain(j, seconds):
    ident = j["id"]
    if ident in expiry:
        expiry[ident].cancel()
    j["expires"] = time.monotonic() + seconds
    expiry[ident] = asyncio.get_running_loop().call_later(seconds, discard, ident)


def save(j, **changes):
    j.update(changes)
    if j["status"] in ("completed", "failed"):
        db.execute("begin immediate")
        try:
            if j["status"] == "completed":
                add_count(characters(j["text"]))
            db.execute("delete from jobs where id=?", (j["id"],))
            db.execute("commit")
        except Exception:
            db.execute("rollback")
            raise
        waiter = completion.pop(j["id"], None)
        if waiter:
            waiter.set()
        if j.get("async_poll", True):
            retain(j, 600)
        else:
            jobs.pop(j["id"], None)
        return
    db.execute(
        "insert into jobs values(?,?,?,?) on conflict(id) do update set updated=excluded.updated,data=excluded.data",
        (j["id"], j["hash"], time.time(), json.dumps(j, ensure_ascii=False)),
    )


def cleanup(j):
    shutil.rmtree(j["dir"], ignore_errors=True)


def fail(j, reason):
    save(j, status="failed", **error(reason, code="processing_error"))
    cleanup(j)


def public(j):
    return {
        k: v
        for k, v in j.items()
        if k
        not in (
            "dir",
            "hash",
            "fmt",
            "codec",
            "words_requested",
            "expires",
            "async_poll",
            "prompt",
            "follow_default",
        )
    }


def kill():
    if proc and proc.returncode is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


async def unload():
    global proc, backend, loaded
    kill()
    if proc:
        await proc.wait()
    proc = backend = None
    loaded = False


async def run(j):
    global proc, backend, last, loaded
    location = root / "model-path"
    models = Path(location.read_text()) if location.exists() else Path(".models").absolute()
    mode = (j["model"], j["words_requested"], str(models))
    if proc is None or backend != mode or proc.returncode is not None:
        await unload()
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "engine.py",
            env=dict(os.environ, LISTEN_MODELS=str(models),
                     STANDARD_ASR_MODEL_DIR=str(models / "standard"),
                     HF_HOME=str(models / "hf")),
            stdin=-1,
            stdout=-1,
            start_new_session=True,
            limit=16 * 1024**2,
        )
        backend = mode
    if j["status"] == "failed":
        await unload()
        return
    proc.stdin.write((json.dumps(dict(j, words=j["words_requested"])) + "\n").encode())
    await proc.stdin.drain()
    while True:
        data = json.loads(await proc.stdout.readline())
        if j["status"] == "failed":
            await unload()
            return
        if "failure" in data:
            raise RuntimeError(data["failure"])
        if "result" in data:
            save(
                j,
                status="completed",
                elapsed=time.time() - j["started"],
                **data["result"],
            )
            cleanup(j)
            last = time.monotonic()
            return
        if data.get("ready"):
            loaded = True
        data.pop("ready", None)
        j.update(data)


async def loop():
    global current
    while True:
        j = next((j for j in jobs.values() if j["status"] == "queued"), None)
        if j:
            current = j
            model = default_mode if j.get("follow_default") else j["model"]
            save(
                j,
                model=model,
                status="processing",
                stage="decoding",
                started=time.time(),
            )
            try:
                await asyncio.wait_for(run(j), 7200)
            except Exception:
                if j["status"] != "failed":
                    fail(j, "Transcription failed")
                await unload()
            current = None
        else:
            work_available.clear()
            if proc is None:
                await work_available.wait()
                continue
            remaining = last + idle - time.monotonic()
            if remaining > 0:
                try:
                    await asyncio.wait_for(work_available.wait(), remaining)
                    continue
                except TimeoutError:
                    # Recheck the queue before unloading at the deadline.
                    if work_available.is_set():
                        continue
            await unload()


def prune():
    for ident, j in list(jobs.items()):
        if j.get("expires", float("inf")) <= time.monotonic():
            discard(ident)


meter_task = None
meter_timeout = None


def monitor(enabled):
    global meter_task, meter_timeout
    if meter_timeout:
        meter_timeout.cancel()
        meter_timeout = None
    if not enabled:
        if meter_task and not meter_task.done():
            meter_task.cancel()
        return
    if not meter_task or meter_task.done() or meter_task.cancelling():
        meter_task = asyncio.create_task(meter())
    # A crashed or disconnected menu cannot leave sampling running.
    meter_timeout = asyncio.get_running_loop().call_later(8, monitor, False)


async def meter():
    global power
    if not shutil.which("macmon"):
        return
    p = await asyncio.create_subprocess_exec("macmon", "pipe", "-i", "500", stdout=-1)
    try:
        async for line in p.stdout:
            sample = json.loads(line)
            power = {
                k: sample[k]
                for k in ("ane_power", "gpu_power", "sys_power", "chip_power")
            }
    except (ValueError, KeyError):
        return
    finally:
        power = {}
        if p.returncode is None:
            p.terminate()
        await p.wait()


@asynccontextmanager
async def lifespan(app):
    for j in list(jobs.values()):
        if j["status"] == "processing":
            save(j, status="queued")
        if j["status"] == "queued" and not (Path(j["dir"]) / "upload").exists():
            fail(j, "Missing upload")
    for folder in root.glob("job-*"):
        if jobs.get(folder.name[4:], {}).get("status") != "queued":
            shutil.rmtree(folder, ignore_errors=True)
    tasks = [asyncio.create_task(loop())]
    yield
    monitor(False)
    if meter_task:
        await asyncio.gather(meter_task, return_exceptions=True)
    for timer in expiry.values():
        timer.cancel()
    expiry.clear()
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await unload()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def auth(r: Request, next_handler):
    peer = ipaddress.ip_address(r.client.host)
    local = peer.is_loopback
    if not local and (
        r.scope["server"][0] not in addresses.values()
        or not (peer.is_private or peer in TAIL)
    ):
        return bad("Private network only", status=403)
    if not local and r.url.path == "/status":
        return bad("Private network only", status=403)
    if r.url.path != "/health" or not local:
        token = r.headers.get("authorization", "")
        if not any(
            secrets.compare_digest(v.encode(), key)
            for v in (
                r.headers.get("api-key", ""),
                token[7:] if token[:7].lower() == "bearer " else "",
            )
        ):
            return bad("Unauthorized", status=401)
    if r.method == "POST":
        n = r.headers.get("content-length")
        if n and int(n) > limit + 1048576:
            return bad(message, "file", 413)
        size = 0

        async def bounded():
            nonlocal size
            async for part in r.stream():
                size += len(part)
                if size > limit + 1048576:
                    raise OverflowError
                yield part

        from starlette.formparsers import MultiPartParser

        if "multipart/form-data" not in r.headers.get("content-type", ""):
            return bad("Expected multipart", "file")
        parser = MultiPartParser(
            r.headers, bounded(), max_files=1, max_fields=20, max_part_size=65536
        )
        try:
            r.state.form = await parser.parse()
        except OverflowError:
            for f in parser._files_to_close_on_error:
                f.close()
            return bad(message, "file", 413)
        except Exception:
            return bad("Invalid multipart", "file")
        try:
            response = await next_handler(r)
            response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            await r.state.form.close()
    response = await next_handler(r)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.middleware("http")
async def response_date(r: Request, next_handler):
    response = await next_handler(r)
    response.headers["Date"] = formatdate(usegmt=True)
    return response


# Short-lived diagnostic window, no paths, IDs, client addresses or credentials.
events = deque(maxlen=80)
trace_until = time.monotonic() + 1800 if (root / "trace-once").exists() else 0
(root / "trace-once").unlink(missing_ok=True)


@app.middleware("http")
async def observe(r: Request, next_handler):
    response = await next_handler(r)
    if time.monotonic() >= trace_until:
        events.clear()
    elif not ipaddress.ip_address(r.client.host).is_loopback:
        path = r.url.path
        action = {"/health": "health", "/v1/models": "models", api: "upload"}.get(path)
        action = action or ("poll" if path.startswith(api + "/") else "other")
        auth_kind = (
            "bearer"
            if r.headers.get("authorization", "").lower().startswith("bearer ")
            else "api-key"
            if "api-key" in r.headers
            else "other"
            if "authorization" in r.headers
            else "none"
        )
        events.append(
            (
                time.strftime("%H:%M:%S"),
                r.method,
                action,
                auth_kind,
                response.status_code,
            )
        )
    return response


@app.get("/diagnostics")
async def diagnostics(r: Request):
    if not ipaddress.ip_address(r.client.host).is_loopback:
        return bad("Private network only", status=403)
    return list(events) if time.monotonic() < trace_until else []


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/v1/models")
async def models():
    return {
        "object": "list",
        "data": [
            {"id": m, "object": "model", "owned_by": "local"}
            for m in ("qwen3-asr-1.7b", "mlx")
        ],
    }


@app.get("/status")
async def status(r: Request):
    sampling = r.query_params.get("sampling")
    if sampling in ("on", "off"):
        monitor(sampling == "on")
    rss = 0
    if proc:
        try:
            worker = psutil.Process(proc.pid)
            rss = worker.memory_info().rss
            for child in worker.children(recursive=True):
                rss += child.memory_info().rss
        except psutil.Error:
            pass
    row = db.execute("select chars from daily where day=?", (today(),)).fetchone()
    active = None
    if current:
        active = {
            k: current.get(k)
            for k in ("stage", "duration", "processed", "model", "fmt")
        }
        active["elapsed"] = time.time() - current["started"]
    return dict(
        model=backend[:2] if backend else None,
        default_mode=default_mode,
        loaded=loaded,
        remote=addresses,
        today=row[0] if row else 0,
        queue=sum(j["status"] == "queued" for j in jobs.values()),
        rss=rss,
        power=power,
        idle=idle,
        active=active,
    )


@app.get(api + "/{ident}")
async def poll(ident: str):
    j = jobs.get(ident)
    if not j or j.get("expires", float("inf")) <= time.monotonic():
        return bad("Unknown task", status=404)
    if j.get("expires", 0) > time.monotonic() + 60:
        retain(j, 60)
    return public(j)


@app.delete(api + "/{ident}")
async def cancel(ident: str):
    j = jobs.get(ident)
    if not j:
        return bad("Unknown task", status=404)
    if j["status"] in ("queued", "processing"):
        if current is j:
            kill()
        fail(j, "Cancelled")
    if j["status"] == "completed":
        discard(ident)
    return {"id": ident, "status": j["status"]}


@app.post(api)
async def submit(r: Request):
    form = r.state.form
    fmt = form.get("response_format", "json")
    model = form.get("model", "qwen3-asr-1.7b")
    async_poll = "respond-async" in r.headers.get("prefer", "").lower()
    follow_default = model == "qwen3-asr-1.7b"
    if follow_default:
        model = default_mode
    if model == "std-qwen3asr-ane/1.7b":
        model = "ane"
    if model not in ("ane", "mlx"):
        return bad("Unsupported model", "model")
    if fmt not in ("json", "verbose_json", "diarized_json"):
        return bad("Unsupported response_format", "response_format")
    prompt = form.get("prompt", "")
    if not isinstance(prompt, str) or len(prompt) > 200:
        return bad("Prompt must be text of at most 200 characters", "prompt")
    prompt = prompt.strip()
    if form.get("chunking_strategy", "auto") != "auto":
        return bad("Use auto", "chunking_strategy")
    try:
        if float(form.get("temperature", 0)) != 0:
            raise ValueError
    except (ValueError, TypeError):
        return bad("Only temperature 0 supported", "temperature")
    words = "word" in form.getlist("timestamp_granularities[]")
    if words and fmt == "json":
        return bad(
            "Word alignment requires verbose_json or diarized_json", "response_format"
        )
    if words and model == "mlx":
        return bad("Alignment requires ANE", "timestamp_granularities")
    follow_default = follow_default and not words
    f = form.get("file")
    if not getattr(f, "size", 0):
        return bad("Missing file", "file")
    if f.size > limit:
        return bad(message, "file", 413)
    i = secrets.token_hex(16)
    folder = root / ("job-" + i)
    folder.mkdir()
    path = folder / "upload"
    requested_model = "default" if follow_default else model
    fingerprint = (requested_model, fmt, words)
    if prompt:
        fingerprint += (prompt,)
    digest = hashlib.sha256(repr(fingerprint).encode())
    try:
        with path.open("wb") as out:
            while block := await f.read(1048576):
                digest.update(block)
                out.write(block)
        with path.open("rb") as source:
            head = source.read(12)
        codec = (
            "mov" if head[4:8] == b"ftyp" else "wav" if head[:4] == b"RIFF" else "mp3"
        )
        p = await asyncio.create_subprocess_exec(
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-f",
            codec,
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=duration",
            "-of",
            "csv=p=0",
            path,
            stdout=-1,
            stderr=-3,
        )
        try:
            raw, _ = await asyncio.wait_for(p.communicate(), 15)
        except TimeoutError:
            p.kill()
            await p.wait()
            return bad("Probe timeout", "file")
        try:
            duration = float(raw)
        except ValueError:
            return bad("Invalid M4A/WAV/MP3", "file")
        if duration > 1800:
            return bad(message, "file", 413)
        if not 0 < duration:
            return bad("Invalid duration", "file")
        prune()
        j = next(
            (
                x
                for x in reversed(jobs.values())
                if x["hash"] == digest.hexdigest() and x["status"] != "failed"
            ),
            None,
        )
        if not j or (
            j["status"] == "completed" and r.headers.get("cache-control") == "no-cache"
        ):
            if sum(x["status"] == "queued" for x in jobs.values()) >= 20:
                return bad("Queue full", status=429)
            j = {
                "id": i,
                "hash": digest.hexdigest(),
                "dir": str(folder),
                "fmt": fmt,
                "model": model,
                "follow_default": follow_default,
                "codec": codec,
                "words_requested": words,
                "async_poll": async_poll,
                "prompt": prompt,
                "status": "queued",
                "duration": duration,
            }
            save(j)
            jobs[i] = j
            work_available.set()
    finally:
        if i not in jobs:
            shutil.rmtree(folder, ignore_errors=True)
    if async_poll:
        j["async_poll"] = True
        if "expires" in j:
            retain(j, 600)
        return JSONResponse({"id": j["id"], "status": "queued"}, 202)
    if j["status"] in ("queued", "processing"):
        await completion.setdefault(j["id"], asyncio.Event()).wait()
    if j["status"] == "failed":
        return JSONResponse({"error": j["error"]}, 500)
    return {"text": j["text"]} if fmt == "json" else public(j)
