"""Gel pen test sheet: every stroke states its own stroke-end settings, the sheet fits the paper, and results are
saved on that pen only."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestGelSheet(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="gel_"))
        self.pens = self.tmp / "pens.json"
        self.pens.write_text(json.dumps({"gel": {"colour": "black"}, "bic": {}}))
        self.tool = [sys.executable, str(ROOT / "tools" / "gel_test.py"), "--pen", "gel", "--pens-file", str(self.pens)]

    def run_tool(self, *args):
        return subprocess.run(self.tool + list(args), capture_output=True, text=True, timeout=60)

    def test_sheet_states_every_setting(self):
        r = self.run_tool("--out-dir", str(self.tmp))
        self.assertEqual(r.returncode, 0, r.stderr)
        svg = ET.parse(self.tmp / "gel-test-gel.svg").getroot()
        self.assertLessEqual(float(svg.get("width").removesuffix("mm")), 267)     # A4 landscape inside the margins
        self.assertLessEqual(float(svg.get("height").removesuffix("mm")), 180)
        paths = [e for e in svg.iter() if e.tag.endswith("path") and e.get("data-speed")]
        self.assertTrue(paths)
        for e in paths:                                  # the pen's own settings never mix into the test
            for k in ("lift-early", "lift-rate", "down-wait", "end-wait"):
                self.assertIsNotNone(e.get(f"data-{k}"), k)
        self.assertGreaterEqual({e.get("data-lift-early") for e in paths}, {"0", "0.4", "1.5"})
        self.assertGreaterEqual({e.get("data-end-wait") for e in paths}, {"0", "100", "400"})

    def test_results_saved_on_that_pen_only(self):
        r = self.run_tool("--record-lift-early", "0.4", "--record-down-ms", "120")
        self.assertEqual(r.returncode, 0, r.stderr)
        saved = json.loads(self.pens.read_text())
        self.assertEqual((saved["gel"]["lift_early_mm"], saved["gel"]["down_ms"]), (0.4, 120))
        self.assertNotIn("lift_rate", saved["gel"])
        self.assertNotIn("lift_early_mm", saved["bic"])
        self.assertNotEqual(self.run_tool("--record-lift-rate", "5").returncode, 0)


if __name__ == "__main__":
    unittest.main()
