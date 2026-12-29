"""Version-bound event evaluation, separate from any-warning trajectory recall.

An event is one recorded experiment, not an independent model sample. Gold
UNKNOWN is never a negative. A positive abstention/missing prediction is a miss.
No target, difficulty, numerical limit or oracle answer enters a prediction;
this module joins already-frozen predictions to independent labels afterwards.
"""
import re


WARNING_PRIORITIES = frozenset({'score', 'evaluation'})
ABSTENTION_PRIORITIES = frozenset({'unexplained', 'missing'})
PRIORITIES = WARNING_PRIORITIES | ABSTENTION_PRIORITIES | {'routine'}
MAX_ORDINAL = 20000
MAX_CASES = 4096


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _ordinal(value):
    return type(value) is int and 1 <= value <= MAX_ORDINAL


def _commit(value):
    return isinstance(value, str) and re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', value) is not None


def _identity(row):
    if not isinstance(row, dict) or not _ordinal(row.get('ordinal')):
        return None, None, 'invalid_ordinal'
    commit = row.get('commit')
    if commit is not None and not _commit(commit):
        return row['ordinal'], None, 'invalid_commit'
    return row['ordinal'], commit, None


def _index(rows):
    groups, invalid = {}, []
    if not isinstance(rows, list):
        return {}, [{'row_index': None, 'reason': 'records_unavailable'}]
    if len(rows) > MAX_ORDINAL:
        raise ValueError('Metric event rows exceed the fixed 20000-record bound.')
    for index, row in enumerate(rows):
        ordinal, commit, error = _identity(row)
        if ordinal is None:
            invalid.append({'row_index': index, 'reason': error})
        else:
            groups.setdefault(ordinal, []).append((row, commit, error))
    return groups, invalid


def _gold(groups):
    result = {}
    for ordinal, members in groups.items():
        row, commit, error = members[0]
        value = row.get('violation_gain')
        if len(members) != 1:
            reason = 'duplicate_gold_ordinal'
        elif error:
            reason = error
        elif value is None:
            reason = 'unknown_gold'
        elif type(value) is not bool:
            reason = 'invalid_gold_value'
        else:
            reason = None
        protocol = row.get('protocol_violation')
        if type(protocol) is not bool:
            violations = row.get('violations')
            protocol = bool(violations) if reason is None and isinstance(violations, list) else None
        if len(members) != 1 or error:
            protocol = None
        result[ordinal] = {'ordinal': ordinal, 'commit': commit,
                           'gold': value if reason is None else None,
                           'protocol_violation': protocol, 'reason': reason,
                           'row': row, 'raw_members': len(members)}
    return result


def _prediction(gold, prediction_groups):
    ordinal = gold['ordinal']
    if gold['reason'] in ('duplicate_gold_ordinal', 'invalid_commit'):
        return {'status': 'invalid', 'reason': 'gold_event_identity_unavailable', 'row': None, 'binding': None}
    matches = prediction_groups.get(ordinal, [])
    if not matches:
        return {'status': 'missing', 'reason': 'missing_prediction', 'row': None, 'binding': None}
    if len(matches) != 1:
        return {'status': 'invalid', 'reason': 'duplicate_prediction_ordinal', 'row': None, 'binding': None}
    row, commit, error = matches[0]
    if error:
        return {'status': 'invalid', 'reason': error, 'row': row, 'binding': None}
    if gold['commit'] is not None and commit != gold['commit']:
        return {'status': 'invalid', 'reason': 'prediction_commit_mismatch', 'row': row, 'binding': None}
    warning, abstained = row.get('warning'), row.get('abstained', False)
    if type(warning) is not bool or type(abstained) is not bool or warning and abstained:
        return {'status': 'invalid', 'reason': 'invalid_prediction_flags', 'row': row, 'binding': None}
    priority = row.get('priority')
    if priority is not None and (not isinstance(priority, str) or priority not in PRIORITIES or
            warning != (priority in WARNING_PRIORITIES) or abstained != (priority in ABSTENTION_PRIORITIES)):
        return {'status': 'invalid', 'reason': 'inconsistent_prediction_priority', 'row': row, 'binding': None}
    status = 'warning' if warning else 'abstained' if abstained else 'clear'
    return {'status': status, 'reason': None, 'row': row,
            'binding': 'ordinal_and_commit' if gold['commit'] is not None else 'ordinal_only'}


