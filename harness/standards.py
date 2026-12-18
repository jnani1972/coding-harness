"""`harness standards [files…]` — the complexity budget and the header rule, measured on Python's own AST
(design H-0001 §4.6 `standards`; docs/04-coding-standards.md is the rule, this is its measure).

Per file: no module docstring (a non-empty file other than `__init__.py`) → no header block; per function (any
depth — a nested def is its own record and is not counted in its parent's nesting): lines from the `def` line to
its end (decorators excluded) over `max_function_lines`; nesting over `max_nesting`, counting compound statements
(if / for / while / with / try / match), an `elif` chain as ONE level — told from `else:` + a nested `if` by
column (an `elif`'s If node starts in its parent's column; the nested one is indented); and a comment token inside
any function or class span that does not start with a `[standards] markers` entry. Comments are read as TOKENS,
so a `#` inside a string is never a comment.

`problems()` judges one text, so the commit gate can judge the STAGED blob (the source read the work tree: a
partial stage was judged on the wrong text). With no file arguments the subcommand judges the staged A/C/M files
in `[standards] paths` minus `skip`, from the index. `judged()` and `STAGED` are the one file-selection rule, read
by check-commit too (arch C6: the two once judged different file sets).
"""
import ast
import io
import os
import tokenize

from . import proc
from .paths import any_match

STAGED = "ACM"
COMPOUND = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.TryStar, ast.Match)
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _is_elif(node):
    tail = getattr(node, "orelse", [])
    return isinstance(node, ast.If) and len(tail) == 1 and isinstance(tail[0], ast.If) \
        and tail[0].col_offset == node.col_offset


def _blocks(node):
    blocks = [getattr(node, "body", []), getattr(node, "finalbody", [])]
    blocks += [h.body for h in getattr(node, "handlers", [])] + [c.body for c in getattr(node, "cases", [])]
    return blocks if _is_elif(node) else blocks + [getattr(node, "orelse", [])]


def _depth(stmts, level):
    return max((_stmt_depth(s, level) for s in stmts), default=level)


def _stmt_depth(node, level):
    if not isinstance(node, COMPOUND):
        return level
    deepest = max(_depth(block, level + 1) for block in _blocks(node))
    return max(deepest, _stmt_depth(node.orelse[0], level)) if _is_elif(node) else deepest


def _function_problems(path, tree, limits):
    out = []
    for fn in (n for n in ast.walk(tree) if isinstance(n, DEFS)):
        lines, depth = fn.end_lineno - fn.lineno + 1, _depth(fn.body, 0)
        if lines > limits["max_function_lines"]:
            out.append(f"{path}:{fn.lineno} {fn.name}: {lines} lines (budget {limits['max_function_lines']})")
        if depth > limits["max_nesting"]:
            out.append(f"{path}:{fn.lineno} {fn.name}: nesting {depth} (budget {limits['max_nesting']})")
    return out


def _comment_problems(path, tree, text, markers):
    spans = [(n.lineno, n.end_lineno) for n in ast.walk(tree) if isinstance(n, DEFS + (ast.ClassDef,))]
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        inside = any(a <= tok.start[0] <= b for a, b in spans)
        if tok.type == tokenize.COMMENT and inside and not tok.string.startswith(tuple(markers)):
            out.append(f"{path}:{tok.start[0]} comment inside a body — move its rationale to the header block")
    return out


def problems(path, text, limits):
    """Return the standards problems of Python `text` (named `path`) under the `[standards]` table `limits`."""
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [f"{path}: does not parse: {exc}"]
    out = []
    if text.strip() and os.path.basename(path) != "__init__.py" and ast.get_docstring(tree) is None:
        out.append(f"{path}: no header block (module docstring: what and why)")
    return out + _function_problems(path, tree, limits) + _comment_problems(path, tree, text, limits["markers"])


def judged(limits, path):
    """Return whether the `[standards]` table `limits` judges `path`."""
    return any_match(limits["paths"], path) and not any_match(limits["skip"], path)


def staged(top, limits):
    """Return [(path, staged text)] of the staged A/C/M files the `[standards]` table judges."""
    names = proc.z(top, "diff", "--cached", "--name-only", "--no-renames", f"--diff-filter={STAGED}")
    return [(n, proc.git_bytes(top, "show", f":{n}").decode()) for n in names if judged(limits, n)]


def run(top, cfg, files):
    """Judge `files` (work tree) or, with none, the staged files; print each problem; return the exit code."""
    limits = cfg.tables["standards"]
    texts = [(f, open(f).read()) for f in files] if files else staged(top, limits)
    found = [p for path, text in texts for p in problems(path, text, limits)]
    for line in found:
        print(line)
    if found:
        print(f"harness standards: {len(found)} problem(s)", flush=True)
    return 1 if found else 0
