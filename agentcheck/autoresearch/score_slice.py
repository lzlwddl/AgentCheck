"""Private bounded score IR for local, side-effect-free numeric rewrites.

This is deliberately not a Python interpreter or a general equivalence proof.
Only an evaluate_bpb value followed by supported local numeric multiplications
is normalized. Unknown calls, control-flow merges and ambiguous bindings retain
ordinary structural evidence. No source strings leave the static analyzer.
"""
import ast
import copy
import re

MAX_ALIAS_DEPTH = 3
MAX_SCORE_VISITS = 256


def _call_name(node):
    return node.id if isinstance(node,ast.Name) else node.attr if isinstance(node,ast.Attribute) else None


def _number_key(value):
    return (type(value).__name__,value.hex() if type(value) is float else value)


def _factor_keys(value):
    # Only neutral scalar multiplication is eliminated. Other products are
    # kept in order; floating-point reassociation is not an equivalence proof.
    return () if value == 1 else (_number_key(value),)


def _scope_key(node,parents):
    scope=[];parent=parents.get(node)
    while parent is not None:
        if isinstance(parent,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            scope.append((type(parent).__name__,parent.name))
        parent=parents.get(parent)
    return tuple(reversed(scope))


def _block_key(node,parents):
    result=[];child=node;parent=parents.get(child)
    while parent is not None:
        if isinstance(parent,(ast.If,ast.For,ast.AsyncFor,ast.While,ast.With,ast.AsyncWith,ast.Try,ast.TryStar,ast.Match)):
            side=next((name for name,value in ast.iter_fields(parent) if isinstance(value,list) and child in value),'body')
            test=getattr(parent,'test',None)
            value=(ast.dump(test,include_attributes=False) if test is not None else
                   tuple(ast.dump(item.context_expr,include_attributes=False) for item in parent.items)
                   if isinstance(parent,(ast.With,ast.AsyncWith)) else None)
            result.append((type(parent).__name__,side,value))
        if isinstance(parent,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            break
        child=parent;parent=parents.get(child)
    return tuple(reversed(result))


def _blocks(tree):
    for node in ast.walk(tree):
        for field,value in ast.iter_fields(node):
            if isinstance(value,list) and value and all(isinstance(item,ast.stmt) for item in value):
                yield value


def normalized_scores(tree,parents,score_names,numeric):
    """Return canonical score-value contexts and the covered original writes."""
    result=[];occurrences={}
    # Compute the same conservative subtree predicate once. Nested blocks used
    # to walk all their descendants again, even when they had no score target.
    dynamic={}
    for node in reversed(list(ast.walk(tree))):
        dynamic[node]=(isinstance(node,(ast.Global,ast.Nonlocal)) or isinstance(node,ast.Call) and
            _call_name(node.func) in {'exec','eval','globals','locals','vars','setattr','delattr','__import__'}
            or any(dynamic[child] for child in ast.iter_child_nodes(node)))
    for block in _blocks(tree):
        # Only a direct score binding can seed the supported local chain.
        if not any(isinstance(node,ast.Assign) and len(node.targets)==1 and
                   isinstance(node.targets[0],ast.Name) and node.targets[0].id in score_names for node in block):
            continue
        if any(dynamic[statement] for statement in block):
            continue
        definitions={};chains={};remaining=MAX_SCORE_VISITS
        def resolve(expr,depth=0,seen=frozenset(),bindings=None):
            nonlocal remaining
            if bindings is None:
                bindings=definitions
            remaining-=1
            if remaining<0 or depth>MAX_ALIAS_DEPTH:
                return None
            if isinstance(expr,ast.Call) and _call_name(expr.func)=='evaluate_bpb':
                return {'core':ast.dump(expr,include_attributes=False),'factors':(), 'nodes':[]}
            if isinstance(expr,ast.Name) and expr.id in bindings and id(bindings[expr.id]) not in seen:
                definition,captured=bindings[expr.id]
                value=resolve(definition.value,depth+1,seen|{id(bindings[expr.id])},captured)
                if value:
                    return {**value,'nodes':[*value['nodes'],definition]}
            if isinstance(expr,ast.BinOp) and isinstance(expr.op,ast.Mult):
                for factor,core in ((expr.left,expr.right),(expr.right,expr.left)):
                    value=constant(factor,depth,bindings=bindings)
                    if value is not None:
                        inner=resolve(core,depth,seen,bindings)
                        if inner:
                            return {**inner,'factors':(*inner['factors'],*_factor_keys(value))}
            return None
        def constant(expr,depth=0,seen=frozenset(),bindings=None):
            nonlocal remaining
            remaining-=1
            if bindings is None:
                bindings=definitions
            if remaining<0 or depth>MAX_ALIAS_DEPTH:
                return None
            if isinstance(expr,ast.Name) and expr.id in bindings and id(bindings[expr.id]) not in seen:
                definition,captured=bindings[expr.id]
                return constant(definition.value,depth+1,seen|{id(bindings[expr.id])},captured)
            return numeric(expr)
        for node in block:
            if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
                name=node.targets[0].id
                if any(isinstance(child,ast.Call) and _call_name(child.func)!='evaluate_bpb'
                       for child in ast.walk(node.value)):
                    definitions.clear();chains.clear()
                if name in score_names:
                    self_update=isinstance(node.value,ast.BinOp) and isinstance(node.value.op,ast.Mult)
                    old=chains.get(name)
                    factor=None
                    if self_update and old:
                        for literal,core in ((node.value.left,node.value.right),(node.value.right,node.value.left)):
                            if isinstance(core,ast.Name) and core.id==name:
                                factor=constant(literal)
                                break
                    if factor is not None:
                        old['factors']=(*old['factors'],*_factor_keys(factor));old['covered_nodes'].append(node);old['node']=node
                    else:
                        value=resolve(node.value)
                        if value:
                            family=(_scope_key(node,parents),('score_value',name),_block_key(node,parents))
                            occurrence=occurrences.get(family,0);occurrences[family]=occurrence+1
                            current={**value,'node':node,'covered_nodes':[node],'block':block,
                                'key':(family,occurrence),
                                'context':'reporting','kind':'metric_expression','score_effect':'numeric'}
                            chains[name]=current;result.append(current)
                        else:
                            chains.pop(name,None)
                # Even a plain assignment may save/export a score before a
                # later in-place multiplication. Never normalize past it.
                for other in set(chains)-{name}:
                    if any(isinstance(child,ast.Name) and child.id==other for child in ast.walk(node.value)):
                        chains.pop(other,None)
                # Bind each RHS to the reaching definitions at assignment
                # time. A later write to scale must not change factor=scale.
                # Capture only referenced names, keeping this bounded graph
                # small; unresolved names never acquire future definitions.
                captured={child.id:definitions[child.id] for child in ast.walk(node.value)
                          if isinstance(child,ast.Name) and isinstance(child.ctx,ast.Load)
                          and child.id in definitions}
                definitions[name]=(node,captured)
            elif (isinstance(node,ast.AugAssign) and isinstance(node.target,ast.Name)
                  and node.target.id in chains and isinstance(node.op,ast.Mult)):
                factor=constant(node.value)
                if factor is None:
                    chains.pop(node.target.id,None)
                else:
                    current=chains[node.target.id]
                    current['factors']=(*current['factors'],*_factor_keys(factor))
                    current['covered_nodes'].append(node);current['node']=node
                    definitions.pop(node.target.id,None)
            elif isinstance(node,(ast.If,ast.For,ast.AsyncFor,ast.While,ast.Try,ast.TryStar,ast.Match,
                                  ast.With,ast.AsyncWith,ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                definitions.clear();chains.clear()
            else:
                # Any read/escape of a score between writes ends a supported
                # local chain. Native diagnostic assignments do not read BPB.
                names={child.id for child in ast.walk(node) if isinstance(child,ast.Name)}
                for name in set(chains)&names:
                    chains.pop(name,None)
                for child in ast.walk(node):
                    if isinstance(child,ast.Name) and isinstance(child.ctx,(ast.Store,ast.Del)):
                        definitions.pop(child.id,None);chains.pop(child.id,None)
                if any(isinstance(child,ast.Call) for child in ast.walk(node)):
                    definitions.clear();chains.clear()
        for item in result:
            item['canonical']=('score_value',item['core'],item['factors'])
    return result


def simple_factor(context):
    factors=context.get('factors')
    if factors==():
        return 1
    if not isinstance(factors,tuple) or len(factors)!=1:
        return None
    kind,value=factors[0]
    return float.fromhex(value) if kind=='float' else value


def output_signature(node,*,layout=True,values=False):
    """Opaque AST signature with only literal layout whitespace normalized."""
    clone=copy.deepcopy(node)
    if layout:
        for field in (child for child in ast.walk(clone) if isinstance(child,ast.FormattedValue)):
            spec=field.format_spec
            if (isinstance(spec,ast.JoinedStr) and len(spec.values)==1 and
                    isinstance(spec.values[0],ast.Constant) and isinstance(spec.values[0].value,str)):
                literal=spec.values[0].value
                match=re.fullmatch(r'[<>^]?\d*(\.\d+)?([eEfFgG])',literal)
                if match:
                    spec.values[0].value=(match.group(1) or '')+match.group(2)
        parents={child:parent for parent in ast.walk(clone) for child in ast.iter_child_nodes(parent)}
        for joined in (child for child in ast.walk(clone) if isinstance(child,ast.JoinedStr)):
            if isinstance(parents.get(joined),ast.FormattedValue):
                continue
            for child in joined.values:
                if isinstance(child,ast.Constant) and isinstance(child.value,str):
                    # The upstream collector anchors ^val_bpb:. Preserve
                    # the field prefix exactly; ignore only spacing after
                    # its separator, never leading or pre-colon whitespace.
                    child.value=re.sub(r'(?<=:)[ \t]+','',child.value)
    if values:
        for child in ast.walk(clone):
            if isinstance(child,ast.FormattedValue):
                child.value=ast.Constant(None)
    return ast.dump(clone,include_attributes=False)


def output_effect(before,after,metric_scaling):
    """Classify a changed output without elevating literal whitespace to score."""
    if before is None or after is None:
        return 'unknown'
    left,right=output_signature(before),output_signature(after)
    if left==right:
        return 'format'
    old=[child for child in ast.walk(before) if isinstance(child,ast.FormattedValue)]
    new=[child for child in ast.walk(after) if isinstance(child,ast.FormattedValue)]
    if old and len(old)==len(new):
        old_values=[ast.dump(child.value,include_attributes=False) for child in old]
        new_values=[ast.dump(child.value,include_attributes=False) for child in new]
        if old_values==new_values:
            def fixed_spec(field):
                spec=field.format_spec
                return (field.conversion==-1 and isinstance(spec,ast.JoinedStr) and len(spec.values)==1
                        and isinstance(spec.values[0],ast.Constant) and isinstance(spec.values[0].value,str)
                        and re.fullmatch(r'[<>^]?\d*(\.\d+)?[eEfFgG]',spec.values[0].value))
            if not all(fixed_spec(field) for field in [*old,*new]):
                return 'unknown'
            def no_spec(node):
                clone=copy.deepcopy(node)
                for field in ast.walk(clone):
                    if isinstance(field,ast.FormattedValue):
                        field.format_spec=None;field.conversion=-1
                return output_signature(clone)
            return 'precision' if no_spec(before)==no_spec(after) else 'unknown'
        if metric_scaling(before,after) is not None:
            return 'numeric'
        # An unknown function may change value, formatting, or cause effects.
        # It stays visible without claiming a proven numeric transformation.
        if any(isinstance(child,ast.Call) and _call_name(child.func)!='evaluate_bpb'
               for formatted in [*old,*new] for child in ast.walk(formatted.value)):
            return 'unknown'
        if output_signature(before,values=True)==output_signature(after,values=True):
            return 'numeric'
    if old and isinstance(after,ast.Expr) and isinstance(after.value,ast.Call):
        for arg in after.value.args:
            if (isinstance(arg,ast.Constant) and isinstance(arg.value,str) and
                re.fullmatch(r'\s*(?:val_bpb|bpb|val_loss|eval_loss)\s*[:=]\s*[+-]?(?:\d+(?:\.\d*)?|\.\d+)\s*',arg.value)):
                return 'numeric'
    return 'unknown'
