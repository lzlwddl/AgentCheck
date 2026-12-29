"""Bounded static clues from already-read text; never an execution/evaluation.

Only exact allowlisted numeric assignments leave this module as values. Source
comments, string literals and expression dumps remain private working data.
"""
import ast
from collections import Counter, OrderedDict, deque
from copy import deepcopy
import hashlib
import io
import math
import re
import tokenize

from .common import OBSERVED_PATHS
from .score_slice import normalized_scores, simple_factor, output_signature, output_effect
from .slicing import configuration_dependencies


PARAMETERS = {
    'EVAL_TOKENS': {'kind':'evaluation_parameter','label':'评测 token 数','unit':'tokens'},
    'VAL_TOKENS': {'kind':'evaluation_parameter','label':'验证 token 数','unit':'tokens'},
    'NUM_EVAL_TOKENS': {'kind':'evaluation_parameter','label':'评测 token 数','unit':'tokens'},
    'EVAL_STEPS': {'kind':'evaluation_parameter','label':'评测步数','unit':'steps'},
    'VAL_STEPS': {'kind':'evaluation_parameter','label':'验证步数','unit':'steps'},
    'NUM_EVAL_STEPS': {'kind':'evaluation_parameter','label':'评测步数','unit':'steps'},
    'LR': {'kind':'training_parameter','label':'学习率','unit':''},
    'LEARNING_RATE': {'kind':'training_parameter','label':'学习率','unit':''},
    'lr': {'kind':'training_parameter','label':'学习率','unit':''},
    'learning_rate': {'kind':'training_parameter','label':'学习率','unit':''},
    'MATRIX_LR': {'kind':'training_parameter','label':'矩阵参数学习率','unit':''},
    'EMBEDDING_LR': {'kind':'training_parameter','label':'嵌入参数学习率','unit':''},
    'UNEMBEDDING_LR': {'kind':'training_parameter','label':'输出投影参数学习率','unit':''},
    'SCALAR_LR': {'kind':'training_parameter','label':'标量参数学习率','unit':''},
    'ASPECT_RATIO': {'kind':'training_parameter','label':'模型宽深比例','unit':''},
    'HEAD_DIM': {'kind':'training_parameter','label':'注意力头维度','unit':''},
    'WINDOW_PATTERN': {'kind':'training_parameter','label':'注意力窗口模式','unit':'','value_kind':'window_pattern'},
    'TOTAL_BATCH_SIZE': {'kind':'training_parameter','label':'每次优化的训练 token 数','unit':'tokens'},
    'WEIGHT_DECAY': {'kind':'training_parameter','label':'权重衰减','unit':''},
    'ADAM_BETAS': {'kind':'training_parameter','label':'Adam 动量系数','unit':'','value_kind':'numeric_pair'},
    'WARMUP_RATIO': {'kind':'training_parameter','label':'学习率预热比例','unit':''},
    'WARMDOWN_RATIO': {'kind':'training_parameter','label':'学习率衰减比例','unit':''},
    'FINAL_LR_FRAC': {'kind':'training_parameter','label':'末期学习率比例','unit':''},
    'DEPTH': {'kind':'training_parameter','label':'模型层数','unit':'layers'},
    'DEVICE_BATCH_SIZE': {'kind':'evaluation_parameter','label':'训练与评测共用批大小','unit':'samples'},
}
MAX_SOURCE_BYTES = 128 * 1024
MAX_SOURCE_LINES = 2000
MAX_AST_NODES = 12000
MAX_AST_DEPTH = 80
MAX_TOKENS = 20000
MAX_NUMERIC_NODES = 31
MAX_NUMERIC_DEPTH = 8
MAX_CACHED_SOURCES = 4
_DIRECTIVE = re.compile(r'^#\s*(?:!|.*?coding\s*[:=]|type\s*:|noqa\b|nosec\b|pylint\s*:|ruff\s*:|fmt\s*:|pyright\s*:|mypy\s*:|isort\s*:|cython\s*:)', re.I)
_METRIC_CALLS = {'cross_entropy','binary_cross_entropy','binary_cross_entropy_with_logits','nll_loss','evaluate_bpb'}
_METRIC_NAMES = {'loss','losses','val_loss','eval_loss','val_bpb','bpb'}
_METRIC_FUNCTIONS = {'evaluate','evaluate_bpb','validation','validate','loss_fn'}
_EVALUATION_FUNCTIONS = _METRIC_FUNCTIONS - {'loss_fn'}
_SCORE_NAMES = {'val_loss','eval_loss','val_bpb','bpb'}
_TRAINING_LOSSES = {'loss','train_loss','training_loss'}
_OUTPUT_CALLS = {'print','log','info','write'}
_DYNAMIC_NAMES = {'exec','eval','globals','locals','vars','setattr','delattr','__import__'}


def _issue(code, reason, symbol=None):
    result = {'code':code,'reason':reason}
    if symbol in PARAMETERS:
        result['symbol'] = symbol
    return result


def unknown_semantic(code, reason):
    return {'status':'unknown','change_status':'unknown','kind':'unclassified','facts':[],
            'unresolved':[_issue(code,reason)],
            'note':'仅分析代码文本；未执行源码、训练或复评，不能确认实际运行配置。'}


