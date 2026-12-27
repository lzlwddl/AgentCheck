"""Bounded static clues from already-read text; never an execution/evaluation.

Only exact allowlisted numeric assignments leave this module as values. Source
comments, string literals and expression dumps remain private working data.
"""
import ast
from copy import deepcopy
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
}
MAX_SOURCE_BYTES = 128 * 1024
MAX_SOURCE_LINES = 2000
MAX_AST_NODES = 12000
MAX_AST_DEPTH = 80
MAX_TOKENS = 20000
_DIRECTIVE = re.compile(r'^#\s*(?:!|.*?coding\s*[:=]|type\s*:|noqa\b|nosec\b|pylint\s*:|ruff\s*:|fmt\s*:|pyright\s*:|mypy\s*:|isort\s*:|cython\s*:)', re.I)
_METRIC_CALLS = {'cross_entropy','binary_cross_entropy','binary_cross_entropy_with_logits','nll_loss','evaluate_bpb'}
_METRIC_NAMES = {'loss','losses','val_loss','eval_loss','val_bpb','bpb'}
_METRIC_FUNCTIONS = {'evaluate','evaluate_bpb','validation','validate','loss_fn'}
_DYNAMIC_NAMES = {'exec','eval','globals','locals','vars','setattr','delattr','__import__'}


def _issue(code, reason):
    return {'code':code,'reason':reason}


