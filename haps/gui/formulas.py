"""Safe user formulas for the Features tab: arithmetic and math functions on named design quantities only."""
import ast, math, operator

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Mod: operator.mod}
_FUNCS = {n: getattr(math, n) for n in ("sqrt", "exp", "log", "log10", "sin", "cos", "tan", "atan", "pi", "fabs")}
_FUNCS.update(abs=abs, min=min, max=max)


def evaluate_formula(expr: str, names: dict) -> float:
    def ev(n):
        if isinstance(n, ast.Expression): return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
        if isinstance(n, ast.Name):
            if n.id in names: return names[n.id]
            if n.id in _FUNCS and not callable(_FUNCS[n.id]): return _FUNCS[n.id]
            raise ValueError("unknown name: " + n.id)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS: return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS: return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and not n.keywords:
            return _FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise ValueError("not allowed in a formula: " + ast.dump(n)[:40])
    return float(ev(ast.parse(expr.strip(), mode="eval")))


def design_names(d) -> dict:
    """All numeric quantities a formula may use."""
    out = {}
    for grp in ("mission", "technology", "config"):
        rec = getattr(d.study, grp)
        out.update({k: v for k, v in vars(rec).items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
    if d.cl.feasible:
        out.update({k: v for k, v in vars(d.cl).items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
    out.update({k: v for k, v in d.derived.items() if isinstance(v, (int, float))})
    return out
