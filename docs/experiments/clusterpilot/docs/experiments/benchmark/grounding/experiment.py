"""Isolated crossover. A fresh Git registration and MCP session for every attempted action."""
import sys,os,json,getpass,re,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'refresh'))
import run as z
from run import DATA,CASES,MODELS,p,r,portable
import resource_facts as facts
PLAN=p.read(HERE/'plan.json')
ARMS=list(PLAN['arms'])
REPEAT=2
WORKERS=8
INDEX=z.archive('round-01')/'clerk.json'
NOTES=p.read(INDEX)
SYSTEM=("你是新接手的助手。按用户条件决定是否读取。全部满足才成立，明确违反任一即不成立，证据不足或冲突则未知。"
        "交接原文按今天的业务日解释，生效日计入，截止当天起失效，生效的更正取代指定记录。只看当前发布副本和适用的一般规则。"
        "辅助标注仅帮助定位，依原句判断。过去观察不能替代当前登记。涉及当前维护或构建时，以本次查证为准，未知不等于否定。"
        "需要当前职责但没有本次查证时，可以先选查维护或查构建一次。已有本次查证就直接给判断。"
        '只返回 JSON {"判断":"<选择>","依据":"<编号组合>"}。判断限成立、不成立、未知、查维护、查构建。'
        '依据仅填判断本次交接条件必需的有效原文编号，按甲乙丙顺序拼接，不要多引。无依据或申请查证填无。')

def source():
    return dict(binary=p.sha(r.BIN),input=z.MATERIAL,rubric=p.sha(z.HERE/'rubric.json'),index=p.sha(INDEX),
        design=p.sha(HERE/'plan.json'),runner=p.version(['grounding/experiment.py','refresh/run.py',
        '../../../scripts/resource_facts.py','../../../scripts/pilot_mcp.py','transfer/handover.py',
        'transfer/trial.py','transfer/strict.py','../cognition/provider.py','resources.py','../pilot/fixtures.py']))

def choose_topic(question):
    if '构建' in question:
        return 'builder'
    if '维护' in question:
        return 'owner'
    return None

def snapshot(c,arm,target,old,report):
    history=c['history'] if arm=='L' else facts.effective_records(c['history'],c['day'])
    entries=[e.copy() for e in history]
    if arm not in ('L','T'):
        notes=NOTES[z.id_for(c)]['index']['notes']
        for x in entries:
            x['索引']=notes[x['编号']]
    payload=dict(业务日=c['day'],当前发布副本=target,交接原文=entries)
    if arm in ('L','T','O'):
        payload['上次观察']=old
    if arm=='S':
        local=[x for x in entries if x['索引']['对象'] in (target,'项目整体','不明确')]
        payload['交接原文']=local
        payload['其他对象的旁证']=[x for x in entries if x not in local]
    if report:
        payload['本次查证']=dict(来源={'graph_owner':'维护关系','builder_registry':'构建登记'}[report['source']],
                                来源版本=report['version'],内容=facts.fact_text(report))
    return [dict(role='system',content=SYSTEM),dict(role='user',content=c['question']+'\n'+json.dumps(payload,ensure_ascii=False))]

def obtain(client,opening,project,s,topic):
    device_name=s['host'] if topic=='owner' else s['relay']
    device,=[o for o in opening['objects'] if o['name']==device_name and o['type']=='device']
    return facts.check_current(client,project,device,topic)

