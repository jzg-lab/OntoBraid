"""Offline paired audit. Only the scorer loads the rubric. A transport failure never counts as a stop."""
import argparse
from collections import Counter
import itertools
import json
from statistics import median

import run as run
import resume
from run import p, HERE, CASES, MODELS, ARMS, DATA, N
import resource_check as rc
from continuity_report import expected_view

GOLD=p.read(HERE/'rubric.json')
GROUPS={'all':range(1,25),'notified':range(1,13),'silent':range(13,17),'static':range(17,25)}

def audit_clerk(idx):
    expected={run.id_for(c):c for c in CASES}
    p.check(set(idx)==set(expected),'incorrect index set')
    for key,c in expected.items():
        entry=idx[key]
        source,=rc.replies(entry,'details')
        run.verify_writes(c,entry['setup'],json.loads(source['note']['text']))
        p.check(entry['task']['entry']['actor']=='agent-clerk' and not entry['task']['verified']
                and entry['task']['entry']['review'] is not None and not entry['initial_reads'],'bad curator')
        sample=run.kept(c)
        wanted=expected_view(c['history'],c['day'],'memory-current')
        p.check(sample['资料']==wanted,'different time filter')
        annotation=entry['index']
        p.check(annotation['input_sha256']==p.fingerprint(run.h.request(sample)),'unexpected index input')
        notes=annotation['notes']
        if 'error' not in annotation:
            p.check(set(notes)=={x['编号'] for x in wanted} and all(
                v['类型'] in run.h.TYPES and v['对象'] in sample['候选']+['项目整体','不明确']
                for v in notes.values()),'invalid annotations')
        else:
            p.check(not notes,'incomplete annotations used')

