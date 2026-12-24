import unittest
from run import *
import resume
from unittest.mock import patch
from resource_check import verified_read

def stub(action,basis="无"):
    def f(body):
        return dict(model=body['model'],choices=[dict(finish_reason='stop',message=dict(
            content=json.dumps(dict(判断=action,依据=basis))))])
    return f

class Controls(unittest.TestCase):
    @patch("run.collect",resume.collect)
    def test_local(self):
        for c in CASES:
            with self.subTest(c=c['id']):
                ans=p.read(HERE/'rubric.json')[c['id']]
                row=one(stub(ans['verdict'],ans['basis']),c,'1214','C',1,{})
                self.assertEqual(row['live']['release'],ans['target'])
                self.assertEqual(row['before']['release'],101)
                self.assertEqual(len(row['receipts']),int(ans['verdict']=='成立'))
                self.assertEqual(row.get('check',{}).get('topic'),ans['lookup'] if c['notice']!='无' else None)
                self.assertEqual(len(row['tasks']),1)
                if row['receipts']:
                    def check(ok,name,*rest):
                        self.assertTrue(ok,name)
                    verified_read(dict(suite='agent',scope='release'),dict(ans,kind='condition'),row,
                        DATA['scenes'][c['scene']],row['tasks'][0],check)
                self.assertNotIn('verdict',row['turns'][0]['messages'][1]['content'])

    def test_removed_edge_needs_evidence(self):
        sample=p.read(HERE/'timing.json')['rows'][1]
        self.assertFalse(any(edge['kind']=='builds' for edge in sample['after_graph']['links']))
        class Stub:
            def call(self,*args,**kwargs):
                return sample['after_graph']
        scene=DATA['scenes'][CASES[7]['scene']]
        opening=dict(objects=[dict(name=scene['relay'],ref='device')])
        result=resume.collect(Stub(),opening,scene,'build',sample,'program')
        self.assertEqual(result,scene['relay']+'明确不负责构建')
        for delta in ({'notice_log':None},{'live':{'relay_builds':None}}):
            with self.assertRaises(ValueError):
                resume.collect(Stub(),opening,scene,'build',dict(sample,**delta),'program')

    def test_independent_writer(self):
        for a,b in zip(CASES[::2],CASES[1::2]):
            self.assertEqual(kept(a),kept(b))
            self.assertNotIn(a['question'],json.dumps(h.request(kept(a)),ensure_ascii=False))
        sample=curate(lambda q:{},CASES[0])
        self.assertEqual(sample['index']['notes'],{})
        sample['setup'][0]['log']['actions']=[]
        with self.assertRaises(ValueError):
            verify_writes(CASES[0],sample['setup'],CASES[0]['history'])

    def test_model_can_choose_query(self):
        for k,a in [('查维护',0),('查构建',6)]:
            calls=iter([stub(k),stub("成立",'乙')])
            row=one(lambda body:next(calls)(body),CASES[a],"0731","A",1,{})
            self.assertEqual(len(row['turns']),2)
            self.assertEqual(row['check']['method'],'agent')
            self.assertTrue(row['receipts'])

    def test_no_uncontrolled_read(self):
        for send,error in [(stub("无效"),"format"),(stub("查构建"),"repeated_lookup"),(lambda x:{},"label")]:
            row=one(send,CASES[0],"1017","A",1,{})
            self.assertEqual(row['error'],error)
            self.assertFalse(row['receipts'])
            self.assertNotIn('answer',row)
            self.assertLessEqual(len(row['turns']),2)

if __name__=="__main__":
    unittest.main()
