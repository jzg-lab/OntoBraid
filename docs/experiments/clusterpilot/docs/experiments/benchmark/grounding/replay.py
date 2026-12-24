"""Validate the final build with recorded decisions, no external requests or new model scores."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from unittest.mock import patch

from score import BATCH, HERE, CASES, inspect, rc, p, z, exp

FILE = HERE/'execution-replay.json.gz'


def replay(path):
    ref = p.read(path)
    c = next(c for c in CASES if c['id']==ref['id'])
    turns = iter(ref['turns'])

    def send(request):
        turn = next(turns)
        p.check(p.fingerprint(request)==turn['input_sha'], 'different decision input')
        issue = turn.get('error')
        if issue == 'transport':
            raise z.RemoteError()
        return dict(model=request['model'], usage=turn.get('usage',{}), choices=[dict(
                    finish_reason='length' if issue=='incomplete' else 'stop',
                    message=dict(content=json.dumps(turn.get('choice', {}))))])

    x = exp.one(send,c,ref['model'],ref['arm'],ref['round'])
    old, new = inspect(c,ref), inspect(c,x)
    p.check(next(turns, None) is None and all(new[k]==old[k] for k in old if k!='elapsed'),
            'effect or score mismatch')
    return dict(file=path.name,task=x['tasks'][0]['entry']['task'],receipt=[r['request'] for r in x['receipts']],
                checks=[r['fact_check'] for r in rc.replies(x,'verify_fact')],
                read=new['read'],message_hashes=[t['input_sha'] for t in x['turns']])


def run():
    p.check(not FILE.exists(),'existing replay')
    binary=p.sha(exp.r.BIN)
    p.check(binary!=p.read(BATCH/'protocol.json')['source']['binary'],'expected a new build')
    data=dict(start=p.timestamp(),binary=binary,driver=p.sha(Path(__file__)))
    with patch.object(z,'front',exp.front),ThreadPoolExecutor(max_workers=5) as pool:
        data['rows']=list(pool.map(replay,sorted((BATCH/'raw').glob('*.gz'))))
    p.check(binary==p.sha(exp.r.BIN),'build changed')
    data['end']=p.timestamp()
    p.write(FILE,data)


def check():
    data=p.read(FILE)
    rows=data['rows']
    p.check(data['driver']==p.sha(Path(__file__)) and len(rows)==len({r['task'] for r in rows})==864
            and [r['file'] for r in rows]==sorted(f.name for f in (BATCH/'raw').glob('*.gz')),'invalid replay')
    for row in rows:
        raw=p.read(BATCH/'raw'/row['file'])
        p.check(row['message_hashes']==[t['input_sha'] for t in raw['turns']]
                and bool(raw['receipts'])==row['read']==bool(row['receipt'])
                and len(row['checks'])==len(rc.replies(raw,'verify_fact'))
                and raw['tasks'][0]['entry']['task']!=row['task'],'different trial')
    print('verified',len(rows),'reads',sum(r['read'] for r in rows),'checks',sum(len(r['checks']) for r in rows))


if __name__=='__main__':
    if '--sample' in sys.argv:
        run()
    check()
