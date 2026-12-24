"""Synthetic scaling of single-link receipt lookups, no service, model or secrets."""
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from experiment import HERE, p

LABELS = ['scan','index','cover']
DDL = """CREATE TABLE cognition_trace(
  seq INTEGER PRIMARY KEY, task TEXT NOT NULL, actor TEXT NOT NULL,
  revision INTEGER NOT NULL, at INTEGER NOT NULL, event TEXT NOT NULL, receipt TEXT UNIQUE
) STRICT;
CREATE INDEX trace_task ON cognition_trace(task,seq);
CREATE INDEX trace_receipts ON cognition_trace(task) WHERE receipt IS NOT NULL;"""
KEY = "json_extract(event,'$.execution.inspected[0].link')"
SCOPE = "receipt IS NOT NULL AND json_array_length(event,'$.execution.inspected')=1"
QUERY = f"""SELECT task,event FROM cognition_trace
 WHERE {SCOPE} AND {KEY}=? ORDER BY seq DESC LIMIT 8"""
FILE = HERE/'storage.json'


def events(n,links):
    rows, expected = [], defaultdict(list)
    for i in range(1,n+1):
        task, request, key = f'{i:032x}', f'{i+n:032x}', 51 + i%links
        at = 1700000000+i//20
        event = dict(execution=dict(request=request, initiator=22, executor=22, relay=None,
                                    inspected=[dict(link=key)], observed=at))
        text = json.dumps(event,separators=(',',':'))
        rows.append((task,'front',i,at,text,request))
        expected[key].append((task,text))
        # Every eighth task also has a mixed receipt that must not match the single-key query.
        if i%8==0:
            event['execution']['inspected'].append(dict(object=101))
            event['execution']['request'] = f'{i+n*2:032x}'
            rows.append((task,'front',i,at,json.dumps(event,separators=(',',':')),f'{i+n*2:032x}'))
        rows.append((task,'front',i,at,'{"tool":{"name":"overview","result":{"nodes":7}}}',None))
    return rows,expected


def measure(arm,n,links,rows,expected):
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(str(Path(tmp)/'sample.db'))) as db:
        db.executescript(DDL)
        if arm!='scan':
            payload = ',task,event' if arm=='cover' else ''
            db.execute(f'CREATE INDEX single_link ON cognition_trace({KEY},seq DESC{payload}) WHERE {SCOPE}')
        start=perf_counter_ns()
        db.executemany('INSERT INTO cognition_trace(task,actor,revision,at,event,receipt) VALUES(?,?,?,?,?,?)',rows)
        db.commit()
        write=(perf_counter_ns()-start)//1000
        plan=[x[-1] for x in db.execute('EXPLAIN QUERY PLAN '+QUERY,(52,))]
        size=db.execute('PRAGMA page_count').fetchone()[0]*db.execute('PRAGMA page_size').fetchone()[0]
        keys=[51+(i*73)%links for i in range(16)]+[0,0]
        latencies=[]
        for key in keys[:2]+keys:
            start=perf_counter_ns()
            results=db.execute(QUERY,(key,)).fetchall()
            elapsed=perf_counter_ns()-start
            p.check(results==expected[key][:-9:-1], 'lookup mismatch')
            latencies.append(elapsed)
        return dict(arm=arm,tasks=n,keys=links,rows=len(rows),query_plan=plan,write_us=write,
                    db_bytes=size,hit_ns=latencies[2:-2],miss_ns=latencies[-2:])


def sample():
    p.check(not FILE.exists(),'existing batch')
    results=[]
    for n,links in [(2048,2),(16384,256)]:
        rows,expected=events(n,links)
        for shift in range(3):
            for a in LABELS[shift:]+LABELS[:shift]:
                results.append(measure(a,n,links,rows,expected))
    p.write(FILE,dict(version=sqlite3.sqlite_version,runner=p.sha(Path(__file__)),results=results))


def audit():
    data=p.read(FILE)
    p.check(data['runner']==p.sha(Path(__file__)) and len(data['results'])==18,'changed run')
    for n in (2048,16384):
        for arm in LABELS:
            group=[x for x in data['results'] if x['tasks']==n and x['arm']==arm]
            p.check(len(group)==3 and all(len(x['hit_ns'])==16 and len(x['miss_ns'])==2 for x in group),'bad count')
            print(n,arm,'KiB',median(x['db_bytes']/1024 for x in group),'write ms',median(x['write_us']/1000 for x in group),
                  'hit µs',median(y/1000 for x in group for y in x['hit_ns']),
                  'miss µs',median(y/1000 for x in group for y in x['miss_ns']),group[0]['query_plan'])


if __name__=='__main__':
    if '--sample' in sys.argv:
        sample()
    audit()
