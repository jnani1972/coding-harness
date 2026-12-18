"""`harness notify` — the Claude Code Notification / Stop hook: "waiting on you" (design H-0001 §4.10).

stdin is the hook JSON. The message is `<repo basename>: <message>` for a Notification and `<repo basename>: finished
— waiting on you` for a Stop. It reaches `[notify] command` ONLY through the env var HARNESS_MESSAGE — never
interpolated into the command, so a message holding `$(…)` runs nothing. The command runs through proc.run (the one
command runner, arch C2: its process-group kill on timeout) in the repo top with a 10 s timeout. Always exit 0: a notification never blocks a session, so a missing command, a bad
harness.toml, bad JSON or a failing command all end quietly (the guard's fail-open reasoning, without its
exceptions — notify carries no bypass to block).
"""
import json
import os
import sys

from . import config, proc

TIMEOUT_S = 10


def _message(data, top):
    name = os.path.basename(top)
    if data.get("hook_event_name") == "Stop":
        return f"{name}: finished — waiting on you"
    return f"{name}: {data.get('message', '')}"


def main(raw):
    """Run the project's notify command with the hook's message in HARNESS_MESSAGE; always return 0."""
    try:
        data = json.loads(raw)
        cwd = data.get("cwd") or os.getcwd()
        top = config.find_top(cwd) or cwd
        cfg = config.load_or_none(top)
        command = cfg.tables["notify"]["command"] if cfg else ""
        if command:
            env = dict(os.environ, HARNESS_MESSAGE=_message(data, top))
            proc.run(command, top, TIMEOUT_S, env=env)
    except Exception as exc:  # noqa: BLE001
        print(f"harness notify error, ignored: {exc!r}", file=sys.stderr)
    return 0
