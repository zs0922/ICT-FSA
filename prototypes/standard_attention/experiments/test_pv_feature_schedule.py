import unittest
from pv_feature_schedule import group_schedule, model, source_contract

class ScheduleTests(unittest.TestCase):
    def test_source_anchors(self):
        self.assertEqual(len(source_contract()), 64)

    def test_dependencies_and_single_issue(self):
        for n in (1, 2, 4, 8):
            g=group_schedule(n)
            self.assertEqual(len({t for t,_,_ in g['events']}), 17*n)
            for f in range(n):
                ev=[(t,op) for t,ff,op in g['events'] if ff==f]
                self.assertEqual([op for _,op in ev],list(range(17)))
                self.assertTrue(all(b[0]-a[0]>=5 for a,b in zip(ev,ev[1:])))
            self.assertEqual(g['cycles'],17*n+g['feedback_issue_gap']+g['drain_cycles'])

    def test_legacy_exact_no_stall_control_count(self):
        for d in (16,64,128):
            r=model(d,1)
            self.assertEqual(r['candidate_cycles'],17+88*d)
            self.assertEqual(r['compute_cycles'],85*d)
            # MET1 calls capture/commit progress, not feedback; these differ deliberately.
            self.assertEqual(r['feedback_issue_gap'],64*d)
            self.assertEqual(r['legacy_MET1_feedback_class_cycles'],34*d)

    def test_capacity_and_conservation(self):
        for d in (16,64,128):
            last=10**9
            for n in (1,2,4,8):
                r=model(d,n)
                self.assertLessEqual(r['candidate_cycles'],last)
                last=r['candidate_cycles']
                self.assertEqual(r['vector_fma_issues'],17*d)
                self.assertEqual(r['extra_context_payload_bytes'],(n-1)*128)
                self.assertEqual(r['candidate_cycles'],17+r['v_handshake_cycles']+
                                 r['compute_cycles']+r['output_prefetch_emit_cycles'])

    def test_reject_unsupported(self):
        with self.assertRaises(ValueError):model(32,4)
        with self.assertRaises(ValueError):model(64,3)

if __name__=='__main__':unittest.main()
