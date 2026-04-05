#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import python_runtime


def main() -> int:
    repo_root = SCRIPT_DIR.parent
    python_runtime.require_supported_python("Python bootstrap")
    venv_python = python_runtime.ensure_project_venv(repo_root)
    print(
        json.dumps(
            {
                "status": "ok",
                "interpreter": sys.executable,
                "venvPython": str(venv_python),
                "requirements": str(python_runtime.requirements_path(repo_root)),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
