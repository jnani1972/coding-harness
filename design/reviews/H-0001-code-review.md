# H-0001 — blind code review of the gate scripts (uncommitted tree, 2026-12-18)

VERDICT: NEEDS-CHANGES — 6 HIGH, 7 MED, 9 LOW. The suite (118 tests) is green on a scratch copy. Every guard
verdict below came from running `harness guard` on that copy; the git behaviour (abbreviated `--no-verif`,
`GIT_CONFIG_COUNT`, `chmod -x`, `revert`) was run against a refusing hook in a scratch repo.

COVERAGE. Reviewed in full: `harness/{cli,paths,proc,refusal,config,records,proofs,suite,commit_gate,designdoc,junit,unittest_junit,standards,guard,init,notify,deploy,migrate}.py`
(`__init__` is empty), `bin/harness`, `hooks/commit-msg`, `templates/harness.toml`, `harness.toml`, `.gitignore`,
`tests/test_guard.py`, the test names in `test_commit_gate.py`, and the README, `05-testing` and `06-workflow` diffs.
Skipped: the other `tests/*` and `fixtures/*` (I ran them; the JUnit mapping is pinned by `test_junit`, which is green);
`design/H-0001` and its reviews (left unread so this review stays blind); `skills/workflow/SKILL.md` and
`templates/design-doc.md` (only a few lines changed in each, and the template is what G1 compares against).

RESULT TRACE. `Refused` gives exit 1 and `Usage` gives exit 2 (cli.main). Any other exception gives a traceback and exit 1.
- check-commit: `_verdict` returns 1 or 0. The hook `exec`s it, so any non-zero aborts the commit. Fails closed,
  including when the harness is missing or a git call fails.
- red / keep / suite: return 0, raise Refused, or (suite) return 1 when red. A test file deleted mid-run raises an
  uncaught `FileNotFoundError` (exit 1, no record): closed, but untidy.
- suite at a gate: `current_record` returns None, and that becomes a refusal. Fails closed.
- deploy / migrate: `gate()` raises Refused (exit 1); a failing command returns 1; only exit 0 writes the record.
- standards: returns 1 on problems. notify: always 0. init: raises Refused after running every step.
- guard: Block → 2. Any other exception → **1, which lets the command through**, unless the raw text matches
  CRASH_BLOCK (→ 2).

## HIGH
1. **A merge commit skips every gate except U1 and the suite record** (`if (…/ "MERGE_HEAD").exists(): return _verdict(ix, None, _tree_problems(ix, None, False), …)`).
   Attack: make a docs-only commit on a side branch (it passes the gate), then `git merge --no-commit side` on main,
   edit any gated file, stage it, run `harness suite`, and commit. The commit needs no ID, no doc, no proofs and no
   standards check. Deploy does not catch it either: `diff-tree` prints nothing for a merge commit, and the side commit
   is docs-only. Fix: in the merge path, refuse unless the staged tree equals
   `git merge-tree --write-tree HEAD MERGE_HEAD` (or run the full gates on the paths that differ from it). In deploy,
   judge merge commits with `diff-tree --cc`.
2. **Commits that skip the hook are invisible.** The guard exits 0 on each of these, and git then commits with no
   hook run:
   - `git commit --no-verif` (git accepts unique abbreviations of a long option; tested)
   - `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit` (tested)
   - `chmod -x .git/hooks/commit-msg`: `targets = args[1:] if name in ("chmod", …)` drops the path, because `_args`
     has already removed the `-x` mode. This is a regression from the source's `chmod_rule`. Tested.
   - `git revert` / `git cherry-pick`: they run no commit-msg hook (tested).
   - `git merge --ff-only $(git stash create)`, `git reset --soft …`, `git branch -f`, `git push . X:main`,
     `git fast-import`, `git config alias.c 'commit --no-verify'`, and writing `hooksPath` into `~/.gitconfig`.
   Deploy's backstop only catches commits with no ID, and a revert's message carries the ID.
   Fix (one mechanism): the hook, on a pass, writes `passed/<git write-tree>`, and deploy refuses any commit in its
   range whose tree has no pass record. In the guard: refuse any `--no-v…` prefix, `GIT_CONFIG_*` /
   `GIT_CONFIG_PARAMETERS` assignments, and `update-index`; check every non-dash chmod argument.
