"""Order, preflight, workspace and receipt regression suite. Uses a disposable data store."""
import io,os,sys,tempfile,unittest,secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
temp=tempfile.TemporaryDirectory()
os.environ['FLOW_DATA']=temp.name
from app import app,ORIGIN
from order_model import EXAMPLE,HINGLISH
from paper import ROOT
from preflight import schedule
import pypdfium2 as pdf
from datetime import date,timedelta
FUTURE=EXAMPLE.replace('2027-01-15',(date.today()+timedelta(days=90)).isoformat())
app.config['TESTING']=True
headers={'Origin':ORIGIN,'X-Flow':'1'}

class Orders(unittest.TestCase):
    def setUp(self):
        self.c=app.test_client()
        self.mode='demo'
    def post(self,path,p,code=200):
        res=self.c.post('/desk/'+path,json=p,headers=headers,base_url=ORIGIN)
        self.assertEqual(res.status_code,code,res.data[:200])
        return res.json
    def get(self,path,code=200):
        res=self.c.get('/desk/'+path,base_url=ORIGIN)
        self.assertEqual(res.status_code,code,res.data[:200])
        return res.json if res.is_json else res.data
    def route(self,name):return 'orders/'+self.mode+'/'+name
    def read(self,text=EXAMPLE,**opts):
        return self.post(self.route('read'),dict(message=text,**opts))
    def review(self,r,reason='',fields=None,invoice=None):
        return self.post(self.route('check'),dict(token=r['token'],terms=fields or r['analysis']['fields'],invoice=invoice or (r['invoice'] or {}).get('fields'),reason=reason))
    def commit(self,q,code=200,**opts):
        p={k:q[k] for k in ['ticket','terms','invoice','reason']}
        p.update(confirm=True);p.update(opts)
        return self.post(self.route('confirm'),p,code)
    def create(self):
        q=self.review(self.read())
        self.assertTrue(q['ready'],q['issues'])
        return self.commit(q)
    def sample(self,orderId=None):
        docs=self.post('example',{})
        docs[2]['note']=docs[2]['message']
        res=self.post('create',dict(docs=docs,orderId=orderId))
        return self.get('case/demo/'+res['ids'][0])
    def test_bilingual(self):
        for message in [EXAMPLE,HINGLISH]:
            r=self.read(message);a=r['analysis']
            self.assertEqual(a['fields']['quantity'],'100')
            self.assertIn('yellow cushion',a['source']['goods'])
            self.assertEqual(a['fields']['fee'],'seller')
            self.assertEqual(a['fields']['schedule'],'2027-01-15 1200.00')
            self.assertTrue(a['clauses'])
            check=self.review(r)
            self.assertTrue(check['ready'],check['issues'])
            self.assertGreater(check['similarity'],.52)
    def test_dictated_deadline_is_not_a_payer(self):
        message = ('Meera ji, we need 100 yellow cushion covers.\nTotal USD 1,200.\n'
                   'Buyer: Meridian Home LLC\nPayer: Meridian Home LLC\nInvoice INV-042\n'
                   'Full payment will be made by 2027-01-15.\nSeller will bear bank charges.')
        for deadline in ['2027-01-15', '15 January 2027']:
            result = self.review(self.read(message.replace('2027-01-15', deadline)))
            self.assertTrue(result['ready'], result['issues'])
        for changed in ['Meridian Holdings Inc', '2027-01-15 by Meridian Holdings Inc',
                        '2027-01-15. Another payment is made by Other Corp']:
            result = self.review(self.read(message.replace('2027-01-15', changed)))
            self.assertFalse(result['ready'])
            self.assertTrue(any('third party' in issue for issue in result['issues']))
    def test_unknowns(self):
        for message in ['100 yellow cushion covers',EXAMPLE.split('The seller')[0],EXAMPLE.replace('USD 1,200',''),EXAMPLE.replace('2027-01-15','next Friday'),EXAMPLE.replace('Payment will come from Meridian Home LLC.',''),EXAMPLE.replace('USD 1,200','$1,200'),EXAMPLE.replace('Full payment','50% advance')]:
            check=self.review(self.read(message))
            self.assertFalse(check['ready'],message)
            self.assertTrue(check['draft'])
            self.assertIsNone(check['ticket'])
            self.commit(check,400)
    def test_contradictions(self):
        for message in [EXAMPLE.replace('USD 1,200','USD 1,213'),EXAMPLE.replace('INV-042','INV-041'),EXAMPLE.replace('100 yellow','101 yellow'),EXAMPLE.replace('yellow','blue'),EXAMPLE.replace('seller absorbs','buyer pays'),EXAMPLE+' Buyer pays all bank fees.',EXAMPLE.replace('USD','EUR'),EXAMPLE.replace('2027-01-15','2027-02-30')]:
            check=self.review(self.read(message))
            self.assertFalse(check['ready'],message)
    def test_parent_payer(self):
        r=self.read(EXAMPLE.replace('from Meridian Home LLC','from Meridian Holdings Inc'))
        q=self.review(r)
        self.assertEqual(q['contact'],'Bank trade desk')
        self.assertIn('authority',q['draft'])
        r['analysis']['fields']['payer']='Meridian Home LLC'
        self.assertFalse(self.review(r,'User changed payer to match')['ready'])
    def test_schedule(self):
        full=EXAMPLE.replace('Full payment by 2027-01-15','50% by 2027-01-10. 50% by 2027-01-15')
        first=self.review(self.read(full))
        self.assertTrue(first['ready'],first['issues'])
        self.assertEqual(sum(x['amount'] for x in first['schedule']),120000)
        for msg in [full.replace('50%','30%'),full.replace('01-10','02-01'),full.replace('01-10','01-15')]:
            self.assertFalse(self.review(self.read(msg))['ready'])
        c=self.sample(self.commit(first)['id'])
        self.assertFalse(c['result']['ready'])
        self.assertIn('instalment',c['result']['question'])
    def test_no_rewrite_or_unreviewed_confirmation(self):
        check=self.review(self.read())
        self.commit(check,400,confirm=False)
        self.commit(check,400,terms=dict(check['terms'],amount='1201'))
        order=self.commit(check)
        self.assertEqual(self.commit(check)['id'],order['id'])
        different=self.review(self.read(EXAMPLE.replace('01-15','02-15')))
        self.commit(different,400)
        self.assertEqual(self.get(self.route('view/'+order['id']))['terms'],order['terms'])
        self.assertEqual(len(self.get('orders/demo')['rows']),1)
    def test_receipt_loop(self):
        o=self.create();c=self.sample(o['id'])
        self.assertEqual(c['number'],'INV-042')
        self.assertEqual(c['agreement']['fee'],'seller')
        self.assertEqual(c['result']['documentedFee'],3500)
        self.assertEqual(c['result']['follow'],0)
        self.assertEqual(c['result']['remaining'],0)
        for role,hide,follow in [('buyer',False,3500),('seller',False,0),('buyer',True,None),('unknown',False,None)]:
            p=self.post(self.route('scenario/'+c['id']),dict(rev=c['rev'],fee=role,hide=hide))
            self.assertEqual(p['follow'],follow)
        reread=self.get('case/demo/'+c['id'])
        self.assertEqual(reread['rev'],c['rev'])
        self.assertEqual(reread['result']['follow'],0)
        hold=self.post('edit?mode=demo',dict(id=c['id'],rev=c['rev'],op='proof'))
        self.assertFalse(hold['result']['ready'])
        self.assertIn('proof',hold['title'])
        self.assertEqual(len(self.get(self.route('view/'+o['id']))['linked']),1)
        self.assertIn(o['id'].encode(),self.get('csv/demo'))
        for url in [self.route('pdf/'+o['id']),'report/demo/'+c['id']]:
            doc=pdf.PdfDocument(self.get(url))
            txt=' '.join(pg.get_textpage().get_text_bounded() for pg in doc)
            self.assertIn(o['id'],txt)
    def test_no_full_request_after_standalone_receipt(self):
        o=self.create()
        def current_pdf():
            doc=pdf.PdfDocument(self.get(self.route('pdf/'+o['id'])))
            return ' '.join(pg.get_textpage().get_text_bounded() for pg in doc)
        self.assertIn('Please quote',current_pdf())
        c=self.sample()
        self.assertTrue(self.get(self.route('view/'+o['id']))['draftHold'])
        self.assertNotIn('Please quote',current_pdf())
        self.post('edit?mode=demo',dict(id=c['id'],rev=c['rev'],op='approve',confirm=True))
        self.assertIn('No payment request',current_pdf())
    def test_existing_receipt_path(self):
        c=self.sample();self.assertTrue(c['result']['ready'])
        self.assertFalse(c.get('agreement'))
        approved=self.post('edit?mode=demo',dict(id=c['id'],rev=c['rev'],op='approve',confirm=True))
        o=self.create()
        linked=self.post('edit?mode=demo',dict(id=c['id'],rev=approved['rev'],op='link',orderId=o['id'],confirm=True))
        self.assertTrue(linked['approved'])
        self.assertEqual(linked['orderId'],o['id'])
    def test_isolation(self):
        o=self.create()
        self.get('orders/private/view/'+o['id'],404)
        self.get('orders/private/pdf/'+o['id'],404)
        self.assertEqual(self.get('orders/private')['rows'],[])
        self.get('orders/public',404)
        prev=self.c
        self.c=app.test_client()
        self.get('orders/demo/view/'+o['id'],404)
        self.c=prev
        self.post('reset/demo',dict(confirm=True))
        self.assertEqual(self.get('orders/demo')['rows'],[])
    def test_private_manual_and_vault(self):
        self.mode='private'
        r=self.read(FUTURE.replace('Meridian Home LLC','Orchard Demo LLC'))
        i=dict(number='INV-042',buyer='Orchard Demo LLC',description='Yellow cushion covers',quantity='100',currency='USD',amount='1200',terms='Seller absorbs all intermediary fees.',bill='SB-50',schedule='')
        q=self.review(r,invoice=i)
        self.assertTrue(q['ready'],q['issues'])
        o=self.commit(q)
        self.assertNotIn(b'Orchard Demo LLC',(Path(temp.name)/'desk.sqlite').read_bytes())
        secret=secrets.token_urlsafe(22)
        self.post('security',dict(op='protect',password=secret))
        self.post('security',dict(op='lock'))
        self.get(self.route('view/'+o['id']),423)
        self.get(self.route('pdf/'+o['id']),423)
        self.post('security',dict(op='unlock',password=secret))
        self.assertEqual(self.get(self.route('view/'+o['id']))['id'],o['id'])
        self.post('reset/private',dict(confirm=True))
        self.assertEqual(self.get('orders/private')['rows'],[])
    def test_no_silent_correction(self):
        for src,key,value in [('101 yellow','quantity','100'),('100 blue','goods','yellow cushion covers')]:
            r=self.read(EXAMPLE.replace('100 yellow',src))
            r['analysis']['fields'][key]=value
            self.assertFalse(self.review(r,'Merchant changed item to match invoice')['ready'])
    def test_unknown_script(self):
        for clause in ['बैंक शुल्क विक्रेता नहीं देगा','卖方不支付银行费用','البائع لن يدفع الرسوم','Seller nahi dega','Please do not transfer the full amount.']:
            q=self.review(self.read(EXAMPLE+'\n'+clause))
            self.assertFalse(q['ready'])
            self.assertIsNone(q['ticket'])
    def test_wrong_order_link(self):
        o=self.create()
        docs=self.post('example',{})
        docs[2]['note']=docs[2]['message']
        others=[d for d in docs if d['kind']=='bank' or d['kind']=='invoice' and d['fields']['number']=='INV-041']
        self.assertEqual(len(others),2)
        self.post('create',dict(docs=others,orderId=o['id']),400)
        receipt=self.post('create',dict(docs=others))
        c=self.get('case/demo/'+receipt['ids'][0])
        self.post('edit?mode=demo',dict(id=c['id'],rev=c['rev'],op='link',orderId=o['id'],confirm=True),400)
        self.assertFalse(self.get('case/demo/'+c['id']).get('orderId'))
    def test_screenshot_intake(self):
        from reportlab.pdfgen.canvas import Canvas
        raw=io.BytesIO();canvas=Canvas(raw,pagesize=(600,110))
        canvas.setFont('Helvetica',19)
        canvas.drawString(25,70,'100 yellow cushion covers')
        canvas.drawString(25,30,'Buyer: Meridian Home LLC')
        canvas.save()
        png=io.BytesIO()
        doc=pdf.PdfDocument(raw.getvalue())
        doc[0].render(scale=2).to_pil().save(png,format='PNG')
        png.seek(0)
        res=self.c.post('/desk/orders/private/scan',headers=headers,base_url=ORIGIN,data={'file':(png,'message.png')})
        self.assertEqual(res.status_code,200,res.data[:180])
        self.assertIn('yellow',res.json['text'].lower())
        self.assertIn('meridian',res.json['text'].lower())
        self.assertEqual(self.get('orders/private')['rows'],[])
    def test_real_upload(self):
        self.mode='private'
        raw=b'Invoice number: INV-042\nBuyer: Meridian Home LLC\nDescription: Yellow cushion covers\nQuantity: 100\nCurrency: USD\nInvoice total: 1200.00\nFee terms: Seller bears all bank charges.'
        data=self.c.post('/desk/parse/invoice',base_url=ORIGIN,headers=headers,data={'file':(io.BytesIO(raw),'invoice.txt')}).json[0]
        r=self.read(FUTURE,invoiceToken=data['token'])
        self.assertTrue(self.review(r)['ready'])
        self.post(self.route('check'),dict(token=r['token'],terms=r['analysis']['fields'],invoice=dict(r['invoice']['fields'],amount='1900')),400)

if __name__=='__main__':unittest.main(verbosity=2)
