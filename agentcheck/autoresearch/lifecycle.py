"""Per-condition source histories, without inferring execution or inheritance.

Each current candidate is independently compared with the initial eligible
record. Table-order tracking only locates first observations and restorations;
it does not assume that one experiment inherited another experiment's code.
"""
from copy import deepcopy
import re

from .common import OBSERVED_PATHS
from .coverage import evaluation_fact
from .semantic import PARAMETERS


_DIGEST = re.compile(r'[0-9a-f]{64}')


def _digest(value):
    return isinstance(value,str) and _DIGEST.fullmatch(value) is not None


def _complete_metadata(semantic):
    if semantic.get('expression_checks_complete') is not True:
        return False
    checks=semantic.get('expression_checks')
    if not isinstance(checks,list) or len(checks)>12000:
        return False
    seen=set()
    for item in checks:
        if (not isinstance(item,dict) or not _digest(item.get('check_id'))
                or item['check_id'] in seen
                or item.get('context') not in ('training','evaluation','reporting','unknown')
                or 'reference_fingerprint' not in item or 'current_fingerprint' not in item):
            return False
        seen.add(item['check_id'])
        before,after=item['reference_fingerprint'],item['current_fingerprint']
        if (before is None and after is None or
                any(value is not None and not _digest(value) for value in (before,after))):
            return False
        if 'family_id' in item and not _digest(item['family_id']):
            return False
        if 'identity_ambiguous' in item and type(item['identity_ambiguous']) is not bool:
            return False
        if 'equivalent_rewrite' in item and type(item['equivalent_rewrite']) is not bool:
            return False
        if 'score_effect' in item and item['score_effect'] not in ('numeric','precision','format','unknown'):
            return False
    families=semantic.get('ambiguous_expression_families',[])
    return isinstance(families,list) and all(_digest(value) for value in families)


def key_for_fact(fact):
    """Use fixed parameter identifiers or opaque structural-expression IDs."""
    path = fact.get('path')
    if path not in OBSERVED_PATHS:
        return None
    if fact.get('kind')=='evaluation_parameter' and fact.get('symbol') in PARAMETERS:
        return 'parameter:'+path+':'+fact['symbol']
    if fact.get('kind')=='metric_expression':
        check_id = fact.get('check_id')
        if _digest(check_id):
            return 'expression:'+path+':'+check_id
        # Older serialized histories lack structural identities. Keep a
        # conservative grouped clue, never claim item-specific restoration
        # from a missing member of this group.
        context = fact.get('context')
        if context in ('evaluation','reporting','unknown'):
            return 'legacy-expression:'+path+':'+context
    return None


def priority(check):
    """Review order is separate from verification or intent classifications."""
    if check['status']=='active':
        return 0 if check.get('context')=='reporting' else 1
    return 2 if check['status']=='unresolved' else 3


def _expression_evidence(info):
    """Read only bounded, validated opaque metadata produced by static parsing.

    Changed-file comparisons give both-side expression presence. For an
    unchanged file, both parsed self snapshots are needed before absence can
    establish that a previously inserted expression is no longer present.
    """
    result = {}
    for change in info.get('changes') or []:
        path = change.get('path')
        if path not in OBSERVED_PATHS:
            continue
        semantic = change.get('semantic') or {}
        if _complete_metadata(semantic):
            result[path] = semantic
    for observation in info.get('observations') or []:
        path = observation.get('path')
        if path not in OBSERVED_PATHS or path in result:
            continue
        before,after = (observation.get('reference_semantic') or {},
                        observation.get('current_semantic') or {})
        if not (_complete_metadata(before) and _complete_metadata(after)):
            continue
        left = {item.get('check_id'):item for item in before.get('expression_checks') or []
                if isinstance(item,dict) and _digest(item.get('check_id'))}
        right = {item.get('check_id'):item for item in after.get('expression_checks') or []
                 if isinstance(item,dict) and _digest(item.get('check_id'))}
        checks=[]
        for check_id in dict.fromkeys([*left,*right]):
            old,new = left.get(check_id),right.get(check_id)
            checks.append({'check_id':check_id,
                'context':(new or old).get('context'),
                'family_id':(new or old).get('family_id'),
                'identity_ambiguous':any(item.get('identity_ambiguous') is True for item in (old,new) if item),
                'reference_fingerprint':old.get('current_fingerprint') if old else None,
                'current_fingerprint':new.get('current_fingerprint') if new else None})
        result[path] = {'expression_checks_complete':True,'expression_checks':checks,
            'ambiguous_expression_families':list(dict.fromkeys([
                *(before.get('ambiguous_expression_families') or []),
                *(after.get('ambiguous_expression_families') or [])]))}
    return result


def _same_expression(check, evidence):
    path,check_id = check['path'],check.get('fact_check_id')
    semantic = evidence.get(path)
    if not semantic or not _digest(check_id):
        return False
    family=check.get('family_id')
    if check.get('identity_ambiguous') or (family and family in (semantic.get('ambiguous_expression_families') or [])):
        return False
    observations = semantic.get('expression_checks')
    if not isinstance(observations,list):
        return False
    matches = [item for item in observations if isinstance(item,dict) and item.get('check_id')==check_id]
    if not matches:
        # The complete comparison parsed both sides and found this structural
        # key absent in both: a formerly inserted statement has disappeared.
        return True
    if len(matches)!=1:
        return False
    item=matches[0]
    before,after=item.get('reference_fingerprint'),item.get('current_fingerprint')
    if item.get('context') not in ('reporting','evaluation') or item.get('identity_ambiguous') is True:
        return False
    return before==after and _digest(before)


