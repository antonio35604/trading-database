import unittest
from src.preview_statement_income import cash_entries

class InterestBucketTests(unittest.TestCase):
    def test_interest_to_sweep(self):
        self.assertEqual(cash_entries({'type':'INTEREST','amount':25,'commission':0,'cash_bucket':'BANK_SWEEP'}),[('BANK_SWEEP',25)])
    def test_interest_default_to_broker(self):
        self.assertEqual(cash_entries({'type':'INTEREST','amount':25,'commission':0}),[('BROKER_CASH',25)])
    def test_invalid_interest_bucket(self):
        with self.assertRaises(ValueError):
            cash_entries({'type':'INTEREST','amount':25,'commission':0,'cash_bucket':'UNKNOWN'})

if __name__=='__main__':
    unittest.main()
