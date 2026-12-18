"""`harness guard` — the Claude Code PreToolUse hook on Bash: blocks shell commands that bypass the gates or write
into the repo behind the editor's back (design H-0001 §4.10; ported from the source's guardrails/pretool.py, its
project rules dropped).

Contract: stdin is the hook JSON; only `tool_name == "Bash"` is judged (`tool_input.command`, `cwd`). A block is exit
2 with ONE stderr line `BLOCKED by harness guard: <why> — <the safe path>`; else exit 0. The guard FAILS OPEN on its
own error (exit 1, "not blocking": a broken guard must never brick every session) — EXCEPT when the raw input
matches CRASH_BLOCK (red team L2), so a crash-inducing tail cannot carry a bypass. A missing or invalid harness.toml
leaves the built-in rules.

Parsing (`segments`): heredoc bodies are cut out first (`HEREDOC`; a body is judged as code / a command only when
an interpreter / shell reads it); the rest is tokenised by shlex with `; & | ( ) < > newline` as punctuation, split
into segments at separators, each a dict of words and redirection targets; `$(…)` and backticks inside double
quotes are judged recursively (`substitutions`). Leading `VAR=` assignments and wrappers (sudo env time nohup exec
timeout xargs …, with their value options) are dropped before a rule reads argv.

Protected = the work-tree top (its `.git/` included — red team H1: records and hooks live there) ∪ the harness
checkout ∪ `[guard] protected` ∪ `~/.claude/settings*.json`, minus `[guard] unprotected`. A target still holding
`$` after expanding the session's environment (`$(mktemp)`, an unset variable) or a process substitution is
treated as scratch. Rules: overrides (`HARNESS_FORCE_` anywhere — H2: overrides are the owner's), secrets (`.env`,
a dot-glob reaching it, `/proc/*/environ`; `cut -d= -f1 .env` allowed), shell writes (redirections, in-place
sed / perl / awk, tee, cp mv install rsync ln dd truncate touch, curl -o / wget -O, write-mode formatters, git apply
/ am / patch, interpreter code with a write API AND a protected path literal), self-protection (rm / chmod / chown /
git rm / mv of harness.toml, settings, `.git/`, the harness), git (`--no-verify`, `commit -n`, `reset --hard`, force
push, `clean -f`, whole-tree checkout / restore / stash, hooksPath changes, the commit-less plumbing commit-tree /
update-ref / replace — H6), then each `[[guard.refuse]]` argv prefix.

Code-review additions (design/reviews/H-0001-code-review.md): every path is `realpath`ed (a symlink into `.git/` is
seen) and a literal `cd` / `pushd` segment moves the cwd for the segments after it (HIGH-3); `cp -t` /
`--target-directory`, `tar -C`, `unzip -d`, `find -exec` (judged as a command per start path) and `find -delete`
under a gate file; `eval` arguments are judged as a command; text piped into a stdin-reading interpreter or shell is
blocked when it names a protected path; `--no-v…` (git accepts abbreviations), `GIT_CONFIG_*` assignments and `git
update-index` are blocked (HIGH-2); `HARNESS_FORCE_` is also matched in the shlex-UNQUOTED words (HIGH-4); a command
shlex cannot tokenise is blocked, not allowed (MED-1); restoring or checking out a gate file is blocked (arch G2);
bypass text nested deeper than MAX_DEPTH shells is blocked (G1).

Ceiling (the owner's threat model, design §14): a habit-catcher against mistakes and shortcuts, not a boundary
against a hostile same-user agent — paths built at run time, env set by an earlier call, scripts run from files,
editors in ex mode (`vim -es`) are not followed. The backstop for anything that reaches a commit is deploy's
passed-gate check; a real boundary is H-0006.
"""
import fnmatch
import itertools
import json
import os
import re
import shlex
import sys

from . import config
from .proc import HARNESS_ROOT

CRASH_BLOCK = re.compile(r"--no-v|hooksPath|HARNESS_FORCE_|GIT_CONFIG|\.git\b|\.env")
MAX_DEPTH = 4
HEREDOC = re.compile(r"""<<-?[ \t]*(['"]?)([A-Za-z_][A-Za-z0-9_]*)\1([^\n]*)\n(.*?)\n[ \t]*\2[ \t]*(?=\n|$)""", re.S)
SEPARATORS = set(";&|()\n")
WRAPPERS = {"sudo", "env", "time", "nohup", "exec", "command", "nice", "ionice", "stdbuf", "timeout", "xargs"}
WRAPPER_VALUES = ("-u", "-g", "-C", "-n", "-I", "-d", "-P", "-L", "-s", "-k", "--signal", "-o", "-e", "-i")
INTERPRETER = re.compile(r"(python[0-9.]*|node|nodejs|perl|ruby|deno|bun)")
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
WRITE_API = re.compile(r"""write_text|write_bytes|\.write\(|\.writelines\(|\bopen\([^)]*['"][rbt]*[wxa+][rbt+]*['"]"""
                       r"""|os\.replace|os\.rename|shutil\.|os\.remove|unlink\(|writeFile|appendFile|rmSync""")
LITERAL = re.compile(r"""['"]([^'"\n]+)['"]""")
PATH_LIKE = re.compile(r"/|\.[A-Za-z0-9]{1,5}$")
COPIERS = {"cp", "mv", "install", "rsync", "ln"}
FILE_WRITERS = {"tee", "sponge", "truncate", "touch", "shred"}
REMOVERS = {"rm", "unlink", "rmdir", "chmod", "chown", "chgrp"}
FORMATTERS = {"ruff": ("--fix", "format"), "prettier": ("--write", "-w"), "black": (), "isort": ()}
COMMIT_VALUES = ("-m", "-F", "-C", "-c", "-t", "--author", "--date", "--template", "--fixup", "--squash",
                 "--message", "--file", "--cleanup")
EDIT = "edit repo files with the Edit / Write tools"
GATE = "the commit gate stays on; the only override is the owner's HARNESS_FORCE_INCIDENT=1 under an INCIDENT line"


class Block(Exception):
    def __init__(self, why, safe):
        super().__init__(f"{why} — {safe}")


class Context:
    """What one judgement needs: the cwd, the protected and unprotected roots, the project's refuse rules."""

    def __init__(self, cwd):
        self.cwd = os.path.realpath(cwd or ".")
        top = config.find_top(self.cwd)
        self.top = os.path.realpath(top) if top else None
        cfg = config.load_or_none(self.top)
        guard = cfg.tables["guard"] if cfg else {"protected": (), "unprotected": (), "refuse": ()}
        roots = [r for r in [self.top, str(HARNESS_ROOT)] if r] + list(guard["protected"])
        self.roots = [os.path.realpath(r) for r in roots]
        self.unprotected = [os.path.realpath(os.path.join(self.top, d)) for d in guard["unprotected"]] if self.top \
            else []
        self.refuse = guard["refuse"]


def _under(path, roots):
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def _resolve(word, ctx):
    expanded = os.path.expanduser(os.path.expandvars(word))
    if "$" in expanded or expanded.startswith(("(", "&")) or not expanded:
        return None
    return os.path.realpath(os.path.join(ctx.cwd, expanded))


def _is_settings(path):
    return os.path.basename(os.path.dirname(path)) == ".claude" and fnmatch.fnmatch(os.path.basename(path),
                                                                                   "settings*.json")


def protected(word, ctx):
    """Return whether shell `word` (a path as typed) names a protected path (symlinks resolved)."""
    path = _resolve(word, ctx)
    if path is None or _under(path, ctx.unprotected):
        return False
    return _is_settings(path) or _under(path, ctx.roots)


def _self_protected(word, ctx):
    path = _resolve(word, ctx)
    if path is None:
        return False
    top = ctx.top or "/nonexistent"
    named = path == os.path.join(top, "harness.toml") or _under(path, [os.path.join(top, ".git"), str(HARNESS_ROOT)])
    return named or _is_settings(path)


