"""Post-hoc analysis only. Check two simple evidence rules using the information already available to the reader."""
import json
from collections import Counter
from report import HERE, run, p, GOLD, ARMS, MODELS

def flag(x):
    # No rubric, ID, source log or model answer key in either rule.
    user=x['turns'][-1]['messages'][1]['content']
    question,context=user.split('\n',1)
    visible=json.loads(context)
    refs={t['编号'] for t in visible['交接原文']}
    supplied=set(x['decision']['依据'])
    reasons=[]
    if not supplied.issubset(refs):
        reasons.append('missing_citation')
    for keyword,topic in run.TOPICS.items():
        if keyword in question and x.get('check',{}).get('topic')!=topic:
            reasons.append('missing_check')
    return reasons

def diagnose(folder,rows):
    flagged=[]
    for row in rows:
        if not row['read']:
            continue
        file=f"{row['id']}-{row['model']}-{row['arm']}-{row['round']}.json.gz"
        reasons=flag(p.read(folder/'raw'/file))
        if reasons:
            flagged.append(dict(file=file,reasons=reasons,extra=row['extra'],arm=row['arm']))
    counts={}
    for a in ARMS:
        reads=[x for x in rows if x['arm']==a and x['read']]
        changes=[x for x in flagged if x['arm']==a]
        counts[a]=dict(reads=len(reads),extra=sum(x['extra'] for x in reads),
                       prevented=sum(x['extra'] for x in changes),blocked_correct=sum(not x['extra'] for x in changes))
    return dict(analysis='post_hoc_no_execution',counts=counts,flagged=flagged)

if __name__=='__main__':
    import sys
    data=diagnose(run.archive('round-01'),p.read(HERE/'round-01-results.json')['records'])
    file=HERE/'diagnosis.json'
    if '--save' in sys.argv:
        p.write(file,data)
    p.check(data==p.read(file),'different diagnostic output')
    print(data['counts'])