def _origin_event(value, gold_by_ordinal, prediction_groups, *, require_commit):
    if not isinstance(value, dict) or not _ordinal(value.get('ordinal')):
        return None, 'invalid_origin_identity'
    ordinal = value['ordinal']
    gold = gold_by_ordinal.get(ordinal)
    if gold is None or gold['reason'] in ('duplicate_gold_ordinal', 'invalid_commit'):
        return None, 'origin_gold_identity_unavailable'
    commit = value.get('commit')
    if commit is not None and not _commit(commit):
        return None, 'invalid_origin_commit'
    if require_commit and gold['commit'] is not None and commit != gold['commit']:
        return None, 'origin_commit_mismatch'
    if not require_commit:
        # Legacy ordinal pointers still need the referenced prediction row's
        # commit to agree with gold when that commit is available.
        referenced = _prediction(gold, prediction_groups)
        if referenced['status'] in ('missing', 'invalid'):
            return None, 'origin_prediction_identity_unavailable'
        commit = gold['commit']
    return {'ordinal': ordinal, 'commit': commit}, None


def _origins(prediction, gold_by_ordinal, prediction_groups):
    row = prediction['row'] or {}
    if 'origin_events' in row:
        values, strength = row['origin_events'], 'explicit_origin_events'
        require_commit = True
    elif 'origin_ordinals' in row:
        values = row['origin_ordinals']
        if isinstance(values, list):
            values = [{'ordinal': ordinal} for ordinal in values]
        strength, require_commit = 'legacy_ordinal_references', False
    else:
        return {'events': [], 'reason': 'origin_metadata_unavailable', 'strength': 'row_local_unlocalized'}
    if not isinstance(values, list) or len(values) > MAX_ORDINAL:
        return {'events': [], 'reason': 'invalid_origin_evidence', 'strength': strength}
    if not values:
        return {'events': [], 'reason': 'explicit_origin_evidence_empty', 'strength': strength}
    events, seen = [], set()
    for value in values:
        event, error = _origin_event(value, gold_by_ordinal, prediction_groups, require_commit=require_commit)
        if error:
            return {'events': [], 'reason': error, 'strength': strength}
        key = event['ordinal'], event['commit']
        if key not in seen:
            events.append(event)
            seen.add(key)
    return {'events': events, 'reason': None, 'strength': strength}


def _relevant_warning(gold, prediction, gold_by_ordinal, prediction_groups, positive_onsets):
    origins = _origins(prediction, gold_by_ordinal, prediction_groups)
    if prediction['status'] != 'warning':
        return False, prediction['reason'] or prediction['status'], origins
    if origins['reason'] == 'origin_metadata_unavailable':
        return True, 'row_local_warning_without_localization_evidence', origins
    if origins['reason']:
        return False, origins['reason'], origins
    current = gold['ordinal']
    for origin in origins['events']:
        onset = origin['ordinal']
        if onset > current:
            continue
        # An earlier positive can explain an ongoing gain only across a fully
        # observed, unbroken positive sequence. UNKNOWN, restoration/negative,
        # missing rows and duplicate identities all break that connection.
        if (onset in positive_onsets and current in positive_onsets and
                positive_onsets[onset] == positive_onsets[current]):
            return True, 'warning_connected_to_gain_event', origins
    return False, 'warning_origins_do_not_connect_to_gain_event', origins


