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
        for case in ('balanced','short','wrong','duplicate','refund'):
            r=self.t.post('paytm/demo/check',{'case':case})
            self.assertEqual(r['ready'],case=='balanced')
            if case=='short':self.assertEqual(r['gap'],-100)
            if case=='wrong':self.assertEqual(r['gap'],0)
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
        self.assertNotIn(b'UTRMY',(fx.Path(fx.temp.name)/'desk.sqlite').read_bytes())
        self.t.post('security',dict(op='protect',password=secrets.token_urlsafe(22)))
        self.t.post('security',dict(op='lock'))
        self.t.get('paytm/private/config',423)
        self.t.get('paytm/private/pdf/'+r['token'],423)
        self.t.post(path,data,423)
        self.t.post('paytm/demo/status',dict(mode='success'))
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
