#!/usr/bin/env python3
"""Gel pen test sheet: how a runny ink (gel, rollerball, some fineliners) behaves at stroke ends, starts, corners and
speed, for one pen type. Stdlib (plus the vendored Hershey font), never touches hardware.

  gel_test.py --pen gel-black                          write the sheet
  gel_test.py --pen gel-black --record-lift-early 0.4 --record-lift-rate 1000 --record-down-ms 120 --record-speed 25
                                                       after plotting: store the settings that worked, on that pen

Every stroke carries its own settings (data-speed, data-lift-early, data-lift-rate, data-down-wait, data-end-wait,
read by plot_svg.py), so one run tests them all and the pen's own settings never mix in. The sheet plots exactly as
made, in file order. Each section varies one thing across its columns and the speed down its rows:

  End pause     the pen stands still on the paper this long before it lifts. Shows how fast this ink pools:
                0 is what plots now; the driver used to wait about 100 ms.
  Lift early    the lift starts this many mm before the end while the carriage keeps going, so the pen never stops
                on the paper. A tick under each stroke marks where it should end: too early leaves the line short.
  Lift speed    how fast the servo lifts the pen (board units; 400 is the board's default).
  Landing wait  time from pen-down until the stroke moves (250 ms is the default). A tick marks where the stroke
                should start: too short and the line starts late, too long and the start blots.
  Corners       a square zigzag and a sharp one at each speed: corners slow down (motion.py), runny ink blots there.
  Speed         a line and a small zigzag patch at each speed: too slow pools, too fast skips or starves.
  Dry time      lines crossed at once and crossed again at the end of the sheet: smearing shows how long the ink
                needs before something may cross it.

Read the sheet, then record what worked: lift early (mm), lift speed, landing wait (ms) and drawing speed go into
the pen's profile and apply to every job with that pen.
"""
import argparse
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import sheet_text  # noqa: E402

# Defaults every stroke states, so only the section's own variable changes (and a pen's settings never mix in)
BASE = {"speed": 15, "lift-early": 0, "lift-rate": 400, "down-wait": 250, "end-wait": 0}
STROKE = 12.0                 # mm: test stroke length
PITCH = 17.0                  # mm: column pitch
LABEL_W = 20.0                # mm: row-name column
TITLE_H, COLHEAD_H = 5.0, 4.0
GAP = 4.0                     # mm between sections
COL_GAP = 10.0                # mm between the sheet's two columns of sections

SECTIONS = [
    # (key, title, column variable, column values, column label, row speeds)
    ("end", "End pause: pen still before lifting", "end-wait", [0, 50, 100, 200, 400], "ms", [10, 20, 40]),
    ("early", "Lift early: lift while still moving", "lift-early", [0, 0.2, 0.4, 0.7, 1.0, 1.5], "mm", [10, 20, 40]),
    ("rate", "Lift speed (board default 400)", "lift-rate", [150, 400, 1000, 3000, 10000], "", [10, 30]),
    ("land", "Landing wait: pen-down to moving", "down-wait", [40, 80, 120, 180, 250, 400], "ms", [10, 30]),
]
CORNER_SPEEDS = [5, 10, 20, 40, 60]
FLOW_SPEEDS = [5, 10, 20, 40, 60, 80]


def attrs(**kw):
    """Every stroke's own settings, BASE overridden by kw (keys with - in them via the dict)."""
    a = dict(BASE)
    a.update({k.replace("_", "-"): v for k, v in kw.items()})
    return " ".join(f'data-{k}="{v:g}"' for k, v in a.items())


def path(pts, **kw):
    d = " L".join(f"{'M' if k == 0 else ''}{x:.3f},{y:.3f}" for k, (x, y) in enumerate(pts))
    return f'<path d="{d}" {attrs(**kw)}/>'


class Sheet:
    def __init__(self):
        self.body, self.labels = [], []

    def text(self, s, x, y, size=sheet_text.SIZE, align="left"):
        self.labels += sheet_text.text(s, x, y, size, align)

    def add(self, pts, **kw):
        self.body.append(path(pts, **kw))