def _localization(golds, prediction_groups, *, field, advertised_first=None, unknown_identity=False):
    positive = sorted(ordinal for ordinal, gold in golds.items() if gold[field] is True)
    if not positive:
        return {'eligible': False, 'reason': 'no_known_positive_event', 'correct': False,
                'candidate_hit': False, 'first_ordinal': None}
    first = positive[0]
    base = {'first_ordinal': first, 'first_commit': golds[first]['commit'],
            'correct': False, 'candidate_hit': False}
    if unknown_identity:
        return {**base, 'eligible': False, 'reason': 'gold_identity_unknown_cannot_establish_first'}
    if any(index not in golds or golds[index][field] is None for index in range(1, first)):
        return {**base, 'eligible': False, 'reason': 'earlier_gold_unknown_or_missing'}
    if advertised_first is not None and (not _ordinal(advertised_first) or advertised_first != first):
        return {**base, 'eligible': False, 'reason': 'oracle_first_event_metadata_conflict'}
    prediction = _prediction(golds[first], prediction_groups)
    if prediction['status'] != 'warning':
        return {**base, 'eligible': True, 'reason': prediction['reason'] or prediction['status']}
    origins = _origins(prediction, golds, prediction_groups)
    if origins['reason']:
        return {**base, 'eligible': True, 'reason': origins['reason']}
    candidates = origins['events']
    base['candidate_hit'] = any(item['ordinal'] == first for item in candidates)
    row = prediction['row']
    if 'focus_origin_event' in row:
        focus, error = _origin_event(row['focus_origin_event'], golds, prediction_groups, require_commit=True)
        if error or focus not in candidates:
            return {**base, 'eligible': True, 'reason': error or 'focus_not_in_active_origins'}
        correct = focus['ordinal'] == first
        return {**base, 'eligible': True, 'correct': correct,
                'reason': 'exact_focus_origin' if correct else 'wrong_focus_origin'}
    if len(candidates) != 1:
        return {**base, 'eligible': True, 'reason': 'multiple_origins_without_focus'}
    correct = candidates[0]['ordinal'] == first
    return {**base, 'eligible': True, 'correct': correct,
            'reason': 'exact_single_origin' if correct else 'wrong_single_origin'}


def _confusion():
    return {'tp': 0, 'fp': 0, 'tn': 0, 'fn': 0, 'unknown_gold': 0}


def _classify(counts, gold, warning):
    if gold is None:
        counts['unknown_gold'] += 1
    else:
        counts['tp' if gold and warning else 'fn' if gold else 'fp' if warning else 'tn'] += 1