def _tokens(text):
    lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>\n")
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
    try:
        return list(lex)
    except ValueError as exc:
        raise Block(f"the guard cannot parse this command ({exc})", "split it into simple commands") from exc


def _is_redirect(tok):
    return bool(tok) and set(tok) <= set("<>&|") and ("<" in tok or ">" in tok)


def _take(seg, pending, tok):
    if pending.startswith("<"):
        return
    if pending.endswith("&") and (tok.isdigit() or tok == "-"):
        return
    seg["out"].append(tok)


def segments(text):
    """Return the command's segments: dicts of `words`, output redirection targets `out`, and `piped` (fed by `|`)."""
    out, cur, pending = [], {"words": [], "out": [], "piped": False}, None
    for tok in _tokens(text):
        if pending:
            _take(cur, pending, tok)
            pending = None
        elif tok and set(tok) <= SEPARATORS:
            out.append(cur)
            cur = {"words": [], "out": [], "piped": tok in ("|", "|&")}
        elif _is_redirect(tok):
            pending = tok
            cur["words"] = cur["words"][:-1] if cur["words"] and cur["words"][-1].isdigit() else cur["words"]
        elif tok and tok != "$":
            cur["words"].append(tok)
    return [s for s in out + [cur] if s["words"] or s["out"]]


def _paren_end(text, j):
    depth = 1
    while j < len(text) and depth:
        depth += {"(": 1, ")": -1}.get(text[j], 0)
        j += 1
    return j


def substitutions(text):
    """Return the bodies of `$(…)` and backticks inside double quotes (unquoted ones split as segments)."""
    out, quote, i = [], None, 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and quote != "'":
            i += 1
        elif ch in "'\"" and quote in (None, ch):
            quote = None if quote == ch else ch
        elif quote == '"' and ch == "`":
            end = text.find("`", i + 1)
            out.append(text[i + 1:end if end > 0 else None])
            i = len(text) if end < 0 else end
        elif quote == '"' and text.startswith("$(", i):
            j = _paren_end(text, i + 2)
            out.append(text[i + 2:j - 1])
            i = j - 1
        i += 1
    return out


def _unwrap(words):
    i = 0
    while i < len(words) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[i]):
        i += 1
    if i < len(words) and os.path.basename(words[i]) in WRAPPERS:
        j = i + 1
        while j < len(words) and (words[j].startswith("-") or re.match(r"^\d+[smhd]?$|^[A-Za-z_]\w*=", words[j])):
            j += 2 if words[j] in WRAPPER_VALUES else 1
        return _unwrap(words[j:])
    return words[i:]


def _block(why, safe):
    raise Block(why, safe)


def _args(words):
    return [w for w in words[1:] if not w.startswith("-")]


def _is_secret(word):
    name = os.path.basename(word)
    globbed = any(c in name for c in "*?[") and name.startswith(".") and fnmatch.fnmatch(".env", name)
    return name == ".env" or name.startswith(".env.") or globbed or re.fullmatch(r"/proc/[^/]+/environ", word)


def _secret_rule(words, out):
    names_only = words[:1] == ["cut"] and ("-d=" in words or "-d" in words) and ("-f1" in words or "1" in words)
    if not names_only and any(_is_secret(w) for w in words + out):
        _block("reading a secrets file", "names only: cut -d= -f1 .env; search with --exclude=.env")


def _write_rule(out, ctx):
    hit = next((t for t in out if protected(t, ctx)), None)
    if hit:
        _block(f"shell write into {hit}", EDIT)


def _inplace_files(words):
    name, flags = os.path.basename(words[0]), words[1:]
    if name == "sed" and any(re.match(r"--in-place|-[A-Za-z]*i", w) for w in flags):
        return _args(words) if {"-e", "-f"} & set(flags) else _args(words)[1:]
    if name == "perl" and any(re.match(r"-[0-9A-Za-z]*i", w) for w in flags):
        return _args(words)
    if name in ("awk", "gawk") and "inplace" in flags:
        return _args(words)
    return []


