---
name: trufflehog-scan
description: Scan files for leaked secrets (API keys, tokens, passwords, private keys) with trufflehog - by default the uncommitted changes of a git repo, or only the staged changes, or given files and directories. Use when the user asks to scan for secrets, check that nothing sensitive is about to be committed, pushed or shared, or when another skill (such as commit) needs a secret scan. Installs trufflehog into ~/bin only after the user agrees.
---

# Secret scan with trufflehog

The script `scripts/trufflehog-scan.py` (in this skill's directory) wraps trufflehog. On Windows use
`python` if `python3` is not found.

## Run

```bash
python3 <skill-dir>/scripts/trufflehog-scan.py                  # uncommitted changes of the repo in the cwd
python3 <skill-dir>/scripts/trufflehog-scan.py --staged         # only what is staged (index content)
python3 <skill-dir>/scripts/trufflehog-scan.py --repo ~/src/app # another repo
python3 <skill-dir>/scripts/trufflehog-scan.py path/to/file dir/ # given files or directories, git or not
```

- Default: staged, unstaged and untracked files, as they are in the working tree. Ignored files
  (`.gitignore`) are not scanned.
- `--staged`: exactly what the next commit contains (the index version of each file, even when the
  working tree differs). Use this right before a commit.
- Paths: anything outside git, or a whole directory.

## Results (exit code)

- **0**: report the `scanned ... 0 finding(s)` line (or `no ... files`).
- **1**: list the `finding:` lines as-is; the secret is masked. Say which file and line, and advise
  removing the secret (env var, `.env` in `.gitignore`, secret store) before committing or sharing.
  Do not edit or delete files on your own. A finding is "not verified": it may be a false positive,
  but let the user decide that.
- **2**: report the error from stderr as-is. Do not retry another way.
- **4**: no findings, but the `unreadable:` paths were **not scanned** (no read permission;
  trufflehog would skip them silently). Do not call the result clean. List them and let the user
  choose: git-ignore them, fix the permissions, or scan them as root
  (`sudo trufflehog filesystem --no-verification <path>`, run by the user).
- **3** (`not installed`) or an `update available` line: **offer** to install, and only after the
  user agrees run the script with `--install` (latest release into `~/bin`, sha256 checked), then
  scan again. The release check runs at most once a week; `--check` forces it.

## Rules

- Never print the full secret, not even from the file: refer to file, line and detector.
- Findings are not verified against the provider APIs by default. Use `--verify` only when the user
  asks for it: it sends the candidate secrets to those services.
- trufflehog scans file content only; it does not see git history. To scan history, run
  `trufflehog git file://<repo>` yourself and say so.
