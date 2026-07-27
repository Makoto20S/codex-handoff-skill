#!/usr/bin/env python3
"""Validate Codex handoff structure and scan deterministic secret patterns."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from _handoff_common import (
    REQUIRED_SECTIONS,
    VALID_STATUSES,
    markdown_sections,
    parse_datetime,
    parse_metadata_text,
)


@dataclass(frozen=True)
class Finding:
    """A validation error or warning."""

    severity: str
    category: str
    message: str
    line: int | None = None


SECRET_PATTERNS = (
    ("private-key", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("gitlab-token", re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}\b")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("openai-token", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,}\b")),
    ("stripe-live-key", re.compile(r"\bsk_live_[A-Za-z0-9]{16,}\b")),
    ("bearer-token", re.compile(r"(?i)\bAuthorization\s*:\s*Bearer\s+(?!\[REDACTED\])\S+")),
    ("cookie", re.compile(r"(?i)^\s*(?:Set-)?Cookie\s*:\s*(?!\[REDACTED\])\S+")),
    (
        "secret-assignment",
        re.compile(
            r"(?i)\b(?:api[_-]?key|token|password|passwd)\s*[:=]\s*[\"']?(?!\[REDACTED\])[^\s\"']{4,}"
        ),
    ),
    ("credential-url", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/@:]+:[^\s/@]+@[^\s]+", re.I)),
    ("sshpass", re.compile(r"(?i)\bsshpass\s+-p\s+(?!\[REDACTED\])\S+")),
    (
        "database-credential",
        re.compile(r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^\s/@:]+:[^\s/@]+@"),
    ),
    (
        "env-secret",
        re.compile(
            r"^\s*(?:export\s+)?(?:[A-Z0-9]+_)*(?:API_KEY|ACCESS_KEY|TOKEN|SECRET|PASSWORD|PASSWD)(?:_[A-Z0-9]+)*\s*=\s*(?!\[REDACTED\])\S+",
            re.I,
        ),
    ),
)
PLACEHOLDER_PATTERNS = (
    re.compile(r"\{\{[A-Z0-9_ -]+\}\}"),
    re.compile(r"\[TODO(?::[^\]]*)?\]", re.I),
    re.compile(r"\[NEEDS SESSION EVIDENCE\]", re.I),
    re.compile(r"\bTBD\b"),
    re.compile(r"<[A-Za-z][A-Za-z0-9 _./:-]{1,80}>")
)


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""

    parser = argparse.ArgumentParser(description="Validate a Codex handoff document.")
    parser.add_argument("handoff", type=Path, help="Handoff Markdown file.")
    parser.add_argument("--json", action="store_true", help="Emit stable JSON output.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures.")
    return parser


def line_number(text: str, offset: int) -> int:
    """Return a one-based line number for a text offset."""

    return text.count("\n", 0, offset) + 1


def scan_secrets_and_placeholders(text: str) -> list[Finding]:
    """Return deterministic line-oriented security and placeholder findings."""

    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), 1):
        for category, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(line):
                if "[REDACTED]" not in match.group(0).upper():
                    findings.append(Finding("error", category, "suspected sensitive value", number))
                    break
        for pattern in PLACEHOLDER_PATTERNS:
            if pattern.search(line):
                findings.append(Finding("error", "placeholder", "unfinished template marker", number))
                break
    return findings


def validate_text(text: str) -> list[Finding]:
    """Validate a handoff document already loaded into memory."""

    findings: list[Finding] = []
    if not re.search(r"(?m)^# Codex Handoff: \S", text):
        findings.append(Finding("error", "title", "missing '# Codex Handoff:' title"))
    sections = markdown_sections(text)
    for required in REQUIRED_SECTIONS:
        if required not in sections:
            findings.append(Finding("error", "section", f"missing required section: {required}"))
        elif not sections[required].strip():
            findings.append(Finding("warning", "empty-section", f"empty section: {required}"))
    try:
        metadata = parse_metadata_text(text)
    except ValueError as exc:
        findings.append(Finding("error", "metadata", str(exc)))
        metadata = {}
    generated: object = None
    if metadata:
        if metadata.get("schema_version") != 1:
            findings.append(Finding("error", "metadata", "schema_version must be 1"))
        generated = parse_datetime(metadata.get("generated_at"))
        if generated is None:
            findings.append(
                Finding("error", "timestamp", "generated_at must be an ISO 8601 timestamp with timezone")
            )
        required_keys = {
            "topic",
            "workspace_name",
            "repository",
            "branch",
            "head",
            "dirty_paths",
            "continues_from",
        }
        for key in sorted(required_keys - metadata.keys()):
            findings.append(Finding("error", "metadata", f"missing metadata key: {key}"))
        if not isinstance(metadata.get("dirty_paths"), list):
            findings.append(Finding("error", "metadata", "dirty_paths must be a JSON array"))
        elif not all(isinstance(item, str) for item in metadata["dirty_paths"]):
            findings.append(Finding("error", "metadata", "dirty_paths entries must be strings"))
        if "critical_files" in metadata and not isinstance(metadata["critical_files"], list):
            findings.append(Finding("error", "metadata", "critical_files must be a JSON array"))
        elif "critical_files" in metadata and not all(
            isinstance(item, str) for item in metadata["critical_files"]
        ):
            findings.append(Finding("error", "metadata", "critical_files entries must be strings"))
        if "recent_commits" in metadata and not isinstance(metadata["recent_commits"], list):
            findings.append(Finding("error", "metadata", "recent_commits must be a JSON array"))
        elif "recent_commits" in metadata and not all(
            isinstance(item, str) for item in metadata["recent_commits"]
        ):
            findings.append(Finding("error", "metadata", "recent_commits entries must be strings"))
    status_match = re.search(r"(?mi)^- \*\*Overall status:\*\*\s*([^\s]+)", text)
    if not status_match or status_match.group(1).casefold() not in VALID_STATUSES:
        findings.append(
            Finding("error", "status", "Overall status must be completed, in-progress, blocked, or unknown")
        )
    generated_match = re.search(r"(?mi)^- \*\*Generated:\*\*\s*(\S+)", text)
    header_generated = parse_datetime(generated_match.group(1)) if generated_match else None
    if header_generated is None:
        findings.append(Finding("error", "timestamp", "Generated header must use an absolute ISO timestamp"))
    elif generated is not None and header_generated != generated:
        findings.append(Finding("error", "consistency", "Generated header differs from metadata"))
    schema_match = re.search(r"(?mi)^- \*\*Schema version:\*\*\s*(\S+)", text)
    if not schema_match or schema_match.group(1) != "1":
        findings.append(Finding("error", "schema", "Schema version header must be 1"))
    if metadata:
        for label, key in (("Repository", "repository"), ("Branch", "branch"), ("HEAD", "head")):
            match = re.search(rf"(?mi)^- \*\*{label}:\*\*\s*(.+?)\s*$", text)
            if match and str(metadata.get(key, "unknown")) != match.group(1).strip():
                findings.append(Finding("error", "consistency", f"{label} header differs from metadata"))
        previous_match = re.search(r"(?mi)^- \*\*Continues from:\*\*\s*(.+?)\s*$", text)
        header_previous = previous_match.group(1).strip() if previous_match else "none"
        metadata_previous = metadata.get("continues_from")
        normalized_previous = (
            "none" if metadata_previous is None or metadata_previous == "" else str(metadata_previous)
        )
        if header_previous != normalized_previous:
            findings.append(
                Finding("error", "consistency", "Continues from header differs from metadata")
            )
    findings.extend(scan_secrets_and_placeholders(text))
    actions = sections.get("Next Conversation First Actions", "")
    ordered = re.findall(r"(?m)^\s*(\d+)\.\s+\S", actions)
    if not 3 <= len(ordered) <= 7:
        findings.append(
            Finding("error", "next-actions", "Next Conversation First Actions must contain 3 to 7 ordered steps")
        )
    unresolved = sections.get("Unresolved Problems", "")
    item_matches = list(re.finditer(r"(?m)^###\s+.+$", unresolved))
    for index, item in enumerate(item_matches):
        end = item_matches[index + 1].start() if index + 1 < len(item_matches) else len(unresolved)
        body = unresolved[item.end():end]
        for field in ("Evidence", "Reason unresolved", "Impact", "Next action", "Success criteria"):
            if not re.search(rf"(?mi)^\s*(?:[-*]\s*)?\*\*{re.escape(field)}:\*\*", body):
                findings.append(
                    Finding("error", "unresolved-item", f"'{item.group(0)[4:].strip()}' lacks {field}")
                )
    if len(text) > 100_000:
        findings.append(Finding("warning", "length", "document is unusually long"))
    transcript_markers = len(re.findall(r"(?mi)^(?:user|assistant|system):\s", text))
    if transcript_markers >= 8:
        findings.append(Finding("warning", "transcript", "document may contain a copied transcript"))
    return findings


def result_payload(path: Path, findings: list[Finding], strict: bool) -> dict[str, object]:
    """Build stable machine-readable validation output."""

    failed = any(item.severity == "error" for item in findings) or (
        strict and any(item.severity == "warning" for item in findings)
    )
    return {
        "file": str(path.resolve()),
        "status": "FAIL" if failed else "PASS",
        "strict": strict,
        "errors": [asdict(item) for item in findings if item.severity == "error"],
        "warnings": [asdict(item) for item in findings if item.severity == "warning"],
    }


def main(argv: list[str] | None = None) -> int:
    """Run the command-line program."""

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        text = args.handoff.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    findings = validate_text(text)
    payload = result_payload(args.handoff, findings, args.strict)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    else:
        print(f"{payload['status']}: {payload['file']}")
        for finding in findings:
            location = f" line {finding.line}" if finding.line is not None else ""
            print(f"{finding.severity.upper()} [{finding.category}]{location}: {finding.message}")
    return 0 if payload["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
