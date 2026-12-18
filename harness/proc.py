"""The ONE owner of subprocesses: git plumbing and the project's own commands (design H-0001 §0, §4.12).

git: every call goes through `git()` / `git_bytes()`, run in the work-tree top with `--no-renames` and `-uall`
where lists are read (a rename hides its deleted half from a gate; a collapsed untracked dir hides its files).
Blobs come from the index (`:path`) or a commit (`<sha>:path`), never from the work tree, when a gate judges what
is committed.

Project commands: `fill()` puts `{file}` `{junit}` `{harness}` into a harness.toml command, each value
`shlex.quote`d, by plain replacement — never `str.format`, so a command holding other braces (a docker
`'{{.Id}}'`) is left alone — and in ONE `re.sub` pass, so a value that itself holds `{junit}` is never substituted
again inside its quotes (code review LOW-1). `run()` runs it through the shell in its own process group, so a timeout kills the
whole tree (a runner's children would otherwise keep the pipes open and the wait would never end), and reports a
timeout as its own fact, not an exit code.
"""
import os
import re
import shlex
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .refusal import Usage

HARNESS_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Result:
    code: int
    output: str
    timed_out: bool


def git_bytes(top, *args):
    """Run git in `top` and return stdout as bytes; a failing git raises Usage naming the call."""
    out = subprocess.run(["git", *args], cwd=top, capture_output=True)
    if out.returncode:
        raise Usage(f"git {' '.join(args)} failed: {out.stderr.decode(errors='replace').strip()}")
    return out.stdout


def git(top, *args):
    """Run git in `top` and return stdout as stripped text."""
    return git_bytes(top, *args).decode().strip()


def lines(top, *args):
    # ponytail: newline-split output; git C-quotes unusual path names there, so callers reading paths with such names fail loudly; switch them to -z when a project has them
    return [line for line in git(top, *args).splitlines() if line]


def succeeds(top, *args):
    """Return whether `git <args>` exits 0 (its output discarded)."""
    return subprocess.run(["git", *args], cwd=top, capture_output=True).returncode == 0


def z(top, *args):
    """Run `git <args[0]> -z <args[1:]>` and return its NUL-separated paths."""
    return [p for p in git_bytes(top, args[0], "-z", *args[1:]).decode().split("\0") if p]


def top_of(cwd):
    """Return the work-tree top containing `cwd`; Usage when it is not in a git work tree."""
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True)
    if out.returncode:
        raise Usage("not inside a git work tree")
    return Path(out.stdout.strip())


def is_main_checkout(top):
    git_dir = Path(top, git(top, "rev-parse", "--git-dir")).resolve()
    return git_dir == Path(top, git(top, "rev-parse", "--git-common-dir")).resolve()


def harness_dir(top):
    """Return `<git common dir>/harness` — every record lives under it."""
    return Path(top, git(top, "rev-parse", "--git-common-dir")).resolve() / "harness"


def fill(command, **values):
    """Return `command` with each `{name}` replaced by the shell-quoted value, in ONE pass."""
    pattern = re.compile("|".join(re.escape("{" + name + "}") for name in values))
    return pattern.sub(lambda m: shlex.quote(str(values[m.group(0)[1:-1]])), command) if values else command


def run(command, cwd, timeout, log=None, env=None):
    """Run a shell command in its own process group; output to `log` (a path) or captured into the Result."""
    sink = open(log, "w") if log else subprocess.PIPE
    proc = subprocess.Popen(command, shell=True, cwd=cwd, stdout=sink, stderr=subprocess.STDOUT,
                            start_new_session=True, text=True, env=env)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return Result(proc.returncode, out or "", False)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out, _ = proc.communicate()
        return Result(-signal.SIGKILL, out or "", True)
    finally:
        if log:
            sink.close()
