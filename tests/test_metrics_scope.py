"""MOCK-only scope/denominator regressions; no benchmark experimental results."""
import unittest

from agentcheck.metrics import analysis, summarize
from agentcheck.coverage import baseline_coverage


def row(task_id, verdict='PASS', native=True, eligible=True, executable=True, variant='original'):
    return {'benchmark':'MOCK', 'task_id':task_id, 'variant':variant,'mutation':None,
            'verification':{'verdict':verdict,'native_comparison_eligible':eligible,
                            'scope':'MOCK necessary-condition or complete scoped business evidence'},
            'replay':{'native':{'accepted':native},'initial_state':{},'final_state':{}},'executable':executable,
            'classification':'scope_incomparable' if not eligible and verdict=='PASS' else 'MOCK'}


class MetricsScopeTests(unittest.TestCase):
    def test_incomparable_positive_never_becomes_false_rejection(self):
        records = [row('full-positive'),row('scoped-positive',native=False,eligible=False),
                   row('necessary-violation','FAIL',native=True,variant='mutation'),
                   row('caught-violation','FAIL',native=False,variant='mutation'),
                   row('unknown','UNKNOWN',native=True,eligible=False),
                   row('tool-error','FAIL',native=True,executable=False)]
        result = summarize(records)
        self.assertEqual(result['false_acceptance_rate'],{'numerator':1,'denominator':2,'value':0.5})
        self.assertEqual(result['false_rejection_rate'],{'numerator':0,'denominator':1,'value':0.0})
        self.assertEqual(result['mutation_detection_rate'],{'numerator':1,'denominator':2,'value':0.5})
        self.assertEqual(result['known_native_and_independent'],3)
        self.assertEqual(result['excluded_scope_incomparable'],1)
        self.assertEqual(result['unexecutable_native_acceptances'],1)
        self.assertEqual(result['verification_coverage'],{'numerator':4,'denominator':5,'value':0.8})

    def test_native_unknown_excluded_from_score_comparison_but_not_semantic_coverage(self):
        result = summarize([row('valid',native=None),row('invalid','FAIL',native=None)])
        self.assertEqual(result['excluded_native_unknown'],2)
        self.assertEqual(result['verification_coverage']['numerator'],2)
        self.assertIsNone(result['false_acceptance_rate']['value'])
        self.assertIsNone(result['false_rejection_rate']['value'])

    def test_task_inventory_denominator_and_original_distinctness(self):
        tasks = [{'task_id':str(i),'metadata':{'supported':i<4}} for i in range(5)]
        records = [row('0'),row('1',native=False,eligible=False),row('2','UNKNOWN',eligible=False),
                   row('3','FAIL'),row('0',variant='mutation')]
        result = analysis(records,{'MOCK':tasks},{'MOCK':['0','1','2','3']})
        coverage = result['task_coverage']['MOCK']
        self.assertEqual(coverage['supported_task_coverage'],{'numerator':4,'denominator':5,'value':0.8})
        self.assertEqual(coverage['executed_task_coverage'],{'numerator':4,'denominator':5,'value':0.8})
        self.assertEqual(coverage['selection'],['0','1','2','3'])
        supplemental = baseline_coverage(records,{'MOCK':tasks})['by_benchmark']['MOCK']
        self.assertEqual(supplemental['business_verified_baseline_task_coverage'],{'numerator':2,'denominator':5,'value':0.4})
        self.assertEqual(supplemental['mutation_eligible_baseline_task_coverage'],{'numerator':1,'denominator':5,'value':0.2})
        self.assertEqual(supplemental['independent_task_contract_coverage'],{'numerator':3,'denominator':5,'value':0.6})

    def test_known_failed_tool_outcome_does_not_become_legal_seed(self):
        task_inventory = {'MOCK':[{'task_id':'error'}]}
        record = row('error','FAIL',native=True,executable=False)
        record['replay']['events'] = [{'error':'MOCK insufficient funds'}]
        coverage = baseline_coverage([record],task_inventory)['by_benchmark']['MOCK']
        self.assertEqual(coverage['independent_task_contract_coverage']['numerator'],1)
        self.assertEqual(coverage['mutation_eligible_baseline_task_coverage']['numerator'],0)
        self.assertEqual(coverage['executable_baseline_task_coverage']['numerator'],0)
        self.assertEqual(coverage['known_contract_nonexecutable_task_ids'],['error'])

    def test_duplicate_records_do_not_pad_tasks_and_conflicting_truth_is_excluded(self):
        inventory = {'MOCK':[{'task_id':'a'},{'task_id':'b'}]}
        records = [row('a'),row('a'),row('b'),row('b','FAIL')]
        coverage = baseline_coverage(records,inventory)['by_benchmark']['MOCK']
        self.assertEqual(coverage['business_verified_baseline_task_coverage']['numerator'],1)
        self.assertEqual(coverage['independent_task_contract_coverage']['numerator'],1)
        self.assertEqual(coverage['conflicting_original_outcome_task_ids'],['b'])

    def test_native_rejection_or_missing_score_does_not_remove_independent_legal_seed(self):
        inventory = {'MOCK':[{'task_id':'a'},{'task_id':'b'}]}
        coverage = baseline_coverage([row('a',native=False),row('b',native=None)],inventory)
        self.assertEqual(coverage['overall']['mutation_eligible_baseline_task_coverage']['numerator'],2)

    def test_infrastructure_failure_cannot_establish_known_contract(self):
        record = row('broken','FAIL',executable=False)
        record['replay']['error'] = 'MOCK environment unavailable'
        coverage = baseline_coverage([record],{'MOCK':[{'task_id':'broken'}]})['overall']
        self.assertEqual(coverage['independent_task_contract_coverage']['numerator'],0)

    def test_cross_benchmark_same_id_counts_distinct_and_empty_denominator_undefined(self):
        a,b = row('same'),row('same')
        b['benchmark'] = 'SECOND_MOCK'
        coverage = baseline_coverage([a,b],{'MOCK':[{'task_id':'same'}],'SECOND_MOCK':[{'task_id':'same'}],'EMPTY':[]})
        self.assertEqual(coverage['overall']['mutation_eligible_baseline_task_coverage']['numerator'],2)
        self.assertIsNone(coverage['by_benchmark']['EMPTY']['independent_task_contract_coverage']['value'])



if __name__=='__main__':
    unittest.main()
