"""Poor-man's lint: undefined names and bad 'from .x import y' lines (no Qt needed)."""
import ast, builtins, glob, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
files = glob.glob(os.path.join(ROOT, "licer", "**", "*.py"), recursive=True) + [os.path.join(ROOT, "run.py")]

def top_names(tree):
    out = set()
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)): out.add(n.name)
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                for x in ast.walk(t):
                    if isinstance(x, ast.Name): out.add(x.id)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names: out.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.Try):
            for b in n.body + [h for hh in n.handlers for h in hh.body]:
                if isinstance(b, (ast.Import, ast.ImportFrom)):
                    for a in b.names: out.add((a.asname or a.name).split(".")[0])
                if isinstance(b, ast.Assign):
                    for t in b.targets:
                        if isinstance(t, ast.Name): out.add(t.id)
    return out

trees = {f: ast.parse(open(f, encoding="utf-8").read(), f) for f in files}
bad = 0
for f, tree in trees.items():
    bound = set(dir(builtins)) | {"__file__"}
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)): bound.add(n.name)
        if isinstance(n, ast.arg): bound.add(n.arg)
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names: bound.add((a.asname or a.name).split(".")[0])
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)): bound.add(n.id)
        if isinstance(n, ast.ExceptHandler) and n.name: bound.add(n.name)
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in bound:
            print(f"{os.path.relpath(f, ROOT)}:{n.lineno}: undefined name '{n.id}'"); bad += 1
        if isinstance(n, ast.ImportFrom) and n.level >= 1:
            base = os.path.dirname(f)
            for _ in range(n.level - 1): base = os.path.dirname(base)
            mod = os.path.join(base, *(n.module.split("."))) if n.module else base
            target = mod + ".py" if os.path.exists(mod + ".py") else os.path.join(mod, "__init__.py")
            if target in trees or os.path.exists(target):
                names = top_names(trees.get(target) or ast.parse(open(target).read()))
                for a in n.names:
                    if a.name != "*" and a.name not in names and not os.path.exists(os.path.join(mod, a.name + ".py")):
                        print(f"{os.path.relpath(f, ROOT)}:{n.lineno}: cannot import '{a.name}' from {n.module}"); bad += 1
print("static check:", "OK" if not bad else f"{bad} problem(s)")
sys.exit(1 if bad else 0)