def grid_section(sh, x0, y0, title, var, values, unit, speeds):
    """One variable across, speed down. -> height used."""
    sh.text(title, x0, y0 + 3.5, sheet_text.HEAD)
    y = y0 + TITLE_H + COLHEAD_H
    sh.text(unit or "units", x0, y - 1.5)
    for c, v in enumerate(values):
        sh.text(f"{v:g}", x0 + LABEL_W + c * PITCH + STROKE / 2, y - 1.5, align="center")
    row_h = 9.0
    for r, sp in enumerate(speeds):
        cy = y + r * row_h + 2.5
        sh.text(f"{sp:g} mm/s", x0, cy + 0.75)
        for c, v in enumerate(values):
            x = x0 + LABEL_W + c * PITCH
            for rep in range(2):                                   # two strokes: one blot can be chance
                yy = cy + rep * 2.5
                sh.add([(x, yy), (x + STROKE, yy)], speed=sp, **{var.replace("-", "_"): v})
            if var == "lift-early":                                # where the line should end
                sh.add([(x + STROKE, cy + 4.0), (x + STROKE, cy + 5.5)])
            if var == "down-wait":                                 # where the line should start
                sh.add([(x, cy + 4.0), (x, cy + 5.5)])
    return TITLE_H + COLHEAD_H + len(speeds) * row_h


def corners_section(sh, x0, y0):
    sh.text("Corners: square and sharp zigzags", x0, y0 + 3.5, sheet_text.HEAD)
    y = y0 + TITLE_H + COLHEAD_H
    sh.text("mm/s", x0, y - 1.5)
    for c, sp in enumerate(CORNER_SPEEDS):
        sh.text(f"{sp:g}", x0 + LABEL_W + c * PITCH + STROKE / 2, y - 1.5, align="center")
    sh.text("90 deg", x0, y + 4.0)
    sh.text("30 deg", x0, y + 15.0)
    for c, sp in enumerate(CORNER_SPEEDS):
        x = x0 + LABEL_W + c * PITCH
        sq = [(x, y + 8), (x, y + 1), (x + 4, y + 1), (x + 4, y + 8), (x + 8, y + 8), (x + 8, y + 1), (x + 12, y + 1)]
        sh.add(sq, speed=sp)
        v = [(x + k * 2.0, y + 12 + (0 if k % 2 == 0 else 7)) for k in range(7)]   # about 30 degrees at each tip
        sh.add(v, speed=sp)
    return TITLE_H + COLHEAD_H + 21.0


def flow_section(sh, x0, y0):
    sh.text("Speed: line and patch", x0, y0 + 3.5, sheet_text.HEAD)
    y = y0 + TITLE_H + COLHEAD_H
    sh.text("mm/s", x0, y - 1.5)
    for c, sp in enumerate(FLOW_SPEEDS):
        sh.text(f"{sp:g}", x0 + LABEL_W + c * PITCH + STROKE / 2, y - 1.5, align="center")
    sh.text("line", x0, y + 2.5)
    sh.text("patch", x0, y + 9.0)
    for c, sp in enumerate(FLOW_SPEEDS):
        x = x0 + LABEL_W + c * PITCH
        sh.add([(x, y + 2), (x + STROKE + 3, y + 2)], speed=sp)
        pts, yy, left = [], y + 5.0, True
        while yy <= y + 13.0 + 1e-9:
            pts += [(x, yy), (x + 8, yy)] if left else [(x + 8, yy), (x, yy)]
            left = not left
            yy += 0.6
        sh.add(pts, speed=sp)
    return TITLE_H + COLHEAD_H + 14.0


def dry_section_first(sh, x0, y0):
    """The lines crossed at the end: drawn first, so they have dried the whole sheet's time by then."""
    sh.text("Dry time: crossed at once / at the end", x0, y0 + 3.5, sheet_text.HEAD)
    y = y0 + TITLE_H + 3.0
    late = []
    for k in range(4):
        sh.add([(x0 + LABEL_W + 40, y + k * 2.5), (x0 + LABEL_W + 60, y + k * 2.5)])
        late.append([(x0 + LABEL_W + 43 + k * 4, y - 2), (x0 + LABEL_W + 43 + k * 4, y + 9.5)])
    return y, late


def dry_section_now(sh, x0, y):
    sh.text("at once", x0 + LABEL_W - 14, y + 4.5)
    sh.text("at the end", x0 + LABEL_W + 62, y + 4.5)
    for k in range(4):
        sh.add([(x0 + LABEL_W, y + k * 2.5), (x0 + LABEL_W + 20, y + k * 2.5)])
        sh.add([(x0 + LABEL_W + 3 + k * 4, y - 2), (x0 + LABEL_W + 3 + k * 4, y + 9.5)])
    return TITLE_H + 15.0