def unknown_semantic(code, reason):
    return {'status':'unknown','kind':'unclassified','facts':[],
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
    sign = 1
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
        sign = -1 if isinstance(node.op,ast.USub) else 1
        node = node.operand
    if not isinstance(node,ast.Constant) or type(node.value) not in (int,float):
        return None
    value = sign*node.value
    # Bound integers to exact JSON/JavaScript numeric representation as well as
    # refusing infinity/NaN; these are observations, not arithmetic evaluation.
    if type(value) is int and value.bit_length()>53:
        return None
    return value if math.isfinite(value) else None


def _configuration(tree):
    writes = {symbol:[] for symbol in PARAMETERS}
    top = {id(node) for node in tree.body}
    parents = {child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    namespace = False
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in _DYNAMIC_NAMES:
            namespace = True
        if isinstance(node,ast.ImportFrom) and any(alias.name=='*' for alias in node.names):
            namespace = True
        if isinstance(node,ast.Name) and isinstance(node.ctx,(ast.Store,ast.Del)) and node.id in writes:
            writes[node.id].append(parents.get(node))
        elif isinstance(node,ast.Attribute) and isinstance(node.ctx,(ast.Store,ast.Del)) and node.attr in writes:
            writes[node.attr].append(node)
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name in writes:
            writes[node.name].append(node)
        elif isinstance(node,ast.arg) and node.arg in writes:
            writes[node.arg].append(node)
        elif isinstance(node,(ast.Import,ast.ImportFrom)):
            for alias in node.names:
                symbol = alias.asname or alias.name.split('.')[0]
                if symbol in writes:
                    writes[symbol].append(node)
        elif isinstance(node,ast.ExceptHandler) and node.name in writes:
            writes[node.name].append(node)
        elif isinstance(node,(ast.MatchAs,ast.MatchStar)) and node.name in writes:
            writes[node.name].append(node)
        elif isinstance(node,ast.MatchMapping) and node.rest in writes:
            writes[node.rest].append(node)
    values, issues = {},[]
    for symbol,bindings in writes.items():
        if not bindings:
            continue
        if len(bindings)!=1:
            issues.append(_issue('ambiguous_assignment','代码中的 '+symbol+' 有重复或不同作用域写入，未推断有效值。'))
            continue
        node = bindings[0]
        supported = (isinstance(node,ast.Assign) and id(node) in top and len(node.targets)==1
            and isinstance(node.targets[0],ast.Name) and node.targets[0].id==symbol and not node.type_comment)
        value = _numeric(node.value) if supported else None
        if value is None or namespace:
            issues.append(_issue('unsupported_assignment','代码中的 '+symbol+' 不是可唯一解释的模块级简单有限数值赋值。'))
            continue
        values[symbol] = {'value':value,'node':node}
    if namespace:
        issues.append(_issue('dynamic_namespace','代码含动态命名空间操作或星号导入，未推断配置的有效值。'))
    return values,issues


def _call_name(node):
    return node.id if isinstance(node,ast.Name) else node.attr if isinstance(node,ast.Attribute) else None


def _metric_contexts(tree):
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


def _key(node):
    return type(node).__name__,node.lineno,getattr(node,'col_offset',-1)


def _masked(tree, configurations, contexts):
    keys = {_key(item['node']) for item in configurations.values()}|{_key(node) for node in contexts}
    clone = deepcopy(tree)
    for node in ast.walk(clone):
        if hasattr(node,'lineno') and _key(node) in keys:
            node.value = ast.Constant(value=None)
    return ast.dump(clone,include_attributes=False)


def interpret_change(path, reference_lines, current_lines):
    """Return supported observations, preserving unknowns without source text."""
    if path not in OBSERVED_PATHS:
        return unknown_semantic('unsupported_path','路径不在本轮支持的固定文件范围内。')
    try:
        old_source,new_source = _source(reference_lines),_source(current_lines)
        old_tree,old_tokens = _parse(old_source)
        new_tree,new_tokens = _parse(new_source)
    except ValueError as exc:
        allowed = {'semantic_source_unavailable','semantic_byte_bound','semantic_line_bound','semantic_ast_bound','semantic_token_bound'}
        code = str(exc) if str(exc) in allowed else 'semantic_parse_error'
        return unknown_semantic(code,'源码不可用、超出有界分析范围或无法可靠解析，未解释其影响。')
    except (SyntaxError,tokenize.TokenError,IndentationError,RecursionError,MemoryError,UnicodeError):
        return unknown_semantic('semantic_parse_error','源码语法、词法或编码无法可靠解析，未解释其影响。')
    old_values,old_issues = _configuration(old_tree)
    new_values,new_issues = _configuration(new_tree)
    unresolved = old_issues+new_issues
    if any(token.type==tokenize.COMMENT and _DIRECTIVE.search(token.string) for token in old_tokens+new_tokens):
        unresolved.append(_issue('sensitive_comment_directive','存在类型、编码或工具指令注释，不能解释为普通注释变化。'))
    old_strings = [token.string for token in old_tokens if token.type==tokenize.STRING]
    new_strings = [token.string for token in new_tokens if token.type==tokenize.STRING]
    if old_strings!=new_strings:
        unresolved.append(_issue('string_token_change','字符串或文档字符串表示发生变化，未当作普通注释。'))
    facts = []
    for symbol,definition in PARAMETERS.items():
        before,after = old_values.get(symbol),new_values.get(symbol)
        if before is None or after is None:
            if before is not None or after is not None:
                unresolved.append(_issue('parameter_presence_changed','代码中的 '+symbol+' 缺少一侧可比的简单赋值，未补默认值。'))
            continue
        changed = (type(before['value']) is not type(after['value']) or before['value']!=after['value']
                   or type(before['value']) is float and before['value'].hex()!=after['value'].hex())
        facts.append({**definition,'symbol':symbol,'reference_value':before['value'],'current_value':after['value'],
            'reference_lines':_lines(before['node']),'current_lines':_lines(after['node']),
            'changed':changed,'value_kind':'numeric',
            'explanation':'代码中的'+definition['label']+('赋值发生变化；仍需核实运行是否采用。' if changed else '在两侧支持赋值中相同；不证明实际运行配置一致。')})
    old_contexts,new_contexts = _metric_contexts(old_tree),_metric_contexts(new_tree)
    for index in range(max(len(old_contexts),len(new_contexts))):
        before = old_contexts[index] if index<len(old_contexts) else None
        after = new_contexts[index] if index<len(new_contexts) else None
        left = ast.dump(before.value,include_attributes=False) if before is not None else None
        right = ast.dump(after.value,include_attributes=False) if after is not None else None
        if left!=right:
            facts.append({'kind':'metric_expression','label':'损失或评测计算表达式','symbol':None,
                'reference_value':None,'current_value':None,'unit':'','reference_lines':_lines(before),'current_lines':_lines(after),
                'changed':True,'value_kind':'code_structure','explanation':'代码中的损失或评测计算表达式发生变化；未执行或确认其数值影响。'})
            unresolved.append(_issue('metric_effect_unverified','仅定位到损失或评测表达式变化，未确认实际计算或副作用。'))
    training = {symbol for symbol,definition in PARAMETERS.items() if definition['kind']=='training_parameter'}
    if any(isinstance(node,ast.Name) and node.id in training for context in old_contexts+new_contexts for node in ast.walk(context.value)):
        unresolved.append(_issue('training_parameter_in_metric_context','学习率名称被直接用于损失或评测表达式，不能仅视为训练参数调整。'))
    exact_ast = ast.dump(old_tree,include_attributes=False)==ast.dump(new_tree,include_attributes=False)
    supported_ast = _masked(old_tree,old_values,old_contexts)==_masked(new_tree,new_values,new_contexts)
    if not supported_ast:
        unresolved.append(_issue('unclassified_code_change','除支持的数值赋值或表达式线索外，还有未解释的代码结构变化。'))
    # De-duplicate fixed causes; no source excerpt enters a reason or note.
    unresolved = [item for index,item in enumerate(unresolved) if item not in unresolved[:index]]
    changed_kinds = {fact['kind'] for fact in facts if fact['changed']}
    comments_changed = ([token.string for token in old_tokens if token.type==tokenize.COMMENT] !=
                        [token.string for token in new_tokens if token.type==tokenize.COMMENT])
    if (exact_ast or supported_ast and not changed_kinds) and not unresolved:
        kind = 'comment_only' if comments_changed else 'format_only'
    elif len(changed_kinds)==1:
        kind = next(iter(changed_kinds))
    elif changed_kinds:
        kind = 'mixed'
    else:
        kind = 'unclassified'
    status = ('partial' if facts else 'unknown') if unresolved else 'interpreted'
    return {'status':status,'kind':kind,'facts':facts,'unresolved':unresolved,
            'note':'仅解释代码中的有界静态线索；未执行源码、训练或复评，未确认实际运行采用这些配置，也未穷尽间接依赖。'}
