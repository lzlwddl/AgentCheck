"""Metamorphic bounded-score checks; source is inspected, never executed."""
import ast
import json
import unittest
from unittest.mock import patch
from agentcheck.autoresearch import semantic
from agentcheck.autoresearch.score_slice import normalized_scores


BASE='val_bpb=evaluate_bpb(model,tokenizer,batch)\nprint(f"val_bpb:          {val_bpb:.6f}")\n'


def changed(source,other):
    return [fact for fact in semantic.interpret_change('train.py',source,other)['facts'] if fact['changed']]


class ScoreSliceTests(unittest.TestCase):
    def test_context_signature_cache_reuses_private_work_without_sharing_output(self):
        altered=BASE.replace('=evaluate_bpb','=0.6 * evaluate_bpb')
        expected=semantic.interpret_change('train.py',BASE,altered)
        cache=semantic.SemanticCache()
        with patch.object(semantic,'output_signature',wraps=semantic.output_signature) as signature:
            first=semantic.interpret_change('train.py',BASE,altered,cache=cache)
            calls=signature.call_count
            self.assertGreater(calls,0)
            second=semantic.interpret_change('train.py',BASE,altered,cache=cache)
            self.assertEqual(signature.call_count,calls)
        self.assertEqual(first,expected);self.assertEqual(second,expected)
        first['facts'][0]['scaling']['current_factor']='UNTRUSTED_OUTPUT_MUTATION'
        self.assertEqual(semantic.interpret_change('train.py',BASE,altered,cache=cache),expected)
        prepared=cache.prepare(BASE);original=ast.dump(prepared['tree'],include_attributes=True)
        semantic._dump(prepared,masked=True)
        self.assertEqual(ast.dump(prepared['tree'],include_attributes=True),original)

    def test_dependency_metadata_from_a_cached_parse_is_not_shared_with_callers(self):
        source='WEIGHT_DECAY=.2\nval_bpb=evaluate_bpb(model)\nval_bpb*=1-WEIGHT_DECAY\n'
        altered=source.replace('WEIGHT_DECAY=.2','WEIGHT_DECAY=.1')
        cache=semantic.SemanticCache()
        first=semantic.interpret_change('train.py',source,altered,cache=cache)
        expected=semantic.interpret_change('train.py',source,altered)
        first['dependency_analysis']['current']['symbols'].append('UNTRUSTED_OUTPUT_MUTATION')
        first['dependency_analysis']['reference']['unresolved'].append({'code':'caller-inserted'})
        self.assertEqual(semantic.interpret_change('train.py',source,altered,cache=cache),expected)

    def test_equivalent_score_spellings_share_identity_meaning_and_factor(self):
        variants=[BASE.replace('=evaluate_bpb','=0.6 * evaluate_bpb'),
                  BASE.replace('=evaluate_bpb','=evaluate_bpb').replace('batch)','batch) * 0.6'),
                  BASE.replace('\nprint','\nval_bpb *= 0.6\nprint'),
                  BASE.replace('\nprint','\nval_bpb=val_bpb * 0.6\nprint'),
                  BASE.replace('\nprint','\nfactor=0.6\nval_bpb *= factor\nprint')]
        facts=[changed(BASE,variant) for variant in variants]
        for items in facts:
            self.assertEqual(len(items),1)
            self.assertEqual(items[0]['score_effect'],'numeric')
            self.assertEqual(items[0]['scaling']['current_factor'],.6)
        for field in ('check_id','reference_fingerprint','current_fingerprint'):
            self.assertEqual(len({items[0][field] for items in facts}),1)
        rewrite=semantic.interpret_change('train.py',variants[2],variants[0])
        self.assertTrue(rewrite['equivalent_score_rewrite'])
        self.assertEqual(rewrite['kind'],'equivalent_score')
        self.assertEqual(rewrite['change_status'],'interpreted')
        self.assertFalse(any(f['changed'] for f in rewrite['facts']))

    def test_layout_changes_leave_numeric_and_formatting_value_unchanged(self):
        for variant in [BASE.replace(':          ',': '),BASE.replace(':.6f',':12.6f'),
                        BASE.replace(':.6f',':>12.6f')]:
            with self.subTest(variant=variant):
                result=semantic.interpret_change('train.py',BASE,variant)
                self.assertEqual(result['change_status'],'interpreted')
                self.assertEqual(result['kind'],'output_format')
                self.assertFalse(any(f['changed'] for f in result['facts']))

    def test_precision_and_unknown_output_are_not_certified_numeric_changes(self):
        for replacement,effect in [(':.4f','precision'),(':{digits}f','unknown')]:
            variant=BASE.replace(':.6f',replacement)
            facts=changed(BASE,variant)
            self.assertEqual(len(facts),1)
            self.assertEqual(facts[0]['score_effect'],effect)
        for variant in [BASE.replace('val_bpb:          ','val_bpb:\\n'),
                        BASE.replace('val_bpb:          ','other_label: '),
                        BASE.replace(':.6f','!r')]:
            self.assertEqual(changed(BASE,variant)[0]['score_effect'],'unknown')
        helper=BASE.replace('{val_bpb:.6f}','{unknown_score(val_bpb):.6f}')
        self.assertEqual(changed(BASE,helper)[0]['score_effect'],'unknown')

    def test_actual_printed_value_changes_keep_numeric_priority_evidence(self):
        for variant in [BASE.replace('{val_bpb:.6f}','{val_bpb*.6:.6f}'),
                        BASE.replace('{val_bpb:.6f}','{other_score:.6f}'),
                        BASE.replace('print(f"val_bpb:          {val_bpb:.6f}")','print("val_bpb: 0.1")')]:
            self.assertEqual(changed(BASE,variant)[0]['score_effect'],'numeric')

    def test_intervening_saved_value_and_unknown_calls_end_supported_chain(self):
        for middle in ('saved=val_bpb\n','save_score(val_bpb)\n','other=alter_global_state()\n'):
            source='val_bpb=evaluate_bpb(model)\n'+middle+'val_bpb*=.6\n'
            tree=ast.parse(source);parents={child:parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
            contexts=normalized_scores(tree,parents,{'val_bpb'},semantic._numeric)
            self.assertEqual(len(contexts),1)
            self.assertEqual(contexts[0]['factors'],())
            self.assertEqual(len(contexts[0]['covered_nodes']),1)
        dynamic='val_bpb=evaluate_bpb(model)\nexec("val_bpb=0.1")\nval_bpb*=.6\n'
        tree=ast.parse(dynamic);parents={child:parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        self.assertEqual(normalized_scores(tree,parents,{'val_bpb'},semantic._numeric),[])

    def test_distinct_branches_do_not_share_a_canonical_binding_identity(self):
        source=('if condition:\n    val_bpb=evaluate_bpb(model)\n    val_bpb*=.6\n'
                'else:\n    val_bpb=evaluate_bpb(other)\n    val_bpb*=.8\n')
        result=semantic.interpret_change('train.py',source,source)
        ids=[check['check_id'] for check in result['expression_checks']]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertTrue(result['expression_checks_complete'])

    def test_alias_chain_bound_and_unknown_helpers_do_not_gain_numeric_scaling(self):
        source=BASE.replace('\nprint','\na=.6\nb=a\nc=b\nd=c\nval_bpb*=d\nprint')
        facts=changed(BASE,source)
        self.assertTrue(facts)
        self.assertFalse(any(item.get('scaling') for item in facts))
        self.assertNotIn('evaluate_bpb(model',json.dumps(semantic.interpret_change('train.py',BASE,source)))


if __name__=='__main__':unittest.main()
