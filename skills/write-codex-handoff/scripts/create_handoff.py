#!/usr/bin/env python3
"""Create a non-overwriting Codex handoff draft with sanitized metadata."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from _handoff_common import (
    choose_output_directory,
    collect_git_state,
    now_local,
    safe_slug,
    safe_topic_title,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""

    parser = argparse.ArgumentParser(
        description="Create a safe Codex handoff draft without overwriting existing files."
    )
    parser.add_argument("topic", help="Short handoff topic used in the title and filename.")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="Workspace to inspect.")
    parser.add_argument("--output-dir", type=Path, help="Preferred output directory.")
    parser.add_argument("--continues-from", type=Path, help="Previous handoff path.")
    parser.add_argument(
        "--print-path-only", action="store_true", help="Print only the created absolute path."
    )
    return parser


def render_handoff(topic: str, workspace: Path, continues_from: Path | None) -> str:
    """Render the bundled handoff template with current safe metadata."""

    state = collect_git_state(workspace)
    generated = now_local()
    title = safe_topic_title(topic)
    slug = safe_slug(title)
    previous = str(continues_from.resolve()) if continues_from else None
    metadata = {
        "schema_version": 1,
        "generated_at": generated.isoformat(timespec="seconds"),
        "topic": slug,
        "workspace_name": workspace.name or "workspace",
        "repository": state.repository,
        "branch": state.branch,
        "head": state.head,
        "dirty_paths": list(state.dirty_paths),
        "critical_files": [],
        "recent_commits": list(state.recent_log),
        "continues_from": previous,
    }
    template_path = Path(__file__).resolve().parent.parent / "references" / "handoff-template.md"
    template = template_path.read_text(encoding="utf-8")
    replacements = {
        "{{TOPIC_TITLE}}": title,
        "{{GENERATED_AT}}": metadata["generated_at"],
        "{{WORKSPACE}}": str(workspace),
        "{{REPOSITORY}}": state.repository,
        "{{BRANCH}}": state.branch,
        "{{HEAD}}": state.head,
        "{{SCOPE}}": title,
        "{{CONTINUES_FROM}}": previous or "none",
        "{{METADATA_JSON}}": json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True),
        "{{RECENT_COMMITS}}": "\n".join(f"- `{item}`" for item in state.recent_log) or "- unknown",
    }
    for marker, value in replacements.items():
        template = template.replace(marker, str(value))
    return template


def exclusive_write(output_dir: Path, topic: str, content: str) -> Path:
    """Write content using exclusive creation and return the chosen path."""

    stamp = now_local().strftime("%Y-%m-%d_%H%M%S")
    slug = safe_slug(topic)
    for version in range(1000):
        suffix = "" if version == 0 else f"-{version + 1}"
        candidate = output_dir / f"{stamp}_{slug}{suffix}.md"
        try:
            with candidate.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
            return candidate.resolve()
        except FileExistsError:
            continue
    raise OSError("could not allocate a unique handoff filename")


def main(argv: list[str] | None = None) -> int:
    """Run the command-line program."""

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    workspace = args.workspace.expanduser().resolve()
    if not workspace.is_dir():
        print(f"error: workspace is not a directory: {workspace}", file=sys.stderr)
        return 2
    state = collect_git_state(workspace)
    try:
        output_dir, warnings = choose_output_directory(args.output_dir, workspace, state)
        content = render_handoff(args.topic, workspace, args.continues_from)
        created = exclusive_write(output_dir, args.topic, content)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    if args.print_path_only:
        print(created)
    else:
        print(f"Created handoff: {created}")
        print("Review and enrich semantic sections, then run validate_handoff.py.")
        print("Review internal paths and operational details before public upload.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
