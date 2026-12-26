"""Regression checks for safe index reuse."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class IndexStateTest(unittest.TestCase):
    def test_matching_and_changed_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            graph, first, second = [root / x for x in ("full.index", "first.fvecs", "second.fvecs")]
            for path in (graph, first, second):
                path.write_bytes(b"test")
            def run(action, a=first, b=second, r="40", method="active", angle="10"):
                return subprocess.run([sys.executable, str(Path(__file__).with_name("index_state.py")),
                                       action, str(graph), str(a), str(b), "200", r,
                                       "--update-method", method, "--angle", angle],
                                      capture_output=True, text=True)
            self.assertNotEqual(run("check").returncode, 0)
            self.assertEqual(run("record").returncode, 0)
            self.assertEqual(run("check").returncode, 0)
            self.assertNotEqual(run("check", second, first).returncode, 0)
            self.assertNotEqual(run("check", r="41").returncode, 0)
            self.assertNotEqual(run("check", angle="20").returncode, 0)
            self.assertNotEqual(run("check", method="deg").returncode, 0)
            self.assertEqual(run("record", method="deg").returncode, 0)
            self.assertEqual(run("check", method="deg_freshdiskann", angle="20").returncode, 0)
            self.assertNotEqual(run("check").returncode, 0)
            self.assertEqual(run("record").returncode, 0)
            first.write_bytes(b"modified source")
            self.assertNotEqual(run("check").returncode, 0)
            self.assertEqual(graph.read_bytes(), b"test")


if __name__ == "__main__":
    unittest.main()
