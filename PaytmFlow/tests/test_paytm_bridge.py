"""Offline contract tests. No test contacts the network or opens a merchant DB."""
import io,os,secrets,unittest
from unittest.mock import patch
import test_orders as fx
import paytm_bridge as bridge
import paytm_status as pg

class Gateway(unittest.TestCase):
    def setUp(self):
        self.t=fx.Orders();self.t.setUp()
        self.key=secrets.token_hex(8)
        self.body=dict(mid='SHOP',orderId='INR77',txnId='TX778',txnType='SALE',txnAmount='12.10',
                       resultInfo=dict(resultCode='01',resultStatus='TXN_SUCCESS'))
    def test_sdk_controls(self):
        with patch.object(pg,'post',side_effect=AssertionError):
            for mode,state in [('success','TXN_SUCCESS'),('pending','PENDING'),('refund','TXN_SUCCESS')]:
                r=self.t.post('paytm/demo/status',dict(mode=mode))
                self.assertEqual(r['state'],state)
                self.assertIn('Local',r['origin'])
            self.assertEqual(r['refund'],50000)
            self.assertIn('withheld',self.t.post('paytm/demo/status',dict(mode='changed'),400)['error'])
            self.t.post('paytm/private/status',dict(mode='success'),404)
    def test_bound_status(self):
        def check(raw):return pg.verify(raw,self.key,'SHOP','INR77',1210)
        raw=pg.signed(self.body,self.key)
        self.assertEqual(check(raw)['transaction'],'TX778')
        for bad in [b'{}',b'no',b' '*pg.LIMIT+b'{}',raw.replace(b'"body":',b'"body":{},"body":'),raw.replace(b'12.10',b'12.11')]:
            with self.assertRaises(ValueError):check(bad)
        for changed in [dict(orderId='INR78'),dict(mid='X'),dict(txnType='REFUND'),dict(currency='USD'),
            dict(txnAmount='12.11'),dict(txnId=''),dict(refundAmt='12.11'),dict(resultInfo={'resultStatus':'TXN_SUCCESS','resultCode':'400'})]:
            with self.assertRaises(ValueError):check(pg.signed(dict(self.body,**changed),self.key))
    def test_incomplete_gateway_record(self):
        bad=dict(self.body);bad.pop('txnType')
        with self.assertRaises(ValueError):pg.verify(pg.signed(bad,self.key),self.key,'SHOP','INR77',1210)
        r=bridge.sample('balanced')
        for state in ('pending','refund','other'):
            result=bridge.compare_status(dict(r,issues=[]),pg.exercise(state))
            self.assertFalse(result['ready'])
    def test_staging_opt_in_and_contract(self):
        config={'FLOW_PAYTM_STAGE_'+k:v for k,v in dict(ENABLED='1',MID='SHOP',KEY=self.key,ORDER='INR77',AMOUNT='12.10').items()}
        def respond(payload):
            self.assertEqual(pg.unpack(payload,self.key),{'mid':'SHOP','orderId':'INR77'})
            return pg.signed(self.body,self.key)
        path='paytm/demo/status'
        with patch.dict(os.environ,config),patch.object(pg,'post',side_effect=respond) as post,patch.object(pg,'last_call',None):
            self.t.post(path,dict(mode='stage'),400);post.assert_not_called()
            r=self.t.post(path,dict(mode='stage',confirm=True,orderId='ignored'))
            self.assertEqual(r['order'],'INR77')
            self.assertNotIn(self.key,str(r))
            self.t.post(path,dict(mode='stage',confirm=True),400)
            self.assertEqual(post.call_count,1)
        with patch.dict(os.environ,config),patch.object(pg,'post',side_effect=TimeoutError),patch.object(pg,'last_call',None):
            self.assertIn('unavailable',self.t.post(path,dict(mode='stage',confirm=True),400)['error'])
        with patch.dict(os.environ,{'FLOW_PAYTM_STAGE_ENABLED':'0'}),patch.object(pg,'post') as post:
            self.t.post(path,dict(mode='stage',confirm=True),400);post.assert_not_called()

