from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


def load_task_worktree_module():
    root = Path(__file__).resolve().parents[2]
    module_path = root / "scripts" / "task_worktree.py"
    spec = importlib.util.spec_from_file_location("task_worktree", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


task_worktree = load_task_worktree_module()


class TaskWorktreeTests(unittest.TestCase):
    def test_slugify_fragment_transliterates_cyrillic(self):
        self.assertEqual(task_worktree.slugify_fragment("Починить выгрузку меню"), "pochinit-vygruzku-menyu")

    def test_resolve_owner_prefers_explicit_value(self):
        owner, source = task_worktree.resolve_owner(Path("/tmp/repo"), "Const Iv")

        self.assertEqual(owner, "const-iv")
        self.assertEqual(source, "arg")

    def test_load_all_task_states_marks_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            common_dir = Path(tmp)
            state_dir = common_dir / "codex-task-pipeline" / "tasks"
            state_dir.mkdir(parents=True)
            (state_dir / "broken.json").write_text("{not-json", encoding="utf-8")

            states = task_worktree.load_all_task_states(common_dir)

        self.assertEqual(len(states), 1)
        self.assertEqual(states[0]["status"], "invalid")
        self.assertIn("Invalid JSON", states[0]["lastError"])

    def test_open_codex_app_handles_missing_binary(self):
        with mock.patch("subprocess.run", side_effect=OSError("missing codex")):
            result = task_worktree.open_codex_app(Path("/tmp/worktree"))

        self.assertFalse(result["opened"])
        self.assertEqual(result["status"], "failed")
        self.assertIn("missing codex", result["warning"])
        self.assertIn("codex://new?path=", result["deepLink"])

    def test_open_codex_app_uses_new_thread_deep_link_for_exact_worktree(self):
        calls: list[list[str]] = []

        def fake_run(command, **kwargs):
            calls.append(list(command))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch("subprocess.run", side_effect=fake_run):
            result = task_worktree.open_codex_app(Path("/tmp/work tree"), "Seed message")

        self.assertFalse(result["opened"])
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(calls[0], ["codex", "app", "/tmp/work tree"])
        self.assertEqual(calls[1][0], "open")
        self.assertTrue(calls[1][1].startswith("codex://new?path=%2Ftmp%2Fwork%20tree"))
        self.assertIn("prompt=Seed%20message", calls[1][1])
        self.assertIn("codex://new?path=", result["command"])

    def test_start_task_creates_branch_state_and_opens_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp) / "repo"
            repo_root.mkdir()
            common_dir = Path(tmp) / "common"
            common_dir.mkdir()
            worktree_root = Path(tmp) / "worktrees"

            args = argparse.Namespace(
                title="Исправить пропажу worktree",
                seed_message="Полный seed",
                owner=None,
                remote="origin",
                base_branch="main",
                allow_dirty=False,
                worktree_root=str(worktree_root),
                open=True,
            )

            def fake_git_output(cwd, *git_args):
                key = (Path(cwd), git_args)
                mapping = {
                    (repo_root, ("branch", "--show-current")): "main",
                    (repo_root, ("rev-parse", "--git-common-dir")): str(common_dir),
                    (worktree_root / "20260403-120000-abcd-ispravit-propazhu-worktree", ("rev-parse", "HEAD")): "abc123",
                }
                return mapping[key]

            def fake_run_command(command, cwd, **kwargs):
                if command[:4] == ["git", "show-ref", "--verify", "--quiet"]:
                    return mock.Mock(returncode=1, stdout="", stderr="")
                if command[:4] == ["git", "worktree", "add", "-b"]:
                    target = Path(command[5])
                    target.mkdir(parents=True, exist_ok=True)
                    return mock.Mock(returncode=0, stdout="", stderr="")
                return mock.Mock(returncode=0, stdout="", stderr="")

            with (
                mock.patch.object(task_worktree.commit_publish, "repo_root_from_cwd", return_value=repo_root),
                mock.patch.object(task_worktree.commit_publish, "is_linked_worktree", return_value=False),
                mock.patch.object(task_worktree.commit_publish, "ensure_no_ongoing_git_operation"),
                mock.patch.object(task_worktree.commit_publish, "fetch_remote"),
                mock.patch.object(task_worktree, "list_dirty_entries", return_value=[]),
                mock.patch.object(task_worktree, "resolve_owner", return_value=("const-iv", "git-config-local")),
                mock.patch.object(task_worktree, "create_task_id", return_value="20260403-120000-abcd"),
                mock.patch.object(task_worktree.commit_publish, "git_output", side_effect=fake_git_output),
                mock.patch.object(task_worktree.commit_publish, "run_command", side_effect=fake_run_command),
                mock.patch.object(
                    task_worktree,
                    "open_codex_app",
                    return_value={
                        "opened": False,
                        "attempted": True,
                        "status": "unverified",
                        "warning": None,
                        "command": "codex app /tmp/worktree && open codex://new?path=/tmp/worktree",
                        "deepLink": "codex://new?path=/tmp/worktree",
                        "diagnostics": ["codex app /tmp/worktree: ok", "open codex://new?path=/tmp/worktree: ok"],
                    },
                ),
                contextlib.redirect_stdout(io.StringIO()) as stdout,
            ):
                result = task_worktree.start_task(args)

            self.assertEqual(result, 0)
            payload = json.loads(stdout.getvalue())
            self.assertEqual(payload["branch"], "const-iv/20260403-120000-abcd-ispravit-propazhu-worktree")

            state_path = common_dir / "codex-task-pipeline" / "tasks" / "const-iv%2F20260403-120000-abcd-ispravit-propazhu-worktree.json"
            self.assertTrue(state_path.exists())
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "active")
            self.assertEqual(saved["openStatus"], "unverified")
            self.assertFalse(saved["openedChat"])
            self.assertTrue(saved["openAttempted"])
            self.assertIn("codex://new?path=", saved["openCommand"])
            self.assertEqual(saved["seedMessage"], "Полный seed")

    def test_finish_task_persists_failed_publish_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp) / "task"
            repo_root.mkdir()
            common_dir = Path(tmp) / "common"
            state_dir = common_dir / "codex-task-pipeline" / "tasks"
            state_dir.mkdir(parents=True)
            branch = "const-iv/20260403-120000-abcd-task"
            state_path = state_dir / "const-iv%2F20260403-120000-abcd-task.json"
            state_path.write_text(
                json.dumps(
                    {
                        "taskId": "20260403-120000-abcd",
                        "title": "Task",
                        "branch": branch,
                        "worktreePath": str(repo_root),
                        "originRepoRoot": str(Path(tmp) / "root"),
                        "status": "active",
                        "publishStatus": "pending",
                        "cleanupStatus": "pending",
                    }
                ),
                encoding="utf-8",
            )

            args = argparse.Namespace(keep_worktree=False, keep_branch=False, commit_args=[])

            with (
                mock.patch.object(task_worktree.commit_publish, "repo_root_from_cwd", return_value=repo_root),
                mock.patch.object(task_worktree.commit_publish, "ensure_branch_allowed", return_value=branch),
                mock.patch.object(task_worktree.commit_publish, "git_output", return_value=str(common_dir)),
                mock.patch.object(task_worktree, "branch_head_is_published", return_value=False),
                mock.patch.object(task_worktree, "list_dirty_entries", return_value=[]),
                mock.patch(
                    "subprocess.run",
                    return_value=mock.Mock(returncode=1, stdout="publish stdout", stderr="publish failed"),
                ),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                result = task_worktree.finish_task(args)

            self.assertEqual(result, 1)
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "failed")
            self.assertEqual(saved["publishStatus"], "failed")
            self.assertEqual(saved["lastError"], "publish failed")

    def test_finish_task_persists_open_pr_state_when_publish_fails_after_pr_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp) / "task"
            repo_root.mkdir()
            common_dir = Path(tmp) / "common"
            state_dir = common_dir / "codex-task-pipeline" / "tasks"
            state_dir.mkdir(parents=True)
            branch = "const-iv/20260403-120000-abcd-task"
            state_path = state_dir / "const-iv%2F20260403-120000-abcd-task.json"
            state_path.write_text(
                json.dumps(
                    {
                        "taskId": "20260403-120000-abcd",
                        "title": "Task",
                        "branch": branch,
                        "worktreePath": str(repo_root),
                        "originRepoRoot": str(Path(tmp) / "root"),
                        "status": "active",
                        "publishStatus": "pending",
                        "cleanupStatus": "pending",
                    }
                ),
                encoding="utf-8",
            )

            args = argparse.Namespace(keep_worktree=False, keep_branch=False, commit_args=[])

            with (
                mock.patch.object(task_worktree.commit_publish, "repo_root_from_cwd", return_value=repo_root),
                mock.patch.object(task_worktree.commit_publish, "ensure_branch_allowed", return_value=branch),
                mock.patch.object(task_worktree.commit_publish, "git_output", return_value=str(common_dir)),
                mock.patch.object(task_worktree, "branch_head_is_published", return_value=False),
                mock.patch.object(task_worktree, "list_dirty_entries", return_value=[]),
                mock.patch(
                    "subprocess.run",
                    return_value=mock.Mock(
                        returncode=1,
                        stdout="PR: https://example.invalid/pr/11\n",
                        stderr="publish failed",
                    ),
                ),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                result = task_worktree.finish_task(args)

            self.assertEqual(result, 1)
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "failed")
            self.assertEqual(saved["publishStatus"], "pr_open")
            self.assertEqual(saved["pullRequestUrl"], "https://example.invalid/pr/11")

    def test_finish_task_cleans_up_after_successful_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp) / "task"
            repo_root.mkdir()
            control_root = Path(tmp) / "root"
            control_root.mkdir()
            common_dir = Path(tmp) / "common"
            state_dir = common_dir / "codex-task-pipeline" / "tasks"
            state_dir.mkdir(parents=True)
            branch = "const-iv/20260403-120000-abcd-task"
            state_path = state_dir / "const-iv%2F20260403-120000-abcd-task.json"
            state_path.write_text(
                json.dumps(
                    {
                        "taskId": "20260403-120000-abcd",
                        "title": "Task",
                        "branch": branch,
                        "worktreePath": str(repo_root),
                        "originRepoRoot": str(control_root),
                        "status": "active",
                        "publishStatus": "pending",
                        "cleanupStatus": "pending",
                    }
                ),
                encoding="utf-8",
            )

            args = argparse.Namespace(keep_worktree=False, keep_branch=False, commit_args=[])
            run_calls: list[list[str]] = []

            def fake_run_command(command, cwd, **kwargs):
                run_calls.append(list(command))
                return mock.Mock(returncode=0, stdout="", stderr="")

            with (
                mock.patch.object(task_worktree.commit_publish, "repo_root_from_cwd", return_value=repo_root),
                mock.patch.object(task_worktree.commit_publish, "ensure_branch_allowed", return_value=branch),
                mock.patch.object(task_worktree.commit_publish, "git_output", return_value=str(common_dir)),
                mock.patch.object(task_worktree.commit_publish, "run_command", side_effect=fake_run_command),
                mock.patch.object(task_worktree, "branch_head_is_published", return_value=False),
                mock.patch(
                    "subprocess.run",
                    return_value=mock.Mock(
                        returncode=0,
                        stdout="Published Ver 0.10 feat: add task conveyor\nPR: https://example.invalid/pr/10\n",
                        stderr="",
                    ),
                ),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                result = task_worktree.finish_task(args)

            self.assertEqual(result, 0)
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "finished")
            self.assertEqual(saved["cleanupStatus"], "done")
            self.assertEqual(saved["pullRequestUrl"], "https://example.invalid/pr/10")
            self.assertIn(["git", "worktree", "remove", str(repo_root)], run_calls)
            self.assertIn(["git", "branch", "-d", branch], run_calls)

    def test_finish_task_recovers_cleanup_after_branch_is_already_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp) / "task"
            repo_root.mkdir()
            control_root = Path(tmp) / "root"
            control_root.mkdir()
            common_dir = Path(tmp) / "common"
            state_dir = common_dir / "codex-task-pipeline" / "tasks"
            state_dir.mkdir(parents=True)
            branch = "const-iv/20260403-120000-abcd-task"
            state_path = state_dir / "const-iv%2F20260403-120000-abcd-task.json"
            state_path.write_text(
                json.dumps(
                    {
                        "taskId": "20260403-120000-abcd",
                        "title": "Task",
                        "branch": branch,
                        "worktreePath": str(repo_root),
                        "originRepoRoot": str(control_root),
                        "status": "failed",
                        "publishStatus": "pr_open",
                        "cleanupStatus": "pending",
                    }
                ),
                encoding="utf-8",
            )

            args = argparse.Namespace(keep_worktree=False, keep_branch=False, commit_args=[])
            run_calls: list[list[str]] = []

            def fake_git_output(cwd, *git_args):
                mapping = {
                    ("rev-parse", "--git-common-dir"): str(common_dir),
                    ("log", "-1", "--format=%s"): "Ver 0.11 fix: recover cleanup",
                }
                return mapping[git_args]

            def fake_run_command(command, cwd, **kwargs):
                run_calls.append(list(command))
                return mock.Mock(returncode=0, stdout="", stderr="")

            with (
                mock.patch.object(task_worktree.commit_publish, "repo_root_from_cwd", return_value=repo_root),
                mock.patch.object(task_worktree.commit_publish, "ensure_branch_allowed", return_value=branch),
                mock.patch.object(task_worktree.commit_publish, "git_output", side_effect=fake_git_output),
                mock.patch.object(task_worktree.commit_publish, "run_command", side_effect=fake_run_command),
                mock.patch.object(task_worktree, "branch_head_is_published", return_value=True),
                mock.patch.object(task_worktree, "list_dirty_entries", return_value=[]),
                mock.patch("subprocess.run") as subprocess_mock,
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                result = task_worktree.finish_task(args)

            self.assertEqual(result, 0)
            subprocess_mock.assert_not_called()
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "finished")
            self.assertEqual(saved["publishStatus"], "published")
            self.assertEqual(saved["cleanupStatus"], "done")
            self.assertIn(["git", "worktree", "remove", str(repo_root)], run_calls)
            self.assertIn(["git", "branch", "-d", branch], run_calls)

    def test_finish_task_publishes_dirty_work_when_head_is_already_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp) / "task"
            repo_root.mkdir()
            common_dir = Path(tmp) / "common"
            state_dir = common_dir / "codex-task-pipeline" / "tasks"
            state_dir.mkdir(parents=True)
            branch = "const-iv/20260403-120000-abcd-task"
            state_path = state_dir / "const-iv%2F20260403-120000-abcd-task.json"
            state_path.write_text(
                json.dumps(
                    {
                        "taskId": "20260403-120000-abcd",
                        "title": "Task",
                        "branch": branch,
                        "worktreePath": str(repo_root),
                        "originRepoRoot": str(Path(tmp) / "root"),
                        "status": "active",
                        "publishStatus": "pending",
                        "cleanupStatus": "pending",
                    }
                ),
                encoding="utf-8",
            )

            args = argparse.Namespace(keep_worktree=False, keep_branch=False, commit_args=[])

            with (
                mock.patch.object(task_worktree.commit_publish, "repo_root_from_cwd", return_value=repo_root),
                mock.patch.object(task_worktree.commit_publish, "ensure_branch_allowed", return_value=branch),
                mock.patch.object(task_worktree.commit_publish, "git_output", return_value=str(common_dir)),
                mock.patch.object(task_worktree, "branch_head_is_published", return_value=True),
                mock.patch.object(task_worktree, "list_dirty_entries", return_value=[" M scripts/task_worktree.py"]),
                mock.patch(
                    "subprocess.run",
                    return_value=mock.Mock(
                        returncode=0,
                        stdout="Published Ver 0.12 fix: publish dirty work\n",
                        stderr="",
                    ),
                ) as subprocess_mock,
                mock.patch.object(task_worktree, "finalize_task_cleanup", return_value=0) as cleanup_mock,
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                result = task_worktree.finish_task(args)

            self.assertEqual(result, 0)
            subprocess_mock.assert_called_once()
            cleanup_mock.assert_called_once()
            cleanup_state = cleanup_mock.call_args.args[3]
            self.assertEqual(cleanup_state["publishStatus"], "published")

    def test_list_tasks_hides_finished_entries_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp) / "repo"
            repo_root.mkdir()
            common_dir = Path(tmp) / "common"
            state_dir = common_dir / "codex-task-pipeline" / "tasks"
            state_dir.mkdir(parents=True)
            active_state = state_dir / "active.json"
            finished_state = state_dir / "finished.json"
            active_state.write_text(
                json.dumps(
                    {
                        "taskId": "active",
                        "title": "Active",
                        "branch": "const-iv/active",
                        "status": "active",
                        "publishStatus": "pending",
                        "cleanupStatus": "pending",
                        "createdAt": "2026-04-03 12:00:00",
                        "worktreePath": str(Path(tmp) / "active"),
                    }
                ),
                encoding="utf-8",
            )
            finished_state.write_text(
                json.dumps(
                    {
                        "taskId": "finished",
                        "title": "Finished",
                        "branch": "const-iv/finished",
                        "status": "finished",
                        "publishStatus": "published",
                        "cleanupStatus": "done",
                        "createdAt": "2026-04-03 11:00:00",
                        "worktreePath": str(Path(tmp) / "finished"),
                    }
                ),
                encoding="utf-8",
            )

            args = argparse.Namespace(all=False)

            with (
                mock.patch.object(task_worktree.commit_publish, "repo_root_from_cwd", return_value=repo_root),
                mock.patch.object(task_worktree.commit_publish, "git_output", return_value=str(common_dir)),
                mock.patch.object(task_worktree.commit_publish, "list_worktrees", return_value=[]),
                contextlib.redirect_stdout(io.StringIO()) as stdout,
            ):
                result = task_worktree.list_tasks(args)

            self.assertEqual(result, 0)
            payload = json.loads(stdout.getvalue())
            self.assertEqual([item["taskId"] for item in payload["tasks"]], ["active"])


if __name__ == "__main__":
    unittest.main()
