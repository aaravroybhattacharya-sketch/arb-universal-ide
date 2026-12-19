"""Automatic Python runtime and dependency management for ARB Universal IDE.

The generated project's requirements.txt is authoritative when present. If it is
absent, imports in the generated Python files are inspected as a fallback.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence

IMPORT_TO_DISTRIBUTION = {
    "PIL": "Pillow",
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "yaml": "PyYAML",
    "bs4": "beautifulsoup4",
    "dotenv": "python-dotenv",
    "serial": "pyserial",
    "fitz": "PyMuPDF",
    "Crypto": "pycryptodome",
    "attr": "attrs",
    "dateutil": "python-dateutil",
    "gi": "PyGObject",
    "wx": "wxPython",
    "OpenGL": "PyOpenGL",
    "pydantic_core": "pydantic-core",
}

IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    "site-packages",
    "dist",
    "build",
}


class DependencyInstallationError(RuntimeError):
    """Raised when Python cannot be found or pip cannot install dependencies."""


def resolve_python_command() -> list[str]:
    """Return a command that launches a real Python 3.9+ interpreter.

    In a normal Python run, the current interpreter is used. In a PyInstaller
    executable, sys.executable points to ARB itself, so ARB must find a separate
    system interpreter to run generated scripts and pip.
    """
    if not getattr(sys, "frozen", False):
        return [sys.executable]

    configured = os.environ.get("ARB_PYTHON_EXECUTABLE", "").strip().strip('"')
    candidates: list[list[str]] = []
    if configured:
        candidates.append([configured])

    if os.name == "nt":
        py_launcher = shutil.which("py")
        if py_launcher:
            candidates.append([py_launcher, "-3"])

    for executable_name in (("python", "python3") if os.name == "nt" else ("python3", "python")):
        executable = shutil.which(executable_name)
        if executable:
            candidates.append([executable])

    checked = set()
    for command in candidates:
        command_key = tuple(command)
        if command_key in checked:
            continue
        checked.add(command_key)
        try:
            result = subprocess.run(
                command + ["--version"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue

        version_text = (result.stdout or result.stderr or "").strip()
        match = re.search(r"Python\s+(\d+)\.(\d+)", version_text)
        if result.returncode == 0 and match:
            version = (int(match.group(1)), int(match.group(2)))
            if version >= (3, 9):
                return command

    raise DependencyInstallationError(
        "ARB is running as a Windows/macOS/Linux application, but no separate "
        "Python 3.9 or later interpreter was found for running generated Python "
        "projects. Install Python 3.9+ and restart ARB, or set the "
        "ARB_PYTHON_EXECUTABLE environment variable to the interpreter path."
    )


def _top_level_local_modules(generated_files: dict[str, str]) -> set[str]:
    local_modules: set[str] = set()
    for relative_path in generated_files:
        normalized = relative_path.replace("\\", "/").strip("/")
        if not normalized:
            continue
        parts = normalized.split("/")
        first = parts[0]
        if len(parts) == 1 and first.endswith(".py"):
            local_modules.add(first[:-3])
        elif len(parts) > 1:
            local_modules.add(first)
    return local_modules


def _query_installed_modules(
    module_names: list[str],
    python_command: Sequence[str],
) -> set[str]:
    """Check imports using the interpreter that will run the generated code."""
    if not module_names:
        return set()

    check_script = """
import importlib.util
import json
import sys

