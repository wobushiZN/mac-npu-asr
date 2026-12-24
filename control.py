import os
import subprocess
import sys
from pathlib import Path

import psutil

pid = Path(".state/pid")
if pid.exists():
    try:
        p = psutil.Process(int(pid.read_text()))
        if p.cmdline()[-1:] == ["launch.py"] and p.cwd() == os.getcwd():
            p.terminate()
            p.wait(12)
    except psutil.NoSuchProcess:
        pass
    pid.unlink(missing_ok=True)
if sys.argv[1] == "start":
    with open(".state/service.log", "ab") as log:
        p = subprocess.Popen(
            ["./run", "serve"], stdin=-3, stdout=log, stderr=log, start_new_session=True
        )
        pid.write_text(str(p.pid))
