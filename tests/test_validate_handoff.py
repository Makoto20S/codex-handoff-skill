"""Tests for structural and sensitive-data validation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _support import VALIDATE, create_handoff, run_python


class ValidateHandoffTests(unittest.TestCase):
    """Exercise required sections, secrets, placeholders, and redaction."""

    def make_valid(self, root: Path) -> Path:
        workspace = root / "workspace"
        workspace.mkdir()
        return create_handoff(workspace, root / "out", "validation")

    def test_normal_handoff_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            handoff = self.make_valid(Path(temporary))
            result = run_python(VALIDATE, handoff)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PASS", result.stdout)

    def test_missing_required_section_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            handoff = self.make_valid(Path(temporary))
            text = handoff.read_text(encoding="utf-8")
            text = text.replace("## Verification Results", "## Removed Verification Results")
            handoff.write_text(text, encoding="utf-8")
            result = run_python(VALIDATE, handoff)
            self.assertEqual(result.returncode, 1)
            self.assertIn("missing required section: Verification Results", result.stdout)

    def test_sensitive_patterns_are_detected(self) -> None:
        samples = {
            "private-key": "-----BEGIN OPENSSH PRIVATE KEY-----",
            "bearer-token": "Authorization: Bearer abcdefghijklmnop",
            "secret-assignment": "password=correct-horse-battery-staple",
            "cookie": "Cookie: session=abcdef123456",
            "credential-url": "https://alice:secret@example.invalid/private",
            "slack-token": "xoxb-12345678901234567890",
        }
        for expected, sample in samples.items():
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as temporary:
                handoff = self.make_valid(Path(temporary))
                handoff.write_text(handoff.read_text(encoding="utf-8") + f"\n{sample}\n", encoding="utf-8")
                result = run_python(VALIDATE, handoff)
                self.assertEqual(result.returncode, 1)
                self.assertIn(expected, result.stdout)

    def test_redacted_values_do_not_trigger_secret_findings(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            handoff = self.make_valid(Path(temporary))
            redacted = "\nAuthorization: Bearer [REDACTED]\npassword=[REDACTED]\nCookie: [REDACTED]\n"
            handoff.write_text(handoff.read_text(encoding="utf-8") + redacted, encoding="utf-8")
            result = run_python(VALIDATE, handoff)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_non_secret_variable_name_does_not_trigger_env_scanner(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            handoff = self.make_valid(Path(temporary))
            handoff.write_text(
                handoff.read_text(encoding="utf-8") + "\nMONKEY=banana\n",
                encoding="utf-8",
            )
            result = run_python(VALIDATE, handoff)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_header_metadata_mismatch_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            handoff = self.make_valid(Path(temporary))
            text = handoff.read_text(encoding="utf-8").replace(
                "- **Branch:** unknown", "- **Branch:** different-branch", 1
            )
            handoff.write_text(text, encoding="utf-8")
            result = run_python(VALIDATE, handoff)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Branch header differs from metadata", result.stdout)

    def test_unreplaced_placeholder_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            handoff = self.make_valid(Path(temporary))
            handoff.write_text(handoff.read_text(encoding="utf-8") + "\n{{UNFILLED_FIELD}}\n", encoding="utf-8")
            result = run_python(VALIDATE, handoff, "--json")
            self.assertEqual(result.returncode, 1)
            self.assertIn('"category": "placeholder"', result.stdout)

    def test_unresolved_item_requires_next_action_and_success_criteria(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            handoff = self.make_valid(Path(temporary))
            text = handoff.read_text(encoding="utf-8")
            old = "No unresolved item has been documented yet. Add each item as a level-three heading with `Evidence`, `Reason unresolved`, `Impact`, `Next action`, and `Success criteria` fields."
            new = "### Broken build\n\n**Evidence:** The build exits nonzero.\n\n**Reason unresolved:** Cause unknown.\n\n**Impact:** Release blocked."
            handoff.write_text(text.replace(old, new), encoding="utf-8")
            result = run_python(VALIDATE, handoff)
            self.assertEqual(result.returncode, 1)
            self.assertIn("lacks Next action", result.stdout)
            self.assertIn("lacks Success criteria", result.stdout)


if __name__ == "__main__":
    unittest.main()
