import unittest
from src.preview_statement_income import cash_entries, reconcile

class IncomeSweepTests(unittest.TestCase):
    def test_dividend(self):
        self.assertEqual(cash_entries({'type':'DIVIDEND','amount':100,'commission':0}),[('BROKER_CASH',100)])
    def test_withholding(self):
        self.assertEqual(cash_entries({'type':'WITHHOLDING','amount':10,'commission':0}),[('BROKER_CASH',-10)])
    def test_internal_transfer_preserves_total(self):
        entries=cash_entries({'type':'INTERNAL_TRANSFER','amount':50,'from_bucket':'BROKER_CASH','to_bucket':'BANK_SWEEP'})
        self.assertEqual(entries,[('BROKER_CASH',-50),('BANK_SWEEP',50)])
        self.assertEqual(sum(v for _,v in entries),0)
    def test_identical_buckets_rejected(self):
        with self.assertRaises(ValueError):
            cash_entries({'type':'INTERNAL_TRANSFER','amount':50,'from_bucket':'BANK_SWEEP','to_bucket':'BANK_SWEEP'})
    def test_sweep_not_double_counted(self):
        data={'period_start':'2026-01-01','period_end':'2026-01-31','closing_cash_minor':100,
        'closing_quantities':{},'commission_minor':0,'reported_sweep_closing_minor':100,
        'movements':[{'date':'2026-01-03','type':'INTERNAL_TRANSFER','amount':100,'from_bucket':'BROKER_CASH','to_bucket':'BANK_SWEEP'}]}
        self.assertEqual(reconcile(data,{'BROKER_CASH':100},{})[0],{'BROKER_CASH':0,'BANK_SWEEP':100})

if __name__=='__main__':
    unittest.main()
