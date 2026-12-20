"""Regression checks for source contradictions, schedule drift and changing ledger evidence."""
import unittest

import test_journey as fixture  # Sets up an isolated store before importing the app.
import journey
import route_rules


class JourneyReview(unittest.TestCase):
    def setUp(self):
        self.order = dict(id='demo', practice=True,
                          terms=dict(currency='USD', amount='1200', goods='yellow cushion covers'),
                          invoice=dict(description='Marigold yellow cushion covers'),
                          schedule=[dict(amount=120000, due='2027-01-15')])
        self.paid = dict(paid=0, due=120000, refs=[], conflict=False, allocations=[])
        self.plan = journey.sample()

    def guide(self):
        return journey.guide(self.order, self.plan, self.paid)

    def test_selectors_cannot_override_contradictory_original_text(self):
        for message in ['Include polyester filling in every cover.', 'Send by air freight.',
                        'Use 60% cotton with 40% other fibres.', 'These are knitted cushion covers.']:
            with self.subTest(message=message):
                self.order['message'] = message
                result = self.guide()
                self.assertFalse(result['rules']['supported'])
                self.assertIsNone(result['margin']['amount'])
                self.assertEqual(result['next'], 'product')
        self.order['message'] = '100% cotton woven covers, no inserts. Non-knit.'
        self.assertEqual(self.guide()['margin']['amount'], 33000)

    def test_destination_scope_and_invoice_conflict(self):
        self.plan['facts'].update(destination='GB', place='Shanghai warehouse')
        self.assertFalse(self.guide()['rules']['supported'])
        self.plan['facts']['place'] = 'London warehouse'
        self.order['invoiceSource'] = dict(destination='Dubai warehouse, UAE')
        comparison = self.guide()
        self.assertTrue(comparison['rules']['supported'])
        self.assertIn('revised invoice', comparison['hold'])
        self.assertIn('docs', comparison['issues'])
        result = route_rules.evaluate(self.plan['facts'], comparison['today'],
                                      order=dict(self.order, practice=False))
        self.assertFalse(result['supported'])
        self.assertTrue(all(item['status'] == 'hold' for item in result['rules']))

    def test_billing_address_is_not_a_ship_to_instruction(self):
        self.order.update(practice=False, message='Buyer in London. Ship to us in Dubai.')
        self.assertTrue(route_rules.evaluate(self.plan['facts'], '2026-12-01', order=self.order)['supported'])
        self.order['message'] = 'Buyer in Dubai. Ship to London warehouse.'
        self.assertFalse(route_rules.evaluate(self.plan['facts'], '2026-12-01', order=self.order)['supported'])

    def test_margin_cannot_ignore_missing_dates_or_conflicting_costs(self):
        for section, key, value in [('facts', 'deadline', ''), ('facts', 'deadline', '2027-01-02'),
                                    ('costs', 'source', 'pending'), ('costs', 'importCost', '450.00')]:
            with self.subTest(key=key, value=value):
                self.plan = journey.sample()
                self.plan[section][key] = value
                result = self.guide()
                self.assertIsNone(result['margin']['amount'])
                self.assertTrue(result['hold'])

    def test_stale_proof_cannot_hide_expired_quote_or_review_window(self):
        self.plan['stale'] = ['production']
        self.plan['proof']['production'] = dict(date='2026-12-01', note='Superseded record')
        self.plan['edits']['production']['end'] = '2027-01-20'
        result = self.guide()
        dispatch = next(x for x in result['schedule']['tasks'] if x['id'] == 'dispatch')
        self.assertGreaterEqual(dispatch['effective'], '2027-01-20')
        self.assertIn('Quote expires before forecast dispatch', result['margin']['missing'])
        self.assertIsNone(result['margin']['amount'])
        self.plan['edits']['production']['end'] = '2027-03-25'
        self.assertFalse(self.guide()['rules']['supported'])

    def test_standalone_approval_and_replaced_reporting_evidence(self):
        flow = fixture.Journey()
        flow.setUp()
        flow.sample()
        case = flow.t.sample()

        def change(case, op, **details):
            return flow.t.post('edit?mode=demo', dict(id=case['id'], rev=case['rev'], op=op,
                                                      confirm=True, **details))

        case = change(case, 'approve')
        held = flow.t.get(flow.url)
        self.assertIn('standalone', held['payments']['issue'])
        self.assertEqual(flow.step(held, 'allocation')['status'], 'review')
        case = change(case, 'link', orderId=flow.id)
        self.assertEqual(flow.t.get(flow.url)['payments']['paid'], 120000)
        for task in ['product', 'origin', 'labels', 'broker', 'quote', 'freight', 'production',
                     'docs', 'dispatch', 'report']:
            out = flow.record(task)
        self.assertEqual(flow.step(out, 'report')['status'], 'done')
        case = change(case, 'reverse', reason='Independent finance review')
        change(case, 'approve')
        replaced = flow.t.get(flow.url)
        self.assertEqual(flow.step(replaced, 'allocation')['status'], 'done')
        self.assertEqual(flow.step(replaced, 'report')['status'], 'review')
        self.assertEqual(flow.step(flow.record('report'), 'report')['status'], 'done')
        amended = flow.call('dates', task='production', start='', end='', owner='Workshop',
                            after='freight', confirm=True)
        self.assertTrue({'production', 'dispatch', 'report'}.issubset(amended['plan']['stale']))
        self.assertEqual(flow.step(flow.record('production'), 'dispatch')['status'], 'review')


if __name__ == '__main__':
    unittest.main(verbosity=2)
