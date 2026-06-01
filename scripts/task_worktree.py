#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import secrets
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import commit_publish
import python_runtime

python_runtime.require_supported_python()


CYRILLIC_TO_LATIN = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "e",
    "ж": "zh",
    "з": "z",
    "и": "i",
    "й": "y",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "h",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "sch",
    "ъ": "",
    "ы": "y",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
}

DEFAULT_REMOTE = "origin"
DEFAULT_BASE_BRANCH = "main"
DEFAULT_WORKTREE_ROOT = Path.home() / ".codex" / "worktrees" / "food-consierge"
TASK_STATE_DIR_SEGMENTS = ("codex-task-pipeline", "tasks")


class TaskWorktreeError(RuntimeError):
    pass


def to_iso_datetime(now: datetime | None = None) -> str:
    current = now or datetime.now()
    return current.strftime("%Y-%m-%d %H:%M:%S")


def create_task_id(now: datetime | None = None, random_suffix: str | None = None) -> str:
    current = now or datetime.now()
    suffix = random_suffix or secrets.token_hex(2)
    return f"{current.strftime('%Y%m%d-%H%M%S')}-{suffix}"


def transliterate_cyrillic(value: str) -> str:
    return "".join(CYRILLIC_TO_LATIN.get(char, char) for char in value.lower())


def slugify_fragment(value: str, *, max_length: int = 48, fallback: str = "task") -> str:
    normalized = transliterate_cyrillic(value)
    normalized = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
    normalized = re.sub(r"-{2,}", "-", normalized)
    normalized = normalized[:max_length].rstrip("-")
    return normalized or fallback


def sanitize_owner(value: str) -> str:
    owner = slugify_fragment(value, max_length=24, fallback="")
    if not owner:
        raise TaskWorktreeError("Task owner is empty after normalization.")
    return owner


def resolve_git_common_dir(repo_root: Path) -> Path:
    raw = commit_publish.git_output(repo_root, "rev-parse", "--git-common-dir")
    common_dir = Path(raw)
    if common_dir.is_absolute():
        return common_dir
    return (repo_root / common_dir).resolve()


def resolve_task_state_dir(common_dir: Path) -> Path:
    directory = common_dir.joinpath(*TASK_STATE_DIR_SEGMENTS)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def encode_branch_name(branch: str) -> str:
    return quote(branch, safe="")


def resolve_task_state_path(common_dir: Path, branch: str) -> Path:
    return resolve_task_state_dir(common_dir) / f"{encode_branch_name(branch)}.json"


def save_task_state(common_dir: Path, state: dict[str, Any]) -> Path:
    state_path = resolve_task_state_path(common_dir, state["branch"])
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return state_path


def load_task_state(common_dir: Path, branch: str) -> tuple[Path, dict[str, Any]]:
    state_path = resolve_task_state_path(common_dir, branch)
    if not state_path.exists():
        raise TaskWorktreeError(
            f"Task state for branch '{branch}' was not found. Start the task via `npm run task:start` first."
        )
    return state_path, json.loads(state_path.read_text(encoding="utf-8"))


