"""End-to-end checks against an independent scalar Euclidean oracle."""
import hashlib
import json
import math
import os
import shutil
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import prepare


def write_fvecs(path, rows):
    with path.open("wb") as out:
        for row in rows:
            out.write(struct.pack(f"<i{len(row)}f", len(row), *row))


def read_ivecs(path):
    rows = []
    with path.open("rb") as stream:
        while header := stream.read(4):
            k, = struct.unpack("<i", header)
            rows.append(list(struct.unpack(f"<{k}i", stream.read(k * 4))))
    return rows


class PipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = prepare.build_backend()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        # Different modality dimensions, deliberate equal-distance ties, and a
        # pair where mixing squared distances REVERSES the Euclidean ranking.
        self.b1 = [(0., 0.), (1., 2.)] + [(10. + i, float(i % 3)) for i in range(198)]
        self.b2 = [(4., 0., 0.), (1., 2., 0.)] + [(10. + i, 0., 1.) for i in range(198)]
        self.b1[8], self.b2[8] = self.b1[7], self.b2[7]
        self.q1 = [(0., 0.), (30., 1.), (90., 0.)]
        self.q2 = [(0., 0., 0.), (32., 0., 1.), (95., 0., 2.)]
        for name, rows in zip(prepare.NAMES, (self.b1, self.b2, self.q1, self.q2)):
            write_fvecs(self.root / name, rows)

    def run_pipeline(self, name="out", *extra, success=True):
        result = subprocess.run([sys.executable, str(prepare.HERE / "prepare.py"), str(self.root),
                                 "--output", str(self.root / name), "--backend", str(self.backend),
                                 "--k", "5", *extra], capture_output=True, text=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return self.root / name

    def check_all_states(self, out):
        manifest = json.loads((out / "manifest.json").read_text())
        alpha_bytes = (out / "query_alpha.fvecs").read_bytes()
        alphas = []
        for dim, value in struct.iter_unpack("<if", alpha_bytes):
            self.assertEqual(dim, 1)
            alphas.append(value)
        names = list(manifest["inputs"])
        for name in names[:2]:
            self.assertEqual((out / "base_for_insert" / name).read_bytes(),
                             (self.root / name).read_bytes()[:100 * manifest["inputs"][name]["record_bytes"]])
            copy = out / "base_for_long_term" / name
            original = out / "base_for_insert" / name
            self.assertEqual(copy.read_bytes(), original.read_bytes())
            self.assertFalse(copy.samefile(original))
        self.assertEqual(manifest["long_term_rounds"], 50)
        self.assertEqual(manifest["base_for_long_term_range"], [0, 100])
        jobs = [manifest["static_gt"]]
        for mode, experiment in manifest["experiments"].items():
            rounds = 50 if mode == "long_term" else 10
            self.assertEqual(len(experiment["traces"]), rounds)
            self.assertEqual(len(experiment["states"]), rounds + 1)
            active = set(range(200 if mode == "delete" else 100))
            for r, trace in enumerate(experiment["traces"]):
                size = 5 if mode == "long_term" else 3
                integers = struct.unpack(f"<{size}i", (out / trace["file"]).read_bytes())
                self.assertEqual(integers[0], 2)
                self.assertEqual(active, set(range(*experiment["states"][r]["active_range"])))
                if mode != "insert":
                    self.assertEqual(integers[1:3], (2*r, 2*r + 1))
                    active.difference_update(integers[1:3])
                if mode != "delete":
                    self.assertEqual(integers[-2:], (100 + 2*r, 101 + 2*r))
                    self.assertTrue(set(integers[-2:]).isdisjoint(active))
                    active.update(integers[-2:])
                self.assertEqual(active, set(range(*experiment["states"][r + 1]["active_range"])))
            jobs.extend(experiment["states"])
        self.assertEqual(len(jobs), 74)
        for job in jobs:
            rows = read_ivecs(out / job["file"])
            self.assertEqual(len(rows), len(self.q1))
            begin, end = job["active_range"]
            for qi, actual in enumerate(rows):
                a = alphas[qi]
                expected = sorted(range(begin, end), key=lambda j: (
                    a * math.dist(self.q1[qi], self.b1[j]) +
                    (1-a) * math.dist(self.q2[qi], self.b2[j]), j))[:5]
                self.assertEqual(actual, expected, (job["file"], qi))
        for path, entry in manifest["outputs"].items():
            self.assertEqual(hashlib.sha256((out / path).read_bytes()).hexdigest(), entry["sha256"])

    def test_sqrt_and_every_update_state(self):
        out = self.run_pipeline("out", "--alpha-min", "0.5", "--alpha-max", "0.5")
        self.check_all_states(out)
        self.assertEqual(read_ivecs(out / "static_gt.ivecs")[0][:2], [0, 1])
        # A squared-distance implementation incorrectly ranks ID 1 before ID 0.

    def test_random_alpha_and_thread_reproducibility(self):
        first = self.run_pipeline("one", "--threads", "1")
        second = self.run_pipeline("three", "--threads", "3")
        self.check_all_states(first)
        self.assertEqual(json.loads((first / "manifest.json").read_text())["outputs"],
                         json.loads((second / "manifest.json").read_text())["outputs"])

    def test_invalid_inputs_and_existing_output(self):
        for flag, value in (("--rounds", "100"), ("--k", "201"), ("--alpha-min", "2"),
                            ("--update-rate", "0.001"), ("--update-rate", "nan")):
            self.run_pipeline("bad", flag, value, success=False)
            self.assertFalse((self.root / "bad").exists())
        (self.root / "exists").mkdir()
        self.run_pipeline("exists", success=False)
        write_fvecs(self.root / prepare.NAMES[1], self.b2[:-1])
        self.run_pipeline("mismatch", success=False)
        self.assertFalse((self.root / "mismatch").exists())

    def test_custom_modalities_and_pipeline_reuse(self):
        custom = ("base_text_emb.fvecs", "base_loc_emb.fvecs",
                  "query_text_emb.fvecs", "query_loc_emb.fvecs")
        # Read before replacing names that overlap with the default pair.
        originals = [(self.root / name).read_bytes() for name in prepare.NAMES]
        for name, data in zip(custom, originals):
            (self.root / name).write_bytes(data)
        out = self.run_pipeline("custom", "--modality1", "text", "--modality2", "loc")
        self.check_all_states(out)
        manifest = json.loads((out / "manifest.json").read_text())
        self.assertEqual(manifest["modalities"], ["text", "loc"])
        self.assertEqual(manifest["distance"], "alpha * L2(text) + (1-alpha) * L2(loc)")
        preview = subprocess.run(
            ["bash", str(prepare.HERE.parent / "operations/run_all.sh"), str(self.root),
             "--modality1", "text", "--modality2", "loc", "--dry-run"],
            env=dict(os.environ, PREPARED_DIR=str(out), K="5", THREADS="1"),
            capture_output=True, text=True)
        self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
        self.assertIn(str(out / "base_for_insert/base_text_emb.fvecs"), preview.stdout)
        self.assertIn(str(out / "base_for_insert/base_loc_emb.fvecs"), preview.stdout)
        self.assertIn(str(self.root / "query_loc_emb.fvecs"), preview.stdout)
        self.assertNotIn("base_img_emb.fvecs", preview.stdout)
        # Exercise shell parsing, logging re-entry and prepared-data validation,
        # replacing expensive index experiments with a checked stub.
        scripts = self.root / "scripts"
        (scripts / "operations").mkdir(parents=True)
        source = prepare.HERE.parent
        shutil.copyfile(source / "run_pipeline.sh", scripts / "run_pipeline.sh")
        shutil.copyfile(source / "operations/common.sh", scripts / "operations/common.sh")
        (scripts / "operations/run_all.sh").write_text(
            '[[ "$MODALITY1" == text && "$MODALITY2" == loc ]] || exit 1\n'
            'echo "CUSTOM_RUN_OK"\n')
        env = dict(os.environ, PREPARED_DIR=str(out), K="5", THREADS="1")
        def pipeline(label, first="text", second="loc"):
            return subprocess.run(["bash", str(scripts / "run_pipeline.sh"), str(self.root),
                                   "--modality1", first, "--modality2", second],
                                  env=dict(env, LOG_DIR=str(self.root / label)),
                                  capture_output=True, text=True)
        result = pipeline("logs")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Prepared data verified", result.stdout)
        self.assertIn("CUSTOM_RUN_OK", result.stdout)
        env["LONG_TERM_ROUNDS"] = "51"
        result = pipeline("ignore-long-term-rounds")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Prepared data verified", result.stdout)
        self.assertIn("CUSTOM_RUN_OK", result.stdout)
        preview = subprocess.run(
            ["bash", str(scripts / "run_pipeline.sh"), str(self.root),
             "--modality1", "text", "--modality2", "loc", "--dry-run"],
            env=env, capture_output=True, text=True)
        self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
        self.assertIn("--long-term-rounds 0", preview.stdout)
        del env["LONG_TERM_ROUNDS"]
        result = pipeline("wrong-order", "loc", "text")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("modality order", result.stdout + result.stderr)
        self.run_pipeline("same", "--modality1", "text", "--modality2", "text", success=False)
        self.run_pipeline("invalid", "--modality1", "video", success=False)

    def test_nonintegral_update_batch(self):
        write_fvecs(self.root / prepare.NAMES[0], self.b1 + [(50., 1.)])
        write_fvecs(self.root / prepare.NAMES[1], self.b2 + [(50., 1., 0.)])
        out = self.run_pipeline("fractional")
        manifest = json.loads((out / "manifest.json").read_text())
        self.assertEqual(manifest["inputs"][prepare.NAMES[0]]["count"], 201)
        self.assertEqual(manifest["batch_size"], 2)
        self.assertEqual(manifest["batch_rounding"], "truncate_float_product")
        for mode in ("delete", "insert"):
            for trace in manifest["experiments"][mode]["traces"]:
                self.assertEqual(struct.unpack("<i", (out / trace["file"]).read_bytes()[:4])[0], 2)
        self.assertEqual(manifest["experiments"]["delete"]["states"][-1]["active_range"], [20, 201])

        self.assertEqual(manifest["experiments"]["long_term"]["states"][-1]["active_range"], [100, 200])

    def test_delete_only_prepares_ninety_rounds(self):
        out = self.run_pipeline("delete-only", "--delete-only", "--rounds", "90")
        manifest = json.loads((out / "manifest.json").read_text())
        self.assertEqual(set(manifest["experiments"]), {"delete"})
        self.assertEqual(manifest["long_term_rounds"], 0)
        self.assertNotIn("static_gt", manifest)
        delete = manifest["experiments"]["delete"]
        self.assertEqual(delete["id_flag"], 1)
        self.assertEqual(len(delete["traces"]), 90)
        self.assertEqual(len(delete["states"]), 91)
        self.assertEqual(delete["states"][-1]["active_range"], [180, 200])
        self.assertEqual(len(list(out.rglob("*.ivecs"))), 91)
        self.assertEqual(len(list(out.rglob("*_trace.bin"))), 90)
        self.assertFalse((out / "base_for_insert").exists())
        for row in read_ivecs(out / "delete/gt/round_90.ivecs"):
            self.assertTrue(all(180 <= index < 200 for index in row))

    def test_sliding_round_options(self):
        out = self.run_pipeline("short", "--long-term-rounds", "3")
        self.assertEqual(len(list((out / "long_term/gt").glob("*.ivecs"))), 4)
        self.assertEqual(len(list((out / "insert/gt").glob("*.ivecs"))), 11)
        disabled = self.run_pipeline("off", "--long-term-rounds", "0")
        self.assertFalse((disabled / "long_term").exists())
        self.assertFalse((disabled / "base_for_long_term").exists())
        self.assertEqual(len(list(disabled.rglob("*.ivecs"))), 23)
        for rounds in ("-1", "51"):
            self.run_pipeline("bad", "--long-term-rounds", rounds, success=False)

    def test_float_product_truncation(self):
        out = self.run_pipeline("truncate", "--rounds", "1", "--update-rate", "0.29", "--long-term-rounds", "1")
        manifest = json.loads((out / "manifest.json").read_text())
        # Binary floating-point multiplication is truncated as in C++ int.
        self.assertEqual(manifest["batch_size"], int(200 * 0.29))
        self.assertEqual(manifest["batch_size"], 57)

    def test_dataset_artifact_paths_do_not_collide(self):
        common = prepare.HERE.parent / "operations/common.sh"
        project = self.root / "project"
        values = []
        for name, modalities in (("caselaw", ("text", "loc")), ("laion", ("img", "text"))):
            dataset = project / "datasets" / name / "data/prepared"
            dataset.mkdir(parents=True)
            env = {k: v for k, v in os.environ.items()
                   if k not in ("RUN_DIR", "LOG_DIR", "FULL_INDEX", "INSERT_INDEX", "MODALITY1", "MODALITY2")}
            result = subprocess.run(
                ["bash", "-c", 'source "$1" "$2" --modality1 "$3" --modality2 "$4" --dry-run; '
                 'printf "%s\\n" "$RUN_DIR" "$LOG_DIR" "$FULL_INDEX"',
                 "check", str(common), str(dataset), *modalities],
                env=dict(env, ACTIVE_ROOT=str(project)), capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            paths = result.stdout.splitlines()
            self.assertEqual(len(paths), 3)
            self.assertIn(f"/{name}/data/prepared", paths[0])
            values.append(paths)
        for index in range(3):
            self.assertNotEqual(values[0][index], values[1][index])

    def test_external_same_name_paths_and_prepared_alias(self):
        common = prepare.HERE.parent / "operations/common.sh"
        paths = []
        for parent in ("a", "b"):
            dataset = self.root / parent / "prepared"
            dataset.mkdir(parents=True)
            env = {k: v for k, v in os.environ.items()
                   if k not in ("RUN_DIR", "LOG_DIR", "FULL_INDEX", "INSERT_INDEX", "PREPARED_DIR")}
            result = subprocess.run(
                ["bash", "-c", 'source "$1" "$2" --dry-run; printf "%s\\n" "$RUN_DIR"',
                 "check", str(common), str(dataset)], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            paths.append(result.stdout.strip())
        self.assertNotEqual(*paths)
        alias = self.root / "input-alias"
        alias.symlink_to(self.root, target_is_directory=True)
        result = subprocess.run(
            ["bash", "-c", 'source "$1" "$2" --dry-run', "check", str(common), str(self.root)],
            env=dict(os.environ, PREPARED_DIR=str(alias)), capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must differ", result.stderr)

    def test_corrupted_fvecs(self):
        path = self.root / prepare.NAMES[0]
        with path.open("ab") as stream:
            stream.write(b"x")
        self.run_pipeline("broken", success=False)
        self.assertFalse((self.root / "broken").exists())


if __name__ == "__main__":
    unittest.main()
