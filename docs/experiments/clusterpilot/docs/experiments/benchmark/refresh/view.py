"""Build a local, self-contained case comparison. Only fixed synthetic strings and scored fields are included."""
from report import HERE, DATA, GOLD, p, run
import json

def render(data,folder):
    rows=[]
    for r in data['records']:
        name=f"{r['id']}-{r['model']}-{r['arm']}-{r['round']}.json.gz"
        raw=p.read(folder/'raw'/name)
        rows.append([r[k] for k in ['id','model','arm','round','read','action','correct','basis','checked','passed',
                    'method','error','tokens','calls','missing']]+[r['choice'].get('判断'),r['choice'].get('依据'),
                    raw.get('check',{}).get('value'),raw.get('answer'),name])
    obj=dict(cases=DATA['cases'],scenes=DATA['scenes'],gold=GOLD,rows=rows,
             clerk=data['clerk'],notes={c['id']:p.read(folder/'clerk.json')[run.id_for(c)]['index']['notes'] for c in DATA['cases']})
    script=json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    return (HERE/'view.template').read_text().replace('/*DATA*/',script).replace('/*FOLDER*/',folder.name)

if __name__=='__main__':
    page=render(p.read(HERE/'round-01-results.json'),run.archive('round-01'))
    f=HERE/'comparison.html'
    if not f.exists():
        with f.open('x') as out:
            out.write(page)
    p.check(f.read_text()==page,'view differs')
    print('Verified offline view')
