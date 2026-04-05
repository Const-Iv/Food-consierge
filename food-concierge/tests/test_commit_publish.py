from __future__ import annotations

import argparse
import io
import importlib.util
import sys
import unittest
from unittest import mock
from pathlib import Path
from urllib.error import HTTPError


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

    def test_find_github_token_reads_git_credential_helper_when_env_missing(self):
        completed = mock.Mock(
            stdout="protocol=https\nhost=github.com\nusername=const-iv\npassword=token-from-keychain\n",
            stderr="",
            returncode=0,
        )

        with (
            mock.patch.dict(commit_publish.os.environ, {}, clear=True),
            mock.patch.object(commit_publish.subprocess, "run", return_value=completed) as run_mock,
        ):
            token = commit_publish.find_github_token(None, Path("/tmp/repo"))

        self.assertEqual(token, "token-from-keychain")
        self.assertEqual(run_mock.call_args.kwargs["cwd"], "/tmp/repo")
        self.assertEqual(run_mock.call_args.kwargs["input"], "protocol=https\nhost=github.com\n\n")
        self.assertEqual(run_mock.call_args.kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")

    def test_find_github_token_raises_when_no_auth_sources_exist(self):
        completed = mock.Mock(stdout="protocol=https\nhost=github.com\nusername=const-iv\n", stderr="", returncode=0)

        with (
            mock.patch.dict(commit_publish.os.environ, {}, clear=True),
            mock.patch.object(commit_publish.subprocess, "run", return_value=completed),
        ):
            with self.assertRaises(commit_publish.PublishFlowError) as context:
                commit_publish.find_github_token(None, Path("/tmp/repo"))

        self.assertIn("git credential helper", str(context.exception))

    def test_infer_summary_prefers_publish_flow_for_new_helper(self):
        paths = ["scripts/commit_publish.py", ".memory-bank/code-rules.md"]

        self.assertEqual(
            commit_publish.infer_summary("codex/shared-governance-unification", paths),
            "add versioned publish flow",
        )

    def test_infer_qa_commands_adds_targeted_publish_checks(self):
        with (
            mock.patch.object(commit_publish.python_runtime, "quoted_current_python", return_value="/tool/python"),
            mock.patch.object(commit_publish.python_runtime, "quoted_qa_python", return_value="/qa/python"),
        ):
            commands = commit_publish.infer_qa_commands(
                [
                    "scripts/commit_publish.py",
                    "food-concierge/tests/test_commit_publish.py",
                ],
                repo_root=Path("/tmp/repo"),
                dry_run=False,
            )
        rendered = [item.command for item in commands]

        self.assertIn("/tool/python -m py_compile scripts/commit_publish.py", rendered)
        self.assertIn("/qa/python -m unittest discover -s food-concierge/tests -p test_commit_publish.py", rendered)

    def test_infer_qa_commands_uses_repo_venv_for_python_closing_gate(self):
        with mock.patch.object(commit_publish.python_runtime, "quoted_qa_python", return_value="/qa/python"):
            commands = commit_publish.infer_qa_commands(
                ["food-concierge/bot/services/ranking.py"],
                repo_root=Path("/tmp/repo"),
                dry_run=False,
            )

        self.assertEqual(commands[-1].command, "/qa/python -m pytest food-concierge")

    def test_expects_post_merge_checks_for_runtime_surfaces(self):
        self.assertTrue(commit_publish.expects_post_merge_checks(["food-concierge/api/app.py"]))
        self.assertTrue(commit_publish.expects_post_merge_checks(["food-concierge/dashboard/app.py"]))
        self.assertTrue(commit_publish.expects_post_merge_checks(["food-concierge/webapp/src/App.tsx"]))
        self.assertFalse(commit_publish.expects_post_merge_checks(["docs/change-ledger.md", "scripts/commit_publish.py"]))

    def test_list_worktrees_parses_porcelain_output(self):
        raw = (
            "worktree /tmp/root\n"
            "HEAD 111\n"
            "branch refs/heads/main\n\n"
            "worktree /tmp/task\n"
            "HEAD 222\n"
            "branch refs/heads/const-iv/task\n\n"
        )
        completed = mock.Mock(stdout=raw, returncode=0)

        with mock.patch.object(commit_publish, "run_command", return_value=completed):
            worktrees = commit_publish.list_worktrees(Path("/tmp/root"))

        self.assertEqual(len(worktrees), 2)
        self.assertEqual(worktrees[0].path, Path("/tmp/root"))
        self.assertEqual(worktrees[0].branch_name, "main")
        self.assertEqual(worktrees[1].branch_name, "const-iv/task")

    def test_is_linked_worktree_detects_primary_vs_linked_checkout(self):
        with mock.patch.object(commit_publish, "git_dir", side_effect=[Path("/tmp/repo/.git"), Path("/tmp/repo/.git/worktrees/task")]):
            self.assertFalse(commit_publish.is_linked_worktree(Path("/tmp/repo")))
            self.assertTrue(commit_publish.is_linked_worktree(Path("/tmp/repo-task")))

    def test_merge_pull_request_raises_when_github_refuses_merge(self):
        client = mock.Mock()
        client.request.return_value = {"merged": False, "message": "branch protection blocked merge"}
        pr = commit_publish.PullRequestInfo(number=7, url="https://example.invalid/pr/7", title="Title")

        with self.assertRaises(commit_publish.PublishFlowError):
            commit_publish.merge_pull_request(
                client,
                "Const-Iv/Food-consierge",
                pr,
                sha="abc123",
                dry_run=False,
            )

    def test_github_client_request_adds_permission_hint_on_auth_like_errors(self):
        client = commit_publish.GitHubClient("token")
        error = HTTPError(
            url="https://api.github.com/repos/Const-Iv/Food-consierge/pulls",
            code=404,
            msg="Not Found",
            hdrs=None,
            fp=io.BytesIO(b'{"message":"Not Found"}'),
        )

        with mock.patch.object(commit_publish, "urlopen", side_effect=error):
            with self.assertRaises(commit_publish.PublishFlowError) as context:
                client.request("GET", "/repos/Const-Iv/Food-consierge/pulls")

        self.assertIn("token lacks repository permissions", str(context.exception))

    def test_run_publish_flow_runs_qa_before_commit(self):
        args = argparse.Namespace(
            remote="origin",
            base_branch="main",
            paths=[],
            allow_mixed_diff=False,
            change_type=None,
            summary=None,
            github_token=None,
            timeout_seconds=600,
            poll_interval_seconds=10,
            keep_branch=False,
            dry_run=False,
        )
        calls: list[str] = []
        qa_commands = [commit_publish.QaCommand(command="pytest", label="Pytest")]
        qa_results = [commit_publish.QaResult(command="pytest", label="Pytest", ok=True, output="ok")]

        with (
            mock.patch.object(
                commit_publish,
                "prepare_publish",
                return_value=(
                    Path("/tmp/repo"),
                    "const-iv/task",
                    ["scripts/commit_publish.py"],
                    qa_commands,
                    "Ver 0.01 feat: add versioned publish flow",
                    "Const-Iv/Food-consierge",
                    "token",
                ),
            ),
            mock.patch.object(
                commit_publish,
                "run_qa",
                side_effect=lambda *args, **kwargs: calls.append("qa") or qa_results,
            ),
            mock.patch.object(
                commit_publish,
                "stage_scope",
                side_effect=lambda *args, **kwargs: calls.append("stage"),
            ),
            mock.patch.object(
                commit_publish,
                "create_commit",
                side_effect=lambda *args, **kwargs: calls.append("commit"),
            ),
            mock.patch.object(
                commit_publish,
                "publish_committed_branch",
                side_effect=lambda **kwargs: calls.append("publish")
                or (
                    "Ver 0.01 feat: add versioned publish flow",
                    commit_publish.PullRequestInfo(1, "https://example.invalid/pr/1", "x"),
                    "sha",
                ),
            ),
            mock.patch("builtins.print"),
        ):
            result = commit_publish.run_publish_flow(args)

        self.assertEqual(result, 0)
        self.assertEqual(calls, ["qa", "stage", "commit", "publish"])

    def test_sync_local_base_branch_refuses_to_overwrite_local_ahead_main(self):
        run_calls: list[list[str]] = []

        def fake_run_command(command, cwd, **kwargs):
            run_calls.append(list(command))
            if command[:3] == ["git", "merge-base", "--is-ancestor"]:
                return mock.Mock(stdout="", stderr="", returncode=1)
            return mock.Mock(stdout="", stderr="", returncode=0)

        with (
            mock.patch.object(commit_publish, "fetch_remote"),
            mock.patch.object(commit_publish, "list_worktrees", return_value=[]),
            mock.patch.object(commit_publish, "git_lines", return_value=["main"]),
            mock.patch.object(
                commit_publish,
                "git_output",
                side_effect=lambda repo_root, *args: {
                    ("rev-parse", "main"): "localsha",
                    ("rev-parse", "origin/main"): "remotesha",
                }[args],
            ),
            mock.patch.object(commit_publish, "run_command", side_effect=fake_run_command),
        ):
            with self.assertRaises(commit_publish.PublishFlowError):
                commit_publish.sync_local_base_branch(
                    Path("/tmp/repo"),
                    "origin",
                    "main",
                    dry_run=False,
                )

        self.assertIn(["git", "merge-base", "--is-ancestor", "main", "origin/main"], run_calls)
        self.assertNotIn(["git", "update-ref", "refs/heads/main", "remotesha", "localsha"], run_calls)


if __name__ == "__main__":
    unittest.main()
