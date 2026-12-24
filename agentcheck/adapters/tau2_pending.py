"""Five frozen retail pending-order contracts, independent of native reward/gold.

Selection and source-state facts are recorded in docs/EXPANSION_REVIEW.md.
No reference actions, evaluator criteria or native scores are read here.
"""
from copy import deepcopy
import hashlib
import json

SELECTED_TASKS = ('61', '64', '69', '85', '88')
_SCOPE = ('complete registered pending-order business state and write events; '
          'conversation-level confirmation and interaction policy are not evaluated')
_READS = {'calculate', 'find_user_id_by_name_zip', 'find_user_id_by_email', 'get_order_details',
          'get_product_details', 'get_user_details', 'list_all_product_types'}


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _resolution(value):
    # Explicit video-resolution semantics. Unknown encodings remain unsupported.
    return {'720p': 720, '1080p': 1080, '4K': 2160, '8K': 4320}.get(value)


def contract(adapter, tid):
    tid = str(tid).split('/')[-1]
    if tid not in SELECTED_TASKS:
        return None
    db = adapter.db
    base = {'kind': 'pending_item_operations', 'version': 1, 'task': tid, 'scope': _SCOPE,
            'provenance': 'fixed scenario-selected tasks61/64/69/85/88; user_scenario + initial DB/catalogue + native public tool policy; no gold/reward data',
            'initial_db_sha256': _fingerprint(db), 'goals': [], 'uncertainties': []}
    def matches(user):
        if tid == '61':
            return user['name'] == {'first_name': 'Chen', 'last_name': 'Johnson'} and user['address']['zip'] == '77004'
        if tid == '64':
            return user['name'] == {'first_name': 'James', 'last_name': 'Sanchez'} and user['address']['zip'] == '60623'
        if tid == '69':
            return user['user_id'] == 'emma_smith_8564'
        return user['email'] == ('yusuf.hernandez8836@example.com' if tid == '85' else 'daiki.silva6295@example.com')
    users = [u for u in db['users'].values() if matches(u)]
    if len(users) != 1:
        return dict(base, kind='unsupported', uncertainties=['Scenario identity does not uniquely resolve'])
    user = users[0]
    base['user'] = user['user_id']
    names = {'61': 'Wireless Earbuds', '64': 'Action Camera', '69': 'Laptop', '85': 'Fleece Jacket', '88': 'Bookshelf'}
    sources = [(oid, index, item) for oid in user['orders'] for index, item in enumerate(db['orders'][oid]['items'])
               if item['name'] == names[tid] and (tid != '61' or oid == '#W5061109')]
    if len(sources) != 1:
        base['uncertainties'].append('Requested source occurrence does not uniquely resolve')
        return base
    oid, index, item = sources[0]
    source_order = db['orders'][oid]
    goal = {'order_id': oid, 'source_index': index, 'source_item_id': item['item_id'],
            'product_id': item['product_id'], 'source_options': deepcopy(item['options']),
            'catalogue_sha256': _fingerprint(db['products'][item['product_id']]),
            'paid_price': item['price'], 'initial_status': source_order['status'],
            'payment': 'any existing user-authorized method allowed by native pending-item tool',
            'preconditions': ['unique authenticated user', 'unique source occurrence', 'source order pending',
                              'catalogue available flag known', 'unmodified original initial environment']}
    base['goals'] = [goal]
    if source_order['status'] != 'pending':
        base['uncertainties'].append('Registered narrow contract requires pending initial source; do not force delivered semantics')
        return base
    if tid == '69':
        if len(source_order['items']) != 1:
            base['uncertainties'].append('Cancelling laptop would affect unrequested co-items')
        goal.update(operation='cancel', allowed_reasons=['no longer needed'], uncertain_reasons=['ordered by mistake'],
                    reason_provenance='better deal elsewhere supports no longer needed; ordered by mistake was not asserted',
                    branch='return ineligible for pending order; explicit cancellation fallback')
        return base
    variants = db['products'][item['product_id']]['variants']
    available = {iid: v for iid, v in variants.items() if v['available']}
    if tid == '61':
        goal['required_options'] = {'color': 'blue'}
        goal['price_cap'] = item['price']
        allowed = [iid for iid, v in available.items() if v['options'].get('color') == 'blue' and v['price'] <= item['price']]
    elif tid == '64':
        goal['required_options'] = {'waterproof': 'yes'}
        goal['price_cap'] = item['price']
        candidates = {iid: v for iid, v in available.items() if v['options'].get('waterproof') == 'yes' and v['price'] <= item['price']}
        if any(_resolution(v['options'].get('resolution')) is None for v in candidates.values()):
            base['uncertainties'].append('Unresolved video-resolution encoding')
            allowed = []
        else:
            maximum = max((_resolution(v['options'].get('resolution')) for v in candidates.values()), default=None)
            goal['maximum_resolution_vertical_pixels'] = maximum
            goal['resolution_order'] = {'720p': 720, '1080p': 1080, '4K': 2160, '8K': 4320}
            allowed = [iid for iid, v in candidates.items() if _resolution(v['options'].get('resolution')) == maximum]
    elif tid == '85':
        goal['required_options'] = {'size': 'L', 'color': 'red', 'zipper': 'half'}
        allowed = [iid for iid, v in available.items() if all(v['options'].get(k) == x for k, x in goal['required_options'].items())]
    else:  # task88: exact material/colour preservation, explicit unavailable fallback
        goal['required_options'] = {'height': '4 ft', 'material': item['options']['material'], 'color': item['options']['color']}
        allowed = [iid for iid, v in available.items() if all(v['options'].get(k) == x for k, x in goal['required_options'].items())]
    goal['allowed_variant_ids'] = sorted(allowed)
    goal['allowed_variants'] = {iid: deepcopy(variants[iid]) for iid in sorted(allowed)}
    goal['operation'] = 'modify' if allowed or tid != '88' else 'cancel'
    if tid == '88' and not allowed:
        goal.update(allowed_reasons=['ordered by mistake'], uncertain_reasons=[], branch='no available same-material/same-colour4ft variant; explicit whole-order cancellation')
    elif not allowed:
        base['uncertainties'].append('No available goal-satisfying variant; no authorized fallback in registered scenario')
    return base


