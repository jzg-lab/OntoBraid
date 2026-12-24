"""Offline timing control, no model and no version reads. Same event, different elapsed time."""
import time
import sys
from run import p, HERE, r, portable, CASES, DATA, provision, sources
from resume import confirmed_source

def one(delay):
    c=CASES[7]
    s=DATA['scenes'][c['scene']]
    v={}
    with r.sandbox() as root,r.sandbox() as cache:
        provision(cache,root,c,s,v)
        v['prior']=r.placement(root,s,'prior','builder')
        v['before_graph']=r.observe(root,s,'before','duty')
        time.sleep(delay)
        change=r.command('builder',root/'workspace','no')
        v['live']=r.catalog(root/'workspace')
        v['notice_log']=r.log(root,change['checked'])
        confirmed_source(v)
        v['after_graph']=r.observe(root,s,'after','duty')
        p.check(not r.receipts(root/'workspace'),'unexpected side effect')
    return portable(dict(delay=delay,**v))

def stats(data):
    p.check(len(data['rows'])==12 and data['runner']==p.sha(HERE/'timing.py'),'invalid control')
    for v in data['rows']:
        confirmed_source(v)
        p.check(any(e.get('registration')=='confirmed' for e in v['before_graph']['links']),'initial edge')
        edges=[e['registration'] for e in v['after_graph']['links'] if e['kind']=='builds']
        p.check(edges in (['contradicted'],[]) and not v['after_graph']['truncated'],'edge state')
        print(v['delay'],v['notice_log']['entry']['started']-v['prior']['entry']['ended'],
              edges or 'removed',v['notice_log']['entry']['review']['corrected'])

if __name__=='__main__':
    file=HERE/'timing.json'
    if '--sample' in sys.argv:
        p.check(not file.exists(),'archive already exists')
        p.write(file,dict(source=sources(),runner=p.sha(HERE/'timing.py'),
                          rows=[one(delay) for _ in range(6) for delay in [0,1.1]]))
    stats(p.read(file))
