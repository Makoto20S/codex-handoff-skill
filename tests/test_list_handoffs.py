"""Tests for listing and installation behavior."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _support import INSTALL, LIST, create_handoff, run_python, update_metadata


class ListHandoffsTests(unittest.TestCase):
    """Exercise metadata sorting and malformed-file isolation."""

    def test_list_sorts_by_metadata_time_not_filename(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            output = root / "handoffs"
            older = create_handoff(workspace, output, "z filename")
            newer = create_handoff(workspace, output, "a filename")
            update_metadata(older, generated_at="2026-01-01T00:00:00+00:00", topic="older")
            update_metadata(newer, generated_at="2026-02-01T00:00:00+00:00", topic="newer")
            result = run_python(
                LIST,
                "--output-dir",
                output,
                "--workspace",
                workspace,
                "--json",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            entries = json.loads(result.stdout)["handoffs"]
            self.assertEqual([entry["topic"] for entry in entries], ["newer", "older"])

    def test_bad_markdown_does_not_hide_valid_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            output = root / "handoffs"
            valid = create_handoff(workspace, output, "valid")
            bad = output / "broken.md"
            bad.write_text("# damaged\n", encoding="utf-8")
            result = run_python(
                LIST,
                "--output-dir",
                output,
                "--workspace",
                workspace,
                "--json",
            )
            self.assertEqual(result.returncode, 0)
            entries = json.loads(result.stdout)["handoffs"]
            self.assertEqual(len(entries), 2)
            self.assertTrue(any(entry["file"] == str(valid) and entry["valid"] for entry in entries))
            self.assertTrue(any(entry["file"] == str(bad.resolve()) and entry["status"] == "invalid" for entry in entries))

    def test_structurally_invalid_handoff_is_labeled_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            output = root / "handoffs"
            handoff = create_handoff(workspace, output, "missing section")
            text = handoff.read_text(encoding="utf-8").replace(
                "## Completed Work", "## Removed Completed Work"
            )
            handoff.write_text(text, encoding="utf-8")
            result = run_python(
                LIST,
                "--output-dir",
                output,
                "--workspace",
                workspace,
                "--json",
            )
            self.assertEqual(result.returncode, 0)
            entry = json.loads(result.stdout)["handoffs"][0]
            self.assertEqual(entry["status"], "invalid")
            self.assertFalse(entry["valid"])


class InstallerTests(unittest.TestCase):
    """Exercise dry-run and safe existing-install behavior."""

    def test_dry_run_does_not_write(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "project with spaces 中文"
            project.mkdir()
            result = run_python(INSTALL, "--target", "project", "--project", project, "--dry-run")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((project / ".agents").exists())
            self.assertIn("DRY RUN", result.stdout)

    def test_installer_does_not_overwrite_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "project"
            project.mkdir()
            first = run_python(INSTALL, "--target", "project", "--project", project)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            skill_file = project / ".agents" / "skills" / "write-codex-handoff" / "SKILL.md"
            original = skill_file.read_text(encoding="utf-8")
            second = run_python(INSTALL, "--target", "project", "--project", project)
            self.assertEqual(second.returncode, 1)
            self.assertEqual(skill_file.read_text(encoding="utf-8"), original)
            self.assertIn("already exists", second.stderr)

    def test_force_install_creates_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "project"
            project.mkdir()
            first = run_python(INSTALL, "--target", "project", "--project", project)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            forced = run_python(
                INSTALL,
                "--target",
                "project",
                "--project",
                project,
                "--force",
            )
            self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)
            backups = list((project / ".agents" / "skills").glob("write-codex-handoff.backup-*"))
            self.assertEqual(len(backups), 1)


if __name__ == "__main__":
    unittest.main()
