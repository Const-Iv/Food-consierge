#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import python_runtime

python_runtime.require_supported_python()

ALLOWED_TYPES = ("feat", "fix", "docs", "refactor", "test", "chore", "build", "ci", "perf")
BLOCKED_BRANCHES = {"main", "master"}
BLOCKED_PATH_PATTERNS = (
    re.compile(r"(^|/)\.env($|\.)"),
    re.compile(r"(^|/).*\.pem$"),
    re.compile(r"(^|/).*\.key$"),
    re.compile(r"(^|/)id_rsa($|\.)"),
    re.compile(r"(^|/).*\.(crt|p12|pfx|jks|keystore)$"),
)
BRANCH_STOP_WORDS = {
    "codex",
    "claude",
    "branch",
    "task",
    "feature",
    "feat",
    "fix",
    "bugfix",
    "hotfix",
    "work",
    "wip",
    "shared",
}
REMOTE_CHECK_FAILURES = {
    "action_required",
    "cancelled",
    "failure",
    "stale",
    "startup_failure",
    "timed_out",
}
REMOTE_CHECK_PASSES = {"neutral", "skipped", "success"}
DEPLOY_PATH_PREFIXES = (
    "food-concierge/api/",
    "food-concierge/bot/",
    "food-concierge/dashboard/",
    "food-concierge/webapp/",
)
DEPLOY_PATH_EXACT = {
    "food-concierge/config.py",
    "food-concierge/requirements.txt",
}

TYPE_PATTERN = "|".join(ALLOWED_TYPES)
VERSIONED_SUBJECT_RE = re.compile(
    rf"^Ver (?P<major>\d+)\.(?P<minor>\d{{2}}) (?P<change_type>{TYPE_PATTERN}): (?P<summary>.+)$"
)
CONVENTIONAL_SUBJECT_RE = re.compile(
    rf"^(?P<change_type>{TYPE_PATTERN})(?:\([^)]+\))?: (?P<summary>.+)$"
)
VERSION_TOKEN_RE = re.compile(r"\bVer (?P<major>\d+)\.(?P<minor>\d{2})\b")


class PublishFlowError(RuntimeError):
    pass


@dataclass(frozen=True)
class CommitSubject:
    version_cents: int
    change_type: str
    summary: str

    def render(self) -> str:
        return f"Ver {format_version(self.version_cents)} {self.change_type}: {self.summary}"


@dataclass(frozen=True)
class ChangedPath:
    status: str
    path: str


@dataclass(frozen=True)
class QaCommand:
    command: str
    label: str


@dataclass(frozen=True)
class QaResult:
    command: str
    label: str
    ok: bool
    output: str


@dataclass(frozen=True)
class PullRequestInfo:
    number: int
    url: str
    title: str


@dataclass(frozen=True)
class RemoteCheckState:
    passed: bool
    pending: bool
    has_checks: bool


@dataclass(frozen=True)
class WorktreeInfo:
    path: Path
    head: str | None = None
    branch_ref: str | None = None
    detached: bool = False

    @property
    def branch_name(self) -> str | None:
        prefix = "refs/heads/"
        if not self.branch_ref:
            return None
        if self.branch_ref.startswith(prefix):
            return self.branch_ref[len(prefix) :]
        return self.branch_ref


def is_linked_worktree(repo_root: Path) -> bool:
    return "worktrees" in git_dir(repo_root).parts


def run_command(
    command: Sequence[str],
    cwd: Path,
    *,
    check: bool = True,
    capture_output: bool = True,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        env=python_runtime.subprocess_env(env),
        text=True,
        capture_output=capture_output,
        check=False,
    )
    if check and completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip() or "command failed"
        raise PublishFlowError(f"{' '.join(command)}: {message}")
    return completed


def run_shell(command: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        text=True,
        capture_output=True,
        shell=True,
        executable="/bin/zsh",
        env=python_runtime.subprocess_env(),
        check=False,
    )
    return completed


def git_output(repo_root: Path, *args: str) -> str:
    return run_command(["git", *args], repo_root).stdout.strip()


def git_lines(repo_root: Path, *args: str) -> list[str]:
    output = git_output(repo_root, *args)
    return [line for line in output.splitlines() if line.strip()]


def repo_root_from_cwd() -> Path:
    root = run_command(["git", "rev-parse", "--show-toplevel"], Path.cwd()).stdout.strip()
    return Path(root)


def git_dir(repo_root: Path) -> Path:
    location = git_output(repo_root, "rev-parse", "--git-dir")
    directory = Path(location)
    if directory.is_absolute():
        return directory
    return repo_root / directory


