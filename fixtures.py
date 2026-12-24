"""Generate a reproducible local synthetic meeting, independent of private recordings."""

import json
import random
import subprocess as sp
from pathlib import Path

import numpy as np

folder = Path(".fixtures")
folder.mkdir(exist_ok=True)
voices = [
    "Tingting",
    "Eddy (中文（中国大陆）)",
    "Flo (中文（中国大陆）)",
    "Grandpa (中文（中国大陆）)",
]
lines = [
    "大家好，今天我们讨论下周的工作计划。请大家依次介绍项目进展，最后留出时间回答问题。",
    "昨天我们完成了现场测试，发现会议室靠窗的位置有些吵。下午我会再去检查一下设备。",
    "关于这次活动，报名人数已经超过预期。我们准备增加座位，还需要安排两位同事负责接待。",
    "好的，我来整理今天的会议记录。请大家在周五之前确认各自的任务，有问题随时联系我。",
]
random.seed(71)
audio = np.zeros(900 * 16000, dtype="float32")
ref = []
for i in range(79):
    v = i % 4
    text = random.choice(lines)
    p = folder / f"{v}-{lines.index(text)}.aiff"
    if not p.exists():
        sp.run(["say", "-v", voices[v], "-r", "285", "-o", p, text], check=True)
    x = np.frombuffer(
        sp.check_output(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                p,
                "-ar",
                "16000",
                "-ac",
                "1",
                "-f",
                "f32le",
                "-",
            ]
        ),
        dtype="<f4",
    )
    if len(x) > 10.9 * 16000:
        x = np.frombuffer(
            sp.check_output(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-i",
                    p,
                    "-af",
                    f"atempo={len(x) / 160000}",
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-f",
                    "f32le",
                    "-",
                ]
            ),
            dtype="<f4",
        )
    start = int((i * 900 / 79 + 0.2) * 16000)
    audio[start : start + len(x)] = x
    ref.append(
        {
            "start": start / 16000,
            "end": (start + len(x)) / 16000,
            "voice": v,
            "text": text,
        }
    )
for name, n, seconds in [("short", 1, 11.3), ("meeting", 79, 900)]:
    (folder / f"{name}.json").write_text(json.dumps(ref[:n], ensure_ascii=False))
    sp.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "f32le",
            "-ar",
            "16000",
            "-ac",
            "1",
            "-i",
            "-",
            "-b:a",
            "64k",
            folder / f"{name}.m4a",
        ],
        input=audio[: int(seconds * 16000)].tobytes(),
        check=True,
    )
