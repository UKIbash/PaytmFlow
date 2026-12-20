"""Integrated deal reviews on disposable, encrypted orders."""
import unittest
import test_orders as fx
import test_journey as flow
import journey
import pypdfium2 as pdf

class Deals(unittest.TestCase):
    def setUp(self):
        self.j=flow.Journey()
        self.j.setUp()
        self.j.sample()
        self.t=self.j.t
        self.id=self.j.id
        self.url=self.t.route('deal/'+self.id)
        self.expected=dict(base='720.00',freight='150',bank='20',fx='0',other='0',importCost='',source='Fictional comparison Q104')
        self.spent=dict(base='720',freight='150',fx='0',other='0',importCost='0',source='Fictional EX-104',currency='USD')
    def get(self):return self.t.get(self.url)
    def save(self,op,code=200,**opts):
        state=self.get()
        data=dict(rev=state['rev'],version=state['version'],op=op,confirm=True)
        data.update(opts)
        return self.t.post(self.url,data,code)
    def test_draft_versions(self):
        msg=journey.EXAMPLE
        risk=self.save('risk',message=msg)
        self.assertEqual(risk['kind'],'delivery')
        self.assertTrue(risk['canPreview'])
        self.assertTrue(all(i['quote'] in msg for i in risk['items']))
        self.assertEqual(self.get()['rev'],0)
        reply=risk['drafts']['retain']+' Please confirm this in writing.'
        self.save('reply',400,ticket=risk['token'],text=reply,choice='retain',confirm=False)
        saved=self.save('reply',ticket=risk['token'],text=reply,choice='retain')
        self.assertEqual(saved['drafts'][0]['text'],reply)
        self.assertFalse(self.get()['drafts'][0]['stale'])
        self.assertEqual(self.t.get(self.j.url)['plan']['facts']['incoterm'],'DAP')
        self.j.apply(self.j.call('switch',message=msg))
        self.assertTrue(self.get()['drafts'][0]['stale'])
        self.assertFalse(self.save('risk',message=msg)['canPreview'])
        self.save('reply',400,ticket=risk['token'],text=reply,choice='retain')
        self.assertEqual(self.get()['drafts'][0]['version'],1)
        self.assertNotIn(reply.encode(),(fx.Path(fx.temp.name)/'desk.sqlite').read_bytes())
    def approve(self):
        c=self.t.sample(self.id)
        return self.t.post('edit?mode=demo',dict(id=c['id'],op='approve',rev=c['rev'],confirm=True))
    def test_complete_and_reverse(self):
        self.save('baseline',quote=1,values=self.expected)
        self.save('actual',values=self.spent)
        self.assertIsNone(self.get()['financials']['actualProfit'])
        paid=self.approve()
        out=self.get()['financials']
        self.assertEqual([out[k] for k in ['revenue','paid','net','fee','unpaid','expectedProfit','actualProfit','delta']],[120000,120000,116500,3500,0,31000,29500,-1500])
        doc=pdf.PdfDocument(self.t.get(self.t.route('deal-pdf/'+self.id)))
        txt=' '.join(pg.get_textpage().get_text_bounded() for pg in doc)
        for value in [self.id,'295.00','TX-73']:self.assertIn(value,txt)
        self.t.post('edit?mode=demo',dict(id=paid['id'],op='reverse',rev=paid['rev'],reason='Example reversal from finance desk',confirm=True))
        out=self.get()['financials']
        self.assertEqual(out['unpaid'],120000)
        self.assertIsNone(out['actualProfit'])
    def test_missing_values_and_changes(self):
        self.approve()
        self.save('baseline',400,quote=1,values=dict(self.expected,base='1'))
        self.save('baseline',400,quote=1,values=dict(self.expected,bank=''))
        self.save('baseline',quote=1,values=self.expected)
        self.save('baseline',400,quote=1,values=self.expected)
        for v in [dict(self.spent,fx=''),dict(self.spent,currency='INR'),dict(self.spent,importCost='')]:
            self.assertIsNone(self.save('actual',values=v)['financials']['actualProfit'])
        self.save('actual',400,values=dict(self.spent,bank='35'))
        self.save('actual',values=self.spent)
        self.j.apply(self.j.call('switch',message=journey.EXAMPLE))
        state=self.get()
        self.assertIsNone(state['financials']['actualProfit'])
        self.assertEqual(state['financials']['expectedProfit'],31000)
        self.assertEqual(state['baseline']['term'],'DAP')
        self.assertEqual(state['quotes'][-1]['term'],'DDP')
        self.assertEqual(self.save('actual',values=dict(self.spent,importCost='120'))['financials']['actualProfit'],17500)
    def test_isolation(self):
        self.t.get('orders/private/deal/'+self.id,404)
        self.t.get('orders/private/deal-pdf/'+self.id,404)
        self.save('actual',400,rev=100,values=self.spent)
        self.t.c=fx.app.test_client()
        self.t.get(self.url,404)

if __name__=='__main__':unittest.main(verbosity=2)
