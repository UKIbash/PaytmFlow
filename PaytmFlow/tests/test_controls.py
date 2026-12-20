"""Control checks for local storage, source integrity, conflicting records and live balances."""
import os,sys,unittest,tempfile,io,csv,secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
temp=tempfile.TemporaryDirectory()
os.environ['FLOW_DATA']=temp.name
import pypdfium2 as pdf
from app import app,ORIGIN
from paper import ROOT
import desk
app.config['TESTING']=True
headers={'Origin':ORIGIN,'X-Flow':'1'}
class Controls(unittest.TestCase):
    def setUp(self):self.c=app.test_client()
    def post(self,path,d,code=200):
        res=self.c.post('/desk/'+path,json=d,base_url=ORIGIN,headers=headers)
        self.assertEqual(res.status_code,code,res.data[:250])
        return res.json
    def get(self,path,code=200):
        res=self.c.get('/desk/'+path,base_url=ORIGIN)
        self.assertEqual(res.status_code,code,res.data[:250])
        return res.json if res.is_json else res.data
    def upload(self,kind,name,content):
        r=self.c.post('/desk/parse/'+kind,data={'file':(io.BytesIO(content),name)},base_url=ORIGIN,headers=headers)
        self.assertEqual(r.status_code,200,r.data[:200])
        return r.json
    def docs(self,ref='ZX-113',amount='156.00',fee='0.00'):
        inv=b'number,buyer,description,bill,amount,currency,terms\nINV-418,Seabird Fiction Ltd,Ceramic blue bowls,SB-778,156.00,USD,The seller absorbs intermediary bank fees.'
        b=('ref,payer,gross,fee,net,currency,message\n'+ref+',Seabird Fiction Ltd,156.00,'+fee+','+amount+',USD,'+ref+' covers the ceramic blue bowls.').encode()
        docs=self.upload('invoice','order.csv',inv)+self.upload('bank','payment.csv',b)
        docs[-1]['note']=docs[-1]['message']
        return docs
    def create(self,*args):
        s=self.post('create',dict(docs=self.docs(*args)))
        self.assertEqual(s['space'],'private')
        return self.get('case/private/'+s['ids'][0])
    def op(self,c,op,code=200,**kw):
        mode='demo' if c['practice'] else 'private'
        return self.post('edit?mode='+mode,dict(id=c['id'],rev=c['rev'],op=op,confirm=True,**kw),code)
    def test_same_amount_challenge(self):
        run=lambda msg,**o:self.post('twin',dict(message=msg,**o))['result']
        self.assertFalse(run('')['ready'])
        self.assertEqual(run('TX-73 covers indigo runners.')['title'],'Apply to INV-040')
        self.assertEqual(run('TX-73 covers yellow cushions.')['title'],'Apply to INV-042')
        self.assertFalse(run('TX-73 covers indigo runners.',hide=True)['ready'])
        self.assertFalse(run('TX-73 covers yellow cushions.',ai=False)['ready'])
        self.assertEqual(self.get('state/private')['rows'],[])
    def test_vault(self):
        c=self.create()
        self.assertTrue(c['result']['ready'])
        raw=(desk.path/'desk.sqlite').read_bytes()
        for word in [b'Seabird Fiction',b'ZX113',b'Ceramic blue bowls',self.c.get_cookie('flow_desk',domain='127.0.0.1').value.encode()]:
            self.assertNotIn(word,raw)
        password=secrets.token_urlsafe(22)
        self.post('security',dict(op='protect',password=password))
        self.assertEqual(self.get('case/private/'+c['id'])['note'],c['note'])
        self.post('security',dict(op='lock'))
        for url in ['state/private','case/private/'+c['id'],'csv/private','report/private/'+c['id']]:self.get(url,423)
        self.op(c,'approve',423)
        self.post('security',dict(op='unlock',password='incorrect phrase'),400)
        self.assertTrue(self.get('profile')['locked'])
        self.assertEqual(self.get('state/public')['unique'],360)
        self.post('security',dict(op='unlock',password=password))
        self.assertFalse(self.get('profile')['locked'])
        self.assertTrue(self.op(c,'approve')['approved'])
    def test_practice_separation(self):
        d=self.post('example',{})
        d[2]['note']=d[2]['message']
        result=self.post('create',dict(docs=d))
        self.assertEqual(result['space'],'demo')
        self.assertEqual(len(self.get('state/demo')['rows']),1)
        self.assertEqual(self.get('state/private')['rows'],[])
        self.get('case/private/'+result['ids'][0],404)
        self.post('create',dict(docs=[d[0],self.docs()[-1]]),400)
        self.create()
        self.post('reset/demo',{'confirm':True})
        self.assertEqual(len(self.get('state/private')['rows']),1)
    def test_live_balances_and_reversal(self):
        docs=[]
        for k,n in [('invoice','invoices.csv'),('bank','credits.csv')]:
            docs.extend(self.upload(k,n,(ROOT/'samples'/n).read_bytes()))
        for d in docs:d['note']=d['message']
        first,_,last=self.post('create',dict(docs=docs))['ids']
        read=lambda id:self.get('case/demo/'+id)
        a=self.op(read(first),'approve')
        self.assertIn('865.00',a['draft'])
        b=self.op(read(last),'approve')
        a=read(first)
        self.assertEqual(a['balance']['open'],0)
        self.assertEqual(a['result']['atApproval'],86500)
        self.assertNotIn('865.00',a['draft'])
        rows=list(csv.DictReader(io.StringIO(self.get('csv/demo').decode('utf-8-sig'))))
        self.assertEqual([r['openPrincipalOnce'] for r in rows if r['openPrincipalOnce']],['USD 0.00'])
        doc=pdf.PdfDocument(self.get('report/demo/'+first))
        txt=' '.join(page.get_textpage().get_text_bounded() for page in doc)
        self.assertIn('Current principal USD 0.00',txt)
        self.assertNotIn('payment date for the remaining',txt)
        self.op(a,'reverse',400,reason='incorrect earlier allocation')
        self.op(b,'reverse',reason='reversed by test operator')
        self.assertEqual(read(first)['balance']['open'],86500)
        self.assertTrue(any('Allocation reversed' in e['event'] for e in read(last)['audit']))
    def test_changed_amount_and_conflict(self):
        c=self.create()
        same=self.post('create',dict(docs=self.docs()))['duplicates'][0]
        self.assertFalse(same['conflict'])
        dup=self.post('create',dict(docs=self.docs('ZX-113','154.00','2.00')))['duplicates'][0]
        self.assertTrue(dup['conflict'])
        self.op(c,'approve',400)
        refreshed=self.get('case/private/'+c['id'])
        self.assertEqual(refreshed['status'],'hold')
        self.op(refreshed,'approve',400)
        self.op(refreshed,'resolve',400,reason='ok')
        resolved=self.op(refreshed,'resolve',reason='Original statement rechecked against authorised source.')
        self.assertEqual(resolved['status'],'ready')
        self.assertEqual(len(resolved['resolved']),1)
        self.assertTrue(self.op(resolved,'approve')['approved'])
    def test_parallel_invoice_blocks_double_allocation(self):
        a=self.create()
        b=self.create('ZX-114')
        self.assertEqual([a['status'],b['status']],['ready','ready'])
        a=self.op(a,'approve')
        self.op(b,'approve',400)
        self.assertEqual(self.get('case/private/'+b['id'])['status'],'hold')
        self.op(a,'delete',400)
        self.op(a,'reverse',reason='Original bank credit was reversed')
        self.assertEqual(self.get('case/private/'+b['id'])['status'],'ready')
    def test_user_cannot_invent_fee(self):
        d=self.docs('ZX-116','150.00','')
        d[-1]['fields']['fee']='6.00'
        c=self.get('case/private/'+self.post('create',dict(docs=d))['ids'][0])
        self.assertEqual(c['status'],'hold')
        self.assertFalse(self.op(c,'approve')['approved'])
        self.assertIn('amount changed',c['title'].casefold())
    def test_conflict_selects_corrected_advice(self):
        c=self.create()
        self.post('create',dict(docs=self.docs('ZX-113','154.00','2.00')))
        changed=self.get('case/private/'+c['id'])
        verified=self.op(changed,'replace',index=0,reason='Read the revised original wire advice.')
        self.assertEqual(verified['net'],'154.00')
        self.assertEqual(verified['status'],'ready')
        self.assertNotEqual(c['docs'][-1]['digest'],verified['docs'][-1]['digest'])
        self.assertTrue(self.op(verified,'approve')['approved'])
    def test_concurrent_approval(self):
        from concurrent.futures import ThreadPoolExecutor
        c=self.create()
        credential=self.c.get_cookie('flow_desk',domain='127.0.0.1').value
        def worker(_):
            client=app.test_client()
            client.set_cookie('flow_desk',credential,domain='127.0.0.1')
            return client.post('/desk/edit',json=dict(id=c['id'],rev=c['rev'],op='approve',confirm=True),base_url=ORIGIN,headers=headers).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(worker,range(2))),[200,400])
        balances=self.get('state/private')['balances']
        self.assertEqual(len(balances),1)
        self.assertEqual(balances[0]['applied'],15600)
    def test_idle_access(self):
        import vault
        password=secrets.token_urlsafe(22)
        self.post('security',dict(op='protect',password=password))
        self.create()
        key=self.c.get_cookie('flow_unlock',domain='127.0.0.1').value
        saved=vault._sessions[key]
        vault._sessions[key]=(saved[0],saved[1],0)
        self.get('state/private',423)
        self.assertTrue(self.get('profile')['locked'])
        self.post('security',dict(op='unlock',password=password))
        self.assertEqual(len(self.get('state/private')['rows']),1)
    def test_pre_upgrade_profile(self):
        import json,sqlite3
        c=self.create()
        profile=self.c.get_cookie('flow_desk',domain='127.0.0.1').value
        legacy=secrets.token_hex(24)
        with sqlite3.connect(desk.path/'desk.sqlite') as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?)',(legacy,c['id'],'ZX113',json.dumps(c)))
        db.close()
        self.c.set_cookie('flow_desk',legacy,domain='127.0.0.1')
        self.assertEqual(self.get('case/private/'+c['id'])['reference'],'ZX-113')
        with sqlite3.connect(desk.path/'desk.sqlite') as db:
            self.assertIsNone(db.execute('SELECT id FROM records WHERE owner=?',(legacy,)).fetchone())
        db.close()
        self.c.set_cookie('flow_desk',profile,domain='127.0.0.1')
        self.assertEqual(self.get('case/private/'+c['id'])['reference'],'ZX-113')
    def test_edited_statement_cannot_supersede_source(self):
        docs=self.docs()
        docs[-1]['note']='ZX-113 paid for ceramic blue bowls.'
        id=self.post('create',dict(docs=docs))['ids'][0]
        c=self.get('case/private/'+id)
        self.assertEqual(c['status'],'hold')
        self.assertEqual(c['title'],'Statement message changed')
    def test_missing_model_holds(self):
        from unittest.mock import patch
        with patch('encoder.model',side_effect=OSError('missing local assets')):
            res=self.post('twin',dict(message='TX-73 covers the yellow cushions.'),400)
        self.assertIn('Local AI could not start',res['error'])
        self.assertEqual(self.get('state/demo')['rows'],[])
    def test_protected_links(self):
        c=self.create()
        self.get('request/'+c['id'],404)
        self.post('edit?mode=public',dict(id=c['id'],op='approve',confirm=True,rev=1),400)
        self.get('report/demo/'+c['id'],404)
        self.get('csv/other',404)

if __name__=='__main__':unittest.main(verbosity=2)
