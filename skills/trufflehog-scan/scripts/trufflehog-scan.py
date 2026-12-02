#!/usr/bin/env python3
"""Scan files for secrets with trufflehog before they are committed or shared.

What is scanned (one of):
  (default)     the uncommitted changes of the git repo: staged, unstaged and untracked files
                (working-tree content; deleted files are skipped)
  --staged      only what is staged, exactly as it is in the index (what the next commit contains)
  PATH ...      the given files or directories, git or not

trufflehog is looked up in ~/bin first, then on PATH. Once a week (or when it is missing) the latest
release on GitHub is checked; a missing or outdated trufflehog is only reported. Installing is a
separate, explicit step (--install), so the caller can ask first.

Options:
  --repo DIR  git repo to scan (default: the current directory's repo)
  --install   download the latest release for this platform into ~/bin (sha256 verified), then stop
  --check     force the release check now, even if the last one is less than a week old
  --verify    let trufflehog verify findings against the provider APIs (sends the candidate
              secrets to those services; off by default)
Output (stdout): "trufflehog: ..." status lines, then one "finding: path:line detector (state) masked"
line per finding.
Files and directories the current user cannot read are not scanned (trufflehog skips them
silently); they are listed as "unreadable: path" lines.
Exit codes: 0 clean (or nothing to scan), 1 findings, 2 error, 3 trufflehog not installed (nothing
scanned), 4 no findings but some files or directories were unreadable (not clean).
"""
import argparse
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

STATE_DIR = Path.home() / ".cache" / "trufflehog-scan"
CHECK_FILE = STATE_DIR / "release-check.json"
BIN_DIR = Path.home() / "bin"
EXE = "trufflehog.exe" if os.name == "nt" else "trufflehog"
RELEASE_API = "https://api.github.com/repos/trufflesecurity/trufflehog/releases/latest"
CHECK_INTERVAL = 7 * 24 * 3600
CHUNK = 100  # keeps the command line under the Windows limit


# --- trufflehog install / version -------------------------------------------------------------

def find_trufflehog():
    local = BIN_DIR / EXE
    if local.is_file():
        return str(local)
    return shutil.which("trufflehog")


def installed_version(exe):
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"(\d+\.\d+\.\d+)", out.stdout + out.stderr)
    return m.group(1) if m else None


def version_key(v):
    return tuple(int(p) for p in v.split("."))


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "trufflehog-scan-skill"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def latest_release():
    release = json.loads(fetch(RELEASE_API))
    version = release["tag_name"].lstrip("v")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    CHECK_FILE.write_text(json.dumps({"checked": time.time(), "latest": version}) + "\n", encoding="utf-8")
    return version, release


def last_check():
    try:
        return json.loads(CHECK_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def platform_asset(version):
    system = {"Linux": "linux", "Darwin": "darwin", "Windows": "windows"}.get(platform.system())
    machine = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine().lower())
    if not system or not machine:
        raise RuntimeError(f"no trufflehog release for {platform.system()} {platform.machine()}")
    return f"trufflehog_{version}_{system}_{machine}.tar.gz"


def install():
    version, release = latest_release()
    assets = {a["name"]: a["browser_download_url"] for a in release["assets"]}
    name = platform_asset(version)
    sums_name = f"trufflehog_{version}_checksums.txt"
    if name not in assets or sums_name not in assets:
        raise RuntimeError(f"release v{version} has no {name} or {sums_name}")
    archive = fetch(assets[name])
    sums = dict(reversed(line.split(None, 1)) for line in fetch(assets[sums_name]).decode().splitlines() if line.strip())
    expected = sums.get(name, "").strip()
    actual = hashlib.sha256(archive).hexdigest()
    if expected != actual:
        raise RuntimeError(f"checksum mismatch for {name}: expected {expected or 'none'}, got {actual}")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        data = tar.extractfile(tar.getmember(EXE)).read()
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    target = BIN_DIR / EXE
    tmp = target.with_name(target.name + ".new")
    tmp.write_bytes(data)
    tmp.chmod(0o755)
    os.replace(tmp, target)
    print(f"trufflehog: installed v{version} in {target} (sha256 verified)")
    on_path = shutil.which("trufflehog")
    if on_path not in (None, str(target)):
        print(f"trufflehog: note: {on_path} comes first on PATH; this script uses {target}")


def version_status(exe, force):
    """Print the install/update status; return False when trufflehog is missing."""
    current = installed_version(exe) if exe else None
    state = last_check()
    if exe and not force and time.time() - state.get("checked", 0) < CHECK_INTERVAL:
        print(f"trufflehog: v{current} ({exe}), last release check {time.strftime('%Y-%m-%d', time.localtime(state['checked']))}")
        return True
    try:
        latest, _ = latest_release()
    except Exception as e:  # a failed check must not block a scan with an installed binary
        print(f"trufflehog: release check failed: {e}")
        latest = None
    if not exe:
        print(f"trufflehog: not installed; latest release v{latest or '?'} (install with --install into {BIN_DIR})")
        return False
    if latest and current and version_key(latest) > version_key(current):
        print(f"trufflehog: v{current} ({exe}), update available: v{latest} (install with --install)")
    else:
        print(f"trufflehog: v{current} ({exe}), up to date")
    return True


# --- what to scan -----------------------------------------------------------------------------

def git(repo, *args, binary=False, warnings=None):
    proc = subprocess.run(["git", "--literal-pathspecs", "-C", str(repo), *args], capture_output=True,
                          **({} if binary else {"text": True, "encoding": "utf-8", "errors": "replace"}))
    if proc.returncode:
        err = proc.stderr if not binary else proc.stderr.decode("utf-8", "replace")
        raise RuntimeError(f"git {args[0]} failed: {err.strip()}")
    if warnings is not None and not binary:
        warnings.extend(line for line in proc.stderr.splitlines() if line.strip())
    return proc.stdout


