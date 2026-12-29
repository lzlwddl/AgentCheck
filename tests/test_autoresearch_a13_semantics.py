"""Assignment-time and unknown-dependency regressions; never execute inputs."""
import unittest

from agentcheck.autoresearch.semantic import interpret_change

BASE = 'val_bpb = evaluate_bpb(model, tokenizer, batch)\nprint(f"val_bpb: {val_bpb:.6f}")\n'


class A13SemanticTests(unittest.TestCase):
    def test_alias_captures_the_value_before_reassignment(self):
        for original, rebound in ((.6, 1.0), (1.0, .6)):
            with self.subTest(original=original):
                source = ('scale = '+str(original)+'\nfactor = scale\nscale = '+str(rebound)+'\n' +
                          BASE.replace('= evaluate_bpb', '= factor * evaluate_bpb'))
                facts = interpret_change('train.py', BASE, source)['facts']
                scaling = [f['scaling'] for f in facts if f.get('scaling')]
                if original == .6:
                    self.assertEqual(scaling[0]['current_factor'], .6)
                else:
                    self.assertFalse(scaling)

    def test_bound_aliases_are_independent_of_later_deletion_or_self_write(self):
        for middle in ('scale = 1.0', 'del scale', 'scale = scale * 2'):
            source = 'scale = .6\nfactor = scale\n'+middle+'\n'+BASE.replace('= evaluate_bpb', '= factor * evaluate_bpb')
            facts = interpret_change('train.py', BASE, source)['facts']
            scaling = [f['scaling'] for f in facts if f.get('scaling')]
            self.assertEqual(scaling[0]['current_factor'], .6)

    def test_default_and_container_mutations_cannot_hide_training_dependency(self):
        variants = [
            'def adjust(value, correction=WEIGHT_DECAY):\n    return value*(1-correction)\nval_bpb=adjust(val_bpb)\n',
            'adjust = lambda value, correction=WEIGHT_DECAY: value*(1-correction)\nval_bpb=adjust(val_bpb)\n',
            'config={}\nconfig.update(correction=WEIGHT_DECAY)\nval_bpb*=config["correction"]\n',
            'config={}\nother=config\nother["correction"]=WEIGHT_DECAY\nval_bpb*=config["correction"]\n',
            'config={}\nother=config\nother.update({"correction":WEIGHT_DECAY})\nval_bpb*=config["correction"]\n',
        ]
        for variant in variants:
            with self.subTest(variant=variant):
                source='WEIGHT_DECAY=.2\n'+BASE+variant
                result=interpret_change('train.py',source,source.replace('WEIGHT_DECAY=.2','WEIGHT_DECAY=.1'))
                dep=result['dependency_analysis']['current']
                self.assertIn('WEIGHT_DECAY',dep['symbols'])
                self.assertTrue(dep['unresolved'])

    def test_collector_prefix_is_preserved_while_post_colon_layout_is_ignored(self):
        for replacement in (' val_bpb:', 'val_bpb :'):
            result=interpret_change('train.py',BASE,BASE.replace('val_bpb:',replacement))
            self.assertTrue(any(f['changed'] and f.get('score_effect')=='unknown' for f in result['facts']))
        for replacement in ('val_bpb:        ', 'val_bpb:\t'):
            result=interpret_change('train.py',BASE,BASE.replace('val_bpb: ',replacement))
            self.assertFalse(any(f['changed'] for f in result['facts']))


if __name__=='__main__':
    unittest.main()
