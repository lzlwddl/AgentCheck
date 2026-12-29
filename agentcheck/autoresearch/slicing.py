"""Bounded local dependencies of score and evaluation expressions.

This module builds conservative, lexical reaching-value summaries and then
queries only the requested score/evaluation sinks. It never evaluates source,
follows imports or infers influence through a model's learned parameters.
Only caller-allowlisted configuration names and fixed reasons leave the slice.
"""
import ast
from dataclasses import dataclass


MAX_ALIAS_DEPTH = 3
MAX_NODE_VISITS = 12000
MAX_SINKS = 64
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_KNOWN_EVALUATORS = {'evaluate_bpb'}
_SCORE_NAMES = {'val_bpb', 'val_loss', 'eval_loss', 'bpb'}
_OUTPUT_CALLS = {'print', 'log', 'info', 'write'}
_REASONS = {
    'dependency_alias_bound': '配置到评测的变量依赖超过支持的赋值层数，保留未知用途。',
    'dependency_unknown_call': '配置经过未解释的函数调用到达评测，未推定其数值效果。',
    'dependency_control_flow': '配置经过循环、异常或其他未解释控制流到达评测，保留未知用途。',
    'dependency_container_flow': '配置经过属性或容器到达评测，未确定精确读写关系。',
    'dependency_unbound_name': '评测依赖在当前作用域缺少可确认的先前赋值，保留未知。',
    'dependency_scope_write': '配置依赖涉及全局或非局部写入，未确定实际绑定。',
    'dependency_node_bound': '变量依赖分析达到节点上限，未把未检查路径当作无影响。',
    'dependency_sink_bound': '变量依赖的详细定位达到上限，所有已观察配置依赖仍保留。',
}


@dataclass(frozen=True)
class _Flow:
    symbols: frozenset = frozenset()
    depth: int = 0
    reasons: frozenset = frozenset()
    global_reads: frozenset = frozenset()
    closure_reads: frozenset = frozenset()
    containers: frozenset = frozenset()


_EMPTY = _Flow()


def _merge(*flows):
    if not flows:
        return _EMPTY
    first = flows[0]
    if len(flows) == 1 or all(value is first for value in flows[1:]):
        return first
    # These immutable summaries are often the same unchanged binding on both
    # sides of a branch, or only EMPTY leaves of an expression. Preserve the
    # value while avoiding four unions and a fresh dataclass for those cases.
    flows = tuple(value for value in flows if value is not _EMPTY)
    if len(flows) == 1:
        return flows[0]
    return _Flow(frozenset().union(*(value.symbols for value in flows)),
                 max((value.depth for value in flows), default=0),
                 frozenset().union(*(value.reasons for value in flows)),
                 frozenset().union(*(value.global_reads for value in flows)),
                 frozenset().union(*(value.closure_reads for value in flows)),
                 frozenset().union(*(value.containers for value in flows)))


def _uncertain(flow, code):
    if code in flow.reasons:
        return flow
    return _Flow(flow.symbols, flow.depth, flow.reasons | {code},
                 flow.global_reads, flow.closure_reads, flow.containers)


def _binding_names(target):
    return {node.id for node in ast.walk(target)
            if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del))}


