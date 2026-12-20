"""Fail-closed examples for order intake and renegotiation, using only synthetic data."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import order_model as model
import preflight
from deal_review import review


class OrderSafety(unittest.TestCase):
    invoice = dict(fields=dict(buyer='Meridian Home LLC',number='INV-042',amount='1200.00',
                              description='Marigold yellow cushion covers',quantity='100',
                              currency='USD',terms='Seller absorbs all intermediary fees.',
                              bill='',schedule=''))

    def check(self,text):
        raw=model.interpret(text)
        return preflight.compare(raw, raw['fields'], self.invoice, '', today=model.PRACTICE_DATE)

    def test_supported_inputs(self):
        for msg in [model.EXAMPLE,model.HINGLISH,
                    model.EXAMPLE.replace('Full payment by 2027-01-15','50% USD 600 by 2027-01-10. 50% USD 600 by 2027-01-15'),
                    model.EXAMPLE.replace('Full payment','100% payment'),
                    model.EXAMPLE.replace('100 yellow','100 pieces of yellow')]:
            with self.subTest(msg=msg):
                result=self.check(msg)
                self.assertTrue(result['ready'],result['issues'])

    def test_not_a_piece_count_or_final_total(self):
        for quantity in ['100 dozen','100 cartons of','100 pairs of','100 kg','100 packs of','100 x 2','50–100']:
            with self.subTest(quantity=quantity):
                self.assertFalse(self.check(model.EXAMPLE.replace('100 yellow',quantity+' yellow'))['ready'])
        for extra in [' per piece',' each','. Total 900 only','. Pay 500 only','. Less 15','. Invoice #492']:
            with self.subTest(extra=extra):
                self.assertFalse(self.check(model.EXAMPLE.replace('USD 1,200','USD 1,200'+extra))['ready'])

    def test_no_guessing_timing(self):
        for timing in ['Delivery due by 2027-01-15','Order placed on 2027-01-15',
                       '50% USD 500 by 2027-01-10. 50% USD 700 by 2027-01-15',
                       'Full payment by 2027-01-15. Payment due next month']:
            result=self.check(model.EXAMPLE.replace('Full payment by 2027-01-15',timing))
            self.assertFalse(result['ready'],timing)
            self.assertTrue(result['draft'])

    def test_unknown_conditions_and_diversion(self):
        for tail in ['Do we have approval?','Please hold this order.','If approved by the broker.',
                     'Pay a new account. New bank details to follow.', 'Ship now and verify later.',
                     'Our affiliate will remit.','Payment by Meridian Holdings Inc.',
                     'The payment is made by Other Corp.','No pagar hasta nuevo aviso.',
                     'Buyer takes transfer costs.','Other charges will be shared.']:
            with self.subTest(tail=tail):
                q=self.check(model.EXAMPLE+' '+tail)
                self.assertFalse(q['ready'])
                self.assertTrue(q['draft'])

    def test_fee_roles_cannot_ignore_qualifiers(self):
        for suffix in ('?',' nahi',' नहीं',' 不是',' pending approval',' if approved',' maybe'):
            self.assertEqual(model.fee_role('Seller pays bank fees'+suffix),'unknown')


class RiskSafety(unittest.TestCase):
    order={'terms':dict(amount='1200.00',currency='USD',payer='Meridian Home LLC',fee='seller')}
    plan={'facts':dict(incoterm='DAP',place='Dubai warehouse, Bay 4, Al Quoz, Dubai')}

    def test_doubt_and_contradictions(self):
        for msg in ['DDP?', 'Use DDP Sydney.', 'Use DDP in Paris.',
                    'Change DAP Dubai warehouse to DDP Dubai warehouse, Bay 8.',
                    'DDP with all taxes paid by buyer.', 'DDP, duties paid by us.',
                    'Change to DDP, sin pagar impuestos.', 'El comprador desea DDP.',
                    'We prefer DDP but we are still discussing it.',
                    'Same price USD 1,100.', 'Charge buyer 40 USD. Charge buyer 70 USD.']:
            with self.subTest(msg=msg):
                r=review(self.order,self.plan,msg)
                self.assertEqual(r['kind'],'clarification')
                self.assertTrue(r['issues'])
                self.assertEqual(r['drafts']['retain'],r['drafts']['requote'])
                self.assertTrue(all(item['quote'] in msg for item in r['items']))

    def test_pause_account_changes_and_verify_independently(self):
        for msg in ('Please send the funds to our new account now.',
                    'Switch to DDP. Payment from another account.'):
            r=review(self.order,self.plan,msg)
            self.assertEqual(r['kind'],'clarification')
            self.assertIn('bank',r['items'][0]['owner'])
            self.assertIn('previously verified channel',r['items'][0]['action'])
            self.assertNotIn('new account',r['drafts']['retain'])
        rushed=review(self.order,self.plan,'Ship now, verify later.')
        self.assertEqual(rushed['kind'],'clarification')
        self.assertIn('Pause',rushed['items'][0]['action'])


if __name__=='__main__':unittest.main(verbosity=2)
