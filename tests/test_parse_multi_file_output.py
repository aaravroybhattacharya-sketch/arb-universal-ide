import ast
import pathlib
import re
import unittest


def load_parse_multi_file_output():
    src = (pathlib.Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn_node = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "parse_multi_file_output"
    )
    mod = ast.Module(body=[fn_node], type_ignores=[])
    ns = {"re": re}
    exec(compile(mod, "app.py", "exec"), ns)
    return ns["parse_multi_file_output"]


class TestParseMultiFileOutput(unittest.TestCase):
    def test_preserves_inline_triple_backticks_in_content(self):
        parse_fn = load_parse_multi_file_output()
        raw = '```python\nexample = """\n```\n"""\nprint(example)\n```'
        files = parse_fn(raw, "main.py")
        self.assertIn("main.py", files)
        self.assertIn("```", files["main.py"])
        self.assertNotIn("```python", files["main.py"])


if __name__ == "__main__":
    unittest.main()
