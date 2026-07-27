"""Tests for repository and file staleness checks."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _support import STALE, create_handoff, init_git_repo, run_git, run_python, update_metadata


class CheckStalenessTests(unittest.TestCase):
    """Exercise current, changed, stale, and unknown outcomes."""

    def make_repo_handoff(self, root: Path) -> tuple[Path, Path]:
        workspace = root / "repo"
        init_git_repo(workspace)
        return workspace, create_handoff(workspace, root / "out", "staleness")

    def json_check(self, handoff: Path, workspace: Path) -> tuple[int, dict[str, object]]:
        result = run_python(STALE, handoff, "--workspace", workspace, "--json")
        return result.returncode, json.loads(result.stdout)

    def test_same_branch_and_commit_are_current(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace, handoff = self.make_repo_handoff(Path(temporary))
            code, payload = self.json_check(handoff, workspace)
            self.assertEqual(code, 0)
            self.assertEqual(payload["status"], "current")
            self.assertEqual(payload["head"]["relationship"], "same")

    def test_new_commit_is_changed_and_current_ahead(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace, handoff = self.make_repo_handoff(Path(temporary))
            (workspace / "tracked.txt").write_text("new commit\n", encoding="utf-8")
            self.assertEqual(run_git(workspace, "add", "tracked.txt").returncode, 0)
            self.assertEqual(run_git(workspace, "commit", "-m", "advance").returncode, 0)
            code, payload = self.json_check(handoff, workspace)
            self.assertEqual(code, 1)
            self.assertEqual(payload["status"], "changed")
            self.assertEqual(payload["head"]["relationship"], "current_ahead")

    def test_switching_branch_is_stale(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace, handoff = self.make_repo_handoff(Path(temporary))
            self.assertEqual(run_git(workspace, "checkout", "-b", "other-branch").returncode, 0)
            code, payload = self.json_check(handoff, workspace)
            self.assertEqual(code, 1)
            self.assertEqual(payload["status"], "stale")
            self.assertTrue(any(item["category"] == "branch" for item in payload["changes"]))

    def test_dirty_paths_change_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace, handoff = self.make_repo_handoff(Path(temporary))
            (workspace / "untracked 中文.txt").write_text("dirty\n", encoding="utf-8")
            code, payload = self.json_check(handoff, workspace)
            self.assertEqual(code, 1)
            self.assertEqual(payload["status"], "changed")
            self.assertTrue(any(item["category"] == "dirty_paths" for item in payload["changes"]))
            self.assertIn("untracked 中文.txt", payload["dirty_paths"]["current"])

    def test_non_git_directory_returns_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "not git"
            workspace.mkdir()
            handoff = create_handoff(workspace, root / "out")
            code, payload = self.json_check(handoff, workspace)
            self.assertEqual(code, 2)
            self.assertEqual(payload["status"], "unknown")

    def test_age_threshold_marks_handoff_stale(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace, handoff = self.make_repo_handoff(Path(temporary))
            update_metadata(handoff, generated_at="2000-01-01T00:00:00+00:00")
            code, payload = self.json_check(handoff, workspace)
            self.assertEqual(code, 1)
            self.assertEqual(payload["status"], "stale")
            self.assertTrue(any(item["category"] == "age" for item in payload["changes"]))

    def test_missing_continues_from_is_stale(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "repo"
            init_git_repo(workspace)
            missing = root / "missing previous.md"
            handoff = create_handoff(
                workspace,
                root / "out",
                "continued",
                "--continues-from",
                missing,
            )
            code, payload = self.json_check(handoff, workspace)
            self.assertEqual(code, 1)
            self.assertEqual(payload["status"], "stale")
            self.assertEqual(payload["missing_continues_from"], str(missing.resolve()))

    def test_deleted_critical_file_is_stale(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace, handoff = self.make_repo_handoff(Path(temporary))
            update_metadata(handoff, critical_files=["tracked.txt"])
            (workspace / "tracked.txt").unlink()
            code, payload = self.json_check(handoff, workspace)
            self.assertEqual(code, 1)
            self.assertEqual(payload["status"], "stale")
            self.assertEqual(payload["missing_critical_files"], ["tracked.txt"])


if __name__ == "__main__":
    unittest.main()