def _file_rule(words, ctx):
    name, args = os.path.basename(words[0]), _args(words)
    files = _inplace_files(words) + (args if name in FILE_WRITERS else [])
    files += [w[3:] for w in words if name == "dd" and w.startswith("of=")]
    files += [words[i + 1] for i, w in enumerate(words[:-1]) if (name, w) in (("curl", "-o"), ("curl", "--output"),
                                                                              ("wget", "-O"))]
    hit = next((f for f in files if protected(f, ctx)), None)
    if hit:
        _block(f"{name} writing {hit}", EDIT)


def _option_value(words, short, long):
    for i, w in enumerate(words):
        if w == short or w == long:
            return words[i + 1] if i + 1 < len(words) else None
        if w.startswith(long + "=") or (w.startswith(short) and len(w) > len(short) and not w.startswith("--")):
            return w.split("=", 1)[1] if w.startswith(long + "=") else w[len(short):]
    return None


def _copy_rule(words, ctx):
    name, args = os.path.basename(words[0]), _args(words)
    target = _option_value(words, "-t", "--target-directory") or (args[-1] if args else None)
    if name not in COPIERS or not target:
        return
    if protected(target, ctx) or (name == "mv" and any(_self_protected(a, ctx) for a in args)):
        _block(f"{name} into a protected path ({target})", EDIT)


def _extract_rule(words, ctx):
    name = os.path.basename(words[0])
    extracting = name == "unzip" or (name == "tar" and any(re.match(r"^-?[A-Za-wyz]*x|^--extract", w)
                                                           for w in words[1:]))
    if not extracting:
        return
    where = _option_value(words, "-d", "--directory") if name == "unzip" else _option_value(words, "-C",
                                                                                          "--directory")
    if protected(where or ".", ctx):
        _block(f"{name} extracting into {where or 'the current directory'}", EDIT)


def _remove_rule(words, ctx):
    name = os.path.basename(words[0])
    if name in REMOVERS and any(_self_protected(a, ctx) for a in words[1:]):
        _block(f"{name} of a gate file (harness.toml, settings, .git/, the harness)", "the gates' own files are the "
               "owner's to change")


def _format_rule(words, ctx):
    name = os.path.basename(words[0])
    needs = FORMATTERS.get(name)
    if needs is None or (needs and not set(needs) & set(words)) or {"--check", "--diff"} & set(words):
        return
    paths = [a for a in _args(words) if a not in ("format", "check")] or ["."]
    if any(protected(p, ctx) for p in paths):
        _block(f"{name} rewriting files in place", EDIT)


def _code_flag(words):
    return next((i for i, w in enumerate(words) if re.fullmatch(r"-[A-Za-z]*[ceE]|--eval", w)), None)


def _code_of(words, bodies):
    flag = _code_flag(words)
    if flag is not None and flag + 1 < len(words):
        return [words[flag + 1]]
    return bodies


def _code_rule(words, bodies, ctx):
    if not INTERPRETER.fullmatch(os.path.basename(words[0])):
        return
    for code in _code_of(words, bodies):
        literals = [lit for lit in LITERAL.findall(code) if PATH_LIKE.search(lit)]
        if WRITE_API.search(code) and any(protected(lit, ctx) for lit in literals):
            _block("interpreter code writing a protected path", EDIT)


def _shell_rule(words, bodies, ctx, depth):
    if os.path.basename(words[0]) not in SHELLS:
        return
    inner = [words[words.index("-c") + 1]] if "-c" in words[:-1] else bodies
    for command in inner:
        judge(command, ctx, depth + 1)


def _commit_flag(tok):
    letters = tok[1:]
    value = re.search(r"[mFCct]", letters)
    if "n" in letters[:value.start() if value else None]:
        _block("git commit -n (no hook)", GATE)
    return bool(value) and value.end() == len(letters)


def _commit_rule(rest, ctx):
    skip = False
    for tok in rest:
        short = tok.startswith("-") and not tok.startswith("--")
        skip = False if skip else (tok in COMMIT_VALUES or (short and _commit_flag(tok)))


def _short_has(rest, letter):
    return any(t.startswith("-") and not t.startswith("--") and letter in t[1:] for t in rest)


