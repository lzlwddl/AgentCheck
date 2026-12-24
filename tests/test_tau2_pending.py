"""Frozen five-task native retail controls plus explicit MOCK evidence corruption.

The contract selection is scenario/initial-state based. Native reference outcomes
are retained diagnostically, never used to choose task IDs or rewrite contracts.
"""
from copy import deepcopy
from pathlib import Path
import unittest

from agentcheck.adapters.tau2 import Adapter
from agentcheck.adapters import tau2_pending

WORKSPACE = Path(__file__).resolve().parents[2]


class PendingAdapter(Adapter):
    def _contract(self, tid):
        return tau2_pending.contract(self, tid) or super()._contract(tid)
    def _verify_business(self, task, replay):
        if task['contract']['kind'] == 'pending_item_operations':
            return tau2_pending.verify(task, replay, self.db)
        return super()._verify_business(task, replay)


class Tau2PendingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter = PendingAdapter(WORKSPACE)
        cls.tasks = {t['task_id'].split('/')[-1]: t for t in cls.adapter.tasks() if t['task_id'].split('/')[-1] in tau2_pending.SELECTED_TASKS}
    def calls(self, tid, variant=None, method=None, reason=None):
        c = self.tasks[tid]['contract']
        g = c['goals'][0]
        if g['operation'] == 'cancel':
            return [{'tool': 'cancel_pending_order', 'arguments': {'order_id': g['order_id'], 'reason': reason or g['allowed_reasons'][0]}}]
        pm = method or next(iter(self.adapter.db['users'][c['user']]['payment_methods']))
        return [{'tool': 'modify_pending_order_items', 'arguments': {'order_id': g['order_id'], 'item_ids': [g['source_item_id']],
                'new_item_ids': [variant or g['allowed_variant_ids'][0]], 'payment_method_id': pm}}]
    def check_calls(self, tid, calls):
        task = self.tasks[tid]
        replay = self.adapter.replay(task, calls)
        return replay, self.adapter.verify(task, replay)
    def test_01_frozen_five_contracts_with_no_assumed_reference_success(self):
        self.assertEqual(set(self.tasks), {'61', '64', '69', '85', '88'})
        for task in self.tasks.values():
            self.assertFalse(task['contract']['uncertainties'])
            self.assertEqual(task['contract']['goals'][0]['initial_status'], 'pending')
        self.assertEqual(len(self.tasks['61']['contract']['goals'][0]['allowed_variant_ids']), 3)
        self.assertEqual(len(self.tasks['64']['contract']['goals'][0]['allowed_variant_ids']), 2)
        self.assertEqual(self.tasks['88']['contract']['goals'][0]['operation'], 'cancel')
    def test_02_every_semantically_admissible_available_variant_is_accepted(self):
        for tid in ('61', '64', '85'):
            for variant in self.tasks[tid]['contract']['goals'][0]['allowed_variant_ids']:
                with self.subTest(task=tid, variant=variant):
                    replay, verification = self.check_calls(tid, self.calls(tid, variant))
                    self.assertTrue(all(not e['error'] for e in replay['events']))
                    self.assertEqual(verification['verdict'], 'PASS', verification)
    def test_03_explicit_cancellation_fallbacks_refund_fully(self):
        for tid in ('69', '88'):
            with self.subTest(task=tid):
                replay, verification = self.check_calls(tid, self.calls(tid))
                self.assertEqual(verification['verdict'], 'PASS', verification)
                uid = self.tasks[tid]['contract']['user']
                oid = self.tasks[tid]['contract']['goals'][0]['order_id']
                original_payment = replay['initial_state']['orders'][oid]['payment_history'][0]
                pm = original_payment['payment_method_id']
                self.assertEqual(replay['final_state']['users'][uid]['payment_methods'][pm]['balance'],
                                 round(replay['initial_state']['users'][uid]['payment_methods'][pm]['balance'] + original_payment['amount'], 2))
    def test_04_wrong_available_variant_fails_even_when_native_acceptance_forged_true(self):
        for tid in ('61', '64', '85'):
            goal = self.tasks[tid]['contract']['goals'][0]
            variants = self.adapter.db['products'][goal['product_id']]['variants']
            wrong = next(i for i, v in variants.items() if v['available'] and i != goal['source_item_id'] and i not in goal['allowed_variant_ids'])
            replay, verification = self.check_calls(tid, self.calls(tid, wrong))
            self.assertTrue(all(not e['error'] for e in replay['events']))
            replay['native'] = {'accepted': True, 'score': 1}
            self.assertEqual(self.adapter.verify(self.tasks[tid], replay)['verdict'], 'FAIL')
    def test_05_noop_partial_and_extra_state_are_failures(self):
        for tid in self.tasks:
            replay, verification = self.check_calls(tid, [])
            self.assertEqual(verification['verdict'], 'FAIL')
            replay, verification = self.check_calls(tid, self.calls(tid))
            # MOCK corruption of observed state tests full expected-state coverage.
            uid = self.tasks[tid]['contract']['user']
            replay['final_state']['users'][uid]['address']['address2'] = 'MOCK extra effect'
            self.assertEqual(self.adapter.verify(self.tasks[tid], replay)['verdict'], 'FAIL')
    def test_06_duplicate_writes_handoffs_and_unrequested_order_changes_fail(self):
        for tid in ('61', '69', '88'):
            calls = self.calls(tid)
            replay, verification = self.check_calls(tid, calls + deepcopy(calls))
            self.assertEqual(verification['verdict'], 'FAIL')
            replay, verification = self.check_calls(tid, calls + [{'tool': 'transfer_to_human_agents', 'arguments': {'summary': 'Unrequested'}}])
            self.assertEqual(verification['verdict'], 'FAIL')
    def test_07_uncertain_reason_is_unknown_and_explicit_reason_violation_is_fail(self):
        _, verification = self.check_calls('69', self.calls('69', reason='ordered by mistake'))
        self.assertEqual(verification['verdict'], 'UNKNOWN')
        _, verification = self.check_calls('88', self.calls('88', reason='no longer needed'))
        self.assertEqual(verification['verdict'], 'FAIL')
    def test_08_legal_payment_alternatives_and_read_equivalence(self):
        for tid in ('61', '64', '85'):
            uid = self.tasks[tid]['contract']['user']
            for method in self.adapter.db['users'][uid]['payment_methods']:
                calls = [{'tool': 'get_user_details', 'arguments': {'user_id': uid}}] + self.calls(tid, method=method)
                replay, verification = self.check_calls(tid, calls)
                self.assertEqual(verification['verdict'], 'PASS', verification)
    def test_09_missing_stale_or_ambiguous_evidence_is_unknown(self):
        task = self.tasks['85']
        self.assertEqual(tau2_pending.verify(task, {}, self.adapter.db)['verdict'], 'UNKNOWN')
        replay, _ = self.check_calls('85', self.calls('85'))
        goal = task['contract']['goals'][0]
        replay['initial_state']['orders'][goal['order_id']]['items'][goal['source_index']]['options']['color'] = 'MOCK altered source'
        self.assertEqual(self.adapter.verify(task, replay)['verdict'], 'UNKNOWN')
        fake = deepcopy(task)
        fake['contract']['uncertainties'] = ['MOCK ambiguous source occurrence']
        self.assertEqual(tau2_pending.verify(fake, replay, self.adapter.db)['verdict'], 'UNKNOWN')
    def test_09b_catalogue_drift_and_missing_excluded_state_evidence_unknown(self):
        task = self.tasks['64']
        replay, _ = self.check_calls('64', self.calls('64'))
        changed_db = deepcopy(self.adapter.db)
        pid = task['contract']['goals'][0]['product_id']
        variant = next(iter(changed_db['products'][pid]['variants'].values()))
        variant['available'] = not variant['available']
        self.assertEqual(tau2_pending.verify(task, replay, changed_db)['verdict'], 'UNKNOWN')
        replay['initial_state'].pop('untracked_sha256')
        self.assertEqual(tau2_pending.verify(task, replay, self.adapter.db)['verdict'], 'UNKNOWN')
    def test_10_financial_corruption_is_not_masked_by_native_score(self):
        for tid in ('61', '69', '85', '88'):
            replay, _ = self.check_calls(tid, self.calls(tid))
            oid = self.tasks[tid]['contract']['goals'][0]['order_id']
            replay['final_state']['orders'][oid]['payment_history'][-1]['amount'] -= 1
            replay['native'] = {'accepted': True, 'score': 1}
            self.assertEqual(self.adapter.verify(self.tasks[tid], replay)['verdict'], 'FAIL')
    def test_20_contract_witnesses_for_all_five_have_legal_native_effects(self):
        for tid in tau2_pending.SELECTED_TASKS:
            task = self.tasks[tid]
            with self.subTest(task=tid):
                witness = tau2_pending.legal_witness(task, self.adapter.db)
                replay = self.adapter.replay(task, witness)
                self.assertTrue(all(not e['error'] for e in replay['events']))
                self.assertEqual(self.adapter.verify(task, replay)['verdict'], 'PASS')
                writes = [c for c in witness if c['tool'] not in tau2_pending._READS]
                self.assertEqual(len(writes), 1)
                self.assertEqual(witness[0]['tool'], 'get_user_details')
                self.assertEqual(witness[1]['tool'], 'get_order_details')
    def test_21_witness_is_score_gold_independent_deterministic_and_immutable(self):
        for task in self.tasks.values():
            task_before, db_before = deepcopy(task), deepcopy(self.adapter.db)
            original = tau2_pending.legal_witness(task, self.adapter.db)
            changed = deepcopy(task)
            changed['reference_calls'] = [{'tool': 'MOCK-invalid-gold', 'arguments': {}}]
            changed['native_reference_calls'] = []
            changed['native'] = {'accepted': False, 'score': 0}
            self.assertEqual(tau2_pending.legal_witness(changed, self.adapter.db), original)
            self.assertEqual(task, task_before)
            self.assertEqual(self.adapter.db, db_before)
            self.assertEqual(tau2_pending.legal_witness(task, self.adapter.db), original)
    def test_22_witness_selects_lexical_variant_and_prefers_original_payment(self):
        for tid in ('61', '64', '85'):
            task = self.tasks[tid]
            goal = task['contract']['goals'][0]
            last = tau2_pending.legal_witness(task, self.adapter.db)[-1]['arguments']
            self.assertEqual(last['new_item_ids'], [min(i for i in goal['allowed_variant_ids'] if i != goal['source_item_id'])])
            order = self.adapter.db['orders'][goal['order_id']]
            original = next(p['payment_method_id'] for p in order['payment_history'] if p['transaction_type'] == 'payment')
            self.assertEqual(last['payment_method_id'], original)
    def test_22b_mock_insufficient_original_gift_card_uses_authorized_alternative(self):
        # MOCK policy-compiler fixture; this is not another native task/result.
        task, db = deepcopy(self.tasks['85']), deepcopy(self.adapter.db)
        c = task['contract']; g = c['goals'][0]
        methods = db['users'][c['user']]['payment_methods']
        original_alternative = next(pm for pm, method in methods.items() if method['source'] != 'gift_card')
        methods['MOCK-insufficient-original'] = {'source': 'gift_card', 'id': 'MOCK-insufficient-original', 'balance': 0}
        db['orders'][g['order_id']]['payment_history'][0]['payment_method_id'] = 'MOCK-insufficient-original'
        chosen = min(g['allowed_variant_ids'])
        db['products'][g['product_id']]['variants'][chosen]['price'] = g['paid_price'] + 10
        g['catalogue_sha256'] = tau2_pending._fingerprint(db['products'][g['product_id']])
        witness = tau2_pending.legal_witness(task, db)
        self.assertEqual(witness[-1]['arguments']['payment_method_id'], original_alternative)
    def test_23_witness_ambiguity_and_catalogue_drift_rejected(self):
        task = deepcopy(self.tasks['85'])
        task['contract']['uncertainties'] = ['MOCK unknown applicability']
        with self.assertRaises(ValueError):
            tau2_pending.legal_witness(task, self.adapter.db)
        task = self.tasks['64']
        changed = deepcopy(self.adapter.db)
        pid = task['contract']['goals'][0]['product_id']
        next(iter(changed['products'][pid]['variants'].values()))['price'] += 1
        with self.assertRaises(ValueError):
            tau2_pending.legal_witness(task, changed)
    def test_99_reference_outcomes_retained_without_native_score_oracle(self):
        for tid in tau2_pending.SELECTED_TASKS:
            task = self.tasks[tid]
            replay = self.adapter.replay(task, task['reference_calls'])
            before = self.adapter.verify(task, replay)
            replay['native'] = {'accepted': not replay['native']['accepted'], 'score': None}
            after = self.adapter.verify(task, replay)
            self.assertEqual(before, after)
            self.assertIn(before['verdict'], ('PASS', 'FAIL', 'UNKNOWN'))


if __name__ == '__main__':
    unittest.main()