def list_worktrees(repo_root: Path) -> list[WorktreeInfo]:
    raw = run_command(["git", "worktree", "list", "--porcelain"], repo_root).stdout
    entries: list[WorktreeInfo] = []
    path: Path | None = None
    head: str | None = None
    branch_ref: str | None = None
    detached = False

    def flush() -> None:
        nonlocal path, head, branch_ref, detached
        if path is None:
            return
        entries.append(WorktreeInfo(path=path, head=head, branch_ref=branch_ref, detached=detached))
        path = None
        head = None
        branch_ref = None
        detached = False

    for line in raw.splitlines():
        if not line.strip():
            flush()
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            path = Path(value.strip())
        elif key == "HEAD":
            head = value.strip() or None
        elif key == "branch":
            branch_ref = value.strip() or None
        elif key == "detached":
            detached = True
    flush()
    return entries


def load_changed_paths(repo_root: Path) -> list[ChangedPath]:
    commands = (
        (["git", "diff", "--name-only", "--relative"], " M"),
        (["git", "diff", "--cached", "--name-only", "--relative"], "M "),
        (["git", "ls-files", "--others", "--exclude-standard"], "??"),
    )
    changed_by_path: dict[str, ChangedPath] = {}
    for command, status in commands:
        completed = run_command(command, repo_root)
        for raw_path in completed.stdout.splitlines():
            path = raw_path.strip()
            if not path:
                continue
            changed_by_path[path] = ChangedPath(status=status, path=path)
    return sorted(changed_by_path.values(), key=lambda item: item.path)


def normalize_paths(repo_root: Path, paths: Sequence[str]) -> list[str]:
    normalized: list[str] = []
    for item in paths:
        candidate = Path(item)
        if candidate.is_absolute():
            try:
                candidate = candidate.relative_to(repo_root)
            except ValueError as exc:
                raise PublishFlowError(f"Path is outside repository: {item}") from exc
        normalized.append(candidate.as_posix())
    return normalized


def select_scope(all_changed: list[ChangedPath], requested_paths: Sequence[str], repo_root: Path) -> list[str]:
    changed_paths = {item.path for item in all_changed}
    if requested_paths:
        normalized = normalize_paths(repo_root, requested_paths)
        missing = [path for path in normalized if path not in changed_paths]
        if missing:
            missing_text = ", ".join(missing)
            raise PublishFlowError(f"Requested paths are not in the current diff: {missing_text}")
        return normalized
    return sorted(changed_paths)


def ensure_branch_allowed(repo_root: Path) -> str:
    branch = git_output(repo_root, "branch", "--show-current")
    if not branch:
        raise PublishFlowError("Detached HEAD is not allowed for publish flow.")
    if branch in BLOCKED_BRANCHES:
        raise PublishFlowError(f"Publish flow is blocked on {branch}.")
    return branch


def ensure_no_ongoing_git_operation(repo_root: Path) -> None:
    current_git_dir = git_dir(repo_root)
    markers = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply", "rebase-merge")
    for marker in markers:
        if (current_git_dir / marker).exists():
            raise PublishFlowError("Merge, rebase, or cherry-pick is already in progress.")


def find_secret_paths(paths: Sequence[str]) -> list[str]:
    blocked: list[str] = []
    for path in paths:
        for pattern in BLOCKED_PATH_PATTERNS:
            if pattern.search(path):
                blocked.append(path)
                break
    return blocked


def classify_path(path: str) -> str:
    if path.startswith(".github/"):
        return "tooling"
    if path.startswith("food-concierge/webapp/"):
        return "main_webapp"
    if path.startswith("webapp/"):
        return "legacy_webapp"
    if path.startswith("food-concierge/"):
        return "python"
    if path.startswith("docs/") or path.startswith(".memory-bank/") or path.startswith("plans/"):
        return "docs"
    if path.startswith("scripts/") or path in {"package.json", "package-lock.json"}:
        return "tooling"
    if path in {"AGENTS.md", "CLAUDE.md", "CODEX_MEMORY.md", "README.md", "DEPLOY.md"}:
        return "docs"
    return "unknown"


def ensure_scope_is_coherent(paths: Sequence[str], explicit_scope: bool) -> None:
    if explicit_scope:
        return
    significant = {group for group in (classify_path(path) for path in paths) if group not in {"docs", "tooling"}}
    if "unknown" in significant and len(significant) > 1:
        raise PublishFlowError("Diff spans unknown zones. Pass explicit paths to commit only the intended scope.")
    if len(significant) > 2:
        joined = ", ".join(sorted(significant))
        raise PublishFlowError(f"Diff looks mixed across too many zones: {joined}.")


