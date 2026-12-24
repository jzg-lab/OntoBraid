"""Cross-check the published rollouts against the frozen local order. Read-only, no model requests."""
import argparse
import gzip
import json
import sys
from pathlib import Path
from math import sqrt
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from public_audit import load, base, p

# Trial-level public aggregates only. Columns are cumulative reward, correct count, queries spent on correct items.
PUBLISHED = {
    'claude-code-sonnet-4.6': ('fcbd4affbdeb0db7c90dbe1e2c45625a90bc0bce703da2e228244f983f6bdfc4',
        [[24.5328,28,52],[17.5997,20,36],[22.1327,25,43],[23.2661,27,56],[22.7329,26,49]]),
    'mem0-gpt-5.4': ('36afab46d4969ece1853c3fc8701d4014bfcf6a6f491f7670a67aeb1c7382e2a',
        [[16.8,22,78],[17.2666,23,86],[18.4,24,84],[12.8666,16,47],[20.8665,27,92]]),
    'icl-claude-sonnet-4.6': ('a6a19540293843e649a562926b05b276ad49e2bc8fa381da58bc29188f02cbe1',
        [[14.6666,18,50],[16.7998,19,33],[17.333,21,55],[9.5998,11,21],[16.6665,19,35]]),
    'icl-gpt-5.4': ('ade07dc53a887e11dd0eaded8e48011211f5bf6a5b5a665ebb0890f2dd3ba28a',
        [[15.4664,18,38],[7.4665,9,23],[14.7997,17,33],[13.9996,17,45],[17.6663,21,50]])
}


def compare_upstream(root, local):
    """Optional checkout with data/database_exploration and final_results/runs. Do not export benchmark content."""
    items = {}
    for name in ['questions.json','questions_post_drift.json']:
        file = root/'data/database_exploration'/name
        p.check(p.sha(file) == base.PLAN['files']['meta/data/database_exploration/'+name], 'wrong question file')
        for q in json.loads(file.read_text()):
            items[q['question_id']] = q
    for model,(digest,runs) in PUBLISHED.items():
        path = root/'final_results/runs'/model/'tasks/database_exploration.json.gz'
        p.check(p.sha(path) == digest, 'different upstream archive')
        data = json.loads(gzip.decompress(path.read_bytes()))
        p.check([x['run_index'] for x in data['run_traces']] == list(range(5)), 'run indices')
        for idx, trial in enumerate(data['run_traces']):
            trace = trial['trace']
            history = trace['result']['metrics']['question_history']
            outcomes = trace['instance_outcomes']
            p.check(len(history) == len(outcomes) == 40, 'rollout length')
            for j,(q,o) in enumerate(zip(history,outcomes)):
                key = local[40*idx+j]['qid']
                p.check(int(q['question_id']) == key and q['question'] == items[key]['question']
                        and q['ground_truth'] == items[key]['answer'], 'different question or reference')
                p.check(o['reward'] == (round(1-q['num_queries']/15,4) if q['correct'] else 0), 'reward')
            p.check([round(sum(x['reward'] for x in outcomes),4),sum(x['correct'] for x in history),
                     sum(x['num_queries'] for x in history if x['correct'])] == runs[idx], 'rollout totals')
        print(model, 'checked 200 positions')


def report(archives):
    table={k:runs for k,(_,runs) in PUBLISHED.items()}
    for arm,rows in archives.items():
        table[arm]=[]
        for i in range(5):
            chosen=rows[i*40:i*40+40]
            correct=[x for x in chosen if x['correct']]
            table[arm].append([round(sum(x['reward'] for x in chosen),4), len(correct),
                               sum(len(x['queries']) for x in correct)])
    result={}
    for group,runs in table.items():
        scores=[x[0] for x in runs]
        correct=sum(r[1] for r in runs)
        queries=sum(r[2] for r in runs)
        p.check(all(abs(reward-(ok-cost/15))<=0.002 for reward,ok,cost in runs),'rounding bound')
        result[group]=dict(rewards=scores,mean=round(mean(scores),5),sd=round(stdev(scores),6),
                           sem=round(stdev(scores)/sqrt(5),6),correct=correct,queries_if_correct=queries,
                           mean_queries_if_correct=round(queries/correct,4))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--upstream',type=Path)
    parser.add_argument('--save', action='store_true')
    args=parser.parse_args()
    archives=load()
    if args.upstream:
        compare_upstream(args.upstream, archives['memory'])
    summary=report(archives)
    file=HERE/'results.json'
    if args.save:
        p.write(file,summary)
    p.check(summary == p.read(file),'summary mismatch')
    for k,v in summary.items():
        print(k, f"{v['mean']:.3f} ± {v['sem']:.3f}", v['correct'], v['mean_queries_if_correct'])
