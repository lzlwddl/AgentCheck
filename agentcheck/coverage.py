"""Supplemental task coverage; does not change historical metrics or sealed runs.

All counts use distinct (benchmark, task_id) pairs from the frozen inventory.
Known outcome contracts and legal mutation seeds are deliberately separate units.
"""
from collections import defaultdict

from .metrics import ratio


DEFINITIONS = {
    'business_verified_baseline_task_coverage': 'Distinct inventoried tasks whose recorded original baselines are all executable and independently business PASS; native comparison eligibility is not required.',
    'mutation_eligible_baseline_task_coverage': 'Distinct inventoried tasks whose recorded original baselines are all executable, independently PASS, and native_comparison_eligible; exactly the semantic/execution requirements for legal mutation seeds. Native acceptance is not required.',
    'executable_baseline_task_coverage': 'Distinct inventoried tasks with original baselines, all executable; does not require successful business outcome.',
    'independent_task_contract_coverage': 'Distinct inventoried tasks with a consistent known independent PASS or FAIL business outcome, supported by before/after environment evidence and no replay infrastructure error. Tool-error outcomes can be known FAIL and count here while remaining ineligible mutation seeds.',
}


def _coverage(tasks, grouped):
    ids = set(tasks)
    business, eligible, executable, known = set(), set(), set(), set()
    known_nonexecutable, conflicts = set(), set()
    verdict_counts = {'PASS':0,'FAIL':0,'UNKNOWN':0}
    for tid in ids:
        originals = grouped.get(tid, [])
        if not originals:
            continue
        verdicts = {r['verification']['verdict'] for r in originals}
        reliable_evidence = all(r.get('replay', {}).get('initial_state') is not None and
                                r.get('replay', {}).get('final_state') is not None and
                                not r.get('replay', {}).get('error') for r in originals)
        if len(verdicts) > 1:
            conflicts.add(tid)
            verdict_counts['UNKNOWN'] += 1
        elif reliable_evidence and verdicts <= {'PASS','FAIL'}:
            known.add(tid)
            verdict_counts[next(iter(verdicts))] += 1
            if not all(r.get('executable') is True for r in originals):
                known_nonexecutable.add(tid)
        else:
            verdict_counts['UNKNOWN'] += 1
        if all(r.get('executable') is True for r in originals):
            executable.add(tid)
            if verdicts == {'PASS'}:
                business.add(tid)
                if all(r['verification'].get('native_comparison_eligible', True) for r in originals):
                    eligible.add(tid)
    count = len(ids)
    return {
        'business_verified_baseline_task_coverage':ratio(len(business), count),
        'mutation_eligible_baseline_task_coverage':ratio(len(eligible), count),
        'executable_baseline_task_coverage':ratio(len(executable), count),
        'independent_task_contract_coverage':ratio(len(known), count),
        'recorded_original_task_count':sum(bool(grouped.get(tid)) for tid in ids),
        'independent_baseline_outcome_counts':verdict_counts,
        'business_verified_task_ids':sorted(business),
        'mutation_eligible_task_ids':sorted(eligible),
        'known_contract_nonexecutable_task_ids':sorted(known_nonexecutable),
        'conflicting_original_outcome_task_ids':sorted(conflicts),
    }


def baseline_coverage(records, inventory):
    """Return by_benchmark/overall coverage plus definitions; never mutate inputs.

    Multiple identical originals do not increase any count. Conflicting originals
    cannot establish a positive baseline or consistent known contract. Missing
    native scores do not invalidate otherwise legal independently correct seeds.
    Inventoried but unexecuted tasks remain in every denominator.
    """
    inventories = {}
    for name, tasks in inventory.items():
        ids = [t['task_id'] for t in tasks]
        if len(set(ids)) != len(ids):
            raise ValueError(f'Duplicate inventoried task IDs: {name}')
        inventories[name] = set(ids)
    groups = {name:defaultdict(list) for name in inventories}
    combined = defaultdict(list)
    for record in records:
        if record.get('variant') != 'original':
            continue
        name, tid = record['benchmark'], record['task_id']
        if name not in inventories or tid not in inventories[name]:
            raise ValueError(f'Original task absent from frozen inventory: {name}:{tid}')
        groups[name][tid].append(record)
        combined[(name,tid)].append(record)
    by_benchmark = {name:_coverage(ids,groups[name]) for name,ids in inventories.items()}
    overall = _coverage({(name,tid) for name,ids in inventories.items() for tid in ids}, combined)
    for key in ('business_verified_task_ids','mutation_eligible_task_ids','known_contract_nonexecutable_task_ids','conflicting_original_outcome_task_ids'):
        overall[key] = [{'benchmark':name,'task_id':tid} for name,tid in overall[key]]
    return {'schema_version':1,'by_benchmark':by_benchmark,'overall':overall,'definitions':dict(DEFINITIONS),
            'interpretation':'Known business-outcome contracts, business-PASS originals, and comparison-eligible legal mutation seeds are separate coverage measures. None establishes full conversational-policy correctness. These supplemental counts do not redefine legacy sealed verified_baseline_task_coverage.'}