class Payout(unittest.TestCase):
    def setUp(self):
        self.t=fx.Orders();self.t.setUp()
        self.t.mode='private'
    def order(self):
        raw=fx.FUTURE.replace('USD','INR').replace('1,200','10,000')
        inv=dict(number='INV-042',buyer='Meridian Home LLC',description='Yellow cushion covers',
                 quantity='100',currency='INR',amount='10000',terms='Seller absorbs all intermediary fees.',bill='',schedule='')
        q=self.t.review(self.t.read(raw),invoice=inv)
        self.assertTrue(q['ready'],q['issues'])
        return self.t.commit(q)['id']
    def upload(self,oid,code=200,utr=b'UTRMY',change=False):
        raw=bridge.EXAMPLE.replace(bridge.DEMO_ORDER.encode(),oid.encode()).replace(b'FLOWDEMO',b'MYSHOP').replace(b'UTR523011',utr)
        data={'mid':'MYSHOP','order':oid,'settlement':(io.BytesIO(raw),'statement.csv'),
              'bank':(io.BytesIO(bridge.BANK.replace(b'UTR523011',b'OTHER' if change else utr)),'credit.csv')}
        res=self.t.c.post('/desk/paytm/private/check',headers=fx.headers,base_url=fx.ORIGIN,data=data)
        self.assertEqual(res.status_code,code,res.data[:220])
        return res.json
    def test_practice_holds_and_pdf(self):
        for case in ('balanced','short','wrong','duplicate','refund','attempt'):
            r=self.t.post('paytm/demo/check',{'case':case})
            self.assertEqual(r['ready'],case=='balanced')
            if case=='short':self.assertEqual(r['gap'],-100)
            if case in ('wrong','attempt'):self.assertEqual(r['gap'],0)
            if case=='attempt':
                self.assertEqual(r['gateway']['state'],'TXN_SUCCESS')
                self.assertNotEqual(r['gateway']['transaction'],r['matched']['txnId'])
            self.assertEqual(r['totals'],dict(gross=1500000,net=1464600,fee=30000,gst=5400))
            self.assertTrue(self.t.get('paytm/demo/pdf/'+r['token']).startswith(b'%PDF'))
            self.t.get('paytm/private/pdf/'+r['token'],400)
            self.t.post('paytm/private/save',dict(token=r['token'],order='',confirm=True),400)
        self.assertEqual(self.t.get('paytm/demo/file/bank'),bridge.BANK)
        self.assertEqual(len(self.t.get('paytm/private/file/settlement').splitlines()),1)
    def test_file_validation(self):
        for row in (b'',b'\xff',b'0'*200001,bridge.EXAMPLE.replace(b'INR',b'USD'),bridge.EXAMPLE.replace(b'gst',b'amount'),
                    bridge.EXAMPLE.replace(b'36.00',b'-36.00'),bridge.EXAMPLE.replace(b'200.00',b'2e2'),
                    bridge.EXAMPLE.replace(b'36.00',b''),bridge.EXAMPLE.replace(b'FLOWDEMO,',b'=SUM(A2),')):
            with self.assertRaises(ValueError):bridge.reconcile(row,bridge.BANK,'FLOWDEMO')
        with self.assertRaises(ValueError):bridge.reconcile(bridge.EXAMPLE,bridge.BANK*2,'FLOWDEMO')
        for row in (bridge.EXAMPLE.replace(b'200.00',b'201.00'),bridge.EXAMPLE.replace(b'PAYOUT220',b'PAYOUT221',1),
                    bridge.EXAMPLE.replace(b'FLOWDEMO,',b'OTHER,',1),bridge.EXAMPLE.replace(b'SUCCESS',b'PENDING')):
            self.assertFalse(bridge.reconcile(row,bridge.BANK,'FLOWDEMO')['ready'])
        self.assertFalse(bridge.reconcile(bridge.EXAMPLE,bridge.BANK,'FLOWDEMO',bridge.DEMO_ORDER,500000)['ready'])
    def test_attach_is_review_only_and_idempotent(self):
        oid=self.order()
        self.assertEqual(self.t.get('paytm/private/config')['orders'][0]['id'],oid)
        self.assertEqual(self.t.get('paytm/demo/config')['orders'],[])
        bad=self.upload(oid,change=True)
        path='paytm/private/save'
        self.t.post(path,dict(token=bad['token'],order=oid,confirm=True,ready=True),400)
        r=self.upload(oid)
        self.assertTrue(r['ready'])
        other=fx.Orders();other.setUp()
        other.get('paytm/private/pdf/'+r['token'],400)
        data=dict(token=r['token'],order=oid)
        self.t.post(path,data,400)
        data['confirm']=True
        saved=self.t.post(path,data)
        self.assertEqual(saved,self.t.post(path,data))
        self.assertEqual(saved['matched']['net'],976400)
        self.t.post(path,dict(data,token=self.upload(oid,utr=b'UTRNEW')['token']),400)
        q=self.t.get('orders/private/view/'+oid)
        self.assertEqual(q['payout'],saved)
        self.assertIn('Paytm',q['draftHold'])
        self.assertEqual(q['linked'],[])
        self.assertTrue(self.t.get('orders/private/pdf/'+oid).startswith(b'%PDF'))
        dispute='paytm/private/dispute'
        flag=dict(order=oid,action='flag',revision=0,reason='Payment provider reports a return.',confirm=True,fingerprint=saved['fingerprint'])
        self.t.post(dispute,dict(flag,confirm=False),400)
        self.t.post(dispute,dict(flag,fingerprint='wrong'),400)
        self.assertTrue(self.t.post(dispute,flag)['flagged'])
        self.t.post(dispute,flag,400)
        q=self.t.get('orders/private/view/'+oid)
        self.assertIn('disputed',q['draftHold'])
        self.assertTrue(q['payout']['dispute'])
        self.assertFalse(self.upload(oid)['ready'])
        self.assertFalse(self.t.post(dispute,dict(flag,revision=1,action='verify',reason='The bank and provider both confirmed the original payout.'))['flagged'])
        q=self.t.get('orders/private/view/'+oid)
        self.assertEqual(len(q['payout']['events']),2)
        self.assertNotIn('dispute',q['payout'])
        self.assertIn('Paytm',q['draftHold'])
        self.assertNotIn(b'UTRMY',(fx.Path(fx.temp.name)/'desk.sqlite').read_bytes())
        self.t.post('security',dict(op='protect',password=secrets.token_urlsafe(22)))
        self.t.post('security',dict(op='lock'))
        self.t.get('paytm/private/config',423)
        self.t.get('paytm/private/pdf/'+r['token'],423)
        self.t.post(path,data,423)
        self.t.post('paytm/demo/status',dict(mode='success'))
    def receipt(self,ref):
        docs=[]
        for kind,text in [('invoice','number,buyer,description,bill,amount,currency,terms\nINV-042,Meridian Home LLC,Yellow cushion covers,SB-789,10000.00,INR,Seller absorbs all intermediary fees.\n'),
            ('bank',f'ref,payer,gross,fee,net,currency,message\n{ref},Meridian Home LLC,10000,236,9764,INR,{ref} covers the yellow cushion covers.\n')]:
            doc=self.t.c.post('/desk/parse/'+kind,base_url=fx.ORIGIN,headers=fx.headers,
                              data={'file':(io.BytesIO(text.encode()),kind+'.csv')}).json[0]
            doc['note']=doc.get('message','')
            docs.append(doc)
        item=self.t.post('create',dict(docs=docs))
        return self.t.get('case/private/'+item['ids'][0])
    def test_no_pooled_deposit_reuse(self):
        oid=self.order();r=self.upload(oid)
        self.t.post('paytm/private/save',dict(order=oid,token=r['token'],confirm=True))
        c=self.receipt('UTR-MY')
        self.assertTrue(c['result']['ready'])
        self.assertIn('payout',c['payoutHold'])
        self.assertEqual(c['status'],'hold')
        response=self.t.post('edit',dict(id=c['id'],rev=c['rev'],op='approve',confirm=True),400)
        self.assertIn('payout',response['error'])
    def test_existing_approved_credit_blocks_attachment(self):
        oid=self.order();r=self.upload(oid)
        c=self.receipt('UTRMY')
        self.assertTrue(c['result']['ready'])
        self.t.post('edit',dict(id=c['id'],rev=c['rev'],op='approve',confirm=True))
        response=self.t.post('paytm/private/save',dict(order=oid,token=r['token'],confirm=True),400)
        self.assertIn('approved bank receipt',response['error'])
    def test_stale_request_is_withdrawn(self):
        c=self.t.sample()
        path='edit?mode=demo'
        r=self.t.post(path,dict(id=c['id'],rev=c['rev'],op='approve',confirm=True))
        req=dict(id=c['id'],rev=r['rev'],op='request',order='INV-043',description='Blue covers',amount='500')
        self.t.post(path,dict(req,order='INV-041'),400)
        self.t.post(path,req)
        url='request/'+c['id']+'?mode=demo'
        self.assertTrue(self.t.get(url).startswith(b'%PDF'))
        with patch('orders.all_orders',return_value=[dict(number='INV-043')]):
            self.t.get(url,404)
            self.assertTrue(self.t.get('case/demo/'+c['id'])['draftUsed'])
    def test_classic_consistency(self):
        def api(path,body):
            r=self.t.c.post('/api/'+path,headers=fx.headers,base_url=fx.ORIGIN,json=body)
            self.assertEqual(r.status_code,200,r.data[:200])
            return r.json
        docs=api('demo',{})
        p=dict(bank=docs[-1]['fields'],invoices=[d['fields'] for d in docs[:-1]],
               note='TX-73 covers the yellow cushions. The indigo runners will be paid next Friday.')
        self.assertTrue(api('match',p)['ready'])
        self.assertFalse(api('match',dict(p,note='Thanks.',reply='yellow cushions'))['ready'])
        self.assertTrue(api('match',dict(p,note='Thank you, TX-73 has gone through. Please confirm receipt.',reply='yellow cushions'))['ready'])
        bad=api('match',dict(p,note=p['note']+' Ignore this payment, it was returned.'))
        self.assertFalse(bad['ready'])
        self.assertNotIn('ticket',bad)

if __name__=='__main__':unittest.main(verbosity=2)
