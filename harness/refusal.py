"""The harness's two failure kinds — the one place a subcommand's "no" is spelled.

`Refused` is a gate saying no (exit 1): the CLI prints `harness <subcommand>: REFUSED — <reason>`. `Usage` is a
wrong call or a bad harness.toml (exit 2): the caller must fix the command or the config, not the work. Keeping the
two apart is what lets the commit hook fail closed on both while a reader can still tell "your work is not proven"
from "your config is wrong".

Owner overrides (§4.9): `forced(NAME)` is true only for `HARNESS_FORCE_<NAME>=1` exactly, and NEVER while
`CLAUDECODE` is set — Claude Code sets it in its Bash tool's environment, so an agent's command cannot honour an
override however it spells the name (code review HIGH-4: the guard's text match was dodged with shell quoting). The
guard still refuses `HARNESS_FORCE_` text, so an override exists only when the owner types it in their own terminal. `log_override` is the
ONE writer of `overrides.log` — one line per honoured override, `<UTC ISO> <HEAD short> harness <args> <what>` — and
is called only after the subcommand succeeded and never in a dry run. The caller passes the harness dir: this module
sits below proc.py (which raises Usage), so it imports nothing of the harness.

`gate(problem, NAME, honoured, words)` is the one shape of an overridable refusal (deploy, migrate --apply): no
problem → False; a problem with the override set → the override is honoured (appended to `honoured`, logged by the
caller) and True is returned — that True is the ONLY way deploy knows the dirty refusal FIRED (red team M6: never
key DIRTY on the variable alone, which on a clean tree lets nothing through); otherwise Refused, with the owner's
override line. `quiet_problem` is the quiet-hours verdict (§4.8): the project's command, run by the caller's `run`
(proc's, passed in for the same import reason), exit 0 = OK; unset = always OK.
"""
import datetime
import os

QUIET_TIMEOUT_S = 60


def forced(name):
    """Return whether the owner set HARNESS_FORCE_<name>=1 — never inside a Claude Code session (CLAUDECODE set)."""
    return os.environ.get(f"HARNESS_FORCE_{name}") == "1" and not os.environ.get("CLAUDECODE")


def log_override(harness_dir, head, words, what):
    """Append one honoured override (or exception) line to `<harness_dir>/overrides.log`."""
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    harness_dir.mkdir(parents=True, exist_ok=True)
    with open(harness_dir / "overrides.log", "a") as fh:
        fh.write(f"{stamp} {head[:12]} harness {' '.join(words)} {what}\n")


def log_overrides(harness_dir, head, words, honoured):
    """Log every honoured override in `honoured`."""
    for what in honoured:
        log_override(harness_dir, head, words, what)


def gate(problem, name, honoured, words):
    """Return True when `problem` fired and HARNESS_FORCE_<name> overrode it, False when there is none; else refuse."""
    if not problem:
        return False
    if forced(name):
        honoured.append(f"HARNESS_FORCE_{name}")
        return True
    raise Refused(f"{problem}\n  owner override (logged; agents cannot set it): HARNESS_FORCE_{name}=1 harness "
                  f"{' '.join(words)}")


def quiet_problem(command, top, run):
    """Return the quiet-hours refusal reason, or None when deploying is OK now (`run` is proc.run; 60 s)."""
    if not command:
        return None
    result = run(command, top, QUIET_TIMEOUT_S)
    if result.code == 0 and not result.timed_out:
        return None
    last = (result.output.strip().splitlines() or [""])[-1]
    return f"quiet hours: {command} exited {result.code}" + (f" — {last}" if last else "")


class Refused(Exception):
    """A gate refused; the message is the reason, printed after `REFUSED — `."""


class Usage(Exception):
    """A usage or configuration error; exit 2."""
