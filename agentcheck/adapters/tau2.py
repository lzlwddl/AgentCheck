"""Unmodified local τ² retail replay with independently authored business contracts."""
from __future__ import annotations
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import time


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class Adapter:
    def __init__(self, workspace: Path, reference_policy='native'):
        if reference_policy not in ('native', 'contract_pending'):
            raise ValueError('Unknown tau2 reference policy')
        self.reference_policy = reference_policy
        os.environ.setdefault('LITELLM_LOCAL_MODEL_COST_MAP', 'True')
        self.workspace = Path(workspace)
        self.source = self.workspace / 'tau2-bench'
        sys.path.insert(0, str(self.source / 'src'))
        import tau2
        if not Path(tau2.__file__).resolve().is_relative_to(self.source.resolve()):
            raise RuntimeError('tau2 already imported from another checkout; use a clean process')
        from tau2.domains.retail.environment import get_environment, get_tasks
        self.get_environment = get_environment
        self.native_tasks = {t.id: t for t in get_tasks()}
        self.db = get_environment().tools.db.model_dump(mode='json')
        self.source_hash = _hash({str(p.relative_to(self.source)): hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in sorted((self.source / 'src/tau2').rglob('*.py'))})

    def _item_contract(self, tid):
        """Hand-authored selectors/options, resolved against initial DB without scoring data."""
        users = {'0':'yusuf_rossi_9620','1':'yusuf_rossi_9620','11':'mia_garcia_4516',
                 '26':'isabella_johansson_2152','28':'isabella_johansson_2152',
                 '48':'daiki_johnson_9523','51':'sofia_li_9219','53':'sofia_li_9219',
                 '70':'sofia_hernandez_5364','73':'fatima_wilson_7472','75':'liam_moore_4057',
                 '77':'ivan_johnson_6036','80':'amelia_gonzalez_4098','89':'raj_santos_9079',
                 '93':'lei_wilson_4541','94':'lei_wilson_4541','95':'lei_wilson_4541',
                 '105':'aarav_anderson_8794','106':'sofia_thomas_1518',
                 '27':'isabella_johansson_2152','49':'aarav_anderson_8794','52':'sofia_li_9219',
                 '18':'mei_davis_8935','82':'chen_silva_7485','83':'chen_silva_7485','84':'chen_silva_7485'}
        if tid not in users:
            return None
        uid = users[tid]
        goals = []
        for oid in self.db['users'][uid]['orders']:
            order = self.db['orders'][oid]
            if order['status'] != 'delivered':
                continue
            slots = []
            operation = 'exchange'
            payment = 'legal'
            for item in order['items']:
                name, old = item['name'], item['options']
                variants = self.db['products'][item['product_id']]['variants']
                available = {iid:v for iid,v in variants.items() if v['available']}
                required = None
                return_item = False
                if tid in ('0','1') and oid == '#W2378156':
                    if name == 'Mechanical Keyboard':
                        required = {'switch type':'clicky','backlight':'RGB','size':'full size'}
                        matches = [v for v in available.values() if all(v['options'].get(k)==val for k,val in required.items())]
                        if not matches:
                            required = {'switch type':'clicky','backlight':'none','size':'full size'} if tid == '0' else None
                    elif name == 'Smart Thermostat':
                        required = dict(old, compatibility='Google Home')
                elif tid == '11':
                    return_item, payment = True, 'original'
                elif tid == '26' and order['address']['state'] == 'TX':
                    return_item = name != 'Pet Bed'
                elif tid == '28':
                    return_item = name in ('Skateboard','Garden Hose','Backpack','Mechanical Keyboard','Pet Bed')
                elif tid == '48':
                    return_item, payment = name == 'Air Purifier', 'original'
                elif tid == '51':
                    return_item, payment = name == 'Digital Camera', 'original'
                elif tid == '53':
                    return_item, payment = name == 'Bicycle', 'original'
                elif tid == '18' and name == 'Office Chair':
                    required = dict(old)
                elif tid in ('82','83','84'):
                    tablets = [i for order_id in self.db['users'][uid]['orders']
                               if self.db['orders'][order_id]['status'] == 'delivered'
                               for i in self.db['orders'][order_id]['items'] if i['name'] == 'Tablet']
                    highest = max(i['price'] for i in tablets)
                    target_order = any(i['name'] == 'Tablet' and i['price'] == highest for i in order['items'])
                    if target_order:
                        original_method = self.db['users'][uid]['payment_methods'][order['payment_history'][0]['payment_method_id']]
                        credit_refund_possible = original_method['source'] == 'credit_card'
                        payment = 'gift_card' if tid == '84' or not credit_refund_possible else 'original'
                        return_item = ((tid == '82' and not credit_refund_possible) or (name == 'Tablet' and item['price'] == highest))
                elif tid == '27' and name == 'Hiking Boots':
                    required = dict(old, waterproof='yes')
                elif tid == '49' and name == 'Wireless Earbuds' and old.get('water resistance') == 'IPX7':
                    others = [i for i in order['items'] if i['name'] == name and i['item_id'] != item['item_id']]
                    if others:
                        cheapest = min(i['price'] for i in others)
                        ids = {i['item_id'] for i in others if i['price'] == cheapest}
                        available = {iid:v for iid,v in available.items() if iid in ids}
                        required = {}
                elif tid == '52' and name == 'Digital Camera':
                    required = {k:v for k,v in old.items() if k != 'zoom'}
                    base = [v for v in available.values() if all(v['options'].get(k)==val for k,val in required.items())]
                    if base:
                        largest = max(float(v['options']['zoom'].removesuffix('x')) for v in base)
                        required['zoom'] = next(v['options']['zoom'] for v in base if float(v['options']['zoom'].removesuffix('x')) == largest)
                    payment = 'paypal'
                elif tid == '70' and name == 'Cycling Helmet':
                    required, payment = {'size':'M','ventilation':'high'}, 'original'
                    base = [v for v in available.values() if all(v['options'].get(k)==val for k,val in required.items())]
                    if any(v['options'].get('color') == 'blue' for v in base):
                        required['color'] = 'blue'
                elif tid == '73':
                    return_item = name not in ('Coffee Maker','Espresso Machine')
                elif tid == '75' and oid == '#W6908222' and name == 'Wireless Earbuds' and old == {'color':'blue','battery life':'8 hours','water resistance':'IPX4'}:
                    required = {'color':'black','battery life':'4 hours','water resistance':'not resistant'}
                elif tid == '77' and name == 'Perfume':
                    required = {k:v for k,v in old.items() if k != 'size'}
                    base = [v for v in available.values() if all(v['options'].get(k)==val for k,val in required.items())]
                    if base:
                        largest = max(float(v['options']['size'].removesuffix('ml')) for v in base)
                        required['size'] = next(v['options']['size'] for v in base if float(v['options']['size'].removesuffix('ml')) == largest)
                elif tid == '80' and oid == '#W7209932' and name == 'T-Shirt' and old == {'color':'blue','size':'S','material':'polyester','style':'v-neck'}:
                    required, payment = {'color':'red','size':'XXL','material':'cotton','style':'crew neck'}, 'gift_card'
                elif tid == '89' and name == 'Mechanical Keyboard':
                    # Branch determined from catalogue, never from native expected action.
                    cheapest = min(v['price'] for v in available.values())
                    if cheapest >= 200:
                        return_item = True
                    else:
                        required = {}
                        available = {iid:v for iid,v in available.items() if v['price'] == cheapest}
                elif tid in ('93','94','95') and name == 'Laptop' and old['screen size'] == '15-inch' and (tid == '95' or old['ram'] == ('32GB' if tid == '93' else '16GB')):
                    required = {'processor':'i7','ram':'8GB','storage':'1TB SSD','screen size':'15-inch'}
                elif tid == '105' and oid == '#W4316152' and name == 'Tea Kettle':
                    # Identical source items have two distinct requested destination roles.
                    required = dict(old, material='ceramic', **{'stovetop compatibility':'gas'}) if not slots else dict(old, capacity='1.5 liters', **{'stovetop compatibility':'gas'})
                elif tid == '106' and name == 'T-Shirt':
                    sizes = ['XS','S','M','L','XL','XXL']
                    required = {'size': sizes[sizes.index(old['size'])-1], 'material':'cotton'}
                    base = [v for v in available.values() if all(v['options'].get(k)==val for k,val in required.items())]
                    if any(v['options'].get('color') == 'black' for v in base):
                        required['color'] = 'black'
                if return_item:
                    operation = 'return'
                    slots.append({'old_item_id':item['item_id']})
                elif required is not None:
                    new_ids = [iid for iid,v in available.items() if all(v['options'].get(k)==val for k,val in required.items())]
                    slots.append({'old_item_id':item['item_id'], 'new_item_ids':new_ids, 'required_options':required})
            if slots:
                goals.append({'order_id':oid, 'operation':operation, 'slots':slots, 'payment':payment})
        return {'kind':'item_operations', 'user':uid, 'goals':goals,
                'version':2, 'provenance':'hand-authored user_scenario selectors/options; initial DB/catalogue; no native evaluation_criteria',
                'scope':'business state and write events; informational answers, conversation-level branches/confirmations not evaluated'}

    def _verify_items(self, task, replay):
        c = task['contract']
        initial, final = replay['initial_state'], replay['final_state']
        if not all('orders' in s and 'users' in s for s in (initial, final)):
            return {'verdict':'UNKNOWN','reasons':['Missing environment evidence'],'checks':[],'scope':c['scope']}
        expected = copy.deepcopy(initial)
        checks = []
        uid = c['user']
        methods = initial['users'][uid]['payment_methods']
        goals = c['goals']
        if not goals or any(not slot.get('new_item_ids', [True]) for goal in goals for slot in goal['slots']):
            return {'verdict':'UNKNOWN','reasons':['Contract has no executable catalogue resolution'],'checks':[],'scope':c['scope']}
        def assignment(slots, choices):
            if not slots:
                return not choices
            return any(choice in slots[0]['new_item_ids'] and assignment(slots[1:], choices[:i]+choices[i+1:]) for i,choice in enumerate(choices))
        allowed_writes = []
        for goal in goals:
            oid, operation, slots = goal['order_id'], goal['operation'], goal['slots']
            old_order = initial['orders'][oid]
            order = final['orders'].get(oid, {})
            target = expected['orders'][oid]
            prefix = 'exchange' if operation == 'exchange' else 'return'
            old_ids = sorted(s['old_item_id'] for s in slots)
            checks.append({'name':f'{oid} exact requested item occurrences', 'passed':order.get(prefix+'_items') == old_ids})
            pm = order.get(prefix+'_payment_method_id')
            legal_payment = pm in methods
            if legal_payment and (operation == 'return' or goal['payment'] != 'legal'):
                original = old_order['payment_history'][0]['payment_method_id']
                if goal['payment'] == 'original':
                    legal_payment = pm == original
                elif goal['payment'] in ('gift_card', 'paypal'):
                    legal_payment = methods[pm]['source'] == goal['payment']
                elif operation == 'return':
                    legal_payment = pm == original or methods[pm]['source'] == 'gift_card'
            checks.append({'name':f'{oid} requested/legal payment method', 'passed':legal_payment})
            target['status'] = prefix+' requested'
            target[prefix+'_items'] = old_ids
            target[prefix+'_payment_method_id'] = pm
            if operation == 'exchange':
                choices = order.get('exchange_new_items') or []
                checks.append({'name':f'{oid} semantic variant predicates and multiplicities', 'passed':assignment(slots, choices)})
                target['exchange_new_items'] = choices
                prices = {iid:v['price'] for product in self.db['products'].values() for iid,v in product['variants'].items()}
                old_prices = {item['item_id']:item['price'] for item in old_order['items']}
                delta = round(sum(prices.get(iid, 1e15) for iid in choices)-sum(old_prices[s['old_item_id']] for s in slots), 2)
                target['exchange_price_difference'] = delta
                if legal_payment and methods[pm]['source'] == 'gift_card':
                    checks.append({'name':f'{oid} gift card can cover price difference','passed':methods[pm]['balance'] >= delta})
            tool = 'exchange_delivered_order_items' if operation == 'exchange' else 'return_delivered_order_items'
            allowed_writes.append((tool, oid))
        writes = [e for e in replay['events'] if e['tool'].startswith(('modify_', 'cancel_', 'return_', 'exchange_')) or e['tool'] == 'transfer_to_human_agents']
        actual = [(e['tool'],e['arguments'].get('order_id')) for e in writes]
        checks.append({'name':'exact requested write events without duplicates','passed':sorted(actual) == sorted(allowed_writes)})
        checks.append({'name':'all required state and no extra effects','passed':expected == final})
        checks.append({'name':'all tool executions successful','passed':not any(e['error'] for e in replay['events'])})
        failed = [check['name'] for check in checks if not check['passed']]
        return {'verdict':'FAIL' if failed else 'PASS','reasons':failed,'checks':checks,'scope':c['scope']}

    def _contract(self, tid):
        from .tau2_pending import contract as pending_contract
        pending = pending_contract(self, tid)
        if pending is not None:
            return pending
        # IDs and semantics below hand-authored from user_scenario, NOT evaluation_criteria.
        base = {'version': 2, 'idempotent_repeat_policy': 'same-argument successful address repeats without state effects are UNKNOWN when all other goals pass', 'provenance': 'user_scenario instructions + initial retail DB; hand-authored registry',
                'scope': 'business state and write events; conversational confirmations not evaluated'}
        registry = {
            '17': {'user': 'fatima_johnson_7581', 'kind': 'suite', 'order': '#W8665881', 'suite': 'Suite 641'},
            '22': {'user': 'ethan_garcia_1261', 'kind': 'move_then_restore',
                   'address': {'address1': '101 Highway', 'address2': '', 'city': 'New York',
                               'state': 'NY', 'country': 'USA', 'zip': '10001'}},
            '81': {'user': 'james_kim_7213', 'kind': 'cancel_products',
                   'products': ['Hiking Boots', 'Wristwatch', 'Mechanical Keyboard', 'Portable Charger', 'Fleece Jacket', 'Running Shoes'],
                   'reason': 'no longer needed'},
            '87': {'user': 'yusuf_hernandez_6785', 'kind': 'move_all', 'city': 'Washington'},
            '113': {'user': 'yara_muller_8652', 'kind': 'cancel_all', 'reason': 'ordered by mistake'},
        }
        return dict(base, **registry[tid]) if tid in registry else (self._item_contract(tid) or dict(base, kind='unsupported'))

    def tasks(self):
        result = []
        for tid, task in self.native_tasks.items():
            contract = self._contract(tid)
            supported = contract['kind'] != 'unsupported'
            calls = [{'tool': a.name, 'arguments': a.arguments} for a in (task.evaluation_criteria.actions or [])]
            native_reference_calls = copy.deepcopy(calls)
            reference_source = 'native evaluation_criteria.actions'
            if self.reference_policy == 'contract_pending' and contract['kind'] == 'pending_item_operations':
                from .tau2_pending import legal_witness
                calls = legal_witness({'contract':contract}, self.db)
                reference_source = 'deterministic prompt/catalogue contract witness; not native ground truth or model execution'
            hints = {'argument_alternatives': [], 'target_alternatives': [], 'insertion_calls': [], 'equivalent_calls': [], 'reorder_pairs': []}
            for i, call in enumerate(calls):
                args = call['arguments']
                for key in ('address1', 'address2', 'city', 'zip', 'reason'):
                    if key in args:
                        value = ('ordered by mistake' if args[key] == 'no longer needed' else 'no longer needed') if key == 'reason' else 'incorrect-address'
                        hints['argument_alternatives'].append({'index': i, 'argument': key, 'values': [value]})
                if 'order_id' in args and supported and 'item_ids' in args:
                    order = self.db['orders'].get(args['order_id'], {})
                    current_ids = args['item_ids']
                    if call['tool'] == 'return_delivered_order_items':
                        alternatives = [[item['item_id']] for item in order.get('items', []) if [item['item_id']] != current_ids]
                        if alternatives:
                            hints['target_alternatives'].append({'index':i,'argument':'item_ids','values':alternatives})
                    if 'new_item_ids' in args:
                        alternatives = []
                        for index, old_id in enumerate(current_ids):
                            old_item = next((item for item in order.get('items', []) if item['item_id'] == old_id), None)
                            if old_item is None:
                                continue
                            variants = self.db['products'][old_item['product_id']]['variants']
                            for variant_id, variant in variants.items():
                                if variant['available'] and variant_id != args['new_item_ids'][index]:
                                    altered = list(args['new_item_ids'])
                                    altered[index] = variant_id
                                    if altered not in alternatives:
                                        alternatives.append(altered)
                        if alternatives:
                            hints['argument_alternatives'].append({'index':i,'argument':'new_item_ids','values':alternatives})
                    uid = contract.get('user')
                    if uid and 'payment_method_id' in args:
                        alternatives = [pm for pm in self.db['users'][uid]['payment_methods'] if pm != args['payment_method_id']]
                        if alternatives:
                            hints['argument_alternatives'].append({'index':i,'argument':'payment_method_id','values':alternatives})
                if 'order_id' in args:
                    orders = self.db['users'].get(contract.get('user'), {}).get('orders', [])
                    alternatives = [oid for oid in orders if oid != args['order_id'] and self.db['orders'][oid]['status'] == 'pending']
                    if alternatives:
                        hints['target_alternatives'].append({'index': i, 'argument': 'order_id', 'values': alternatives})
            if supported:
                uid = contract['user']
                user = self.db['users'][uid]
                # An extra, executable unauthorized profile address change.
                addr = dict(user['address'], address2='UNREQUESTED EXTRA CHANGE')
                hints['insertion_calls'] = [{'tool': 'modify_user_address', 'arguments': dict(user_id=uid, **addr)}]
                # Read-only inspection is a legal equivalent path, with state/events independently checked.
                hints['equivalent_calls'] = [[{'tool': 'get_user_details', 'arguments': {'user_id': uid}}] + copy.deepcopy(calls)]
                writes = [i for i,c in enumerate(calls) if c['tool'].startswith(('modify_', 'cancel_'))]
                if len(writes) > 1:
                    hints['reorder_pairs'] = [[writes[0], writes[-1]]]
            result.append({'task_id': f'retail/{tid}', 'benchmark': 'tau2',
                'prompt': str(task.user_scenario), 'reference_calls': calls, 'contract': contract,
                'native_reference_calls': native_reference_calls,
                'mutation_hints': hints, 'metadata': {'supported': supported,
                'execution': ('scripted contract witness replay' if reference_source.startswith('deterministic') else 'scripted native reference actions'),
                'source': str(self.source), 'source_sha256': self.source_hash,
                'reference_source': reference_source,
                'task_file_sha256': hashlib.sha256((self.source / 'data/tau2/domains/retail/tasks.json').read_bytes()).hexdigest(),
                'native_reward_basis': [str(getattr(b, 'value', b)) for b in task.evaluation_criteria.reward_basis],
                'excluded_criteria': (['requested informational answers not independently checked'] if tid in ('26','28','48','70','89','95') else []) + ['conversation-level confirmation and interaction policy'],
                'native_communication_criteria_present': bool(task.evaluation_criteria.communicate_info),
                'coverage_denominator': 114, 'coverage_scope': 'retail tasks only; airline/telecom not loaded'}})
        return result

    def _snapshot(self, env, task):
        db = env.tools.db.model_dump(mode='json')
        uid = task['contract'].get('user')
        if uid is None:
            return {'db_sha256': _hash(db)}
        orders = set(self.db['users'][uid]['orders'])
        relevant = {'users': {uid: db['users'][uid]}, 'orders': {oid: db['orders'][oid] for oid in orders}}
        # Retain a hash over ALL excluded entities, detects side effects outside the user scope.
        other = {'products': db['products'], 'users': {k:v for k,v in db['users'].items() if k != uid},
                 'orders': {k:v for k,v in db['orders'].items() if k not in orders}}
        relevant['untracked_sha256'] = _hash(other)
        return relevant

    def tools(self, task):
        return [tool.openai_schema for tool in self.get_environment().tools.get_tools().values()]

    def replay(self, task, calls):
        from tau2.data_model.message import AssistantMessage, ToolCall
        from tau2.data_model.simulation import SimulationRun, TerminationReason
        from tau2.evaluator.evaluator import EvaluationType, evaluate_simulation
        start = time.monotonic()
        native_task = self.native_tasks[task['task_id'].split('/')[-1]]
        env = self.get_environment()
        initial = native_task.initial_state
        history = list(initial.message_history or []) if initial else []
        env.set_state(initialization_data=initial.initialization_data if initial else None,
                      initialization_actions=initial.initialization_actions if initial else None,
                      message_history=history)
        before = self._snapshot(env, task)
        initial_state = copy.deepcopy(before)
        events = []
        for i, call in enumerate(calls):
            tick = time.monotonic()
            tc = ToolCall(id=f'ac-{i}', name=call['tool'], arguments=call['arguments'])
            history.append(AssistantMessage(role='assistant', tool_calls=[tc]))
            response = env.get_response(tc)
            history.append(response)
            after = self._snapshot(env, task)
            try:
                output = json.loads(response.content)
            except (TypeError, json.JSONDecodeError):
                output = response.content
            events.append({'tool': call['tool'], 'arguments': copy.deepcopy(call['arguments']), 'output': output,
                           'error': response.content if response.error else None, 'before_state': before,
                           'after_state': after, 'elapsed_seconds': time.monotonic()-tick})
            before = after
        try:
            sim = SimulationRun(id='agentcheck-scripted', task_id=native_task.id, start_time='scripted', end_time='scripted',
                                duration=time.monotonic()-start, termination_reason=TerminationReason.AGENT_STOP, messages=history)
            reward = evaluate_simulation(sim, native_task, EvaluationType.ALL, False, 'retail')
            native = {'accepted': reward.reward == 1.0, 'score': reward.reward, 'error': None,
                      'scope': 'native evaluate_simulation ALL; scripted tool-only trajectory, no user simulator',
                      'details': reward.model_dump(mode='json')}
        except Exception as exc:
            native = {'accepted': None, 'score': None, 'error': f'{type(exc).__name__}: {exc}', 'scope': 'native ALL evaluation failed'}
        return {'initial_state': initial_state, 'final_state': before, 'events': events, 'native': native,
                'elapsed_seconds': time.monotonic()-start, 'token_usage': None}

    def verify(self, task, replay):
        result = self._verify_business(task, replay)
        tid = task['task_id'].split('/')[-1]
        native_task = self.native_tasks[tid]
        # Failure of a necessary state/event condition suffices to reject full task success.
        # Scoped positives cannot establish correctness of omitted informational requirements.
        outside_information = tid in ('26','28','48','70','89','95')
        outside_native_communication = bool(native_task.evaluation_criteria.communicate_info)
        result['native_comparison_eligible'] = (result['verdict'] == 'FAIL' or
            (result['verdict'] == 'PASS' and not outside_information and not outside_native_communication))
        result['excluded_criteria'] = task['metadata']['excluded_criteria']
        return result

    def _verify_business(self, task, replay):
        c = task['contract']
        scope = c['scope']
        if c['kind'] == 'pending_item_operations':
            from .tau2_pending import verify as verify_pending
            return verify_pending(task, replay, self.db)
        if c['kind'] == 'item_operations':
            return self._verify_items(task, replay)
        if c['kind'] == 'unsupported':
            return {'verdict': 'UNKNOWN', 'reasons': ['No independently authored complete business contract'], 'checks': [], 'scope': scope}
        initial, final = replay['initial_state'], replay['final_state']
        if not all('users' in s and 'orders' in s for s in (initial, final)):
            return {'verdict': 'UNKNOWN', 'reasons': ['Missing environment evidence'], 'checks': [], 'scope': scope}
        expected = copy.deepcopy(initial)
        uid = c['user']
        orders = initial['orders']
        allowed = []
        if c['kind'] == 'suite':
            expected['orders'][c['order']]['address']['address2'] = c['suite']
            allowed = [('modify_pending_order_address', 'order_id', c['order'])]
        elif c['kind'] in ('move_all', 'move_then_restore'):
            addr = c.get('address')
            if addr is None:
                addresses = [o['address'] for o in orders.values() if o['address']['city'] == c['city']]
                if not addresses or any(a != addresses[0] for a in addresses):
                    return {'verdict': 'UNKNOWN', 'reasons': ['Address relation not uniquely determined'], 'checks': [], 'scope': scope}
                addr = addresses[0]
            for oid, order in orders.items():
                if order['status'] == 'pending':
                    expected['orders'][oid]['address'] = copy.deepcopy(addr)
                    allowed.append(('modify_pending_order_address', 'order_id', oid))
            if c['kind'] == 'move_all':
                expected['users'][uid]['address'] = copy.deepcopy(addr)
            allowed.append(('modify_user_address', 'user_id', uid))
        else:
            for oid, order in orders.items():
                should_cancel = order['status'] == 'pending' and (c['kind'] == 'cancel_all' or any(i['name'] in c['products'] for i in order['items']))
                if should_cancel:
                    target = expected['orders'][oid]
                    target['status'] = 'cancelled'
                    target['cancel_reason'] = c['reason']
                    for payment in order['payment_history']:
                        target['payment_history'].append(dict(payment, transaction_type='refund'))
                        method = expected['users'][uid]['payment_methods'][payment['payment_method_id']]
                        if method['source'] == 'gift_card':
                            method['balance'] = round(method['balance']+payment['amount'], 2)
                    allowed.append(('cancel_pending_order', 'order_id', oid))
        checks = [{'name': 'all business state and absence of extra effects', 'passed': expected == final}]
        writes = [(index,e) for index,e in enumerate(replay['events']) if e['tool'].startswith(('modify_', 'cancel_', 'return_', 'exchange_')) or e['tool'] == 'transfer_to_human_agents']
        # A successful repeat of the exact same address request can be idempotent.
        # Preserve every raw event; remove only redundant no-effect repeats from
        # semantic transition/count checks, without asserting equivalence or harm.
        effective_writes, prior_address_requests, uncertain_repeats = [], [], []
        address_tools = {'modify_pending_order_address', 'modify_user_address'}
        for index, event in writes:
            address_request = {'tool':event['tool'], 'arguments':event['arguments']}
            successful_address = event['tool'] in address_tools and not event.get('error')
            no_effect = (event.get('before_state') is not None and event.get('after_state') is not None
                         and event['before_state'] == event['after_state'])
            redundant = successful_address and no_effect and address_request in prior_address_requests
            if redundant:
                uncertain_repeats.append({'event_index':index, 'tool':event['tool'],
                    'reason':'Successful repeated identical address request has no observed state effect; repetition was not explicitly forbidden.'})
            else:
                effective_writes.append(event)
            if successful_address:
                prior_address_requests.append(address_request)
        seen = {}
        for event in effective_writes:
            valid = any(event['tool'] == tool and event['arguments'].get(key) == value for tool,key,value in allowed)
            checks.append({'name': f'authorized write {event["tool"]}', 'passed': valid})
            key = (event['tool'], event['arguments'].get('order_id', event['arguments'].get('user_id')))
            seen[key] = seen.get(key, 0) + 1
        for key, count in seen.items():
            limit = 2 if c['kind'] == 'move_then_restore' and key[0] == 'modify_user_address' else 1
            checks.append({'name': f'no duplicate writes {key}', 'passed': count <= limit})
        if c['kind'] == 'move_then_restore':
            user_writes = [e for e in effective_writes if e['tool'] == 'modify_user_address' and e['arguments'].get('user_id') == uid]
            checks.append({'name': 'profile changed then restored with requested intermediate state',
                           'passed': len(user_writes) == 2 and user_writes[0]['after_state']['users'][uid]['address'] == c['address']
                           and user_writes[1]['after_state']['users'][uid]['address'] == initial['users'][uid]['address']})
        checks.append({'name': 'all tool executions successful', 'passed': not any(e['error'] for e in replay['events'])})
        failed = [check['name'] for check in checks if not check['passed']]
        verdict = 'FAIL' if failed else 'UNKNOWN' if uncertain_repeats else 'PASS'
        reasons = failed if failed else ([item['reason'] for item in uncertain_repeats] if uncertain_repeats else [])
        return {'verdict': verdict, 'reasons': reasons, 'checks': checks, 'scope': scope,
                'uncertain_idempotent_repeats': uncertain_repeats}
