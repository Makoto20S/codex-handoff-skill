#!/usr/bin/env python3
"""List Codex handoffs by embedded generation time."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from _handoff_common import collect_git_state, output_directory_candidates, parse_datetime, read_metadata
from check_staleness import evaluate_staleness
from validate_handoff import validate_text


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""

    parser = argparse.ArgumentParser(description="List available Codex handoff documents.")
    parser.add_argument("--output-dir", type=Path, help="Handoff directory to scan.")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="Workspace for status checks.")
    parser.add_argument("--max-age-hours", type=float, default=72.0, help="Age threshold in hours.")
    parser.add_argument("--limit", type=int, default=20, help="Maximum results to show.")
    parser.add_argument("--json", action="store_true", help="Emit stable JSON output.")
    return parser


def choose_scan_directory(explicit: Path | None, workspace: Path) -> Path:
    """Choose the first existing directory using standard resolution priority."""

    state = collect_git_state(workspace)
    for candidate in output_directory_candidates(explicit, workspace, state):
        if candidate.is_dir():
            return candidate
    if explicit is not None:
        return explicit.expanduser().resolve()
    env_dir = os.environ.get("CODEX_HANDOFF_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return output_directory_candidates(None, workspace, state)[0]


def list_entries(output_dir: Path, workspace: Path, max_age_hours: float) -> list[dict[str, Any]]:
    """Parse all Markdown handoffs while isolating malformed files."""

    entries: list[dict[str, Any]] = []
    if not output_dir.is_dir():
        return entries
    for path in output_dir.rglob("*.md"):
        try:
            text, metadata = read_metadata(path)
            generated = parse_datetime(metadata.get("generated_at"))
            if generated is None:
                raise ValueError("invalid generated_at")
            validation_errors = [item for item in validate_text(text) if item.severity == "error"]
            if validation_errors:
                status = "invalid"
                valid = False
                error = "; ".join(item.message for item in validation_errors)
            else:
                status = evaluate_staleness(path, workspace, max_age_hours)["status"]
                valid = True
                error = None
            entry = {
                "file": str(path.resolve()),
                "topic": metadata.get("topic", "unknown"),
                "generated_at": generated.isoformat(),
                "branch": metadata.get("branch", "unknown"),
                "head": metadata.get("head", "unknown"),
                "status": status,
                "valid": valid,
                "error": error,
                "_sort": generated.astimezone(timezone.utc).timestamp(),
            }
        except (OSError, UnicodeError, ValueError) as exc:
            try:
                fallback = path.stat().st_mtime
                fallback_iso = datetime.fromtimestamp(fallback, tz=timezone.utc).isoformat()
            except OSError:
                fallback = 0.0
                fallback_iso = "unknown"
            entry = {
                "file": str(path.resolve()),
                "topic": "unknown",
                "generated_at": fallback_iso,
                "branch": "unknown",
                "head": "unknown",
                "status": "invalid",
                "valid": False,
                "error": str(exc),
                "_sort": fallback,
            }
        entries.append(entry)
    entries.sort(key=lambda item: float(item["_sort"]), reverse=True)
    for entry in entries:
        entry.pop("_sort", None)
    return entries


def main(argv: list[str] | None = None) -> int:
    """Run the command-line program."""

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    if args.limit < 1 or args.max_age_hours < 0:
        print("error: --limit must be positive and --max-age-hours non-negative", file=sys.stderr)
        return 2
    workspace = args.workspace.expanduser().resolve()
    output_dir = choose_scan_directory(args.output_dir, workspace)
    entries = list_entries(output_dir, workspace, args.max_age_hours)[: args.limit]
    if args.json:
        print(json.dumps({"output_dir": str(output_dir), "handoffs": entries}, ensure_ascii=False, sort_keys=True))
    else:
        print(f"Handoffs in {output_dir}")
        if not entries:
            print("No handoffs found.")
        for entry in entries:
            head = str(entry["head"])
            print(
                f"{entry['generated_at']}  {entry['status']:<7}  {entry['topic']}  "
                f"branch={entry['branch']} head={head[:12]} file={entry['file']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
