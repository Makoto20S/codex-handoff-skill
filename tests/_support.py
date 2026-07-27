"""Shared unittest helpers for the handoff skill."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
SCRIPT_DIR = ROOT / "skills" / "write-codex-handoff" / "scripts"
CREATE = SCRIPT_DIR / "create_handoff.py"
VALIDATE = SCRIPT_DIR / "validate_handoff.py"
STALE = SCRIPT_DIR / "check_staleness.py"
LIST = SCRIPT_DIR / "list_handoffs.py"
INSTALL = ROOT / "tools" / "install_skill.py"


def run_python(script: Path, *args: object, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run a repository Python script with captured UTF-8 text output."""

    return subprocess.run(
        [sys.executable, str(script), *(str(item) for item in args)],
        cwd=str(cwd or ROOT),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def run_git(workspace: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run Git in a temporary test workspace."""

    return subprocess.run(
        ["git", *args],
        cwd=str(workspace),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def init_git_repo(workspace: Path) -> None:
    """Create a committed temporary Git repository."""

    workspace.mkdir(parents=True, exist_ok=True)
    assert run_git(workspace, "init").returncode == 0
    assert run_git(workspace, "config", "user.email", "test@example.invalid").returncode == 0
    assert run_git(workspace, "config", "user.name", "Test User").returncode == 0
    (workspace / "tracked.txt").write_text("initial\n", encoding="utf-8")
    assert run_git(workspace, "add", "tracked.txt").returncode == 0
    assert run_git(workspace, "commit", "-m", "initial").returncode == 0


def create_handoff(workspace: Path, output_dir: Path, topic: str = "test handoff", *extra: object) -> Path:
    """Create a handoff and return the reported path."""

    result = run_python(
        CREATE,
        topic,
        "--workspace",
        workspace,
        "--output-dir",
        output_dir,
        "--print-path-only",
        *extra,
    )
    if result.returncode != 0:
        raise AssertionError(f"create failed: {result.stdout}\n{result.stderr}")
    path = Path(result.stdout.strip())
    finalize_handoff(path)
    return path


def finalize_handoff(path: Path) -> None:
    """Replace creation-draft markers with deterministic session evidence for tests."""

    lines = path.read_text(encoding="utf-8").splitlines()
    finished = [
        "**Verified this session:** Test fixture evidence was recorded for this section."
        if line.startswith("[NEEDS SESSION EVIDENCE]")
        else line
        for line in lines
    ]
    path.write_text("\n".join(finished) + "\n", encoding="utf-8")


def read_metadata(path: Path) -> dict[str, Any]:
    """Read embedded handoff JSON metadata."""

    text = path.read_text(encoding="utf-8")
    start = text.index("<!-- codex-handoff-metadata") + len("<!-- codex-handoff-metadata")
    end = text.index("-->", start)
    data = json.loads(text[start:end].strip())
    assert isinstance(data, dict)
    return data


def update_metadata(path: Path, **changes: Any) -> None:
    """Update selected embedded metadata keys in a handoff."""

    text = path.read_text(encoding="utf-8")
    marker = "<!-- codex-handoff-metadata"
    start = text.index(marker) + len(marker)
    end = text.index("-->", start)
    metadata = json.loads(text[start:end].strip())
    metadata.update(changes)
    replacement = "\n" + json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    updated = text[:start] + replacement + text[end:]
    header_names = {
        "generated_at": "Generated",
        "repository": "Repository",
        "branch": "Branch",
        "head": "HEAD",
        "continues_from": "Continues from",
    }
    for key, label in header_names.items():
        if key not in changes:
            continue
        value = "none" if changes[key] in {None, ""} else str(changes[key])
        updated = re.sub(
            rf"(?mi)^- \*\*{re.escape(label)}:\*\*\s*.+$",
            f"- **{label}:** {value}",
            updated,
            count=1,
        )
    path.write_text(updated, encoding="utf-8")
