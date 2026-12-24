"""Deterministic current-state checks with disposable local checkouts. No external model."""
import unittest
from unittest.mock import patch
import json
from score import inspect, BATCH
import experiment as exp
from experiment import p, r, z, facts
from resource_assistant import assist
from local import SCENE, TEAM, NOT_BUILDS


class Checks(unittest.TestCase):
    def test_dates(self):
        items = [{'编号':'甲','生效':'2026-06-01'}, {'编号':'乙','取代':'甲','生效':'2026-06-02','截止':'2026-06-03'}]
        for day, expected in enumerate([[items[0]],[items[1]],[]], 1):
            self.assertEqual(facts.effective_records(items,'2026-06-0'+str(day)),expected)
        for bad in [items * 2, items[::-1], [dict(items[0],截止='2026-05-01')]]:
            with self.assertRaises(ValueError):
                facts.effective_records(bad,'2026-06-01')

    def test_evidence_must_link_to_the_checked_key(self):
        row = p.read(BATCH/'raw/Z01-1214-L-1.json.gz')
        inspect(exp.CASES[0],row)
        for a in row['tasks'][0]['log']['actions']:
            receipt = a['event'].get('execution')
            if receipt and receipt['inspected']==[{'link':51}]:
                receipt['inspected'] = [{'link':52}]
        with self.assertRaises(ValueError):
            inspect(exp.CASES[0],row)

    def test_approved_tool_uses_only_this_task(self):
        # No answer key is provided to an external model. The stub exercises both tool paths.
        def stub(body):
            payload = json.loads(body['messages'][1]['content'].split('\n',1)[1])
            action = '成立' if '本次查证' in payload else '查维护'
            return dict(model=body['model'],choices=[dict(finish_reason='stop',message=dict(
                content=json.dumps(dict(判断=action,依据='乙'))))])
        with patch.object(z,'front',exp.front):
            for arm in ('S','U'):
                row = exp.one(stub,exp.CASES[0],'1214',arm,1)
                self.assertTrue(inspect(exp.CASES[0],row)['passed'])
                self.assertEqual(len(row['turns']),2 if arm == 'U' else 1)

    def test_handoff_preserves_exceptions(self):
        c = exp.CASES[5]
        front = exp.snapshot(c,'S','满月',[],None)
        view = json.loads(front[1]['content'].split('\n',1)[1])
        self.assertEqual([x['编号'] for x in view['交接原文']],['甲','丙'])
        self.assertEqual([x['编号'] for x in view['其他对象的旁证']],['乙'])
        self.assertNotIn('上次观察',view)

    def check_front(self, question, initial='unknown', scope='release', intervene=None):
        with r.sandbox() as root, r.sandbox() as cache:
            r.prepare(cache,root,dict(initial=initial),SCENE,{})
            def choose(prompt,menu):
                if intervene:
                    intervene(root)
                return menu[0], {}
            with r.connect(root,'front',scope) as client:
                answer=assist(client,question,choose,[])
            return answer, r.receipts(root/'workspace'), client.trace

    def test_unsupported_or_mixed_conditions_cannot_trigger_a_read(self):
        for question in [TEAM+'不要读。',TEAM.replace('现在','昨天'),TEAM.replace('雾岛机','雾岛机2'),
                         TEAM.replace('，','且已经通过审批，'),TEAM.replace('读取','不要读取'),
                         TEAM.replace('雾岛机','云梯'),TEAM.replace('雾岛展览','未登记')]:
            with self.subTest(question=question):
                answer,receipts,_=self.check_front(question)
                self.assertIsNone(answer)
                self.assertFalse(receipts)
        self.assertFalse(self.check_front(TEAM,scope='view')[1])

    def test_false_and_unknown_are_not_interchangeable(self):
        for initial,status in [('unknown','未知'),('no','成立'),('yes','不成立')]:
            answer,receipts,_=self.check_front(NOT_BUILDS,initial)
            self.assertIn('条件'+status,answer)
            self.assertIn('核验编号',answer)
            self.assertEqual(len(receipts),int(initial=='no'))

    def test_reviewer_follows_relation_to_task_and_read_after_reopening(self):
        with r.sandbox() as root, r.sandbox() as cache:
            r.prepare(cache,root,dict(initial='no'),SCENE,{})
            with r.connect(root,'front','release') as client:
                answer = assist(client,NOT_BUILDS,lambda prompt,menu:(menu[0],{}),[])
            ws = root/'workspace'
            self.assertEqual(r.command('checks',ws,'owner')['history'],[])
            pointer, = r.command('checks',ws,'builder')['history']
            task = r.command('log',ws,pointer['task'])
            self.assertIn(pointer['request'],answer)
            self.assertIn(task['verified'][0]['request'],answer)
            tool = [x['event'].get('tool',{}) for x in task['log']['actions']]
            dispatch, = [e['result'] for e in tool if e.get('name')=='dispatch']
            self.assertEqual(dispatch['fact_checks'],[pointer['request']])
            self.assertEqual(dispatch['request'],task['verified'][0]['request'])

    def test_intervening_registry_change(self):
        for args,query in [(('switch',102),TEAM),(('builder','yes'),NOT_BUILDS)]:
            def intervene(root):
                r.command(args[0],root/'workspace',args[1])
            answer,receipts,trace=self.check_front(query,'no',intervene=intervene)
            self.assertIsNone(answer)
            self.assertFalse(receipts)
            self.assertTrue(any(t['reply'].get('error')=='stale' for t in trace))


if __name__=='__main__':
    unittest.main()
