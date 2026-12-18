"""What a repo path IS to the harness: gated or not, whose test file, matched by which glob (design H-0001 §4.2, F1).

Glob grammar (the one translation, `_regex`): `/` separates; `*` and `?` never cross `/`; `**/` matches zero or more
directories; a trailing `**` matches everything below. Matched against repo-relative POSIX paths.

`gated()` is the ONE gated predicate (red team H3, arch A1), read by check-commit, the suite inputs' hash and
deploy's dirty check: every path is gated except the `ungated` globs — a forgotten path is gated, never silently
free — and `harness.toml` is gated whatever `ungated` says, since it holds the commands every gate runs.

`runner_of()` refuses (Usage) a file two runners own: two runners would prove it two ways. `in_service()` (what a
service ships: gated and in its `paths`), `migration_dir()` and `relative()` are owned here (arch C4, C5), read by
deploy, migrate and proofs. `flagged()` lists gated files carrying git's assume-unchanged / skip-worktree flag: git
then reports no change for them while the gated hash reads the work tree, so the suite record and the commit can
differ (code review HIGH-6) — check-commit and deploy refuse while any is flagged.

`gated_hash()` — the suite record's tree input: sha256 over, for every EXISTING gated file among
`git ls-files -co --exclude-standard` (tracked plus untracked-not-ignored, i.e. the WORK TREE), sorted, the line
`<sha256 of bytes> <octal mode> <path>`. A deletion changes it, a chmod changes it; an ignored file and an ungated
doc do not. Owner:group is not hashed (a container-permission fact; a project needing it adds a `[suite] inputs`
command).
"""
import functools
import hashlib
import os
import re
from pathlib import Path

from . import proc
from .refusal import Usage

TOML = "harness.toml"


@functools.lru_cache(maxsize=512)
def _regex(pattern):
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        else:
            out.append({"*": "[^/]*", "?": "[^/]"}.get(pattern[i], re.escape(pattern[i])))
            i += 1
    return re.compile("".join(out) + r"\Z")


def glob_match(pattern, path):
    """Return whether repo-relative `path` matches `pattern` under the harness glob grammar."""
    return _regex(pattern).match(path) is not None


def any_match(patterns, path):
    return any(glob_match(p, path) for p in patterns)


def gated(cfg, path):
    """Return whether a change to `path` needs the gates: everything but `ungated`, and harness.toml always."""
    return path == TOML or not any_match(cfg.ungated, path)


def _file_line(top, path):
    full = os.path.join(top, path)
    if not os.path.isfile(full):
        return None
    with open(full, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    return f"{digest} {os.lstat(full).st_mode:o} {path}"


def gated_hash(top, cfg):
    """Return the hash of every existing gated work-tree file's content, mode and path."""
    names = proc.git_bytes(top, "ls-files", "-co", "--exclude-standard", "-z").decode().split("\0")
    lines = [_file_line(top, n) for n in sorted(set(names)) if n and gated(cfg, n)]
    return hashlib.sha256("\n".join(ln for ln in lines if ln).encode()).hexdigest()


def relative(top, file):
    """Return a command-line `file` as a repo-relative POSIX path (as given when it is outside the repo)."""
    path = Path(file).resolve()
    return path.relative_to(Path(top).resolve()).as_posix() if path.is_relative_to(Path(top).resolve()) else file


def migration_dir(cfg):
    """Return `[migrate] dir` with a trailing slash, or '' when migrate is disabled."""
    folder = cfg.tables["migrate"]["dir"].strip("/")
    return folder + "/" if folder else ""


def in_service(cfg, service, path):
    """Return whether a change to `path` ships with `service`: gated and within its `paths`."""
    return gated(cfg, path) and any_match(cfg.tables["deploy"]["services"][service]["paths"], path)


def flagged(top, cfg):
    """Return the gated paths git hides changes of: assume-unchanged (lowercase tag) or skip-worktree (`S`)."""
    entries = proc.git_bytes(top, "ls-files", "-v", "-z").decode().split("\0")
    return sorted(e[2:] for e in entries if len(e) > 2 and (e[0].islower() or e[0] == "S") and gated(cfg, e[2:]))


def runner_of(cfg, path):
    """Return the Runner whose `tests` globs own `path`, or None; Usage when two runners own it."""
    owners = [r for r in cfg.runners if any_match(r.tests, path)]
    if len(owners) > 1:
        raise Usage(f"{path} matches two runners ({owners[0].name}, {owners[1].name}) — a config error")
    return owners[0] if owners else None