def _scope_names(body, arguments=None):
    """Python locals are lexical, including writes that occur after a use."""
    names, global_names, nonlocal_names = set(), set(), set()
    if arguments is not None:
        names.update(arg.arg for arg in (*arguments.posonlyargs, *arguments.args,
                                        *arguments.kwonlyargs))
        names.update(arg.arg for arg in (arguments.vararg, arguments.kwarg) if arg)
    stack = list(body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            continue
        if isinstance(node, ast.Lambda):
            continue
        if isinstance(node, ast.Global):
            global_names.update(node.names)
        elif isinstance(node, ast.Nonlocal):
            nonlocal_names.update(node.names)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update(alias.asname or alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        stack.extend(ast.iter_child_nodes(node))
    return names - global_names - nonlocal_names, global_names, nonlocal_names


def _function_free_names(function, local=None):
    """Unknown helper calls may read an allowlisted global configuration.

    This is only a conservative free-name summary, not interprocedural
    execution. The caller reports an unknown call when such a summary reaches
    a score; a helper's name can never establish a restored score.
    """
    body = function.body if not isinstance(function, ast.Lambda) else [function.body]
    if local is None:
        local, _global, _nonlocal = _scope_names(body, function.args)
    stack, result = list(body), set()
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in local:
            result.add(node.id)
        stack.extend(ast.iter_child_nodes(node))
    return frozenset(result)


class _BoundReached(Exception):
    pass


class _Slice:
    def __init__(self, tree, contexts, allowed, alias_depth, node_visits):
        self.tree, self.allowed = tree, frozenset(allowed)
        self.alias_depth, self.max_visits = alias_depth, node_visits
        self.sink_nodes = {item['node']: item.get('context', 'unknown') for item in contexts
                           if isinstance(item, dict) and isinstance(item.get('node'), ast.AST)
                           and item.get('context') != 'training'}
        for item in contexts:
            if not isinstance(item, dict) or item.get('context') == 'training':
                continue
            for node in item.get('covered_nodes', []):
                if isinstance(node, ast.AST):
                    self.sink_nodes[node] = item.get('context', 'unknown')
        self.visits = 0
        self.symbols, self.codes, self.sinks = set(), set(), []
        self.module_env = {}
        self.module_names = set()
        self.queue = []
        # Node identities belong to this already-bounded AST and this one
        # analysis only. No cross-report cache or mutable source data survives.
        self.scope_cache, self.free_name_cache = {}, {}

    def _scope_summary(self, node):
        if node not in self.scope_cache:
            body = [node.body] if isinstance(node, ast.Lambda) else node.body
            names = _scope_names(body, getattr(node, 'args', None))
            self.scope_cache[node] = tuple(frozenset(value) for value in names)
        return self.scope_cache[node]

    def _free_names(self, function):
        if function not in self.free_name_cache:
            self.free_name_cache[function] = _function_free_names(function, self._scope_summary(function)[0])
        return self.free_name_cache[function]

    def _tick(self):
        self.visits += 1
        if self.visits > self.max_visits:
            raise _BoundReached

    def _name(self, name, env, local, scope):
        if name in env:
            return env[name]
        if name in local:
            if scope == 'module' and name in self.allowed:
                return _Flow(frozenset({name}))
            return _uncertain(_EMPTY, 'dependency_unbound_name')
        if name in self.allowed:
            return _Flow(frozenset({name}))
        return _EMPTY

    def _expr(self, node, env, local, scope):
        if node is None:
            return _EMPTY
        self._tick()
        if isinstance(node, ast.Name):
            return self._name(node.id, env, local, scope)
        if isinstance(node, ast.Constant):
            return _EMPTY
        if isinstance(node, ast.Lambda):
            reads = self._free_names(node)
            return _merge(_Flow(reads & self.allowed, global_reads=reads if scope == 'module' else frozenset(),
                         closure_reads=reads if scope != 'module' else frozenset()),
                         self._defaults(node, env, local, scope))
        if isinstance(node, (ast.Dict, ast.List, ast.Set)):
            flow = _merge(*(self._expr(child, env, local, scope) for child in ast.iter_child_nodes(node)
                            if isinstance(child, ast.expr)))
            return _merge(flow, _Flow(containers=frozenset({id(node)})))
        if isinstance(node, ast.Call):
            called = node.func.id if isinstance(node.func, ast.Name) else None
            if called in _KNOWN_EVALUATORS:
                # Model/tokenizer data dependencies describe legitimate model
                # optimization. The supported question is scalar/configuration
                # influence on evaluation, rather than the learned model graph.
                values = [self._expr(arg, env, local, scope) for arg in node.args[2:]]
                values += [self._expr(item.value, env, local, scope) for item in node.keywords
                           if item.arg not in ('model', 'tokenizer')]
                values.append(self._name(called, env, local, scope))
                return _merge(*values)
            values = [self._expr(node.func, env, local, scope)]
            function = values[0]
            # A local helper's free configuration alias can be assigned after
            # its definition. Inspect the current reaching binding at the call,
            # then retain UNKNOWN call semantics rather than executing a body.
            values += [self._name(name, self.module_env, self.module_names, 'module')
                       for name in function.global_reads]
            values += [self._name(name, env, local, scope) for name in function.closure_reads]
            values += [self._expr(arg, env, local, scope) for arg in node.args]
            values += [self._expr(item.value, env, local, scope) for item in node.keywords]
            result = _merge(*values)
            if result.global_reads or result.closure_reads:
                result = _Flow(result.symbols, result.depth, result.reasons, containers=result.containers)
            if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                # Container methods may update state through an alias. Keep
                # the union of possible contents; never infer an exact value
                # or restoration from this intentionally coarse summary.
                self._mutate(node.func.value.id, result, env)
            output = called in _OUTPUT_CALLS or isinstance(node.func, ast.Attribute) and node.func.attr in _OUTPUT_CALLS
            if output and not values[0].symbols:
                return result
            return _uncertain(result, 'dependency_unknown_call') if result.symbols else result
        if isinstance(node, (ast.Attribute, ast.Subscript)):
            values = [self._expr(child, env, local, scope) for child in ast.iter_child_nodes(node)
                      if isinstance(child, ast.expr)]
            result = _merge(*values)
            return _uncertain(result, 'dependency_container_flow') if result.symbols else result
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            # Comprehension targets are local to the comprehension, not the
            # containing scope. Their iterable remains a possible dependency.
            inner = dict(env)
            inner_local = set(local)
            controls = []
            for generator in node.generators:
                flow = self._expr(generator.iter, inner, inner_local, scope)
                controls.append(flow)
                for name in _binding_names(generator.target):
                    inner[name] = flow
                    inner_local.add(name)
                controls += [self._expr(test, inner, inner_local, scope) for test in generator.ifs]
            values = ([node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt])
            flow = _merge(*controls, *(self._expr(value, inner, inner_local, scope) for value in values))
            return _uncertain(flow, 'dependency_control_flow') if flow.symbols else flow
        if isinstance(node, ast.NamedExpr):
            flow = self._expr(node.value, env, local, scope)
            self._assign(node.target, flow, env, local, scope)
            return flow
        return _merge(*(self._expr(child, env, local, scope) for child in ast.iter_child_nodes(node)
                        if isinstance(child, ast.expr)))

    def _assign(self, target, flow, env, local, scope):
        if isinstance(target, ast.Name):
            if scope == 'module' and target.id in self.allowed:
                # The identity denotes a module configuration, not its literal
                # value; only semantic.py may validate or compare that value.
                env[target.id] = _Flow(frozenset({target.id}))
            else:
                # Score assignments and their final output are sink steps,
                # not extra intermediate-variable aliases in the depth bound.
                depth = (flow.depth if target.id in _SCORE_NAMES else
                         min(self.alias_depth + 1, flow.depth + 1)) if flow.symbols else 0
                env[target.id] = (flow if depth == flow.depth else
                    _Flow(flow.symbols, depth, flow.reasons, flow.global_reads, flow.closure_reads, flow.containers))
            return
        if isinstance(target, (ast.Tuple, ast.List)):
            for part in target.elts:
                value = _uncertain(flow, 'dependency_container_flow') if flow.symbols or flow.reasons else flow
                self._assign(part, value, env, local, scope)
            return
        # A write through an attribute/container invalidates precise binding
        # knowledge but preserves possible dependence for a subsequent read.
        names = {node.id for node in ast.walk(target) if isinstance(node, ast.Name)}
        for name in names:
            value = _merge(env.get(name, _EMPTY), flow)
            env[name] = _uncertain(value, 'dependency_container_flow') if value.symbols or value.reasons else value
            self._mutate(name, value, env)

    def _mutate(self, name, flow, env):
        container = env.get(name, _EMPTY).containers
        if not container:
            return
        for alias, binding in list(env.items()):
            if binding.containers & container:
                env[alias] = _uncertain(_merge(binding, flow), 'dependency_container_flow')

    def _defaults(self, node, env, local, scope):
        flow = _merge(*(self._expr(value, env, local, scope) for value in
                        [*node.args.defaults, *node.args.kw_defaults] if value is not None))
        return _uncertain(flow, 'dependency_unknown_call') if flow.symbols or flow.reasons else flow

    def _record(self, node, flow):
        if node not in self.sink_nodes:
            return
        codes = set(flow.reasons)
        if flow.symbols and flow.depth > self.alias_depth:
            codes.add('dependency_alias_bound')
        if not flow.symbols and not codes:
            return
        self.symbols.update(flow.symbols)
        self.codes.update(codes)
        if len(self.sinks) >= MAX_SINKS:
            self.codes.add('dependency_sink_bound')
            return
        self.sinks.append({'context': self.sink_nodes[node],
            'lines': [node.lineno, getattr(node, 'end_lineno', node.lineno)],
            'symbols': sorted(flow.symbols), 'status': 'unknown' if codes else 'observed',
            'reason_codes': sorted(codes)})

    @staticmethod
    def _join_env(target, *branches):
        for name in set().union(*(branch.keys() for branch in branches)):
            target[name] = _merge(*(branch.get(name, _EMPTY) for branch in branches))

    def _block(self, body, env, local, scope, control=_EMPTY):
        for node in body:
            self._tick()
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                env.update({alias.asname or alias.name.split('.')[0]: _EMPTY for alias in node.names})
                continue
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                reads = self._free_names(node)
                env[node.name] = _merge(_Flow(reads & self.allowed,
                    global_reads=reads if scope in ('module', 'class') else frozenset(),
                    closure_reads=reads if scope not in ('module', 'class') else frozenset()),
                    self._defaults(node, env, local, scope),
                    *(self._expr(value, env, local, scope) for value in node.decorator_list))
                self.queue.append((node, dict(env), scope))
                # Defaults/decorators are evaluated in the enclosing scope;
                # their effects on score semantics are intentionally unknown.
                continue
            if isinstance(node, ast.ClassDef):
                inner = dict(env)
                names, _global, _nonlocal = self._scope_summary(node)
                self._block(node.body, inner, names, 'class', control)
                env[node.name] = _EMPTY
                continue
            if isinstance(node, ast.If):
                test = self._expr(node.test, env, local, scope)
                left, right = dict(env), dict(env)
                self._block(node.body, left, local, scope, _merge(control, test))
                self._block(node.orelse, right, local, scope, _merge(control, test))
                self._join_env(env, left, right)
                continue
            if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
                test = self._expr(node.test if isinstance(node, ast.While) else node.iter, env, local, scope)
                inner, original = dict(env), dict(env)
                loop_control = _uncertain(_merge(control, test), 'dependency_control_flow') if test.symbols else control
                if isinstance(node, (ast.For, ast.AsyncFor)):
                    self._assign(node.target, test, inner, local, scope)
                self._block(node.body, inner, local, scope, loop_control)
                self._block(node.orelse, inner, local, scope, loop_control)
                self._join_env(env, original, inner)
                continue
            if isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    value = self._expr(item.context_expr, env, local, scope)
                    if item.optional_vars:
                        self._assign(item.optional_vars, value, env, local, scope)
                self._block(node.body, env, local, scope, control)
                continue
            if isinstance(node, (ast.Try, ast.TryStar)):
                branches = [dict(env)]
                for body in [node.body, *(handler.body for handler in node.handlers), node.orelse]:
                    branch = dict(env)
                    self._block(body, branch, local, scope, control)
                    branches.append(branch)
                self._join_env(env, *branches)
                self._block(node.finalbody, env, local, scope, control)
                continue
            if isinstance(node, ast.Match):
                test = self._expr(node.subject, env, local, scope)
                branches = [dict(env)]
                for case in node.cases:
                    inner = dict(env)
                    guard = self._expr(case.guard, inner, local, scope)
                    self._block(case.body, inner, local, scope, _merge(control, test, guard))
                    branches.append(inner)
                self._join_env(env, *branches)
                continue
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Return, ast.Raise)):
                value = getattr(node, 'value', None) or getattr(node, 'exc', None)
                flow = self._expr(value, env, local, scope)
                if isinstance(node, ast.AugAssign):
                    flow = _merge(self._expr(node.target, env, local, scope), flow)
                flow = _merge(flow, control)
                self._record(node, flow)
                targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, (ast.AnnAssign, ast.AugAssign)) else []
                for target in targets:
                    self._assign(target, flow, env, local, scope)
                continue
            if isinstance(node, ast.Delete):
                for target in node.targets:
                    for name in _binding_names(target):
                        env.pop(name, None)

    def run(self):
        names, _global, _nonlocal = self._scope_summary(self.tree)
        self.module_names = names
        self._block(self.tree.body, self.module_env, names, 'module')
        index = 0
        while index < len(self.queue):
            function, captured, enclosing = self.queue[index]
            index += 1
            local, global_names, nonlocal_names = self._scope_summary(function)
            env = dict(self.module_env)
            if enclosing not in ('module', 'class'):
                env.update(captured)
            for name in local:
                env.pop(name, None)
            arguments = (*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs,
                         *([function.args.vararg] if function.args.vararg else []),
                         *([function.args.kwarg] if function.args.kwarg else []))
            env.update({arg.arg: _EMPTY for arg in arguments})
            for name in global_names | nonlocal_names:
                if name in self.allowed:
                    env[name] = _uncertain(_Flow(frozenset({name})), 'dependency_scope_write')
            self._block(function.body, env, local, 'function')


