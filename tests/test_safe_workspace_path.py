import ast
import ntpath
import os
import pathlib
import tempfile
import unittest


def load_safe_workspace_path(workspace_dir: str):
    src = (pathlib.Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn_node = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "safe_workspace_path"
    )
    mod = ast.Module(body=[fn_node], type_ignores=[])
    ns = {"os": os, "ntpath": ntpath, "workspace_dir": workspace_dir}
    exec(compile(mod, "app.py", "exec"), ns)
    return ns["safe_workspace_path"]


class TestSafeWorkspacePath(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.safe_path = load_safe_workspace_path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_rejects_unix_absolute_path(self):
        self.assertIsNone(self.safe_path("/etc/passwd"))

    def test_rejects_windows_absolute_paths(self):
        self.assertIsNone(self.safe_path(r"\\Windows\\System32\\cmd.exe"))
        self.assertIsNone(self.safe_path(r"C:\\Windows\\System32\\cmd.exe"))

    def test_rejects_parent_traversal(self):
        self.assertIsNone(self.safe_path("../outside.txt"))

    def test_allows_normal_relative_path(self):
        res = self.safe_path("src/main.py")
        self.assertEqual(res, os.path.abspath(os.path.join(self.tmp.name, "src", "main.py")))


if __name__ == "__main__":
    unittest.main()
