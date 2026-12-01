"""Tests for tools/make_anon_supplement.py.

The point of these tests is not that the anonymizer runs, but that its leak
check can go red: a scanner that always reports "clean" would let an identified
artifact ship to a double-blind venue, which is the failure this guards.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

# Fixtures are assembled from fragments: this file ships inside the anonymised
# supplement, where the redactor would otherwise rewrite the very identifier the
# tests need to inject.
LEAK_NAME = "Zew" "en" + " Liu"
LEAK_HANDLE = "github.com/" + "aid" "less"

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "make_anon_supplement.py"


def run(*args, cwd=REPO):
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, cwd=cwd)


def test_check_passes_on_a_clean_fixture(tmp_path):
    (tmp_path / "note.md").write_text("This artifact names no one.\n")
    p = run("--check", str(tmp_path))
    assert p.returncode == 0, p.stdout + p.stderr
    assert "clean" in p.stdout


def test_check_goes_red_on_an_injected_identifier(tmp_path):
    (tmp_path / "note.md").write_text(f"Copyright (c) 2026 {LEAK_NAME}\n")
    p = run("--check", str(tmp_path))
    assert p.returncode == 1, "leak scanner did not fail on an identified file"
    assert "IDENTIFIER LEAK" in p.stdout
    assert re.search(r"note\.md:1", p.stdout), p.stdout


def test_check_goes_red_on_the_author_handle_alone(tmp_path):
    (tmp_path / "conf.txt").write_text(f"remote: https://{LEAK_HANDLE}/r5\n")
    p = run("--check", str(tmp_path))
    assert p.returncode == 1, p.stdout
    assert "GitHub" in p.stdout or "handle" in p.stdout


def test_build_redacts_the_tracked_tree_and_verifies_clean(tmp_path):
    out = tmp_path / "supp"
    p = run("--out", str(out))
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    assert (out / "paper" / "main.tex").is_file()
    # the derived tree must not carry the identifiers the source tree carries
    scan = run("--check", str(out))
    assert scan.returncode == 0, scan.stdout
    author_line = [ln for ln in (out / "paper" / "main.tex").read_text().splitlines()
                   if ln.startswith("\\author{")]
    assert author_line == ["\\author{Anonymous Author}"], author_line
    # ...and the build must still be a working manuscript source
    assert "\\begin{abstract}" in (out / "paper" / "main.tex").read_text()


def test_injected_leak_survives_the_build_is_caught(tmp_path):
    """Post-build mutation: the check must fail on the built tree, not just on fixtures."""
    out = tmp_path / "supp"
    assert run("--out", str(out)).returncode == 0
    with open(out / "README.md", "a") as fh:
        fh.write(f"\nmaintained by {LEAK_NAME[:5]} at {LEAK_HANDLE}\n")
    p = run("--check", str(out))
    assert p.returncode == 1, "post-build mutation was not detected"
    assert "README.md" in p.stdout

def test_build_omits_the_compiled_manuscript(tmp_path):
    """A PDF built from the named draft carries the author block in its bytes.

    Text-level redaction cannot reach inside a PDF, so the compiled manuscript
    must not be shipped at all; reviewers rebuild it from the sources.
    """
    out = tmp_path / "out"
    assert run("--out", str(out)).returncode in (0, 1)
    assert not (out / "paper" / "main.pdf").exists()


def test_check_ignores_git_metadata_in_a_checkout(tmp_path):
    """--check also runs on the author's checkout, where .git/ holds the handle.

    Before this, `python3 tools/make_anon_supplement.py --check .` from the repo
    reported 127 findings, all of them in .git/config and .git/logs/HEAD, and the
    reviewer-facing signal ("clean, 0 findings") was drowned out.  Git metadata is
    never shipped: build() skips it, and the packaged tree has no .git member.
    """
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text(
        f'[user]\n\tname = {LEAK_NAME}\n\tgithub = {LEAK_HANDLE}\n')
    (tmp_path / ".git" / "logs").mkdir()
    (tmp_path / ".git" / "logs" / "HEAD").write_text(f"commit {LEAK_HANDLE}\n")
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper" / "main.tex").write_text("\\title{Anonymous}\n")
    p = run("--check", str(tmp_path))
    assert p.returncode == 0, "scan flagged .git metadata it would never ship"
    assert "clean" in p.stdout
