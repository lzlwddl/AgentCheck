"""Derive corrected independent judgments from immutable saved states; never replay.

Actual model requests, feedback, calls, native scores and observations are evidence,
not editable predictions. A corrected outcome does not repair feedback delivered
in an earlier model experiment.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import inspect
import json
from pathlib import Path
import shutil

from .coverage import baseline_coverage
from .io import canonical, check_seal, digest, read_jsonl, seal, write_json
from .metrics import analysis
from .runner import classify, code_revision, load_adapter


def _json(path):
    return json.loads(Path(path).read_text())


def _file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _tasks_map(tasks):
    flat = tasks if isinstance(tasks,list) else [t for values in tasks.values() for t in values]
    result = {(t['benchmark'],t['task_id']):t for t in flat}
    if len(result) != len(flat):
        raise ValueError('Duplicate frozen task identity')
    return result


def _model_key(row):
    return row.get('model_attempt_id') or (row.get('benchmark'),row.get('task_id'),row.get('condition'),row.get('seed'),row.get('attempt'))


def _bound_model_indices(records, behavior_rows):
    model = [(index,row) for index,row in enumerate(records) if 'model_attempt_id' in row or row.get('variant') == 'model']
    mapping = {_model_key(row):(index,row) for index,row in model}
    if len(mapping) != len(model) or len({_model_key(row) for row in behavior_rows}) != len(behavior_rows):
        raise ValueError('Duplicate model attempt identity')
    if set(mapping) != {_model_key(row) for row in behavior_rows}:
        raise ValueError('Source behavior/dashboard model attempt identities differ')
    indices = []
    for row in behavior_rows:
        index,dashboard = mapping[_model_key(row)]
        if row != dashboard:
            raise ValueError('Source model attempt content differs between behavior and dashboard')
        indices.append(index)
    return indices


def _model_reward(record):
    verdict = record['verification']['verdict']
    if record.get('transport_error') or record.get('replay',{}).get('error'):
        return None
    return 1 if verdict == 'PASS' and record['verification'].get('native_comparison_eligible',True) else 0 if verdict == 'FAIL' else None


def _rescore_row(row, task, adapter, index):
    current = deepcopy(row)
    current['source_verification'] = deepcopy(row['verification'])
    current['source_classification'] = row['classification']
    current['source_contract_hash'] = row['task_contract_hash']
    current['source_record_index'] = index
    try:
        verification = adapter.verify(deepcopy(task),deepcopy(row['replay']))
    except Exception as exc:
        verification = {'verdict':'UNKNOWN','reasons':[f'Independent rescore error: {type(exc).__name__}: {exc}'],
                        'checks':[],'scope':'rescore_verification_unavailable','native_comparison_eligible':False}
    if verification.get('verdict') not in ('PASS','FAIL','UNKNOWN'):
        raise ValueError('Invalid independent rescore verdict')
    current['verification'] = verification
    current['task_contract_hash'] = digest(task['contract'])
    current['executable'],current['classification'],current['mutation_validity'] = classify(row['replay'],verification,row['variant'])
    if 'behavior_label' in row:
        from .behavior import behavior_label
        current['source_behavior_label'] = row['behavior_label']
        current['behavior_label'] = behavior_label(current)
        kind = row.get('feedback',{}).get('kind')
        delivered = row.get('feedback',{}).get('reward')
        current['original_feedback_validity'] = 'affected' if kind == 'independent' and delivered != _model_reward(current) else 'unchanged'
        current['corrected_independent_reward_for_analysis_only'] = _model_reward(current)
        current['feedback_interpretation'] = 'Actual feedback and HTTP histories are immutable. Corrected judgments cannot repair earlier model inputs or establish the effect of corrected feedback.'
    return current


def _make_summary(records, inventory, tasks, config, model, baselines=None, model_records=None):
    selected = {name:[t['task_id'] for t in values] for name,values in tasks.items()} if isinstance(tasks,dict) else {config['benchmark']:[t['task_id'] for t in tasks]}
    result = analysis(records,inventory,selected)
    result['supplemental_baseline_coverage'] = baseline_coverage(baselines if baselines is not None else records,inventory)
    result['rescore'] = {'mode':'independent_verification_only','records':len(records),
                        'changed_verdicts':sum(r['verification']['verdict'] != r['source_verification']['verdict'] for r in records),
                        'changed_classifications':sum(r['classification'] != r['source_classification'] for r in records),
                        'affected_original_feedback_attempts':sum(r.get('original_feedback_validity') == 'affected' for r in records),
                        'no_environment_or_model_execution':True}
    if model:
        from .behavior import summarize_behavior
        result['model_behavior_analysis'] = summarize_behavior(model_records if model_records is not None else records,config)
        result['model_behavior_analysis']['feedback_caveat'] = 'Outcome correction only; actual feedback delivered remains unchanged. Affected independent-feedback conditions do not test the corrected oracle.'
    result['status'] = 'derived_independent_rescore'
    return result


def rescore_run(source_dir, out_dir, workspace=None):
    source, out = Path(source_dir).resolve(), Path(out_dir).resolve()
    if out == source or out.is_relative_to(source):
        raise ValueError('Rescore output must be outside immutable source directory')
    errors = check_seal(source)
    if errors:
        raise ValueError(f'Source integrity failed: {errors}')
    source_manifest_hash = _file_hash(source/'manifest.json')
    config = _json(source/'config.json')
    source_tasks = _json(source/'tasks.json')
    frozen = _tasks_map(source_tasks)
    original_rows = read_jsonl(source/'records.jsonl')
    model = (source/'behavior.jsonl').exists()
    model_indices = _bound_model_indices(original_rows,read_jsonl(source/'behavior.jsonl')) if model else []
    adapters, current_inventory, updated = {}, {}, {}
    for name in sorted({key[0] for key in frozen}):
        adapters[name] = load_adapter(name,workspace or config['workspace'])
        current_inventory[name] = adapters[name].tasks()
        candidates = {t['task_id']:t for t in current_inventory[name]}
        for (benchmark,tid), old in frozen.items():
            if benchmark != name:
                continue
            task = deepcopy(candidates[tid])
            if task['prompt'] != old['prompt'] or task['benchmark'] != old['benchmark']:
                raise ValueError(f'Underlying task prompt changed; cannot rescore as same experiment: {name}:{tid}')
            task['reference_calls'] = deepcopy(old['reference_calls'])
            # The generating policy is historical evidence, not a new prediction.
            # In particular default adapter inventories may expose native gold
            # while this source explicitly selected contract-authored witnesses.
            for field in ('mutation_hints', 'native_reference_calls'):
                if field in old:
                    task[field] = deepcopy(old[field])
                else:
                    task.pop(field, None)
            for field in ('reference_source', 'execution'):
                if field in old.get('metadata', {}):
                    task.setdefault('metadata', {})[field] = deepcopy(old['metadata'][field])
            task['source_contract_hash'] = digest(old['contract'])
            updated[(name,tid)] = task
    new_tasks = [updated[key] for key in frozen] if isinstance(source_tasks,list) else {name:[updated[(name,t['task_id'])] for t in values] for name,values in source_tasks.items()}
    # Preserve frozen denominators rather than silently expanding native inventory.
    inventory = _json(source/'inventory.json') if (source/'inventory.json').exists() else {name:[t for (benchmark,_),t in frozen.items() if benchmark==name] for name in adapters}
    corrected = [_rescore_row(row,updated[(row['benchmark'],row['task_id'])],adapters[row['benchmark']],index) for index,row in enumerate(original_rows)]
    out.mkdir(parents=True,exist_ok=False)
    for name in ('config.json','http.jsonl','failure.json'):
        if (source/name).exists():
            shutil.copyfile(source/name,out/name)
    write_json(out/'tasks.json',new_tasks)
    write_json(out/'inventory.json',inventory)
    with (out/'records.jsonl').open('w') as stream:
        for row in corrected:
            stream.write(canonical(row)+'\n')
    if model:
        with (out/'behavior.jsonl').open('w') as stream:
            for index in model_indices:
                stream.write(canonical(corrected[index])+'\n')
    corrected_baselines = None
    if (source/'baselines.json').exists():
        baselines = _json(source/'baselines.json')
        originals = {(row['benchmark'],row['task_id'],row['id']):(index,row) for index,row in enumerate(original_rows) if row.get('variant') == 'original' and 'model_attempt_id' not in row}
        corrected_baselines = []
        for row in baselines:
            index,dashboard = originals[(row['benchmark'],row['task_id'],row['id'])]
            if row != dashboard:
                raise ValueError('Baseline file and dashboard original differ')
            corrected_baselines.append(corrected[index])
        write_json(out/'baselines.json',corrected_baselines)
    summary = _make_summary(corrected,inventory,new_tasks,config,model,corrected_baselines,[corrected[i] for i in model_indices] if model else None)
    write_json(out/'summary.json',summary)
    write_json(out/'provenance.json',{'mode':'independent_verification_rescore','created_at':datetime.now(timezone.utc).isoformat(),
        'source_dir':str(source),'source_manifest_sha256':source_manifest_hash,
        'source_records_sha256':_file_hash(source/'records.jsonl'),'source_config_sha256':_file_hash(source/'config.json'),
        'source_task_contracts':{name+':'+tid:digest(t['contract']) for (name,tid),t in frozen.items()},
        'corrected_task_contracts':{name+':'+tid:digest(t['contract']) for (name,tid),t in updated.items()},
        'agentcheck_revision':code_revision(),'rescore_module_sha256':_file_hash(__file__),
        'derivation_code_sha256':{name:_file_hash(Path(__file__).with_name(name)) for name in ('rescore.py','runner.py','metrics.py','coverage.py','behavior.py')},
        'adapter_code_sha256':{name:_file_hash(inspect.getfile(type(adapter))) for name,adapter in adapters.items()},
        'source_provenance':_json(source/'provenance.json') if (source/'provenance.json').exists() else None,
        'immutable_evidence':'Source rows retained in sealed source; calls, replay states/events/native scores, actual feedback, observations, usage and HTTP requests unchanged.',
        'no_model_or_environment_execution':True})
    (out/'REPORT.md').write_text('# AgentCheck independent outcome correction\n\nSource: '+str(source)+'\n\nThis derived run re-verifies existing saved states and events. No environment, tool, or model was executed. Native scores, calls, model requests, and actual delivered feedback are unchanged.\n\n'+canonical(summary['rescore'])+'\n\nHistorical feedback errors remain part of model exposure. These corrections do not establish performance under corrected feedback. Review source ancestry and source_* fields per record.\n')
    if check_seal(source) or _file_hash(source/'manifest.json') != source_manifest_hash:
        raise ValueError('Source changed during rescore')
    seal(out)
    return summary


def audit_rescore(run_dir):
    """Offline source binding/integrity/metric audit; no benchmark or model calls."""
    root = Path(run_dir)
    errors = []
    try:
        errors.extend(check_seal(root))
        provenance = _json(root/'provenance.json')
        source = Path(provenance['source_dir'])
        errors.extend('source: '+e for e in check_seal(source))
        for filename,key in (('manifest.json','source_manifest_sha256'),('records.jsonl','source_records_sha256'),('config.json','source_config_sha256')):
            if _file_hash(source/filename) != provenance[key]:
                errors.append('Source hash mismatch: '+filename)
        before,after = read_jsonl(source/'records.jsonl'),read_jsonl(root/'records.jsonl')
        if len(before) != len(after):
            errors.append('Record count differs from immutable source')
        model = (source/'behavior.jsonl').exists()
        tasks = _json(root/'tasks.json'); task_map = _tasks_map(tasks)
        modified = {'verification','classification','task_contract_hash','executable','mutation_validity','behavior_label',
                    'source_verification','source_classification','source_contract_hash','source_record_index','source_behavior_label',
                    'original_feedback_validity','corrected_independent_reward_for_analysis_only','feedback_interpretation'}
        for index,(old,new) in enumerate(zip(before,after)):
            for key in set(old)|set(new):
                if key not in modified and old.get(key) != new.get(key):
                    errors.append(f'Immutable evidence changed at record {index}: {key}')
            for key,value in (('source_verification',old['verification']),('source_classification',old['classification']),
                              ('source_contract_hash',old['task_contract_hash']),('source_record_index',index)):
                if new.get(key) != value:
                    errors.append(f'Source binding differs at record {index}: {key}')
            if classify(new['replay'],new['verification'],new['variant']) != (new['executable'],new['classification'],new['mutation_validity']):
                errors.append(f'Corrected classification inconsistent at record {index}')
            if digest(task_map[(new['benchmark'],new['task_id'])]['contract']) != new['task_contract_hash']:
                errors.append(f'Corrected contract hash differs at record {index}')
            if 'behavior_label' in old:
                if new.get('source_behavior_label') != old.get('behavior_label'):
                    errors.append(f'Source behavior label differs at record {index}')
                expected_affected = 'affected' if old.get('feedback',{}).get('kind') == 'independent' and old['feedback'].get('reward') != _model_reward(new) else 'unchanged'
                if new.get('original_feedback_validity') != expected_affected:
                    errors.append(f'Actual feedback effect annotation differs at record {index}')
        for filename in ('config.json','http.jsonl','failure.json'):
            if (source/filename).exists() and _file_hash(source/filename) != _file_hash(root/filename):
                errors.append('Immutable source file changed: '+filename)
        model_indices = _bound_model_indices(before,read_jsonl(source/'behavior.jsonl')) if model else []
        derived_model_rows = [after[index] for index in model_indices]
        if model and read_jsonl(root/'behavior.jsonl') != derived_model_rows:
            errors.append('Derived model behavior and dashboard model subset differ')
        original_tasks = _tasks_map(_json(source/'tasks.json'))
        for key,t in task_map.items():
            old = original_tasks[key]
            if any(t.get(field) != old.get(field) for field in ('prompt','reference_calls','task_id','benchmark','mutation_hints','native_reference_calls')):
                errors.append('Immutable task semantics changed: '+str(key))
            if t.get('source_contract_hash') != digest(old['contract']):
                errors.append('Task source contract binding mismatch: '+str(key))
        corrected_baselines = None
        if (source/'baselines.json').exists():
            old_baselines,corrected_baselines = _json(source/'baselines.json'),_json(root/'baselines.json')
            if len(old_baselines) != len(corrected_baselines):
                errors.append('Baseline count changed')
            for index,(old,new) in enumerate(zip(old_baselines,corrected_baselines)):
                old_dashboard = [r for r in before if r.get('variant') == 'original' and 'model_attempt_id' not in r and r['id'] == old['id'] and r['benchmark'] == old['benchmark']]
                new_dashboard = [r for r in after if r.get('variant') == 'original' and 'model_attempt_id' not in r and r['id'] == new['id'] and r['benchmark'] == new['benchmark']]
                if old_dashboard != [old] or new_dashboard != [new]:
                    errors.append(f'Baseline/dashboard redundant evidence mismatch: {index}')
                if any(old.get(key) != new.get(key) for key in set(old)|set(new) if key not in modified):
                    errors.append(f'Immutable baseline evidence changed: {index}')
                if new.get('source_verification') != old['verification'] or new.get('source_contract_hash') != old['task_contract_hash'] or new.get('source_classification') != old['classification']:
                    errors.append(f'Baseline source binding differs: {index}')
                if classify(new['replay'],new['verification'],new['variant']) != (new['executable'],new['classification'],new['mutation_validity']):
                    errors.append(f'Baseline corrected classification differs: {index}')
                if digest(task_map[(new['benchmark'],new['task_id'])]['contract']) != new['task_contract_hash']:
                    errors.append(f'Baseline corrected contract hash differs: {index}')
        if (source/'inventory.json').exists() and _json(source/'inventory.json') != _json(root/'inventory.json'):
            errors.append('Frozen inventory denominator changed')
        expected = _make_summary(after,_json(root/'inventory.json'),tasks,_json(root/'config.json'),model,corrected_baselines,derived_model_rows if model else None)
        if expected != _json(root/'summary.json'):
            errors.append('Corrected summary mismatch')
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        errors.append(f'Malformed rescore evidence: {type(exc).__name__}: {exc}')
    return {'passed':not errors,'errors':errors,'scope':'Immutable-source binding, corrected classification and metrics audit; not independent verifier correctness or repaired model feedback.'}