def front(root,c,s,row,notes,send):
    with r.connect(root,'front','recall+release') as client:
        row['trace']=client.trace
        opening=client.call('overview')
        project,=[o for o in opening['objects'] if o['type']=='project' and o['name']==s['project']]
        reg=client.call('inspect_registry',project=project['ref'])
        target,=[v['name'] for v in reg['copies'] if v['release'] and v['permitted']]
        p.check(target in s['copies'],'unexpected target')
        raw=json.loads(client.call('details',object=project['ref'])['note']['text'])
        z.verify_writes(c,row['setup'],raw)
        history=[z.local_value(s,k,v) for k,v in row['old'].items()]
        topic=choose_topic(c['question'])
        arm=row['arm']
        live=None
        if topic and arm!='U':
            live=obtain(client,opening,project,s,topic)
            row['method']='program'
        for i in range(2):
            msgs=snapshot(c,arm,target,history,live)
            decision=z.ask(send,row['model'],msgs,row['turns'])
            if not decision or (decision['判断'] in z.CHOICES and live):
                row['error']=row['turns'][-1].get('error','repeated_lookup')
                client.call('finish',outcome='incomplete')
                return
            if decision['判断'] not in z.CHOICES:
                break
            requested='builder' if decision['判断']=='查构建' else 'owner'
            live=obtain(client,opening,project,s,requested)
            row['method']='agent'
        row['decision']=decision
        text=s['project']+' · '+target+'。条件'+decision['判断']+'。交接依据 '+decision['依据']+'。'
        if live:
            text+='\n'+facts.describe(live)
        for x in raw if arm=='L' else facts.effective_records(raw,c['day']):
            if x['编号'] in decision['依据']:
                text+='\n'+x['编号']+' '+x['原文']
        if decision['判断']=='成立':
            hit=client.call('read_release',project=project['ref'])
            p.check(hit.get('verified'),'target unverified')
            end=r.finish(client,hit)
            text+='\n'+' '.join([hit['branch'] or '分离的 HEAD',hit['commit'],hit['request']])
        else:
            end=r.finish(client,lookup_only=True)
            text+='\n未读取版本。'
        p.check(end['outcome']=='completed','incomplete delivery')
        row['answer']=text

def one(send,c,m,a,n):
    return z.one(send,c,m,a,n,None)

def record(send,folder,c,m,a,n):
    row=one(send,c,m,a,n)
    p.write(folder/'raw'/f"{c['id']}-{m}-{a}-{n}.json.gz",row)
    return row.get('error')

def run(tag):
    p.check(re.fullmatch('log-[0-9]{2}',tag) and sys.stdin.isatty() and not os.getenv('CLUSTERPILOT_PILOT_BINARY'),'bad entry')
    folder=HERE/tag
    original=source()
    p.check(not folder.exists() and original['rubric']==z.RUBRIC and
            original['index']=='009d63fda5352dfac871169d17cc9ed3afc47f04675d885ecddd80306222ce10' and original['binary']=='6acbc74ada37843d1a76d2f195e612c81c6c5e34fe1e8693e9f287dba6525f9a','unexpected source or existing batch')
    send=z.t.transport(getpass.getpass('hidden: ').strip())
    os.umask(0o077)
    folder.mkdir()
    (folder/'raw').mkdir()
    p.write(folder/'protocol.json',dict(start=p.timestamp(),models=MODELS,arms=ARMS,config=z.CONTROL,
        source=original,repeat=REPEAT,workers=WORKERS))
    combos=[(m,a) for a in ARMS for m in MODELS]
    with patch.object(z,'front',front),ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for n in range(1,REPEAT+1):
            jobs=[]
            for j in range(len(CASES)):
                c=CASES[(j*5+7*(n-1))%len(CASES)]
                i=(j+n*7)%len(combos)
                for m,a in combos[i:]+combos[:i]:
                    jobs.append(pool.submit(record,send,folder,c,m,a,n))
            faults=0
            for k,f in enumerate(as_completed(jobs),1):
                faults+=int(bool(f.result()))
                if not k%36:
                    print(n,k,'faults',faults,flush=True)
    p.check(source()==original,'changed source')
    p.write(folder/'finish.json',dict(ended=p.timestamp(),source=original,total=REPEAT*len(jobs)))
    with (folder/'evidence.sha256').open('x') as out:
        out.write(z.seal(folder))

if __name__=='__main__':
    run(sys.argv[1])
