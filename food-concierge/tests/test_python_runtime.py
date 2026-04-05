from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


def load_python_runtime_module():
    root = Path(__file__).resolve().parents[2]
    module_path = root / "scripts" / "python_runtime.py"
    spec = importlib.util.spec_from_file_location("python_runtime", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


python_runtime = load_python_runtime_module()


class PythonRuntimeTests(unittest.TestCase):
    def test_subprocess_env_disables_bytecode(self):
        env = python_runtime.subprocess_env({"EXTRA_FLAG": "1"})

        self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")
        self.assertEqual(env["EXTRA_FLAG"], "1")

    def test_ensure_project_venv_reuses_existing_matching_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            requirements = repo_root / "food-concierge" / "requirements.txt"
            requirements.parent.mkdir(parents=True)
            requirements.write_text("pytest==8.1.0\n", encoding="utf-8")

            venv_python = python_runtime.project_venv_python(repo_root)
            venv_python.parent.mkdir(parents=True)
            venv_python.write_text("", encoding="utf-8")
            os.chmod(venv_python, 0o755)

            stamp_path = python_runtime.project_venv_dir(repo_root) / python_runtime.REQUIREMENTS_STAMP
            stamp_path.write_text(python_runtime.requirements_digest(requirements) + "\n", encoding="utf-8")

            with mock.patch.object(python_runtime.subprocess, "run") as run_mock:
                resolved = python_runtime.ensure_project_venv(repo_root)

        self.assertEqual(resolved, venv_python)
        run_mock.assert_not_called()
