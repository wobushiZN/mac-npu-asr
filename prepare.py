import os
import hashlib
import subprocess
import sys
from pathlib import Path

from std_qwen3asr_ane.diarization import DIARIZATION_ARTIFACTS

models = Path(os.getenv("LISTEN_MODELS", ".models"))
root = models / "speakers"
root.mkdir(parents=True, exist_ok=True)
for a in DIARIZATION_ARTIFACTS:
    p = root / a.filename
    if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != a.sha256:
        subprocess.run(
            ["curl", "-fsSL", "--retry", "3", a.url, "-o", str(p)], check=True
        )
        if hashlib.sha256(p.read_bytes()).hexdigest() != a.sha256:
            raise ValueError(a.filename)
if "mlx" in sys.argv:
    from huggingface_hub import snapshot_download

    snapshot_download("mlx-community/Qwen3-ASR-1.7B-8bit", local_dir=models / "mlx")
