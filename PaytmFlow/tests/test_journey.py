"""Order-bound journey HTTP checks on test_orders' temporary database."""
import unittest,io
import test_orders as fixture
import journey
import pypdfium2 as pdf

class Journey(unittest.TestCase):
    def setUp(self):
        self.t=fixture.Orders()
        self.t.setUp()
        self.o=self.t.create()
        self.id=self.o['id']
        self.url=self.t.route('journey/'+self.id)
        self.rev=0
    def call(self,op,code=200,**data):
        out=self.t.post(self.url,dict(rev=self.rev,op=op,**data),code)
        if code==200 and 'plan' in out and not out.get('ticket'):self.rev=out['plan']['rev']
        return out
    def apply(self,v):
        return self.call('apply',ticket=v['ticket'],confirm=True)
    def sample(self):
        return self.apply(self.call('sample'))
    def step(self,out,id):
        return next(t for t in out['schedule']['tasks'] if t['id']==id)
    def record(self,id):
        return self.call('record',task=id,date='2026-12-01',note='Checked referenced record A-104 with the broker',confirm=True)
    def test_preview_confirm_change_and_ledger(self):
        x=self.call('sample')
        self.assertEqual(self.t.get(self.url)['plan']['rev'],0)
        self.assertEqual(x['proposed']['margin']['amount'],33000)
        v=self.apply(x)
        c=self.t.sample(self.id)
        c=self.t.post('edit?mode=demo',dict(id=c['id'],op='approve',rev=c['rev'],confirm=True))
        before=self.t.get(self.url)
        self.assertEqual(before['payments']['paid'],120000)
        self.assertEqual(self.step(before,'allocation')['status'],'done')
        y=self.call('switch',message=journey.EXAMPLE)
        self.assertIsNone(y['proposed']['margin']['amount'])
        self.assertEqual(y['plan']['facts']['incoterm'],'DDP')
        self.assertEqual(y['plan']['costs']['freight'],'')
        self.assertIn('broker',y['event']['affected'])
        self.assertEqual(self.t.get(self.url)['plan']['facts']['incoterm'],'DAP')
        saved=self.apply(y)
        self.assertIn('Seller',self.step(saved,'broker')['owner'])
        self.assertEqual(saved['payments'],before['payments'])
        self.assertEqual(self.t.get(self.url)['plan'],saved['plan'])
        self.assertEqual(self.t.get(self.t.route('view/'+self.id))['terms'],self.o['terms'])
        self.assertEqual(self.step(saved,'allocation')['status'],'done')
        rev=self.t.post('edit?mode=demo',dict(id=c['id'],op='reverse',rev=c['rev'],reason='Bank requested an independent review',confirm=True))
        self.assertFalse(rev['approved'])
        self.assertEqual(self.t.get(self.url)['payments']['paid'],0)
    def test_timing_change_affects_delivery(self):
        v=self.sample()
        out=self.call('dates',task='production',owner='Factory supervisor',start='2026-12-14',end='2027-01-20',confirm=True)
        self.assertGreater(self.step(out,'dispatch')['shift'],0)
        self.assertEqual(self.step(out,'production')['owner'],'Factory supervisor')
        self.assertEqual(out['plan']['facts']['deadline'],v['plan']['facts']['deadline'])
        self.assertTrue(out['schedule']['alerts'])
        self.assertTrue(out['hold'])
        self.call('dates',400,task='freight',owner='A',start='2027-02-03',end='2027-01-02',confirm=True)
    def test_versioned_evidence(self):
        self.sample()
        self.call('record',400,task='quote',date='2026-12-01',note='No prerequisites met',confirm=True)
        self.call('record',400,task='product',date='2028-12-01',note='Not valid actual date',confirm=True)
        self.call('record',400,task='allocation',date='2026-12-01',note='Cannot forge payment',confirm=True)
        for key in ('product','broker','origin','quote'):
            out=self.record(key)
            self.assertEqual(self.step(out,key)['status'],'done')
        out=self.apply(self.call('switch',message=journey.EXAMPLE))
        self.assertIn('broker',out['plan']['stale'])
        self.assertEqual(self.step(out,'broker')['status'],'review')
        self.assertEqual(self.step(out,'product')['status'],'done')
        self.assertIn('A-104',self.step(out,'broker')['note'])
        self.record('broker')
        out=self.call('withdraw',task='product',confirm=True,note='Supplier issued corrected product revision')
        self.assertEqual(self.step(out,'broker')['status'],'review')
        self.assertIn('broker',out['plan']['stale'])
        self.assertTrue(self.t.get(self.t.route('view/'+self.id))['draftHold'])
    def test_unsupported_and_other_markets(self):
        p=self.sample()['plan']
        for market,town in [('US','Newark'),('GB','London'),('LK','Colombo'),('OTHER','Shanghai')]:
            p=self.apply(self.call('plan',facts=dict(p['facts'],destination=market,place=town+' warehouse'),costs=p['costs'],message='Merchant supplied new buyer location'))
            self.assertEqual(p['rules']['supported'],market!='OTHER',p['rules']['issues'])
            p=p['plan']
        out=self.apply(self.call('plan',facts=dict(p['facts'],product='filled',destination='US',place='Newark warehouse'),costs=p['costs'],message='Different product awaiting broker'))
        self.assertFalse(out['rules']['supported'])
        self.assertIsNone(out['margin']['amount'])
    def test_single_named_point_in_change(self):
        self.sample()
        x=self.call('switch',message='Change DAP Dubai warehouse to DDP, same price and deadline.')
        self.assertEqual(x['plan']['facts']['incoterm'],'DDP')
        self.assertIn('Dubai',x['plan']['facts']['place'])
        self.call('switch',400,message='DDP, same price and deadline.')
    def test_conflicting_language_or_party(self):
        self.sample()
        for msg in ['DDP','Change DAP Dubai warehouse to DDP London warehouse, same price and deadline.',journey.EXAMPLE+' Different payer.',journey.EXAMPLE+' 不要','DDP Dubai warehouse, same price and deadline. Cancel it.']:
            self.call('switch',400,message=msg)
        self.assertEqual(self.t.get(self.url)['plan']['rev'],1)
    def test_scope_stale_and_downloads(self):
        x=self.call('sample')
        self.call('apply',400,ticket=x['ticket'],confirm=False)
        self.apply(x)
        self.call('apply',400,ticket=x['ticket'],confirm=True)
        self.t.get('orders/private/journey/'+self.id,404)
        self.t.get('orders/private/journey-pdf/'+self.id,404)
        f=self.t.get('orders/demo/journey-pdf/'+self.id)
        doc=pdf.PdfDocument(f)
        txt=' '.join(pg.get_textpage().get_text_bounded() for pg in doc)
        self.assertIn(self.id,txt)
        self.assertIn('Dubai',txt)
        self.t.c=fixture.app.test_client()
        self.t.get(self.url,404)
    def test_prereqs_and_expired_quote(self):
        self.sample()
        out=self.call('dates',task='production',start='2026-12-14',end='2027-01-08',owner='Workshop',after='freight',confirm=True)
        task=self.step(out,'production')
        self.assertIn('freight',task['deps'])
        self.assertIn('quote',task['deps'])
        self.assertIsNone(out['margin']['amount'])
        self.assertTrue(any('Quote expires' in x for x in out['schedule']['alerts']))
        self.call('dates',400,task='product',start='',end='',owner='',after='dispatch',confirm=True)
        self.assertEqual(self.t.get(self.url)['plan']['rev'],self.rev)
    def test_private_rekey(self):
        t=self.t
        t.mode='private'
        raw=fixture.FUTURE.replace('Meridian Home LLC','Verde Test LLC')
        inv=dict(number='INV-042',buyer='Verde Test LLC',description='Yellow cushion covers',quantity='100',currency='USD',amount='1200',terms='Seller absorbs all intermediary fees.',bill='',schedule='')
        s=t.commit(t.review(t.read(raw),invoice=inv))
        self.url=t.route('journey/'+s['id'])
        self.call('sample',400)
        p=journey.empty()
        p['facts']['consignee']='UniqueTestConsignee'
        out=self.apply(self.call('plan',facts=p['facts'],costs=p['costs'],message='Redacted buyer instructions'))
        self.assertNotIn(b'UniqueTestConsignee',(fixture.Path(fixture.temp.name)/'desk.sqlite').read_bytes())
        filePath='orders/private/evidence/'+s['id']+'/product'
        staged=t.c.post('/desk/'+filePath,base_url=fixture.ORIGIN,headers=fixture.headers,data={'file':(io.BytesIO(b'Sample of supplier specification for 100 cushion covers.'),'redacted.txt')})
        self.assertEqual(staged.status_code,200)
        self.assertIn('supplier',staged.json['excerpt'])
        self.assertEqual(len(staged.json['digest']),64)
        self.assertNotIn(b'Sample of supplier',(fixture.Path(fixture.temp.name)/'desk.sqlite').read_bytes())
        sec=fixture.secrets.token_urlsafe(21)
        t.post('security',dict(op='protect',password=sec))
        t.post('security',dict(op='lock'))
        t.get(self.url,423)
        t.post('security',dict(op='unlock',password=sec))
        self.assertEqual(t.get(self.url)['plan'],out['plan'])
if __name__=='__main__':unittest.main(verbosity=2)
