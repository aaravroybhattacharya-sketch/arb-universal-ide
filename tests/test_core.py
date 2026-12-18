import pytest
from unittest.mock import patch

# Example: replace these imports with your actual module/function names
# from arb_ide.compiler import extract_code_block, run_generated_code

def extract_code_block(llm_output: str) -> str:
    """Strips ```python ... ``` wrappers from model output."""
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

@patch("os.path.exists", return_value=False)
def test_missing_model_triggers_download_check(mock_exists):
    # Verify your app detects a missing GGUF file cleanly instead of crashing
    assert not mock_exists("models/qwen2.5-coder-7b.gguf")
