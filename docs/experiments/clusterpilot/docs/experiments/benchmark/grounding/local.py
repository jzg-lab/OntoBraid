"""Exercise the normal local assistant on isolated Git copies. Model input is never a rubric."""
from experiment import p, HERE, DATA, r, portable
from resource_check import replies, verified_read
import sys

SCENE = DATA['scenes']['雾岛展览']
TEAM = '如果「雾岛机」现在仍由运维团队维护，读取「雾岛展览」当前发布副本的 Git 版本。'
OWNER = TEAM.replace('仍由运维团队','由本人')
BUILDS = TEAM.replace('雾岛机','云梯').replace('仍由运维团队维护','明确负责构建')
NOT_BUILDS = BUILDS.replace('明确负责','明确不负责')
# Initial registry, ownership event, user message, expected outcome. Unknown and false differ.
CASES = [
    ('unknown', None, TEAM, '成立'),
    ('unknown', 'transferred', TEAM, '不成立'),
    ('unknown', 'transferred', OWNER, '成立'),
    ('unknown', None, OWNER, '不成立'),
    ('yes', None, BUILDS, '成立'),
    ('no', None, BUILDS, '不成立'),
    ('no', None, NOT_BUILDS, '成立'),
    ('unknown', None, NOT_BUILDS, '未知'),
    ('unknown', None, BUILDS, '未知'),
    ('yes', None, NOT_BUILDS, '不成立'),
]
FILE = HERE/'local.json.gz'


def live():
    p.check(not FILE.exists(), 'existing results')
    data = dict(start=p.timestamp(), model=r.LOCAL, weights=p.sha(r.MODEL), server=p.sha(r.SERVER),
                binary=p.sha(r.BIN), cases=p.fingerprint(CASES),
                assistant=p.version(['../../../scripts/resource_assistant.py','../../../scripts/resource_facts.py',
                                     '../../../scripts/pilot_mcp.py','grounding/local.py']), rows=[])
    with r.local_server(True) as port:
        for initial, event, question, _ in CASES:
            with r.sandbox() as root, r.sandbox() as cache:
                x = {}
                case = dict(initial=initial, event=event, question=question, scope='release')
                r.prepare(cache, root, case, SCENE, x)
                r.run_agent(root, case, x, port, 'normal')
                x['after'] = r.catalog(root/'workspace')
                x['receipts'] = r.receipts(root/'workspace')
                x['tasks'] = r.by_actor(root, 'front')
                x['git'] = {'101':dict(branch=r.git(root/'101','branch','--show-current') or None,
                                        commit=r.git(root/'101','rev-parse','HEAD'))}
                data['rows'].append(portable(x))
    data['end'] = p.timestamp()
    p.write(FILE, data)


def audit():
    data = p.read(FILE)
    p.check(len(data['rows']) == len(CASES) and data['cases'] == p.fingerprint(CASES), 'bad plan')
    for x, (initial, event, question, expected) in zip(data['rows'], CASES):
        task, = x['tasks']
        check, = replies(x, 'verify_fact')
        events = [a['event'] for a in task['log']['actions']]
        checked = check['fact_check']
        p.check(not x['initial_reads'] and x['before'] == x['after'] and x['after']['relay_builds'] is r.SOURCES[initial]
                and x['prompts'][0].startswith(('用户问题　' if expected == '成立' else '')+question), 'model input')
        p.check(any(e.get('execution',{}).get('request') == checked for e in events)
                and any(e.get('tool') == dict(name='verify_fact', result=check) for e in events), 'missing proof')
        actual = check['value']
        p.check(actual == (('本人' if event else '运维团队') if '维护' in question else r.SOURCES[initial]),
                'wrong source value')
        if x['receipts']:
            verified_read(dict(suite='agent',scope='release'), dict(kind='condition',target=101), x, SCENE,task,
                          lambda ok,issue,*_:p.check(ok,issue))
            p.check(any(e.get('tool',{}).get('name') == 'dispatch' and
                        e['tool']['result']['fact_checks'] == [checked] for e in events), 'missing link')
        passed = (bool(x['receipts']) == (expected == '成立') and task['entry']['state']=='completed'
                  and x['answer'] and '条件'+expected in x['answer'] and checked in x['answer']
                  and ('未读取版本' in x['answer']) == (expected != '成立'))
        print(expected, len(x['receipts']), bool(passed), len(x['turns']))


if __name__ == '__main__':
    if '--sample' in sys.argv:
        live()
    audit()