def only_docs(paths: Sequence[str]) -> bool:
    groups = {classify_path(path) for path in paths}
    return groups.issubset({"docs"})


def only_tooling(paths: Sequence[str]) -> bool:
    groups = {classify_path(path) for path in paths}
    return groups.issubset({"docs", "tooling"})


def only_tests(paths: Sequence[str]) -> bool:
    if not paths:
        return False
    return all("/tests/" in path or path.endswith("_test.py") or path.startswith("food-concierge/tests/") for path in paths)


def infer_change_type(paths: Sequence[str], branch: str) -> str:
    branch_slug = branch.split("/", 1)[-1].lower()
    if any(token in branch_slug for token in {"fix", "bugfix", "hotfix"}):
        return "fix"
    if only_docs(paths):
        return "docs"
    if only_tests(paths):
        return "test"
    if any(path.startswith(".github/") for path in paths):
        return "ci"
    if only_tooling(paths):
        return "chore"
    return "feat"


def branch_summary(branch: str) -> str | None:
    branch_slug = branch.split("/", 1)[-1].replace("_", "-")
    tokens = [token.lower() for token in re.split(r"[^A-Za-z0-9]+", branch_slug) if token]
    filtered = [token for token in tokens if token not in BRANCH_STOP_WORDS]
    if len(filtered) >= 2:
        return " ".join(filtered)
    return None


def infer_summary(branch: str, paths: Sequence[str]) -> str:
    if "scripts/commit_publish.py" in paths:
        return "add versioned publish flow"
    candidate = branch_summary(branch)
    if candidate:
        return candidate
    groups = {classify_path(path) for path in paths}
    if groups == {"docs"}:
        return "update repository governance"
    if groups.issubset({"docs", "tooling"}):
        return "update repository publish workflow"
    if groups == {"python"}:
        return "update backend workflow"
    if groups == {"main_webapp"}:
        return "update main webapp workflow"
    if groups == {"legacy_webapp"}:
        return "update legacy webapp workflow"
    return "update repository workflow"


def format_version(version_cents: int) -> str:
    if version_cents < 0:
        raise PublishFlowError("Version cannot be negative.")
    return f"{version_cents // 100}.{version_cents % 100:02d}"


def parse_subject(subject: str) -> CommitSubject | None:
    match = VERSIONED_SUBJECT_RE.match(subject.strip())
    if not match:
        return None
    version_cents = int(match.group("major")) * 100 + int(match.group("minor"))
    return CommitSubject(
        version_cents=version_cents,
        change_type=match.group("change_type"),
        summary=match.group("summary").strip(),
    )


def extract_type_and_summary(subject: str) -> tuple[str, str]:
    parsed = parse_subject(subject)
    if parsed:
        return parsed.change_type, parsed.summary
    conventional = CONVENTIONAL_SUBJECT_RE.match(subject.strip())
    if conventional:
        return conventional.group("change_type"), conventional.group("summary").strip()
    raise PublishFlowError(f"Commit subject cannot be renumbered: {subject}")


def highest_version_from_subjects(subjects: Sequence[str]) -> int | None:
    highest: int | None = None
    for subject in subjects:
        match = VERSION_TOKEN_RE.search(subject)
        if not match:
            continue
        candidate = int(match.group("major")) * 100 + int(match.group("minor"))
        if highest is None or candidate > highest:
            highest = candidate
    return highest


def next_version_cents(highest: int | None) -> int:
    if highest is None:
        return 0
    return highest + 1


def infer_qa_commands(paths: Sequence[str], *, repo_root: Path, dry_run: bool) -> list[QaCommand]:
    commands: list[QaCommand] = []
    tool_python = python_runtime.quoted_current_python()
    qa_python = python_runtime.quoted_qa_python(repo_root, ensure=not dry_run)
    root_script_paths = [path for path in paths if path.startswith("scripts/") and path.endswith(".py")]
    changed_test_modules = sorted(
        {
            Path(path).name
            for path in paths
            if path.startswith("food-concierge/tests/test_") and path.endswith(".py")
        }
    )
    if root_script_paths:
        commands.append(
            QaCommand(
                command=f"{tool_python} -m py_compile " + " ".join(shlex.quote(path) for path in root_script_paths),
                label="Compile repo-local Python scripts",
            )
        )
    if changed_test_modules and not any(
        path.startswith("food-concierge/") and not path.startswith("food-concierge/tests/")
        for path in paths
    ):
        for module_name in changed_test_modules:
            commands.append(
                QaCommand(
                    command=f"{qa_python} -m unittest discover -s food-concierge/tests -p {shlex.quote(module_name)}",
                    label=f"Targeted {module_name} tests",
                )
            )
    if any(
        path.startswith("food-concierge/")
        and not path.startswith("food-concierge/webapp/")
        and not path.startswith("food-concierge/tests/")
        for path in paths
    ):
        commands.append(QaCommand(command=f"{qa_python} -m pytest food-concierge", label="Python closing gate"))
    if any(path.startswith("food-concierge/webapp/") for path in paths):
        commands.append(QaCommand(command="cd food-concierge/webapp && npm run lint", label="Main WebApp lint"))
        commands.append(QaCommand(command="cd food-concierge/webapp && npm run build", label="Main WebApp build"))
    if any(path.startswith("webapp/") for path in paths):
        commands.append(QaCommand(command="cd webapp && npm run lint", label="Legacy WebApp lint"))
        commands.append(QaCommand(command="cd webapp && npm run build", label="Legacy WebApp build"))
    deduped: list[QaCommand] = []
    seen: set[str] = set()
    for item in commands:
        if item.command in seen:
            continue
        deduped.append(item)
        seen.add(item.command)
    return deduped