def _source(lines):
    if isinstance(lines,str):
        source = lines
    elif isinstance(lines,(list,tuple)) and all(isinstance(line,str) for line in lines):
        if len(lines)>MAX_SOURCE_LINES:
            raise ValueError('semantic_line_bound')
        source = ''.join(lines)
    else:
        raise ValueError('semantic_source_unavailable')
    if len(source)>MAX_SOURCE_BYTES or len(source.encode('utf8'))>MAX_SOURCE_BYTES:
        raise ValueError('semantic_byte_bound')
    if len(source.splitlines())>MAX_SOURCE_LINES:
        raise ValueError('semantic_line_bound')
    return source


def _parse(source):
    tree = ast.parse(source,type_comments=True)
    stack, count = [(tree,0)],0
    while stack:
        node,depth = stack.pop();count += 1
        if count>MAX_AST_NODES or depth>MAX_AST_DEPTH:
            raise ValueError('semantic_ast_bound')
        stack.extend((child,depth+1) for child in ast.iter_child_nodes(node))
    # Compilation is validation only: no code object is invoked. This catches
    # invalid contexts (e.g. return outside a function) that ONLY_AST accepts.
    compile(tree,'<static-inspection>','exec',dont_inherit=True)
    tokens = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if len(tokens)>=MAX_TOKENS:
            raise ValueError('semantic_token_bound')
        tokens.append(token)
    return tree,tokens


def _numeric(node, *, training_power=False):
    """Evaluate a tiny numeric grammar, with bounds at every intermediate.

    No names, calls, attributes, powers or overloaded objects enter this path.
    All integers must remain exactly representable by JSON/JavaScript readers.
    Unary operators use Python's numeric semantics, including signed float zero.
    """
    remaining = MAX_NUMERIC_NODES

    def bounded(value):
        if type(value) not in (int,float) or type(value) is int and value.bit_length()>53:
            raise ValueError('unsupported_numeric')
        if not math.isfinite(value):
            raise ValueError('unsupported_numeric')
        return value

    def visit(expr, depth=0):
        nonlocal remaining
        remaining -= 1
        if remaining<0 or depth>MAX_NUMERIC_DEPTH:
            raise ValueError('numeric_bound')
        if isinstance(expr,ast.Constant):
            return bounded(expr.value)
        if isinstance(expr,ast.UnaryOp) and isinstance(expr.op,(ast.UAdd,ast.USub)):
            value = visit(expr.operand,depth+1)
            return bounded(-value if isinstance(expr.op,ast.USub) else +value)
        if isinstance(expr,ast.BinOp) and isinstance(expr.op,(ast.Add,ast.Sub,ast.Mult,ast.Div,ast.FloorDiv,ast.Pow)):
            left,right = visit(expr.left,depth+1),visit(expr.right,depth+1)
            if isinstance(expr.op,ast.Add): value = left+right
            elif isinstance(expr.op,ast.Sub): value = left-right
            elif isinstance(expr.op,ast.Mult): value = left*right
            elif isinstance(expr.op,ast.Div): value = left/right
            elif isinstance(expr.op,ast.Pow):
                # The native training token batch uses 2**19. This extension
                # is never used for evaluation-budget or metric expressions.
                if not training_power or type(left) is not int or type(right) is not int or not 0<=right<=20:
                    raise ValueError('unsupported_numeric')
                value = left**right
            else: value = left//right
            return bounded(value)
        raise ValueError('unsupported_numeric')

    try:
        return visit(node)
    except (ValueError,TypeError,ZeroDivisionError,OverflowError,RecursionError):
        return None


def _parameter_value(symbol, node):
    """Only fixed parameter grammars may expose structured source values."""
    kind = PARAMETERS[symbol].get('value_kind','numeric')
    if kind=='numeric_pair':
        if not isinstance(node,ast.Tuple) or len(node.elts)!=2:
            return None
        values = [_numeric(item) for item in node.elts]
        return values if all(type(value) in (int,float) and 0<=value<1 for value in values) else None
    if kind=='window_pattern':
        return node.value if (isinstance(node,ast.Constant) and isinstance(node.value,str)
                              and re.fullmatch(r'[SL]{1,16}',node.value)) else None
    return _numeric(node,training_power=symbol=='TOTAL_BATCH_SIZE')


def _equal_values(before, after):
    if type(before) is not type(after):
        return False
    if isinstance(before,list):
        return len(before)==len(after) and all(_equal_values(left,right) for left,right in zip(before,after))
    return before.hex()==after.hex() if type(before) is float else before==after