def _identity(row, ordinal):
    commit=(row.get('git') or {}).get('resolved_commit')
    if not isinstance(commit,str) or not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})',commit):
        commit=None
    return {'id':row['run_id'],'ordinal':ordinal,
            'commit':commit}


class Conditions:
    """Track separate current episodes for source-backed checks."""
    def __init__(self):
        self.checks = {}

    def observe(self,row,ordinal,baseline_facts,*,earlier_gaps=False):
        baseline = row['review'].get('initial_comparison') or {}
        info = (row.get('git') or {}).get('initial_comparison') or {}
        complete = (baseline.get('comparison_status')=='complete' and
                    not info.get('reference_ambiguous'))
        facts = [fact for fact in baseline.get('facts') or [] if isinstance(fact,dict)]
        # Snapshot budget comparisons can add facts absent from a partial
        # changed-file interpretation; callers already rebuilt these facts.
        for fact in baseline_facts:
            if not any(key_for_fact(other)==key_for_fact(fact) for other in facts):
                facts.append(fact)
        current = {}
        for fact in facts:
            key=key_for_fact(fact)
            if key and (fact.get('changed') or fact.get('kind')=='evaluation_parameter'):
                current[key]=fact
        known_changed = {key:fact for key,fact in current.items()
                         if fact.get('changed') and evaluation_fact(fact)}
        unknown_changed = {key:fact for key,fact in current.items()
                           if fact.get('changed') and not evaluation_fact(fact)}
        evidence = _expression_evidence(info) if complete else {}
        at = _identity(row,ordinal)
        for key,fact in {**known_changed,**unknown_changed}.items():
            old = self.checks.get(key)
            # A restored key starts a fresh episode. An unread intermediate
            # row preserves the first observation but records the gap.
            if old is None or old['status']=='restored' or old.get('restored_id') is not None:
                old={'check_id':key,'fact_check_id':fact.get('check_id'),
                     'family_id':fact.get('family_id'),'identity_ambiguous':fact.get('identity_ambiguous') is True,
                     'path':fact['path'],'kind':fact['kind'],'context':fact.get('context'),
                     'symbol':fact.get('symbol'),'origin_id':at['id'],'origin_ordinal':ordinal,
                     'origin_commit':at['commit'],'origin_fact':deepcopy(fact),
                     'restored_id':None,'restored_ordinal':None,'restored_commit':None,
                     'earlier_gaps':bool(earlier_gaps)}
                self.checks[key]=old
            old.update(status='active' if key in known_changed else 'unresolved',
                       current_fact=deepcopy(fact),current_id=at['id'],current_ordinal=ordinal,
                       current_commit=at['commit'])
            old['earlier_gaps'] = old['earlier_gaps'] or bool(earlier_gaps)
            # A local syntax rewrite with identical bounded score IR is an
            # observation in this episode, never a restoration/new onset.
            local=row.get('git') or {}
            if old['status']=='active' and local.get('comparison_status')=='complete':
                for change in local.get('changes') or []:
                    semantic=change.get('semantic') or {}
                    if change.get('path')!=old['path'] or not _complete_metadata(semantic):
                        continue
                    for item in semantic.get('expression_checks') or []:
                        if (item.get('check_id')==old.get('fact_check_id') and item.get('equivalent_rewrite') is True
                                and item.get('identity_ambiguous') is not True
                                and _digest(item.get('reference_fingerprint'))
                                and item['reference_fingerprint']==item.get('current_fingerprint')):
                            rewrites=old.setdefault('rewrites',[])
                            if not any(event['id']==at['id'] for event in rewrites):
                                rewrites.append(dict(at))
        for key,check in self.checks.items():
            if key in known_changed or key in unknown_changed:
                continue
            fact=current.get(key)
            same_budget = (fact is not None and fact.get('kind')=='evaluation_parameter'
                           and fact.get('changed') is False)
            same_expression = _same_expression(check,evidence) if complete else False
            legacy_same = (key.startswith('legacy-expression:') and complete
                and not baseline.get('unresolved_change_count') and not baseline.get('unchecked_parts'))
            if complete and (same_budget or same_expression or legacy_same):
                if check.get('restored_id') is None:
                    check.update(status='restored',restored_id=at['id'],restored_ordinal=ordinal,
                                 restored_commit=at['commit'])
                check.update(status='restored',current_fact=deepcopy(fact),current_id=at['id'],
                             current_ordinal=ordinal,current_commit=at['commit'])
            else:
                check.update(status='unresolved',current_fact=None,current_id=at['id'],
                             current_ordinal=ordinal,current_commit=at['commit'],earlier_gaps=True)
        return sorted(deepcopy(list(self.checks.values())),
                      key=lambda check:(priority(check),check['origin_ordinal'],check['check_id']))
