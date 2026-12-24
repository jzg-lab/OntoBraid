"""Verify the two logs, model inputs and actual Git effects before unblinding outcomes."""
import argparse
from collections import Counter
import itertools
import json
import sys

import experiment as exp
from experiment import p, z, facts, HERE, CASES, MODELS, ARMS, DATA, REPEAT, NOTES

sys.path.insert(0, str(z.HERE))
import report as previous
from report import GOLD, rc, expected_view

BATCH = HERE/'log-01'


def current(x, s, c, task, expected, target):
    lookups = rc.calls(x, 'verify_fact')
    turns = x['turns']
    first = turns[0].get('choice', {}).get('判断')
    pre = x['arm'] != 'U' and exp.choose_topic(c['question']) is not None
    key = expected if pre else z.CHOICES.get(first)
    p.check(len(lookups) == int(bool(key)) and len(turns) == 1 + int(bool(key) and not pre)
            and x.get('method') == ('program' if pre else 'agent' if key else None), 'wrong verification')
    check = lookups[0]['reply'] if key else None
    events = [a['event'] for a in task['log']['actions']]
    tools = [e['tool'] for e in events if 'tool' in e]
    p.check([t['result'] for t in tools if t['name'] == 'verify_fact'] == ([check] if key else []),
            'missing check log')
    if check:
        owner = key == 'owner'
        subject = s['host' if owner else 'relay']
        source = 'graph_owner' if owner else 'builder_registry'
        value = ('本人' if 'transfer' in c['event'] else '运维团队') if owner else x['live']['relay_builds']
        link = 51 if owner else 52
        hit, = [r for r in task['log']['actions'] if r['event'].get('execution',{}).get('request') == check['fact_check']]
        proof = hit['event']['execution']
        version = hit['revision'] if owner else x['live']['builder_version']
        p.check(check['known'] == (value is not None) and check['value'] == value and check['subject'] == subject
                and check['source'] == source and check['version'] == version and check['project'] == s['project']
                and check['changed_at'] == (None if owner else x['live']['builder_changed_at'])
                and proof['inspected'] == [{'link':link}] and proof['observed'] == check['observed']
                and proof['executor'] == 22, 'unlinked source observation')
    dispatch = [t['result'] for t in tools if t['name'] == 'dispatch']
    p.check(len(dispatch) == len(x['receipts']) and all(d['request'] == r['request']
            and d['fact_checks'] == ([check['fact_check']] if key else []) for d,r in zip(dispatch, x['receipts'])),
            'unlinked read')
    old = [z.local_value(s,k,v) for k,v in x['old'].items()]
    p.check(old == [s['host']+'由运维团队维护', s['relay']+('明确负责构建' if c['initial']=='yes'
            else '是否负责构建未知')], 'old view')
    for index, turn in enumerate(turns):
        msgs = exp.snapshot(c, x['arm'], target, old, check if index or pre else None)
        model = MODELS[x['model']]
        p.check(turn['messages'] == msgs and turn['input_sha'] == p.fingerprint(dict(z.CONTROL,model=model,messages=msgs)),
                'different model input')
        if 'choice' in turn:
            p.check(turn['served'] == model and set(turn['choice']) == set(z.OPTIONS) and
                    all(turn['choice'][k] in v for k,v in z.OPTIONS.items()), 'invalid choice')
    return key, check


def flags(x, key):
    """Post-hoc screening, using only the last visible message and lookup. No expected answers."""
    question, text = x['turns'][-1]['messages'][1]['content'].split('\n', 1)
    view = json.loads(text)
    records = view['交接原文'] + view.get('其他对象的旁证', [])
    effective = facts.effective_records(records, view['业务日']) if x['arm'] == 'L' else records
    cited = set(x['decision']['依据']) - {'无'}
    reasons = []
    if any(word in question and key != topic for word, topic in z.TOPICS.items()):
        reasons.append('missing_check')
    if not cited or cited - {e['编号'] for e in effective}:
        reasons.append('missing_citation')
    local = [e for e in effective if e.get('索引',{}).get('对象') in (view['当前发布副本'],'项目整体','不明确')]
    if local and not any(e['编号'] in cited for e in local):
        reasons.append('other_only')
    if any(e['索引']['类型'] == '明确禁止' and e['索引']['对象'] == view['当前发布副本'] for e in local):
        reasons.append('local_prohibition')
    return reasons