def expects_post_merge_checks(paths: Sequence[str]) -> bool:
    for path in paths:
        if path in DEPLOY_PATH_EXACT:
            return True
        if any(path.startswith(prefix) for prefix in DEPLOY_PATH_PREFIXES):
            return True
    return False


def run_qa(commands: Sequence[QaCommand], repo_root: Path, dry_run: bool) -> list[QaResult]:
    results: list[QaResult] = []
    for qa_command in commands:
        if dry_run:
            results.append(QaResult(command=qa_command.command, label=qa_command.label, ok=True, output="DRY RUN"))
            continue
        completed = run_shell(qa_command.command, repo_root)
        ok = completed.returncode == 0
        output = (completed.stdout + completed.stderr).strip()
        results.append(QaResult(command=qa_command.command, label=qa_command.label, ok=ok, output=output))
        if not ok:
            raise PublishFlowError(f"QA failed: {qa_command.command}\n{output}")
    return results


def stage_scope(repo_root: Path, paths: Sequence[str], dry_run: bool) -> None:
    if dry_run:
        return
    run_command(["git", "add", "-A", "--", *paths], repo_root)


def create_commit(repo_root: Path, subject: str, dry_run: bool) -> None:
    if dry_run:
        return
    run_command(["git", "commit", "-m", subject], repo_root)


def detect_repo_full_name(remote_url: str) -> str:
    match = re.search(r"github\.com[:/](?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?$", remote_url)
    if not match:
        raise PublishFlowError(f"Unsupported GitHub remote URL: {remote_url}")
    return f"{match.group('owner')}/{match.group('repo')}"


def parse_git_credential_output(raw: str) -> dict[str, str]:
    payload: dict[str, str] = {}
    for line in raw.splitlines():
        key, separator, value = line.partition("=")
        if not separator:
            continue
        payload[key.strip()] = value.strip()
    return payload


def load_github_token_from_git_credentials(repo_root: Path) -> str | None:
    env = python_runtime.subprocess_env({"GIT_TERMINAL_PROMPT": "0"})
    try:
        completed = subprocess.run(
            ["git", "credential", "fill"],
            cwd=str(repo_root),
            env=env,
            text=True,
            input="protocol=https\nhost=github.com\n\n",
            capture_output=True,
            check=False,
        )
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    credentials = parse_git_credential_output(completed.stdout)
    password = credentials.get("password")
    if password:
        return password
    return None


class GitHubClient:
    def __init__(self, token: str) -> None:
        self.token = token

    def request(self, method: str, path: str, *, payload: dict | None = None, params: dict[str, str] | None = None) -> dict:
        query = f"?{urlencode(params)}" if params else ""
        body = None
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "User-Agent": "food-concierge-task-commit",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(f"https://api.github.com{path}{query}", data=body, headers=headers, method=method)
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read().decode("utf-8")
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace")
            hint = ""
            if exc.code in {401, 403, 404}:
                hint = (
                    " Check that the GitHub credential has API access to this repository. "
                    "GitHub can return 404/403 when the token lacks repository permissions."
                )
            raise PublishFlowError(f"GitHub API {method} {path} failed: {exc.code} {details}{hint}") from exc
        except URLError as exc:
            raise PublishFlowError(f"GitHub API {method} {path} failed: {exc}") from exc
        if not raw:
            return {}
        return json.loads(raw)


