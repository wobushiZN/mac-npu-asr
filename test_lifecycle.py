"""Run isolated recovery/cleanup tests without touching real job storage."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class Recovery(unittest.TestCase):
    def test_retention(self):
        code = """
import asyncio, time
from pathlib import Path
import server as s
async def check():
    row=dict(id='one',hash='a',status='processing',dir='.state/job-one',async_poll=True)
    s.jobs['one']=row
    s.save(row)
    s.save(row,status='completed',text='中文 A',segments=[dict(text='中文 A')])
    assert s.db.execute('select count(*) from jobs').fetchone()[0]==0
    assert s.db.execute('select chars from daily').fetchone()[0]==3
    assert '中文'.encode() not in Path('.state/jobs.db').read_bytes()
    assert (await s.poll('one'))['text']=='中文 A'
    assert 0<row['expires']-time.monotonic()<=60
    row['expires']=0
    s.prune()
    assert 'one' not in s.jobs
    lost=dict(id='lost',hash='c',status='processing',dir='.state/job-lost')
    s.jobs['lost']=lost
    s.save(lost)
    Path('.state/job-orphan').mkdir()
    async with s.lifespan(s.app):
        await asyncio.sleep(.4)
        assert s.jobs['lost']['status']=='failed'
        assert not Path('.state/job-orphan').exists()
        assert s.db.execute('select count(*) from jobs').fetchone()[0]==0
asyncio.run(check())
"""
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(
                [sys.executable, "-c", code],
                cwd=folder,
                env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parent)},
                check=True,
            )
