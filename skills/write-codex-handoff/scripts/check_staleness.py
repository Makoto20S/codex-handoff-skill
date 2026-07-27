#!/usr/bin/env python3
"""Compare a Codex handoff with the current workspace state."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import timezone
from pathlib import Path
from typing import Any

from _handoff_common import (
    collect_git_state,
    now_local,
    parse_datetime,
    read_metadata,
    relation_between_heads,
    resolve_recorded_path,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""

    parser = argparse.ArgumentParser(description="Check whether a Codex handoff is stale or changed.")
    parser.add_argument("handoff", type=Path, help="Handoff Markdown file.")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="Current workspace.")
    parser.add_argument("--max-age-hours", type=float, default=72.0, help="Age threshold in hours.")
    parser.add_argument("--json", action="store_true", help="Emit stable JSON output.")
    parser.add_argument("--strict", action="store_true", help="Treat unknown checks as material.")
    return parser


def evaluate_staleness(
    handoff_path: Path, workspace: Path, max_age_hours: float = 72.0, strict: bool = False
) -> dict[str, Any]:
    """Return a stable staleness report without raising for ordinary unknown state."""

    text, metadata = read_metadata(handoff_path)
    del text
    workspace = workspace.resolve()
    state = collect_git_state(workspace)
    generated = parse_datetime(metadata.get("generated_at"))
    changes: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    material = False
    stale = False
    unable = False
    age_hours: float | None = None
    if generated is None:
        warnings.append({"category": "timestamp", "message": "generated_at is invalid"})
        unable = True
    else:
        age_hours = (now_local().astimezone(timezone.utc) - generated.astimezone(timezone.utc)).total_seconds() / 3600
        if age_hours > max_age_hours:
            stale = True
            material = True
            changes.append({"category": "age", "message": f"handoff age {age_hours:.2f}h exceeds {max_age_hours:.2f}h"})
    relation = "unknown"
    if not state.available:
        warnings.append({"category": "git", "message": "Git unavailable or workspace is not a repository"})
        unable = True
    else:
        recorded_repo = str(metadata.get("repository", "unknown"))
        if recorded_repo not in {"", "unknown"} and state.repository != recorded_repo:
            stale = True
            material = True
            changes.append({"category": "repository", "message": f"repository changed: {recorded_repo} -> {state.repository}"})
        recorded_branch = str(metadata.get("branch", "unknown"))
        if recorded_branch not in {"", "unknown"} and state.branch != recorded_branch:
            stale = True
            material = True
            changes.append({"category": "branch", "message": f"branch changed: {recorded_branch} -> {state.branch}"})
        recorded_head = str(metadata.get("head", "unknown"))
        if recorded_head not in {"", "unknown"}:
            relation = relation_between_heads(state.root or workspace, recorded_head, state.head)
            if relation != "same":
                material = True
                changes.append({"category": "head", "message": f"HEAD relationship: {relation}"})
                if relation in {"current_behind", "diverged", "unknown"}:
                    stale = True
        recorded_dirty = sorted(str(item) for item in metadata.get("dirty_paths", []) if isinstance(item, str))
        current_dirty = sorted(state.dirty_paths)
        if recorded_dirty != current_dirty:
            material = True
            changes.append({"category": "dirty_paths", "message": "dirty paths changed"})
    missing_critical: list[str] = []
    for value in metadata.get("critical_files", []):
        if isinstance(value, str) and not resolve_recorded_path(value, handoff_path, workspace).exists():
            missing_critical.append(value)
    if missing_critical:
        stale = True
        material = True
        changes.append({"category": "critical_files", "message": "missing: " + ", ".join(missing_critical)})
    continues_from = metadata.get("continues_from")
    missing_continues_from: str | None = None
    if isinstance(continues_from, str) and continues_from:
        if not resolve_recorded_path(continues_from, handoff_path, workspace).exists():
            missing_continues_from = continues_from
            stale = True
            material = True
            changes.append({"category": "continues_from", "message": f"missing prior handoff: {continues_from}"})
    if stale:
        status = "stale"
    elif material:
        status = "changed"
    elif unable:
        status = "unknown"
    else:
        status = "current"
    if strict and unable and status == "unknown":
        material = True
    return {
        "file": str(handoff_path.resolve()),
        "workspace": str(workspace),
        "status": status,
        "age_hours": round(age_hours, 4) if age_hours is not None else None,
        "max_age_hours": max_age_hours,
        "repository": {"recorded": metadata.get("repository", "unknown"), "current": state.repository},
        "branch": {"recorded": metadata.get("branch", "unknown"), "current": state.branch},
        "head": {"recorded": metadata.get("head", "unknown"), "current": state.head, "relationship": relation},
        "dirty_paths": {"recorded": metadata.get("dirty_paths", []), "current": list(state.dirty_paths)},
        "missing_critical_files": missing_critical,
        "missing_continues_from": missing_continues_from,
        "changes": changes,
        "warnings": warnings,
        "unable_to_evaluate": unable,
        "material_difference": material,
    }


def main(argv: list[str] | None = None) -> int:
    """Run the command-line program."""

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    if args.max_age_hours < 0:
        print("error: --max-age-hours must be non-negative", file=sys.stderr)
        return 2
    try:
        report = evaluate_staleness(
            args.handoff.expanduser().resolve(),
            args.workspace.expanduser().resolve(),
            args.max_age_hours,
            args.strict,
        )
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    else:
        print(f"{report['status'].upper()}: {report['file']}")
        for item in report["changes"]:
            print(f"CHANGE [{item['category']}]: {item['message']}")
        for item in report["warnings"]:
            print(f"WARNING [{item['category']}]: {item['message']}")
    if report["status"] in {"stale", "changed"}:
        return 1
    if report["status"] == "unknown":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
