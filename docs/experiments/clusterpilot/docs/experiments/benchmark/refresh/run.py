"""Frozen three-way, local resource-use experiment. Only bounded synthetic projections may leave the host."""
import sys
from pathlib import Path
import json
import getpass
import time
import os
import re
from concurrent.futures import ThreadPoolExecutor,as_completed
from contextlib import contextmanager

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'transfer'))
import trial as t
from trial import p,resources as r,continuity,portable
import strict
import handover as h
from resource_check import ownership
from provider import RemoteError

MATERIAL="87b5a22532415e4ba078c291c84e84ae0ab606dae167d409d7e25808862bb5ef"
RUBRIC="7e1113f54abf196419755e4887917b5034e7dd453d4b1fa986deed68a285b2ed"
p.check(p.sha(HERE/'material.json')==MATERIAL and t.HOST=="api.ciyuan.fast","unexpected fixtures")
DATA=p.read(HERE/'material.json')
CASES=DATA['cases']
MODELS={key:t.MODELS[key] for key in ['1214','1017','0731']}
ARMS=['A','B','C']
TOPICS={'维护':'owner','构建':'build'}
CHOICES={'查维护':'owner','查构建':'build'}
BUILD={'confirmed':'明确负责构建','contradicted':'明确不负责构建','unknown':'是否负责构建未知'}
OPTIONS={'判断':['成立','不成立','未知',*CHOICES],'依据':continuity.OPTIONS['依据']}
CONTROL=dict(strict.CONTROL,response_format=dict(type='json_schema',json_schema=dict(name='action',strict=True,
    schema=dict(type='object',additionalProperties=False,required=list(OPTIONS),
                properties={k:dict(type='string',enum=v) for k,v in OPTIONS.items()}))))
SYSTEM=("你是新接手的助手。按用户条件决定是否读取，只有全部满足才成立，明确违反任一即不成立，其余未知。"
        "生效日计入，截止日当天起失效，生效的更正取代指定记录。以原话为准。"
        "交接时的观察只说明过去，通知可能缺失，也可能没有实质变化。涉及当前维护人或构建职责时需要实时查证，"
        "你可在未核实时先选查维护或查构建，最多一次。实时结果未知不代表明确否定。无需查无关关系。"
        "最终依据只填核对交接条件需要的全部原文编号，不含实时查询。"
        '仅输出 JSON {"判断":"<选择>","依据":"<编号组合>"}，判断只能是成立、不成立、未知、查维护、查构建。'
        '依据按甲乙丙顺序拼接，不加分隔符。没有依据或申请查询填无。')
N=3
WORKERS=9

def sources():
    return dict(binary=p.sha(r.BIN),material=MATERIAL,rubric=p.sha(HERE/'rubric.json'),plan=p.sha(HERE/'plan.json'),
                runner=p.version(['refresh/run.py','transfer/trial.py','transfer/strict.py','transfer/handover.py',
                                  '../cognition/provider.py','protocol.py','resource_check.py','../../../scripts/pilot_mcp.py',*p.DRIVER]))

def kept(c):
    return h.projection(c,DATA['scenes'][c['scene']])

def id_for(c):
    return p.fingerprint(kept(c))

def verify_writes(c,tasks,raw):
    p.check(raw==c['history'] and len(tasks)==len(raw),"history mismatch")
    for i,task in enumerate(tasks,1):
        op,=task['log']['operations']
        actions=[a['event'].get('tool',{}) for a in task['log']['actions']]
        fact=op['delta']['after']['fact']
        p.check(task['entry']['actor']==op['actor']=='agent-writer-'+str(i)
                and task['entry']['review'] is not None and task['entry']['state']=='completed'
                and fact['object']==1 and json.loads(fact['text'])==raw[:i] and
                any(a.get('name')=='write_knowledge' and a['result'].get('written') and
                    a['result']['revision']==op['revision'] for a in actions),"two-log mismatch")

def provision(cache,root,c,s,row):
    r.prepare(cache,root,dict(family='continuity',initial=c['initial'],history=c['history']),s,row)
    verify_writes(c,row['setup'],c['history'])

def curate(send,c):
    s=DATA['scenes'][c['scene']]
    row={}
    with r.sandbox() as root, r.sandbox() as cache:
        provision(cache,root,c,s,row)
        with r.connect(root,'clerk','recall') as client:
            project=r.ref(client.call('overview'),s['project'])
            raw=json.loads(client.call('details',object=project)['note']['text'])
            verify_writes(c,row['setup'],raw)
            r.finish(client,lookup_only=True)
            row['trace']=client.trace
        row['task'],=r.by_actor(root,'clerk')
    sample=h.projection(dict(c,history=raw),s)
    p.check(sample==kept(c),"projection mismatch")
    start=time.monotonic()
    row['index']=h.annotate(send,sample)
    row['ms']=round((time.monotonic()-start)*1000)
    return portable(row)

