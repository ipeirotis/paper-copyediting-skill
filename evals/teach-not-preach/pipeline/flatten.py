"""Flatten \\input/\\include recursively and strip comment-only lines. Usage: flatten.py dir main.tex out.tex"""
import re, sys, pathlib
d, main, out = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
def load(name, depth=0):
    p = d / name
    if not p.exists() and (d / (name + '.tex')).exists(): p = d / (name + '.tex')
    if not p.exists() or depth > 5: return None
    t = p.read_text(errors='ignore')
    t = re.sub(r'(?m)^\s*%.*\n', '', t)
    def rep(m):
        sub = load((m.group(2) or m.group(3)).strip(), depth + 1)
        return sub if sub is not None else m.group(0)
    return re.sub(r'\\(input|include)(?:\{([^}]+)\}|[ \t]+([A-Za-z0-9_\-./]+))', rep, t)
pathlib.Path(out).write_text(load(main))