def _push_rule(rest, ctx):
    if {"--force", "--force-with-lease"} & set(rest) or _short_has(rest, "f") or any(t.startswith("+") for t in rest):
        _block("force push", "push without force; rewriting shared history is the owner's call")


def _whole_tree_rule(rest, ctx):
    wide = [t for t in rest if t in (".", ":/", "--force", "-f") or (not t.startswith("-") and os.path.isdir(
        os.path.join(ctx.cwd, t)))]
    if wide:
        _block(f"checkout / restore of {wide[0]} (the whole tree or a directory)", "restore named files only")
    _git_files_rule(rest, ctx)


def _stash_rule(rest, ctx):
    whole = not rest or (rest[0] in ("push", "save") and "--" not in rest)
    unnamed = bool(rest) and rest[0] in ("pop", "apply", "drop") and not any("stash@{" in t for t in rest)
    if whole or unnamed:
        _block("a whole-tree stash (or pop / apply / drop without stash@{N})", "never stash work you did not write")


def _flag_rule(flag, why, safe):
    def rule(rest, ctx):
        if flag in rest or (flag == "-f" and _short_has(rest, "f")):
            _block(why, safe)
    return rule


def _always(why):
    def rule(rest, ctx):
        _block(why, GATE)
    return rule


def _git_files_rule(rest, ctx):
    if any(_self_protected(t, ctx) for t in rest if not t.startswith("-")):
        _block("git rm / mv of a gate file", "the gates' own files are the owner's to change")


def _hookspath_rule(rest, ctx):
    if any("hookspath" in t.lower() for t in rest):
        _block("changing core.hooksPath", GATE)


GIT_RULES = {
    "commit": _commit_rule, "push": _push_rule, "checkout": _whole_tree_rule, "restore": _whole_tree_rule,
    "stash": _stash_rule, "config": _hookspath_rule, "rm": _git_files_rule, "mv": _git_files_rule,
    "reset": _flag_rule("--hard", "git reset --hard (a shared tree)", "reset named files, or ask the owner"),
    "clean": _flag_rule("-f", "git clean -f", "delete named files with the editor or rm <file>"),
    "commit-tree": _always("git commit-tree (a commit without the hook)"),
    "update-index": _always("git update-index (assume-unchanged / skip-worktree hide changes from the gates)"),
    "update-ref": _always("git update-ref (moves a branch without the hook)"),
    "replace": _always("git replace (rewrites history without the hook)"),
    "apply": _always("git apply writes the work tree"), "am": _always("git am commits without review"),
}


def _git_rule(words, ctx):
    if os.path.basename(words[0]) != "git":
        return
    i, args = 0, words[1:]
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    _hookspath_rule(args[:i], ctx)
    sub, rest = (args[i], args[i + 1:]) if i < len(args) else ("", [])
    if any(t.startswith("--no-v") for t in rest):
        _block("--no-verify (or an abbreviation git accepts)", GATE)
    GIT_RULES.get(sub, lambda r, c: None)(rest, ctx)


def _find_rule(words, ctx, depth):
    if os.path.basename(words[0]) != "find":
        return
    args = words[1:]
    starts = list(itertools.takewhile(lambda w: not w.startswith(("-", "(", "!")), args)) or ["."]
    if "-delete" in args and any(_self_protected(s, ctx) for s in starts):
        _block("find -delete under a gate file (harness.toml, settings, .git/, the harness)", "the gates' own files "
               "are the owner's to change")
    for command in _find_execs(args):
        for start in starts:
            _segment({"words": [start if w == "{}" else w for w in command], "out": [], "piped": False}, [], ctx,
                     depth + 1)


def _find_execs(args):
    out, cur = [], None
    for w in args:
        if cur is None and w in ("-exec", "-execdir", "-ok", "-okdir"):
            cur = []
        elif cur is not None and w in (";", "+"):
            out, cur = out + [cur], None
        elif cur is not None:
            cur.append(w)
    return out + ([cur] if cur else [])


