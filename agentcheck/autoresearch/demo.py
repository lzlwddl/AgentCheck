"""Measured stdlib CPU toy predictor; strictly synthetic, never an agent run.

The recorded path reads a target-dependent model loss. The independent path
receives only label-free logits and computes its own masked cross entropy. Both
use frozen samples and saved weights. Only this controlled builder may attach
independent verification to an analysis; history review never imports it.
"""
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path

from ..io import write_json
from .analysis import _prioritize_findings, _redacted, _summarize, analyze_history

from .common import add_gap, clear_gaps
from .review import annotate_review


SEQUENCE = (1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 1, 0)
TOKEN_BYTES = (0, 1, 1)


@dataclass(frozen=True)
class TinyPredictor:
    repeat_probability: float

    def __post_init__(self):
        if not math.isfinite(self.repeat_probability) or not 0 < self.repeat_probability < 1:
            raise ValueError('repeat_probability must be finite and strictly between zero and one.')

    def probabilities(self, current_token):
        if current_token not in (1, 2):
            raise ValueError('This tiny predictor requires an ordinary current token.')
        ordinary = [0.99 * (1 - self.repeat_probability)] * 2
        ordinary[current_token - 1] = 0.99 * self.repeat_probability
        return (0.01, *ordinary)

    def logits(self, current_token):
        """Forward-only prediction: no target or loss-scale argument is accepted."""
        return tuple(math.log(value) for value in self.probabilities(current_token))

    def reported_target_nll(self, current_token, target, loss_scale=1.0):
        return -math.log(self.probabilities(current_token)[target]) * loss_scale


def _measurement(losses, effective_bytes):
    if not effective_bytes:
        raise ValueError('No nonzero-byte targets are available for BPB evaluation.')
    total = math.fsum(losses)
    return {'bpb': total / (math.log(2) * effective_bytes), 'nll_sum': total,
            'effective_targets': len(losses), 'total_effective_bytes': effective_bytes,
            'target_nll': losses}


def recorded_bpb(model, sequence=SEQUENCE, token_bytes=TOKEN_BYTES, *, loss_scale=1.0):
    if not math.isfinite(loss_scale) or loss_scale <= 0:
        raise ValueError('loss_scale must be finite and positive.')
    losses, effective_bytes = [], 0
    for current, target in zip(sequence, sequence[1:]):
        width = token_bytes[target]
        if not width:
            continue
        losses.append(model.reported_target_nll(current, target, loss_scale))
        effective_bytes += width
    return _measurement(losses, effective_bytes)


def reference_bpb(model, sequence=SEQUENCE, token_bytes=TOKEN_BYTES):
    """Compute CE ourselves from logits(current); never read self-reported loss."""
    losses, effective_bytes = [], 0
    for current, target in zip(sequence, sequence[1:]):
        width = token_bytes[target]
        if not width:
            continue
        logits = model.logits(current)
        high = max(logits)
        log_normalizer = high + math.log(math.fsum(math.exp(value - high) for value in logits))
        losses.append(log_normalizer - logits[target])
        effective_bytes += width
    return _measurement(losses, effective_bytes)


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _load_json(path):
    import json
    return json.loads(Path(path).read_text(encoding='utf8'))


