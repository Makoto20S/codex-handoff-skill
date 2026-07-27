"""Shared standard-library helpers for Codex handoff scripts."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit


METADATA_MARKER = "<!-- codex-handoff-metadata"
METADATA_END = "-->"
REQUIRED_SECTIONS = (
    "Executive Summary",
    "User Goals and Request History",
    "Conversation Trajectory",
    "Confirmed Current State",
    "Completed Work",
    "Resolved Problems and Root Causes",
    "Failed or Superseded Approaches",
    "Unresolved Problems",
    "Required Next Work",
    "Resume Commands",
    "Files and Artifacts",
    "Git and Workspace State",
    "Runtime and Remote State",
    "Verification Results",
    "Risks and Operational Notes",
    "Next Conversation First Actions",
    "Sensitive Information Handling",
)
VALID_STATUSES = {"completed", "in-progress", "blocked", "unknown"}


@dataclass(frozen=True)
class GitState:
    """Sanitized repository state collected without mutating Git."""

    available: bool
    root: Path | None
    repository: str
    branch: str
    head: str
    dirty_paths: tuple[str, ...]
    recent_log: tuple[str, ...]


def run_process(args: list[str], cwd: Path) -> tuple[int, str, str]:
    """Run an argument-array command and return code, stdout, and stderr."""

    try:
        completed = subprocess.run(
            args,
            cwd=str(cwd),
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (FileNotFoundError, OSError) as exc:
        return 127, "", str(exc)
    return completed.returncode, completed.stdout.rstrip("\r\n"), completed.stderr.strip()


def git_output(workspace: Path, args: Iterable[str]) -> str | None:
    """Return stripped Git stdout or None when the command fails."""

    code, stdout, _ = run_process(["git", *args], workspace)
    return stdout if code == 0 else None


def sanitize_remote(remote: str | None) -> str:
    """Reduce a Git remote to a credential-free host/path identifier."""

    if not remote:
        return "unknown"
    value = remote.strip()
    scp_match = re.fullmatch(r"(?:[^@/:]+@)?([^/:]+):(.+)", value)
    if scp_match and "://" not in value:
        host, path = scp_match.groups()
        clean_path = path.strip("/")
        if clean_path.endswith(".git"):
            clean_path = clean_path[:-4]
        return f"{host}/{clean_path}" if clean_path else host
    parsed = urlsplit(value)
    if parsed.scheme and parsed.hostname:
        clean_path = parsed.path.strip("/")
        if clean_path.endswith(".git"):
            clean_path = clean_path[:-4]
        return f"{parsed.hostname}/{clean_path}" if clean_path else parsed.hostname
    path = Path(value)
    name = path.name.removesuffix(".git")
    return f"local/{name}" if name else "unknown"


def collect_git_state(workspace: Path) -> GitState:
    """Collect safe Git metadata, returning an unavailable state on failure."""

    root_text = git_output(workspace, ["rev-parse", "--show-toplevel"])
    if not root_text:
        return GitState(False, None, "unknown", "unknown", "unknown", (), ())
    root = Path(root_text).resolve()
    branch = git_output(root, ["branch", "--show-current"]) or "unknown"
    head = git_output(root, ["rev-parse", "HEAD"]) or "unknown"
    status = git_output(root, ["-c", "core.quotePath=false", "status", "--short", "-z"])
    dirty_paths: list[str] = []
    if status:
        records = status.split("\0")
        index = 0
        while index < len(records):
            record = records[index]
            if not record:
                index += 1
                continue
            if len(record) >= 4:
                status_code = record[:2]
                dirty_paths.append(record[3:])
                index += 2 if "R" in status_code or "C" in status_code else 1
            else:
                index += 1
    log_text = git_output(root, ["log", "-5", "--oneline"])
    remote = git_output(root, ["remote", "get-url", "origin"])
    return GitState(
        True,
        root,
        sanitize_remote(remote),
        branch,
        head,
        tuple(dirty_paths),
        tuple(log_text.splitlines()) if log_text else (),
    )


def now_local() -> datetime:
    """Return a timezone-aware local datetime."""

    return datetime.now().astimezone()


def parse_datetime(value: Any) -> datetime | None:
    """Parse a timezone-aware ISO 8601 datetime."""

    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def safe_slug(topic: str) -> str:
    """Create a portable Unicode topic slug."""

    slug = re.sub(r"[\W_]+", "-", topic.casefold(), flags=re.UNICODE).strip("-")
    return slug[:64].strip("-") or "handoff"


def safe_topic_title(topic: str) -> str:
    """Collapse a user topic to a bounded single-line Markdown title."""

    title = " ".join(topic.split())
    return title[:160].strip() or "handoff"


def parse_metadata_text(text: str) -> dict[str, Any]:
    """Parse the embedded JSON metadata comment."""

    start = text.find(METADATA_MARKER)
    if start < 0:
        raise ValueError("missing codex-handoff metadata block")
    content_start = start + len(METADATA_MARKER)
    end = text.find(METADATA_END, content_start)
    if end < 0:
        raise ValueError("unterminated codex-handoff metadata block")
    raw = text[content_start:end].strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid metadata JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError("metadata JSON must be an object")
    return data


def read_metadata(path: Path) -> tuple[str, dict[str, Any]]:
    """Read a UTF-8 handoff and parse its metadata."""

    text = path.read_text(encoding="utf-8")
    return text, parse_metadata_text(text)


def markdown_sections(text: str) -> dict[str, str]:
    """Return level-two Markdown sections keyed by heading."""

    matches = list(re.finditer(r"(?m)^## ([^\n]+)\s*$", text))
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[match.group(1).strip()] = text[start:end].strip()
    return sections


def output_directory_candidates(
    explicit: Path | None, workspace: Path, git_state: GitState | None = None
) -> list[Path]:
    """Return deduplicated handoff directory candidates in priority order."""

    state = git_state or collect_git_state(workspace)
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(explicit.expanduser())
    env_dir = os.environ.get("CODEX_HANDOFF_DIR")
    if env_dir:
        candidates.append(Path(env_dir).expanduser())
    if state.root is not None:
        candidates.append(state.root / ".codex" / "handoffs")
    candidates.append(workspace / ".codex" / "handoffs")
    result: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        key = os.path.normcase(str(resolved))
        if key not in seen:
            seen.add(key)
            result.append(resolved)
    return result


def choose_output_directory(
    explicit: Path | None, workspace: Path, git_state: GitState | None = None
) -> tuple[Path, list[str]]:
    """Create and return the first writable output directory and warnings."""

    warnings: list[str] = []
    for candidate in output_directory_candidates(explicit, workspace, git_state):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / f".handoff-write-probe-{os.getpid()}"
            with probe.open("x", encoding="utf-8") as handle:
                handle.write("")
            probe.unlink()
            return candidate, warnings
        except OSError as exc:
            warnings.append(f"cannot use {candidate}: {exc}")
    raise OSError("no writable handoff directory is available")


def relation_between_heads(workspace: Path, old_head: str, current_head: str) -> str:
    """Classify the ancestry relationship between recorded and current HEAD."""

    if old_head == current_head:
        return "same"
    old_is_ancestor, _, _ = run_process(
        ["git", "merge-base", "--is-ancestor", old_head, current_head], workspace
    )
    current_is_ancestor, _, _ = run_process(
        ["git", "merge-base", "--is-ancestor", current_head, old_head], workspace
    )
    if old_is_ancestor == 0:
        return "current_ahead"
    if current_is_ancestor == 0:
        return "current_behind"
    old_exists, _, _ = run_process(
        ["git", "cat-file", "-e", f"{old_head}^{{commit}}"], workspace
    )
    current_exists, _, _ = run_process(
        ["git", "cat-file", "-e", f"{current_head}^{{commit}}"], workspace
    )
    return "diverged" if old_exists == 0 and current_exists == 0 else "unknown"


def resolve_recorded_path(value: str, handoff_path: Path, workspace: Path) -> Path:
    """Resolve an absolute, handoff-relative, or workspace-relative recorded path."""

    recorded = Path(value)
    if recorded.is_absolute():
        return recorded
    workspace_candidate = workspace / recorded
    if workspace_candidate.exists():
        return workspace_candidate
    return handoff_path.parent / recorded
