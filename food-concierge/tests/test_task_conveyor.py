from __future__ import annotations

import argparse
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock


def load_module(module_name: str, path: Path):
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None
    assert spec.loader is not None
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


ROOT = Path(__file__).resolve().parents[2]
commit_publish = load_module("commit_publish", ROOT / "scripts" / "commit_publish.py")
task_conveyor = load_module("task_conveyor", ROOT / "scripts" / "task_conveyor.py")


class TaskConveyorTests(unittest.TestCase):
    def test_slugify_text_transliterates_cyrillic(self):
        self.assertEqual(task_conveyor.slugify_text("Конвейер publish"), "konveyer-publish")

    def test_build_start_target_uses_owner_branch_and_sibling_path(self):
        repo_root = Path("/tmp/Food-consierge")

        with (
            mock.patch.object(task_conveyor.commit_publish, "list_worktrees", return_value=[]),
            mock.patch.object(task_conveyor, "branch_exists_locally", return_value=False),
            mock.patch.object(task_conveyor, "branch_exists_on_remote", return_value=False),
            mock.patch.object(task_conveyor.commit_publish, "git_output", return_value="abc123"),
        ):
            target = task_conveyor.build_start_target(
                repo_root,
                remote="origin",
                base_branch="main",
                owner="const-iv",
                task_text="Конвейер publish",
            )

        self.assertEqual(target.branch, "const-iv/konveyer-publish")
        self.assertEqual(target.path, Path("/tmp/Food-consierge-konveyer-publish"))
        self.assertEqual(target.base_ref, "origin/main")
        self.assertEqual(target.base_sha, "abc123")

    def test_build_start_target_adds_numeric_suffix_on_collision(self):
        repo_root = Path("/tmp/Food-consierge")

        with (
            mock.patch.object(task_conveyor.commit_publish, "list_worktrees", return_value=[]),
            mock.patch.object(
                task_conveyor,
                "branch_exists_locally",
                side_effect=[True, False],
            ),
            mock.patch.object(task_conveyor, "branch_exists_on_remote", return_value=False),
            mock.patch.object(task_conveyor.commit_publish, "git_output", return_value="abc123"),
        ):
            target = task_conveyor.build_start_target(
                repo_root,
                remote="origin",
                base_branch="main",
                owner="const-iv",
                task_text="конвейер",
            )

        self.assertEqual(target.branch, "const-iv/konveyer-2")
        self.assertEqual(target.path, Path("/tmp/Food-consierge-konveyer-2"))

    def test_resolve_smoke_note_requires_confirmation_for_runtime_scope(self):
        with self.assertRaises(task_conveyor.TaskConveyorError):
            task_conveyor.resolve_smoke_note(["food-concierge/api/app.py"], smoke_ok=None, smoke_skip=None)

    def test_choose_admin_worktree_prefers_main_branch(self):
        worktrees = [
            commit_publish.WorktreeInfo(path=Path("/tmp/task"), branch_ref="refs/heads/const-iv/task"),
            commit_publish.WorktreeInfo(path=Path("/tmp/root"), branch_ref="refs/heads/main"),
            commit_publish.WorktreeInfo(path=Path("/tmp/other"), branch_ref="refs/heads/const-iv/other"),
        ]

        selected = task_conveyor.choose_admin_worktree(
            worktrees,
            current_worktree=Path("/tmp/task"),
            base_branch="main",
        )

        self.assertEqual(selected, Path("/tmp/root"))

    def test_cleanup_finished_task_removes_worktree_before_branch_cleanup(self):
        commands: list[list[str]] = []

        def fake_run_command(command, cwd, **kwargs):
            commands.append(list(command))
            return mock.Mock(stdout="", stderr="", returncode=0)

        with mock.patch.object(task_conveyor.commit_publish, "run_command", side_effect=fake_run_command):
            result = task_conveyor.cleanup_finished_task(
                admin_worktree=Path("/tmp/root"),
                current_worktree=Path("/tmp/task"),
                branch="const-iv/task",
                remote="origin",
                keep_branch=False,
                keep_worktree=False,
            )

        self.assertTrue(result.worktree_removed)
        self.assertTrue(result.remote_branch_removed)
        self.assertTrue(result.local_branch_removed)
        self.assertEqual(commands[0], ["git", "worktree", "remove", "--force", "/tmp/task"])
        self.assertEqual(commands[1], ["git", "push", "origin", "--delete", "const-iv/task"])
        self.assertEqual(commands[2], ["git", "branch", "-D", "const-iv/task"])

    def test_cleanup_finished_task_keeps_branch_when_worktree_is_retained(self):
        commands: list[list[str]] = []

        def fake_run_command(command, cwd, **kwargs):
            commands.append(list(command))
            return mock.Mock(stdout="", stderr="", returncode=0)

        with mock.patch.object(task_conveyor.commit_publish, "run_command", side_effect=fake_run_command):
            result = task_conveyor.cleanup_finished_task(
                admin_worktree=Path("/tmp/root"),
                current_worktree=Path("/tmp/task"),
                branch="const-iv/task",
                remote="origin",
                keep_branch=False,
                keep_worktree=True,
            )

        self.assertFalse(result.worktree_removed)
        self.assertFalse(result.remote_branch_removed)
        self.assertFalse(result.local_branch_removed)
        self.assertEqual(result.branch_kept_reason, "kept because worktree was retained")
        self.assertEqual(commands, [])

    def test_run_finish_orders_publish_and_cleanup(self):
        repo_root = Path("/tmp/task")
        qa_commands = [commit_publish.QaCommand(command="pytest", label="Pytest")]
        qa_results = [commit_publish.QaResult(command="pytest", label="Pytest", ok=True, output="ok")]
        calls: list[str] = []
        args = argparse.Namespace(
            paths=[],
            remote="origin",
            base_branch="main",
            change_type=None,
            summary=None,
            github_token=None,
            timeout_seconds=600,
            poll_interval_seconds=10,
            allow_mixed_diff=False,
            keep_branch=False,
            keep_worktree=False,
            smoke_ok="home screen ok",
            smoke_skip=None,
            dry_run=False,
        )

        with (
            mock.patch.object(task_conveyor.commit_publish, "repo_root_from_cwd", return_value=repo_root),
            mock.patch.object(task_conveyor.commit_publish, "is_linked_worktree", return_value=True),
            mock.patch.object(
                task_conveyor.commit_publish,
                "prepare_publish",
                return_value=(
                    repo_root,
                    "const-iv/task",
                    ["food-concierge/webapp/src/App.tsx"],
                    qa_commands,
                    "Ver 0.01 feat: add conveyor",
                    "Const-Iv/Food-consierge",
                    "token",
                ),
            ),
            mock.patch.object(
                task_conveyor.commit_publish,
                "list_worktrees",
                return_value=[
                    commit_publish.WorktreeInfo(path=repo_root, branch_ref="refs/heads/const-iv/task"),
                    commit_publish.WorktreeInfo(path=Path("/tmp/root"), branch_ref="refs/heads/main"),
                ],
            ),
            mock.patch.object(
                task_conveyor.commit_publish,
                "run_qa",
                side_effect=lambda *args, **kwargs: calls.append("qa") or qa_results,
            ),
            mock.patch.object(
                task_conveyor.commit_publish,
                "stage_scope",
                side_effect=lambda *args, **kwargs: calls.append("stage"),
            ),
            mock.patch.object(
                task_conveyor.commit_publish,
                "create_commit",
                side_effect=lambda *args, **kwargs: calls.append("commit"),
            ),
            mock.patch.object(
                task_conveyor.commit_publish,
                "publish_committed_branch",
                side_effect=lambda **kwargs: calls.append("publish")
                or ("Ver 0.02 feat: add conveyor", commit_publish.PullRequestInfo(2, "https://example.invalid/pr/2", "x"), "sha"),
            ),
            mock.patch.object(
                task_conveyor,
                "cleanup_finished_task",
                side_effect=lambda **kwargs: calls.append("cleanup")
                or task_conveyor.CleanupResult(
                    worktree_removed=True,
                    local_branch_removed=True,
                    remote_branch_removed=True,
                    branch_kept_reason=None,
                ),
            ),
            mock.patch("builtins.print"),
        ):
            result = task_conveyor.run_finish(args)

        self.assertEqual(result, 0)
        self.assertEqual(calls, ["qa", "stage", "commit", "publish", "cleanup"])

    def test_run_finish_preserves_worktree_on_publish_failure(self):
        repo_root = Path("/tmp/task")
        qa_commands = [commit_publish.QaCommand(command="pytest", label="Pytest")]
        qa_results = [commit_publish.QaResult(command="pytest", label="Pytest", ok=True, output="ok")]
        args = argparse.Namespace(
            paths=[],
            remote="origin",
            base_branch="main",
            change_type=None,
            summary=None,
            github_token=None,
            timeout_seconds=600,
            poll_interval_seconds=10,
            allow_mixed_diff=False,
            keep_branch=False,
            keep_worktree=False,
            smoke_ok="service smoke ok",
            smoke_skip=None,
            dry_run=False,
        )

        with (
            mock.patch.object(task_conveyor.commit_publish, "repo_root_from_cwd", return_value=repo_root),
            mock.patch.object(task_conveyor.commit_publish, "is_linked_worktree", return_value=True),
            mock.patch.object(
                task_conveyor.commit_publish,
                "prepare_publish",
                return_value=(
                    repo_root,
                    "const-iv/task",
                    ["food-concierge/api/app.py"],
                    qa_commands,
                    "Ver 0.01 feat: add conveyor",
                    "Const-Iv/Food-consierge",
                    "token",
                ),
            ),
            mock.patch.object(
                task_conveyor.commit_publish,
                "list_worktrees",
                return_value=[
                    commit_publish.WorktreeInfo(path=repo_root, branch_ref="refs/heads/const-iv/task"),
                    commit_publish.WorktreeInfo(path=Path("/tmp/root"), branch_ref="refs/heads/main"),
                ],
            ),
            mock.patch.object(task_conveyor.commit_publish, "run_qa", return_value=qa_results),
            mock.patch.object(task_conveyor.commit_publish, "stage_scope"),
            mock.patch.object(task_conveyor.commit_publish, "create_commit"),
            mock.patch.object(
                task_conveyor.commit_publish,
                "publish_committed_branch",
                side_effect=commit_publish.PublishFlowError("branch checks failed"),
            ),
            mock.patch.object(task_conveyor, "cleanup_finished_task") as cleanup,
            mock.patch("builtins.print"),
        ):
            with self.assertRaises(commit_publish.PublishFlowError):
                task_conveyor.run_finish(args)

        cleanup.assert_not_called()

    def test_run_finish_rejects_main_working_tree_before_publish(self):
        args = argparse.Namespace(
            paths=[],
            remote="origin",
            base_branch="main",
            change_type=None,
            summary=None,
            github_token=None,
            timeout_seconds=600,
            poll_interval_seconds=10,
            allow_mixed_diff=False,
            keep_branch=False,
            keep_worktree=False,
            smoke_ok=None,
            smoke_skip=None,
            dry_run=False,
        )

        with (
            mock.patch.object(task_conveyor.commit_publish, "repo_root_from_cwd", return_value=Path("/tmp/root")),
            mock.patch.object(task_conveyor.commit_publish, "is_linked_worktree", return_value=False),
            mock.patch.object(task_conveyor.commit_publish, "prepare_publish") as prepare_publish,
        ):
            with self.assertRaises(task_conveyor.TaskConveyorError):
                task_conveyor.run_finish(args)

        prepare_publish.assert_not_called()


if __name__ == "__main__":
    unittest.main()
