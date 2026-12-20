"""Synthetic language and currency regressions. Run python tests/test_language.py."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from decision import analyze, cents, responsibility


class PaymentLanguage(unittest.TestCase):
    def review(self,note,**changes):
        common=dict(currency='USD',buyer='Meridian Home LLC',
                    terms='The seller absorbs all intermediary bank fees.')
        invoices=[
            dict(common,number='INV-041',bill='SB-7041',description='Indigo table runners',amount='1165.00'),
            dict(common,number='INV-042',bill='SB-7042',description='Marigold yellow cushion covers',amount='1200.00')
        ]
        bank=dict(ref='TX-73',currency='USD',payer='Meridian Home LLC',
                  gross='1200.00',net='1165.00',fee='35.00')
        return analyze(dict(invoices=invoices,bank=bank,note=note,**changes))

    def test_current_references(self):
        for fragment in (', INV-041.', '. Bill SB-7041.', '. Transfer RR-887.',
                         '. Also INV-999.', '. Invoice 041.', '. Invoice INVXYZ.', ', indigo runners.'):
            with self.subTest(fragment=fragment):
                self.assertFalse(self.review('TX-73 covers the yellow cushions'+fragment)['ready'])
        self.assertFalse(self.review('TX-73-A covers the yellow cushions.')['ready'])
        self.assertFalse(self.review('TX-73 covers the red cushions.')['ready'])
        self.assertFalse(self.review('TX-73 covers the yellow cushions or the runners.')['ready'])

    def test_matching_colour_is_insufficient(self):
        for goods in ('yellow paint','yellow flowers','yellow lampshades','marigold cloth bags',
                      'marigold yellow flowers','yellow duvet'):
            with self.subTest(goods=goods):
                self.assertFalse(self.review('TX-73 covers the '+goods+'.')['ready'])

    def test_unambiguous_future_payment(self):
        for note in (
            'TX-73 covers the yellow cushions. INV-041 will be paid next Friday.',
            'TX-73 covers the yellow cushions and the runners will be paid next week.',
            'TX-73 covers the yellow cushions. We will pay USD 1,165 for the runners next month.',
            'TX-73 se peele cushion ka payment ho gaya. Indigo runners ka paisa agle hafte aayega.',
            'TX-73 covers the yellow cushions. Status: Paid.',
        ):
            with self.subTest(note=note):
                result=self.review(note)
                self.assertTrue(result['ready'],result)
                self.assertEqual(result['candidate'],1)

    def test_message_amount_and_currency(self):
        for fragment in ('USD 600','100 EUR','USD 1,20','£1,200.00','JPY1200','₹1200',
                         'USD 1,165.00','USD 1,200.01','$1,200.00, fees: $36','1,200.00, net: 1,164.00'):
            with self.subTest(fragment=fragment):
                self.assertFalse(self.review('TX-73 covers the yellow cushions for '+fragment+'.')['ready'])
        for fragment in ('USD 1,200.00','USD1200','1,200.00 USD','$1200.00',
                         'USD 1,200.00, fees: USD 35.00, net USD 1165.00'):
            with self.subTest(fragment=fragment):
                result=self.review('TX-73 covers the yellow cushions for '+fragment+'.')
                self.assertTrue(result['ready'],result)

    def test_nonfinal_evidence(self):
        for extra in ('Payment failed.', 'Status: N/A.', 'Awaiting settlement.', 'No funds received.',
                      'Do not allocate.', 'Please wait.', 'Transaction reversed.', 'This is pending.',
                      'Payment bounced.', 'Please pause this.'):
            with self.subTest(extra=extra):
                self.assertFalse(self.review('TX-73 covers the yellow cushions. '+extra)['ready'])

    def test_reply_preserves_original(self):
        for note in ('TX-73 payment failed.', 'TX-73 went through for INV-041.',
                     'TX-73 went through for USD 600.', 'TX-99 went through.'):
            with self.subTest(note=note):
                self.assertFalse(self.review(note,reply='yellow cushions')['ready'])
        self.assertTrue(self.review('TX-73 went through.',reply='yellow cushions')['ready'])

    def test_fee_terms(self):
        for terms in ('Buyer pays shipping costs.', 'Seller bears freight charges.',
                      'Seller absorbs intermediary fees only if paid in advance.',
                      'Seller pays the first USD 10 of charges.', 'Seller bears bank fees up to $10.',
                      'The buyer pays all customs charges.', 'Buyer pays tax and all other costs.',
                      'Seller pays bank charges, buyer handles remaining fees.'):
            with self.subTest(terms=terms):self.assertEqual(responsibility(terms),'unknown')
        for terms in ('Buyer guarantees full net receipt.', 'Buyer shall bear all transfer fees.',
                      'All bank charges are borne by the buyer.', 'Buyer pays all intermediary bank fees.'):
            with self.subTest(terms=terms):self.assertEqual(responsibility(terms),'buyer')
        self.assertEqual(responsibility('The seller absorbs all intermediarybankfees.'),'seller')
        self.assertEqual(responsibility('The exporter covers all wire charges.'),'seller')

    def test_minor_units(self):
        for text in ('1,20','123,45,678','1234567890123','1,234,567,890,123.00','-35',
                     '1.234,56','1..00','1,200.000','(1200)','12 00','1234567890123.00'):
            with self.subTest(text=text):self.assertIsNone(cents(text))
        for text in ('1234567.89','1,234,567.89','12,34,567.89'):
            with self.subTest(text=text):self.assertEqual(cents(text),123456789)


if __name__=='__main__':unittest.main(verbosity=2)
