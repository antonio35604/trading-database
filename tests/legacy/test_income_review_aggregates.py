import copy
import unittest
from pathlib import Path

import test_income_import_integration as fixtures
from src.import_statement_income import import_income


class IncomeReviewAggregateTests(unittest.TestCase):
    def setUp(self):
        fixtures.IncomeImportIntegrationTests.setUp(self)

    def counts(self):
        tables = (
            'accounts', 'instruments', 'statements', 'statement_rows',
            'movements', 'cash_entries', 'holding_snapshots',
        )
        return {
            table: self.conn.execute(
                f'SELECT COUNT(*) FROM {table}'
            ).fetchone()[0]
            for table in tables
        }

    def run_import(self, data):
        return import_income(
            self.conn, data, 'Demo', Path('synthetic_review.pdf'), 'c' * 64
        )

    def test_review_required_blocks_without_writes(self):
        data = copy.deepcopy(self.data)
        data['review_required'] = True
        data['review_notes'] = ['Synthetic observation requiring review']
        before = self.counts()

        with self.assertRaisesRegex(ValueError, 'requiere revisi'):
            self.run_import(data)

        self.assertEqual(self.counts(), before)
        self.assertFalse(self.conn.in_transaction)

    def test_reported_aggregates_preserved_separately_from_detail(self):
        data = copy.deepcopy(self.data)
        data['review_required'] = False
        data['reported_long_value_minor'] = 2
        data['reported_total_value_minor'] = data['closing_cash_minor'] + 2
        detail = sum(h['market_value_minor'] for h in data['holdings'])
        self.assertEqual(detail, 0)

        result = self.run_import(data)
        row = self.conn.execute(
            '''
            SELECT reported_long_value_minor, reported_total_value_minor
              FROM statements
             WHERE statement_id = ?
            ''',
            (result['statement_id'],),
        ).fetchone()

        self.assertEqual(row, (2, 192))
        self.assertEqual(row[0] - detail, 2)
        stored_detail = self.conn.execute(
            '''
            SELECT COALESCE(SUM(market_value_minor), 0)
              FROM holding_snapshots
             WHERE statement_id = ?
            ''',
            (result['statement_id'],),
        ).fetchone()[0]
        self.assertEqual(stored_detail, 0)
        self.assertEqual(result['movements'], len(data['movements']))

    def test_missing_aggregates_fall_back_to_detail(self):
        data = copy.deepcopy(self.data)
        data.pop('reported_long_value_minor', None)
        data.pop('reported_total_value_minor', None)
        result = self.run_import(data)

        row = self.conn.execute(
            '''
            SELECT reported_long_value_minor, reported_total_value_minor
              FROM statements
             WHERE statement_id = ?
            ''',
            (result['statement_id'],),
        ).fetchone()
        self.assertEqual(row, (0, 190))

    def test_inconsistent_reported_total_rolls_back(self):
        data = copy.deepcopy(self.data)
        data['reported_long_value_minor'] = 2
        data['reported_total_value_minor'] = 193
        before = self.counts()

        with self.assertRaisesRegex(ValueError, 'total reportado no coincide'):
            self.run_import(data)

        self.assertEqual(self.counts(), before)
        self.assertFalse(self.conn.in_transaction)

    def test_non_integer_reported_aggregate_rejected(self):
        data = copy.deepcopy(self.data)
        data['reported_long_value_minor'] = '2'
        data['reported_total_value_minor'] = 192
        before = self.counts()

        with self.assertRaisesRegex(ValueError, 'enteros en centavos'):
            self.run_import(data)

        self.assertEqual(self.counts(), before)
        self.assertFalse(self.conn.in_transaction)

    def test_documented_rounding_variance_is_accepted(self):
        data = copy.deepcopy(self.data)
        data['review_required'] = False
        data['reported_long_value_minor'] = 2
        data['reported_total_value_minor'] = 192
        data['reported_detail_variance_minor'] = 2
        data['reported_detail_variance_reason'] = 'rounding'

        result = self.run_import(data)

        row = self.conn.execute(
            '''
            SELECT reported_long_value_minor,
                   reported_total_value_minor,
                   reported_detail_variance_minor,
                   reported_detail_variance_reason
              FROM statements
             WHERE statement_id = ?
            ''',
            (result['statement_id'],),
        ).fetchone()

        self.assertEqual(row, (2, 192, 2, 'rounding'))

    def test_nonzero_variance_requires_reason(self):
        data = copy.deepcopy(self.data)
        data['review_required'] = False
        data['reported_long_value_minor'] = 2
        data['reported_total_value_minor'] = 192
        data['reported_detail_variance_minor'] = 2
        before = self.counts()

        with self.assertRaisesRegex(ValueError, 'motivo v'):
            self.run_import(data)

        self.assertEqual(self.counts(), before)
        self.assertFalse(self.conn.in_transaction)


if __name__ == '__main__':
    unittest.main()
