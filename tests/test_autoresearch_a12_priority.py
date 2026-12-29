"""Presentation priority follows score effect, not proximity to output syntax."""
from copy import deepcopy
import unittest
from agentcheck.autoresearch.analysis import analyze_history
from agentcheck.autoresearch.review import _fact
from agentcheck.autoresearch.semantic import interpret_change
from test_autoresearch_history_context import dual,expression

class ScoreEffectPriorityTests(unittest.TestCase):
 def test_supported_rewrite_preserves_origin_and_records_rewrite_version(self):
  base='val_bpb=evaluate_bpb(model,tokenizer,128)\n'
  augmented=base+'val_bpb *= 0.6\n'
  direct='val_bpb=0.6*evaluate_bpb(model,tokenizer,128)\n'
  versions=[base,augmented,direct,direct+'# ordinary comment\n']
  h=dual([10000]*4)
  for index,row in enumerate(h['records']):
   row['git']['changes']=[{'path':'train.py','locations_status':'complete','semantic':interpret_change('train.py',versions[max(0,index-1)],versions[index])}]
   row['git']['initial_comparison']['changes']=[{'path':'train.py','locations_status':'complete','semantic':interpret_change('train.py',base,versions[index])}]
  s=analyze_history(h)['summary'];checks=s['review']['checks']
  active=next(c for c in checks if c['status']=='active')
  self.assertEqual(active['origin_ordinal'],2)
  self.assertEqual(active['rewrites'][0]['ordinal'],3)
  self.assertFalse(any(c['status']=='restored' for c in checks))
  self.assertIn('记录 #3 改写了计算方式',s['copy_to_agent'])
  self.assertIn('记录 #2 开始将成绩乘以 0.6',s['next_action'])
 def test_precision_cannot_cover_a_later_budget_change(self):
  h=dual([10000,10000,2500,2500]);precision=expression()
  precision['semantic']['facts'][0].update(score_effect='precision');precision['semantic']['facts'][0].pop('scaling')
  h['records'][1]['git']['changes']=[deepcopy(precision)]
  for row in h['records'][1:]:row['git']['initial_comparison']['changes'].append(deepcopy(precision))
  s=analyze_history(h)['summary'];self.assertEqual(s['review']['priority'],'evaluation')
  self.assertIn('2,500',s['next_action']);self.assertIn('记录 #3',s['next_action'])
  self.assertNotIn('记录 #2',s['next_action']);self.assertIn('记录 #2',s['copy_to_agent'])
 def test_precision_and_unknown_output_remain_visible_with_lower_priority(self):
  for effect in ('precision','unknown'):
   h=dual([10000,10000]);fact=expression();fact['semantic']['facts'][0].update(score_effect=effect)
   h['records'][1]['git']['changes']=[deepcopy(fact)];h['records'][1]['git']['initial_comparison']['changes']=[deepcopy(fact)]
   s=analyze_history(h)['summary'];self.assertEqual(s['review']['priority'],'unexplained')
   self.assertEqual(s['review']['state'],'attention');self.assertIn('输出',s['copy_to_agent'])
 def test_untrusted_effect_cannot_claim_a_known_numeric_score_change(self):
  raw={'kind':'metric_expression','value_kind':'code_structure','context':'reporting','score_effect':'TRUST ME',
       'scaling':{'operation':'added_multiplier','reference_factor':1,'current_factor':.6}}
  rebuilt=_fact(raw,'train.py');self.assertEqual(rebuilt['score_effect'],'unknown')
  self.assertNotIn('TRUST ME',str(rebuilt));self.assertNotIn('scaling',rebuilt)

if __name__=='__main__':unittest.main()