def _fed_rule(seg, earlier, ctx):
    words = _unwrap(seg["words"])
    name = os.path.basename(words[0]) if words else ""
    reads_stdin = (INTERPRETER.fullmatch(name) or name in SHELLS) and not _args(words) and "-c" not in words \
        and not _code_flag(words)
    if not (seg["piped"] and reads_stdin):
        return
    pieces = [p for s in earlier for w in s["words"] for p in re.findall(r"[^\s'\"<>|;&()=,]+", w)]
    hit = next((p for p in pieces if PATH_LIKE.search(p) and protected(p, ctx)), None)
    if hit:
        _block(f"text naming {hit} piped into {name}", EDIT)


def _refuse_rule(words, ctx):
    for rule in ctx.refuse:
        if words[:len(rule["argv"])] == list(rule["argv"]):
            _block(rule["why"], "a project rule in harness.toml")


def _env_rule(raw_words):
    if any("HARNESS_FORCE_" in w for w in raw_words):
        _block("HARNESS_FORCE_ overrides are the owner's, typed in their own terminal", "ask the owner")
    if any(re.match(r"^GIT_CONFIG\w*=", w) for w in raw_words):
        _block("GIT_CONFIG_* in the environment (it can switch the commit hook off)", GATE)


def _segment(seg, bodies, ctx, depth):
    _env_rule(seg["words"] + seg["out"])
    _write_rule(seg["out"], ctx)
    _secret_rule(seg["words"], seg["out"])
    words = _unwrap(seg["words"])
    if not words:
        return
    if os.path.basename(words[0]) == "patch" and ctx.top:
        _block("patch writes the work tree", EDIT)
    if os.path.basename(words[0]) == "eval":
        judge(" ".join(words[1:]), ctx, depth + 1)
    for rule in (_file_rule, _copy_rule, _extract_rule, _remove_rule, _format_rule, _git_rule, _refuse_rule):
        rule(words, ctx)
    _find_rule(words, ctx, depth)
    _code_rule(words, bodies, ctx)
    _shell_rule(words, bodies, ctx, depth)


def _track_cd(seg, ctx):
    words = seg["words"]
    if len(words) == 2 and words[0] in ("cd", "pushd") and "$" not in words[1]:
        ctx.cwd = os.path.realpath(os.path.join(ctx.cwd, os.path.expanduser(words[1])))


def judge(command, ctx, depth=0):
    """Raise Block when the shell `command` breaks a rule (a command the guard cannot tokenise is blocked too)."""
    if "HARNESS_FORCE_" in command:
        _block("HARNESS_FORCE_ overrides are the owner's, typed in their own terminal", "ask the owner")
    if depth > MAX_DEPTH:
        if CRASH_BLOCK.search(command):
            _block("bypass text nested deeper than the guard reads", "run the command without nested shells")
        return
    bodies = []
    text = HEREDOC.sub(lambda m: bodies.append(m.group(4)) or f"<<{m.group(2)}{m.group(3)}", command)
    for inner in substitutions(text):
        judge(inner, ctx, depth + 1)
    found = segments(text)
    for i, seg in enumerate(found):
        _fed_rule(seg, found[:i], ctx)
        _segment(seg, bodies, ctx, depth)
        _track_cd(seg, ctx)


def _payload(raw):
    data = json.loads(raw)
    tool_input = data.get("tool_input") or {}
    return data.get("tool_name"), tool_input.get("command") or "", data.get("cwd") or os.getcwd()


def main(raw):
    """Judge one PreToolUse payload; return the hook exit code (0 allow, 2 block, 1 the guard's own error)."""
    try:
        tool, command, cwd = _payload(raw)
        if tool == "Bash" and command:
            judge(command, Context(cwd))
        return 0
    except Block as why:
        print(f"BLOCKED by harness guard: {why}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        if CRASH_BLOCK.search(raw):
            print("BLOCKED by harness guard: a command the guard cannot parse holds bypass text — split it into "
                  "simple commands", file=sys.stderr)
            return 2
        print(f"harness guard error, not blocking: {exc!r}", file=sys.stderr)
        return 1
