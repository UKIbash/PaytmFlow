"""Journey schedule projections use synthetic evidence only."""
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from journey_schedule import build


class Schedule(unittest.TestCase):
    def setUp(self):
        self.plan = dict(facts={'incoterm': 'DAP'}, edits={}, proof={}, stale=[])
        self.order = dict(id='FLOW-ABC123', created='2027-02-18T10:02:03+00:00',
                          terms=dict(currency='USD'),
                          schedule=[dict(amount=40000, due='2026-12-10'),
                                    dict(amount=80000, due='2026-12-20')])
        self.money = dict(paid=0, due=120000, conflict=False, refs=[])
        self.today = '2026-12-01'
        self.issues = {}

    def run_projection(self):
        result = build(self.plan, self.order, self.today, self.money, self.issues)
        self.alerts = result['alerts']
        self.assertEqual(result['done'], sum(t['status'] == 'done' for t in result['tasks']))
        self.assertEqual(result['total'], len(result['tasks']))
        return {t['id']: t for t in result['tasks']}

    def test_missing_dates_and_dependency_order(self):
        tasks = self.run_projection()
        self.assertEqual(tasks['agreement']['status'], 'done')
        self.assertEqual(tasks['product']['status'], 'ready')
        self.assertEqual(tasks['broker']['status'], 'blocked')
        self.assertFalse(tasks['product']['start'])
        self.assertFalse(tasks['delivery']['end'])
        seen = set()
        for t in tasks.values():
            self.assertTrue(set(t['deps']) <= seen)
            seen.add(t['id'])
        self.assertFalse(self.alerts)

    def test_shift_preserves_duration_and_targets(self):
        self.plan['facts'].update(shipmentDate='2026-12-10', deadline='2026-12-12')
        self.plan['edits'].update(
            origin=dict(start='2026-12-03', end='2026-12-08'),
            quote=dict(start='2026-12-04', end='2026-12-07', owner='Dev'),
            freight=dict(start='2026-12-07', end='2026-12-09'))
        before = deepcopy(self.plan)
        tasks = self.run_projection()
        self.assertEqual(self.plan, before)
        self.assertEqual(tasks['quote']['owner'], 'Dev')
        self.assertEqual(tasks['quote']['shift'], 4)
        self.assertEqual(tasks['quote']['end'], '2026-12-11')
        self.assertEqual(tasks['dispatch']['start'], '2026-12-13')
        self.assertEqual(tasks['dispatch']['target'], '2026-12-10')
        self.assertEqual(tasks['delivery']['shift'], 1)
        self.assertEqual(tasks['customs']['start'], '')
        self.assertEqual(tasks['pay1']['end'], '2026-12-10')
        self.assertTrue(any('Delivery exceeds' in a for a in self.alerts))
        self.plan['edits']['origin']['end'] = '2026-12-04'
        self.assertEqual(self.run_projection()['delivery']['shift'], 0)

    def test_actual_predecessor_overrides_forecast(self):
        self.today = '2026-12-08'
        self.plan['edits']['product'] = dict(start='2026-12-01', end='2026-12-02')
        self.plan['proof']['product'] = dict(date='2026-12-06', note='Signed specification')
        self.plan['edits']['origin'] = dict(start='2026-12-03', end='2026-12-05')
        tasks = self.run_projection()
        self.assertEqual(tasks['origin']['shift'], 3)
        self.assertEqual(tasks['origin']['end'], '2026-12-08')
        self.assertEqual(tasks['product']['actual'], '2026-12-06')
        self.assertTrue(any('Origin' in a for a in self.alerts))
        self.assertTrue(tasks['origin']['late'])

    def test_stale_evidence_stays_visible(self):
        self.plan['proof']['product'] = dict(date=self.today, note='Spec 3')
        self.plan['proof']['broker'] = dict(date=self.today, note='DAP confirmation')
        self.assertEqual(self.run_projection()['broker']['status'], 'done')
        self.plan['facts']['incoterm'] = 'DDP'
        self.plan['stale'] = ['broker', 'quote']
        tasks = self.run_projection()
        self.assertEqual(tasks['broker']['status'], 'review')
        self.assertIn('Seller', tasks['broker']['owner'])
        self.assertEqual(tasks['broker']['note'], 'DAP confirmation')
        self.assertEqual(tasks['quote']['status'], 'review')
        self.assertTrue(any('Cost review' in a for a in self.alerts))
        self.assertEqual(tasks['pay1']['status'], 'ready')

    def test_receipt_independence_reversal_and_conflict(self):
        self.today = '2026-12-12'
        self.issues = {'product': ['Verify material'], 'agreement': ['Check route']}
        self.plan['proof']['allocation'] = dict(date=self.today, note='Incorrect manual entry')
        first = self.run_projection()
        self.assertEqual(first['agreement']['status'], 'done')
        self.assertEqual(first['pay1']['status'], 'late')
        self.assertEqual(first['allocation']['status'], 'blocked')
        self.money.update(paid=40000, refs=['TX-1'])
        partial = self.run_projection()
        self.assertEqual(partial['pay1']['status'], 'done')
        self.assertEqual(partial['pay1']['actual'], '')
        self.assertEqual(partial['pay2']['status'], 'ready')
        self.money.update(paid=120000, refs=['TX-1', 'TX-2'])
        complete = self.run_projection()
        self.assertEqual(complete['allocation']['status'], 'done')
        self.assertEqual(complete['report']['status'], 'blocked')
        self.money['conflict'] = True
        self.assertEqual(self.run_projection()['allocation']['status'], 'review')
        self.money.update(paid=0, refs=[], conflict=False)
        self.assertEqual(self.run_projection()['allocation']['status'], 'blocked')

    def test_missing_or_inconsistent_proof(self):
        self.money.update(paid=120000)
        self.assertNotEqual(self.run_projection()['allocation']['status'], 'done')
        self.money.update(refs=['TX-3', 'tx-3 '])
        self.assertNotEqual(self.run_projection()['allocation']['status'], 'done')
        self.money.update(paid=120001, refs=['TX-3'])
        self.assertNotEqual(self.run_projection()['allocation']['status'], 'done')
        for record in (dict(date='2026-12-03', note='Future'), dict(date=self.today, note=' '),
                       dict(note='Undated')):
            self.plan['proof']['product'] = record
            self.assertEqual(self.run_projection()['product']['status'], 'review')

    def test_manual_reporting_event_requires_both_tracks(self):
        self.money.update(paid=120000, refs=['TX-1', 'TX-2'])
        for key, task in self.run_projection().items():
            if not task['auto'] and key != 'report':
                self.plan['proof'][key] = dict(date=self.today, note='Checked evidence for ' + key)
        self.assertEqual(self.run_projection()['report']['status'], 'ready')
        self.plan['proof']['report'] = dict(date=self.today, note='Reviewed bank and reporting references')
        self.assertTrue(all(task['status'] == 'done' for task in self.run_projection().values()))
        self.money.update(conflict=True)
        revised = self.run_projection()
        self.assertEqual(revised['report']['status'], 'review')
        self.assertEqual(revised['delivery']['status'], 'done')

    def test_invalid_edit(self):
        for date_string in ('2026-02-29', '20261201', '2026-12-00', '2026-12-02'):
            self.plan['edits']['product'] = dict(start=date_string, end=self.today)
            with self.assertRaises(ValueError):
                self.run_projection()


if __name__ == '__main__':
    unittest.main(verbosity=2)
