#!/usr/bin/env python3
"""Validate the Claude Code plugin manifest references a structurally valid skill.

This is a dependency-free check used in CI so the manifest is not silently
broken. It runs identically on Linux, macOS, and Windows because it is plain
Python (no shell heredoc), which matters because CI ``run:`` blocks execute
under different shells per operating system.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = REPO_ROOT / ".claude-plugin" / "plugin.json"
SKILL_NAME = "write-codex-handoff"


def validate(manifest_path: Path = MANIFEST) -> int:
    """Return 0 when the manifest and referenced skill are valid, 1 otherwise."""

    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {manifest_path}: {exc}", file=sys.stderr)
        return 1
    for key in ("name", "skills"):
        if key not in data:
            print(f"manifest missing required key: {key}", file=sys.stderr)
            return 1
    if not data["name"]:
        print("manifest name must be non-empty", file=sys.stderr)
        return 1
    skills_value = str(data["skills"]).strip("./")
    skills_dir = (REPO_ROOT / skills_value).resolve()
    skill = skills_dir / SKILL_NAME
    skill_file = skill / "SKILL.md"
    if not skill_file.is_file():
        print(f"SKILL.md not found at {skill_file}", file=sys.stderr)
        return 1
    text = skill_file.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        print("SKILL.md frontmatter is missing", file=sys.stderr)
        return 1
    end = text.find("\n---\n", 4)
    if end < 0:
        print("SKILL.md frontmatter is unterminated", file=sys.stderr)
        return 1
    frontmatter = text[4:end]
    if f"name: {SKILL_NAME}" not in frontmatter or "description:" not in frontmatter:
        print("SKILL.md name or description is invalid", file=sys.stderr)
        return 1
    print(f"Claude manifest OK: {data['name']} -> {skill}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the command-line validator."""

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    return validate()


if __name__ == "__main__":
    raise SystemExit(main())
