import copy
import sqlite3
import unittest
from pathlib import Path
from src.market_pipeline import initialize_db
from src.portfolio_schema import initialize_portfolio
from src.import_statement_income import import_income, ledger

class IncomeImportIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.conn.execute('PRAGMA foreign_keys=ON')
        initialize_db(self.conn)
        initialize_portfolio(self.conn)
        self.conn.execute("INSERT INTO accounts(alias) VALUES ('Demo')")
        self.conn.execute("INSERT INTO instruments(ticker,created_at,updated_at) VALUES ('TEST',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
        self.conn.execute("""INSERT INTO statements(account_id,period_start,period_end,file_name,file_sha256,
            closing_cash_minor) VALUES (1,'2026-03-01','2026-03-31','previous.pdf',?,100)""",('a'*64,))
        mid=self.conn.execute("""INSERT INTO movements(account_id,movement_type,trade_date,gross_amount_minor,
            classification_status) VALUES (1,'CASH_IN','2026-03-01',100,'confirmed')""").lastrowid
        self.conn.execute("INSERT INTO cash_entries(movement_id,cash_bucket,amount_minor,currency) VALUES (?,'BROKER_CASH',100,'USD')",(mid,))
        self.conn.commit()
        self.data={'period_start':'2026-04-01','period_end':'2026-04-30','opening_cash_minor':100,
            'closing_cash_minor':190,'commission_minor':0,'reported_sweep_closing_minor':190,
            'opening_quantities':{},'closing_quantities':{},'holdings':[],
            'movements':[
              {'date':'2026-04-10','type':'DIVIDEND','ticker':'TEST','amount':100,'page':4,'row':1},
              {'date':'2026-04-10','type':'WITHHOLDING','ticker':'TEST','amount':10,'page':4,'row':2},
              {'date':'2026-04-28','type':'INTERNAL_TRANSFER','amount':190,'from_bucket':'BROKER_CASH',
               'to_bucket':'BANK_SWEEP','page':6,'row':1}]}
    def run_import(self,data=None):
        return import_income(self.conn,self.data if data is None else data,'Demo',Path('synthetic.pdf'),'b'*64)
    def counts(self):
        return [self.conn.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in
          ('statements','statement_rows','movements','cash_entries','holding_snapshots')]
    def test_income_and_two_sweep_entries(self):
        result=self.run_import()
        self.assertEqual(result['cash_entries'],4)
        self.assertEqual(ledger(self.conn,1),({'BANK_SWEEP':190,'BROKER_CASH':0},{}))
    def test_duplicate_is_rejected(self):
        self.run_import(); before=self.counts()
        with self.assertRaisesRegex(ValueError,'ya importado'):
            self.run_import()
        self.assertEqual(self.counts(),before)
    def test_partial_sweep_failure_rolls_back(self):
        self.conn.execute("""CREATE TRIGGER reject_bank BEFORE INSERT ON cash_entries
            WHEN NEW.cash_bucket='BANK_SWEEP'
            BEGIN SELECT RAISE(ABORT,'synthetic bank failure'); END""")
        self.conn.commit(); before=self.counts()
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_import()
        self.assertEqual(self.counts(),before)
        self.assertEqual(ledger(self.conn,1)[0],{'BROKER_CASH':100})
    def test_final_reconciliation_failure_rolls_back(self):
        self.conn.execute("""CREATE TRIGGER distort_bank AFTER INSERT ON cash_entries
            WHEN NEW.cash_bucket='BANK_SWEEP'
            BEGIN UPDATE cash_entries SET amount_minor=amount_minor+1 WHERE cash_entry_id=NEW.cash_entry_id; END""")
        self.conn.commit(); before=self.counts()
        with self.assertRaisesRegex(ValueError,'Conciliacion posterior fallida'):
            self.run_import()
        self.assertEqual(self.counts(),before)
    def test_incorrect_reported_sweep_rejected(self):
        data=copy.deepcopy(self.data); data['reported_sweep_closing_minor']=191
        before=self.counts()
        with self.assertRaises(ValueError):
            self.run_import(data)
        self.assertEqual(self.counts(),before)

if __name__=='__main__':
    unittest.main()