availability = {}
for module_name in json.loads(sys.argv[1]):
    try:
        availability[module_name] = importlib.util.find_spec(module_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        availability[module_name] = False
print(json.dumps(availability))
"""
    try:
        result = subprocess.run(
            list(python_command) + ["-c", check_script, json.dumps(module_names)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise DependencyInstallationError(
            "Could not check installed packages with the selected Python interpreter: "
            + str(error)
        ) from error

    if result.returncode != 0:
        raise DependencyInstallationError(
            "Could not inspect packages in the selected Python interpreter.\n"
            + (result.stderr or result.stdout or "")
        )

    try:
        availability = json.loads(result.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError) as error:
        raise DependencyInstallationError(
            "The selected Python interpreter returned an invalid package-check response."
        ) from error

    return {
        name for name, is_available in availability.items() if is_available
    }


def discover_missing_packages(
    generated_files: dict[str, str],
    python_command: Sequence[str] | None = None,
) -> list[str]:
    """Return missing PyPI distributions inferred from generated Python imports."""
    python_command = list(python_command or resolve_python_command())
    standard_library = getattr(sys, "stdlib_module_names", set())
    local_modules = _top_level_local_modules(generated_files)
    imported_modules: set[str] = set()

    for filename, source in generated_files.items():
        if not filename.lower().endswith(".py"):
            continue

        try:
            syntax_tree = ast.parse(source, filename=filename)
        except (SyntaxError, ValueError, TypeError):
            # The syntax error will be reported when the generated script runs.
            continue

        for node in ast.walk(syntax_tree):
            if isinstance(node, ast.Import):
                imported_modules.update(
                    alias.name.split(".", 1)[0]
                    for alias in node.names
                )
            elif (
                isinstance(node, ast.ImportFrom)
                and node.level == 0
                and node.module
            ):
                imported_modules.add(node.module.split(".", 1)[0])

    candidates = sorted(
        module_name
        for module_name in imported_modules
        if module_name
        and module_name not in standard_library
        and module_name not in sys.builtin_module_names
        and module_name not in local_modules
    )

    installed_modules = _query_installed_modules(candidates, python_command)
    missing = {
        IMPORT_TO_DISTRIBUTION.get(module_name, module_name)
        for module_name in candidates
        if module_name not in installed_modules
    }
    return sorted(missing, key=str.casefold)


def _requirements_file(workspace_directory: str) -> str | None:
    candidate = os.path.join(workspace_directory, "requirements.txt")
    return candidate if os.path.isfile(candidate) else None


def install_project_dependencies(
    workspace_directory: str,
    generated_files: dict[str, str],
    output_callback: Callable[[str], None] | None = None,
    timeout_seconds: int = 300,
    python_command: Sequence[str] | None = None,
) -> dict[str, object]:
    """Install requirements.txt or imports detected in generated Python files.

    Uses the same external interpreter that ARB will use to execute the generated
    Python entry file. Raises DependencyInstallationError on pip failure so ARB
    does not attempt to launch a project with missing dependencies.
    """
    workspace_directory = os.path.abspath(workspace_directory)
    python_command = list(python_command or resolve_python_command())
    requirements_path = _requirements_file(workspace_directory)

    command = python_command + [
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-input",
    ]

    if requirements_path:
        command.extend(["-r", requirements_path])
        package_description = "requirements.txt"
        package_list: list[str] = []
    else:
        package_list = discover_missing_packages(
            generated_files,
            python_command=python_command,
        )
        if not package_list:
            message = "No missing third-party Python dependencies detected.\n"
            if output_callback:
                output_callback(message)
            return {
                "installed": [],
                "output": message,
                "skipped": True,
            }
        command.extend(package_list)
        package_description = ", ".join(package_list)

    start_message = "Installing Python dependencies: " + package_description + "\n"
    if output_callback:
        output_callback(start_message)

    try:
        result = subprocess.run(
            command,
            cwd=workspace_directory,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        details = error.stderr or error.stdout or ""
        raise DependencyInstallationError(
            "Dependency installation timed out after "
            + str(timeout_seconds)
            + " seconds.\n"
            + str(details)
        ) from error
    except OSError as error:
        raise DependencyInstallationError(
            "Could not start pip with the selected Python interpreter: " + str(error)
        ) from error

    output = "\n".join(
        part.strip()
        for part in (result.stdout, result.stderr)
        if part and part.strip()
    )

    if output and output_callback:
        output_callback(output + "\n")

    if result.returncode != 0:
        raise DependencyInstallationError(
            "pip returned exit code "
            + str(result.returncode)
            + ". The generated program was not started.\n"
            + (output or "pip did not provide additional error details.")
        )

    success_message = "Python dependencies are ready.\n"
    if output_callback:
        output_callback(success_message)

    return {
        "installed": package_list,
        "output": output,
        "skipped": False,
    }
