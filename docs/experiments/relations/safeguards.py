"""Compare frozen artifacts by case. A regression in one specialty cannot be averaged away."""
from pathlib import Path
import json,gzip,sys,hashlib
from lab import W,BREADTH,write

def read(p):
    return json.loads(p.read_text()) if p.suffix!='.gz' else json.loads(gzip.decompress(p.read_bytes()))
def snapshot(folder,tag):
    protocol=read(folder/'protocol.json')
    finish=read(folder/'finish.json')
    metrics=read(folder/'metrics.json')['by_case']
    assert finish['source_unchanged'] and len(metrics)==len(protocol['questions'])
    return dict(tag=tag,**{k:protocol[k] for k in ['repeat','source','questions','model','binary','variant']},cases=metrics)
def cohort(x,y):
    keys=x['cases'].keys() & y['cases'].keys()
    comparable=(x['source']==y['source'] and x['model']==y['model'] and x['binary']==y['binary']
                and x['variant']==y['variant'] and x['repeat']==y['repeat'] and x['questions']==y['questions'])
    if any(x['questions'][k]!=y['questions'][k] for k in keys):
        raise ValueError("different questions")
    def passed(a):return a['status']=='pass'
    rows=[]
    for k in sorted(keys):
        a,b=x['cases'][k],y['cases'][k]
        rows.append(dict(key=k,before=passed(a),after=passed(b),errors=b['errors'],critical=b['critical'],
                         newly_critical=bool(b['critical'] and not a['critical']),attempts=b['attempts'],
                         passed=b['passed'],reads=b['reads']))
    return dict(same=comparable,missing=sorted(x['cases'].keys()-keys),extra=sorted(y['cases'].keys()-keys),
                lost=[r['key'] for r in rows if r['before'] and not r['after']],
                gained=[r['key'] for r in rows if r['after'] and not r['before']],
                critical=[r['key'] for r in rows if r['critical']],records=rows)

def verify(tag):
    folder=W/'host/docs/experiments/benchmark/runs'/tag
    first={k:read(BREADTH/'results'/('vendored01-'+k+'.json.gz')) for k in ['metrics','protocol']}
    old=first['protocol']|dict(cases=first['metrics']['by_case'])
    new=snapshot(folder,tag)
    result=cohort(old,new)
    print(tag,'strictly same',result['same'],'total',len(result['records']),'lost',len(result['lost']),
          'gained',len(result['gained']),'critical',len(result['critical']))
    body=dict(tag=tag,version=hashlib.sha256((folder/'evidence.sha256').read_bytes()).hexdigest(),
              driver=new['source']['driver'],judge=new['source']['judge'],**result)
    write(W/(tag+'.graded'),[body])
if __name__=='__main__':
    for name in sys.argv[1:]:verify(name)