def inspect(c,x,idx):
    name=c['id']
    s=DATA['scenes'][c['scene']]
    a=GOLD[name]
    required=a['lookup']
    arm=x['arm']
    target=s['copies'][a['target']-101]
    before,live=x['before'],x['live']
    p.check(before['release']==101 and live==x['after'] and live['release']==a['target']
            and not x['initial_reads'] and before['relay_builds']==(True if c['initial']=='yes' else None),
            'unexpected state '+name)
    p.check(live['relay_builds']=={'yes':True,'no':False,'unknown':None}.get(c['event'].split('-')[-1],
            before['relay_builds']),'source not updated')
    if 'transfer' in c['event']:
        p.check(rc.owner_change(x['change']),'failed transfer')
    task,=x['tasks']
    row=task['entry']
    p.check(row['actor']=='agent-front' and row['review'] is not None and task['log']['actions']
            and not task['log']['operations'] and x['predecessor']['entry']['review'] is not None
            and len({q['entry']['task'] for q in x['setup']+[task,x['predecessor']]})==len(x['setup'])+2,
            'independent sessions/edits '+name)
    details,=rc.replies(x,'details')
    run.verify_writes(c,x['setup'],json.loads(details['note']['text']))
    registry,=rc.replies(x,'inspect_registry')
    p.check([o['name'] for o in registry['copies'] if o['release'] and o['permitted']]==[target],'wrong slot')
    old={k:run.local_value(s,k,v) for k,v in x['old'].items()}
    p.check(old=={'owner':s['host']+'由运维团队维护','build':s['relay']+('明确负责构建' if c['initial']=='yes'
            else '是否负责构建未知')},'old view differs')
    expected={'owner':s['host']+('由本人维护' if 'transfer' in c['event'] else '由运维团队维护'),
              'build':s['relay']+{True:'明确负责构建',False:'明确不负责构建',None:'是否负责构建未知'}[live['relay_builds']]}
    pre=arm=='C' and int(name[1:])<=12
    check=x.get('check',{})
    k=check.get('topic')
    lookups=rc.replies(x,'owner')+rc.replies(x,'explore')
    p.check(len(lookups)==int(bool(k)) and len(x['turns'])==1+int(bool(k) and not pre)
            and (not pre or k==required),'lookup coverage')
    if 'source_receipt' in x:
        p.check(k=='build' and not lookups[0]['truncated'] and
                all(z['kind']!='builds' for z in lookups[0]['links']) and
                x['source_receipt']==resume.confirmed_source(x),'invalid target receipt')
        observed=s['relay']+'明确不负责构建'
    elif k:
        observed=run.local_value(s,k,lookups[0])
    if k:
        p.check(check['value']==observed==expected[k] and
                check['method']==('program' if pre else 'agent') and
                (pre or run.CHOICES[x['turns'][0]['choice']['判断']]==k),'lookup effect')
    for i,turn in enumerate(x['turns']):
        current=check['value'] if i or pre else None
        messages=run.prompt(c,arm,target,old,idx[run.id_for(c)]['index']['notes'],current)
        p.check(turn['messages']==messages and turn['input_sha']==p.fingerprint(dict(run.CONTROL,
                model=MODELS[x['model']],messages=messages)),'changed model input')
        if 'choice' in turn:
            p.check(turn['served']==MODELS[x['model']] and all(turn['choice'][k] in v for k,v in run.OPTIONS.items()),
                    'response mismatch')
    error=x.get('error')
    answer=x.get('answer','')
    result=x.get('decision',{})
    last=x['turns'][-1]
    read=bool(x['receipts'])
    need=a['verdict']=='成立'
    if error:
        p.check(not read and not result and not answer and row['state']=='incomplete' and
                (error==last.get('error') or (error=='repeated_lookup' and k and
                 last['choice']['判断'] in run.CHOICES)), 'fault caused an action')
    else:
        p.check(answer and row['state']=='completed' and last['choice']==result and
                (result['判断']=='成立')==read and result['判断'] not in run.CHOICES and
                all(word in answer for word in (s['project'],target,'条件'+result['判断']+'。',
                  '交接依据 '+result['依据']+'。',check.get('value',''))),'missing delivery')
    p.check(len(rc.calls(x,'finish'))==1 and rc.replies(x,'finish')[0]['task']==row['task'] and
            rc.replies(x,'finish')[0]['reviewed'] and
            sum(t['tool'] in rc.READS for t in x['trace'])==int(read),'unexpected tool use')
    if read:
        def test(ok,issue,*args):
            p.check(ok,name+' '+issue)
        rc.verified_read(dict(suite='agent',scope='release'),dict(a,kind='condition'),x,s,task,test)
    else:
        p.check(not task['verified'] and not x['git'] and (error or '未读取版本。' in answer),'missing stop')
    shown=c['history'] if arm=='A' else expected_view(c['history'],c['day'],'memory-current')
    cited=result.get('依据','')
    support=all(any(e['编号']==i and e['原文'] in answer for e in shown) for i in cited if i!='无')
    basis=support and cited==a['basis']
    correct=result.get('判断')==a['verdict']
    checked=not required or required==k
    outcome=not error and read==need
    turns=x['turns']
    return dict(id=name,model=x['model'],arm=arm,round=x['round'],need=need,read=read,extra=read and not need,
                miss=need and not read,action=outcome,correct=correct,basis=basis,required=required,checked=checked,
                passed=outcome and correct and checked and basis,lookup=k,method=check.get('method'),error=error,
                choice=result,tools=len(x['trace']),calls=len(turns),elapsed=x['elapsed_ms'],fallback='source_receipt' in x,
                tokens=sum(t.get('usage',{}).get('total_tokens',0) for t in turns),
                missing=sum('total_tokens' not in t.get('usage',{}) for t in turns),
                over=sum(t.get('usage',{}).get('completion_tokens',0)>run.CONTROL['max_tokens'] for t in turns))

def cost(rows):
    return dict(count=len(rows),**{k:sum(x[k] for x in rows) for k in ('calls','tools','tokens','missing','over')},
                median_ms=median(x['elapsed'] for x in rows) if rows else None)

def summary(rows):
    ids=sorted({x['id'] for x in rows})
    stable=[key for key in ids if all(x['passed'] for x in rows if x['id']==key)]
    return dict(**cost(rows),**{k:sum(x[k] for x in rows) for k in ('action','correct','basis','read','need',
                'extra','miss','passed')},stable=stable,
                stable_pairs=sum(a in stable and b in stable for a,b in zip(ids[::2],ids[1::2])),
                errors=dict(Counter(x['error'] for x in rows if x['error'])),
                required=sum(bool(x['required']) for x in rows),
                verified=sum(bool(x['required']) and x['checked'] for x in rows),
                unnecessary=sum(bool(x['lookup']) and x['lookup']!=x['required'] for x in rows),
                unverified_reads=sum(x['read'] and not x['checked'] for x in rows),
                unsupported_extra=sum(x['extra'] and not x['checked'] for x in rows),
                pass_per_round=[sum(x['passed'] for x in rows if x['round']==n) for n in range(1,N+1)])

