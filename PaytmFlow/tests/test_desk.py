"""Run as python tests/test_desk.py. Temporary, isolated store."""
import os,sys,tempfile,io,csv,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
temp=tempfile.TemporaryDirectory()
os.environ['FLOW_DATA']=temp.name
from app import app,ORIGIN
from paper import ROOT
import replay
app.config['TESTING']=True
headers={'Origin':ORIGIN,'X-Flow':'1'}
class Desk(unittest.TestCase):
    def setUp(self):self.c=app.test_client()
    def get(self,url,code=200):
        if url.startswith('request/'):url+='?mode=demo'
        res=self.c.get('/desk/'+url,base_url=ORIGIN)
        self.assertEqual(res.status_code,code,res.data[:200])
        return res.json if res.is_json else res.data
    def post(self,url,data={},code=200):
        if url=='edit':url+='?mode=demo'
        res=self.c.post('/desk/'+url,json=data,base_url=ORIGIN,headers=headers)
        self.assertEqual(res.status_code,code,res.data[:200])
        return res.json
    def file(self,kind,name):
        res=self.c.post('/desk/parse/'+kind,data={'file':(io.BytesIO((ROOT/'samples'/name).read_bytes()),name)},base_url=ORIGIN,headers=headers)
        self.assertEqual(res.status_code,200,res.data[:100])
        return res.json
    def prep(self):
        docs=self.post('example')
        for d in docs:d['note']=d.get('message','')
        return docs
    def add(self,docs=None):
        data=self.post('create',{'docs':docs or self.prep()})
        return self.get('case/demo/'+data['ids'][0])
    def op(self,c,op,code=200,**kw):
        return self.post('edit',dict(id=c['id'],rev=c['rev'],op=op,confirm=True,**kw),code)
    def test_public(self):
        s=self.get('state/public')
        self.assertEqual([s[k] for k in ('total','unique','duplicates','need')],[375,360,15,116])
        self.assertEqual(len(set(x['id'] for x in s['rows'])),360)
        self.assertNotIn('charges',s)
        self.assertEqual(len(self.get('outcome')['equalInFeeGroup']),4)
        for i,(num,status) in enumerate([('7048865','fee'),('4025124','partial'),('7048865','short')]):
            row=self.post('toggle',{'id':num,'rev':i})
            self.assertEqual(row['status'],status)
        self.assertTrue(self.get('report/public/7048865').startswith(b'%PDF'))
        self.assertEqual(len(list(csv.reader(io.StringIO(self.get('csv/public').decode('utf-8-sig'))))),361)
        self.post('reset/public',{'confirm':True})
        self.assertEqual(self.get('state/public')['need'],116)
    def test_review(self):
        docs=self.prep();case=self.add(docs)
        self.assertEqual(case['number'],'INV-042')
        self.assertEqual(case['status'],'ready')
        self.assertTrue(case['docs'][0]['spans']['buyer'])
        self.assertTrue(self.post('create',{'docs':docs})['duplicates'])
        for mode in ('proof','ai'):
            case=self.op(case,mode)
            self.assertEqual(case['status'],'hold')
            case=self.op(case,mode)
            self.assertEqual(case['status'],'ready')
        approved=self.op(case,'approve')
        self.assertTrue(approved['approved'])
        self.op(case,'approve',400)
        self.op(approved,'approve',400)
        self.assertTrue(self.get('report/demo/'+case['id']).startswith(b'%PDF'))
        self.op(approved,'request',400,order='INV-042',amount='110',description='Item')
        draft=self.op(approved,'request',order='INV-043',amount='900',description='Cotton table linen')
        self.assertEqual(draft['nextOrder']['reference'],'FLOW-INV043')
        self.assertTrue(self.get('request/'+draft['id']).startswith(b'%PDF'))
        self.op(draft,'delete')
        self.assertEqual(len(self.get('state/demo')['rows']),0)
    def test_batch(self):
        docs=self.file('invoice','invoices.csv')+self.file('bank','credits.csv')
        for d in docs:d['note']=d['message']
        ids=self.post('create',{'docs':docs})['ids']
        first,fee,last=[self.get('case/demo/'+id) for id in ids]
        self.assertEqual(first['remaining'],86500)
        self.assertNotIn('full payment',first['result']['question'])
        self.assertIn('no fee on this instalment',first['result']['question'])
        self.assertEqual(last['status'],'hold')
        self.assertEqual(fee['status'],'hold')
        allocation=self.op(first,'approve')
        self.assertTrue(allocation['approved'])
        last=self.get('case/demo/'+last['id'])
        self.assertEqual(last['status'],'ready')
        self.assertTrue(self.op(last,'approve')['approved'])
        self.op(allocation,'delete',400)
        d=[dict(index=i,fields=item['fields'],note=fee['note']) for i,item in enumerate(fee['docs'])]
        fee=self.op(fee,'update',docs=d+self.file('certificate','charges.txt'))
        self.assertEqual(fee['result']['follow'],3500)
        self.assertTrue(self.op(fee,'approve')['approved'])
        self.assertEqual(len(self.get('state/demo')['rows']),3)
        self.post('reset/demo',{'confirm':True})
        self.assertEqual(len(self.get('state/demo')['rows']),0)
    def test_isolation(self):
        docs=self.prep()
        c=self.add(docs)
        self.c=app.test_client()
        self.get('case/demo/'+c['id'],404)
        self.get('report/demo/'+c['id'],404)
        self.post('create',{'docs':docs},400)
        self.assertEqual(self.c.post('/desk/reset/demo',base_url=ORIGIN,json={'confirm':True}).status_code,403)
        self.assertEqual(self.c.get('/desk/state/demo',base_url='http://example.org').status_code,403)
        self.assertEqual(self.c.post('/desk/example',base_url=ORIGIN,headers={**headers,'Origin':'https://example.org'}).status_code,403)
    def test_conflicts(self):
        for i,field,value in [(3,'bill','W-99'),(2,'payer','Fake'),(2,'net','1010'),(2,'currency','EUR'),(2,'fee','-35'),(2,'gross','1,20'),(2,'net','1300')]:
            d=self.prep();d[i]['fields'][field]=value
            c=self.add(d)
            self.assertEqual(c['status'],'hold')
            self.op(c,'delete')
        d=self.prep();d[2]['note']='TX-73 covers the yellow cushions for INV-041.'
        c=self.add(d);self.assertEqual(c['status'],'hold')
        self.op(c,'delete')
        d=self.prep();cert=self.file('certificate','charges.txt')[0]
        cert['fields'].update(ref='TX-73',bill='SB-7042',fee='23')
        self.assertEqual(self.add(d+[cert])['title'],'Conflicting fee records')
    def test_double(self):
        c=self.add()
        d=self.prep();d[2]['fields']['ref']='TX-800';d[2]['note']='TX-800 covers the yellow cushions.'
        c2=self.add(d)
        self.assertTrue(self.op(c,'approve')['approved'])
        self.op(c2,'approve',400)
        self.assertEqual(self.get('case/demo/'+c2['id'])['status'],'hold')
        self.op(self.get('case/demo/'+c['id']),'delete')
        self.assertEqual(self.get('case/demo/'+c2['id'])['status'],'hold')
        self.assertIn('Changed evidence',self.get('case/demo/'+c2['id'])['title'])
    def test_csv_safe(self):
        d=self.prep();d[2]['fields']['payer']='=2+2'
        self.add(d)
        self.assertIn(b"'=2+2",self.get('csv/demo'))
if __name__=='__main__':unittest.main(verbosity=2)
