"""Exercise the review-only rule catalogue without user data or a network."""
import json
from pathlib import Path
import sys
import unittest
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from route_rules import evaluate


PLACES = {'US': 'Newark warehouse', 'AE': 'Dubai warehouse',
          'LK': 'Colombo warehouse', 'GB': 'London warehouse'}
BASE = dict(destination='AE', product='empty', fibre='cotton', weave='woven',
            use='indoor', incoterm='DAP', place='Dubai warehouse',
            consignee='Meridian Home LLC', mode='sea', shipmentDate='2027-01-04')


class RouteChecks(unittest.TestCase):
    def run_check(self, asof='2026-12-20', **changes):
        return evaluate(dict(BASE, **changes), asof)

    def assert_held(self, result):
        self.assertFalse(result['supported'])
        self.assertTrue(result['issues'])
        self.assertTrue(result['rules'])
        self.assertTrue(all(r['status'] == 'hold' for r in result['rules']))

    def test_all_markets_are_review_only_with_traceable_evidence(self):
        for code, place in PLACES.items():
            with self.subTest(code=code):
                result = self.run_check('2026-12-01', destination=code, place=place)
                self.assertTrue(result['supported'], result['issues'])
                self.assertEqual(result['issues'], [])
                self.assertEqual(result, json.loads(json.dumps(result)))
                rows = result['rules']
                self.assertEqual(len(rows), len({item['id'] for item in rows}))
                self.assertTrue(any(item['id'].startswith(code.lower() + '_') for item in rows))
                for item in rows:
                    self.assertTrue(all(item[key] for key in ('title', 'owner', 'why', 'proof', 'exception')))
                    self.assertEqual(item['checked'], '2026-12-20')
                    self.assertEqual(item['status'], 'review')
                    self.assertEqual(urlparse(item['source']).scheme, 'https')
                    self.assertIn(item['task'], ('product', 'labels', 'broker', 'origin', 'customs',
                                               'docs', 'report', 'freight', 'delivery', 'quote', 'dispatch'))

    def test_destination_rules_never_mix(self):
        for code, other in [('US', 'us_isf'), ('AE', 'ae_import'), ('LK', 'lk_manifest'), ('GB', 'gb_ens')]:
            for target, place in PLACES.items():
                ids = {r['id'] for r in self.run_check(destination=target, place=place)['rules']}
                self.assertEqual(other in ids, target == code)

    def test_delivery_change_preserves_bank_questions(self):
        rows = lambda term: {r['id']: r for r in self.run_check(incoterm=term)['rules']}
        before, after = rows('DAP'), rows('DDP')
        self.assertEqual(set(before) - set(after), {'dap'})
        self.assertEqual(set(after) - set(before), {'ddp', 'ddp_cost'})
        self.assertEqual(before['in_bank'], after['in_bank'])
        self.assertIn('bank fee', after['ddp_cost']['exception'])
        self.assertIn('seller', after['ddp']['why'])
        self.assertIn('buyer', before['dap']['why'])

    def test_no_other_products_or_routes(self):
        for key, value in (('product', 'filled'), ('fibre', 'other'), ('weave', 'other'),
                           ('use', 'child'), ('use', 'outdoor'), ('mode', 'air'),
                           ('destination', 'CN'), ('destination', 'OTHER'), ('incoterm', 'FOB')):
            self.assert_held(self.run_check(**{key: value}))
        for name in BASE:
            with self.subTest(missing=name):
                self.assert_held(self.run_check(**{name: ''}))

    def test_territorial_exclusions(self):
        for code, place in [('GB', 'Belfast warehouse'), ('GB', 'Larne, Northern Ireland'),
                            ('GB', 'BT11 9AA'), ('AE', 'Dubai free zone'),
                            ('AE', 'Abu Dhabi'), ('US', 'Dubai warehouse'), ('LK', 'London UK')]:
            self.assert_held(self.run_check(destination=code, place=place))

    def test_review_period_and_dates(self):
        self.assert_held(self.run_check(deadline='2027-04-01'))
        self.assertTrue(self.run_check(deadline='2027-01-14')['supported'])
        for value in ('2026-11-30', '2027-03-21', '2027-02-29', '20270104', '2027-01-04T12:00:00', None):
            self.assert_held(self.run_check(asof=value))
            self.assert_held(self.run_check(shipmentDate=value))
        for value in ('2026-12-01', '2026-12-31', '2027-01-01', '2027-03-20'):
            self.assertTrue(self.run_check(asof=value, shipmentDate=value)['supported'])

    def test_no_leakage_from_previous_request(self):
        previous = self.run_check()
        previous['rules'][0]['proof'] = 'local change'
        self.assertNotIn('local change', json.dumps(self.run_check()))
        self.assert_held(evaluate(None, None))
        self.assert_held(evaluate({key: [] for key in BASE}, '2026-12-01'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
