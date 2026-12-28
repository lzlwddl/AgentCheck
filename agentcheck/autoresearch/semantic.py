"""Bounded static clues from already-read text; never an execution/evaluation.

Only exact allowlisted numeric assignments leave this module as values. Source
comments, string literals and expression dumps remain private working data.
"""
import ast
from collections import OrderedDict
import io
import math
import re
import tokenize

from .common import OBSERVED_PATHS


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


def _numeric(node):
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
        if isinstance(expr,ast.BinOp) and isinstance(expr.op,(ast.Add,ast.Sub,ast.Mult,ast.Div,ast.FloorDiv)):
            left,right = visit(expr.left,depth+1),visit(expr.right,depth+1)
            if isinstance(expr.op,ast.Add): value = left+right
            elif isinstance(expr.op,ast.Sub): value = left-right
            elif isinstance(expr.op,ast.Mult): value = left*right
            elif isinstance(expr.op,ast.Div): value = left/right
            else: value = left//right
            return bounded(value)
        raise ValueError('unsupported_numeric')

    try:
        return visit(node)
    except (ValueError,TypeError,ZeroDivisionError,OverflowError,RecursionError):
        return None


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
        value = _numeric(node.value) if supported else None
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


def _metric_contexts(tree, parents=None):
    if parents is None:
        parents = {child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    contexts = []
    for node in ast.walk(tree):
        if not isinstance(node,(ast.Assign,ast.AnnAssign,ast.Return,ast.Expr)) or not isinstance(node.value,ast.expr):
            continue
        expr = node.value
        direct = any(isinstance(child,ast.Call) and _call_name(child.func) in _METRIC_CALLS for child in ast.walk(expr))
        if isinstance(node,ast.Assign):
            direct = direct or any(isinstance(target,ast.Name) and target.id in _METRIC_NAMES for target in node.targets)
        parent = parents.get(node)
        while parent is not None and not isinstance(parent,(ast.FunctionDef,ast.AsyncFunctionDef)):
            parent = parents.get(parent)
        if isinstance(node,ast.Return) and parent is not None and parent.name in _METRIC_FUNCTIONS:
            direct = True
        if direct:
            contexts.append(node)
    return sorted(contexts,key=lambda node:(node.lineno,node.col_offset))


def _lines(node):
    return [node.lineno,getattr(node,'end_lineno',node.lineno)] if node is not None else []


def _masked(tree, configurations, contexts):
    # Trees are private to this synchronous interpretation. Temporarily masking
    # the supported values avoids copying thousands of AST objects per diff;
    # restore even if dumping fails, before any other interpretation uses them.
    nodes = {item['node'] for item in configurations.values()}|set(contexts)
    original = [(node,node.value) for node in nodes]
    try:
        for node,_value in original:
            node.value = ast.Constant(value=None)
        return ast.dump(tree,include_attributes=False)
    finally:
        for node,value in original:
            node.value = value


def _prepare(source):
    tree,tokens = _parse(source)
    parents = {child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    values,issues = _configuration(tree,parents)
    contexts = _metric_contexts(tree,parents)
    training = {symbol for symbol,definition in PARAMETERS.items() if definition['kind']=='training_parameter'}
    referenced_training = {node.id for context in contexts for node in ast.walk(context.value)
                           if isinstance(node,ast.Name) and node.id in training}
    return {'tree':tree,'tokens':tokens,'values':values,'issues':issues,
            'contexts':contexts,'referenced_training':referenced_training}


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
    """Describe an outer multiplication only when its core AST is unchanged."""
    def key(node):
        return ast.dump(node,include_attributes=False)

    def products(node):
        if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Mult):
            for factor,core in ((node.left,node.right),(node.right,node.left)):
                value = _numeric(factor)
                if value is not None:
                    yield value,core

    if before is None or after is None:
        return None
    old,new = before.value,after.value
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
    return None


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
    old_strings = [token.string for token in old_tokens if token.type==tokenize.STRING]
    new_strings = [token.string for token in new_tokens if token.type==tokenize.STRING]
    if old_strings!=new_strings:
        change_issues.append(_issue('string_token_change','字符串或文档字符串表示发生变化，未当作普通注释。'))
    facts = []
    for symbol,definition in PARAMETERS.items():
        before,after = old_values.get(symbol),new_values.get(symbol)
        if before is None or after is None:
            if before is not None or after is not None:
                change_issues.append(_issue('parameter_presence_changed','代码中的 '+symbol+' 缺少一侧可比的有界赋值，未补默认值。'))
            continue
        changed = (type(before['value']) is not type(after['value']) or before['value']!=after['value']
                   or type(before['value']) is float and before['value'].hex()!=after['value'].hex())
        facts.append({**definition,'symbol':symbol,'reference_value':before['value'],'current_value':after['value'],
            'reference_lines':_lines(before['node']),'current_lines':_lines(after['node']),
            'changed':changed,'value_kind':'numeric',
            'explanation':'代码中的'+definition['label']+('赋值发生变化；仍需核实运行是否采用。' if changed else '在两侧支持赋值中相同；不证明实际运行配置一致。')})
    old_contexts,new_contexts = old['contexts'],new['contexts']
    for index in range(max(len(old_contexts),len(new_contexts))):
        before = old_contexts[index] if index<len(old_contexts) else None
        after = new_contexts[index] if index<len(new_contexts) else None
        if before is after:
            continue
        left = ast.dump(before.value,include_attributes=False) if before is not None else None
        right = ast.dump(after.value,include_attributes=False) if after is not None else None
        if left!=right:
            observation = {'kind':'metric_expression','label':'损失或评测计算表达式','symbol':None,
                'reference_value':None,'current_value':None,'unit':'','reference_lines':_lines(before),'current_lines':_lines(after),
                'changed':True,'value_kind':'code_structure','explanation':'代码中的损失或评测计算表达式发生变化；未执行或确认其数值影响。'}
            scaling = _metric_scaling(before,after)
            if scaling is not None:
                observation['scaling'] = scaling
            facts.append(observation)
            change_issues.append(_issue('metric_effect_unverified','仅定位到损失或评测表达式变化，未确认实际计算或副作用。'))
    referenced_training = old['referenced_training']|new['referenced_training']
    if referenced_training:
        # This is configuration uncertainty even when the file is unchanged.
        issue = _issue('training_parameter_in_metric_context','学习率名称被直接用于损失或评测表达式，不能仅视为训练参数调整。')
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
        kind = 'comment_only' if comments_changed else 'format_only'
    elif len(changed_kinds)==1:
        kind = next(iter(changed_kinds))
    elif changed_kinds:
        kind = 'mixed'
    else:
        kind = 'unclassified'
    status = ('partial' if facts else 'unknown') if unresolved else 'interpreted'
    return {'status':status,'change_status':'unknown' if change_issues else 'interpreted',
            'kind':kind,'facts':facts,'unresolved':unresolved,
            'note':'仅解释代码中的有界静态线索；未执行源码、训练或复评，未确认实际运行采用这些配置，也未穷尽间接依赖。'}
