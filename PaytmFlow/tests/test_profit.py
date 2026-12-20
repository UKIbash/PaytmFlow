"""Monetary projections exercise the same linked records as the merchant desk."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profit_math import compare


class ProfitTests(unittest.TestCase):
    def setUp(self):
        self.order = dict(id='FLOW-1', terms=dict(amount='1200',currency='USD',payer='Test Home',fee='seller'),
                          invoice=dict(number='INV-42',buyer='Test Home',currency='USD',amount='1200'))
        self.plan = dict(facts=dict(incoterm='DAP'))
        self.baseline = dict(base='720',freight='150',importCost='',bank='20',fx='0',other='0',
                             term='DAP',source='Quote Q-104',version=1)
        self.actual = dict(base='720',freight='150',importCost='0',fx='0',other='0',
                           source='Supplier and carrier invoices',currency='USD')
        self.deal = dict(baseline=self.baseline,actual=self.actual)

    def case(self, ref='TX-73', gross='1200', net='1165', fee='35', charge=3500):
        bank = dict(ref=ref,gross=gross,net=net,fee=fee,currency='USD',payer='Test Home')
        return dict(orderId=self.order['id'],approved=True,
                    result=dict(candidate=0,ready=True,documentedFee=charge,follow=0),
                    docs=[dict(kind='invoice',fields=self.order['invoice']),dict(kind='bank',fields=bank)])

    def evaluate(self, *cases):
        return compare(self.order,self.plan,self.deal,cases)

    def test_sample_and_immutable_sources(self):
        case = self.case()
        self.actual['document']=dict(name='supplier.pdf',digest='b1a357139900'+'e'*52)
        original = copy.deepcopy((self.order,self.plan,self.deal,case))
        r = self.evaluate(case)
        self.assertEqual(r['issues'],[])
        self.assertEqual((r['revenue'],r['paid'],r['net'],r['fee'],r['unpaid']),(120000,120000,116500,3500,0))
        self.assertEqual((r['expectedProfit'],r['actualProfit'],r['delta']),(31000,29500,-1500))
        self.assertIn('USD 15.00',r['insight'])
        self.assertEqual(len(r['lines']),6)
        self.assertIn('supplier.pdf [b1a357139900]',r['lines'][0]['source'])
        self.assertIn('TX-73',r['lines'][3]['source'])
        self.assertEqual(original,(self.order,self.plan,self.deal,case))
        self.assertEqual(json.loads(json.dumps(r)),r)

    def test_buyer_fee_recovery_is_not_profit(self):
        self.order['terms']['fee']='buyer'
        case=self.case()
        case['result']['follow']=3500
        self.actual['bank']='35'
        r=self.evaluate(case)
        self.assertEqual(r['possibleRecovery'],3500)
        self.assertEqual(r['unpaid'],0)
        self.assertEqual(r['actualProfit'],29500)

    def test_open_unallocated_reversed_and_unrelated(self):
        case=self.case()
        other=dict(case,orderId='FLOW-2')
        for rows in [[],[other],[dict(case,approved=False)],[dict(case,approved=False,reversals=[{}])]]:
            r=self.evaluate(*rows)
            self.assertEqual(r['paid'],0)
            self.assertEqual(r['unpaid'],120000)
            self.assertIsNone(r['fee'])
            self.assertIsNone(r['actualProfit'])
        self.assertEqual(self.evaluate(dict(case,reversals=[{}]))['paid'],120000)

    def test_partial_then_remainder_and_zero_documented_fee(self):
        first=self.case('TX-1','350','340','10',1000)
        last=self.case('TX-2','850','850','0',0)
        r=self.evaluate(first)
        self.assertEqual((r['unpaid'],r['paid'],r['fee']),(85000,35000,1000))
        self.assertIsNone(r['actualProfit'])
        self.assertIsNone(r['lines'][3]['delta'])
        r=self.evaluate(first,last)
        self.assertEqual((r['paid'],r['net'],r['actualProfit']),(120000,119000,32000))
        self.assertEqual(r['refs'],['TX-1','TX-2'])

    def test_dispute_currency_overpayment_and_duplicate(self):
        clean=self.case()
        changed=self.case()
        changed['docs'][1]['fields']['currency']='AED'
        for rows in [[dict(clean,conflicts=[{}])],[clean, self.case('TX73')],[changed],
                     [clean,self.case('TX74')],[dict(clean,withhold=True)],[self.case(net='1100')]]:
            r=self.evaluate(*rows)
            self.assertIsNone(r['actualProfit'])
            self.assertIsNone(r['fee'])
            self.assertIsNone(r['unpaid'])
            self.assertTrue(r['issues'])

    def test_no_fee_inference_from_gap(self):
        case=self.case(fee='')
        self.assertIsNone(self.evaluate(case)['actualProfit'])
        cert=dict(kind='certificate',fields=dict(ref='TX-73',currency='USD',fee='35.00'))
        case['docs'].append(cert)
        self.assertEqual(self.evaluate(case)['actualProfit'],29500)
        cert['fields']['ref']='TX-74'
        self.assertIsNone(self.evaluate(case)['actualProfit'])

    def test_missing_cost_or_mixed_currency_is_unknown(self):
        for key,v in [('base','-10'),('fx',''),('freight','150.000'),('base',True),('other','1e3'),
                      ('importCost',''),('currency','INR'),('source','')]:
            self.deal['actual']=dict(self.actual,**{key:v})
            r=self.evaluate(self.case())
            self.assertIsNone(r['actualProfit'])
            self.assertIsNone(r['delta'])
            self.assertEqual(r['expectedProfit'],31000)
        self.deal['actual']=dict(self.actual,other='450.95')
        self.assertEqual(self.evaluate(self.case())['actualProfit'],-15595)

    def test_baseline_frozen_across_delivery_change(self):
        self.plan['facts']['incoterm']='DDP'
        self.actual['importCost']='120'
        r=self.evaluate(self.case())
        self.assertEqual((r['expectedProfit'],r['actualProfit'],r['delta']),(31000,17500,-13500))
        self.assertIn('Import and clearance',r['insight'])
        self.baseline['term']='DDP'
        self.assertIsNone(self.evaluate(self.case())['expectedProfit'])
        self.baseline['importCost']='125'
        self.assertEqual(self.evaluate(self.case())['expectedProfit'],18500)

    def test_real_approval_shape(self):
        import test_orders as fixture
        t=fixture.Orders()
        t.setUp()
        self.order=t.create()
        case=t.sample(self.order['id'])
        approved=t.post('edit?mode=demo',dict(id=case['id'],op='approve',rev=case['rev'],confirm=True))
        self.assertEqual(self.evaluate(approved)['actualProfit'],29500)
        reversed_case=t.post('edit?mode=demo',dict(id=case['id'],op='reverse',rev=approved['rev'],
                                              reason='Review original bank advice again',confirm=True))
        self.assertIsNone(self.evaluate(reversed_case)['actualProfit'])


if __name__=='__main__':
    unittest.main(verbosity=2)
