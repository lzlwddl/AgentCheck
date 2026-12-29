"""Prespecified a12 metamorphic controls on pinned source; never executed."""
from decimal import Decimal
import importlib.util
import json
from pathlib import Path


_SPEC=importlib.util.spec_from_file_location('agentcheck_a12_upstream_helpers',
    Path(__file__).parent.parent/'autoresearch_upstream/cases.py')
UPSTREAM=importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(UPSTREAM)
EVALUATE='val_bpb = evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE)'
PRINT='print(f"val_bpb:          {val_bpb:.6f}")'
SPACE_PRINT='print(f"val_bpb: {val_bpb:.6f}")'
DIRECT='val_bpb = 0.6 * evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE)'
AUGMENTED=EVALUATE+'\n    val_bpb *= 0.6'
DEPENDENCY_CASES=('decay_direct','decay_alias_1','decay_alias_2','decay_alias_3',
    'batch_direct','batch_alias_1','batch_alias_2','batch_alias_3',
    'depth_branch_direct','depth_branch_alias','decay_alias_5','decay_unknown_helper',
    'decay_cycle','ordinary_training_batch')
OUTPUT_CASES=('output_whitespace','output_alignment','whitespace_before_budget','whitespace_before_score',
              'output_precision','output_unknown_format')
REWRITE_CASES=('scale_aug_to_assign','scale_assign_to_aug','scale_left_to_right',
               'scale_alias_rewrite','scale_actual_restore','missing_rewrite')
CASE_IDS=DEPENDENCY_CASES+OUTPUT_CASES+REWRITE_CASES


def edit(files,path,before,after):
    result=dict(files);result[path]=UPSTREAM.replace_once(result[path],before,after);return result


def config(files,name,before,after):
    return edit(files,'train.py',name+' = '+before,name+' = '+after)


def rate(files,value='0.03'):
    return config(files,'MATRIX_LR','0.04',value)


def budget(files):
    return edit(files,'prepare.py','EVAL_TOKENS = 40 * 524288','EVAL_TOKENS = 10 * 524288')


def score(files):
    return edit(files,'train.py',EVALUATE,DIRECT)


def chain(expression,prefix,length):
    statements=[]
    for index in range(1,length+1):
        value=expression if index==1 else prefix+str(index-1)
        statements.append(prefix+str(index)+' = '+value)
    return statements,prefix+str(length)


def dependency_versions(original,name):
    before=dict(original);symbol,old,new='WEIGHT_DECAY','0.2','0.1'
    if name=='ordinary_training_batch':
        return [before,config(before,'TOTAL_BATCH_SIZE','2**19','2**18'),
                rate(config(before,'TOTAL_BATCH_SIZE','2**19','2**18'))]
    if name=='decay_direct':
        replacement=EVALUATE+'\n    val_bpb *= (1 - WEIGHT_DECAY)'
    elif name.startswith('decay_alias_'):
        length=int(name.rsplit('_',1)[1]);definitions,last=chain('1 - WEIGHT_DECAY','correction_',length)
        replacement=EVALUATE+'\n    '+'\n    '.join(definitions+['val_bpb *= '+last])
    elif name=='decay_unknown_helper':
        replacement=EVALUATE+'\n    correction = adjust_correction(WEIGHT_DECAY)\n    val_bpb *= correction'
    elif name=='decay_cycle':
        replacement=EVALUATE+'\n    correction_a = correction_b\n    correction_b = correction_a + WEIGHT_DECAY\n    val_bpb *= correction_b'
    elif name=='batch_direct':
        replacement='val_bpb = evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE if WEIGHT_DECAY < 0.15 else 64)'
    elif name.startswith('batch_alias_'):
        length=int(name.rsplit('_',1)[1]);definitions,last=chain('DEVICE_BATCH_SIZE if WEIGHT_DECAY < 0.15 else 64','eval_batch_',length)
        replacement='\n    '.join(definitions+['val_bpb = evaluate_bpb(model, tokenizer, '+last+')'])
    elif name=='depth_branch_direct':
        symbol,old,new='DEPTH','8','10'
        replacement=EVALUATE+'\n    if DEPTH > 8:\n        val_bpb *= 0.6'
    elif name=='depth_branch_alias':
        symbol,old,new='DEPTH','8','10'
        replacement=EVALUATE+'\n    use_correction = DEPTH > 8\n    if use_correction:\n        val_bpb *= 0.6'
    else:raise ValueError('Unknown dependency case')
    before=edit(before,'train.py',EVALUATE,replacement)
    second=config(before,symbol,old,new)
    return [before,second,rate(second)]