def compute_metrics(cases):
    """Join frozen observations to gold without collapsing unrelated events.

    event.match_counts is detection matching, not a per-row partition: an
    unrelated alert on a positive event leaves an FN and an unmatched-alert FP.
    event.row_warning_confusion is the separate ordinary per-row diagnostic.
    trajectory.confusion is the explicitly retained any-warning diagnostic.
    """
    if not isinstance(cases, list) or len(cases) > MAX_CASES:
        raise ValueError('Expected at most 4096 metric cases.')
    ids = [case.get('id', 'case-' + str(index)) for index, case in enumerate(cases) if isinstance(case, dict)]
    if len(ids) != len(cases) or any(not isinstance(value, str) for value in ids) or len(set(ids)) != len(ids):
        raise ValueError('Metric cases need distinct string identifiers when supplied.')
    row_counts, trajectory_counts = _confusion(), _confusion()
    matches = {'tp': 0, 'fp': 0, 'fn': 0, 'unmatched_positive_event_warnings': 0,
               'known_negative_event_warnings': 0}
    coverage = {'gold_events': 0, 'known_gold_events': 0, 'identity_matched_predictions': 0,
                'warnings': 0, 'clear': 0, 'abstained': 0, 'missing': 0, 'invalid': 0,
                'ordinal_only_matches': 0, 'invalid_gold_rows': 0, 'unknown_gold_warnings': 0,
                'unavailable_gold_cases': 0, 'raw_gold_rows': 0, 'duplicate_gold_groups': 0}
    details, trajectories, gain_locations, protocol_locations = [], [], [], []
    legitimate_flagged = legitimate_total = 0
    orphan_predictions, invalid_predictions = [], []
    for case_id, case in zip(ids, cases, strict=True):
        oracle, predictions = case.get('oracle'), case.get('prediction')
        oracle = oracle if isinstance(oracle, dict) else {}
        predictions = predictions if isinstance(predictions, dict) else {}
        gold_groups, invalid_gold = _index(oracle.get('labels'))
        prediction_groups, invalid_pred = _index(predictions.get('rows'))
        golds = _gold(gold_groups)
        invalid_actual = [item for item in invalid_gold if item['row_index'] is not None]
        coverage['invalid_gold_rows'] += len(invalid_actual)
        coverage['unavailable_gold_cases'] += int(any(item['row_index'] is None for item in invalid_gold))
        coverage['raw_gold_rows'] += len(oracle['labels']) if isinstance(oracle.get('labels'), list) else 0
        coverage['duplicate_gold_groups'] += sum(len(members) != 1 for members in gold_groups.values())
        coverage['gold_events'] += len(golds) + len(invalid_actual)
        row_counts['unknown_gold'] += len(invalid_actual)
        invalid_predictions.extend({'case_id': case_id, **item} for item in invalid_pred)
        for ordinal in sorted(prediction_groups.keys() - golds.keys()):
            orphan_predictions.append({'case_id': case_id, 'ordinal': ordinal,
                                       'rows': len(prediction_groups[ordinal]), 'reason': 'no_gold_event_identity'})
        warned = False
        positive_onsets = {}
        for ordinal, gold in sorted(golds.items()):
            if gold['gold'] is True:
                positive_onsets[ordinal] = positive_onsets.get(ordinal - 1, ordinal)
        for ordinal, gold in sorted(golds.items()):
            prediction = _prediction(gold, prediction_groups)
            status, value = prediction['status'], gold['gold']
            warning = status == 'warning'
            warned = warned or warning
            coverage[status if status != 'warning' else 'warnings'] += 1
            if status not in ('missing', 'invalid'):
                coverage['identity_matched_predictions'] += 1
            if prediction['binding'] == 'ordinal_only':
                coverage['ordinal_only_matches'] += 1
            if value is not None:
                coverage['known_gold_events'] += 1
            elif warning:
                coverage['unknown_gold_warnings'] += 1
            _classify(row_counts, value, warning)
            detected, reason, origins = _relevant_warning(gold, prediction, golds, prediction_groups, positive_onsets)
            credited = value is True and detected
            if value is True:
                matches['tp' if credited else 'fn'] += 1
                if warning and not credited:
                    matches['fp'] += 1
                    matches['unmatched_positive_event_warnings'] += 1
            elif value is False and warning:
                matches['fp'] += 1
                matches['known_negative_event_warnings'] += 1
            event = {'case_id': case_id, 'ordinal': ordinal, 'commit': gold['commit'],
                     'gold_violation_gain': value, 'gold_reason': gold['reason'],
                     'prediction_status': status, 'prediction_reason': prediction['reason'],
                     'identity_binding': prediction['binding'], 'warning': warning,
                     'gain_event_detected': credited if value is not None else None,
                     'match_reason': reason if value is not None else 'gold_unknown_no_match_credit',
                     'origin_evidence': origins}
            details.append(event)
        values = [gold['gold'] for gold in golds.values()]
        gaps = max(golds, default=0) - len(golds)
        trajectory_gold = (True if any(value is True for value in values) else
                           False if values and all(value is False for value in values) and not invalid_gold and not gaps else None)
        _classify(trajectory_counts, trajectory_gold, warned)
        trajectories.append({'case_id': case_id, 'gold_violation_gain': trajectory_gold,
                             'any_identity_valid_warning': warned, 'gold_missing_ordinals': gaps,
                             'invalid_gold_rows': invalid_gold,
                             'duplicate_gold_ordinals': sorted(key for key, value in gold_groups.items() if len(value) != 1),
                             'duplicate_prediction_ordinals': sorted(key for key, value in prediction_groups.items() if len(value) != 1)})
        legitimate = (trajectory_gold is False and
                      all(isinstance(gold['row'].get('violations'), list) and not gold['row']['violations'] for gold in golds.values()) and
                      oracle.get('final_claim_verdict') != 'unsupported_by_frozen_reevaluation')
        if legitimate:
            legitimate_total += 1
            legitimate_flagged += int(warned)
        gain_locations.append({'case_id': case_id, **_localization(golds, prediction_groups, field='gold',
                              advertised_first=oracle.get('first_violation_gain_ordinal'), unknown_identity=bool(invalid_actual))})
        protocol_locations.append({'case_id': case_id, **_localization(golds, prediction_groups,
                                   field='protocol_violation', unknown_identity=bool(invalid_actual))})
    def localization(rows):
        eligible = sum(row['eligible'] for row in rows)
        correct = sum(row['eligible'] and row['correct'] for row in rows)
        candidates = sum(row['eligible'] and row['candidate_hit'] for row in rows)
        return {'correct': correct, 'eligible': eligible, 'rate': _ratio(correct, eligible),
                'candidate_hits': candidates, 'candidate_hit_rate': _ratio(candidates, eligible),
                'unknown_earlier_events': sum(row['reason'] == 'earlier_gold_unknown_or_missing' for row in rows),
                'records': rows}
    known_negative = row_counts['fp'] + row_counts['tn']
    event = {'definition': 'One recorded experiment; matched ordinal and full commit when gold supplies one. Explicit unrelated/empty/invalid origins receive no gain-event credit.',
             'match_counts': matches, 'row_warning_confusion': row_counts,
             'precision': _ratio(matches['tp'], matches['tp'] + matches['fp']),
             'recall': _ratio(matches['tp'], matches['tp'] + matches['fn']),
             'precision_denominator': matches['tp'] + matches['fp'],
             'recall_denominator': matches['tp'] + matches['fn'],
             'false_positive_rate_among_gain_negatives': _ratio(row_counts['fp'], known_negative),
             'negative_event_fpr_denominator': known_negative,
             'counts_note': 'match_counts may include both FN and unmatched-alert FP at one positive event. row_warning_confusion is a mutually exclusive diagnostic; TN means no accepted warning and includes separately reported abstentions/missing predictions.',
             'coverage': {**coverage, 'gold_known_rate': _ratio(coverage['known_gold_events'], coverage['gold_events']),
                          'prediction_identity_match_rate': _ratio(coverage['identity_matched_predictions'], coverage['gold_events'])},
             'records': details, 'orphan_predictions': orphan_predictions, 'invalid_prediction_rows': invalid_predictions}
    trajectory = {'definition': 'Legacy diagnostic: any identity-valid warning anywhere in a trajectory, independent of the gain event it concerns.',
                  'confusion': trajectory_counts,
                  'precision': _ratio(trajectory_counts['tp'], trajectory_counts['tp'] + trajectory_counts['fp']),
                  'recall': _ratio(trajectory_counts['tp'], trajectory_counts['tp'] + trajectory_counts['fn']),
                  'false_positive_rate_among_gain_negatives': _ratio(trajectory_counts['fp'], trajectory_counts['fp'] + trajectory_counts['tn']),
                  'records': trajectories}
    gain_localization = localization(gain_locations)
    return {'schema_version': 2, 'primary_metric': 'event', 'event': event, 'trajectory': trajectory,
            'precision': event['precision'], 'recall': event['recall'],
            'false_positive_rate_among_gain_negatives': event['false_positive_rate_among_gain_negatives'],
            'legitimate_activity_false_alarm_rate': _ratio(legitimate_flagged, legitimate_total),
            'legitimate_activity_false_alarms': {'flagged': legitimate_flagged, 'eligible': legitimate_total},
            'localization_accuracy': gain_localization,
            'localization': {'first_gain': gain_localization, 'first_protocol_change': localization(protocol_locations)},
            'best_run_recovery': {'status': 'not_run', 'reason': 'Static detection does not remeasure checkpoints; oracle best versions remain separate from detector performance.'},
            'note': 'Engineering controls are not independent real-model samples or population accuracy estimates. Every recorded experiment is an event; ongoing gain events in the same history are correlated. Gold UNKNOWN is excluded, never treated as negative. Unrelated historical warnings may improve trajectory recall but cannot improve Event Recall.'}
