import contextlib
import copy
import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.market_pipeline import initialize_db
from src.portfolio_schema import initialize_portfolio
from src.import_statement_monthly import calculate, check_previous, save


class MonthlyImportIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.conn = sqlite3.connect(Path(self.temp.name) / 'monthly_test.db')
        self.addCleanup(self.conn.close)
        self.conn.execute('PRAGMA foreign_keys=ON')
        initialize_db(self.conn)
        initialize_portfolio(self.conn)
        self.conn.execute("INSERT INTO accounts(alias) VALUES ('Demo')")
        self.conn.execute("INSERT INTO instruments(ticker,created_at,updated_at) VALUES ('TEST',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
        self.conn.execute("""INSERT INTO statements(account_id,period_start,period_end,file_name,
          file_sha256,opening_cash_minor,closing_cash_minor) VALUES
          (1,'2026-02-01','2026-02-28','synthetic_previous.pdf',?,0,1000)""", ('a'*64,))
        mid = self.conn.execute("""INSERT INTO movements(account_id,movement_type,ticker,trade_date,
          quantity_nanos,unit_price_decimal,gross_amount_minor,commission_minor,classification_status)
          VALUES (1,'BUY','TEST','2026-02-10',2000000000,'10.00',2000,0,'confirmed')""").lastrowid
        self.conn.execute("INSERT INTO cash_entries(movement_id,cash_bucket,amount_minor,currency) VALUES (?,'BROKER_CASH',-2000,'USD')", (mid,))
        mid = self.conn.execute("""INSERT INTO movements(account_id,movement_type,trade_date,
          gross_amount_minor,classification_status) VALUES (1,'CASH_IN','2026-02-10',3000,'confirmed')""").lastrowid
        self.conn.execute("INSERT INTO cash_entries(movement_id,cash_bucket,amount_minor,currency) VALUES (?,'BROKER_CASH',3000,'USD')", (mid,))
        self.conn.execute("""INSERT INTO holding_snapshots(statement_id,ticker,quantity_nanos,
          market_value_minor) VALUES (1,'TEST',2000000000,2000)""")
        self.conn.commit()
        self.data = {
            'period_start':'2026-03-01', 'period_end':'2026-03-31',
            'opening_cash_minor':1000, 'closing_cash_minor':1495,
            'opening_quantities':{'TEST':2000000000},
            'closing_quantities':{'TEST':1500000000}, 'commission_minor':5,
            'reported_realized_pl_minor':0,
            'holdings':[{'ticker':'TEST','quantity_nanos':1500000000,
                'market_price':'10.00','market_value_minor':1500,
                'average_cost':'10.00','cost_basis_minor':1500,'unrealized_pl_minor':0}],
            'movements':[{'date':'2026-03-10','type':'SELL','ticker':'TEST',
                'qty':500000000,'price':'10.00','amount':500,'commission':5,'page':6,'row':1}],
        }

    def counts(self):
        tables = ('statements','statement_rows','movements','cash_entries','holding_snapshots','instruments')
        return {t:self.conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in tables}

    def persist(self):
        with self.conn:
            self.conn.execute('BEGIN IMMEDIATE')
            aid = check_previous(self.conn, self.data, 'Demo')
            save(self.conn, self.data, aid, Path('synthetic_march.pdf'), 'b'*64)

    def test_previous_month_and_calculation(self):
        self.assertEqual(check_previous(self.conn,self.data,'Demo'), 1)
        self.assertEqual(calculate(self.data,1000,{'TEST':2000000000}),
                         (1495,{'TEST':1500000000},5))

    def test_sale_import_preserves_previous_month(self):
        old = self.conn.execute('SELECT * FROM holding_snapshots WHERE statement_id=1').fetchall()
        self.persist()
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM statements').fetchone()[0],2)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM movements').fetchone()[0],3)
        self.assertEqual(self.conn.execute('SELECT quantity_nanos FROM portfolio_quantities').fetchone()[0],1500000000)
        self.assertEqual(self.conn.execute('SELECT SUM(amount_minor) FROM cash_entries').fetchone()[0],1495)
        self.assertEqual(self.conn.execute('SELECT * FROM holding_snapshots WHERE statement_id=1').fetchall(),old)
        self.assertEqual(self.conn.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_second_import_rejected_without_changes(self):
        self.persist()
        before = self.counts()
        with self.assertRaises(ValueError):
            self.persist()
        self.assertEqual(self.counts(),before)

    def test_incorrect_opening_balance_rejected(self):
        self.data['opening_cash_minor'] += 1
        before = self.counts()
        with self.assertRaises(ValueError):
            self.persist()
        self.assertEqual(self.counts(),before)

    def test_write_failure_rolls_back_whole_month(self):
        self.conn.execute("""CREATE TRIGGER fail_monthly_cash BEFORE INSERT ON cash_entries
          BEGIN SELECT RAISE(ABORT,'synthetic failure'); END""")
        self.conn.commit()
        before = self.counts()
        with self.assertRaisesRegex(sqlite3.IntegrityError,'synthetic failure'):
            self.persist()
        self.assertEqual(self.counts(),before)

    def test_final_reconciliation_failure_rolls_back(self):
        self.conn.execute("""CREATE TRIGGER distort_monthly_cash AFTER INSERT ON cash_entries
          BEGIN UPDATE cash_entries SET amount_minor=amount_minor+1
          WHERE cash_entry_id=NEW.cash_entry_id; END""")
        self.conn.commit()
        before = self.counts()
        with self.assertRaisesRegex(ValueError,'Conciliacion posterior fallida'):
            self.persist()
        self.assertEqual(self.counts(),before)


if __name__ == '__main__':
    unittest.main()
