"""Resume only unsent trials. Keep the original runner, the curator output and completed evidence immutable."""
import run as core
from run import (HERE, N, WORKERS, CASES, ARMS, MODELS, archive, p, record, seal, sources,
                 t, os, getpass, sys, ThreadPoolExecutor, as_completed, r)
from unittest.mock import patch

BASE=core.collect

def confirmed_source(row):
    notice=row.get('notice_log') or {}
    log=notice.get('log',{}).get('actions',[])
    checks=[a['event']['tool']['result'] for a in log if a['event'].get('tool',{}).get('name')=='builder_registry']
    runs=[a['event']['execution'] for a in log if 'execution' in a['event']]
    p.check(len(checks)==len(runs)==1 and notice['entry']['actor']=='registry'
            and checks[0]['registry_check']==runs[0]['request'] and runs[0]['inspected']==[{'link':52}]
            and checks[0]['registered'] is row['live']['relay_builds'] is False,'no current proof')
    return checks[0]['registry_check']

def collect(client,opening,s,k,row,method):
    if k!='build':
        return BASE(client,opening,s,k,row,method)
    reply=client.call('explore',object=r.ref(opening,s['relay']),direction='outgoing')
    if not reply['truncated'] and not any(edge['kind']=='builds' for edge in reply['links']):
        # A reviewed retraction can remove the edge. Its absence alone has no truth value.
        row['source_receipt']=confirmed_source(row)
        value=s['relay']+core.BUILD['contradicted']
    else:
        value=core.local_value(s,k,reply)
    row['check']=dict(topic=k,method=method,value=value)
    return value

def pending(folder):
    for n in range(1,N+1):
        queue=[]
        combos=[(m,a) for m in MODELS for a in ARMS]
        for i in range(len(CASES)):
            c=CASES[(i+7*(n-1))%len(CASES)]
            j=(i+n)%len(combos)
            for m,a in combos[j:]+combos[:j]:
                file=folder/'raw'/f"{c['id']}-{m}-{a}-{n}.json.gz"
                if not file.exists():
                    queue.append((c,m,a,n))
        yield queue

def resume(folder):
    origin=sources()
    proto=p.read(folder/'protocol.json')
    p.check(sys.stdin.isatty() and not os.getenv('CLUSTERPILOT_PILOT_BINARY') and proto['source']==origin and
            proto['config']==core.CONTROL and not (folder/'finish.json').exists(),'wrong origin')
    jobs=list(pending(folder))
    p.check([len(q) for q in jobs]==[1,216,216] and jobs[0][0][0]['id']=='Z08' and
            jobs[0][0][1:]==('1214','C',1),'unexpected missing trials')
    before=seal(folder)
    idx=p.read(folder/'clerk.json')
    send=t.transport(getpass.getpass('hidden: ').strip())
    os.umask(0o077)
    revision=p.sha(HERE/'resume.py')
    p.write(folder/'resume.json',dict(start=p.timestamp(),script=revision,previous=before,
            note='首轮 Z08 1214 C 在模型调用前缺少构建边而中止。保留 215 份原件及初始标注，补做这一题和原定第二、三轮。仅在关系已删且有当前目标登记回执时补取相同的明确否定。'))
    with patch.object(core,'collect',collect),ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for group in jobs:
            futures=[pool.submit(record,send,folder,idx,*args) for args in group]
            issues=0
            for pos,f in enumerate(as_completed(futures),1):
                issues+=int(bool(f.result()))
                if pos==len(group) or pos%36==0:
                    print(group[0][-1],pos,'incomplete',issues,flush=True)
    p.check(origin==sources() and revision==p.sha(HERE/'resume.py'),'source changed')
    p.check(set(before.splitlines())<=set(seal(folder).splitlines()) and not any(pending(folder)),'archive mismatch')
    p.write(folder/'finish.json',dict(end=p.timestamp(),source=origin,attempts=648,resume=revision))
    with (folder/'evidence.sha256').open('x') as f:
        f.write(seal(folder))

if __name__=='__main__':
    resume(archive('round-01'))
