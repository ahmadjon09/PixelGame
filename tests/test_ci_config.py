"""The CI workflow must exist and reference the commands that actually work."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CI = ROOT / ".github" / "workflows" / "ci.yml"


def test_ci_workflow_exists() -> None:
    assert CI.is_file()


def test_ci_runs_the_real_test_suite() -> None:
    text = CI.read_text(encoding="utf-8")
    assert "python -m pytest" in text
    assert "tools/run_headless.py" in text
    assert "gen_project_settings.py --check" in text


def test_ci_lints_gdscript() -> None:
    assert "gdlint" in CI.read_text(encoding="utf-8")


def test_ci_checks_documents_and_secrets() -> None:
    text = CI.read_text(encoding="utf-8")
    assert "docs/BLOCKERS.md" in text
    assert "github_pat_" in text  # the secret pattern must be scanned for


def test_every_document_named_in_ci_exists() -> None:
    for name in (
        "README.md",
        "LICENSE",
        "CONTRIBUTING.md",
        "docs/ENVIRONMENT.md",
        "docs/DECISION_LOG.md",
        "docs/BLOCKERS.md",
        "docs/PROGRESS.md",
        "docs/HARNESS_SPEC.md",
        "assets/CREDITS.md",
    ):
        path = ROOT / name
        assert path.is_file() and path.stat().st_size > 0, name


def test_no_credential_patterns_in_tracked_files() -> None:
    import re

    pattern = re.compile(r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})")
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.suffix in {".png", ".jpg", ".zip", ".pyc"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        assert not pattern.search(text), f"credential pattern in {path}"
