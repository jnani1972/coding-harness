"""Load and validate harness.toml into one frozen Config — the only reader of project facts (design H-0001 §4.2).

SCHEMA is the one statement of every key: its type and default, `REQUIRED` when it has none. A nested dict is a
table; `[spec]` is an array of tables (`[[runners]]`, `[[guard.refuse]]`); `{"*": spec}` is a table of named tables
(`[deploy.services.<name>]`). Validation refuses (Usage, exit 2) an unknown key, a wrong type, a missing required
key and any string still reading `TODO` (init writes the skeleton with TODO in every required value, so an
unedited skeleton can never gate anything), each message naming the dotted key.

`[guard] unprotected` may not cover the repo top, `.git` or harness.toml (code review MED-4: one uncommitted entry
would switch the guard off); such a config is refused, so the guard falls back to its built-in rules. `config_at` is
the one reader of harness.toml from a git object (arch C9): the index for check-commit, HEAD for deploy and migrate
(what review saw; MED-4).

`ungated`'s default is derived from `design_dir` and `deferred_items`, so it is filled after the rest. The text
comes from the caller (`parse`) — the work tree (`load_worktree`) for red / keep / suite / standards and the hooks;
check-commit and deploy pass the index's or HEAD's blob, so an unstaged edit to harness.toml never loosens a gate.
"""
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from . import proc
from .refusal import Usage

REQUIRED = object()
STRS = (list, str)
RED_KINDS = ("pytest", "unittest", "vitest", "jest", "gotestsum")

RUNNER = {"name": REQUIRED, "kind": REQUIRED, "tests": (STRS, REQUIRED), "cwd": ".", "run": REQUIRED,
          "suite": REQUIRED, "timeout_s": 3600}
SERVICE = {"command": REQUIRED, "paths": (STRS, ["**"]), "needs_suite": True}
REFUSE = {"argv": (STRS, REQUIRED), "why": REQUIRED}
SCHEMA = {
    "id_prefix": REQUIRED, "design_dir": "design", "deferred_items": "deferred-items.md", "ungated": (STRS, None),
    "runners": [RUNNER], "suite": {"inputs": (STRS, [])}, "keep": {"links": (STRS, [])},
    "quiet_hours": {"command": ""}, "deploy": {"services": {"*": SERVICE}},
    "migrate": {"dir": "", "dry_run": "", "apply": ""},
    "standards": {"paths": (STRS, ["**/*.py"]), "skip": (STRS, ["**/tests/**", "**/migrations/**"]),
                  "max_function_lines": 25, "max_nesting": 2,
                  "markers": (STRS, ["# noqa", "# type:", "# pragma", "# allowlist:", "# ponytail:"])},
    "guard": {"protected": (STRS, []), "unprotected": (STRS, []), "refuse": [REFUSE]},
    "notify": {"command": ""},
}


@dataclass(frozen=True)
class Runner:
    name: str
    kind: str
    tests: tuple
    cwd: str
    run: str
    suite: str
    timeout_s: int


@dataclass(frozen=True)
class Config:
    """Every project fact, validated; tables kept as read-only mappings, runners as Runner values."""
    id_prefix: str
    design_dir: str
    deferred_items: str
    ungated: tuple
    runners: tuple
    tables: MappingProxyType


def _split(spec):
    if isinstance(spec, tuple):
        return spec
    return (type(spec) if spec is not REQUIRED else str, spec)


def _check_value(key, kind, value):
    if kind is STRS:
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise Usage(f"harness.toml: {key} must be a list of strings")
    elif not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise Usage(f"harness.toml: {key} must be a {kind.__name__}")
    if value == "TODO" or (kind is STRS and "TODO" in value):
        raise Usage(f"harness.toml: {key} still reads TODO")
    return tuple(value) if kind is STRS else value


def _check_table(table, schema, where):
    if not isinstance(table, dict):
        raise Usage(f"harness.toml: {where.rstrip('.')} must be a table")
    unknown = sorted(set(table) - set(schema))
    if unknown:
        raise Usage(f"harness.toml: unknown key {where}{unknown[0]}")
    return {key: _field(table, key, spec, where) for key, spec in schema.items()}


def _field(table, key, spec, where):
    if isinstance(spec, list):
        items = table.get(key, [])
        if not isinstance(items, list):
            raise Usage(f"harness.toml: {where}{key} must be an array of tables ([[{where}{key}]])")
        return tuple(_check_table(item, spec[0], f"{where}{key}.") for item in items)
    if isinstance(spec, dict) and "*" in spec:
        named = table.get(key, {})
        return {name: _check_table(sub, spec["*"], f"{where}{key}.{name}.") for name, sub in named.items()}
    if isinstance(spec, dict):
        return _check_table(table.get(key, {}), spec, f"{where}{key}.")
    kind, default = _split(spec)
    if key not in table:
        if default is REQUIRED:
            raise Usage(f"harness.toml: {where}{key} is required")
        return tuple(default) if isinstance(default, list) else default
    return _check_value(f"{where}{key}", kind, table[key])


def _check_unprotected(entries):
    for entry in entries:
        norm = os.path.normpath(entry.strip("/") or ".")
        if norm in (".", "..", "harness.toml") or norm.startswith(("../", ".git")):
            raise Usage(f"harness.toml: guard.unprotected entry {entry!r} covers the repo top, .git or harness.toml")


def parse(text):
    """Return the Config for harness.toml `text`; Usage on any fault, naming the key."""
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise Usage(f"harness.toml does not parse: {exc}") from exc
    data = _check_table(raw, SCHEMA, "")
    if not data["runners"]:
        raise Usage("harness.toml: at least one [[runners]] table is required")
    _check_unprotected(data["guard"]["unprotected"])
    ungated = data["ungated"]
    if ungated is None:
        ungated = (f"{data['design_dir']}/**", data["deferred_items"], "**/*.md")
    runners = tuple(Runner(**r) for r in data["runners"])
    tables = {k: v for k, v in data.items() if isinstance(v, dict)}
    return Config(data["id_prefix"], data["design_dir"], data["deferred_items"], ungated, runners,
                  MappingProxyType(tables))


def find_top(cwd):
    """Return the nearest directory at or above `cwd` holding `.git`, or None — no subprocess (the hooks' path)."""
    path = os.path.abspath(cwd)
    while path != os.path.dirname(path) and not os.path.exists(os.path.join(path, ".git")):
        path = os.path.dirname(path)
    return path if os.path.exists(os.path.join(path, ".git")) else None


def load_or_none(top):
    """Return the work tree's Config, or None on any fault — for the hooks, which fail open on config problems."""
    try:
        return load_worktree(top) if top else None
    except (Usage, OSError, UnicodeDecodeError):
        return None


def config_at(top, rev):
    """Return the Config of harness.toml in the index (`rev` '') or at commit `rev`; Usage when it is not there."""
    if not proc.succeeds(top, "cat-file", "-e", f"{rev}:harness.toml"):
        raise Usage(f"harness.toml is not in {'the index' if not rev else rev[:12]}")
    return parse(proc.git_bytes(top, "show", f"{rev}:harness.toml").decode())


def load_worktree(top):
    """Return the Config from the work tree's harness.toml; Usage when it is missing."""
    path = Path(top) / "harness.toml"
    if not path.is_file():
        raise Usage(f"no harness.toml at {top} — run harness init")
    return parse(path.read_text())
