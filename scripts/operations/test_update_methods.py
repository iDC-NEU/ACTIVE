"""Check named update methods, script propagation, and optional C++ execution."""
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
METHODS = ("active", "deg", "deg_freshdiskann")


class UpdateMethodTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = self.root / "vectors"
        self.data.mkdir()
        rng = random.Random(123)
        for split, count in (("base", 200), ("query", 3)):
            for modality, dim in (("text", 32), ("loc", 2)):
                with (self.data / f"{split}_{modality}_emb.fvecs").open("wb") as stream:
                    for _ in range(count):
                        stream.write(struct.pack(f"<i{dim}f", dim,
                                                 *(rng.random() / 8 for _ in range(dim))))
        self.env = {k: v for k, v in os.environ.items() if k not in (
            "ACTIVE_ROOT", "PREPARED_DIR", "RUN_DIR", "LOG_DIR", "FULL_INDEX", "INSERT_INDEX",
            "BUILD_DIR", "BIN_DIR", "MODALITY1", "MODALITY2", "UPDATE_METHOD", "DRY_RUN",
            "ACTIVE_LOGGED_ENTRY", "ANGLE", "CL_1", "CL_2")}
        self.env.update(K="5", R="12", EF_BUILD="20", EF_UPDATE="20", THREADS="1",
                        ROUNDS="2", L="10", STATIC_L="10", SEARCH_TYPE="1")
        self.run_ok([sys.executable, "scripts/data_tools/prepare.py", str(self.data),
                     "--modality1", "text", "--modality2", "loc", "--k", "5",
                     "--rounds", "2", "--threads", "1"])

    def run_ok(self, command, env=None):
        result = subprocess.run(command, cwd=ROOT, env=env or self.env,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_named_methods_reach_build_and_update_programs(self):
        for method in METHODS:
            output = self.run_ok(["bash", "scripts/operations/run_all.sh", str(self.data),
                                  "--modality1", "text", "--modality2", "loc",
                                  "--update-method", method, "--dry-run"])
            self.assertEqual(output.count(f"--update-method {method}"), 4)
            self.assertEqual(output.count(f"--update-method {method} --angle 10"), 2)
        for value in ("2", "3", "8", "invalid"):
            result = subprocess.run(["bash", "scripts/run_pipeline.sh", str(self.data),
                                     "--update-method", value, "--dry-run"],
                                    cwd=ROOT, env=self.env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Invalid update method", result.stderr)

    def test_method_environment_override_and_artifact_paths(self):
        paths = []
        for method in METHODS:
            output = self.run_ok(
                ["bash", "-c", 'source "$1" "$2" --dry-run; printf "%s\\n" "$UPDATE_METHOD" "$RUN_DIR"',
                 "check", str(ROOT / "scripts/operations/common.sh"), str(self.data)],
                dict(self.env, UPDATE_METHOD=method))
            selected, path = output.splitlines()
            self.assertEqual(selected, method)
            paths.append(path)
        self.assertEqual(len(set(paths)), 3)
        output = self.run_ok(
            ["bash", "-c", 'source "$1" "$2" --update-method deg_freshdiskann --dry-run; '
             'printf "%s\\n" "$UPDATE_METHOD"', "check",
             str(ROOT / "scripts/operations/common.sh"), str(self.data)],
            dict(self.env, UPDATE_METHOD="deg"))
        self.assertEqual(output.strip(), "deg_freshdiskann")

    def test_cl_script_propagation_and_validation(self):
        output = self.run_ok(["bash", "scripts/operations/run_all.sh", str(self.data),
                              "--modality1", "text", "--modality2", "loc",
                              "--cl-1", "0.3", "--cl-2", "0.6", "--dry-run"])
        commands = [line for line in output.splitlines() if line.startswith("+ ")]
        deletion = [line for line in commands if '/update ' in line]
        insertion = [line for line in commands if '/insert ' in line]
        self.assertEqual(len(deletion), 1)
        self.assertEqual(len(insertion), 1)
        self.assertIn("--cl-1 0.3 --cl-2 0.6", deletion[0])
        self.assertNotIn("--cl-", insertion[0])
        output = self.run_ok(
            ["bash", "-c", 'source "$1" "$2" --cl-1 0.3 --dry-run; '
             'printf "%s %s\\n" "$CL_1" "$CL_2"', "check",
             str(ROOT / "scripts/operations/common.sh"), str(self.data)],
            dict(self.env, CL_1="0.2", CL_2="0.6"))
        self.assertEqual(output.strip(), "0.3 0.6")
        for first, second in (("0.7", "0.4"), ("1.1", "0.5"), ("0.7", "-0.1"),
                              ("nan", "0.5"), ("inf", "0.5"), ("abc", "0.5")):
            result = subprocess.run(
                ["bash", "scripts/run_pipeline.sh", str(self.data),
                 "--cl-1", first, "--cl-2", second, "--dry-run"],
                cwd=ROOT, env=self.env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("CL_2", result.stderr)

    def test_cl_defaults_and_retired_options(self):
        output = self.run_ok(
            ["bash", "-c", 'source "$1" "$2" --dry-run; printf "%s %s\\n" "$CL_1" "$CL_2"',
             "check", str(ROOT / "scripts/operations/common.sh"), str(self.data)])
        first, second = map(float, output.split())
        self.assertAlmostEqual(first, 1 / 3)
        self.assertEqual(second, 0.5)
        for option in ("--delta-1", "--delta-2"):
            result = subprocess.run(["bash", "scripts/run_pipeline.sh", str(self.data),
                                     option, "0.5", "--dry-run"], cwd=ROOT, env=self.env,
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unknown option", result.stderr)

    @unittest.skipUnless(os.environ.get("ACTIVE_TEST_BIN_DIR"),
                         "Set ACTIVE_TEST_BIN_DIR to run the compiled C++ integration check")
    def test_actual_cpp_multi_round_pipeline(self):
        binaries = Path(os.environ["ACTIVE_TEST_BIN_DIR"]).resolve()
        cases = [(method, "1") for method in METHODS]
        cases += [(method, "3") for method in ("deg", "deg_freshdiskann")]
        for method, threads in cases:
            label = method if threads == "1" else method + "-threads" + threads
            env = dict(self.env, AUTO_BUILD="0", BIN_DIR=str(binaries), THREADS=threads,
                       RUN_DIR=str(self.root / label / "artifacts"),
                       LOG_DIR=str(self.root / label / "logs"))
            angle = "20" if method == "active" else "17"
            output = self.run_ok(["bash", "scripts/run_pipeline.sh", str(self.data),
                                  "--modality1", "text", "--modality2", "loc",
                                  "--update-method", method, "--angle", angle], dict(env, ANGLE="25"))
            expected = "pruneopt: 1, Angle: 20" if method == "active" else "pruneopt: 0, Angle: unused"
            self.assertEqual(output.count(expected), 2)
            self.assertIn("Init Angle: " + angle, output)
            logs = self.root / label / "logs"
            report = json.loads((logs / "summary.json").read_text())
            self.assertFalse(report["warnings"], report["warnings"])
            for stage in ("insert", "delete"):
                self.assertEqual((logs / f"{stage}.log").read_text().count(
                    "Update method " + method), 2)
        build = [str(binaries / "build_index"), str(self.data / "base_text_emb.fvecs"),
                 str(self.data / "base_loc_emb.fvecs"), str(self.root / "default.index"),
                 "20", "12", "1", "1", "1"]
        self.assertIn("pruneopt: 1, Angle: 10", self.run_ok(build))
        for options in (["--angle", "17"], ["--angle", "-1"], ["--angle", "20junk"], ["--angle", "2147483648"],
                        ["--update-method", "unknown"], ["--pruneopt", "0"]):
            result = subprocess.run(build + options, cwd=ROOT, env=self.env,
                                    capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
        # Check the default method for positional arguments.
        prep = self.data / "prepared"
        args = [str(binaries / "insert"),
                str(self.root / "active/artifacts/insert_initial.index"),
                str(self.data / "base_text_emb.fvecs"), str(self.data / "base_loc_emb.fvecs"),
                *(str(prep / f"insert/traces/round_{i:02d}_trace.bin") for i in range(2)),
                *(str(prep / f"insert/gt/round_{i:02d}.ivecs") for i in range(3)),
                "20", "12", "1", "0", "10", "5", "10",
                str(prep / "query_alpha.fvecs"),
                str(self.data / "query_text_emb.fvecs"), str(self.data / "query_loc_emb.fvecs")]
        self.assertEqual(self.run_ok(args).count("Update method active"), 2)
        delete_args = [str(binaries / "update"), str(self.root / "active/artifacts/full.index"),
                       str(self.data / "base_text_emb.fvecs"), str(self.data / "base_loc_emb.fvecs"),
                       *(str(prep / f"delete/traces/round_{i:02d}_trace.bin") for i in range(2)),
                       *(str(prep / f"delete/gt/round_{i:02d}.ivecs") for i in range(3)),
                       "20", "12", "1", "1", "10", "5", "10",
                       str(prep / "query_alpha.fvecs"),
                       str(self.data / "query_text_emb.fvecs"), str(self.data / "query_loc_emb.fvecs")]
        default_output = self.run_ok(delete_args)
        self.assertEqual(default_output.count("Delta_1 0.666667, Delta_2 0.5"), 2)
        self.assertEqual(default_output.count("CL_1 0.333333, CL_2 0.5"), 1)
        for options in (["--cl-1", "0.3", "--update-method", "active", "--cl-2", "0.6"],
                        ["--cl-2", "0.6", "--cl-1", "0.3", "--update-method", "active"]):
            output = self.run_ok(delete_args + options)
            self.assertEqual(output.count("Delta_1 0.7, Delta_2 0.4"), 2)
            self.assertIn("CL_1 0.3, CL_2 0.6", output)
        for options in (["--cl-1", "nan"], ["--cl-2", "0.2"],
                        ["--cl-1", "0.7junk"], ["--cl-2", "-1"]):
            result = subprocess.run(delete_args + options, cwd=ROOT, env=self.env,
                                    capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
        for value in ("2", "3", "8"):
            result = subprocess.run(args + ["--update-method", value], cwd=ROOT,
                                    env=self.env, capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Expected update method", result.stderr)


if __name__ == "__main__":
    unittest.main()