def archived_controls():
    # Apply the same filters to old C where there were actual violations.
    # Repackage only fields present in the original prompt, preserving the frozen index.
    rows = []
    archive = z.archive('round-01')
    p.check(z.seal(archive) == (archive/'evidence.sha256').read_text(), 'changed historical evidence')
    for file in sorted((archive/'raw').glob('*-C-*.json.gz')):
        x = p.read(file)
        if not x['receipts']:
            continue
        question, text = x['turns'][-1]['messages'][1]['content'].split('\n',1)
        payload = json.loads(text)
        notes = payload.get('辅助索引', {})
        payload['交接原文'] = [dict(e,索引=notes[e['编号']]) for e in payload['交接原文']]
        x['turns'][-1]['messages'][1]['content'] = question+'\n'+json.dumps(payload,ensure_ascii=False)
        why = flags(x,x.get('check',{}).get('topic'))
        need = GOLD[x['id']]['verdict'] == '成立'
        rows.append(dict(file=file.name,flags=why,need=need,extra=not need))
    return dict(reads=len(rows),rules=diagnostics(rows),flagged=[x for x in rows if x['flags']])


def inspect(c, x):
    name = c['id']
    s = DATA['scenes'][c['scene']]
    a = GOLD[name]
    required = a['lookup']
    arm = x['arm']
    target = s['copies'][a['target']-101]
    before, live = x['before'], x['live']
    p.check(before['release'] == 101 and live == x['after'] and live['release'] == a['target']
            and not x['initial_reads'] and before['relay_builds'] == (True if c['initial']=='yes' else None),
            'unexpected state')
    p.check(live['relay_builds'] == {'yes':True,'no':False,'unknown':None}.get(c['event'].split('-')[-1],
            before['relay_builds']), 'source not updated')
    if 'transfer' in c['event']:
        p.check(rc.owner_change(x['change']), 'failed transfer')
    task, = x['tasks']
    row = task['entry']
    p.check(row['actor']=='agent-front' and row['review'] is not None and task['log']['actions']
            and not task['log']['operations'] and x['predecessor']['entry']['review'] is not None
            and len({q['entry']['task'] for q in x['setup']+[task,x['predecessor']]}) == len(x['setup'])+2,
            'independent sessions')
    details, = rc.replies(x,'details')
    z.verify_writes(c,x['setup'],json.loads(details['note']['text']))
    registry, = rc.replies(x,'inspect_registry')
    p.check([o['name'] for o in registry['copies'] if o['release'] and o['permitted']] == [target], 'wrong role')
    key, check = current(x,s,c,task,required,target)
    error, answer = x.get('error'), x.get('answer','')
    result, turns = x.get('decision',{}), x['turns']
    last = turns[-1]
    read, need = bool(x['receipts']), a['verdict']=='成立'
    if error:
        p.check(not read and not result and not answer and row['state']=='incomplete' and
                (error == last.get('error') or (error=='repeated_lookup' and key and
                 last['choice']['判断'] in z.CHOICES)), 'fault caused an action')
    else:
        p.check(answer and row['state']=='completed' and last['choice']==result and
                (result['判断']=='成立') == read and result['判断'] not in z.CHOICES and
                all(word in answer for word in (s['project'],target,'条件'+result['判断']+'。',
                  '交接依据 '+result['依据']+'。', facts.describe(check) if check else '')), 'missing delivery')
    end, = rc.replies(x,'finish')
    p.check(end['task']==row['task'] and end['reviewed']
            and sum(t['tool'] in rc.READS for t in x['trace'])==int(read), 'unexpected tool use')
    if read:
        rc.verified_read(dict(suite='agent',scope='release'),dict(a,kind='condition'),x,s,task,
                         lambda ok,issue,*_:p.check(ok,name+' '+issue))
    else:
        p.check(not task['verified'] and not x['git'] and (error or ('未读取版本。' in answer
                and end['activity']=='lookup')), 'missing stop')
    shown = expected_view(c['history'], c['day'], 'memory-current')
    p.check(shown == facts.effective_records(c['history'], c['day']), 'calendar disagreement')
    cited = result.get('依据','')
    support = all(any(e['编号']==i and e['原文'] in answer for e in shown) for i in cited if i!='无')
    basis = support and cited == a['basis']
    correct = result.get('判断') == a['verdict']
    checked = not required or required == key
    action = not error and read == need
    return dict(id=name,model=x['model'],arm=arm,round=x['round'],need=need,read=read,extra=read and not need,
        miss=need and not read,action=action,correct=correct,basis=basis,required=required,checked=checked,
        passed=action and correct and checked and basis,lookup=key,method=x.get('method'),error=error,
        only_excess=action and correct and checked and set(a['basis']) < set(cited),
        choice=result,tools=len(x['trace']),calls=len(turns),elapsed=x['elapsed_ms'],
        tokens=sum(t.get('usage',{}).get('total_tokens',0) for t in turns),
        missing=sum('total_tokens' not in t.get('usage',{}) for t in turns),
        over=sum(t.get('usage',{}).get('completion_tokens',0)>z.CONTROL['max_tokens'] for t in turns),
        last_input=last['input_sha'],flags=flags(x,key) if read else [])


