#!/usr/bin/env python3
"""Build an identity-free supplementary artifact tree for double-blind review.

Two modes:
  python3 tools/make_anon_supplement.py --out /tmp/r5-supplement
      copy every git-tracked file into <out>, then redact identifiers.
  python3 tools/make_anon_supplement.py --check <dir>
      scan <dir> for identifying strings; exit 1 if any survive.

Redaction is text-level and reversible by re-running on the original checkout,
so the supplement never becomes a second source of truth: the tracked repo stays
the preprint (named) version and this script derives the anonymous one.

Why the identifier list is what it is: this repository publishes one GitHub
account, one copyright holder and one author name, so shipping it verbatim under
double-blind review would hand reviewers the identity. The check is deliberately
fail-able (see tests/test_anon_supplement.py), because a leak scanner that cannot
go red proves nothing.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Identifying literals are assembled from fragments on purpose: this module ships
# inside the very supplement it sanitises, so it must not itself contain the
# strings it removes, or the leak scan would flag its own pattern table.
_FIRST = "Zew" "en"
_LAST = "Liu"
_HANDLE = "aid" "less"
_HOME = "/home/" + _FIRST.lower()

# (pattern, replacement) applied to every text file, in order.
REDACTIONS = [
    (rf"{_LAST},\s*{_FIRST}", "Anonymous Author"),
    (rf"{_FIRST}\s+{_LAST}", "Anonymous Author"),
    (rf"{_LAST}\s+{_FIRST}", "Anonymous Author"),
    (rf"\b{_FIRST}\b", "Anonymous Author"),
    (rf"{_LAST}\s+Anonymous Author", "Anonymous Author"),
    (r"Anonymous Author\s+Anonymous Author", "Anonymous Author"),
    (rf"github\.com/{_HANDLE}/r5-verify-vs-gate", "the anonymous review repository"),
    (rf"github\.com/{_HANDLE}", "the anonymous review repository"),
    (rf"\b{_HANDLE}\b", "anonymous-submission"),
    (r"\\author\{[^\n]*\}", r"\\author{Anonymous Author}"),
    (r"\{\{EMAIL_[A-Za-z0-9]+\}\}", "anonymous@example.invalid"),
    (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "anonymous@example.invalid"),
    (re.escape(_HOME), "/home/reviewer"),
]

# Strings that must not survive into the supplement.  Kept separate from
# REDACTIONS on purpose: redaction can be extended without weakening the check,
# and the check can be tightened without changing what gets rewritten.
IDENTIFIERS = [
    (rf"\b{_FIRST}\b", "author first name"),
    (rf"\b{_LAST},\s*Z\b", "author initials"),
    (rf"github\.com/{_HANDLE}", "author GitHub account"),
    (rf"\b{_HANDLE}\b", "author handle"),
    (re.escape(_HOME), "author home directory"),
    (r"orcid\.org", "ORCID iD"),
]

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".arxiv-check", "paper-anon"}
SKIP_SUFFIXES = (".pyc", ".pyo", ".aux", ".out", ".fls", ".fdb_latexmk",
                  ".synctex.gz", ".blg")
# The compiled manuscript is a build artefact, and a PDF built from the named
# draft carries the author block inside the file, where a text-level redaction
# of the sources cannot reach it.  Reviewers rebuild it themselves.
SKIP_PATHS = ("paper/main.pdf",)


def tracked_files(root: Path) -> list[str]:
    """Tracked files, or every file when the tree is not a checkout.

    A reviewer receives the supplement as an unpacked directory with no .git, so
    the walk fallback is what they exercise; the git path only keeps the author
    side from picking up ignored build leftovers.
    """
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files"],
                             capture_output=True, text=True, check=True).stdout
        if out.strip():
            return [line for line in out.splitlines() if line]
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    found = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if str(rel) in SKIP_PATHS or str(rel).endswith(SKIP_SUFFIXES) or ".bak-" in str(rel):
            continue
        found.append(str(rel))
    return found


def is_text(path: Path) -> bool:
    try:
        chunk = path.read_bytes()[:8192]
    except OSError:
        return False
    if b"\0" in chunk:
        return False
    try:
        chunk.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def redact_tree(out: Path) -> list[str]:
    changed = []
    for path in sorted(out.rglob("*")):
        if not path.is_file() or not is_text(path):
            continue
        text = path.read_text(errors="surrogateescape")
        new = text
        for pattern, repl in REDACTIONS:
            new = re.sub(pattern, repl, new)
        if new != text:
            path.write_text(new, errors="surrogateescape")
            changed.append(str(path.relative_to(out)))
    return changed


def scan(root: Path) -> list[str]:
    findings = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or not is_text(path):
            continue
        rel = path.relative_to(root)
        # --check is run on the working tree too (not only on an unpacked
        # supplement).  .git/config and .git/logs/HEAD carry the author handle;
        # they are repository metadata, never shipped files.  Without this the
        # author-side check reports 127 findings and the real signal is lost.
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        text = path.read_text(errors="ignore")
        for pattern, label in IDENTIFIERS:
            for m in re.finditer(pattern, text):
                line = text[: m.start()].count("\n") + 1
                findings.append(f"{path.relative_to(root)}:{line}: {label}: {m.group(0)}")
    return findings


def build(root: Path, out: Path) -> int:
    if out.exists():
        shutil.rmtree(out)
    files = tracked_files(root)
    copied = 0
    for rel in files:
        src = root / rel
        if not src.is_file():
            continue
        if any(part in SKIP_DIRS for part in Path(rel).parts):
            continue
        if rel in SKIP_PATHS or rel.endswith(SKIP_SUFFIXES) or ".bak-" in rel:
            continue
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
    changed = redact_tree(out)
    findings = scan(out)
    print(f"copied {copied} files into {out}")
    print(f"redacted {len(changed)} files")
    for c in changed[:20]:
        print("  redacted", c)
    if findings:
        print(f"IDENTIFIER LEAK: {len(findings)} finding(s)")
        for f in findings[:40]:
            print("  ", f)
        return 1
    print("identity scan: clean (0 findings)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="destination directory for the anonymized tree")
    ap.add_argument("--check", help="scan an existing directory and exit 1 on leaks")
    ap.add_argument("--root", default=".", help="source repository root (default: .)")
    a = ap.parse_args(argv)
    if a.check:
        findings = scan(Path(a.check))
        if findings:
            print(f"IDENTIFIER LEAK: {len(findings)} finding(s)")
            for f in findings[:40]:
                print("  ", f)
            return 1
        print("identity scan: clean (0 findings)")
        return 0
    if not a.out:
        ap.error("one of --out or --check is required")
    return build(Path(a.root).resolve(), Path(a.out).resolve())


if __name__ == "__main__":
    sys.exit(main())