def find_github_token(explicit_token: str | None, repo_root: Path) -> str:
    if explicit_token:
        return explicit_token
    for key in ("GITHUB_TOKEN", "GH_TOKEN", "GITHUB_PAT"):
        value = os.getenv(key)
        if value:
            return value
    credential_token = load_github_token_from_git_credentials(repo_root)
    if credential_token:
        return credential_token
    raise PublishFlowError(
        "GitHub auth is required for PR automation. "
        "Set GITHUB_TOKEN/GH_TOKEN/GITHUB_PAT or configure a git credential helper for github.com."
    )


def compose_pr_body(subject: str, qa_results: Sequence[QaResult], paths: Sequence[str]) -> str:
    qa_lines = []
    if qa_results:
        for result in qa_results:
            qa_lines.append(f"- `{'PASS' if result.ok else 'FAIL'}` {result.command}")
    else:
        qa_lines.append("- `PASS` structural verification only")
    path_lines = [f"- `{path}`" for path in paths]
    return "\n".join(
        [
            "## Summary",
            f"- Automated publish flow for `{subject}`",
            "",
            "## Scope",
            *path_lines,
            "",
            "## Verification",
            *qa_lines,
        ]
    )


def ensure_pull_request(
    client: GitHubClient,
    repo_full_name: str,
    branch: str,
    base_branch: str,
    title: str,
    body: str,
) -> PullRequestInfo:
    owner = repo_full_name.split("/", 1)[0]
    existing = client.request(
        "GET",
        f"/repos/{repo_full_name}/pulls",
        params={"state": "open", "head": f"{owner}:{branch}", "base": base_branch},
    )
    if existing:
        item = existing[0]
        updated = client.request(
            "PATCH",
            f"/repos/{repo_full_name}/pulls/{item['number']}",
            payload={"title": title, "body": body, "state": "open"},
        )
        return PullRequestInfo(number=updated["number"], url=updated["html_url"], title=updated["title"])
    created = client.request(
        "POST",
        f"/repos/{repo_full_name}/pulls",
        payload={"title": title, "head": branch, "base": base_branch, "body": body, "draft": False},
    )
    return PullRequestInfo(number=created["number"], url=created["html_url"], title=created["title"])


def merge_pull_request(
    client: GitHubClient,
    repo_full_name: str,
    pr: PullRequestInfo,
    *,
    sha: str,
    dry_run: bool,
    merge_method: str = "rebase",
) -> str:
    if dry_run:
        return ""
    result = client.request(
        "PUT",
        f"/repos/{repo_full_name}/pulls/{pr.number}/merge",
        payload={"sha": sha, "merge_method": merge_method},
    )
    if not result.get("merged"):
        message = result.get("message", "Pull request merge failed.")
        raise PublishFlowError(f"Pull request merge failed: {message}")
    merged_sha = result.get("sha")
    if not merged_sha:
        raise PublishFlowError("Pull request merge succeeded but GitHub did not return a commit SHA.")
    return str(merged_sha)


def summarize_remote_checks(client: GitHubClient, repo_full_name: str, sha: str) -> RemoteCheckState:
    status_data = client.request("GET", f"/repos/{repo_full_name}/commits/{sha}/status")
    checks_data = client.request("GET", f"/repos/{repo_full_name}/commits/{sha}/check-runs")

    statuses = status_data.get("statuses", [])
    check_runs = checks_data.get("check_runs", [])
    has_checks = bool(statuses or check_runs)

    if not has_checks:
        return RemoteCheckState(passed=True, pending=False, has_checks=False)

    combined_state = status_data.get("state", "pending")
    if combined_state in {"error", "failure"}:
        return RemoteCheckState(passed=False, pending=False, has_checks=True)
    if combined_state == "pending":
        return RemoteCheckState(passed=False, pending=True, has_checks=True)

    for check_run in check_runs:
        status = check_run.get("status")
        conclusion = check_run.get("conclusion")
        if status != "completed":
            return RemoteCheckState(passed=False, pending=True, has_checks=True)
        if conclusion not in REMOTE_CHECK_PASSES:
            if conclusion in REMOTE_CHECK_FAILURES:
                return RemoteCheckState(passed=False, pending=False, has_checks=True)
            return RemoteCheckState(passed=False, pending=True, has_checks=True)
    return RemoteCheckState(passed=True, pending=False, has_checks=True)


def wait_for_remote_checks(
    client: GitHubClient,
    repo_full_name: str,
    sha: str,
    timeout_seconds: int,
    poll_interval_seconds: int,
    dry_run: bool,
    expect_checks: bool = False,
) -> None:
    if dry_run:
        return
    deadline = time.time() + timeout_seconds
    while time.time() <= deadline:
        state = summarize_remote_checks(client, repo_full_name, sha)
        if state.passed and (state.has_checks or not expect_checks):
            return
        if expect_checks and not state.has_checks:
            time.sleep(poll_interval_seconds)
            continue
        if not state.pending:
            raise PublishFlowError("Remote checks failed.")
        time.sleep(poll_interval_seconds)
    raise PublishFlowError("Timed out while waiting for remote checks.")


