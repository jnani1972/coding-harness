"""A runner wrapper for the harness's tests: performs side effects mid-run, then execs the real command.

Usage: python3 fake_runner.py ACTION… -- COMMAND…
Actions: edit=<path> (append a line to a path relative to the cwd), commit=<repo> (make an empty commit
there), sleep=<seconds>, cwd=<file> (write the cwd's absolute path to that file), exit=<code> (exit at once,
skipping the command). Side effects come first, so the harness sees them as happening during its run.
"""
import os
import subprocess
import sys
import time


def act(action):
    verb, _, arg = action.partition("=")
    if verb == "edit":
        with open(arg, "a") as fh:
            fh.write("\n# edited mid-run\n")
    elif verb == "commit":
        subprocess.run(["git", "-C", arg, "commit", "-q", "--allow-empty", "-m", "mid-run"], check=True)
    elif verb == "sleep":
        time.sleep(float(arg))
    elif verb == "cwd":
        with open(arg, "w") as fh:
            fh.write(os.getcwd())
    elif verb == "exit":
        sys.exit(int(arg))


def main(argv):
    split = argv.index("--")
    for action in argv[:split]:
        act(action)
    os.execvp(argv[split + 1], argv[split + 1:])


if __name__ == "__main__":
    main(sys.argv[1:])