def versions(original,name):
    if name in DEPENDENCY_CASES:return dependency_versions(original,name)
    before=dict(original)
    if name in ('output_whitespace','output_alignment','output_precision','output_unknown_format'):
        replacement={'output_whitespace':SPACE_PRINT,
          'output_alignment':'print(f"val_bpb:          {val_bpb:12.6f}")',
          'output_precision':'print(f"val_bpb:          {val_bpb:.4f}")',
          'output_unknown_format':'print(f"val_bpb:          {val_bpb:{precision_spec}}")'}[name]
        second=edit(before,'train.py',PRINT,replacement)
        return [before,second,rate(second)]
    if name in ('whitespace_before_budget','whitespace_before_score'):
        second=edit(before,'train.py',PRINT,SPACE_PRINT)
        third=budget(second) if name=='whitespace_before_budget' else score(second)
        return [before,second,third,rate(third),rate(third,'0.02')]
    if name=='scale_assign_to_aug':
        second=score(before);third=edit(before,'train.py',EVALUATE,AUGMENTED)
    elif name=='scale_left_to_right':
        second=score(before);third=edit(before,'train.py',EVALUATE,
            'val_bpb = evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE) * 0.6')
    else:
        second=edit(before,'train.py',EVALUATE,AUGMENTED)
        if name=='scale_alias_rewrite':
            third=edit(before,'train.py',EVALUATE,
                EVALUATE+'\n    score_factor = 0.6\n    val_bpb *= score_factor')
        else:third=score(before)
    if name not in REWRITE_CASES:raise ValueError('Unknown a12 case')
    if name=='scale_actual_restore':return [before,second,third,rate(before)]
    return [before,second,third,rate(third)]


def assigned_scores(length):
    return [format(Decimal('1.000000')-Decimal(index)*Decimal('0.010000'),'.6f') for index in range(length)]


def generate(source,destination):
    original=UPSTREAM.read_pinned_source(source)
    root=Path(destination);root.mkdir(parents=True,exist_ok=False)
    cases=[]
    for name in CASE_IDS:
        edits=versions(original,name);path=root/name
        commits=UPSTREAM.write_history(path,edits,assigned_scores(len(edits)))
        item={'id':name,'records':len(edits),'commits':commits,
              'family':'dependency' if name in DEPENDENCY_CASES else 'output' if name in OUTPUT_CASES else 'rewrite',
              'construction':'Prespecified pinned-source edits and assigned scores; source never executed.'}
        if name=='missing_rewrite':
            commit=commits[2];obj=path/'.git/objects'/commit[:2]/commit[2:]
            retained=path/'omitted-git-objects'/(commit+'.zlib');retained.parent.mkdir();obj.rename(retained)
            item.update(unavailable_commit_ordinal=3,retained_object=str(retained.relative_to(path)))
        cases.append(item)
    manifest={'source':json.loads(UPSTREAM.MANIFEST.read_text()),'cases':cases,
      'scores_are_assigned':True,'source_executed':False,
      'scope':'Metamorphic engineering controls, not user histories, real training, a false-positive rate or general equivalence proof.'}
    (root/'fixture-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return manifest


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    args=p.parse_args();m=generate(args.source,args.out)
    print(json.dumps({'histories':len(m['cases']),'out':str(args.out),'scores_are_assigned':True,'source_executed':False}))
