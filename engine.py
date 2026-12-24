"""One backend per process. All time offsets are integer PCM sample positions."""

import json
import os
import resource
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import soundfile as sf

models = Path(os.getenv("LISTEN_MODELS", ".models"))
RATE = 16000
FRAME = 320
model = None


def diarize_with_silence_skips(audio, diarizer):
    # Only remove the middle of near-silent runs longer than three seconds.
    # Keep one second on both sides to protect speech and model context.
    frames = audio[: len(audio) // FRAME * FRAME].reshape(-1, FRAME)
    quiet = (frames.max(axis=1) < 0.0003) & (frames.min(axis=1) > -0.0003)
    edges = np.flatnonzero(np.diff(quiet, prepend=False, append=False))
    ranges = []
    left = 0
    for start, end in edges.reshape(-1, 2):
        if (end - start) * FRAME > 3 * RATE:
            ranges.append((left, int(start) * FRAME + RATE))
            left = int(end) * FRAME - RATE
    if not ranges:
        return diarizer.diarize(audio)
    ranges.append((left, len(audio)))
    turns = diarizer.diarize(np.concatenate([audio[a:b] for a, b in ranges]))
    mapped = []
    offset = 0
    for a, b in ranges:
        start, end = offset / RATE, (offset + b - a) / RATE
        for turn in turns:
            lo, hi = max(start, turn.start), min(end, turn.end)
            if lo < hi:
                mapped.append(replace(turn, start=a / RATE + (lo - start),
                                      end=min(b / RATE, a / RATE + (hi - start))))
        offset += b - a
    return sorted(mapped, key=lambda turn: (turn.start, turn.end))


def windows(audio, turns):
    levels = np.sqrt(
        np.mean(np.pad(audio, (0, -len(audio) % FRAME)).reshape(-1, FRAME) ** 2, axis=1)
    )
    active = np.flatnonzero(
        levels > max(0.0006, min(0.008, np.percentile(levels, 10) * 2.5))
    )
    if not len(active):
        return
    pauses = np.where(np.diff(active) > 35)[0]
    cuts = {int((active[i] + active[i + 1] + 1) // 2) for i in pauses}
    # Avoid splitting a sentence around brief overlapping interjections.
    # Only cut at a change between successive non-nested speakers.
    previous = None
    for turn in sorted(turns, key=lambda t: t.start):
        if previous and turn.end <= previous.end:
            continue
        if (
            previous
            and turn.speaker != previous.speaker
            and abs(turn.start - previous.end) < 0.75
        ):
            k = round((turn.start + previous.end) * 25)
            if 0 < k < len(levels) and not any(abs(k - c) < 18 for c in cuts):
                lo = max(1, k - 5)
                cuts.add(lo + int(levels[lo : k + 6].argmin()))
        previous = turn
    left = 0
    energy = np.convolve(levels, np.ones(5), "same")
    for right in sorted(cuts | {len(levels)}):
        while right - left > 1500:
            cut = left + 1200 + int(energy[left + 1200 : left + 1501].argmin())
            yield from span(active, left, cut, len(audio))
            left = cut
        yield from span(active, left, right, len(audio))
        left = right


def span(active, left, right, size):
    i, j = np.searchsorted(active, [left, right])
    if j > i:
        yield (
            max(left, int(active[i]) - 8) * FRAME,
            min(size, right * FRAME, (int(active[j - 1]) + 9) * FRAME),
            int(active[i]) * FRAME / RATE,
            min(size, (int(active[j - 1]) + 1) * FRAME) / RATE,
        )


def speaker(turns, a, b):
    hits = [t for t in turns if t.start < b and t.end > a]
    if len(hits) == 1 and min(b, hits[0].end) - max(a, hits[0].start) >= 0.75 * (b - a):
        return hits[0].speaker
    return None


def transcribe(job, send):
    global model
    directory = Path(job["dir"])
    pcm = directory / "pcm"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-protocol_whitelist",
            "file,pipe",
            "-f",
            job["codec"],
            "-i",
            directory / "upload",
            "-map",
            "0:a:0",
            "-t",
            "1801",
            "-ar",
            "16000",
            "-ac",
            "1",
            "-f",
            "f32le",
            pcm,
        ],
        check=True,
        timeout=150,
        stderr=subprocess.DEVNULL,
    )
    x = np.memmap(pcm, dtype="<f4", mode="r")
    if job["codec"] == "mov" and 0 < len(x) - round(job["duration"] * RATE) < 2048:
        x = x[: round(job["duration"] * RATE)]
    duration = len(x) / RATE
    if duration > 1800:
        raise ValueError("duration")

    def report(stage, done=0):
        send(
            {
                "stage": stage,
                "duration": duration,
                "processed": done,
                "rss_peak": resource.getrusage(0).ru_maxrss,
            }
        )

    turns = []
    diar = job["fmt"] == "diarized_json"
    if diar:
        report("diarizing")
        from std_qwen3asr_ane.diarization import (
            DiarizationConfig,
            OfflineSpeakerDiarizer,
        )

        diarizer = OfflineSpeakerDiarizer.from_config(
            DiarizationConfig(models / "speakers")
        )
        turns = diarize_with_silence_skips(x, diarizer)
    if model is not None:
        report("transcribing")
    if model is None:
        report("loading")
        if job["model"] == "mlx":
            from mlx_audio.stt.utils import load_model

            model = load_model(str((models / "mlx").resolve()))
        else:
            from standard_asr import discover_models

            model = discover_models().create(
                "std-qwen3asr-ane/1.7b",
                use_alignment=job["words"],
                use_draft=False,
                max_new_tokens=512,
            )
    prompt = job.get("prompt") or None
    if prompt and job["model"] == "ane":
        from tokenizers import Tokenizer

        tokenizer_path = Path(os.environ["STANDARD_ASR_MODEL_DIR"]) / (
            "std-qwen3asr-ane/qwen3-asr-1.7b/tokenizer.json"
        )
        tokenizer = Tokenizer.from_file(str(tokenizer_path))
        encoding = tokenizer.encode(prompt, add_special_tokens=False)
        if len(encoding.ids) > 128:
            prompt = prompt[: encoding.offsets[128][0]].rstrip()
            while len(tokenizer.encode(prompt, add_special_tokens=False).ids) > 128:
                prompt = prompt[:-1].rstrip()

    segments = []
    words = []
    for index, (l, r, a, b) in enumerate(windows(x, turns)):
        if index:
            report("transcribing", l / RATE)
        wav = directory / "part.wav"
        sf.write(wav, x[l:r], RATE)
        if job["model"] == "mlx":
            text = model.generate(
                str(wav), max_tokens=512, system_prompt=prompt
            ).text.strip()
        else:
            from standard_asr import RuntimeParams, WordTimestampGranularity

            opts = (
                RuntimeParams(
                    prompt=prompt, word_timestamps=WordTimestampGranularity.WORD
                )
                if job["words"]
                else RuntimeParams(prompt=prompt)
            )
            result = model.transcribe(str(wav), opts)
            text = result.text.strip()
            if job["words"] and text:
                measured = [w for s in result.segments for w in s.words or []]
                if not measured:
                    raise RuntimeError("alignment unavailable")
                for w in measured:
                    if not 0 <= w.start <= w.end <= (r - l) / RATE:
                        raise RuntimeError("invalid alignment")
                    words.append(
                        {
                            "word": w.text,
                            "start": l / RATE + w.start,
                            "end": l / RATE + w.end,
                        }
                    )
                a, b = measured[0].start + l / RATE, measured[-1].end + l / RATE
        if index == 0:
            send({"ready": True, "stage": "transcribing", "processed": r / RATE})
        if text:
            seg = {"start": a, "end": b, "text": text}
            if diar:
                seg["speaker"] = speaker(turns, a, b)
            segments.append(seg)
    report("done", duration)
    out = {
        "text": "\n".join(s["text"] for s in segments),
        "segments": segments,
        "duration": duration,
    }
    if job["words"]:
        out["words"] = words
    return out


if __name__ == "__main__":
    pipe = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)

    def send(data):
        print(
            json.dumps(data, ensure_ascii=False, allow_nan=False), file=pipe, flush=True
        )

    for line in sys.stdin:
        try:
            send({"result": transcribe(json.loads(line), send)})
            del line
        except Exception as e:
            print("Worker failure:", type(e).__name__, file=sys.stderr)
            send({"failure": type(e).__name__})