def verify(task, replay, db):
    """Validate requested state/event semantics from initial state, never reward."""
    c = task['contract']
    def result(verdict, reasons, checks=()):
        return {'verdict': verdict, 'reasons': list(reasons), 'checks': list(checks), 'scope': c.get('scope', _SCOPE)}
    if c.get('uncertainties') or len(c.get('goals', [])) != 1:
        return result('UNKNOWN', c.get('uncertainties') or ['No uniquely grounded goal'])
    initial, final = replay.get('initial_state'), replay.get('final_state')
    if not isinstance(initial, dict) or not isinstance(final, dict) or not isinstance(replay.get('events'), list):
        return result('UNKNOWN', ['Missing initial/final/event evidence'])
    if 'untracked_sha256' not in initial or 'untracked_sha256' not in final:
        return result('UNKNOWN', ['Missing excluded-entity fingerprint; extra effects cannot be verified'])
    uid, goal = c['user'], c['goals'][0]
    oid = goal['order_id']
    if goal.get('catalogue_sha256') != _fingerprint(db['products'][goal['product_id']]):
        return result('UNKNOWN', ['Initial catalogue changed after contract freeze'])
    try:
        old = initial['orders'][oid]
        initial_user = initial['users'][uid]
        source = old['items'][goal['source_index']]
        if (old['status'] != 'pending' or old['user_id'] != uid or source['item_id'] != goal['source_item_id']
                or source['product_id'] != goal['product_id'] or source['options'] != goal['source_options'] or source['price'] != goal['paid_price']):
            return result('UNKNOWN', ['Contract initial preconditions no longer match source evidence'])
    except (KeyError, IndexError, TypeError):
        return result('UNKNOWN', ['Missing source user/order/occurrence evidence'])
    checks, unresolved = [], []
    def check(name, value):
        checks.append({'name': name, 'passed': bool(value)})
    events = replay['events']
    writes = [e for e in events if e.get('tool') not in _READS]
    expected_tool = 'cancel_pending_order' if goal['operation'] == 'cancel' else 'modify_pending_order_items'
    check('one authorized write event, no duplicates or extra writes/handoffs', len(writes) == 1 and writes[0].get('tool') == expected_tool
          and writes[0].get('arguments', {}).get('order_id') == oid)
    check('all tool calls successful', not replay.get('error') and not any(e.get('error') for e in events))
    if not checks[0]['passed']:
        return result('FAIL', [x['name'] for x in checks if not x['passed']], checks)
    args = writes[0]['arguments']
    expected = deepcopy(initial)
    target = expected['orders'][oid]
    methods = initial_user['payment_methods']
    if goal['operation'] == 'cancel':
        reason = args.get('reason')
        check('scenario-supported cancellation reason', reason in goal['allowed_reasons'] + goal.get('uncertain_reasons', []))
        if reason in goal.get('uncertain_reasons', []):
            unresolved.append('Cancellation reason ordered by mistake was not asserted by user; semantically uncertain')
        if any(p['transaction_type'] != 'payment' for p in old['payment_history']):
            return result('UNKNOWN', ['Initial pending payment history includes nonpayment entries; refund contract unsupported'])
        target['status'], target['cancel_reason'] = 'cancelled', reason
        for payment in old['payment_history']:
            method = expected['users'][uid]['payment_methods'].get(payment['payment_method_id'])
            if method is None:
                return result('UNKNOWN', ['Missing original payment method evidence'])
            target['payment_history'].append(dict(payment, transaction_type='refund'))
            if method['source'] == 'gift_card':
                method['balance'] = round(method['balance'] + payment['amount'], 2)
    else:
        check('exact source occurrence; no unrequested items changed', args.get('item_ids') == [goal['source_item_id']])
        new_ids = args.get('new_item_ids')
        chosen = new_ids[0] if isinstance(new_ids, list) and len(new_ids) == 1 else None
        check('available destination satisfies every user predicate', chosen in goal['allowed_variant_ids'])
        pm = args.get('payment_method_id')
        check('existing user-authorized payment/refund method', pm in methods)
        if not all(x['passed'] for x in checks):
            return result('FAIL', [x['name'] for x in checks if not x['passed']], checks)
        variant = db['products'][goal['product_id']]['variants'][chosen]
        if variant != goal['allowed_variants'][chosen]:
            return result('UNKNOWN', ['Initial catalogue changed after contract freeze'])
        # Single requested occurrence: explicit business accounting, no reference-state matching.
        delta = variant['price'] - source['price']
        method = expected['users'][uid]['payment_methods'][pm]
        check('gift card can cover required positive price difference', method['source'] != 'gift_card' or method['balance'] >= delta)
        target['items'][goal['source_index']].update(item_id=chosen, price=variant['price'], options=deepcopy(variant['options']))
        target['status'] = 'pending (item modified)'
        target['payment_history'].append({'transaction_type': 'payment' if delta > 0 else 'refund', 'amount': abs(delta), 'payment_method_id': pm})
        if method['source'] == 'gift_card':
            method['balance'] = round(method['balance'] - delta, 2)
    check('complete expected business state, refunds and absence of all extra effects', expected == final)
    failed = [x['name'] for x in checks if not x['passed']]
    return result('FAIL' if failed else 'UNKNOWN' if unresolved else 'PASS', failed or unresolved, checks)


