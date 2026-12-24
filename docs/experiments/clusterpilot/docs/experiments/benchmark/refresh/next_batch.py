"""For a separately authorised new batch only. Use the validated missing-edge handling from the start."""
import sys
from unittest.mock import patch
import run
import resume

original=run.sources

def version():
    return dict(original(),fallback=run.p.sha(run.HERE/'resume.py'),entry=run.p.sha(run.HERE/'next_batch.py'))

if __name__=='__main__':
    with patch.multiple(run,collect=resume.collect,sources=version):
        run.run(sys.argv[1])