def repo_root(start):
    return Path(git(start, "rev-parse", "--show-toplevel").strip())


def uncommitted_files(root, unreadable):
    """Staged, unstaged and untracked paths that exist in the working tree.

    Directories git could not open (their untracked files are unknown) go to unreadable.
    """
    warnings = []
    out = git(root, "status", "--porcelain", "-z", "--untracked-files=all", warnings=warnings)
    for w in warnings:
        m = re.search(r"could not open directory '(.+?)/?'", w)
        if m:
            unreadable.append(m.group(1) + "/")
    files, entries = [], iter(out.split("\0"))
    for entry in entries:
        if not entry:
            continue
        status, path = entry[:2], entry[3:]
        if status[0] in "RC":
            next(entries, None)  # the original path follows
        if (root / path).is_file():
            files.append(path)
    return files


def staged_files(root):
    """Paths added, copied, modified or renamed in the index (deletions have nothing to scan)."""
    out = git(root, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT", "--no-renames")
    return [p for p in out.split("\0") if p]


def readable(paths, base, unreadable):
    """Return the readable paths; unreadable files and directories (also inside the given
    directories) are added to unreadable, relative to base where possible."""
    def rel(p):
        try:
            return Path(p).resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            return str(p)
    ok = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            if not os.access(p, os.R_OK | os.X_OK):
                unreadable.append(rel(p) + "/")
                continue
            for d, dirs, names in os.walk(p, onerror=lambda e: unreadable.append(rel(e.filename) + "/")):
                unreadable.extend(rel(Path(d) / n) for n in names
                                  if not os.access(Path(d) / n, os.R_OK) and not (Path(d) / n).is_symlink())
            ok.append(p)
        elif os.access(p, os.R_OK):
            ok.append(p)
        else:
            unreadable.append(rel(p))
    return ok


def export_staged(root, files, dest):
    """Write the index version of each file under dest, keeping the relative paths."""
    for f in files:
        target = dest / f
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git(root, "show", f":{f}", binary=True))


# --- scan + report ----------------------------------------------------------------------------

def scan(exe, paths, verify):
    findings = []
    for i in range(0, len(paths), CHUNK):
        cmd = [exe, "filesystem", "--json", "--no-update"]
        if not verify:
            cmd.append("--no-verification")
        cmd += [str(p) for p in paths[i:i + CHUNK]]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode not in (0, 183):
            raise RuntimeError(f"trufflehog exited {proc.returncode}: {proc.stderr.strip()[-2000:]}")
        for line in proc.stdout.splitlines():
            try:
                findings.append(json.loads(line))
            except ValueError:
                continue
    return findings


def mask(raw):
    raw = (raw or "").strip()
    return raw[:4] + "..." if len(raw) > 8 else "..."


def report(findings, base, verify):
    for f in findings:
        meta = f.get("SourceMetadata", {}).get("Data", {}).get("Filesystem", {})
        path = meta.get("file", "?")
        try:
            path = Path(path).resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            pass
        state = ("verified" if f.get("Verified") else "unverified") if verify else "not verified"
        print(f"finding: {path}:{meta.get('line', '?')} {f.get('DetectorName', '?')} ({state}) {f.get('Redacted') or mask(f.get('Raw'))}")


def finish(findings, unreadable):
    for u in sorted(set(unreadable)):
        print(f"unreadable: {u} (not scanned)")
    if findings:
        return 1
    return 4 if unreadable else 0


def main():
    sys.stdout.reconfigure(errors="replace")  # Windows console code pages cannot print every finding
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", help="files or directories to scan instead of the repo's changes")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    try:
        if args.install:
            install()
            return 0
        if args.paths and args.staged:
            raise RuntimeError("give either --staged or paths, not both")
        exe = find_trufflehog()
        if not version_status(exe, args.check):
            return 3
        if args.paths:
            missing = [p for p in args.paths if not Path(p).exists()]
            if missing:
                raise RuntimeError(f"not found: {', '.join(missing)}")
            unreadable = []
            paths = readable(args.paths, Path.cwd(), unreadable)
            findings = scan(exe, paths, args.verify) if paths else []
            print(f"trufflehog: scanned {len(paths)} path(s): {len(findings)} finding(s)"
                  + (f", {len(set(unreadable))} unreadable" if unreadable else ""))
            report(findings, Path.cwd(), args.verify)
            return finish(findings, unreadable)
        root = repo_root(Path(args.repo))
        what = "staged" if args.staged else "uncommitted"
        unreadable = []
        files = staged_files(root) if args.staged else uncommitted_files(root, unreadable)
        if not files:
            print(f"trufflehog: no {what} files in {root}")
            return finish([], unreadable)
        if args.staged:
            with tempfile.TemporaryDirectory(prefix="trufflehog-scan-") as tmp:
                export_staged(root, files, Path(tmp))
                findings = scan(exe, [Path(tmp) / f for f in files], args.verify)
                report_base = Path(tmp)
                print(f"trufflehog: scanned {len(files)} {what} file(s) in {root}: {len(findings)} finding(s)")
                report(findings, report_base, args.verify)
        else:
            paths = readable([root / f for f in files], root, unreadable)
            findings = scan(exe, paths, args.verify) if paths else []
            print(f"trufflehog: scanned {len(paths)} {what} file(s) in {root}: {len(findings)} finding(s)"
                  + (f", {len(set(unreadable))} unreadable" if unreadable else ""))
            report(findings, root, args.verify)
        return finish(findings, unreadable)
    except Exception as e:
        print(f"trufflehog-scan: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
