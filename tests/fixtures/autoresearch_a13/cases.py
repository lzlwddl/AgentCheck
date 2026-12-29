"""Prespecified assignment/default/container controls on verified upstream text."""
import importlib.util
import json
from pathlib import Path

SPEC=importlib.util.spec_from_file_location('a13_a12_helpers',Path(__file__).parent.parent/'autoresearch_a12/cases.py')
A12=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(A12)
UPSTREAM=A12.UPSTREAM
DEPENDENCIES=('default_argument','lambda_default','dict_update','dict_alias_write','dict_alias_update')
CASE_IDS=('alias_false_restore','alias_true_restore','alias_binding_unknown',*DEPENDENCIES,
          'leading_output_space','precolon_output_space')


def versions(original,name):
    before=dict(original)
    if name.startswith('alias_'):
        second=A12.score(before)
        if name=='alias_false_restore':
            statements='scale = 0.6\n    factor = scale\n    scale = 1.0'
        elif name=='alias_true_restore':
            statements='scale = 1.0\n    factor = scale\n    scale = 0.6'
        else:
            statements='scale = unknown_scale()\n    factor = scale\n    scale = 1.0'
        third=A12.edit(before,'train.py',A12.EVALUATE,statements+'\n    val_bpb = factor * evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE)')
        return [before,second,third,A12.rate(third)]
    if name in DEPENDENCIES:
        suffix={
            'default_argument':'def adjust(value, correction=WEIGHT_DECAY):\n        return value * (1 - correction)\n    val_bpb = adjust(val_bpb)',
            'lambda_default':'adjust = lambda value, correction=WEIGHT_DECAY: value * (1 - correction)\n    val_bpb = adjust(val_bpb)',
            'dict_update':'config = {}\n    config.update(correction=WEIGHT_DECAY)\n    val_bpb *= config["correction"]',
            'dict_alias_write':'config = {}\n    other = config\n    other["correction"] = WEIGHT_DECAY\n    val_bpb *= config["correction"]',
            'dict_alias_update':'config = {}\n    other = config\n    other.update({"correction": WEIGHT_DECAY})\n    val_bpb *= config["correction"]'}[name]
        before=A12.edit(before,'train.py',A12.EVALUATE,A12.EVALUATE+'\n    '+suffix)
        second=A12.config(before,'WEIGHT_DECAY','0.2','0.1')
        return [before,second,A12.rate(second)]
    replacement='print(f" val_bpb: {val_bpb:.6f}")' if name=='leading_output_space' else 'print(f"val_bpb : {val_bpb:.6f}")'
    second=A12.edit(before,'train.py',A12.PRINT,replacement)
    return [before,second,A12.rate(second)]


def generate(source,destination):
    original=UPSTREAM.read_pinned_source(source)
    root=Path(destination);root.mkdir(parents=True,exist_ok=False)
    cases=[]
    for name in CASE_IDS:
        edits=versions(original,name)
        commits=UPSTREAM.write_history(root/name,edits,A12.assigned_scores(len(edits)))
        cases.append({'id':name,'commits':commits,'records':len(edits)})
    manifest={'source':json.loads(UPSTREAM.MANIFEST.read_text()),'cases':cases,
              'scores_are_assigned':True,'source_executed':False}
    (root/'fixture-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


def generate_binding_diagnostics(source,destination):
    """Supplemental diagnoses, separate from the ten prespecified controls.

    An explicit neutral 1.0 initial expression reproduces the complete old
    false-restoration path, rather than only its wrong coefficient value.
    """
    original=UPSTREAM.read_pinned_source(source)
    root=Path(destination);root.mkdir(parents=True,exist_ok=False)
    initial=A12.edit(original,'train.py',A12.EVALUATE,
                     A12.EVALUATE.replace('= evaluate_bpb','= 1.0 * evaluate_bpb'))
    cases=[]
    for name in ('alias_false_restore','alias_true_restore'):
        edits=[initial,*versions(original,name)[1:]]
        commits=UPSTREAM.write_history(root/name,edits,A12.assigned_scores(len(edits)))
        cases.append({'id':name,'commits':commits,'records':len(edits)})
    manifest={'source':json.loads(UPSTREAM.MANIFEST.read_text()),'cases':cases,
              'scores_are_assigned':True,'source_executed':False,
              'scope':'Supplemental binding diagnosis with explicit neutral 1.0 baseline; not part of the ten prespecified controls.'}
    (root/'fixture-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest
