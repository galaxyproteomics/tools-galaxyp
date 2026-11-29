import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("stage_spectra.py")


class StageSpectraTest(unittest.TestCase):
    def run_stage(self, names):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "spectra").mkdir()
            source = base / "input.mzml"
            source.write_text("spectra")
            metadata = base / "spectra.json"
            metadata.write_text(json.dumps([{"name": name, "path": str(source), "extension": "mzml"} for name in names]))
            result = subprocess.run([sys.executable, str(SCRIPT), str(metadata)], cwd=base, capture_output=True, text=True, check=False)
            contents = (base / "spectra" / "run1.mzml").read_text() if (base / "spectra" / "run1.mzml").exists() else None
            return result, contents

    def test_stages_collection_entry(self):
        result, contents = self.run_stage(["run1"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(contents, "spectra")

    def test_rejects_unsafe_or_ambiguous_identifiers(self):
        for names in (["../run"], ["run1", "run10"], ["run1", "run1"]):
            with self.subTest(names=names):
                result, _ = self.run_stage(names)
                self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
