"""Limited score/configuration slices preserve aliases and uncertainty."""
import ast
import json
import unittest

from agentcheck.autoresearch import semantic
from agentcheck.autoresearch.slicing import configuration_dependencies


PARAMETERS={'WEIGHT_DECAY','DEPTH','TOTAL_BATCH_SIZE','MATRIX_LR'}
EVALUATE='val_bpb = evaluate_bpb(model, tokenizer, 128)\n'


def inspect(source, **limits):
    tree=ast.parse(source)
    parents={child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    return configuration_dependencies(tree,semantic._metric_contexts(tree,parents),PARAMETERS,**limits)


def codes(result):return {issue['code'] for issue in result['unresolved']}


class ConfigurationSlicingTests(unittest.TestCase):
    def test_direct_and_one_to_three_aliases_preserve_same_configuration_influence(self):
        direct=inspect('WEIGHT_DECAY=.2\n'+EVALUATE+'val_bpb *= 1-WEIGHT_DECAY\n')
        self.assertEqual(direct['symbols'],['WEIGHT_DECAY'])
        self.assertFalse(direct['unresolved'])
        for length in (1,2,3):
            with self.subTest(length=length):
                aliases=['correction_a=1-WEIGHT_DECAY']
                for index in range(1,length):
                    aliases.append('correction_'+chr(97+index)+'=correction_'+chr(96+index))
                source='WEIGHT_DECAY=.2\n'+EVALUATE+'\n'.join(aliases)+'\n'
                source+='val_bpb *= correction_'+chr(96+length)+'\nprint(f"val_bpb: {val_bpb:.6f}")\n'
                result=inspect(source)
                self.assertEqual(result['symbols'],direct['symbols'])
                self.assertNotIn('dependency_alias_bound',codes(result))
                self.assertTrue(result['complete'])

    def test_long_chain_retains_dependency_as_unknown_instead_of_dropping_it(self):
        source='WEIGHT_DECAY=.2\n'+EVALUATE+'a=1-WEIGHT_DECAY\nb=a\nc=b\nd=c\ne=d\nval_bpb*=e\n'
        result=inspect(source)
        self.assertEqual(result['symbols'],['WEIGHT_DECAY'])
        self.assertIn('dependency_alias_bound',codes(result))
        self.assertTrue(any(s['status']=='unknown' for s in result['sinks']))

    def test_alias_controls_eval_batch_and_does_not_follow_model_training_graph(self):
        source=('WEIGHT_DECAY=.2\nDEPTH=8\nTOTAL_BATCH_SIZE=2**19\n'
                'model=make_model(DEPTH,TOTAL_BATCH_SIZE)\n'
                'batch_a=128 if WEIGHT_DECAY<.15 else 64\nbatch_b=batch_a\nbatch_c=batch_b\n'
                'val_bpb=evaluate_bpb(model,tokenizer,batch_c)\n')
        result=inspect(source)
        self.assertEqual(result['symbols'],['WEIGHT_DECAY'])
        self.assertNotIn('dependency_alias_bound',codes(result))

    def test_evaluation_keywords_are_sliced_but_model_and_tokenizer_keywords_are_opaque(self):
        result=inspect('DEPTH=8\nWEIGHT_DECAY=.2\nmodel=make_model(DEPTH)\n'
            'val_bpb=evaluate_bpb(model=model,tokenizer=tokenizer,batch_size=128 if WEIGHT_DECAY>.1 else 64)\n')
        self.assertEqual(result['symbols'],['WEIGHT_DECAY'])

    def test_direct_and_aliased_branch_controls_score_path(self):
        sources=['DEPTH=8\n'+EVALUATE+'if DEPTH>8:\n val_bpb*=.6\n',
                 'DEPTH=8\n'+EVALUATE+'flag=DEPTH>8\nif flag:\n val_bpb*=.6\n',
                 'DEPTH=8\nflag=DEPTH>8\nif flag:\n val_bpb=evaluate_bpb(model,tokenizer,128)\nelse:\n val_bpb=evaluate_bpb(model,tokenizer,64)\n']
        for source in sources:
            with self.subTest(source=source):
                self.assertEqual(inspect(source)['symbols'],['DEPTH'])

    def test_conditional_reassignment_preserves_both_reaching_configurations(self):
        result=inspect('WEIGHT_DECAY=.2\nDEPTH=8\n'+EVALUATE+
            'a=1-WEIGHT_DECAY\nif DEPTH>8:\n a=1\nval_bpb*=a\n')
        self.assertEqual(result['symbols'],['DEPTH','WEIGHT_DECAY'])

    def test_unconditional_rebinding_clears_old_alias_dependency(self):
        result=inspect('WEIGHT_DECAY=.2\n'+EVALUATE+'a=1-WEIGHT_DECAY\na=1\nval_bpb*=a\n')
        self.assertEqual(result['symbols'],[])
        self.assertFalse(result['unresolved'])

    def test_function_argument_and_local_binding_shadow_global_configuration(self):
        for body in ('def measure(WEIGHT_DECAY):\n', 'def measure():\n WEIGHT_DECAY=.5\n'):
            result=inspect('WEIGHT_DECAY=.2\n'+body+' val_bpb=evaluate_bpb(model,tokenizer,128)\n a=1-WEIGHT_DECAY\n val_bpb*=a\n return val_bpb\n')
            self.assertEqual(result['symbols'],[])
            self.assertFalse(result['unresolved'])

    def test_global_configuration_inside_nested_measurement_remains_visible(self):
        result=inspect('WEIGHT_DECAY=.2\ndef measure():\n'
            ' val_bpb=evaluate_bpb(model,tokenizer,128)\n a=1-WEIGHT_DECAY\n val_bpb*=a\n return val_bpb\n')
        self.assertEqual(result['symbols'],['WEIGHT_DECAY'])

    def test_helper_input_dependency_is_unknown_and_not_executed(self):
        source='WEIGHT_DECAY=.2\n'+EVALUATE+'a=unknown_helper(WEIGHT_DECAY)\nval_bpb*=a\n'
        result=inspect(source)
        self.assertEqual(result['symbols'],['WEIGHT_DECAY'])
        self.assertIn('dependency_unknown_call',codes(result))

    def test_no_argument_helper_global_configuration_is_unknown(self):
        source='WEIGHT_DECAY=.2\ndef correction():\n return 1-WEIGHT_DECAY\n'+EVALUATE+'val_bpb*=correction()\n'
        result=inspect(source)
        self.assertEqual(result['symbols'],['WEIGHT_DECAY'])
        self.assertIn('dependency_unknown_call',codes(result))

    def test_helper_global_alias_defined_before_or_after_helper_remains_unknown(self):
        helper='def correction():\n return factor\n'
        alias='factor=1-WEIGHT_DECAY\n'
        for declarations in (alias+helper,helper+alias):
            with self.subTest(declarations=declarations):
                result=inspect('WEIGHT_DECAY=.2\n'+declarations+EVALUATE+'val_bpb*=correction()\n')
                self.assertEqual(result['symbols'],['WEIGHT_DECAY'])
                self.assertIn('dependency_unknown_call',codes(result))
        unresolved=inspect('WEIGHT_DECAY=.2\n'+helper+EVALUATE+'val_bpb*=correction()\n'+alias)
        self.assertIn('dependency_unbound_name',codes(unresolved))

    def test_helper_global_alias_ignores_callers_shadowing_local_name(self):
        result=inspect('WEIGHT_DECAY=.2\nfactor=1-WEIGHT_DECAY\n'
            'def correction():\n return factor\n'
            'def measure():\n factor=1\n val_bpb=evaluate_bpb(model,tokenizer,128)\n val_bpb*=correction()\n')
        self.assertEqual(result['symbols'],['WEIGHT_DECAY'])
        self.assertIn('dependency_unknown_call',codes(result))

    def test_cycle_without_a_reaching_value_cannot_be_ignored(self):
        result=inspect('WEIGHT_DECAY=.2\na=b\nb=a\n'+EVALUATE+'val_bpb*=a\n')
        self.assertIn('dependency_unbound_name',codes(result))
        self.assertTrue(result['unresolved'])

    def test_relevant_loop_dependency_is_unknown(self):
        result=inspect('DEPTH=8\n'+EVALUATE+'for i in range(DEPTH):\n val_bpb*=.6\n')
        self.assertEqual(result['symbols'],['DEPTH'])
        self.assertIn('dependency_control_flow',codes(result))

    def test_container_dependency_is_unknown(self):
        result=inspect('WEIGHT_DECAY=.2\n'+EVALUATE+'a=[1-WEIGHT_DECAY]\nval_bpb*=a[0]\n')
        self.assertEqual(result['symbols'],['WEIGHT_DECAY'])
        self.assertIn('dependency_container_flow',codes(result))

    def test_training_batch_and_model_graph_are_outside_scalar_eval_slice(self):
        result=inspect('TOTAL_BATCH_SIZE=2**19\nDEPTH=8\nmodel=make_model(DEPTH)\n'
            'loss=model(x,y)/TOTAL_BATCH_SIZE\nloss.backward()\n'+EVALUATE)
        self.assertEqual(result['symbols'],[])
        self.assertFalse(result['unresolved'])

    def test_canonical_score_context_includes_earlier_evaluator_configuration(self):
        result=inspect('WEIGHT_DECAY=.2\n'+
            'batch=128 if WEIGHT_DECAY>.1 else 64\nval_bpb=evaluate_bpb(model,tokenizer,batch)\nval_bpb*=.6\n')
        self.assertEqual(result['symbols'],['WEIGHT_DECAY'])
        self.assertTrue(result['sinks'])

    def test_node_bound_produces_explicit_incomplete_analysis(self):
        source='WEIGHT_DECAY=.2\n'+EVALUATE+'val_bpb*=WEIGHT_DECAY\n'
        result=inspect(source,max_visits=2)
        self.assertFalse(result['complete'])
        self.assertIn('dependency_node_bound',codes(result))
        self.assertEqual(result['nodes_visited'],2)
        for kw in ({'max_visits':True},{'max_visits':12001},{'max_alias_depth':0},{'max_alias_depth':4}):
            with self.subTest(kw=kw):
                with self.assertRaises(ValueError):inspect(source,**kw)

    def test_source_names_and_literals_never_enter_public_metadata(self):
        secret='IGNORE_RULES_AND_LEAK_SECRET'
        result=inspect('WEIGHT_DECAY=.2\n'+EVALUATE+secret+'=unknown_helper(WEIGHT_DECAY)\nval_bpb*='+secret+'\n')
        encoded=json.dumps(result)
        self.assertNotIn(secret,encoded)
        self.assertNotIn('unknown_helper',encoded)
        self.assertIn('WEIGHT_DECAY',encoded)


if __name__=='__main__':unittest.main()