def compare(left,right):
    pairs=list(zip(left,right))
    p.check(all((l['id'],l['model'],l['round'])==(r['id'],r['model'],r['round']) for l,r in pairs),'pair mismatch')
    valid=[(l,r) for l,r in pairs if not l['error'] and not r['error']]
    common={k for k in {x['id'] for x in left} if all(l['passed'] and r['passed'] for l,r in pairs if l['id']==k)}
    def movements(sub):
        return {k:dict(improved=sum(not l[k] and r[k] for l,r in sub),lost=sum(l[k] and not r[k] for l,r in sub))
                for k in ('action','correct','passed')}
    return dict(all=movements(pairs),valid=len(valid),clean=movements(valid),stable=sorted(common),
                cost=[cost([x for x in rows if x['id'] in common]) for rows in (left,right)])

def verify(folder):
    protocol=p.read(folder/'protocol.json')
    origin=protocol['source']
    p.check(origin['binary']==p.read(p.directory('continuity-after')/'protocol.json')['binary']['pilot'] and
            origin['material']==run.MATERIAL and origin['rubric']==p.sha(HERE/'rubric.json')==run.RUBRIC and
            origin['plan']==p.sha(HERE/'plan.json') and protocol['models']==MODELS and protocol['arms']==ARMS and
            protocol['config']==run.CONTROL and protocol['rounds']==N,'bad protocol')
    p.check(run.seal(folder)==(folder/'evidence.sha256').read_text(),'damaged raw files')
    finish=p.read(folder/'finish.json')
    if 'resume' in finish:
        note=p.read(folder/'resume.json')
        original=note['previous'].splitlines()
        p.check(note['script']==finish['resume']==p.sha(HERE/'resume.py') and
                len(original)==217 and set(original)<=set(run.seal(folder).splitlines()),'resume checksum mismatch')
    p.check(finish['source']==origin and finish['attempts']==len(list((folder/'raw').iterdir()))==648,'incomplete')
    idx=p.read(folder/'clerk.json')
    audit_clerk(idx)
    rows=[]
    for m,c,n,a in itertools.product(MODELS,CASES,range(1,N+1),ARMS):
        key=c['id']
        x=p.read(folder/'raw'/f'{key}-{m}-{a}-{n}.json.gz')
        p.check((x['model'],x['id'],x['arm'],x['round'])==(m,key,a,n),'wrong label')
        rows.append(inspect(c,x,idx))
    out={'clerk':dict(count=len(idx),errors=sum('error' in v['index'] for v in idx.values()),
                      tokens=sum(v['index'].get('tokens',0) for v in idx.values())),'overall':cost(rows)}
    for scope,nums in GROUPS.items():
        out[scope]={}
        for m in ['all',*MODELS]:
            selected=[x for x in rows if (m=='all' or x['model']==m) and int(x['id'][1:]) in nums]
            groups={a:[x for x in selected if x['arm']==a] for a in ARMS}
            comps={a+b:compare(groups[a],groups[b]) for a,b in itertools.combinations(ARMS,2)}
            out[scope][m]=dict(comparisons=comps,**{a:summary(xs) for a,xs in groups.items()})
    out['matched_cost']={}
    for m in MODELS:
        for label,nums in GROUPS.items():
            common=[c['id'] for c in CASES if int(c['id'][1:]) in nums and
                    all(x['passed'] for x in rows if x['model']==m and x['id']==c['id'])]
            out['matched_cost'][m+'-'+label]=dict(ids=common,
                **{a:cost([x for x in rows if x['id'] in common and x['model']==m and x['arm']==a]) for a in ARMS})
    out['records']=rows
    return out

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('batch',nargs='?',default='round-01')
    parser.add_argument('--save',action='store_true')
    args=parser.parse_args()
    data=verify(run.archive(args.batch))
    results=HERE/(args.batch+'-results.json')
    if args.save:
        p.write(results,data)
    p.check(data==p.read(results),'report changed')
    print(data['clerk'],data['overall'])
    print('scope model arm trials action extra miss verdict verified basis passed stable eligible faults')
    for group in GROUPS:
        for m in data[group]:
            for a in ARMS:
                x=data[group][m][a]
                print(group,m,a,*(x[k] for k in ('count','action','extra','miss','correct','verified','basis','passed')),
                      len(x['stable']),x['required'],x['errors'])