def load_all_task_states(common_dir: Path) -> list[dict[str, Any]]:
    state_dir = resolve_task_state_dir(common_dir)
    states: list[dict[str, Any]] = []
    for path in sorted(state_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {
                "taskId": None,
                "title": path.stem,
                "branch": None,
                "status": "invalid",
                "publishStatus": "invalid",
                "cleanupStatus": "invalid",
                "worktreePath": None,
                "statePath": str(path),
                "lastError": f"Invalid JSON in {path.name}",
            }
        payload["statePath"] = str(path)
        states.append(payload)
    return states


def parse_publish_output(stdout: str) -> tuple[str | None, str | None]:
    subject_match = re.search(r"^Published (?P<subject>.+)$", stdout, flags=re.MULTILINE)
    pr_match = re.search(r"^PR:\s+(?P<url>\S+)$", stdout, flags=re.MULTILINE)
    subject = subject_match.group("subject").strip() if subject_match else None
    pr_url = pr_match.group("url").strip() if pr_match else None
    return subject, pr_url


def resolve_owner(repo_root: Path, explicit_owner: str | None) -> tuple[str, str]:
    if explicit_owner:
        return sanitize_owner(explicit_owner), "arg"

    config_candidates = (
        (["git", "config", "--local", "--get", "codex.taskOwner"], "git-config-local"),
        (["git", "config", "--global", "--get", "codex.taskOwner"], "git-config-global"),
        (["git", "config", "--local", "--get", "user.email"], "git-user-email-local"),
        (["git", "config", "--global", "--get", "user.email"], "git-user-email-global"),
        (["git", "config", "--local", "--get", "user.name"], "git-user-name-local"),
        (["git", "config", "--global", "--get", "user.name"], "git-user-name-global"),
    )

    for command, source in config_candidates:
        completed = subprocess.run(
            command,
            cwd=str(repo_root),
            text=True,
            capture_output=True,
            check=False,
            env=python_runtime.subprocess_env(),
        )
        raw = completed.stdout.strip()
        if completed.returncode != 0 or not raw:
            continue
        candidate = raw.split("@", 1)[0] if "email" in source else raw
        return sanitize_owner(candidate), source

    raise TaskWorktreeError(
        "Task owner is not configured. Set `git config --local codex.taskOwner <owner>` or pass `--owner`."
    )


def build_codex_new_thread_url(worktree_path: Path, seed_message: str | None = None) -> str:
    params = f"path={quote(str(worktree_path), safe='')}"
    if seed_message:
        params += f"&prompt={quote(seed_message, safe='')}"
    return f"codex://new?{params}"


def format_command(command: list[str]) -> str:
    return " ".join(shlex.quote(part) for part in command)


def open_codex_app(worktree_path: Path, seed_message: str | None = None) -> dict[str, Any]:
    deep_link = build_codex_new_thread_url(worktree_path, seed_message)
    attempts = [
        ["codex", "app", str(worktree_path)],
        ["open", deep_link],
    ]
    diagnostics: list[str] = []
    successful_attempts = 0

    for command in attempts:
        try:
            completed = subprocess.run(
                command,
                text=True,
                capture_output=True,
                check=False,
                env=python_runtime.subprocess_env(),
            )
        except OSError as exc:
            diagnostics.append(f"{format_command(command)}: {exc}")
            continue

        if completed.returncode == 0:
            successful_attempts += 1
            diagnostics.append(f"{format_command(command)}: ok")
            continue

        reason = completed.stderr.strip() or completed.stdout.strip() or f"exit {completed.returncode}"
        diagnostics.append(f"{format_command(command)}: {reason}")

    status = "unverified" if successful_attempts else "failed"
    warning = None if successful_attempts else f"Cannot open Codex app automatically: {'; '.join(diagnostics)}"
    return {
        "opened": False,
        "attempted": True,
        "status": status,
        "warning": warning,
        "command": " && ".join(format_command(command) for command in attempts),
        "deepLink": deep_link,
        "diagnostics": diagnostics,
    }


def current_branch(repo_root: Path) -> str:
    return commit_publish.git_output(repo_root, "branch", "--show-current")


def list_dirty_entries(repo_root: Path) -> list[str]:
    raw = commit_publish.run_command(["git", "status", "--porcelain"], repo_root).stdout.strip()
    if not raw:
        return []
    return [line for line in raw.splitlines() if line.strip()]


def build_branch_name(owner: str, task_id: str, title: str) -> str:
    return f"{owner}/{task_id}-{slugify_fragment(title)}"


def build_worktree_path(task_id: str, title: str, worktree_root: str | None) -> Path:
    root = Path(worktree_root).expanduser() if worktree_root else DEFAULT_WORKTREE_ROOT
    return root / f"{task_id}-{slugify_fragment(title, max_length=32)}"


def update_task_state(common_dir: Path, state_path: Path, state: dict[str, Any]) -> None:
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve_control_root(repo_root: Path, state: dict[str, Any]) -> Path:
    stored_root = state.get("originRepoRoot")
    if stored_root:
        candidate = Path(stored_root)
        if candidate.exists():
            return candidate

    for worktree in commit_publish.list_worktrees(repo_root):
        if worktree.path != repo_root:
            return worktree.path

    raise TaskWorktreeError("Cannot find a control checkout to remove the current worktree.")


def branch_head_is_published(repo_root: Path, remote: str, base_branch: str) -> bool:
    commit_publish.fetch_remote(repo_root, remote, base_branch)
    head_sha = commit_publish.git_output(repo_root, "rev-parse", "HEAD")
    published = commit_publish.run_command(
        ["git", "merge-base", "--is-ancestor", head_sha, f"{remote}/{base_branch}"],
        repo_root,
        check=False,
    )
    return published.returncode == 0


def perform_cleanup(control_root: Path, state: dict[str, Any], *, keep_branch: bool, keep_worktree: bool) -> dict[str, Any]:
    result = {
        "worktreeRemoved": False,
        "worktreeForce": False,
        "branchRemoved": False,
        "branchForce": False,
    }

    if keep_worktree:
        return result

    remove_attempt = commit_publish.run_command(
        ["git", "worktree", "remove", state["worktreePath"]],
        control_root,
        check=False,
    )
    if remove_attempt.returncode != 0:
        commit_publish.run_command(
            ["git", "worktree", "remove", "--force", state["worktreePath"]],
            control_root,
        )
        result["worktreeForce"] = True
    result["worktreeRemoved"] = True

    if keep_branch:
        return result

    delete_attempt = commit_publish.run_command(
        ["git", "branch", "-d", state["branch"]],
        control_root,
        check=False,
    )
    if delete_attempt.returncode != 0:
        commit_publish.run_command(["git", "branch", "-D", state["branch"]], control_root)
        result["branchForce"] = True
    result["branchRemoved"] = True
    return result


def finalize_task_cleanup(
    repo_root: Path,
    common_dir: Path,
    state_path: Path,
    state: dict[str, Any],
    *,
    keep_worktree: bool,
    keep_branch: bool,
) -> int:
    try:
        control_root = resolve_control_root(repo_root, state)
        os.chdir(control_root)
        cleanup_result = perform_cleanup(
            control_root,
            state,
            keep_branch=keep_branch,
            keep_worktree=keep_worktree,
        )
    except Exception as exc:
        state["status"] = "finished"
        state["cleanupStatus"] = "failed"
        state["finishedAt"] = to_iso_datetime()
        state["lastError"] = f"Publish succeeded, but cleanup failed: {exc}"
        update_task_state(common_dir, state_path, state)
        print(state["lastError"], file=sys.stderr)
        return 1

    if keep_worktree:
        cleanup_status = "worktree_kept"
    elif keep_branch:
        cleanup_status = "branch_kept"
    else:
        cleanup_status = "done"

    state["status"] = "finished"
    state["cleanupStatus"] = cleanup_status
    state["finishedAt"] = to_iso_datetime()
    state["lastError"] = None
    update_task_state(common_dir, state_path, state)

    print(
        json.dumps(
            {
                "status": "ok",
                "taskId": state.get("taskId"),
                "branch": state.get("branch"),
                "pullRequestUrl": state.get("pullRequestUrl"),
                "publishedSubject": state.get("publishedSubject"),
                "publishStatus": state["publishStatus"],
                "cleanupStatus": cleanup_status,
                "cleanup": cleanup_result,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def start_task(args: argparse.Namespace) -> int:
    repo_root = commit_publish.repo_root_from_cwd()
    if commit_publish.is_linked_worktree(repo_root):
        raise TaskWorktreeError("Run `task:start` from the primary control checkout, not from an existing task worktree.")
    if current_branch(repo_root) != args.base_branch:
        raise TaskWorktreeError(f"Run `task:start` from `{args.base_branch}` in the control checkout.")

    commit_publish.ensure_no_ongoing_git_operation(repo_root)
    dirty_entries = list_dirty_entries(repo_root)
    if dirty_entries and not args.allow_dirty:
        details = "\n".join(f"- {entry}" for entry in dirty_entries)
        raise TaskWorktreeError(
            "Control checkout has uncommitted changes. Re-run with `--allow-dirty` if this is intentional.\n"
            f"{details}"
        )

    commit_publish.fetch_remote(repo_root, args.remote, args.base_branch)

    owner, owner_source = resolve_owner(repo_root, args.owner)
    task_id = create_task_id()
    branch = build_branch_name(owner, task_id, args.title)
    worktree_path = build_worktree_path(task_id, args.title, args.worktree_root)
    common_dir = resolve_git_common_dir(repo_root)

    if worktree_path.exists():
        raise TaskWorktreeError(f"Target worktree path already exists: {worktree_path}")

    branch_exists = commit_publish.run_command(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        repo_root,
        check=False,
    )
    if branch_exists.returncode == 0:
        raise TaskWorktreeError(f"Local branch already exists: {branch}")

    worktree_path.parent.mkdir(parents=True, exist_ok=True)
    commit_publish.run_command(
        ["git", "worktree", "add", "-b", branch, str(worktree_path), f"{args.remote}/{args.base_branch}"],
        repo_root,
    )

    started_sha = commit_publish.git_output(worktree_path, "rev-parse", "HEAD")
    created_at = to_iso_datetime()
    seed_message = args.seed_message or args.title
    state = {
        "taskId": task_id,
        "title": args.title,
        "seedMessage": seed_message,
        "branch": branch,
        "owner": owner,
        "ownerSource": owner_source,
        "baseBranch": args.base_branch,
        "remote": args.remote,
        "worktreePath": str(worktree_path),
        "originRepoRoot": str(repo_root),
        "commonDir": str(common_dir),
        "createdAt": created_at,
        "startedSha": started_sha,
        "status": "active",
        "publishStatus": "pending",
        "cleanupStatus": "pending",
        "finishedAt": None,
        "publishedAt": None,
        "lastError": None,
        "resumeCommand": "npm run task:finish",
        "pullRequestUrl": None,
        "publishedSubject": None,
        "openStatus": "pending" if args.open else "skipped",
        "openedChat": False,
        "openAttempted": False,
        "openCommand": None,
        "openDiagnostics": [],
    }
    state_path = save_task_state(common_dir, state)

    open_info = None
    if args.open:
        open_info = open_codex_app(worktree_path, seed_message)
        state["openStatus"] = open_info["status"]
        state["openedChat"] = open_info["opened"]
        state["openAttempted"] = open_info["attempted"]
        state["openCommand"] = open_info["command"]
        state["openDiagnostics"] = open_info["diagnostics"]
        update_task_state(common_dir, state_path, state)

    payload = {
        "status": "ok",
        "taskId": task_id,
        "title": args.title,
        "branch": branch,
        "worktreePath": str(worktree_path),
        "statePath": str(state_path),
        "owner": owner,
        "ownerSource": owner_source,
        "openInfo": open_info,
        "nextStep": f"Open a new chat in {worktree_path} and continue the task there.",
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if open_info and open_info["warning"]:
        print(f"[task:start] {open_info['warning']}", file=sys.stderr)
    return 0


def list_tasks(args: argparse.Namespace) -> int:
    repo_root = commit_publish.repo_root_from_cwd()
    common_dir = resolve_git_common_dir(repo_root)
    states = load_all_task_states(common_dir)
    current_worktrees = {str(item.path): item.branch_name for item in commit_publish.list_worktrees(repo_root)}

    tasks: list[dict[str, Any]] = []
    for state in states:
        status = state.get("status") or "unknown"
        if not args.all and status == "finished":
            continue

        worktree_path = state.get("worktreePath")
        branch = state.get("branch")
        tasks.append(
            {
                "taskId": state.get("taskId"),
                "title": state.get("title"),
                "branch": branch,
                "status": status,
                "publishStatus": state.get("publishStatus"),
                "cleanupStatus": state.get("cleanupStatus"),
                "createdAt": state.get("createdAt"),
                "finishedAt": state.get("finishedAt"),
                "worktreePath": worktree_path,
                "worktreeExists": bool(worktree_path and Path(worktree_path).exists()),
                "worktreeAttached": bool(worktree_path and worktree_path in current_worktrees),
                "currentWorktreeBranch": current_worktrees.get(worktree_path) if worktree_path else None,
                "pullRequestUrl": state.get("pullRequestUrl"),
                "lastError": state.get("lastError"),
                "resumeCommand": state.get("resumeCommand"),
                "reopenCommand": f"open {build_codex_new_thread_url(Path(worktree_path))}" if worktree_path else None,
                "statePath": state.get("statePath"),
            }
        )

    tasks.sort(key=lambda item: item.get("createdAt") or "", reverse=True)
    print(json.dumps({"tasks": tasks}, ensure_ascii=False, indent=2))
    return 0


def finish_task(args: argparse.Namespace) -> int:
    repo_root = commit_publish.repo_root_from_cwd()
    common_dir = resolve_git_common_dir(repo_root)
    branch = commit_publish.ensure_branch_allowed(repo_root)
    state_path, state = load_task_state(common_dir, branch)

    if state.get("status") == "finished":
        print(
            json.dumps(
                {
                    "status": "already_finished",
                    "taskId": state.get("taskId"),
                    "branch": branch,
                    "cleanupStatus": state.get("cleanupStatus"),
                    "pullRequestUrl": state.get("pullRequestUrl"),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    commit_args = list(args.commit_args)
    if commit_args and commit_args[0] == "--":
        commit_args = commit_args[1:]
    if args.keep_branch and "--keep-branch" not in commit_args:
        commit_args.insert(0, "--keep-branch")

    keep_worktree = args.keep_worktree
    keep_branch = args.keep_branch or keep_worktree

    remote = state.get("remote") or DEFAULT_REMOTE
    base_branch = state.get("baseBranch") or DEFAULT_BASE_BRANCH
    dirty_entries = list_dirty_entries(repo_root)
    if branch_head_is_published(repo_root, remote, base_branch) and not dirty_entries:
        state["publishStatus"] = "published"
        state["publishedAt"] = state.get("publishedAt") or to_iso_datetime()
        state["publishedSubject"] = state.get("publishedSubject") or commit_publish.git_output(
            repo_root, "log", "-1", "--format=%s"
        )
        return finalize_task_cleanup(
            repo_root,
            common_dir,
            state_path,
            state,
            keep_worktree=keep_worktree,
            keep_branch=keep_branch,
        )

    state["status"] = "publishing"
    state["publishStatus"] = "running"
    state["lastError"] = None
    update_task_state(common_dir, state_path, state)

    publish_command = [sys.executable, str(SCRIPT_DIR / "commit_publish.py"), *commit_args]
    completed = subprocess.run(
        publish_command,
        cwd=str(repo_root),
        text=True,
        capture_output=True,
        check=False,
        env=python_runtime.subprocess_env(),
    )

    if completed.stdout:
        print(completed.stdout, end="")
    if completed.stderr:
        print(completed.stderr, end="", file=sys.stderr)

    if completed.returncode != 0:
        partial_subject, pr_url = parse_publish_output("\n".join(part for part in (completed.stdout, completed.stderr) if part))
        state["status"] = "failed"
        state["publishStatus"] = "pr_open" if pr_url else "failed"
        state["lastError"] = (completed.stderr or completed.stdout or "Unknown publish error").strip()
        state["resumeCommand"] = "npm run task:finish"
        if pr_url:
            state["pullRequestUrl"] = pr_url
        if partial_subject:
            state["publishedSubject"] = partial_subject
        update_task_state(common_dir, state_path, state)
        return completed.returncode

    published_subject, pr_url = parse_publish_output(completed.stdout)
    state["publishStatus"] = "published"
    state["publishedAt"] = to_iso_datetime()
    state["pullRequestUrl"] = pr_url
    state["publishedSubject"] = published_subject
    return finalize_task_cleanup(
        repo_root,
        common_dir,
        state_path,
        state,
        keep_worktree=keep_worktree,
        keep_branch=keep_branch,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage per-task worktrees on top of the repo-local publish flow.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    start_parser = subparsers.add_parser("start", help="Create a dedicated worktree and branch for a task.")
    start_parser.add_argument("--title", required=True, help="Task title.")
    start_parser.add_argument("--seed-message", help="Optional seed message for the new task chat.")
    start_parser.add_argument("--owner", help="Optional owner override for the branch name.")
    start_parser.add_argument("--remote", default=DEFAULT_REMOTE, help="Git remote to use. Default: origin")
    start_parser.add_argument(
        "--base-branch",
        default=DEFAULT_BASE_BRANCH,
        help="Base branch for the new task branch. Default: main",
    )
    start_parser.add_argument("--allow-dirty", action="store_true", help="Allow creating a task from a dirty control checkout.")
    start_parser.add_argument("--worktree-root", help="Override the root directory where task worktrees are created.")
    start_parser.add_argument("--no-open", dest="open", action="store_false", help="Skip `codex app` auto-open.")
    start_parser.set_defaults(func=start_task, open=True)

    list_parser = subparsers.add_parser("list", help="List tracked task worktrees.")
    list_parser.add_argument("--all", action="store_true", help="Include finished tasks.")
    list_parser.set_defaults(func=list_tasks)

    finish_parser = subparsers.add_parser("finish", help="Publish the current task branch via task:commit and clean it up.")
    finish_parser.add_argument("--keep-worktree", action="store_true", help="Keep the local worktree after publish.")
    finish_parser.add_argument("--keep-branch", action="store_true", help="Keep the local branch after publish.")
    finish_parser.add_argument("commit_args", nargs=argparse.REMAINDER, help="Arguments passed through to commit_publish.py.")
    finish_parser.set_defaults(func=finish_task)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (TaskWorktreeError, commit_publish.PublishFlowError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