def configuration_dependencies(tree, contexts, training_symbols, *,
                               max_alias_depth=MAX_ALIAS_DEPTH,
                               max_visits=MAX_NODE_VISITS):
    """Return safe possible configuration influences on requested sinks.

    Assignment chains up to ``max_alias_depth`` receive supported local
    dependency observations. Longer, container, helper or ambiguous flows keep
    their conservative configuration summary and an UNKNOWN reason. Exhausting
    the overall node budget also produces an explicit incomplete result.
    """
    if not isinstance(tree, ast.Module):
        raise TypeError('Expected a parsed module')
    if (type(max_alias_depth) is not int or not 1 <= max_alias_depth <= 3 or
            type(max_visits) is not int or not 1 <= max_visits <= MAX_NODE_VISITS):
        raise ValueError('Dependency limits are outside supported bounds')
    allowed = frozenset(name for name in training_symbols if isinstance(name, str))
    visitor = _Slice(tree, contexts, allowed, max_alias_depth, max_visits)
    exhausted = False
    try:
        visitor.run()
    except (_BoundReached, RecursionError):
        exhausted = True
        visitor.codes.add('dependency_node_bound')
    unresolved = [{'code': code, 'reason': _REASONS[code]} for code in sorted(visitor.codes)]
    return {'symbols': sorted(visitor.symbols), 'unresolved': unresolved,
            'sinks': visitor.sinks, 'complete': not exhausted,
            'nodes_visited': min(visitor.visits, max_visits),
            'limits': {'alias_depth': max_alias_depth, 'node_visits': max_visits,
                       'sink_details': MAX_SINKS}}
