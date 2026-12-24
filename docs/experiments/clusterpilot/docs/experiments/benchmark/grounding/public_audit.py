"""Offline, paired CL-Bench accounting. No network and no public task text in the report."""
import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import mean, stdev

from public_trial import HERE, LIMIT, MODEL, base, p, references, connection

OLD = base.HERE / 'public-01'
NEW = HERE / 'public-02'


def audit_inputs(root):
    paths, env, questions = base.pinned(root)
    for stage, path in enumerate(paths):
        queries = []
        with closing(connection(path)) as db:
            reference = references(env, db, queries)
        for i in range(5):
            row = p.read(NEW / f'{i}-{stage*20+1:02}.json.gz')
            p.check(row['queries'][:3] == queries and row['reference'] == p.fingerprint(reference),
                    'changed source projection')
    for i in range(5):
        sequence = env['_build_schema_drift_question_sequence'](
            pre_questions=questions[0], post_questions=questions[1], pre_drift_count=20,
            post_drift_count=20, seed=42, run_index=i)
        for n, q in enumerate(sequence, 1):
            p.check(q['question_id'] == p.read(NEW/f'{i}-{n:02}.json.gz')['qid'], 'upstream order')


def load():
    for directory in (OLD, NEW):
        p.check(base.seal(directory) == (directory/'evidence.sha256').read_text(), 'changed archive')
        config = p.read(directory/'protocol.json')
        p.check(config['model'] == MODEL and config['options'] == base.OPTIONS
                and config['canary'] == base.CANARY, 'changed settings')
    p.check(p.read(OLD/'results.json') == base.summarize(OLD), 'old scores')
    p.check(config['inputs'] == base.PLAN['files'] and config['source'] == p.sha(HERE/'public_trial.py')
            and config['original'] == p.sha(base.HERE/'run.py') and config['plan'] == p.sha(HERE/'public-plan.json')
            and p.read(NEW/'finish.json')['attempts'] == len(list(NEW.glob('*.gz'))) == 200, 'new protocol')
    arms = dict(fresh=[], memory=[], reference=[])
    for i in range(5):
        for n in range(1, 41):
            for a, rows in arms.items():
                row = p.read((NEW / f'{i}-{n:02}.json.gz') if a == 'reference'
                             else (OLD / f'{a}-{i}-{n:02}.json.gz'))
                cost = len(row['queries'])
                p.check((row['index'], row['num']) == (i, n) and cost <= LIMIT
                        and row['reward'] == (round(1-cost/LIMIT, 4) if row['correct'] else 0)
                        and row['turns'] and not any('error' in t for t in row['turns'][:-1])
                        and (not row['correct'] or 'error' not in row['turns'][-1]), 'invalid attempt')
                if a == 'reference':
                    if n in (1, 21):
                        ref = row['reference']
                        p.check(cost >= 3 and not any(q['error'] for q in row['queries'][:3]), 'invalid guide')
                    p.check(row['reference'] == ref, 'unexpected guide change')
                rows.append(row)
            p.check(len({rows[-1]['qid'] for rows in arms.values()}) == 1, 'different question')
    return arms


def metrics(rows):
    turns = [t for r in rows for t in r['turns']]
    queries = [q for r in rows for q in r['queries']]
    direct = [r for r in rows if r['turns'][0].get('action') == 'answer']
    return dict(total=len(rows), correct=sum(r['correct'] for r in rows),
                reward=round(sum(r['reward'] for r in rows), 4),
                queries=len(queries), sql_errors=sum(q['error'] for q in queries),
                first_answer=len(direct), first_answer_correct=sum(r['correct'] for r in direct),
                calls=len(turns), ms=sum(t['ms'] for t in turns),
                tokens=sum(t.get('tokens') or 0 for t in turns),
                unmetered=sum(t.get('tokens') is None for t in turns),
                faults=dict(Counter(t['error'] for t in turns if 'error' in t)))


def compare(left, right):
    def paired(pairs):
        return dict(n=len(pairs), improved=sum(r['correct'] and not l['correct'] for l, r in pairs),
                    lost=sum(l['correct'] and not r['correct'] for l, r in pairs))
    pairs = list(zip(left, right))
    return dict(all=paired(pairs), completed=paired([(a,b) for a,b in pairs
                if not any('error' in r['turns'][-1] for r in (a,b))]))


def report():
    arms = load()
    out = {}
    for a, rows in arms.items():
        runs = [metrics(rows[i:i+40]) for i in range(0, 200, 40)]
        scores = [r['reward'] for r in runs]
        out[a] = dict(mean=mean(scores), sd=stdev(scores), runs=runs, overall=metrics(rows),
                      pre=metrics([x for x in rows if x['num'] <= 20]),
                      post=metrics([x for x in rows if x['num'] > 20]))
    out['paired'] = {a:compare(arms[a], arms['reference']) for a in ('fresh','memory')}
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--inputs', type=Path)
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()
    if args.inputs:
        audit_inputs(args.inputs)
    data = report()
    file = HERE/'public-results.json'
    if args.save:
        p.write(file, data)
    p.check(data == p.read(file), 'report mismatch')
    for key, value in data.items():
        print(key, value if key == 'paired' else (value['mean'], value['sd'], value['overall'],
              value['pre']['correct'], value['post']['correct']))