def fetch_remote(repo_root: Path, remote: str, base_branch: str) -> None:
    run_command(["git", "fetch", remote, base_branch], repo_root)


def rebase_onto_remote_main(repo_root: Path, remote: str, base_branch: str) -> None:
    env = os.environ.copy()
    env["GIT_EDITOR"] = "true"
    target = f"{remote}/{base_branch}"
    attempt = run_command(["git", "rebase", "-X", "theirs", target], repo_root, check=False, env=env)
    if attempt.returncode == 0:
        return
    for _ in range(10):
        unresolved = git_lines(repo_root, "diff", "--name-only", "--diff-filter=U")
        if not unresolved:
            break
        for path in unresolved:
            checkout = run_command(["git", "checkout", "--theirs", "--", path], repo_root, check=False)
            if checkout.returncode != 0:
                run_command(["git", "rm", "-f", "--", path], repo_root, check=False)
            run_command(["git", "add", "-A", "--", path], repo_root)
        continuation = run_command(["git", "rebase", "--continue"], repo_root, check=False, env=env)
        if continuation.returncode == 0:
            return
    if (git_dir(repo_root) / "rebase-merge").exists() or (git_dir(repo_root) / "rebase-apply").exists():
        run_command(["git", "rebase", "--abort"], repo_root, check=False, env=env)
    combined_output = "\n".join(part for part in (attempt.stdout, attempt.stderr) if part.strip())
    raise PublishFlowError(f"Rebase onto {target} failed.\n{combined_output.strip()}")


def branch_subjects(repo_root: Path, revspec: str) -> list[str]:
    completed = run_command(["git", "log", revspec, "--format=%s"], repo_root, check=False)
    if completed.returncode != 0:
        return []
    return [line for line in completed.stdout.splitlines() if line.strip()]


def renumber_step(state_path: Path) -> None:
    repo_root = repo_root_from_cwd()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    current_subject = git_output(repo_root, "log", "-1", "--format=%s")
    change_type, summary = extract_type_and_summary(current_subject)
    updated_subject = CommitSubject(
        version_cents=state["next_version_cents"],
        change_type=change_type,
        summary=summary,
    ).render()
    body = git_output(repo_root, "log", "-1", "--format=%b").strip()
    command = ["git", "commit", "--amend", "-m", updated_subject]
    if body:
        command.extend(["-m", body])
    env = os.environ.copy()
    env["GIT_EDITOR"] = "true"
    run_command(command, repo_root, env=env)
    state["next_version_cents"] += 1
    state_path.write_text(json.dumps(state), encoding="utf-8")


def renumber_branch_commits(repo_root: Path, remote: str, base_branch: str) -> None:
    commits = git_lines(repo_root, "rev-list", "--reverse", f"{remote}/{base_branch}..HEAD")
    if not commits:
        raise PublishFlowError("Nothing to renumber: branch has no commits ahead of base.")
    base_highest = highest_version_from_subjects(branch_subjects(repo_root, remote + "/" + base_branch))
    state_payload = {"next_version_cents": next_version_cents(base_highest)}
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as handle:
        json.dump(state_payload, handle)
        state_path = Path(handle.name)
    script_path = repo_root / "scripts" / "commit_publish.py"
    env = os.environ.copy()
    env["GIT_SEQUENCE_EDITOR"] = ":"
    env["GIT_EDITOR"] = "true"
    python_entrypoint = python_runtime.quoted_current_python()
    command = [
        "git",
        "rebase",
        "-i",
        "--exec",
        f"{python_entrypoint} {shlex.quote(str(script_path))} --renumber-step {shlex.quote(str(state_path))}",
        f"{remote}/{base_branch}",
    ]
    try:
        run_command(command, repo_root, env=env)
    finally:
        state_path.unlink(missing_ok=True)


def push_branch(repo_root: Path, remote: str, branch: str, *, force: bool = False, dry_run: bool = False) -> None:
    if dry_run:
        return
    command = ["git", "push"]
    if force:
        command.append("--force-with-lease")
    else:
        command.append("-u")
    command.extend([remote, branch])
    run_command(command, repo_root)


