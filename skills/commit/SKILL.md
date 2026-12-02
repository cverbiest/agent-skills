---
name: commit
description: Commit changes to a git repo safely - review what changed, stage only the intended files, scan exactly the staged content for secrets with the trufflehog-scan skill, and commit only when the scan is clean, with a message in the repo's style. Use when the user asks to commit (and, if they ask, push) their work.
---

# Commit with a secret scan

Requires the `trufflehog-scan` skill, installed next to this one (same skills directory). Its
script is `../trufflehog-scan/scripts/trufflehog-scan.py` relative to this skill's directory.

## 1. Look before staging

```bash
git status --short
git diff            # unstaged
git diff --cached   # already staged
git log --oneline -10
```

- Work out which changes belong to the user's request. Leave unrelated changes alone and mention them.
- If something is already staged that does not belong, ask before unstaging it.
- Never stage files that typically hold secrets or local state (`.env*`, `*.pem`, `*.key`,
  `credentials*`, `settings.local.json`, ...) or large build output; warn when the user asks for them.
- If there is nothing to commit, say so and stop.

## 2. Stage

Stage by explicit path (`git add -- <path>...`); use `git add -A` only when every change belongs to
the commit. For a rename or delete, stage both sides (`git add -A -- <old> <new>`).

`git add -A` (or `git add .`) aborts and stages **nothing** when the tree holds a file or directory
the user cannot read (root-owned state, mode 600 certs). Then:

- Find them: `git status --porcelain` prints `could not open directory` warnings; for files,
  `git ls-files -z --others --exclude-standard | xargs -0 -I{} sh -c '[ -r "{}" ] || echo "{}"'`.
- Runtime state, caches and private keys belong in `.gitignore`; propose that. Otherwise ask the
  user (fix permissions, or leave them out of the commit).
- Stage the readable files explicitly:
  `git ls-files -z --others --exclude-standard | git add --pathspec-from-file=- --pathspec-file-nul`
  plus `git add -u` for changes to tracked files.
- Files in root-owned directories cannot be deleted or renamed by the user: give the user the
  `sudo rm`/`sudo mv` command and stage the result afterwards; do not run sudo yourself.

## 3. Scan the staged content

```bash
python3 <skill-dir>/../trufflehog-scan/scripts/trufflehog-scan.py --staged
```

Handle the exit code as the trufflehog-scan skill describes:

- **0**: go on, unless it printed `no staged files`: then nothing is staged; check step 2.
- **1**: do **not** commit. List the `finding:` lines (masked) and advise how to remove the secret.
  The files stay staged; do not edit, unstage or delete anything on your own. Commit only after the
  user fixed it (scan again) or explicitly says a finding is a false positive.
- **2**: report the error and stop.
- **4** cannot happen with `--staged` (the scan reads the index, not the files). If you scanned
  without `--staged`, rerun with it.
- **3** (not installed): offer to install (`--install`); after the user agrees, install and scan
  again. If they decline, do not commit unless they explicitly say to commit without a scan.

Scan again after any change to the staged files.

## 4. Commit

- Message in the repo's style (see `git log`): a short imperative subject (about 50-70 chars), a
  blank line, then a body that says why, when the why is not obvious.
- Add the attribution lines (e.g. `Co-Authored-By:`) your environment asks for, unless the user's
  instructions say otherwise.
- Pass the message with a heredoc or `-F <file>` so quoting cannot break it.
- Never use `--no-verify`, `--amend`, or change git config unless the user asks. If a pre-commit
  hook fails, fix the cause and make a new commit; do not bypass the hook.

## 5. Report

Show `git log --oneline -1` and `git status -sb | head -1` (ahead/behind). Do not push unless the
user asked; then `git push` and report the result. On a rejected push, report it and stop; never
force-push unless the user asks.
