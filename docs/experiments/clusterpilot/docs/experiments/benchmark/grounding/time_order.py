"""Repeat the archived same-second vs delayed experiment on a fresh build, without an API."""
import sys
from experiment import r, p, z, HERE
sys.path.insert(0,str(z.HERE))
import timing

FILE = HERE/'time-order.json.gz'

def sample():
    p.check(not FILE.exists(),'existing sample')
    rows=[]
    for _ in range(6):
        for delay in (0, 1.1):
            rows.append(timing.one(delay))
    p.write(FILE, dict(binary=p.sha(r.BIN), runner=p.sha(z.HERE/'timing.py'), rows=rows))


def audit():
    data=p.read(FILE)
    timing.stats(data)
    for v in data['rows']:
        p.check(v['live']['builder_version']==2 and v['live']['relay_builds'] is False, 'not retracted')
        p.check(not any(e['kind']=='builds' for e in v['after_graph']['links']), 'old assignment survived')
        p.check(v['notice_log']['entry']['review']['corrected']==[{'link':52}], 'wrong graph correction')


if __name__=='__main__':
    if '--sample' in sys.argv:
        sample()
    audit()
