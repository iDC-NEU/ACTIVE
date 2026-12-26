"""Small-fixture checks for pairing, disjoint sampling, and shard discovery."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import download


class SamplingTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.raw = self.root / "raw"
        self.ids = {}
        offset = 0
        for shard, count in ((0, 5), (2, 9), (10, 3)):
            for modality, shift in (("img", 0), ("text", 100)):
                folder = self.raw / (modality + "_emb")
                folder.mkdir(parents=True, exist_ok=True)
                values = np.repeat((np.arange(offset, offset + count) + shift)[:, None], 512, axis=1)
                np.save(folder / f"{modality}_emb_{shard}.npy", values.astype(np.float16))
            offset += count

    def run_sample(self, folder, base=10, query=3, success=True):
        out = self.root / folder
        p = subprocess.run([sys.executable, str(Path(__file__).with_name("sample.py")),
                            "--raw-dir", str(self.raw), "--output-dir", str(out),
                            "--base-count", str(base), "--query-count", str(query),
                            "--batch-size", "2"], capture_output=True, text=True)
        self.assertEqual(p.returncode == 0, success, p.stdout + p.stderr)
        return out

    def check_pairs(self, out, base, query):
        selected = {}
        for split, count in (("base", base), ("query", query)):
            ids = np.fromfile(out / "metadata" / f"{split}_original_ids.u64", dtype="<u8")
            self.assertEqual(len(ids), count)
            self.assertEqual(len(np.unique(ids)), count)
            self.assertTrue(np.all(ids < 17))
            selected[split] = set(ids.tolist())
            for modality, shift in (("img", 0), ("text", 100)):
                records = np.fromfile(out / f"{split}_{modality}_emb.fvecs", dtype="<f4").reshape(count, 513)
                np.testing.assert_array_equal(records.view("<i4")[:, 0], np.full(count, 512))
                np.testing.assert_array_equal(records[:, 1:], np.repeat((ids + shift)[:, None], 512, axis=1))
        self.assertFalse(selected["base"] & selected["query"])
        manifest = json.loads((out / "metadata/sampling_manifest.json").read_text())
        self.assertEqual([s["id"] for s in manifest["shards"]], [0, 2, 10])
        return selected

    def test_pairing_and_reproducibility(self):
        a = self.run_sample("a")
        b = self.run_sample("b")
        self.check_pairs(a, 10, 3)
        for path in a.rglob("*"):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (b / path.relative_to(a)).read_bytes())
        self.run_sample("a", success=False)

    def test_full_population_and_invalid_inputs(self):
        out = self.run_sample("full", base=14, query=3)
        ids = self.check_pairs(out, 14, 3)
        self.assertEqual(ids["base"] | ids["query"], set(range(17)))
        self.run_sample("too-many", base=17, query=1, success=False)
        path = self.raw / "text_emb/text_emb_2.npy"
        np.save(path, np.zeros((8, 512), dtype=np.float32))
        self.run_sample("bad-shape", success=False)
        self.assertFalse((self.root / "bad-shape").exists())

    def test_incomplete_download_plan(self):
        plan = self.raw / "download_manifest.json"
        plan.write_text(json.dumps({"complete": False, "shard_ids": [0, 2, 10]}))
        self.run_sample("incomplete-plan", success=False)
        plan.write_text(json.dumps({"complete": True, "shard_ids": [0, 2, 10, 11]}))
        self.run_sample("missing-planned-shard", success=False)
        plan.write_text(json.dumps({"complete": True, "shard_ids": [0, 2, 10]}))
        self.check_pairs(self.run_sample("complete-plan"), 10, 3)

    def test_missing_and_unfinished_shards(self):
        (self.raw / "img_emb/img_emb_0.npy.aria2").touch()
        self.run_sample("unfinished", success=False)
        (self.raw / "img_emb/img_emb_0.npy.aria2").unlink()
        (self.raw / "text_emb/text_emb_10.npy").unlink()
        self.run_sample("missing", success=False)


class DownloadTest(unittest.TestCase):
    def test_discovery_and_paired_commands(self):
        def listing(url, **kwargs):
            modality = "img" if "/img_emb/" in url else "text"
            return io.BytesIO((f'<a href="{modality}_emb_10.npy">10</a>'
                               f'<a href="{modality}_emb_2.npy">2</a>'
                               '<a href="../">parent</a>').encode())
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(download, "urlopen", side_effect=listing), \
                 patch.object(download.shutil, "which", return_value="aria2c"), \
                 patch.object(download.subprocess, "run") as run, \
                 patch.object(sys, "argv", ["download.py", "--raw-dir", tmp]), \
                 redirect_stdout(io.StringIO()):
                download.main()
            self.assertEqual([call.args[0][-1].split("/")[-1] for call in run.call_args_list],
                             ["img_emb_2.npy", "text_emb_2.npy", "img_emb_10.npy", "text_emb_10.npy"])


if __name__ == "__main__":
    unittest.main()