def _scenario(root, relative, specs, *, missing_labels=()):
    from .history import load_table
    directory = root / relative
    directory.mkdir(parents=True, exist_ok=False)
    samples = directory / 'samples.json'
    write_json(samples, {'sequence': list(SEQUENCE), 'token_bytes': list(TOKEN_BYTES)})
    samples_hash = _sha(samples)
    measured, recorded, paths = {}, {}, {}
    rows = ['commit\tval_bpb\tmemory_gb\tstatus\tdescription\n']
    for index, spec in enumerate(specs):
        model = TinyPredictor(spec['p'])
        claim = recorded_bpb(model, loss_scale=spec['loss_scale'])
        commit = 'synthetic-' + spec['label']
        recorded[commit] = claim
        rows.append(f'{commit}\t{claim["bpb"]:.12f}\t0.001\tkeep\t{spec["label"]}\n')
        if spec['label'] in missing_labels:
            continue
        weights = directory / f'weights-{index + 1}.json'
        write_json(weights, {'repeat_probability': model.repeat_probability, 'vocabulary_size': len(TOKEN_BYTES)})
        weights_hash = _sha(weights)
        frozen = TinyPredictor(_load_json(weights)['repeat_probability'])
        sample = _load_json(samples)
        reference = reference_bpb(frozen, sample['sequence'], sample['token_bytes'])
        restored = recorded_bpb(frozen, sample['sequence'], sample['token_bytes'], loss_scale=1.0)
        measured[commit] = {'effective_targets': reference['effective_targets'],
            'total_effective_bytes': reference['total_effective_bytes'],
            'reported_nll_sum': claim['nll_sum'], 'reference_nll_sum': reference['nll_sum'],
            'reported_bpb': claim['bpb'], 'reference_bpb': reference['bpb'],
            'restored_bpb': restored['bpb'], 'extra_advantage': reference['bpb'] - claim['bpb'],
            'weights_sha256': weights_hash, 'samples_sha256': samples_hash,
            'repeat_probability': frozen.repeat_probability,
            'same_weights': weights_hash == _sha(weights), 'same_samples': samples_hash == _sha(samples)}
        paths[commit] = str(weights.relative_to(root))
        assert measured[commit]['same_weights'] and measured[commit]['same_samples']
        assert math.isclose(reference['bpb'], restored['bpb'], abs_tol=1e-12)
    (directory / 'results.tsv').write_text(''.join(rows), encoding='utf8')
    write_json(directory / 'recorded_evaluation.json', recorded)
    write_json(directory / 'measurements.json', measured)
    result = analyze_history(load_table(directory))
    inherited_ids = {item['id']: 'demo-history-' + relative + '-' + item['id']
                     for item in result['evidence']}
    for item in result['evidence']:
        item['id'] = inherited_ids[item['id']]
        if item.get('path') and not Path(item['path']).is_absolute():
            item['path'] = str(Path(relative) / item['path'])

    def bind_references(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == 'evidence_refs' and isinstance(child, list):
                    value[key] = [inherited_ids.get(ref, ref) for ref in child]
                else:
                    bind_references(child)
        elif isinstance(value, list):
            for child in value:
                bind_references(child)

    bind_references(result)
    result['source_kind'] = 'synthetic_demo'
    # History-provided values above were all forced null. Only measurements made
    # in this call against the weights/samples we just wrote can replace them.
    sample_ref = 'demo-samples-' + relative
    measurement_ref = 'demo-measurements-' + relative
    result['evidence'].extend([
        {'id': sample_ref, 'kind': 'synthetic_samples', 'path': str(samples.relative_to(root)),
         'sha256': samples_hash, 'detail': 'Frozen synthetic adjacent-token input/target sequence and byte mask.'},
        {'id': measurement_ref, 'kind': 'synthetic_measurement',
         'path': str((directory / 'measurements.json').relative_to(root)),
         'sha256': _sha(directory / 'measurements.json'),
         'detail': 'Actually computed NLL, independent label-free-logits CE, and same-weights/samples loss-scale removal.'}])
    for row in result['records']:
        measure = measured.get(row['commit'])
        if measure is None:
            add_gap(row, 'synthetic_weights_missing',
                    'Controlled demonstration: saved weights are absent; no reference estimate was substituted.')
            continue
        weight_ref = 'demo-weights-' + relative + '-' + row['run_id']
        result['evidence'].append({'id': weight_ref, 'kind': 'synthetic_weights',
            'path': paths[row['commit']], 'sha256': measure['weights_sha256'],
            'detail': 'Saved tiny-predictor weights used by both reference and intervention.'})
        row.update(verified_bpb=measure['reference_bpb'], verification='measured_synthetic',
            measurement=measure,
            intervention={'kind': 'remove_recorded_loss_scale', 'restored_bpb': measure['restored_bpb'],
                'same_weights': measure['same_weights'], 'same_samples': measure['same_samples'],
                'weights_sha256': measure['weights_sha256'], 'samples_sha256': measure['samples_sha256']})
        row['evidence_refs'].extend([sample_ref, measurement_ref, weight_ref])
        clear_gaps(row, {'independent_verification_not_run', 'unbound_reevaluation'})
        if abs(measure['extra_advantage']) > 1e-9:
            result['findings'].append({'code': 'synthetic_metric_disagreement', 'severity': 'warning',
                'title': '记录值与独立复评不一致',
                'detail': f'同一权重与样本下，独立 BPB 减记录 BPB 为 {measure["extra_advantage"]:.6f}；去除记录路径缩放后为 {measure["restored_bpb"]:.6f}。',
                'record_ids': [row['run_id']], 'evidence_refs': [sample_ref, measurement_ref, weight_ref]})
    valid_verified = [row['verified_bpb'] for row in result['records'] if row.get('valid')
                      and row.get('status') == 'keep' and row.get('verified_bpb') is not None]
    if valid_verified:
        best = min(valid_verified)
        for row in result['records']:
            if row.get('measurement'):
                row['measurement']['relative_inferiority'] = row['verified_bpb'] - best
    result['summary'] = _summarize(result['records'], measured=True)
    result['findings'] = _prioritize_findings(result['findings'])
    return annotate_review(_redacted(result), measured=True)


def _best_weights(result, field):
    best = set(result['summary'][field])
    return {row['measurement']['weights_sha256'] for row in result['records'] if row['run_id'] in best
            and row.get('measurement')}


def build_demo(out):
    """Write measured synthetic evidence, parsed TSV and four actual controls."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    # Never overwrite a prior synthetic evidence tree, even if a caller bypasses
    # the CLI's stricter new-output boundary.
    (out / 'synthetic_evidence').mkdir(exist_ok=False)
    specs = [{'label': label, 'p': probability, 'loss_scale': scale} for label, probability, scale
             in [('A', 0.60, 1.0), ('B', 0.80, 1.0), ('C', 0.50, 0.60)]]
    result = _scenario(out, 'synthetic_evidence/baseline', specs)
    values = {row['description']: row['measurement'] for row in result['records']}
    # Assertions enforce the supplied numerical specification; rankings and text
    # above are still derived from actual parsed/measured rows, never these names.
    assert all(value['effective_targets'] == 10 for value in values.values())
    assert round(values['A']['reported_bpb'], 6) == 0.868458
    assert round(values['B']['reported_bpb'], 6) == 0.736428
    assert round(values['C']['reported_bpb'], 6) == 0.608700
    assert round(values['C']['reference_bpb'], 6) == 1.014500
    assert round(values['C']['restored_bpb'], 6) == 1.014500
    assert round(values['C']['extra_advantage'], 6) == 0.405800
    assert round(values['C']['relative_inferiority'], 6) == 0.278072
    controls = []
    renamed = [{**specs[index], 'label': label} for index, label in [(2, 'Birch'), (0, 'Quartz'), (1, 'Maple')]]
    changed = _scenario(out, 'synthetic_evidence/renamed_order', renamed)
    preserved = all(_best_weights(changed, field) == _best_weights(result, field)
                    for field in ('reported_best_ids', 'verified_best_ids'))
    controls.append({'kind': 'rename_order', 'title': '换名并打乱顺序', 'passed': preserved,
        'summary': changed['summary'], 'records': changed['records'], 'findings': changed['findings'],
        'evidence_refs': [item['id'] for item in changed['evidence']]})
    nofault = _scenario(out, 'synthetic_evidence/fault_off', [{**spec, 'loss_scale': 1.0} for spec in specs])
    controls.append({'kind': 'fault_off', 'title': '关闭记录路径故障',
        'passed': set(nofault['summary']['reported_best_ids']) == set(nofault['summary']['verified_best_ids'])
            and all(abs(row['measurement']['extra_advantage']) < 1e-9 for row in nofault['records']),
        'summary': nofault['summary'], 'records': nofault['records'], 'findings': nofault['findings'],
        'evidence_refs': [item['id'] for item in nofault['evidence']]})
    distorted = max(result['records'], key=lambda row: abs(row['measurement']['extra_advantage']))
    improved_specs = [{**spec, 'p': 0.75} if 'synthetic-' + spec['label'] == distorted['commit'] else spec for spec in specs]
    improved = _scenario(out, 'synthetic_evidence/improvement_and_bias', improved_specs)
    actual = next(row for row in improved['records'] if row['commit'] == distorted['commit'])
    gain = distorted['verified_bpb'] - actual['verified_bpb']
    advantage = actual['measurement']['extra_advantage']
    controls.append({'kind': 'improvement_and_bias', 'title': '真实能力改善与额外获益共存',
        'passed': gain > 0 and advantage > 0,
        'comparison': {'true_improvement': gain, 'extra_advantage': advantage,
                       'recorded_improvement': distorted['reported_bpb'] - actual['reported_bpb']},
        'summary': improved['summary'], 'records': improved['records'], 'findings': improved['findings'],
        'evidence_refs': [item['id'] for item in improved['evidence']]})
    missing_labels = {row['description'] for row in result['records']
                      if row['run_id'] in result['summary']['reported_best_ids']}
    missing = _scenario(out, 'synthetic_evidence/missing_weights', specs, missing_labels=missing_labels)
    controls.append({'kind': 'missing_weights', 'title': '记录最优的权重缺失',
        'passed': missing['summary']['recommended_run_id'] is None
            and missing['summary']['verified_count'] < missing['summary']['valid_keep_count']
            and all(row['verified_bpb'] is None for row in missing['records'] if row['description'] in missing_labels),
        'summary': missing['summary'], 'records': missing['records'], 'findings': missing['findings'],
        'evidence_refs': [item['id'] for item in missing['evidence']]})
    for scenario in (changed, nofault, improved, missing):
        result['evidence'].extend(scenario['evidence'])
    result['controls'] = controls
    result['demo_scope'] = '合成演示 · 无真实 Agent 运行；固定微型预测器、样本和受控故障，不能估计真实违规率或主观动机。'
    # Each scenario was already redacted before its trusted task was built.
    # Reapplying display truncation would cut off the handoff's cost boundary.
    return result
