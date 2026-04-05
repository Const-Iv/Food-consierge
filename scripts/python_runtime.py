#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import os
import shlex
import subprocess
import sys
from pathlib import Path

MIN_PYTHON = (3, 11)
PROJECT_VENV = Path("food-concierge") / ".venv"
PROJECT_REQUIREMENTS = Path("food-concierge") / "requirements.txt"
REQUIREMENTS_STAMP = ".requirements.sha256"


class PythonRuntimeError(RuntimeError):
    pass


def format_version(parts: tuple[int, int]) -> str:
    return ".".join(str(item) for item in parts)


def require_supported_python(context: str = "Repo-local task tooling") -> None:
    current = (sys.version_info.major, sys.version_info.minor)
    if current < MIN_PYTHON:
        raise PythonRuntimeError(
            f"{context} requires Python {format_version(MIN_PYTHON)}+; "
            f"current interpreter is {format_version(current)} at {sys.executable}. "
            "Run the task commands through scripts/repo_python.sh."
        )


def subprocess_env(overrides: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    if overrides:
        env.update(overrides)
    return env


def project_venv_dir(repo_root: Path) -> Path:
    return repo_root / PROJECT_VENV


def project_venv_python(repo_root: Path) -> Path:
    if os.name == "nt":
        return project_venv_dir(repo_root) / "Scripts" / "python.exe"
    return project_venv_dir(repo_root) / "bin" / "python"


def requirements_path(repo_root: Path) -> Path:
    return repo_root / PROJECT_REQUIREMENTS


def requirements_digest(requirements_file: Path) -> str:
    return hashlib.sha256(requirements_file.read_bytes()).hexdigest()


def quoted_current_python() -> str:
    return shlex.quote(str(Path(sys.executable)))


def quoted_qa_python(repo_root: Path, *, ensure: bool) -> str:
    python_path = ensure_project_venv(repo_root) if ensure else project_venv_python(repo_root)
    return shlex.quote(str(python_path))


def _run(command: list[str], repo_root: Path, description: str, *, env: dict[str, str] | None = None) -> None:
    completed = subprocess.run(
        command,
        cwd=str(repo_root),
        text=True,
        capture_output=True,
        check=False,
        env=subprocess_env(env),
    )
    if completed.returncode == 0:
        return
    details = completed.stderr.strip() or completed.stdout.strip() or "command failed"
    raise PythonRuntimeError(f"{description}: {details}")


def ensure_project_venv(repo_root: Path) -> Path:
    require_supported_python("Task QA bootstrap")

    requirements_file = requirements_path(repo_root)
    if not requirements_file.exists():
        raise PythonRuntimeError(f"Missing requirements file: {requirements_file}")

    venv_dir = project_venv_dir(repo_root)
    venv_python = project_venv_python(repo_root)
    venv_dir.parent.mkdir(parents=True, exist_ok=True)

    if not venv_python.exists():
        _run(
            [sys.executable, "-m", "venv", str(venv_dir)],
            repo_root,
            f"Cannot create virtualenv at {venv_dir}",
        )

    stamp_path = venv_dir / REQUIREMENTS_STAMP
    expected_digest = requirements_digest(requirements_file)
    current_digest = stamp_path.read_text(encoding="utf-8").strip() if stamp_path.exists() else None

    if current_digest != expected_digest:
        _run(
            [str(venv_python), "-m", "pip", "install", "-r", str(requirements_file)],
            repo_root,
            "Cannot install Python requirements for task QA",
            env={"PIP_DISABLE_PIP_VERSION_CHECK": "1"},
        )
        stamp_path.write_text(expected_digest + "\n", encoding="utf-8")

    return venv_python
