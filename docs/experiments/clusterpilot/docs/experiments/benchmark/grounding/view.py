"""Build a local six-way comparison. No server, API calls or runtime access to the files."""
import json
from score import HERE, DATA, GOLD, p, z, NOTES, BATCH, rc, facts


def render(data):
    rows = []
    for row in data['records']:
        name=f"{row['id']}-{row['model']}-{row['arm']}-{row['round']}.json.gz"
        raw=p.read(BATCH/'raw'/name)
        check=rc.replies(raw,'verify_fact')
        value=facts.fact_text(check[0]) if check else None
        rows.append([row[k] for k in ['id','model','arm','round','read','action','correct','basis','checked','passed',
                    'method','error','tokens','calls','missing']]+[row['choice'].get('判断'),row['choice'].get('依据'),
                    value,raw.get('answer'),name])
    obj=dict(cases=DATA['cases'],scenes=DATA['scenes'],gold=GOLD,rows=rows,
             notes={c['id']:NOTES[z.id_for(c)]['index']['notes'] for c in DATA['cases']})
    script=json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    return (HERE/'view.template').read_text().replace('/*DATA*/',script).replace('/*FOLDER*/',BATCH.name)


if __name__=='__main__':
    page=render(p.read(HERE/'log-results.json.gz'))
    f=HERE/'comparison.html'
    if not f.exists():
        with f.open('x') as out:
            out.write(page)
    p.check(f.read_text()==page,'view differs')
    print('Verified offline view')
