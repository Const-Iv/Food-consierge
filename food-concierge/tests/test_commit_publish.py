from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


def load_commit_publish_module():
    root = Path(__file__).resolve().parents[2]
    module_path = root / "scripts" / "commit_publish.py"
    spec = importlib.util.spec_from_file_location("commit_publish", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


commit_publish = load_commit_publish_module()


class CommitPublishTests(unittest.TestCase):
    def test_parse_subject_reads_version_type_and_summary(self):
        subject = commit_publish.parse_subject("Ver 0.12 feat: add publish flow")

        self.assertIsNotNone(subject)
        assert subject is not None
        self.assertEqual(subject.version_cents, 12)
        self.assertEqual(subject.change_type, "feat")
        self.assertEqual(subject.summary, "add publish flow")

    def test_next_version_rolls_from_subunit_to_next_major(self):
        self.assertEqual(commit_publish.format_version(commit_publish.next_version_cents(99)), "1.00")

    def test_highest_version_ignores_non_versioned_subjects(self):
        subjects = [
            "docs: update readme",
            "Ver 0.08 docs: update governance",
            "Ver 0.11 feat: add publish flow",
        ]

        self.assertEqual(commit_publish.highest_version_from_subjects(subjects), 11)

    def test_detect_repo_full_name_supports_ssh_and_https(self):
        self.assertEqual(
            commit_publish.detect_repo_full_name("git@github.com:Const-Iv/Food-consierge.git"),
            "Const-Iv/Food-consierge",
        )
        self.assertEqual(
            commit_publish.detect_repo_full_name("https://github.com/Const-Iv/Food-consierge.git"),
            "Const-Iv/Food-consierge",
        )

    def test_infer_summary_prefers_publish_flow_for_new_helper(self):
        paths = ["scripts/commit_publish.py", ".memory-bank/code-rules.md"]

        self.assertEqual(
            commit_publish.infer_summary("codex/shared-governance-unification", paths),
            "add versioned publish flow",
        )

    def test_infer_qa_commands_adds_targeted_publish_checks(self):
        commands = commit_publish.infer_qa_commands(
            ["scripts/commit_publish.py", "food-concierge/tests/test_commit_publish.py"]
        )
        rendered = [item.command for item in commands]

        self.assertIn("python3 -m py_compile scripts/commit_publish.py", rendered)
        self.assertIn(
            "python3 -m unittest discover -s food-concierge/tests -p 'test_commit_publish.py'",
            rendered,
        )

    def test_expects_post_merge_checks_for_runtime_surfaces(self):
        self.assertTrue(commit_publish.expects_post_merge_checks(["food-concierge/api/app.py"]))
        self.assertTrue(commit_publish.expects_post_merge_checks(["food-concierge/dashboard/app.py"]))
        self.assertTrue(commit_publish.expects_post_merge_checks(["food-concierge/webapp/src/App.tsx"]))
        self.assertFalse(commit_publish.expects_post_merge_checks(["docs/change-ledger.md", "scripts/commit_publish.py"]))


if __name__ == "__main__":
    unittest.main()