def build(pen, colour=(None, None), pen_label=True):
    sh = Sheet()
    sh.labels.append([(0.0, 3.0), (0.0, 0.0), (3.0, 0.0)])         # corner mark
    sh.labels += sheet_text.header("Gel pen test", pen if pen_label else None, colour[0])
    col_w = LABEL_W + 6 * PITCH
    xr = col_w + COL_GAP
    # right column first in the file: the dry-time lines that get crossed at the very end
    y_r = 7.0
    dry_y, late = dry_section_first(sh, xr, y_r)
    dry_h = dry_section_now(sh, xr, dry_y)
    y_r += dry_h + GAP
    y_r += corners_section(sh, xr, y_r) + GAP
    y_r += flow_section(sh, xr, y_r) + GAP
    y_l = 7.0
    for _, title, var, values, unit, speeds in SECTIONS:
        y_l += grid_section(sh, 0.0, y_l, title, var, values, unit, speeds) + GAP
    for pts in late:                                                # the late crossings, last in the file
        sh.add(pts)
    w = xr + col_w
    h = max(y_l, y_r)
    labels = sheet_text.svg_paths(sh.labels)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.1f}mm" height="{h:.1f}mm" viewBox="0 0 {w:.1f} {h:.1f}">\n'
           f'<!-- gel pen test; results valid ONLY for pen type "{pen}" (colour: {colour[0] or "not set"}) -->\n'
           f'<g fill="none" stroke="{colour[1] or "#000"}" stroke-width="0.3" stroke-linecap="round">\n'
           f'<g {attrs()}>{labels}</g>\n' + "\n".join(sh.body) + '\n</g>\n</svg>\n')
    return svg, {"pen": pen, "colour": colour[0], "size_mm": [w, h], "strokes": len(sh.body) + len(sh.labels)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pen", required=True, help="pen type this test is for; a profile name in config/pens.json")
    ap.add_argument("--pens-file", default=str(ROOT / "config" / "pens.json"))
    ap.add_argument("--out-dir", default=str(ROOT / "input"))
    ap.add_argument("--no-pen-label", action="store_true", help="leave the pen name and date off the sheet's header")
    ap.add_argument("--record-lift-early", type=float, metavar="MM", help="lift this far before the stroke end (0..5)")
    ap.add_argument("--record-lift-rate", type=float, metavar="UNITS", help="servo lift speed (20..20000)")
    ap.add_argument("--record-down-ms", type=float, metavar="MS", help="landing wait (20..2000)")
    ap.add_argument("--record-speed", type=float, metavar="MM_S", help="drawing speed for this pen (1..200)")
    a = ap.parse_args()

    pens_path = pathlib.Path(a.pens_file)
    pens = json.loads(pens_path.read_text())
    if a.pen not in pens:
        sys.exit(f"unknown pen {a.pen!r}; known: {', '.join(sorted(pens))}. Add a profile to {pens_path.name} first.")

    recs = {"lift_early_mm": (a.record_lift_early, 0, 5), "lift_rate": (a.record_lift_rate, 20, 20000),
            "down_ms": (a.record_down_ms, 20, 2000), "speed": (a.record_speed, 1, 200)}
    if any(v is not None for v, _, _ in recs.values()):
        for k, (v, lo, hi) in recs.items():
            if v is not None and not lo <= v <= hi:
                sys.exit(f"{k} must be {lo:g} to {hi:g}")
        prof = pens[a.pen]
        for k, (v, _, _) in recs.items():
            if v is not None:
                prof[k] = round(v) if k in ("lift_rate", "down_ms") else v
        prof.setdefault("gel_results", {})["recorded"] = datetime.date.today().isoformat()
        pens_path.write_text(json.dumps(pens, indent=2) + "\n")
        print(f"Saved on pen {a.pen!r}: " + ", ".join(f"{k} {prof[k]:g}" for k, (v, _, _) in recs.items() if v is not None)
              + ". Every job with this pen uses them from now on.")
        return 0

    out = pathlib.Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    colour = (pens[a.pen].get("colour"), pens[a.pen].get("colour_hex"))
    svg, info = build(a.pen, colour, not a.no_pen_label)
    svg_path = out / f"gel-test-{a.pen}.svg"
    svg_path.write_text(svg, encoding="utf-8")
    w, h = info["size_mm"]
    print(f"Wrote {svg_path}  ({w:.0f} x {h:.0f} mm, {info['strokes']} strokes, pen {a.pen})")
    print(f"RESULTS FROM THIS SHEET APPLY ONLY TO PEN TYPE {a.pen!r}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
