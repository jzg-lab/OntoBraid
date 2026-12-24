"""No network and no model. Cross-check matched inputs, experiment summaries, receipts and the offline page."""
import argparse
from collections import Counter
from report import run,p,HERE,CASES,GOLD,MODELS,ARMS,N,verify
from view import render
import timing
import diagnosis

def controls(folder,data):
    equal=0
    for c in CASES:
        if int(c["id"][1:])<=12:
            continue
        for m in MODELS:
            for n in range(1,N+1):
                b,d=[p.read(folder/'raw'/f"{c['id']}-{m}-{a}-{n}.json.gz") for a in ('B','C')]
                p.check(b['turns'][0]['input_sha']==d['turns'][0]['input_sha'],'different control input')
                equal+=1
    print('Matched B/C control prompts',equal)
    rows=data['records']
    print('Reads',sum(x['read'] for x in rows),'source receipt fallback',sum(x['fallback'] for x in rows))
    for a in ARMS:
        only=[x for x in rows if x['arm']==a and x['action'] and x['correct'] and x['checked'] and not x['basis']]
        extra=sum(set(x['choice']['依据'])>set(GOLD[x['id']]['basis']) for x in only)
        print(a,'only issue is citations',len(only),'strict superset',extra)
        print('Additional reads',[(x['model'],x['id'],x['round']) for x in rows if x['arm']==a and x['extra']])
    for n in range(1,N+1):
        counts=Counter(x['arm'] for x in rows if x['round']==n)
        p.check(list(counts.values())==[72,72,72],'round coverage')
    for x in rows:
        if x['arm']=='C' and int(x['id'][1:])<=12:
            p.check(x['method']=='program','trigger missed')
        else:
            p.check(x['method']!='program','unexpected trigger')
    timing.stats(p.read(HERE/'timing.json'))

def inventory():
    files=[f for f in HERE.iterdir() if f.is_file() and not f.name.startswith('.') and f.name!='evidence.sha256']
    files.append(HERE/'round-01/evidence.sha256')
    return ''.join(p.sha(f)+'  '+str(f.relative_to(HERE))+'\n' for f in sorted(files))

def main(seal):
    folder=run.archive('round-01')
    data=verify(folder)
    p.check(data==p.read(HERE/'round-01-results.json'),'report mismatch')
    controls(folder,data)
    p.check(diagnosis.diagnose(folder,data['records'])==p.read(HERE/'diagnosis.json'),'rule replay differs')
    p.check((HERE/'comparison.html').read_text()==render(data,folder),'page differs')
    target=HERE/'evidence.sha256'
    if seal:
        with target.open('x') as f:
            f.write(inventory())
    p.check(inventory()==target.read_text(),'manifest mismatch')
    print('Verified',len(data['records']),'front sessions')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seal',action='store_true')
    main(parser.parse_args().seal)
