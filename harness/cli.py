"""`harness <subcommand>` — argument parsing, dispatch, the main-checkout check and the exit codes (design H-0001 §4.1).

Exit codes everywhere: 0 pass / done, 1 refused or failed (`Refused` → `harness <sub>: REFUSED — <reason>`), 2 usage
or config error (`Usage`, and argparse's own errors). Every subcommand that reads or writes records runs from the
project's MAIN checkout (`--git-dir` equals `--git-common-dir`): records live under the common dir, and a worktree
holds a different tree than the one they describe. The Python floor is checked in bin/harness, before this module
(which needs 3.11's tomllib) is imported.

Which harness.toml (red team M3): red / keep / suite / standards / migrate read the WORK TREE's; check-commit reads
the INDEX's (commit_gate), deploy HEAD's (deploy). `guard` and `notify` are Claude Code hooks: they read stdin, need
no main checkout and fail open on config problems; `init` checks its own place (the work-tree top).
"""
import argparse
import os
import sys

from . import commit_gate, config, deploy, guard, init, migrate, notify, proc, proofs, standards, suite
from .refusal import Refused, Usage


def _top():
    top = proc.top_of(os.getcwd())
    if not proc.is_main_checkout(top):
        raise Refused("run from the main checkout, not a git worktree")
    return top


def _project():
    top = _top()
    return top, config.load_worktree(top)


def _red(args):
    return proofs.red(*_project(), args.files)


def _keep(args):
    return proofs.keep(*_project(), args.files)


def _standards(args):
    return standards.run(*_project(), args.files)


def _suite(args):
    return suite.run(*_project(), args.members)


def _deploy(args):
    return deploy.deploy(_top(), args.service)


def _migrate(args):
    return migrate.migrate(_top(), args.file, args.apply)


def _guard(args):
    return guard.main(sys.stdin.read())


def _notify(args):
    return notify.main(sys.stdin.read())


def _init(args):
    return init.init(os.getcwd())


def _check_commit(args):
    if args.dry_run:
        return commit_gate.check(_top(), args.m or "", True, ["check-commit", "--dry-run"])
    if not args.msgfile:
        raise Usage("needs the commit message file (or --dry-run [-m MSG])")
    with open(args.msgfile) as fh:
        message = fh.read()
    return commit_gate.check(_top(), message, False, ["check-commit", args.msgfile])


def _add(subs, name, handler, text):
    sub = subs.add_parser(name, help=text)
    sub.set_defaults(handler=handler)
    return sub


def _parser():
    parser = argparse.ArgumentParser(prog="harness", description="the coding harness's gates")
    subs = parser.add_subparsers(dest="command", required=True)
    _add(subs, "red", _red, "prove each test file red on the working tree").add_argument("files", nargs="+")
    _add(subs, "keep", _keep, "prove each test file green on HEAD's code").add_argument("files", nargs="+")
    _add(subs, "suite", _suite, "every runner's full suite; on green write the suite record").add_argument(
        "--members", nargs="+", default=[])
    gate = _add(subs, "check-commit", _check_commit, "the commit gate (called by hooks/commit-msg)")
    gate.add_argument("msgfile", nargs="?")
    gate.add_argument("--dry-run", action="store_true")
    gate.add_argument("-m", help="the message to judge with --dry-run")
    _add(subs, "deploy", _deploy, "the one deploy path: refusals, the service's command, the record").add_argument(
        "service")
    mig = _add(subs, "migrate", _migrate, "the one migration path: dry run first, logged, ordered")
    mig.add_argument("file")
    mode = mig.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    _add(subs, "guard", _guard, "Claude Code PreToolUse hook on Bash: JSON on stdin; exit 2 blocks")
    _add(subs, "notify", _notify, "Claude Code Notification / Stop hook: JSON on stdin; runs [notify] command")
    _add(subs, "init", _init, "install into the current project (harness.toml, hook, skill, settings)")
    _add(subs, "standards", _standards, "the standards check (no files: the staged files)").add_argument(
        "files", nargs="*")
    return parser


def main(argv=None):
    """Run one subcommand; return its exit code."""
    args = _parser().parse_args(argv)
    try:
        return args.handler(args)
    except Usage as exc:
        print(f"harness {args.command}: {exc}", file=sys.stderr)
        return 2
    except Refused as exc:
        print(f"harness {args.command}: REFUSED — {exc}", file=sys.stderr)
        return 1
