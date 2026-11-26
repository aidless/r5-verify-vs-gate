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

# (pattern, replacement) applied to every text file, in order.
REDACTIONS = [
    (r"Liu,\s*Zewen", "Anonymous Author"),
    (r"Zewen\s+Liu", "Anonymous Author"),
    (r"Liu\s+Zewen", "Anonymous Author"),
    (r"\bZewen\b", "Anonymous Author"),
    (r"Liu\s+Anonymous Author", "Anonymous Author"),
    (r"Anonymous Author\s+Anonymous Author", "Anonymous Author"),
    (r"github\.com/aidless/r5-verify-vs-gate", "the anonymous review repository"),
    (r"github\.com/aidless", "the anonymous review repository"),
    (r"\baidless\b", "anonymous-submission"),
    (r"\\author\{[^\n]*\}", r"\\author{Anonymous Author}"),
    (r"\{\{EMAIL_[A-Za-z0-9]+\}\}", "anonymous@example.invalid"),
    (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "anonymous@example.invalid"),
]

# Strings that must not survive into the supplement.  Kept separate from
# REDACTIONS on purpose: redaction can be extended without weakening the check,
# and the check can be tightened without changing what gets rewritten.
IDENTIFIERS = [
    (r"Zewen", "author first name"),
    (r"\bLiu,\s*Z\b", "author initials"),
    (r"github\.com/aidless", "author GitHub account"),
    (r"\baidless\b", "author handle"),
    (r"/home/liuzewen", "author home directory"),
    (r"orcid\.org", "ORCID iD"),
]

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".arxiv-check", "paper-anon"}
SKIP_SUFFIXES = (".pyc", ".pyo", ".aux", ".out", ".fls", ".fdb_latexmk", ".synctex.gz")


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), "ls-files"],
                         capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line]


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
        if rel.endswith(SKIP_SUFFIXES) or ".bak-" in rel:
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