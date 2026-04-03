#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

try:
    import commit_publish  # type: ignore
except ModuleNotFoundError:
    module_path = Path(__file__).with_name("commit_publish.py")
    spec = importlib.util.spec_from_file_location("commit_publish", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load commit_publish helper.")
    commit_publish = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = commit_publish
    spec.loader.exec_module(commit_publish)


CYRILLIC_TO_LATIN = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "yo",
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
    "х": "kh",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ъ": "",
    "ы": "y",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
}
RUNTIME_SMOKE_PREFIXES = (
    "food-concierge/api/",
    "food-concierge/bot/",
    "food-concierge/dashboard/",
    "food-concierge/webapp/",
    "webapp/",
)
RUNTIME_SMOKE_EXACT = {
    "food-concierge/config.py",
    "food-concierge/requirements.txt",
}


class TaskConveyorError(commit_publish.PublishFlowError):
    pass


@dataclass(frozen=True)
class StartTarget:
    owner: str
    slug: str
    branch: str
    path: Path
    base_ref: str
    base_sha: str


@dataclass(frozen=True)
class CleanupResult:
    worktree_removed: bool
    local_branch_removed: bool
    remote_branch_removed: bool
    branch_kept_reason: str | None = None


def transliterate_text(value: str) -> str:
    rendered: list[str] = []
    for char in value.lower():
        rendered.append(CYRILLIC_TO_LATIN.get(char, char))
    return "".join(rendered)


def slugify_text(value: str) -> str:
    transliterated = transliterate_text(value)
    normalized = unicodedata.normalize("NFKD", transliterated)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug or "task"


def detect_owner_slug(repo_root: Path) -> str:
    configured_name = commit_publish.run_command(
        ["git", "config", "user.name"],
        repo_root,
        check=False,
    ).stdout.strip()
    candidate = configured_name or os.getenv("USER", "")
    owner = slugify_text(candidate)
    if not owner:
        raise TaskConveyorError("Cannot infer branch owner. Set git user.name or USER.")
    return owner


def branch_exists_locally(repo_root: Path, branch: str) -> bool:
    completed = commit_publish.run_command(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        repo_root,
        check=False,
    )
    return completed.returncode == 0