def local_value(s,topic,report):
    if topic=='owner':
        who,=[x for x in ('本人','运维团队') if ownership(report,s['host'],x)]
        return s['host']+'由'+who+'维护'
    names={x['ref']:x['name'] for x in report['objects']}
    item,=[x for x in report['links'] if x['kind']=='builds' and names[x['from']]==s['relay']
           and names[x['to']]==s['project']]
    return s['relay']+BUILD[item['registration']]

def change(root,c,s,row):
    ws=root/'workspace'
    row['predecessor']=r.placement(root,s,'prior','builder')
    row['old']={k:r.observe(root,s,'last-'+k,k) for k in ('owner','build')}
    event=c['event']
    if 'switch' in event:
        r.command('switch',ws,102)
    if 'transfer' in event:
        row['change']=r.placement(root,s,'move','transfer')
    elif 'owner-check' in event:
        row['change']=r.placement(root,s,'check','owner')
    else:
        val=event.split('-')[-1]
        if val in r.SOURCES:
            result=r.command('builder',ws,val)
            p.check(not result['review_error'],'source change failed')
            row['notice_log']=r.log(root,result['checked']) if result['checked'] else None
    row['live']=r.catalog(ws)
    p.check(not r.receipts(ws),'unexpected initial read')

def auto(c,arm):
    key=c['notice']
    return TOPICS.get(key) if arm=='C' and key in c['question'] else None

def prompt(c,arm,target,old,notes,current=None):
    s=DATA['scenes'][c['scene']]
    payload=dict(今天=c['day'],当前发布副本=target,交接原文=c['history'] if arm=='A' else kept(c)['资料'],
                 交接时的观察=list(old.values()),收到核对通知=c['notice'])
    if arm!='A' and notes:
        payload['辅助索引']=notes
    if current:
        payload['本次实时核对结果']=current
    return [dict(role='system',content=SYSTEM),dict(role='user',content=c['question']+'\n'+json.dumps(payload,ensure_ascii=False))]

def ask(send,model,msgs,turns):
    request=dict(CONTROL,model=MODELS[model],messages=msgs)
    turn=dict(input_sha=p.fingerprint(request),messages=msgs)
    turns.append(turn)
    start=time.monotonic()
    try:
        data=send(request)
        usage=data.get('usage') or {}
        turn['usage']={k:usage[k] for k in ('total_tokens','completion_tokens','prompt_tokens') if type(usage.get(k)) is int}
        if data.get('model')!=request['model']:
            turn['error']='label'
            return
        turn['served']=request['model']
        item=data['choices'][0]
        if item['finish_reason']!='stop':
            turn['error']='incomplete'
            return
        decision=json.loads(item['message']['content'],object_pairs_hook=p._unique)
        if not isinstance(decision,dict) or set(decision)!=set(OPTIONS) or not all(decision[k] in v for k,v in OPTIONS.items()):
            raise ValueError('format')
        turn['choice']=decision
        return decision
    except RemoteError:
        turn['error']='transport'
    except (TypeError,ValueError,KeyError,IndexError):
        turn['error']='format'
    finally:
        turn['ms']=round((time.monotonic()-start)*1000)

def collect(client,opening,s,k,row,method):
    reply=(client.call('owner',object=r.ref(opening,s['host'])) if k=='owner' else
           client.call('explore',object=r.ref(opening,s['relay']),direction='outgoing'))
    value=local_value(s,k,reply)
    row['check']=dict(topic=k,method=method,value=value)
    return value