3. **The guard's path resolution is weak**: `_resolve` does `os.path.normpath(os.path.join(ctx.cwd, expanded))`, with
   no `realpath` (the source had it) and no tracking of `cd`. All of these exit 0:
   - `ln -s <repo>/.git /tmp/g && echo x > /tmp/g/harness/red/<key>`
   - `cd /tmp && echo x > ../<repo>/.git/harness/red/<key>`
   - `cp f --target-directory=.git/harness/red` and `cp -t.git/… f`
   - `tar -xf f.tar -C .git/harness` and `unzip … -d .git/hooks`
   - `vim -es`, `echo '…open(".git/…","w")…' | python3`, `printf … | bash`, `eval '…'`
   - `find … -exec` (the source's `find_rule` was dropped)
   Any of these can forge a red, keep or suite record. Fix: `os.path.realpath`; update `ctx.cwd` on a literal
   `cd`/`pushd` segment; judge `eval` arguments and `find -exec` as commands; handle `--target-directory=` and
   `-t<dir>`; add `-C` / `-d` for tar and unzip.
4. **The ban on overrides can be dodged with quotes**: `if "HARNESS_FORCE_" in command` reads the raw text, so
   `env HARNESS_FORC''E_INCIDENT=1 git commit -m 'W-1 x'` exits 0, and so does `X=HARNESS_FORC; env ${X}E_SUITE=1 …`.
   The agent can write the `INCIDENT` line in §14 itself, so this skips G, T1, R and S1. Fix: in `refusal.forced`,
   ignore the override when `CLAUDECODE` is set (Claude Code sets it in the Bash tool's environment). Also check the
   unquoted shlex words in the guard.
5. **The Write/Edit deny on the harness is not absolute**: `DENY = [… f"Edit({H}/**)", f"Write({H}/**)"]` produces
   `Edit(/opt/coding-harness/**)`. In Claude Code's permission syntax a single leading `/` is relative to the
   settings file; an absolute path needs `//`. So the Write tool can edit `harness/commit_gate.py`. Fix:
   `f"Edit(/{H}/**)"` (a double slash). Check this against the current Claude Code permission docs.
6. **assume-unchanged / skip-worktree make the work tree and the commit differ.** `_unstaged_gated` (`git diff`) and
   `deploy._dirty` (`git status`) cannot see a flagged file, while `gated_hash` hashes the work tree. Attack: stage
   bad content, put good content in the work tree, then `git update-index --assume-unchanged f`; the suite record
   matches and the commit holds the staged content. Fix: compare the index blob ids with `git hash-object` of the
   work-tree files, or refuse when `git ls-files -v` shows a lowercase or `S` flag.

## MED
1. **The guard fails open on a parse error**: CRASH_BLOCK misses the harness path and `.git` without a slash.
   `echo $'it\'s' ; cp /tmp/f <harness>/harness/cli.py` exits 1 and is allowed; bash runs it. Fix: block on a shlex
   `ValueError`, and fail open only on unexpected exceptions.
2. **Hidden tokens still count.** An unclosed `<!-- DIFF RECONFIRMED 2026-12-18` hides everything to the end of the
   document in CommonMark, but the regex `<!--.*?-->` keeps it. `[//]: # (design approved …)` does not render either.
   An opening ```` ```` ```` is "closed" by ```` ``` ```` (`mark.group(1) == fence`). Fix: an unclosed comment strips
   to EOF; drop link-reference definitions; a closing fence needs the same character and at least the opening length.
3. **A proof is keyed on the test file's bytes only.** Editing `conftest.py` or `tests/support.py` after a red proof
   leaves the proof valid. A KEEP row for a brand-new test skips the red proof entirely. Fix: a KEEP row's case must
   be defined in `HEAD:<file>` (`case_defined` on the HEAD blob).
4. **The hooks and migrate read the work tree's harness.toml.** With `[guard] unprotected = ["."]`, the uncommitted
   change alone switches the guard off. The `[notify] command` runs outside the guard. `migrate --apply` runs the
   work tree's `apply` and `quiet_hours`, which "what review saw" never covered. Fix: the guard refuses an
   `unprotected` entry that covers the top, `.git` or harness.toml; migrate reads HEAD's config, as deploy does.
5. **migrate writes its log only after the command returns** (`log.write_text(...)` after `proc.run`). A killed or
   crashed apply leaves no apply log, so the applied head does not move and a stale suite record stays valid. Fix:
   write the header first and append the verdict.
6. **D2 checks only added docs**: `if s == "A"`. Changing an existing doc's `name:` to another doc's ID passes a
   docs-only commit. Fix: also check M docs whose ID differs from HEAD's.
7. **Deploy has a time-of-check / time-of-use gap.** It checks `_dirty`, then the command builds from the work tree;
   an edit in between ships while the record says the tree was clean. Fix: run `_dirty` again after the command and
   record `DIRTY` if anything changed.

## LOW
1. `proc.fill` replaces placeholders one after another, so a test path containing `{junit}` gets the junit value
   substituted inside its quotes, which breaks the quoting. Fix: one `re.sub`.
2. `dry_run_ok` accepts `sha256 <sha>` anywhere in the log, including the command's own output. Fix: check the header
   line.
3. On an unborn HEAD, and for the commit that adds harness.toml, check-commit exits 2 (the ponytail note says so).
   Adoption therefore needs the owner's `--no-verify`; say so in the README.
4. check-commit refuses in every linked worktree, because the hook is shared. That fails closed, but no worktree can
   commit; document it.
5. G1 is satisfied by any file in the index (for example, citing `README.md`). Fix: require the cited path to be
   under `design_dir` and to name the ID.
6. `find .git/harness -name '*' -delete` is blocked as "reading a secrets file" (fnmatch of `*` against `.env`): a
   false positive with the wrong reason.
7. jest treats `{file}` as a regex and its cases skip the classname check. Use `--runTestsByPath` and check the
   classname, as for vitest.
8. `bin/harness` claims `HARNESS_TEST_PYTHON_FLOOR` "can only make the harness refuse more". A value of `2.0` lowers
   the floor. Delete the knob.
9. `test_guard`'s table does not cover chmod, dd, curl, wget, formatters, ln, in-place awk/perl, find or substitutions.
   The `chmod` bug in HIGH 2 is already green. Each of the bypasses above should become a BLOCKED row.

Delete candidates: `bin/harness`'s floor environment knob. Nothing else is dead. The module split is lean.