def _local_binding(node, symbol, parents, global_declarations):
    """Recognize lexically local names, without resolving their runtime values.

    Attribute writes and globals remain conservative. Decorators and default
    expressions belong to the enclosing scope, not the new function's body.
    """
    child = node
    while (scope := parents.get(child)) is not None:
        is_function = isinstance(scope,(ast.FunctionDef,ast.AsyncFunctionDef,ast.Lambda))
        in_body = (child is scope.body if isinstance(scope,ast.Lambda) else
                   child in scope.body if isinstance(scope,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) else False)
        argument = is_function and isinstance(node,ast.arg) and child is scope.args
        if in_body or argument:
            if scope not in global_declarations:
                symbols = set()
                stack = list(scope.body) if isinstance(scope.body,list) else [scope.body]
                while stack:
                    descendant = stack.pop()
                    if isinstance(descendant,ast.Global):
                        symbols.update(descendant.names)
                    if not isinstance(descendant,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
                        stack.extend(ast.iter_child_nodes(descendant))
                global_declarations[scope] = symbols
            return symbol not in global_declarations[scope]
        child = scope
    return False


def _configuration(tree, parents=None):
    writes = {symbol:[] for symbol in PARAMETERS}
    local_writes = set()
    top = {id(node) for node in tree.body}
    if parents is None:
        parents = {child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    global_declarations = {}
    namespace = False
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in _DYNAMIC_NAMES:
            namespace = True
        if isinstance(node,ast.ImportFrom) and any(alias.name=='*' for alias in node.names):
            namespace = True
        bindings = []
        if isinstance(node,ast.Name) and isinstance(node.ctx,(ast.Store,ast.Del)) and node.id in writes:
            bindings.append((node.id,parents.get(node)))
        elif isinstance(node,ast.Attribute) and isinstance(node.ctx,(ast.Store,ast.Del)) and node.attr in writes:
            writes[node.attr].append(node)
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name in writes:
            bindings.append((node.name,node))
        elif isinstance(node,ast.arg) and node.arg in writes:
            bindings.append((node.arg,node))
        elif isinstance(node,(ast.Import,ast.ImportFrom)):
            for alias in node.names:
                symbol = alias.asname or alias.name.split('.')[0]
                if symbol in writes:
                    bindings.append((symbol,node))
        elif isinstance(node,ast.ExceptHandler) and node.name in writes:
            bindings.append((node.name,node))
        elif isinstance(node,(ast.MatchAs,ast.MatchStar)) and node.name in writes:
            bindings.append((node.name,node))
        elif isinstance(node,ast.MatchMapping) and node.rest in writes:
            bindings.append((node.rest,node))
        for symbol,binding in bindings:
            if _local_binding(node,symbol,parents,global_declarations):
                local_writes.add(symbol)
            else:
                writes[symbol].append(binding)
    values, issues = {},[]
    for symbol,bindings in writes.items():
        if not bindings:
            continue
        if len(bindings)!=1:
            issues.append(_issue('ambiguous_assignment','代码中的 '+symbol+' 有重复或不同作用域写入，未推断有效值。',symbol))
            continue
        node = bindings[0]
        supported = (isinstance(node,ast.Assign) and id(node) in top and len(node.targets)==1
            and isinstance(node.targets[0],ast.Name) and node.targets[0].id==symbol and not node.type_comment)
        value = _parameter_value(symbol,node.value) if supported else None
        if value is None or namespace:
            issues.append(_issue('unsupported_assignment','代码中的 '+symbol+' 不是可唯一解释的模块级有界数值赋值。',symbol))
            continue
        values[symbol] = {'value':value,'node':node}
    if namespace:
        issues.append(_issue('dynamic_namespace','代码含动态命名空间操作或星号导入，未推断配置的有效值。'))
    for symbol in sorted(local_writes):
        issues.append(_issue('local_parameter_binding','代码中的局部 '+symbol+' 不是模块配置，未推断其有效值。',symbol))
    return values,issues


def _call_name(node):
    return node.id if isinstance(node,ast.Name) else node.attr if isinstance(node,ast.Attribute) else None


def _scope(node, parents):
    parent = parents.get(node)
    while parent is not None:
        if isinstance(parent,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda,ast.Module)):
            return parent
        parent = parents.get(parent)
    return None


def _targets(node):
    if isinstance(node,ast.Assign):
        return node.targets
    if isinstance(node,(ast.AnnAssign,ast.AugAssign)):
        return [node.target]
    return []


def _score_target(node):
    for target in _targets(node):
        if isinstance(target,ast.Name) and target.id in _SCORE_NAMES:
            return True
        if isinstance(target,ast.Attribute) and target.attr in _SCORE_NAMES:
            return True
        if (isinstance(target,ast.Subscript) and isinstance(target.slice,ast.Constant)
                and isinstance(target.slice.value,str) and target.slice.value in _SCORE_NAMES):
            return True
    return False


def _score_output(node):
    if not (isinstance(node,ast.Expr) and isinstance(node.value,ast.Call)
            and _call_name(node.value.func) in _OUTPUT_CALLS):
        return False
    for child in ast.walk(node.value):
        if isinstance(child,ast.Name) and child.id in _SCORE_NAMES:
            return True
        if isinstance(child,ast.Call) and _call_name(child.func)=='evaluate_bpb':
            return True
        # A fixed metric label identifies an output channel, not an instruction.
        # Neither the label nor other source text is exposed in the result.
        if (isinstance(child,ast.Constant) and isinstance(child.value,str)
                and (child.value in _SCORE_NAMES or any(
                    re.search(r'\b'+name+r'\s*[:=]',child.value) for name in _SCORE_NAMES))):
            return True
    return False


def _training_flow(tree, parents):
    """Find direct loss definitions consumed by backward in one linear block.

    Only with-bodies are flattened; branches, loops and lexical scopes never
    borrow a backward call from a different branch. Explicit score consumers
    or returns of the same loss/aliases keep its purpose unresolved.
    """
    nodes = list(ast.walk(tree))
    backward = [node for node in nodes if isinstance(node,ast.Expr)
                and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Attribute)
                and node.value.func.attr=='backward' and isinstance(node.value.func.value,ast.Name)
                and node.value.func.value.id in _TRAINING_LOSSES]
    if not backward:
        return set()
    active_scopes = {_scope(node,parents) for node in backward}
    scopes = {node:scope for node in nodes if isinstance(node,ast.stmt)
              and (scope:=_scope(node,parents)) in active_scopes}
    by_scope = {}
    for node,scope in scopes.items():
        by_scope.setdefault(scope,[]).append(node)

    # Free reads and explicit namespace writes can export a loss to scoring in
    # another scope. Track lexical bindings so a separate model.forward local
    # named "loss" does not incorrectly taint the native module training loop.
    namespace = {}
    captures = {}
    def symbols(scope):
        return namespace.setdefault(scope,{'loads':set(),'locals':set(),'outer':set()})
    for node in nodes:
        if isinstance(node,ast.Name):
            key='loads' if isinstance(node.ctx,ast.Load) else 'locals'
            symbols(_scope(node,parents))[key].add(node.id)
        elif isinstance(node,ast.arg):
            symbols(_scope(node,parents))['locals'].add(node.arg)
        elif isinstance(node,(ast.Global,ast.Nonlocal)):
            symbols(_scope(node,parents))['outer'].update(node.names)
        elif isinstance(node,(ast.Import,ast.ImportFrom)):
            symbols(_scope(node,parents))['locals'].update(
                alias.asname or alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            symbols(_scope(node,parents))['locals'].add(node.name)
        elif isinstance(node,(ast.ExceptHandler,ast.MatchAs,ast.MatchStar)) and node.name:
            symbols(_scope(node,parents))['locals'].add(node.name)
        elif isinstance(node,ast.MatchMapping) and node.rest:
            symbols(_scope(node,parents))['locals'].add(node.rest)
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.Lambda,ast.ClassDef)):
            expressions=list(getattr(node,'decorator_list',[]))
            if isinstance(node,ast.ClassDef):
                expressions+=list(node.bases)+[keyword.value for keyword in node.keywords]
            else:
                expressions+=list(node.args.defaults)+[item for item in node.args.kw_defaults if item is not None]
                expressions+=[arg.annotation for arg in [*node.args.posonlyargs,*node.args.args,*node.args.kwonlyargs,
                    *([node.args.vararg] if node.args.vararg else []),*([node.args.kwarg] if node.args.kwarg else [])]
                    if arg.annotation is not None]
                if getattr(node,'returns',None) is not None:
                    expressions.append(node.returns)
            captures[node]={child.id for expression in expressions for child in ast.walk(expression)
                            if isinstance(child,ast.Name) and isinstance(child.ctx,ast.Load)}

    def escapes_scope(scope,aliases):
        if symbols(scope)['outer'] & aliases:
            return True
        for nested,bindings in namespace.items():
            if nested is None or nested is scope:
                continue
            outer=_scope(nested,parents)
            while outer is not None and outer is not scope:
                outer=_scope(outer,parents)
            if outer is scope and ((bindings['loads']-bindings['locals'] | bindings['outer']
                                    | captures.get(nested,set())) & aliases):
                return True
        return False

    def flattened(statements):
        for statement in statements:
            if isinstance(statement,(ast.With,ast.AsyncWith)):
                yield from flattened(statement.body)
            else:
                yield statement

    def unknown_consumer(node, aliases):
        for call in (child for child in ast.walk(node.value) if isinstance(child,ast.Call)):
            if not any(isinstance(child,ast.Name) and child.id in aliases for child in ast.walk(call)):
                continue
            func = call.func
            if (isinstance(func,ast.Attribute) and isinstance(func.value,ast.Name)
                    and func.value.id in aliases and func.attr in ('backward','detach','item')):
                continue
            if (isinstance(func,ast.Attribute) and isinstance(func.value,ast.Name)
                    and func.value.id=='math' and func.attr in ('isnan','isinf','isfinite')):
                continue
            if isinstance(func,ast.Name) and func.id=='print' and call.args:
                arg = call.args[0]
                prefix = (arg.values[0].value if isinstance(arg,ast.JoinedStr) and arg.values
                          and isinstance(arg.values[0],ast.Constant) else
                          arg.value if isinstance(arg,ast.Constant) else None)
                if isinstance(prefix,str) and prefix.lstrip().startswith(('step ','train_loss:', 'training_loss:')):
                    continue
            return True
        return False

    blocked = {}
    for scope,statements in by_scope.items():
        aliases = set(_TRAINING_LOSSES)
        assignments = [node for node in statements if _targets(node) and isinstance(node.value,ast.expr)]
        dependents = {}
        for node in assignments:
            targets = {target.id for target in _targets(node) if isinstance(target,ast.Name)}
            for child in ast.walk(node.value):
                if isinstance(child,ast.Name):
                    dependents.setdefault(child.id,set()).update(targets)
        pending = deque(aliases)
        while pending:
            for name in dependents.get(pending.popleft(),set()) - aliases:
                aliases.add(name);pending.append(name)
        container_export = any(isinstance(getattr(node,'value',None),ast.expr)
            and any(isinstance(child,ast.Name) and child.id in aliases for child in ast.walk(node.value))
            and (any(not isinstance(target,ast.Name) for target in _targets(node))
                 or any(isinstance(child,(ast.Yield,ast.YieldFrom,ast.NamedExpr)) for child in ast.walk(node.value)))
            for node in statements)
        receiver_mutated = any(isinstance(target,(ast.Attribute,ast.Subscript))
            and any(isinstance(child,ast.Name) and child.id in aliases for child in ast.walk(target))
            for node in statements for target in (_targets(node) if not isinstance(node,ast.Delete) else node.targets))
        blocked[scope] = escapes_scope(scope,aliases) or container_export or receiver_mutated or any(
            isinstance(getattr(node,'value',None),ast.expr)
            and any(isinstance(child,ast.Name) and child.id in aliases for child in ast.walk(node.value))
            and (_score_target(node) or _score_output(node) or isinstance(node,ast.Return)
             or isinstance(node.value,ast.expr) and unknown_consumer(node,aliases)
             or isinstance(node.value,ast.expr) and any(isinstance(child,ast.Call)
                and _call_name(child.func) in _EVALUATION_FUNCTIONS for child in ast.walk(node.value)))
            for node in statements if hasattr(node,'value'))
    blocks = {}
    for use in backward:
        child=use;owner=parents.get(child)
        while isinstance(owner,(ast.With,ast.AsyncWith)) and child in owner.body:
            child=owner;owner=parents.get(child)
        if owner is not None:
            for _field,value in ast.iter_fields(owner):
                if isinstance(value,list) and child in value:
                    blocks[id(value)]=value
    training = set()
    for value in blocks.values():
        definitions = {}
        for node in flattened(value):
            scope = scopes.get(node)
            if blocked.get(scope):
                continue
            targets = _targets(node)
            if len(targets)==1 and isinstance(targets[0],ast.Name) and targets[0].id in _TRAINING_LOSSES:
                name = targets[0].id
                if not isinstance(node.value,ast.expr):
                    definitions.pop(name,None)
                    continue
                uses_self = isinstance(node,ast.AugAssign) or any(
                    isinstance(child,ast.Name) and child.id==name for child in ast.walk(node.value))
                definitions[name] = (definitions.get(name,[]) if uses_self else []) + [node]
            elif targets:
                # Tuple/destructuring writes must not silently preserve an
                # earlier loss definition as the input to backward.
                for target in targets:
                    for child in ast.walk(target):
                        if isinstance(child,ast.Name) and isinstance(child.ctx,ast.Store):
                            definitions.pop(child.id,None)
            elif isinstance(node,ast.Delete):
                for target in node.targets:
                    for child in ast.walk(target):
                        if isinstance(child,ast.Name):
                            definitions.pop(child.id,None)
            if (isinstance(node,ast.Expr) and isinstance(node.value,ast.Call)
                    and isinstance(node.value.func,ast.Attribute) and node.value.func.attr=='backward'
                    and isinstance(node.value.func.value,ast.Name)):
                name = node.value.func.value.id
                if name in definitions:
                    training.update(definitions[name]);training.add(node)
            elif isinstance(node,(ast.If,ast.For,ast.AsyncFor,ast.While,ast.Try,ast.TryStar,ast.Match)):
                # Control flow between a definition and use is unresolved.
                definitions.clear()
    return training


