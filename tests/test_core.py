from unittest.mock import Mock

import pytest

import dependency_manager


def extract_code_block(llm_output: str) -> str:
    """Strip a single Markdown code fence from model output."""
    if "```" not in llm_output:
        return llm_output.strip()
    lines = llm_output.strip().splitlines()
    code_lines = [line for line in lines if not line.strip().startswith("```")]
    return "\n".join(code_lines).strip()


def test_extract_code_block_strips_markdown():
    raw = "```python\nprint('Hello ARB')\n```"
    assert extract_code_block(raw) == "print('Hello ARB')"


def test_extract_code_block_handles_plain_text():
    raw = "print('Hello ARB')"
    assert extract_code_block(raw) == "print('Hello ARB')"


def test_import_aliases_are_mapped_to_pypi_distribution_names(monkeypatch):
    monkeypatch.setattr(
        dependency_manager,
        "_query_installed_modules",
        lambda module_names, python_command: set(),
    )

    source = """
import PIL
import cv2
from sklearn.model_selection import train_test_split
import yaml, bs4
"""

    packages = dependency_manager.discover_missing_packages(
        {"main.py": source},
        python_command=["python"],
    )

    assert packages == [
        "beautifulsoup4",
        "opencv-python",
        "Pillow",
        "PyYAML",
        "scikit-learn",
    ]


def test_standard_library_and_project_local_modules_are_ignored(monkeypatch):
    source = """
import os
import json
import project_helper
from . import local_module
"""

    packages = dependency_manager.discover_missing_packages(
        {
            "main.py": source,
            "project_helper.py": "VALUE = 1",
        },
        python_command=["python"],
    )

    assert packages == []


def test_requirements_file_is_used_as_source_of_truth(tmp_path, monkeypatch):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("requests==2.32.0\n", encoding="utf-8")
    mocked_run = Mock(
        return_value=Mock(returncode=0, stdout="Successfully installed requests", stderr="")
    )
    monkeypatch.setattr(dependency_manager.subprocess, "run", mocked_run)

    result = dependency_manager.install_project_dependencies(
        str(tmp_path),
        {"main.py": "import requests\n"},
    )

    command = mocked_run.call_args.args[0]
    assert command[-2:] == ["-r", str(requirements)]
    assert result["skipped"] is False


def test_no_missing_imports_skips_pip(tmp_path, monkeypatch):
    mocked_run = Mock()
    monkeypatch.setattr(dependency_manager.subprocess, "run", mocked_run)

    result = dependency_manager.install_project_dependencies(
        str(tmp_path),
        {"main.py": "import os\nprint('hello')\n"},
    )

    assert result["skipped"] is True
    mocked_run.assert_not_called()


def test_pip_failure_raises_and_includes_installer_output(tmp_path, monkeypatch):
    mocked_run = Mock(
        return_value=Mock(returncode=1, stdout="", stderr="No matching distribution found")
    )
    monkeypatch.setattr(dependency_manager.subprocess, "run", mocked_run)
    monkeypatch.setattr(
        dependency_manager,
        "_query_installed_modules",
        lambda module_names, python_command: set(),
    )

    with pytest.raises(dependency_manager.DependencyInstallationError) as error:
        dependency_manager.install_project_dependencies(
            str(tmp_path),
            {"main.py": "import made_up_dependency\n"},
            python_command=["python"],
        )

    assert "No matching distribution found" in str(error.value)
    assert "exit code 1" in str(error.value)