def sync_local_base_branch(
    repo_root: Path,
    remote: str,
    base_branch: str,
    *,
    dry_run: bool,
    current_worktree: Path | None = None,
) -> str:
    if dry_run:
        return ""
    fetch_remote(repo_root, remote, base_branch)
    target = f"{remote}/{base_branch}"
    branch_ref = f"refs/heads/{base_branch}"
    for worktree in list_worktrees(repo_root):
        if worktree.branch_ref != branch_ref:
            continue
        if current_worktree is not None and worktree.path == current_worktree:
            continue
        run_command(["git", "pull", "--ff-only", remote, base_branch], worktree.path)
        return git_output(worktree.path, "rev-parse", "HEAD")
    local_branches = set(git_lines(repo_root, "for-each-ref", "--format=%(refname:short)", "refs/heads"))
    if base_branch in local_branches:
        local_sha = git_output(repo_root, "rev-parse", base_branch)
        target_sha = git_output(repo_root, "rev-parse", target)
        if local_sha == target_sha:
            return target_sha
        ff_check = run_command(["git", "merge-base", "--is-ancestor", base_branch, target], repo_root, check=False)
        if ff_check.returncode != 0:
            raise PublishFlowError(
                f"Local {base_branch} has unpublished commits or diverged from {target}. "
                "Refusing to overwrite it during sync."
            )
        run_command(["git", "update-ref", f"refs/heads/{base_branch}", target_sha, local_sha], repo_root)
    else:
        run_command(["git", "branch", base_branch, target], repo_root)
    return git_output(repo_root, "rev-parse", target)


def cleanup_branch(repo_root: Path, remote: str, branch: str, *, keep_branch: bool) -> None:
    if keep_branch:
        return
    run_command(["git", "push", remote, "--delete", branch], repo_root, check=False)
    branch_ref = f"refs/heads/{branch}"
    if any(worktree.branch_ref == branch_ref for worktree in list_worktrees(repo_root)):
        return
    run_command(["git", "branch", "-D", branch], repo_root, check=False)