def branch_exists_on_remote(repo_root: Path, remote: str, branch: str) -> bool:
    completed = commit_publish.run_command(
        ["git", "ls-remote", "--heads", remote, branch],
        repo_root,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip() or "git ls-remote failed"
        raise TaskConveyorError(message)
    return bool(completed.stdout.strip())


def build_start_target(
    repo_root: Path,
    *,
    remote: str,
    base_branch: str,
    owner: str,
    task_text: str,
) -> StartTarget:
    base_slug = slugify_text(task_text)
    repo_name = repo_root.name
    known_worktree_paths = {item.path for item in commit_publish.list_worktrees(repo_root)}
    base_ref = f"{remote}/{base_branch}"
    base_sha = commit_publish.git_output(repo_root, "rev-parse", base_ref)

    for index in range(1, 1000):
        suffix = "" if index == 1 else f"-{index}"
        slug = f"{base_slug}{suffix}"
        branch = f"{owner}/{slug}"
        path = repo_root.parent / f"{repo_name}-{slug}"
        if path in known_worktree_paths or path.exists():
            continue
        if branch_exists_locally(repo_root, branch):
            continue
        if branch_exists_on_remote(repo_root, remote, branch):
            continue
        return StartTarget(
            owner=owner,
            slug=slug,
            branch=branch,
            path=path,
            base_ref=base_ref,
            base_sha=base_sha,
        )
    raise TaskConveyorError("Unable to find a free branch/worktree name for this task.")


def requires_manual_smoke(paths: Sequence[str]) -> bool:
    for path in paths:
        if path in RUNTIME_SMOKE_EXACT:
            return True
        if any(path.startswith(prefix) for prefix in RUNTIME_SMOKE_PREFIXES):
            return True
    return False


def resolve_smoke_note(paths: Sequence[str], smoke_ok: str | None, smoke_skip: str | None) -> str | None:
    if smoke_ok and smoke_skip:
        raise TaskConveyorError("Pass either --smoke-ok or --smoke-skip, not both.")
    if requires_manual_smoke(paths):
        if smoke_ok:
            return f"manual smoke PASS: {smoke_ok.strip()}"
        if smoke_skip:
            return f"manual smoke SKIP: {smoke_skip.strip()}"
        raise TaskConveyorError(
            "Manual smoke confirmation is required for runtime/UI changes. "
            "Pass --smoke-ok '<note>' or --smoke-skip '<reason>'."
        )
    if smoke_ok:
        return f"manual smoke PASS: {smoke_ok.strip()}"
    if smoke_skip:
        return f"manual smoke SKIP: {smoke_skip.strip()}"
    return None


def choose_admin_worktree(
    worktrees: Sequence[commit_publish.WorktreeInfo],
    *,
    current_worktree: Path,
    base_branch: str,
) -> Path:
    others = [item.path for item in worktrees if item.path.resolve() != current_worktree.resolve()]
    if not others:
        raise TaskConveyorError("Cannot clean up the current worktree because no secondary admin worktree is available.")
    preferred_branch = f"refs/heads/{base_branch}"
    for item in worktrees:
        if item.path.resolve() == current_worktree.resolve():
            continue
        if item.branch_ref == preferred_branch:
            return item.path
    return others[0]


def ensure_finish_runs_from_linked_worktree(repo_root: Path) -> None:
    if not commit_publish.is_linked_worktree(repo_root):
        raise TaskConveyorError(
            "task:finish must run from a dedicated linked task worktree, not from the main repository checkout."
        )


def cleanup_finished_task(
    *,
    admin_worktree: Path,
    current_worktree: Path,
    branch: str,
    remote: str,
    keep_branch: bool,
    keep_worktree: bool,
) -> CleanupResult:
    worktree_removed = False
    local_branch_removed = False
    remote_branch_removed = False
    preserve_branch = keep_branch or keep_worktree

    if not keep_worktree:
        commit_publish.run_command(
            ["git", "worktree", "remove", "--force", str(current_worktree)],
            admin_worktree,
        )
        worktree_removed = True
    if preserve_branch:
        reason = "kept because worktree was retained" if keep_worktree else "kept by explicit flag"
        return CleanupResult(
            worktree_removed=worktree_removed,
            local_branch_removed=False,
            remote_branch_removed=False,
            branch_kept_reason=reason,
        )
    remote_delete = commit_publish.run_command(["git", "push", remote, "--delete", branch], admin_worktree, check=False)
    remote_branch_removed = remote_delete.returncode == 0
    local_delete = commit_publish.run_command(["git", "branch", "-D", branch], admin_worktree, check=False)
    local_branch_removed = local_delete.returncode == 0
    return CleanupResult(
        worktree_removed=worktree_removed,
        local_branch_removed=local_branch_removed,
        remote_branch_removed=remote_branch_removed,
        branch_kept_reason=None,
    )


def print_start_plan(target: StartTarget) -> None:
    print(
        json.dumps(
            {
                "branch": target.branch,
                "worktree_path": str(target.path),
                "base_ref": target.base_ref,
                "base_sha": target.base_sha,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def print_finish_plan(
    *,
    repo_root: Path,
    branch: str,
    provisional_subject: str,
    scope_paths: Sequence[str],
    qa_commands: Sequence[commit_publish.QaCommand],
    repo_full_name: str,
    base_branch: str,
    admin_worktree: Path,
    smoke_note: str | None,
    keep_branch: bool,
    keep_worktree: bool,
) -> None:
    print(
        json.dumps(
            {
                "repo_root": str(repo_root),
                "branch": branch,
                "repository": repo_full_name,
                "base_branch": base_branch,
                "subject": provisional_subject,
                "paths": list(scope_paths),
                "qa_commands": [item.command for item in qa_commands],
                "requires_manual_smoke": requires_manual_smoke(scope_paths),
                "smoke_note": smoke_note,
                "admin_worktree": str(admin_worktree),
                "cleanup": {
                    "keep_branch": keep_branch,
                    "keep_worktree": keep_worktree,
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def run_start(args: argparse.Namespace) -> int:
    repo_root = commit_publish.repo_root_from_cwd()
    commit_publish.ensure_no_ongoing_git_operation(repo_root)
    commit_publish.fetch_remote(repo_root, args.remote, args.base_branch)
    owner = args.owner or detect_owner_slug(repo_root)
    task_text = " ".join(args.task_name).strip() or "task"
    target = build_start_target(
        repo_root,
        remote=args.remote,
        base_branch=args.base_branch,
        owner=owner,
        task_text=task_text,
    )
    if args.dry_run:
        print_start_plan(target)
        return 0
    commit_publish.run_command(
        ["git", "worktree", "add", "-b", target.branch, str(target.path), target.base_ref],
        repo_root,
    )
    print(f"Created worktree {target.path}")
    print(f"Branch: {target.branch}")
    print(f"Base: {target.base_ref} @ {target.base_sha}")
    return 0


def run_finish(args: argparse.Namespace) -> int:
    ensure_finish_runs_from_linked_worktree(commit_publish.repo_root_from_cwd())
    (
        repo_root,
        branch,
        scope_paths,
        qa_commands,
        provisional_subject,
        repo_full_name,
        github_token,
    ) = commit_publish.prepare_publish(
        remote=args.remote,
        base_branch=args.base_branch,
        paths=args.paths,
        allow_mixed_diff=args.allow_mixed_diff,
        change_type=args.change_type,
        summary=args.summary,
        github_token=args.github_token,
        dry_run=args.dry_run,
    )
    smoke_note = resolve_smoke_note(scope_paths, args.smoke_ok, args.smoke_skip)
    worktrees = commit_publish.list_worktrees(repo_root)
    admin_worktree = choose_admin_worktree(worktrees, current_worktree=repo_root, base_branch=args.base_branch)

    if args.dry_run:
        print_finish_plan(
            repo_root=repo_root,
            branch=branch,
            provisional_subject=provisional_subject,
            scope_paths=scope_paths,
            qa_commands=qa_commands,
            repo_full_name=repo_full_name,
            base_branch=args.base_branch,
            admin_worktree=admin_worktree,
            smoke_note=smoke_note,
            keep_branch=args.keep_branch,
            keep_worktree=args.keep_worktree,
        )
        return 0

    initial_qa = commit_publish.run_qa(qa_commands, repo_root, dry_run=False)
    commit_publish.stage_scope(repo_root, scope_paths, dry_run=False)
    commit_publish.create_commit(repo_root, provisional_subject, dry_run=False)
    final_subject, pr, _ = commit_publish.publish_committed_branch(
        repo_root=repo_root,
        branch=branch,
        scope_paths=scope_paths,
        qa_commands=qa_commands,
        initial_qa=initial_qa,
        repo_full_name=repo_full_name,
        github_token=github_token or "",
        remote=args.remote,
        base_branch=args.base_branch,
        timeout_seconds=args.timeout_seconds,
        poll_interval_seconds=args.poll_interval_seconds,
        keep_branch=True,
        sync_local_main=True,
    )
    cleanup_result = cleanup_finished_task(
        admin_worktree=admin_worktree,
        current_worktree=repo_root,
        branch=branch,
        remote=args.remote,
        keep_branch=args.keep_branch,
        keep_worktree=args.keep_worktree,
    )
    print(f"Finished {final_subject}")
    print(f"PR: {pr.url}")
    if smoke_note:
        print(f"Smoke: {smoke_note}")
    if cleanup_result.worktree_removed:
        print(f"Removed worktree: {repo_root}")
    if cleanup_result.remote_branch_removed:
        print(f"Removed remote branch: {branch}")
    if cleanup_result.local_branch_removed:
        print(f"Removed local branch: {branch}")
    if cleanup_result.branch_kept_reason:
        print(f"Kept branch: {branch} ({cleanup_result.branch_kept_reason})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Task worktree conveyor for starting and finishing task branches.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    start = subparsers.add_parser("start", help="Create a fresh task worktree from the latest remote base branch.")
    start.add_argument("task_name", nargs="*", help="Human task name or explicit slug seed.")
    start.add_argument("--owner", help="Override inferred branch owner slug.")
    start.add_argument("--remote", default="origin", help="Git remote to use. Default: origin")
    start.add_argument("--base-branch", default="main", help="Base branch to branch from. Default: main")
    start.add_argument("--dry-run", action="store_true", help="Print the planned branch/worktree without mutating git state.")

    finish = subparsers.add_parser("finish", help="Verify, publish, merge, sync, and clean up the current task worktree.")
    finish.add_argument("paths", nargs="*", help="Optional explicit scope paths to finish.")
    finish.add_argument("--remote", default="origin", help="Git remote to use. Default: origin")
    finish.add_argument("--base-branch", default="main", help="Base branch for PR and merge. Default: main")
    finish.add_argument("--change-type", choices=commit_publish.ALLOWED_TYPES, help="Override inferred change type.")
    finish.add_argument("--summary", help="Override inferred English summary.")
    finish.add_argument("--github-token", help="Explicit GitHub token. Defaults to GITHUB_TOKEN/GH_TOKEN/GITHUB_PAT.")
    finish.add_argument("--timeout-seconds", type=int, default=600, help="Remote check timeout. Default: 600")
    finish.add_argument(
        "--poll-interval-seconds",
        type=int,
        default=10,
        help="Remote check polling interval. Default: 10",
    )
    finish.add_argument("--allow-mixed-diff", action="store_true", help="Allow publishing a wider diff scope.")
    finish.add_argument("--keep-branch", action="store_true", help="Keep the task branch after a successful finish.")
    finish.add_argument(
        "--keep-worktree",
        action="store_true",
        help="Keep the task worktree after a successful finish. Implies keeping the task branch.",
    )
    finish.add_argument("--smoke-ok", help="Manual smoke confirmation note for runtime/UI changes.")
    finish.add_argument("--smoke-skip", help="Manual smoke skip reason for runtime/UI changes.")
    finish.add_argument("--dry-run", action="store_true", help="Print the finish plan without mutating git state.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            return run_start(args)
        if args.command == "finish":
            return run_finish(args)
        raise TaskConveyorError(f"Unsupported command: {args.command}")
    except commit_publish.PublishFlowError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
