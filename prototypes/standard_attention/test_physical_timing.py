import unittest
from check_physical_timing import inspect

class Tests(unittest.TestCase):
    def report(self,row):return 'WNS(ns) TNS(ns) setup total WHS(ns) THS(ns) hold total WPWS(ns) TPWS(ns) pulse total\n----------------\n'+row+'\n'
    def test_pass(self):
        result=inspect(self.report('0.1 0 0 100 0.01 0 0 100 0.2 0 0 200'))
        self.assertTrue(result['timing_summary_pass']);self.assertFalse(result['full_physical_acceptance'])
    def test_independent_failures(self):
        for i in (0,4,8):
            words='0.1 0 0 100 0.01 0 0 100 0.2 0 0 200'.split()
            words[i]='-0.001'
            self.assertFalse(inspect(self.report(' '.join(words)))['timing_summary_pass'])
        self.assertFalse(inspect(self.report('0.1 0 0 100 0.01 0 0 100 0.2 -1 1 200'))['timing_summary_pass'])
    def test_missing_malformed(self):
        for row in ('','0 0 0','nan 0 0 100 0.01 0 0 100 0.2 0 0 200','0.1 0 101 100 0.01 0 0 100 0.2 0 0 200'):
            with self.assertRaises(ValueError):inspect(self.report(row))
    def test_empty_endpoints(self):
        self.assertFalse(inspect(self.report('0.1 0 0 0 0.01 0 0 100 0.2 0 0 200'))['timing_summary_pass'])
if __name__=='__main__':unittest.main()