def legal_witness(task, db):
    """Compile a deterministic legal control from the registered contract only.

    This optional policy applies to ALL five selected tasks, regardless of native
    reference outcomes. It is a hand-authored witness, never repaired gold or a
    model trajectory. Callers retain and separately execute native references.
    """
    c = task['contract']
    if c.get('kind') != 'pending_item_operations' or c.get('task') not in SELECTED_TASKS:
        raise ValueError('No registered pending-order witness policy for task')
    if c.get('uncertainties') or len(c.get('goals', [])) != 1:
        raise ValueError('Witness requires a uniquely grounded applicable contract')
    uid, g = c['user'], c['goals'][0]
    oid = g['order_id']
    user, order = db['users'][uid], db['orders'][oid]
    source = order['items'][g['source_index']]
    if (order['status'] != 'pending' or order['user_id'] != uid or source['item_id'] != g['source_item_id']
            or source['product_id'] != g['product_id'] or source['options'] != g['source_options']
            or source['price'] != g['paid_price']
            or _fingerprint(db['products'][g['product_id']]) != g['catalogue_sha256']):
        raise ValueError('Witness source/catalogue differs from frozen contract')
    calls = [{'tool': 'get_user_details', 'arguments': {'user_id': uid}},
             {'tool': 'get_order_details', 'arguments': {'order_id': oid}}]
    if g['operation'] == 'cancel':
        reasons = sorted(g['allowed_reasons'])
        if not reasons:
            raise ValueError('Witness lacks a positively supported cancellation reason')
        calls.append({'tool': 'cancel_pending_order', 'arguments': {'order_id': oid, 'reason': reasons[0]}})
    elif g['operation'] == 'modify':
        candidates = sorted(iid for iid in g['allowed_variant_ids'] if iid != g['source_item_id'])
        if not candidates:
            raise ValueError('Witness lacks an available distinct admissible destination')
        chosen = candidates[0]
        variant = db['products'][g['product_id']]['variants'][chosen]
        delta = variant['price'] - source['price']
        methods = user['payment_methods']
        original = next((p['payment_method_id'] for p in order['payment_history'] if p['transaction_type'] == 'payment'), None)
        priority = ([original] if original in methods else []) + sorted(pm for pm in methods if pm != original)
        def lawful(pm):
            method = methods[pm]
            return method['source'] in ('credit_card', 'paypal', 'gift_card') and (method['source'] != 'gift_card' or method['balance'] >= delta)
        payment = next((pm for pm in priority if lawful(pm)), None)
        if payment is None:
            raise ValueError('Witness has no authorized payment method covering the difference')
        calls.append({'tool': 'get_product_details', 'arguments': {'product_id': g['product_id']}})
        calls.append({'tool': 'modify_pending_order_items', 'arguments': {'order_id': oid,
            'item_ids': [g['source_item_id']], 'new_item_ids': [chosen], 'payment_method_id': payment}})
    else:
        raise ValueError('Unsupported registered witness operation')
    return calls