def print_plan(
    repo_root: Path,
    branch: str,
    subject: str,
    qa_commands: Sequence[QaCommand],
    paths: Sequence[str],
    repo_full_name: str,
    base_branch: str,
) -> None:
    payload = {
        "repo_root": str(repo_root),
        "branch": branch,
        "base_branch": base_branch,
        "repository": repo_full_name,
        "subject": subject,
        "paths": list(paths),
        "qa_commands": [item.command for item in qa_commands],
        "expects_post_merge_checks": expects_post_merge_checks(paths),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def build_provisional_subject(
    repo_root: Path,
    branch: str,
    scope_paths: Sequence[str],
    change_type: str | None,
    summary: str | None,
) -> str:
    resolved_type = change_type or infer_change_type(scope_paths, branch)
    resolved_summary = summary or infer_summary(branch, scope_paths)
    provisional_highest = highest_version_from_subjects(git_lines(repo_root, "log", "--all", "--format=%s"))
    return CommitSubject(
        version_cents=next_version_cents(provisional_highest),
        change_type=resolved_type,
        summary=resolved_summary,
    ).render()


def prepare_publish(
    *,
    remote: str,
    base_branch: str,
    paths: Sequence[str],
    allow_mixed_diff: bool,
    change_type: str | None,
    summary: str | None,
    github_token: str | None,
    dry_run: bool,
) -> tuple[Path, str, list[str], list[QaCommand], str, str, str | None]:
    repo_root = repo_root_from_cwd()
    ensure_no_ongoing_git_operation(repo_root)
    branch = ensure_branch_allowed(repo_root)
    changed_paths = load_changed_paths(repo_root)
    scope_paths = select_scope(changed_paths, paths, repo_root)
    if not scope_paths:
        raise PublishFlowError("Working tree is clean. Nothing to commit.")

    blocked = find_secret_paths(scope_paths)
    if blocked:
        joined = ", ".join(blocked)
        raise PublishFlowError(f"Publish flow blocked by secret-like files: {joined}")

    ensure_scope_is_coherent(scope_paths, explicit_scope=bool(paths) or allow_mixed_diff)

    remote_url = git_output(repo_root, "remote", "get-url", remote)
    repo_full_name = detect_repo_full_name(remote_url)
    token = None if dry_run else find_github_token(github_token, repo_root)
    qa_commands = infer_qa_commands(scope_paths, repo_root=repo_root, dry_run=dry_run)
    provisional_subject = build_provisional_subject(repo_root, branch, scope_paths, change_type, summary)
    return repo_root, branch, scope_paths, qa_commands, provisional_subject, repo_full_name, token


def publish_committed_branch(
    *,
    repo_root: Path,
    branch: str,
    scope_paths: Sequence[str],
    qa_commands: Sequence[QaCommand],
    initial_qa: Sequence[QaResult],
    repo_full_name: str,
    github_token: str,
    remote: str,
    base_branch: str,
    timeout_seconds: int,
    poll_interval_seconds: int,
    keep_branch: bool,
    sync_local_main: bool,
) -> tuple[str, PullRequestInfo, str]:
    client = GitHubClient(github_token)
    provisional_subject = git_output(repo_root, "log", "-1", "--format=%s")
    provisional_body = compose_pr_body(provisional_subject, initial_qa, scope_paths)

    push_branch(repo_root, remote, branch, force=False, dry_run=False)
    pr = ensure_pull_request(client, repo_full_name, branch, base_branch, provisional_subject, provisional_body)
    print(f"PR: {pr.url}")

    fetch_remote(repo_root, remote, base_branch)
    rebase_onto_remote_main(repo_root, remote, base_branch)
    renumber_branch_commits(repo_root, remote, base_branch)

    final_subject = git_output(repo_root, "log", "-1", "--format=%s")
    final_qa = run_qa(qa_commands, repo_root, dry_run=False)
    push_branch(repo_root, remote, branch, force=True, dry_run=False)

    final_body = compose_pr_body(final_subject, final_qa, scope_paths)
    pr = ensure_pull_request(client, repo_full_name, branch, base_branch, final_subject, final_body)

    head_sha = git_output(repo_root, "rev-parse", "HEAD")
    wait_for_remote_checks(
        client,
        repo_full_name,
        head_sha,
        timeout_seconds=timeout_seconds,
        poll_interval_seconds=poll_interval_seconds,
        dry_run=False,
    )
    published_main_sha = merge_pull_request(client, repo_full_name, pr, sha=head_sha, dry_run=False)
    wait_for_remote_checks(
        client,
        repo_full_name,
        published_main_sha,
        timeout_seconds=timeout_seconds,
        poll_interval_seconds=poll_interval_seconds,
        dry_run=False,
        expect_checks=expects_post_merge_checks(scope_paths),
    )
    if sync_local_main:
        sync_local_base_branch(repo_root, remote, base_branch, dry_run=False, current_worktree=repo_root)
    cleanup_branch(repo_root, remote, branch, keep_branch=keep_branch)
    return final_subject, pr, published_main_sha


def run_publish_flow(args: argparse.Namespace) -> int:
    repo_root, branch, scope_paths, qa_commands, provisional_subject, repo_full_name, github_token = prepare_publish(
        remote=args.remote,
        base_branch=args.base_branch,
        paths=args.paths,
        allow_mixed_diff=args.allow_mixed_diff,
        change_type=args.change_type,
        summary=args.summary,
        github_token=args.github_token,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        print_plan(repo_root, branch, provisional_subject, qa_commands, scope_paths, repo_full_name, args.base_branch)
        return 0

    initial_qa = run_qa(qa_commands, repo_root, dry_run=False)
    stage_scope(repo_root, scope_paths, dry_run=False)
    create_commit(repo_root, provisional_subject, dry_run=False)
    final_subject, pr, _ = publish_committed_branch(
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
        keep_branch=args.keep_branch,
        sync_local_main=True,
    )
    print(f"Published {final_subject}")
    print(f"PR: {pr.url}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create a versioned commit, push, open a PR, verify, and publish.")
    parser.add_argument("paths", nargs="*", help="Optional explicit scope paths to stage and publish.")
    parser.add_argument("--remote", default="origin", help="Git remote to use. Default: origin")
    parser.add_argument("--base-branch", default="main", help="Base branch for PR and merge. Default: main")
    parser.add_argument("--change-type", choices=ALLOWED_TYPES, help="Override inferred change type.")
    parser.add_argument("--summary", help="Override inferred English summary.")
    parser.add_argument("--github-token", help="Explicit GitHub token. Defaults to GITHUB_TOKEN/GH_TOKEN/GITHUB_PAT.")
    parser.add_argument("--timeout-seconds", type=int, default=600, help="Remote check timeout. Default: 600")
    parser.add_argument(
        "--poll-interval-seconds",
        type=int,
        default=10,
        help="Remote check polling interval. Default: 10",
    )
    parser.add_argument("--allow-mixed-diff", action="store_true", help="Allow publishing a wider diff scope.")
    parser.add_argument("--keep-branch", action="store_true", help="Keep local and remote branch after publish.")
    parser.add_argument("--dry-run", action="store_true", help="Print the publish plan without mutating git state.")
    parser.add_argument("--renumber-step", help=argparse.SUPPRESS)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.renumber_step:
        renumber_step(Path(args.renumber_step))
        return 0
    try:
        return run_publish_flow(args)
    except PublishFlowError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
