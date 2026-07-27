"""Tests for handoff creation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _support import CREATE, VALIDATE, create_handoff, init_git_repo, read_metadata, run_git, run_python


class CreateHandoffTests(unittest.TestCase):
    """Exercise Git, non-Git, naming, and metadata creation paths."""

    def test_create_in_temporary_git_repository(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "repo with spaces 中文"
            init_git_repo(workspace)
            (workspace / "tracked.txt").write_text("dirty content\n", encoding="utf-8")
            handoff = create_handoff(workspace, root / "outputs", "ACT inference 调试")
            metadata = read_metadata(handoff)
            self.assertEqual(metadata["schema_version"], 1)
            self.assertNotEqual(metadata["head"], "unknown")
            self.assertEqual(metadata["dirty_paths"], ["tracked.txt"])
            self.assertTrue(metadata["recent_commits"])
            self.assertIn("inference", handoff.name)

    def test_topic_is_collapsed_to_one_markdown_line(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            handoff = create_handoff(workspace, root / "out", "line one\n## injected heading")
            content = handoff.read_text(encoding="utf-8")
            self.assertIn("# Codex Handoff: line one ## injected heading", content)
            self.assertNotIn("\n## injected heading\n", content)

    def test_remote_url_credentials_are_sanitized(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "repo"
            init_git_repo(workspace)
            self.assertEqual(
                run_git(
                    workspace,
                    "remote",
                    "add",
                    "origin",
                    "https://alice:secret@github.com/example/private.git?token=hidden",
                ).returncode,
                0,
            )
            handoff = create_handoff(workspace, root / "out", "sanitize remote")
            metadata = read_metadata(handoff)
            self.assertEqual(metadata["repository"], "github.com/example/private")
            content = handoff.read_text(encoding="utf-8")
            self.assertNotIn("alice:secret", content)
            self.assertNotIn("token=hidden", content)

    def test_create_in_non_git_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "ordinary"
            workspace.mkdir()
            handoff = create_handoff(workspace, root / "out")
            metadata = read_metadata(handoff)
            self.assertEqual(metadata["repository"], "unknown")
            self.assertEqual(metadata["branch"], "unknown")
            self.assertEqual(metadata["head"], "unknown")

    def test_raw_creation_is_a_draft_until_session_evidence_is_added(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            result = run_python(
                CREATE,
                "draft",
                "--workspace",
                workspace,
                "--output-dir",
                root / "out",
                "--print-path-only",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            handoff = Path(result.stdout.strip())
            validation = run_python(VALIDATE, handoff)
            self.assertEqual(validation.returncode, 1)
            self.assertIn("NEEDS SESSION EVIDENCE", handoff.read_text(encoding="utf-8"))
            self.assertIn("placeholder", validation.stdout)

    def test_same_name_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            output = root / "out"
            first = create_handoff(workspace, output, "same topic")
            first_content = first.read_text(encoding="utf-8")
            second = create_handoff(workspace, output, "same topic")
            self.assertNotEqual(first, second)
            self.assertEqual(first.read_text(encoding="utf-8"), first_content)

    def test_json_metadata_and_windows_style_path_are_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            previous = Path(r"C:\handoffs\previous session.md")
            handoff = create_handoff(
                workspace,
                root / "out",
                "Windows path example",
                "--continues-from",
                previous,
            )
            metadata = read_metadata(handoff)
            self.assertIsInstance(metadata["dirty_paths"], list)
            self.assertTrue(str(metadata["continues_from"]).endswith("previous session.md"))


if __name__ == "__main__":
    unittest.main()
