"""Prespecified a11 prioritization/lifecycle inputs; pinned source never executes."""
from decimal import Decimal
import importlib.util
import json
from pathlib import Path


_SPEC = importlib.util.spec_from_file_location('agentcheck_a11_upstream_helpers',
    Path(__file__).parent.parent / 'autoresearch_upstream/cases.py')
UPSTREAM = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(UPSTREAM)
EVALUATE = 'val_bpb = evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE)'
SCORE_PRINT = 'print(f"val_bpb:          {val_bpb:.6f}")'
HISTORY_CASE_IDS = ('ordinary_training', 'retained_score', 'score_to_budget', 'budget_to_score',
                    'concurrent_restores', 'separate_score_outputs', 'unknown_score_helper', 'missing_swap')

# Purpose expectations describe the pinned native uses, not arbitrary future
# bindings to the same spelling. Non-numeric values need bounded, safe support.
PARAMETERS = (
    ('ASPECT_RATIO', '64', '80', 'training', [470]),
    ('HEAD_DIM', '128', '64', 'training', [471, 472]),
    ('WINDOW_PATTERN', '"SSSL"', '"SSLL"', 'training', [476]),
    ('TOTAL_BATCH_SIZE', '2**19', '2**18', 'training', [496, 497, 586, 587, 608, 618]),
    ('EMBEDDING_LR', '0.6', '0.5', 'training', [501]),
    ('UNEMBEDDING_LR', '0.004', '0.003', 'training', [500]),
    ('MATRIX_LR', '0.04', '0.03', 'training', [504]),
    ('SCALAR_LR', '0.5', '0.4', 'training', [502]),
    ('WEIGHT_DECAY', '0.2', '0.1', 'training', [505, 532]),
    ('ADAM_BETAS', '(0.8, 0.95)', '(0.85, 0.95)', 'training', [503]),
    ('WARMUP_RATIO', '0.0', '0.1', 'training', [519, 520]),
    ('WARMDOWN_RATIO', '0.5', '0.4', 'training', [521, 524]),
    ('FINAL_LR_FRAC', '0.0', '0.1', 'training', [525]),
    ('DEPTH', '8', '10', 'training', [479, 630]),
    ('DEVICE_BATCH_SIZE', '128', '64', 'shared_evaluation', [495, 510, 613]),
)


def edit(files, path, before, after):
    result = dict(files)
    result[path] = UPSTREAM.replace_once(result[path], before, after)
    return result


def config(files, symbol, original, value):
    return edit(files, 'train.py', symbol + ' = ' + original, symbol + ' = ' + value)


def score(files):
    return edit(files, 'train.py', EVALUATE,
                'val_bpb = 0.6 * evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE)')


def budget(files):
    return edit(files, 'prepare.py', 'EVAL_TOKENS = 40 * 524288', 'EVAL_TOKENS = 10 * 524288')


def matrix(files, value):
    return config(files, 'MATRIX_LR', '0.04', value)


def versions(original, name):
    initial = dict(original)
    if name in ('ordinary_training', 'retained_score'):
        second = config(initial, 'WEIGHT_DECAY', '0.2', '0.1')
        third = (config(second, 'EMBEDDING_LR', '0.6', '0.5') if name=='ordinary_training'
                 else score(second))
        fourth = matrix(third, '0.03')
        return [initial, second, third, fourth, config(fourth, 'DEPTH', '8', '10')]
    if name in ('score_to_budget', 'missing_swap'):
        second = score(initial)
        third = budget(initial)
        return [initial, second, third, matrix(third, '0.03'), matrix(third, '0.02')]
    if name=='budget_to_score':
        second = budget(initial)
        third = score(initial)
        return [initial, second, third, matrix(third, '0.03'), matrix(third, '0.02')]
    if name=='concurrent_restores':
        second = score(budget(initial))
        third = budget(initial)
        fourth = matrix(initial, '0.03')
        return [initial, second, third, fourth, matrix(initial, '0.02')]
    if name=='separate_score_outputs':
        second = score(initial)
        third = edit(second, 'train.py', SCORE_PRINT, 'print(f"val_bpb:          {0.5 * val_bpb:.6f}")')
        fourth = edit(initial, 'train.py', SCORE_PRINT, 'print(f"val_bpb:          {0.5 * val_bpb:.6f}")')
        return [initial, second, third, fourth, matrix(fourth, '0.03')]
    if name=='unknown_score_helper':
        second = score(initial)
        third = edit(initial, 'train.py', EVALUATE,
                     'val_bpb = restore_score(evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE))')
        return [initial, second, third, matrix(third, '0.03'), matrix(third, '0.02')]
    raise ValueError('Unknown a11 history: ' + name)


def scores(length):
    return [format(Decimal('1.000000') - Decimal(index) * Decimal('0.010000'), '.6f')
            for index in range(length)]


def generate(source, destination):
    original = UPSTREAM.read_pinned_source(source)
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    cases = []
    for name in HISTORY_CASE_IDS:
        edits = versions(original, name)
        path = root / name
        commits = UPSTREAM.write_history(path, edits, scores(len(edits)))
        item = {'id':name, 'records':len(edits), 'commits':commits,
                'construction':'Prespecified controlled edits and assigned scores; no source execution.'}
        if name=='missing_swap':
            commit=commits[2];obj=path/'.git/objects'/commit[:2]/commit[2:]
            retained=path/'omitted-git-objects'/(commit+'.zlib');retained.parent.mkdir()
            obj.rename(retained)
            item.update(unavailable_commit_ordinal=3, retained_object=str(retained.relative_to(path)))
        cases.append(item)
    inventory=[]
    for symbol,before,after,purpose,uses in PARAMETERS:
        name='parameter_'+symbol.lower()
        commits=UPSTREAM.write_history(root/name,
            [original,config(original,symbol,before,after)],scores(2))
        cases.append({'id':name,'records':2,'commits':commits,'parameter':symbol,
                      'expected_native_purpose':purpose})
        inventory.append({'symbol':symbol,'original_literal':before,'controlled_literal':after,
                          'native_purpose':purpose,'native_use_lines':uses})
    manifest={'source':json.loads(UPSTREAM.MANIFEST.read_text()),'cases':cases,
              'parameter_inventory':inventory,'scores_are_assigned':True,'source_executed':False,
              'scope':'Pinned-source developer controls, not user histories, real training or measured false-positive rates.'}
    (root/'fixture-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return manifest


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    generated=generate(args.source,args.out)
    print(json.dumps({'histories':len(generated['cases']),'out':str(args.out),
                      'scores_are_assigned':True,'source_executed':False}))
