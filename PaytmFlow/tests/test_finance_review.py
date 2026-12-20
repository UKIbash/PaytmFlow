"""Exercise payment approvals with synthetic documents and a disposable profile."""
import copy
import unittest

import test_orders as fixture  # Installs temporary FLOW_DATA before importing the app.
import engine
import ledger
import preflight
import profit_math


class FinanceReview(unittest.TestCase):
    def setUp(self):
        self.desk=fixture.Orders()
        self.desk.setUp()

    def action(self,c,op,**extra):
        return self.desk.post('edit?mode=demo',dict(id=c['id'],op=op,rev=c['rev'],confirm=True,**extra))

    def test_unlinked_payment_is_neither_a_debt_nor_a_credit(self):
        order=self.desk.create()
        c=self.action(self.desk.sample(),'approve')
        self.assertEqual(c['result']['remaining'],0)
        held=profit_math.compare(order,{},{},[c])
        self.assertIsNone(held['unpaid'])
        self.assertIsNone(held['paid'])
        self.assertIsNone(held['actualProfit'])
        linked=self.action(c,'link',orderId=order['id'])
        checked=profit_math.compare(order,{},{},[linked])
        self.assertEqual((checked['paid'],checked['unpaid'],checked['fee']),(120000,0,3500))

    def test_dispute_reaches_the_second_invoice(self):
        order=self.desk.create()
        c=self.action(self.desk.sample(order['id']),'approve')
        # The same reference was submitted again with inconsistent secondary proof.
        other=copy.deepcopy(c)
        other['id']='new'
        other['approved']=False
        other['orderId']=None
        ledger.selected(other)['number']='DIFFERENT'
        other['conflicts']=[dict(documents=c['docs'])]
        rows=[c,other]
        self.assertTrue(ledger.with_balance(c,ledger.overview(rows))['balance']['disputed'])
        self.assertIsNone(profit_math.compare(order,{},{},rows)['paid'])
        self.assertEqual(profit_math.compare(order,{},{},[c])['paid'],120000)

    def test_truncated_counterparty_is_not_legal_evidence(self):
        c=self.desk.sample()
        for d in c['docs']:
            for key in ['buyer','payer']:
                if d['fields'].get(key):d['fields'][key]='Meridian Home'
        c['result']=engine.decide(c['docs'],c['note'])
        ledger.check_revision(c)
        self.assertFalse(c['result']['ready'])
        self.assertIn('proof',c['result']['title'])

    def test_changed_source_cannot_masquerade_as_duplicate(self):
        c=self.desk.sample()
        docs=copy.deepcopy(c['docs'][::-1])
        self.assertIsNone(ledger.conflict(c,docs,c['note']))
        next(d for d in docs if d['kind']=='bank')['original']['gross']='1800'
        self.assertIsNotNone(ledger.conflict(c,docs,c['note']))

    def test_changed_invoice_terms_reopen_evidence_review(self):
        order=self.desk.create()
        c=self.desk.sample(order['id'])
        self.assertTrue(order['invoiceSource']['destination'])
        for line in ['Quantity: 101','Due date: 2029-07-22','Destination: Colombo, Sri Lanka']:
            changed=copy.deepcopy(c)
            target=next(d for d in changed['docs'] if d['kind']=='invoice' and d['fields']['number']=='INV-042')
            target['text']+='\n'+line
            self.assertIsNotNone(ledger.conflict(c,changed['docs'],c['note']),line)
            self.assertTrue(preflight.reconciliation(order,changed)['issues'],line)

    def test_ambiguous_credit_is_withheld(self):
        c=self.desk.sample()
        self.assertTrue(engine.decide(c['docs'],c['note'])['ready'])
        for note in [c['note']+' The buyer pays all bank fees.',
                     c['note']+' 银行退回款项。',
                     'TX-73 covers the yellow filled cushions.']:
            with self.subTest(note=note):
                self.assertFalse(engine.decide(c['docs'],note)['ready'])
        ledger.bank(c)['payer']='Meridian Home L.L.C.'
        self.assertFalse(engine.decide(c['docs'],c['note'])['ready'])

    def test_material_and_filling_are_binding(self):
        for a,b in [('yellow cotton cushion covers','yellow polyester cushion covers'),
                    ('yellow filled cushions','yellow unfilled cushion covers'),
                    ('woven cotton cushion covers','knitted cotton cushion covers')]:
            self.assertFalse(preflight.compare_goods(a,b)[0])
        self.assertTrue(preflight.compare_goods('yellow cushion covers','marigold yellow cushion covers')[0])

    def test_invoice_labels_and_unsupported_values(self):
        def read(text):
            return preflight.invoice_record(dict(fields=dict(amount='1200'),text=text,spans={},name='test',method='test'))
        for text in ['Quantity: 100 cartons','Qty: 100 kg','Qty: 100 dozen','Due date: 2027-02-29',
                     'Payment due date: next week','Quantity: 5\nQuantity: 2 boxes']:
            self.assertTrue(read(text)['issues'],text)
        self.assertFalse(read('Buyer: USA\nBilling address: London')['destination'])
        for label in ['Destination: ', 'Destination  ', 'Consignee address: ', 'Ship to ', 'Ship-to: ']:
            parsed=read(label+'Dubai, UAE\nQuantity: 100 pcs\nPayment due: 2027-02-28')
            self.assertEqual(parsed['destination'],'Dubai, UAE')
            self.assertEqual(parsed['fields']['quantity'],'100')
            self.assertEqual(parsed['fields']['schedule'],'2027-02-28 1200')
            self.assertFalse(parsed['issues'])


if __name__=='__main__':unittest.main()