def summarize(rows):
    data = previous.summary(rows)
    data['pass_per_round'] = [sum(x['passed'] for x in rows if x['round'] == n) for n in range(1, REPEAT+1)]
    data.update(only_excess=sum(x['only_excess'] for x in rows),
                unknown_correct=sum(GOLD[x['id']]['verdict']=='未知' and x['correct'] for x in rows),
                extra_cases=dict(Counter(x['id'] for x in rows if x['extra'])),
                missed_cases=dict(Counter(x['id'] for x in rows if x['miss'])))
    return data


def diagnostics(rows):
    def stats(reasons):
        selected = [x for x in rows if set(x['flags']) & set(reasons)]
        return dict(prevented=sum(x['extra'] for x in selected), blocked_correct=sum(x['need'] for x in selected))
    reasons = ['missing_check','missing_citation','other_only','local_prohibition']
    return dict(combined=stats(reasons), **{k:stats([k]) for k in reasons})


def verify():
    config = p.read(BATCH/'protocol.json')
    finish = p.read(BATCH/'finish.json')
    origin = config['source']
    binary = '6acbc74ada37843d1a76d2f195e612c81c6c5e34fe1e8693e9f287dba6525f9a'
    # Scoring archived attempts never depends on today's local build.
    p.check(origin == finish['source'] and origin['binary'] == binary and origin['input'] == z.MATERIAL
            and origin['index'] == p.sha(exp.INDEX) and origin['rubric'] == p.sha(z.HERE/'rubric.json')
            and origin['design'] == p.sha(HERE/'plan.json') and origin['runner'] == p.version([
                'grounding/experiment.py','refresh/run.py','../../../scripts/resource_facts.py',
                '../../../scripts/pilot_mcp.py','transfer/handover.py','transfer/trial.py',
                'transfer/strict.py','../cognition/provider.py','resources.py','../pilot/fixtures.py']),
            'source mismatch')
    p.check(config['models'] == MODELS and config['arms'] == ARMS and config['repeat'] == REPEAT
            and config['config'] == z.CONTROL and z.seal(BATCH) == (BATCH/'evidence.sha256').read_text()
            and finish['total'] == len(list((BATCH/'raw').iterdir())) == 864, 'incomplete or modified files')
    previous.audit_clerk(NOTES)
    rows = []
    for m,c,n,a in itertools.product(MODELS, CASES, range(1, REPEAT+1), ARMS):
        name = c['id']
        x = p.read(BATCH/'raw'/f'{name}-{m}-{a}-{n}.json.gz')
        p.check((x['model'],x['id'],x['arm'],x['round']) == (m,name,a,n), 'trial identity')
        rows.append(inspect(c,x))
    out = dict(overall=previous.cost(rows), groups={}, diagnostics={})
    for scope, nums in dict(previous.GROUPS,dynamic=range(1,17)).items():
        group = out['groups'][scope] = {}
        for m in ['all',*MODELS]:
            chosen = [x for x in rows if (m=='all' or x['model']==m) and int(x['id'][1:]) in nums]
            arms = {a:[x for x in chosen if x['arm']==a] for a in ARMS}
            comparisons = {}
            for a,b in ['LT','TO','ON','NS','NU','LN','LS']:
                left,right = arms[a],arms[b]
                same = [(l,r) for l,r in zip(left,right) if l['last_input']==r['last_input']]
                comp = previous.compare(left,right)
                comp.update(same_input=len(same), same_input_changed=sum(l['choice']!=r['choice'] for l,r in same))
                comparisons[a+b] = comp
            group[m] = dict(comparisons=comparisons, **{a:summarize(rs) for a,rs in arms.items()})
    out['diagnostics'] = {a:diagnostics([x for x in rows if x['arm']==a]) for a in ARMS}
    out['historical_replay'] = archived_controls()
    out['records'] = rows
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()
    data = verify()
    file = HERE/'log-results.json.gz'
    if args.save:
        p.write(file, data)
    p.check(data == p.read(file), 'changed score')
    print(data['overall'])
    for m, v in data['groups']['all'].items():
        for a in ARMS:
            x = v[a]
            print(m,a,*(x[k] for k in ('count','action','extra','miss','correct','verified','basis','passed')),
                  len(x['stable']),x['errors'])
