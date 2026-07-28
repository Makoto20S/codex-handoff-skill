#!/usr/bin/env python3
"""Install write-codex-handoff at user or project scope without unsafe overwrite."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path


SKILL_NAME = "write-codex-handoff"


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""

    parser = argparse.ArgumentParser(description="Install the write-codex-handoff skill.")
    parser.add_argument("--target", choices=("user", "project"), default="user")
    parser.add_argument("--project", type=Path, help="Project root for --target project.")
    parser.add_argument(
        "--host",
        choices=("codex", "claude"),
        default="codex",
        help="Host install layout: codex (~/.codex or .agents/skills) or claude (~/.claude or .claude/skills).",
    )
    parser.add_argument("--mode", choices=("copy", "symlink"), default="copy")
    parser.add_argument("--dry-run", action="store_true", help="Describe actions without writing.")
    parser.add_argument("--force", action="store_true", help="Back up and replace an existing install.")
    return parser


def repository_root() -> Path:
    """Return the repository root containing this installer."""

    return Path(__file__).resolve().parent.parent


def source_skill() -> Path:
    """Return the bundled source skill directory."""

    return repository_root() / "skills" / SKILL_NAME


def destination_for(target: str, project: Path | None, host: str = "codex") -> Path:
    """Resolve the user or project installation destination for a host.

    Codex personal scope uses $CODEX_HOME or ~/.codex; project scope uses
    .agents/skills. Claude Code personal scope uses ~/.claude (Claude has no
    CLAUDE_HOME equivalent); project scope uses .claude/skills.
    """

    if target == "project":
        root = (project or Path.cwd()).expanduser().resolve()
        layout = ".agents" if host == "codex" else ".claude"
        return root / layout / "skills" / SKILL_NAME
    if host == "claude":
        base = Path.home() / ".claude"
    else:
        codex_home = os.environ.get("CODEX_HOME")
        base = Path(codex_home).expanduser() if codex_home else Path.home() / ".codex"
    return base.resolve() / "skills" / SKILL_NAME


def validate_skill(path: Path) -> tuple[bool, str]:
    """Perform a dependency-free structural check."""

    skill_file = path / "SKILL.md"
    if not skill_file.is_file():
        return False, "SKILL.md is missing"
    try:
        text = skill_file.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return False, str(exc)
    if not text.startswith("---\n"):
        return False, "SKILL.md frontmatter is missing"
    frontmatter_end = text.find("\n---\n", 4)
    if frontmatter_end < 0:
        return False, "SKILL.md frontmatter is unterminated"
    frontmatter = text[4:frontmatter_end]
    if f"name: {SKILL_NAME}" not in frontmatter or "description:" not in frontmatter:
        return False, "SKILL.md name or description is invalid"
    required = (
        "scripts/create_handoff.py",
        "scripts/validate_handoff.py",
        "scripts/check_staleness.py",
        "scripts/list_handoffs.py",
        "references/handoff-template.md",
        "agents/openai.yaml",
    )
    missing = [item for item in required if not (path / item).is_file()]
    if missing:
        return False, "missing required files: " + ", ".join(missing)
    return True, "structure valid"


def file_digest(path: Path) -> str:
    """Return a SHA-256 digest for a file."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def difference_summary(source: Path, destination: Path) -> str:
    """Summarize relative-file differences for an existing installation."""

    if destination.is_symlink():
        try:
            return f"existing symlink -> {destination.resolve()}"
        except OSError:
            return "existing broken symlink"
    if not destination.is_dir():
        return "existing destination is not a directory"
    source_files = {item.relative_to(source) for item in source.rglob("*") if item.is_file()}
    dest_files = {item.relative_to(destination) for item in destination.rglob("*") if item.is_file()}
    added = dest_files - source_files
    missing = source_files - dest_files
    changed = 0
    for relative in source_files & dest_files:
        try:
            if file_digest(source / relative) != file_digest(destination / relative):
                changed += 1
        except OSError:
            changed += 1
    return f"{len(missing)} missing, {len(added)} extra, {changed} changed files"


def backup_path(destination: Path) -> Path:
    """Allocate a non-existing backup sibling path."""

    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    for index in range(1000):
        suffix = "" if index == 0 else f"-{index + 1}"
        candidate = destination.with_name(f"{destination.name}.backup-{stamp}{suffix}")
        if not candidate.exists() and not candidate.is_symlink():
            return candidate
    raise OSError("could not allocate a backup path")


def install(source: Path, destination: Path, mode: str) -> None:
    """Install by copying or creating a directory symlink."""

    destination.parent.mkdir(parents=True, exist_ok=True)
    if mode == "copy":
        shutil.copytree(
            source,
            destination,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        )
        return
    try:
        destination.symlink_to(source, target_is_directory=True)
    except OSError as exc:
        if os.name == "nt":
            raise OSError(
                "Windows could not create the directory symlink. Enable Developer Mode or use --mode copy."
            ) from exc
        raise


def main(argv: list[str] | None = None) -> int:
    """Run the command-line installer."""

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    source = source_skill().resolve()
    valid, message = validate_skill(source)
    if not valid:
        print(f"error: source skill is invalid: {message}", file=sys.stderr)
        return 2
    destination = destination_for(args.target, args.project, args.host)
    exists = destination.exists() or destination.is_symlink()
    if exists and not args.force:
        print(f"error: destination already exists: {destination}", file=sys.stderr)
        print(f"difference: {difference_summary(source, destination)}", file=sys.stderr)
        print("Use --force to back it up before replacement.", file=sys.stderr)
        return 1
    backup: Path | None = backup_path(destination) if exists else None
    if args.dry_run:
        print(f"DRY RUN: install {source} -> {destination} using {args.mode} (host={args.host})")
        if backup is not None:
            print(f"DRY RUN: back up existing destination to {backup}")
        return 0
    try:
        if backup is not None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(destination), str(backup))
        install(source, destination, args.mode)
    except OSError as exc:
        print(f"error: installation failed: {exc}", file=sys.stderr)
        if backup is not None and backup.exists() and not destination.exists():
            try:
                shutil.move(str(backup), str(destination))
                print("restored the previous installation", file=sys.stderr)
            except OSError as restore_exc:
                print(f"warning: could not restore backup: {restore_exc}", file=sys.stderr)
        return 2
    installed_valid, installed_message = validate_skill(destination)
    if not installed_valid:
        print(f"error: installed skill failed validation: {installed_message}", file=sys.stderr)
        return 2
    print(f"Installed {SKILL_NAME}: {destination}")
    if backup is not None:
        print(f"Previous installation backed up to: {backup}")
    print(f"Validation: {installed_message}")
    if args.host == "claude":
        print(f"Example: Use /{SKILL_NAME} to create a verified handoff for this task.")
    else:
        print(f"Example: Use ${SKILL_NAME} to create a verified handoff for this task.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