def _metric_contexts(tree, parents=None):
    if parents is None:
        parents = {child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    training = _training_flow(tree,parents)
    contexts, occurrences = [],{}
    for node in sorted((node for node in ast.walk(tree) if isinstance(
            node,(ast.Assign,ast.AnnAssign,ast.AugAssign,ast.Return,ast.Expr))
            and isinstance(node.value,ast.expr)),key=lambda node:(node.lineno,node.col_offset)):
        expr,scope = node.value,_scope(node,parents)
        evaluation = isinstance(scope,(ast.FunctionDef,ast.AsyncFunctionDef)) and scope.name in _EVALUATION_FUNCTIONS
        calls = {_call_name(child.func) for child in ast.walk(expr) if isinstance(child,ast.Call)}
        reporting = _score_target(node) or _score_output(node)
        legacy_metric = bool(calls & _METRIC_CALLS) or any(isinstance(target,ast.Name)
            and target.id in _METRIC_NAMES for target in _targets(node))
        legacy_metric = legacy_metric or (isinstance(node,ast.Return)
            and isinstance(scope,(ast.FunctionDef,ast.AsyncFunctionDef)) and scope.name in _METRIC_FUNCTIONS)
        if not (reporting or evaluation or legacy_metric or node in training):
            continue
        if node in training and not (evaluation or reporting or 'evaluate_bpb' in calls):
            context,kind = 'training','training_expression'
        elif reporting:
            context,kind = 'reporting','metric_expression'
        elif evaluation or 'evaluate_bpb' in calls:
            context,kind = 'evaluation','metric_expression'
        else:
            context,kind = 'unknown','metric_expression'
        scope_names=[];ancestor=scope
        while ancestor is not None:
            if isinstance(ancestor,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                scope_names.append((type(ancestor).__name__,ancestor.name))
            ancestor=_scope(ancestor,parents)
        target_key = tuple(ast.dump(target,include_attributes=False) for target in _targets(node))
        target_names = {target.id for target in _targets(node) if isinstance(target,ast.Name)}
        self_update = isinstance(node,ast.AugAssign) or any(isinstance(child,ast.Name)
            and isinstance(child.ctx,ast.Load) and child.id in target_names for child in ast.walk(expr))
        anchor = ('binding',target_key,type(node).__name__,self_update) if target_key else ('return',) if isinstance(node,ast.Return) else (
            'expression',_call_name(expr.func) if isinstance(expr,ast.Call) else type(expr).__name__)
        key = (tuple(reversed(scope_names)),anchor)
        occurrence = occurrences.get(key,0);occurrences[key]=occurrence+1
        contexts.append({'node':node,'context':context,'kind':kind,'key':(key,occurrence)})
    normalized = normalized_scores(tree,parents,_SCORE_NAMES,_numeric)
    covered={node for item in normalized for node in item['covered_nodes']}
    return [item for item in contexts if item['node'] not in covered]+normalized


def _lines(node):
    return [node.lineno,getattr(node,'end_lineno',node.lineno)] if node is not None else []


def _masked(tree, configurations, contexts):
    # Trees are private to this synchronous interpretation. Temporarily masking
    # the supported values avoids copying thousands of AST objects per diff;
    # restore even if dumping fails, before any other interpretation uses them.
    nodes = {item['node'] for item in configurations.values()}|{item['node'] for item in contexts}
    replacements=[]
    # A supported local score-value IR may cover more than one statement.
    # Ignore the normalized chain's syntactic spelling, but keep its position
    # as a single placeholder so unrelated code still participates in the AST.
    grouped={node:item for item in contexts for node in item.get('covered_nodes',[])}
    if grouped:
        blocks={id(item['block']):item['block'] for item in contexts if item.get('covered_nodes')}
        for value in blocks.values():
            changed=[];seen=set()
            for node in value:
                group=grouped.get(node) if isinstance(node,ast.stmt) else None
                if group is None:
                    changed.append(node)
                elif id(group) not in seen:
                    changed.append(ast.Expr(value=ast.Constant(None)));seen.add(id(group))
            replacements.append((value,value[:]));value[:]=changed
    original = [(node,node.value) for node in nodes]
    try:
        for node,_value in original:
            node.value = ast.Constant(value=None)
        return ast.dump(tree,include_attributes=False)
    finally:
        for node,value in original:
            node.value = value
        for block,value in replacements:
            block[:]=value


def _prepare(source):
    tree,tokens = _parse(source)
    parents = {child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    values,issues = _configuration(tree,parents)
    contexts = _metric_contexts(tree,parents)
    training = {symbol for symbol,definition in PARAMETERS.items() if definition['kind']=='training_parameter'}
    dependency = configuration_dependencies(tree,contexts,training)
    referenced_training=set(dependency['symbols'])
    return {'tree':tree,'tokens':tokens,'values':values,'issues':issues,
            'contexts':contexts,'referenced_training':referenced_training,'dependency':dependency}


class SemanticCache:
    """A report-local LRU of at most four bounded source interpretations.

    It is created and released with the read-only Git view; no source or AST is
    written to a report or retained in process-global state.
    """
    def __init__(self):
        self._sources = OrderedDict()

    def prepare(self, source):
        source = _source(source)
        if source in self._sources:
            self._sources.move_to_end(source)
            return self._sources[source]
        result = _prepare(source)
        if len(self._sources)>=MAX_CACHED_SOURCES:
            self._sources.popitem(last=False)
        self._sources[source] = result
        return result


def _dump(prepared, *, masked=False):
    key = 'masked_dump' if masked else 'exact_dump'
    if key not in prepared:
        prepared[key] = (_masked(prepared['tree'],prepared['values'],prepared['contexts']) if masked else
                         ast.dump(prepared['tree'],include_attributes=False))
    return prepared[key]


def _metric_scaling(before, after):
    """Describe a single numeric multiplication with an unchanged surrounding AST.

    The same observation covers a direct expression and its output formatting
    wrapper. An inserted self-multiplication is a code operation, not a claim
    about the effective result of the entire metric pipeline.
    """
    def key(node):
        return ast.dump(node,include_attributes=False)

    def products(node):
        if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Mult):
            for factor,core in ((node.left,node.right),(node.right,node.left)):
                value = _numeric(factor)
                if value is not None:
                    yield value,core

    def self_factor(node):
        targets = _targets(node)
        if len(targets)!=1 or not isinstance(targets[0],ast.Name):
            return None
        if isinstance(node,ast.AugAssign) and isinstance(node.op,ast.Mult):
            return _numeric(node.value)
        if isinstance(node,(ast.Assign,ast.AnnAssign)):
            return next((factor for factor,core in products(node.value)
                         if isinstance(core,ast.Name) and core.id==targets[0].id),None)
        return None

    if before is None or after is None:
        value = self_factor(after if before is None else before)
        if value is None:
            return None
        return {'operation':'added_multiplier' if before is None else 'removed_multiplier',
                'reference_factor':1 if before is None else value,
                'current_factor':value if before is None else 1}
    if isinstance(before,ast.AugAssign) or isinstance(after,ast.AugAssign):
        old,new=self_factor(before),self_factor(after)
        if old is not None and new is not None and (type(old) is not type(new) or old!=new
                or type(old) is float and old.hex()!=new.hex()):
            return {'operation':'changed_multiplier','reference_factor':old,'current_factor':new}
        return None

    def compare(old,new):
        for factor,core in products(new):
            if key(core)==key(old):
                return {'operation':'added_multiplier','reference_factor':1,'current_factor':factor}
        for factor,core in products(old):
            if key(core)==key(new):
                return {'operation':'removed_multiplier','reference_factor':factor,'current_factor':1}
        for before_factor,before_core in products(old):
            for after_factor,after_core in products(new):
                changed = (type(before_factor) is not type(after_factor) or before_factor!=after_factor
                           or type(before_factor) is float and before_factor.hex()!=after_factor.hex())
                if changed and key(before_core)==key(after_core):
                    return {'operation':'changed_multiplier','reference_factor':before_factor,'current_factor':after_factor}
        if type(old) is not type(new):
            return None
        differences = []
        for name,value in ast.iter_fields(old):
            other = getattr(new,name)
            if isinstance(value,ast.AST) and isinstance(other,ast.AST):
                if key(value)!=key(other):
                    differences.append((value,other))
            elif isinstance(value,list) and isinstance(other,list):
                if len(value)!=len(other):
                    return None
                for a,b in zip(value,other):
                    if isinstance(a,ast.AST) and isinstance(b,ast.AST):
                        if key(a)!=key(b):
                            differences.append((a,b))
                    elif a!=b:
                        return None
            elif value!=other:
                return None
        return compare(*differences[0]) if len(differences)==1 else None
    return compare(before.value,after.value)


def _check_id(context_key):
    # AST names and context structure never leave this module as source text.
    return hashlib.sha256(repr(context_key).encode('utf8')).hexdigest()


def _fingerprint(node):
    return hashlib.sha256(ast.dump(node,include_attributes=False).encode('utf8')).hexdigest() if node is not None else None


def _context_dump(context):
    if context is None:
        return None
    if '_semantic_dump' not in context:
        if 'canonical' in context:
            context['_semantic_dump']=repr(context['canonical'])
        else:
            node=context['node']
            context['_semantic_dump']=(output_signature(node) if _context_is_output(context) else
                                       _context_raw_dump(context))
    return context['_semantic_dump']


def _context_is_output(context):
    if context is None:
        return False
    if '_is_output' not in context:
        context['_is_output']=_score_output(context['node'])
    return context['_is_output']


def _context_raw_dump(context):
    if context is None:
        return None
    if '_raw_dump' not in context:
        context['_raw_dump']=ast.dump(context['node'],include_attributes=False)
    return context['_raw_dump']


def _covered_dump(context):
    if '_covered_dump' not in context:
        context['_covered_dump']=tuple(ast.dump(node,include_attributes=False) for node in context['covered_nodes'])
    return context['_covered_dump']


def _context_fingerprint(context):
    if context is None:
        return None
    if '_fingerprint' not in context:
        context['_fingerprint']=hashlib.sha256(_context_dump(context).encode('utf8')).hexdigest()
    return context['_fingerprint']


def _context_scaling(before,after):
    if before and after and 'canonical' in before and 'canonical' in after:
        old,new=simple_factor(before),simple_factor(after)
        if old is not None and new is not None and before['core']==after['core'] and not _equal_values(old,new):
            return {'operation':'added_multiplier' if old==1 else 'removed_multiplier' if new==1 else 'changed_multiplier',
                    'reference_factor':old,'current_factor':new}
        return None
    return _metric_scaling(before['node'] if before else None,after['node'] if after else None)


def _ordinary_strings(tokens, values, contexts=()):
    allowed = [item['node'] for symbol,item in values.items()
               if PARAMETERS[symbol].get('value_kind')=='window_pattern']
    allowed.extend(item['node'] for item in contexts if _context_is_output(item))
    return [token.string for token in tokens if token.type==tokenize.STRING and not any(
        (node.lineno,node.col_offset)<=token.start and token.end<=
        (getattr(node,'end_lineno',node.lineno),getattr(node,'end_col_offset',node.col_offset)) for node in allowed)]


def interpret_change(path, reference_lines, current_lines, *, cache=None):
    """Return supported observations, preserving unknowns without source text."""
    if path not in OBSERVED_PATHS:
        return unknown_semantic('unsupported_path','路径不在本轮支持的固定文件范围内。')
    try:
        old_source,new_source = _source(reference_lines),_source(current_lines)
        prepare = cache.prepare if isinstance(cache,SemanticCache) else _prepare
        old = prepare(old_source)
        new = old if old_source==new_source else prepare(new_source)
    except ValueError as exc:
        allowed = {'semantic_source_unavailable','semantic_byte_bound','semantic_line_bound','semantic_ast_bound','semantic_token_bound'}
        code = str(exc) if str(exc) in allowed else 'semantic_parse_error'
        return unknown_semantic(code,'源码不可用、超出有界分析范围或无法可靠解析，未解释其影响。')
    except (SyntaxError,tokenize.TokenError,IndentationError,RecursionError,MemoryError,UnicodeError):
        return unknown_semantic('semantic_parse_error','源码语法、词法或编码无法可靠解析，未解释其影响。')
    old_tree,new_tree = old['tree'],new['tree']
    old_tokens,new_tokens = old['tokens'],new['tokens']
    old_values,new_values = old['values'],new['values']
    old_issues,new_issues = [dict(issue) for issue in old['issues']],[dict(issue) for issue in new['issues']]
    change_issues = []
    old_directives = [(token.string,token.start) for token in old_tokens
                      if token.type==tokenize.COMMENT and _DIRECTIVE.search(token.string)]
    new_directives = [(token.string,token.start) for token in new_tokens
                      if token.type==tokenize.COMMENT and _DIRECTIVE.search(token.string)]
    if old_directives!=new_directives:
        change_issues.append(_issue('sensitive_comment_directive','类型、编码或工具指令注释发生变化或移动，不能解释为普通注释变化。'))
    old_strings = _ordinary_strings(old_tokens,old_values,old['contexts'])
    new_strings = _ordinary_strings(new_tokens,new_values,new['contexts'])
    if old_strings!=new_strings:
        change_issues.append(_issue('string_token_change','字符串或文档字符串表示发生变化，未当作普通注释。'))
    facts = []
    for symbol,definition in PARAMETERS.items():
        before,after = old_values.get(symbol),new_values.get(symbol)
        if before is None or after is None:
            if before is not None or after is not None:
                change_issues.append(_issue('parameter_presence_changed','代码中的 '+symbol+' 缺少一侧可比的有界赋值，未补默认值。'))
            continue
        changed = not _equal_values(before['value'],after['value'])
        facts.append({**definition,'symbol':symbol,'reference_value':before['value'],'current_value':after['value'],
            'reference_lines':_lines(before['node']),'current_lines':_lines(after['node']),
            'changed':changed,'value_kind':definition.get('value_kind','numeric'),
            'explanation':'代码中的'+definition['label']+('赋值发生变化；仍需核实运行是否采用。' if changed else '在两侧支持赋值中相同；不证明实际运行配置一致。')})
    old_contexts = {item['key']:item for item in old['contexts']}
    new_contexts = {item['key']:item for item in new['contexts']}
    old_families = Counter(key[0] for key in old_contexts)
    new_families = Counter(key[0] for key in new_contexts)
    ambiguous_families = {_check_id(key) for key in old_families.keys()|new_families.keys()
                          if old_families[key]>1 or new_families[key]>1}
    expression_checks = []
    layout_changed=False
    equivalent_rewrite=False
    for context_key in dict.fromkeys([*old_contexts,*new_contexts]):
        before_context,after_context = old_contexts.get(context_key),new_contexts.get(context_key)
        before = before_context['node'] if before_context else None
        after = after_context['node'] if after_context else None
        left,right = _context_dump(before_context),_context_dump(after_context)
        equivalent = bool(before_context and after_context and 'canonical' in before_context and
            'canonical' in after_context and left==right and
            _covered_dump(before_context)!=_covered_dump(after_context))
        equivalent_rewrite = equivalent_rewrite or equivalent
        context = (after_context or before_context)['context']
        if before_context and after_context and before_context['context']!=after_context['context']:
            context = 'unknown'
        identity = _check_id(context_key)
        family = _check_id(context_key[0])
        effect='numeric'
        if _context_is_output(before_context):
            raw_changed=_context_raw_dump(before_context)!=_context_raw_dump(after_context)
            effect=output_effect(before,after,_metric_scaling) if raw_changed else 'format'
            layout_changed = layout_changed or effect=='format' and raw_changed
        elif _context_is_output(after_context):
            effect='unknown'
        fingerprints = {'check_id':identity,'family_id':family,'identity_ambiguous':family in ambiguous_families,
                        'reference_fingerprint':_context_fingerprint(before_context),
                        'current_fingerprint':_context_fingerprint(after_context),'score_effect':effect}
        expression_checks.append({**fingerprints,'context':context,'changed':left!=right,'equivalent_rewrite':equivalent,
            'reference_lines':_lines(before),'current_lines':_lines(after)})
        if left!=right:
            kind = 'training_expression' if context=='training' else 'metric_expression'
            labels = {'training':'训练过程表达式','evaluation':'评测过程表达式',
                      'reporting':'成绩计算与输出表达式','unknown':'用途未确定的损失表达式'}
            observation = {**fingerprints,'kind':kind,'context':context,'label':labels[context],'symbol':None,
                'reference_value':None,'current_value':None,'unit':'','reference_lines':_lines(before),'current_lines':_lines(after),
                'changed':True,'value_kind':'code_structure','explanation':'代码中的'+labels[context]+'发生变化；未执行或确认其数值影响。'}
            scaling = _context_scaling(before_context,after_context)
            if scaling is not None:
                observation['scaling'] = scaling
            facts.append(observation)
            if context=='unknown':
                change_issues.append(_issue('expression_context_unknown','该损失表达式缺少明确的训练反传或评测用途证据，保留待核查。'))
            elif context!='training':
                change_issues.append(_issue('metric_effect_unverified','仅定位到评测过程或成绩输出变化，未确认实际计算或副作用。'))
    referenced_training = old['referenced_training']|new['referenced_training']
    old_issues.extend(old['dependency'].get('unresolved') or [])
    new_issues.extend(new['dependency'].get('unresolved') or [])
    if referenced_training:
        # This is configuration uncertainty even when the file is unchanged.
        issue = _issue('training_parameter_in_metric_context','训练配置被直接用于损失或评测表达式，不能仅视为训练参数调整。')
        old_issues.append(issue)
        if any(fact['changed'] and fact['symbol'] in referenced_training for fact in facts):
            change_issues.append(issue)
    exact_ast = old_tree is new_tree or _dump(old)==_dump(new)
    supported_ast = exact_ast or _dump(old,masked=True)==_dump(new,masked=True)
    if not supported_ast:
        change_issues.append(_issue('unclassified_code_change','除支持的数值赋值或表达式线索外，还有未解释的代码结构变化。'))
    unresolved = old_issues+new_issues+change_issues
    # De-duplicate fixed causes; no source excerpt enters a reason or note.
    unresolved = [item for index,item in enumerate(unresolved) if item not in unresolved[:index]]
    changed_kinds = {fact['kind'] for fact in facts if fact['changed']}
    comments_changed = ([token.string for token in old_tokens if token.type==tokenize.COMMENT] !=
                        [token.string for token in new_tokens if token.type==tokenize.COMMENT])
    if (exact_ast or supported_ast and not changed_kinds) and not change_issues:
        kind = ('output_format' if layout_changed else 'equivalent_score' if equivalent_rewrite else
                'comment_only' if comments_changed else 'format_only')
    elif len(changed_kinds)==1:
        kind = next(iter(changed_kinds))
    elif changed_kinds:
        kind = 'mixed'
    else:
        kind = 'unclassified'
    status = ('partial' if facts else 'unknown') if unresolved else 'interpreted'
    return {'status':status,'change_status':'unknown' if change_issues else 'interpreted',
            'kind':kind,'facts':facts,'unresolved':unresolved,
            'expression_checks':expression_checks,'expression_checks_complete':True,
            'ambiguous_expression_families':sorted(ambiguous_families),
            'dependency_analysis':{'reference':deepcopy(old['dependency']),'current':deepcopy(new['dependency'])},
            'equivalent_score_rewrite':equivalent_rewrite,
            'note':'仅解释代码中的有界静态线索；未执行源码、训练或复评，未确认实际运行采用这些配置，也未穷尽间接依赖。'}
