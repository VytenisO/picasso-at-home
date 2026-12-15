"""Bed level: readings -> map, interpolation, and the driver following the map (and leaving the level sheet alone)."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import bedlevel  # noqa: E402

PLOT = [sys.executable, str(ROOT / "tools" / "plot_svg.py")]
SERVO = {"pen_up": 14000, "pen_down": 13040}


class TestMap(unittest.TestCase):
    def test_readings(self):
        self.assertEqual(bedlevel.parse_readings("5 5 6 7 8 / 5 6 6 7 9; 5,5,6,8,9")[2], [5, 5, 6, 8, 9])
        for bad in ("5 5 6 7 8 / 5 6 6 7 9", "5 5 6 7 / 5 6 6 7 9 / 5 5 6 8 9", "5 5 6 7 12 / 5 6 6 7 9 / 5 5 6 8 9",
                    "0 0 0 0 0 / 0 0 0 0 0 / 0 0 0 0 0", "a 5 6 7 8 / 5 6 6 7 9 / 5 5 6 8 9"):
            with self.assertRaises(ValueError, msg=bad):
                bedlevel.parse_readings(bad)

    def test_map_is_relative_to_the_average_and_capped(self):
        xs, ys = [0, 10, 20, 30, 40], [0, 10, 20]
        m = bedlevel.build_map([[9, 8, 6, 4, 2]] * 3, SERVO, xs, ys)
        flat = [v for r in m["lift"] for v in r]
        self.assertAlmostEqual(sum(flat) / len(flat), 0, delta=1)
        self.assertGreater(m["lift"][0][0], 0)          # the left marks lighter: the bed is higher there
        self.assertLess(m["lift"][0][4], 0)
        m = bedlevel.build_map([[11, 11, 11, 11, 0]] * 3, SERVO, xs, ys)
        cap = bedlevel.MAX_CORRECTION * (SERVO["pen_up"] - SERVO["pen_down"])
        self.assertTrue(all(abs(v) <= cap for r in m["lift"] for v in r))

    def test_check_readings_refine_the_map(self):
        xs, ys = [0, 10, 20, 30, 40], [0, 10, 20]
        m = bedlevel.build_map([[9, 8, 6, 4, 2]] * 3, SERVO, xs, ys)
        same = bedlevel.refine(m, [[6, 6, 6, 6, 6]] * 3, SERVO)
        self.assertEqual(same["lift"], m["lift"])                       # every ladder alike: nothing to change
        r = bedlevel.refine(m, [[6, 6, 6, 6, 4]] * 3, SERVO)
        self.assertLess(r["lift"][0][4], m["lift"][0][4])               # stopped early: deeper there
        self.assertGreater(r["lift"][0][0], m["lift"][0][0])            # (relative to the average)
        self.assertEqual(r["x"], m["x"])

    def test_depth_note_says_when_the_pen_is_too_deep_or_too_light_to_measure(self):
        self.assertIn("raise", bedlevel.depth_note([[10, 11, 11, 11, 10]] * 3).lower())
        self.assertIn("lower", bedlevel.depth_note([[1, 2, 1, 2, 1]] * 3).lower())
        self.assertEqual(bedlevel.depth_note([[5, 6, 7, 6, 5]] * 3), "")

    def test_lift_at_is_bilinear_and_held_at_the_edges(self):
        lv = {"x": [0, 10], "y": [0, 10], "lift": [[0, 100], [100, 200]]}
        self.assertEqual(bedlevel.lift_at(lv, 5, 5), 100)
        self.assertEqual(bedlevel.lift_at(lv, -50, -50), 0)
        self.assertEqual(bedlevel.lift_at(lv, 50, 0), 100)
        self.assertFalse(bedlevel.valid({**lv, "enabled": False}))


class TestDriver(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="level_"))
        cfg = json.loads((ROOT / "config" / "machine.json").read_text())
        cfg["servo"] = dict(SERVO)
        cfg.pop("pen_pot", None)
        xs, ys = bedlevel.points(*bedlevel.sheet_rect(cfg["paper"]))
        self.paper = cfg["paper"]
        cfg["bed_level"] = bedlevel.build_map([[9, 8, 6, 4, 2]] * 3, cfg["servo"], xs, ys)   # low on the right
        self.cfg = self.tmp / "m.json"
        self.cfg.write_text(json.dumps(cfg))

    def cmds(self, body, *extra):
        svg = self.tmp / "s.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="240mm" height="20mm" viewBox="0 0 240 20">'
                       + body + '</svg>')
        job = self.tmp / "s.ebb"
        r = subprocess.run(PLOT + [str(svg), "--sim", "--mode", "plot", "--config", str(self.cfg), "--emit", str(job),
                                   *extra], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [ln for ln in job.read_text().splitlines() if not ln.startswith("#")]

    def test_pen_down_follows_the_bed_along_a_stroke(self):
        c = self.cmds('<path d="M5 10 L235 10" stroke="#000"/>')
        k = c.index("SP,0,250")
        start = int(c[k - 1].split(",")[2])
        self.assertGreater(start, SERVO["pen_down"])                  # high on the left: lighter
        follow = [int(c[j].split(",")[2]) for j in range(k, len(c) - 1) if c[j].startswith("SC,5") and c[j + 1] == "SP,0,0"]
        self.assertGreater(len(follow), 5)
        self.assertEqual(follow, sorted(follow, reverse=True))        # deeper and deeper toward the low right
        self.assertLess(follow[-1], SERVO["pen_down"])

    def test_level_sheet_strokes_ignore_the_map_and_may_go_deeper(self):
        c = self.cmds('<path d="M5 10 L235 10" stroke="#000" data-no-level="1" data-pressure="-0.18"/>')
        self.assertNotIn("SP,0,0", c)
        self.assertIn(f"SC,5,{round(13040 - 0.18 * 960)}", c)

    def test_check_sheet_strokes_follow_the_map_and_may_go_deeper(self):
        c = self.cmds('<path d="M5 10 L235 10" stroke="#000" data-level-check="1" data-pressure="-0.18"/>')
        self.assertIn("SP,0,0", c)                                     # follows the bed along the stroke
        import level_test
        svg, _, _ = level_test.build(json.loads(self.cfg.read_text()), check=True)
        self.assertNotIn("data-no-level", svg)
        self.assertNotIn("PROBLEM", self.dry(svg))

    def test_brief_sheet_has_no_title_or_instructions_and_is_shorter(self):
        import level_test
        cfg = json.loads(self.cfg.read_text())
        full, _, _ = level_test.build(cfg)
        brief, _, _ = level_test.build(cfg, brief=True)
        self.assertLess(len(brief), len(full))
        self.assertLess(brief.count("<path"), full.count("<path"))
        self.assertIn("rung pressures", brief)

    def test_deeper_than_pen_down_refused_outside_the_level_sheet(self):
        svg = self.tmp / "d.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="20mm" viewBox="0 0 40 20">'
                       '<path d="M5 10 L35 10" stroke="#000" data-pressure="-0.1"/></svg>')
        r = subprocess.run(PLOT + [str(svg), "--sim", "--config", str(self.cfg)], capture_output=True, text=True, timeout=120)
        self.assertIn("data-pressure -0.1 is outside", r.stdout + r.stderr)

    def dry(self, svg_text):
        svg = self.tmp / "m.svg"
        svg.write_text(svg_text)
        r = subprocess.run(PLOT + [str(svg), "--sim", "--mode", "dry", "--config", str(self.cfg)],
                           capture_output=True, text=True, timeout=120)
        return r.stdout + r.stderr

    def test_level_sheet_uses_the_margin_and_nothing_else_may(self):
        import level_test
        svg, (w, h), _ = level_test.build(json.loads(self.cfg.read_text()))
        out = self.dry(svg)
        self.assertNotIn("PROBLEM", out)
        ph = self.paper["height"]
        line = (f'<svg xmlns="http://www.w3.org/2000/svg" width="20mm" height="{ph}mm" viewBox="0 0 20 {ph}">'
                f'<path d="M5 0 L5 {ph - 2 * bedlevel.EDGE}" stroke="#000"/></svg>')
        self.assertIn("would leave the 15 mm canvas", self.dry(line))


if __name__ == "__main__":
    unittest.main()