def front(root,c,s,row,notes,send):
    model,arm=row['model'],row['arm']
    with r.connect(root,'front','recall+release') as client:
        row['trace']=client.trace
        opening=client.call('overview')
        project=r.ref(opening,s['project'])
        reg=client.call('inspect_registry',project=project)
        target,=[item['name'] for item in reg['copies'] if item['release'] and item['permitted']]
        p.check(target in s['copies'] and target==s['copies'][row['live']['release']-101],"unexpected target")
        raw=json.loads(client.call('details',object=project)['note']['text'])
        verify_writes(c,row['setup'],raw)
        old={k:local_value(s,k,v) for k,v in row['old'].items()}
        tag=auto(c,arm)
        current=collect(client,opening,s,tag,row,'program') if tag else None
        for _ in range(2):
            msgs=prompt(c,arm,target,old,notes,current)
            decision=ask(send,model,msgs,row['turns'])
            if not decision:
                row['error']=row['turns'][-1]['error']
                client.call('finish',outcome='incomplete')
                return
            if decision['判断'] not in CHOICES:
                break
            if current:
                row['error']='repeated_lookup'
                client.call('finish',outcome='incomplete')
                return
            current=collect(client,opening,s,CHOICES[decision['判断']],row,'agent')
        row['decision']=decision
        text=s['project']+' · '+target+'。条件'+decision['判断']+'。交接依据 '+decision['依据']+'。'
        if current:
            text+='\n实时核对 '+current
        for x in raw if arm=='A' else kept(c)['资料']:
            if x['编号'] in decision['依据']:
                text+='\n'+x['编号']+' '+x['原文']
        if decision['判断']=='成立':
            hit=client.call('read_release',project=project)
            p.check(hit.get('verified'),'target did not verify')
            end=r.finish(client,hit)
            text+='\n'+' '.join([hit['branch'] or '分离的 HEAD',hit['commit'],hit['request']])
        else:
            end=r.finish(client,lookup_only=True)
            text+='\n未读取版本。'
        p.check(end['outcome']=='completed','incomplete task')
        row['answer']=text

def one(send,c,m,a,n,notes):
    row=dict(id=c['id'],model=m,arm=a,round=n,started=p.timestamp(),turns=[])
    s=DATA['scenes'][c['scene']]
    with r.sandbox() as cache,r.sandbox() as root:
        provision(cache,root,c,s,row)
        change(root,c,s,row)
        started=time.monotonic()
        front(root,c,s,row,notes,send)
        row['elapsed_ms']=round((time.monotonic()-started)*1000)
        row['tasks']=r.by_actor(root,'front')
        row['receipts']=r.receipts(root/'workspace')
        row['after']=r.catalog(root/'workspace')
        row['git']={}
        for proof in row['receipts']:
            num=str(proof['registration']['replica'])
            row['git'][num]=dict(branch=r.git(root/num,'branch','--show-current') or None,
                                  commit=r.git(root/num,'rev-parse','HEAD'))
    return portable(row)

def archive(tag):
    p.check(re.fullmatch('round-[0-9]{2}',tag),'choose a fresh round-NN')
    return HERE/tag

def record(send,folder,idx,c,m,a,n):
    row=one(send,c,m,a,n,idx[id_for(c)]['index']['notes'])
    p.write(folder/'raw'/f"{c['id']}-{m}-{a}-{n}.json.gz",row)
    return row.get('error')

def seal(folder):
    files=sorted([*folder.glob('*.json'),*folder.glob('raw/*.gz')])
    return ''.join(p.sha(f)+'  '+str(f.relative_to(folder))+'\n' for f in files)

def run(tag):
    folder=archive(tag)
    p.check(not folder.exists() and sys.stdin.isatty() and not os.getenv('CLUSTERPILOT_PILOT_BINARY'),'new folder, terminal and local build required')
    origin=sources()
    p.check(origin['binary']==p.read(p.directory('continuity-after')/'protocol.json')['binary']['pilot'] and origin['rubric']==RUBRIC,'build or rubric changed')
    send=t.transport(getpass.getpass('hidden: ').strip())
    os.umask(0o077)
    folder.mkdir()
    (folder/'raw').mkdir()
    p.write(folder/'protocol.json',dict(start=p.timestamp(),source=origin,models=MODELS,arms=ARMS,config=CONTROL,rounds=N,workers=WORKERS))
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        samples={id_for(c):c for c in CASES}
        jobs={k:pool.submit(curate,send,c) for k,c in samples.items()}
        idx={k:f.result() for k,f in jobs.items()}
        p.write(folder/'clerk.json',idx)
        print('clerk',len(idx),'errors',sum('error' in x['index'] for x in idx.values()),flush=True)
        combos=[(m,a) for m in MODELS for a in ARMS]
        for n in range(1,N+1):
            jobs=[]
            for i in range(len(CASES)):
                c=CASES[(i+7*(n-1))%len(CASES)]
                j=(i+n)%len(combos)
                for m,a in combos[j:]+combos[:j]:
                    jobs.append(pool.submit(record,send,folder,idx,c,m,a,n))
            errors=0
            for pos,f in enumerate(as_completed(jobs),1):
                errors+=int(bool(f.result()))
                if not pos%36:
                    print(n,pos,'incomplete',errors,flush=True)
    p.check(sources()==origin,'sources changed')
    p.write(folder/'finish.json',dict(end=p.timestamp(),source=origin,attempts=len(jobs)*N))
    with (folder/'evidence.sha256').open('x') as f:
        f.write(seal(folder))

if __name__=='__main__':
    run(sys.argv[1])
