"""Tests for the Claude Code installer layout (--host claude)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _support import INSTALL, run_python


def run_python_isolated_home(home_dir: Path, *args: object) -> subprocess.CompletedProcess[str]:
    """Run the installer with HOME isolated so personal installs never touch the real home.

    Python's ``Path.home()`` resolves differently per platform: on POSIX it
    reads ``HOME``; on Windows it reads ``USERPROFILE`` first, then falls back
    to ``HOMEDRIVE``+``HOMEPATH``. Setting only ``HOME`` leaves the Windows
    personal install pointing at the real user directory (observed failing on
    windows-latest). We therefore set ``HOME`` and ``USERPROFILE`` together and
    clear the Windows drive/path pair so the isolated path wins everywhere.

    ``home_dir`` is resolved to its canonical form before being exported,
    because ``tempfile`` on Windows returns a DOS 8.3 short name (e.g.
    ``RUNNER~1`` for ``runneradmin``) while the installer's ``Path.home()``
    resolves to the full name. Comparing those strings directly fails even
    though both point at the same directory.
    """

    resolved = home_dir.resolve()
    process_env = os.environ.copy()
    home_str = str(resolved)
    process_env["HOME"] = home_str
    process_env["USERPROFILE"] = home_str
    process_env.pop("HOMEDRIVE", None)
    process_env.pop("HOMEPATH", None)
    return subprocess.run(
        [sys.executable, str(INSTALL), *(str(item) for item in args)],
        cwd=str(INSTALL.parent.parent),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=process_env,
    )


class InstallClaudePersonalTests(unittest.TestCase):
    """Exercise --target user --host claude into an isolated HOME."""

    def test_claude_personal_dry_run_targets_home_claude(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result = run_python_isolated_home(
                Path(temporary),
                "--target",
                "user",
                "--host",
                "claude",
                "--dry-run",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("DRY RUN", result.stdout)
            self.assertIn("host=claude", result.stdout)
            # The destination must point at ~/.claude/skills within the isolated HOME.
            # Resolve to a canonical path: on Windows the temp dir is a DOS 8.3
            # short name (RUNNER~1) while the installer prints the full name, so a
            # raw string compare would fail even though both refer to the same dir.
            expected = str((Path(temporary) / ".claude" / "skills" / "write-codex-handoff").resolve())
            self.assertIn(expected, result.stdout)
            self.assertFalse((Path(temporary) / ".claude").exists())

    def test_claude_personal_install_writes_under_isolated_home(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result = run_python_isolated_home(
                Path(temporary),
                "--target",
                "user",
                "--host",
                "claude",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            skill_file = (
                Path(temporary) / ".claude" / "skills" / "write-codex-handoff" / "SKILL.md"
            )
            self.assertTrue(skill_file.is_file())
            self.assertIn("Example: Use /write-codex-handoff", result.stdout)

    def test_claude_personal_does_not_overwrite_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            first = run_python_isolated_home(Path(temporary), "--target", "user", "--host", "claude")
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            skill_file = (
                Path(temporary) / ".claude" / "skills" / "write-codex-handoff" / "SKILL.md"
            )
            original = skill_file.read_text(encoding="utf-8")
            second = run_python_isolated_home(Path(temporary), "--target", "user", "--host", "claude")
            self.assertEqual(second.returncode, 1)
            self.assertIn("already exists", second.stderr)
            self.assertEqual(skill_file.read_text(encoding="utf-8"), original)

    def test_claude_personal_force_creates_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(
                run_python_isolated_home(Path(temporary), "--target", "user", "--host", "claude").returncode,
                0,
            )
            forced = run_python_isolated_home(
                Path(temporary), "--target", "user", "--host", "claude", "--force"
            )
            self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)
            skills_dir = Path(temporary) / ".claude" / "skills"
            backups = list(skills_dir.glob("write-codex-handoff.backup-*"))
            self.assertEqual(len(backups), 1)


class InstallClaudeProjectTests(unittest.TestCase):
    """Exercise --target project --host claude landing in .claude/skills."""

    def test_claude_project_dry_run_targets_dot_claude_skills(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "project with spaces 中文"
            project.mkdir()
            result = run_python(
                INSTALL,
                "--target",
                "project",
                "--host",
                "claude",
                "--project",
                project,
                "--dry-run",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("DRY RUN", result.stdout)
            self.assertFalse((project / ".claude").exists())
            self.assertIn(
                str((project / ".claude" / "skills" / "write-codex-handoff").resolve()),
                result.stdout,
            )

    def test_claude_project_install_lands_in_dot_claude_skills(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "project"
            project.mkdir()
            result = run_python(
                INSTALL,
                "--target",
                "project",
                "--host",
                "claude",
                "--project",
                project,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            skill_file = project / ".claude" / "skills" / "write-codex-handoff" / "SKILL.md"
            self.assertTrue(skill_file.is_file())
            # The Codex .agents layout must NOT be created under the Claude host.
            self.assertFalse((project / ".agents").exists())

    def test_claude_project_force_creates_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "project"
            project.mkdir()
            first = run_python(
                INSTALL, "--target", "project", "--host", "claude", "--project", project
            )
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            forced = run_python(
                INSTALL,
                "--target",
                "project",
                "--host",
                "claude",
                "--project",
                project,
                "--force",
            )
            self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)
            backups = list((project / ".claude" / "skills").glob("write-codex-handoff.backup-*"))
            self.assertEqual(len(backups), 1)


if __name__ == "__main__":
    unittest.main()
