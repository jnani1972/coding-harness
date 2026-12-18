"""`harness init` — install the harness into the current project, idempotently (design H-0001 §4.11).

Run in the project's work-tree top (its main checkout). One printed line per action; anything already in place is
`kept`, so a second run changes no byte. Installs: harness.toml from templates/harness.toml (every required value
`TODO`, which config refuses, so an unedited skeleton gates nothing); the commit-msg hook as a SYMLINK to this
checkout's hooks/commit-msg — but never over a foreign hook (refused, after the other steps) and never when
`core.hooksPath` is set (the owner adds it there; the line says how); the workflow skill as a symlink; the Claude
Code hooks and permissions in .claude/settings.json (added only when the exact string is absent; every other key
kept; written atomically with its mode); `.git/harness/`; the design dir and the deferred-items list from templates
when absent.

The installed guard command checks the harness is readable first and exits 1 when it is not: 1 is a hook's
NON-blocking code, so a moved harness never bricks every Bash call. The commit hook, by contrast, fails closed.
Permissions: Edit / Write of harness.toml and settings ask; Edit / Write of `.git/**` and of the harness are denied
(red team H1 — records and hooks are written only by the harness program). The harness is denied by ABSOLUTE path,
which Claude Code's permission syntax spells with a DOUBLE leading slash (`Edit(//opt/coding-harness/**)`); a single
`/` anchors at the settings file's project (code review HIGH-5; checked against code.claude.com/docs/en/permissions,
2026-12-18: "`//path` Absolute path from filesystem root … `/path` Path relative to the settings source").
settings.json goes through records.write_atomic (the one atomic writer, arch C10); the dir / list defaults come from
config.SCHEMA (C11; the skeleton itself cannot pass config.parse, so its raw table is read). A non-main checkout is a
refusal (exit 1) here as in every subcommand (arch R1); "not the work-tree top" stays a usage error (exit 2).
"""
import json
import os
import tomllib
from pathlib import Path

from . import config, proc, records
from .refusal import Refused, Usage

H = str(proc.HARNESS_ROOT)
GUARD = (f'f={H}/bin/harness; [ -r "$f" ] || {{ echo "harness missing, not blocking" >&2; exit 1; }}; '
         'exec python3 -I "$f" guard')
NOTIFY = f'f={H}/bin/harness; [ -r "$f" ] || exit 0; exec python3 -I "$f" notify'
ASK = ["Edit(/harness.toml)", "Write(/harness.toml)", "Edit(/.claude/settings*.json)", "Write(/.claude/settings*.json)"]
DENY = ["Edit(/.git/**)", "Write(/.git/**)", f"Edit(/{H}/**)", f"Write(/{H}/**)"]
HOOKS = (("PreToolUse", {"matcher": "Bash", "hooks": [{"type": "command", "timeout": 5, "command": GUARD}]}),
         ("Notification", {"hooks": [{"type": "command", "timeout": 15, "command": NOTIFY}]}),
         ("Stop", {"hooks": [{"type": "command", "timeout": 15, "command": NOTIFY}]}))


def _toml(top):
    path = top / "harness.toml"
    if path.exists():
        return "harness.toml: kept"
    path.write_text((proc.HARNESS_ROOT / "templates" / "harness.toml").read_text())
    return "harness.toml: written — edit every TODO"


def _link(path, target, name):
    if path.is_symlink() and os.readlink(path) == str(target):
        return f"{name}: kept"
    if os.path.lexists(path):
        raise Refused(f"{name}: an existing {path.name} at {path}; merge it by hand")
    path.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, path)
    return f"{name}: linked {path} -> {target}"


def _hook(top):
    hooks_path = proc.git(top, "config", "--get", "core.hooksPath") if proc.succeeds(
        top, "config", "--get", "core.hooksPath") else ""
    if hooks_path:
        return f"core.hooksPath is {hooks_path}: add {H}/hooks/commit-msg there yourself"
    hook = Path(proc.git(top, "rev-parse", "--absolute-git-dir")) / "hooks" / "commit-msg"
    if os.path.lexists(hook) and not (hook.is_symlink() and os.readlink(hook) == f"{H}/hooks/commit-msg"):
        raise Refused("an existing commit-msg hook; merge it by hand")
    return _link(hook, proc.HARNESS_ROOT / "hooks" / "commit-msg", "commit hook")


def _merged(settings):
    hooks = settings.setdefault("hooks", {})
    for event, entry in HOOKS:
        commands = [h.get("command") for e in hooks.get(event, []) for h in e.get("hooks", [])]
        if entry["hooks"][0]["command"] not in commands:
            hooks.setdefault(event, []).append(entry)
    perms = settings.setdefault("permissions", {})
    for key, wanted in (("ask", ASK), ("deny", DENY)):
        have = perms.setdefault(key, [])
        have.extend(w for w in wanted if w not in have)
    return settings


def _settings(top):
    path = top / ".claude" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    before = path.read_text() if path.exists() else "{}"
    try:
        data = json.loads(before)
    except json.JSONDecodeError as exc:
        raise Refused(f".claude/settings.json is not valid JSON ({exc}); left untouched") from exc
    after = json.dumps(_merged(data), indent=2) + "\n"
    if path.exists() and after == before:
        return ".claude/settings.json: kept"
    records.write_atomic(path, after)
    return ".claude/settings.json: guard + notify hooks and permissions added"


def _folders(top):
    raw = tomllib.loads((top / "harness.toml").read_text())
    proc.harness_dir(top).mkdir(parents=True, exist_ok=True)
    out = [".git/harness: ready"]
    design = top / raw.get("design_dir", config.SCHEMA["design_dir"])
    deferred = top / raw.get("deferred_items", config.SCHEMA["deferred_items"])
    if not design.exists():
        design.mkdir(parents=True)
        out.append(f"{design.name}/: created")
    if not deferred.exists():
        deferred.write_text((proc.HARNESS_ROOT / "templates" / "deferred-items.md").read_text())
        out.append(f"{deferred.name}: written from the template")
    return out


def _step(action, failures):
    try:
        result = action()
    except Refused as exc:
        failures.append(str(exc))
        return []
    return result if isinstance(result, list) else [result]


def init(cwd):
    """Install the harness into the project whose work-tree top is `cwd`; return the exit code."""
    top = proc.top_of(cwd)
    if Path(cwd).resolve() != top.resolve():
        raise Usage(f"run harness init in the work-tree top ({top})")
    if not proc.is_main_checkout(top):
        raise Refused("run from the main checkout, not a git worktree")
    failures, skill = [], top / ".claude" / "skills" / "workflow"
    steps = (lambda: _toml(top), lambda: _hook(top),
             lambda: _link(skill, proc.HARNESS_ROOT / "skills" / "workflow", "workflow skill"),
             lambda: _settings(top), lambda: _folders(top))
    for line in (ln for action in steps for ln in _step(action, failures)):
        print(f"harness init: {line}")
    if failures:
        raise Refused("; ".join(failures))
    return 0
