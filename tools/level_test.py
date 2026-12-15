#!/usr/bin/env python3
"""Bed level sheet: find where the bed sits higher or lower, so the pen-down can follow it (bedlevel.py).

  level_test.py --pen bic --config config/machine.json                  write the sheet
  level_test.py --config config/machine.json --readings "5 5 6 7 8 / 5 6 6 7 9 / 5 5 6 8 9"
                                                                        save the bed map in machine.json

The sheet covers the whole paper, its margin included (up to bedlevel.EDGE from the paper's edges), so it has one
place: its corner mark at the paper's corner plus EDGE. Its strokes may use the margin (data-margin). At each of 5 x 3 points it draws a
ladder of 11 short strokes: rung 1 (top) deeper than the saved pen-down, each rung below lighter, rung 11 the
lightest. Where the bed is low only the top rungs mark; where it is high the lower ones mark too. Read, at every
point, the LAST rung that still makes a clean line (0 if none marks) and enter the numbers row by row, top row first,
left to right. The ladders plot with the bed correction off, whatever is saved.

Plot it with a pen that marks at a light touch (a ballpoint or gel pen), at a moderate speed.
"""
import argparse
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import bedlevel  # noqa: E402
import sheet_text  # noqa: E402

RUNG_LEN, RUNG_PITCH = 12.0, 2.4         # mm
LABEL_PRESSURE = -0.12                   # text and marks: deep enough to show on the low side of the bed




def stroke(pts, pressure, check=False):
    d = " L".join(f"{'M' if k == 0 else ''}{x:.3f},{y:.3f}" for k, (x, y) in enumerate(pts))
    level = 'data-level-check="1"' if check else 'data-no-level="1"'      # check: the bed map applies
    return (f'<path d="{d}" data-pressure="{pressure:g}" {level} data-speed="15" '
            f'data-margin="{bedlevel.EDGE:g}"/>')


def build(cfg, pen=None, colour=None, check=False, brief=False):
    cx0, cy0, w, h = bedlevel.sheet_rect(cfg["paper"])     # the whole paper, its margin too
    xs, ys = bedlevel.points(cx0, cy0, w, h)
    marks = [[(0.0, 3.0), (0.0, 0.0), (3.0, 0.0)]]
    # header and how to read it, in the gap between rows A and B (the ladders reach the sheet's edges)
    hy = (ys[0] + ys[1]) / 2 - cy0 - 4.0
    if check:
        title = f"Bed level CHECK, map on - place at X {cx0:g} Y {cy0:g} - rung 1 deepest, 11 lightest"
        lines = ("With the bed map on, every ladder should stop at about the same rung. Find the LAST clean rung "
                 "of each.",
                 "Pen tests, Bed level check readings: row A, then B, then C, each 1 to 5 left to right, rows split by /",
                 "The map is adjusted where a ladder stops early or late.")
    else:
        title = f"Bed level - place at X {cx0:g} Y {cy0:g} - rung 1 deepest, 11 lightest"
        lines = ("At each ladder, find the LAST rung that draws a clean, unbroken line (0 if none).",
                 "Pen tests, Bed level readings: row A, then B, then C, each 1 to 5 left to right, rows split by /",
                 "e.g.  7 7 6 5 4 / 7 6 6 5 3 / 6 6 5 4 3")
    if brief:                                        # no title and no instructions: only the ladders, to plot faster
        lines = ()
    else:
        marks += sheet_text.header(title, pen, colour, x=xs[0] - cx0 - 6.0, y=hy)
    for n, line in enumerate(lines):
        marks += sheet_text.text(line, xs[0] - cx0 - 6.0, hy + 5.0 + n * 4.0, 1.4)
    rungs = []
    for r, my in enumerate(ys):
        for c, mx in enumerate(xs):
            x, y = mx - cx0, my - cy0
            top = y - (len(bedlevel.RUNGS) - 1) * RUNG_PITCH / 2
            marks += sheet_text.text(f"{'ABC'[r]}{c + 1}", x - RUNG_LEN / 2, top - 2.0, 1.4)
            for k, frac in enumerate(bedlevel.RUNGS):
                yy = top + k * RUNG_PITCH
                rungs.append(stroke([(x - RUNG_LEN / 2, yy), (x + RUNG_LEN / 2, yy)], frac, check))
                marks += sheet_text.text(f"{k + 1}", x - RUNG_LEN / 2 - 1.0, yy + 0.6, 1.0, align="right")
    body = "".join(stroke(p, LABEL_PRESSURE, check) for p in marks) + "\n" + "\n".join(rungs)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}mm" height="{h:.2f}mm" viewBox="0 0 {w:.2f} {h:.2f}">\n'
           f'<!-- bed level sheet: {bedlevel.COLS} x {bedlevel.ROWS} ladders, rung pressures {bedlevel.RUNGS} -->\n'
           f'<g fill="none" stroke="#000" stroke-width="0.3" stroke-linecap="round">\n{body}\n</g>\n</svg>\n')
    return svg, (w, h), (xs, ys)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(ROOT / "config" / "machine.json"))
    ap.add_argument("--pen", help="pen the sheet is plotted with (written on the sheet; any pen works)")
    ap.add_argument("--pens-file", default=str(ROOT / "config" / "pens.json"))
    ap.add_argument("--no-pen-label", action="store_true")
    ap.add_argument("--out-dir", default=str(ROOT / "input"))
    ap.add_argument("--backup-dir", help="with --readings: copy machine.json here first")
    ap.add_argument("--brief", action="store_true",
                    help="leave out the title and the instruction lines (the ladders keep their labels and rung numbers)")
    ap.add_argument("--check", action="store_true",
                    help="the check sheet: the same ladders with the saved bed map on (it must exist)")
    ap.add_argument("--check-readings", help="readings of the check sheet: adjust the saved map by what is left")
    ap.add_argument("--readings", help=f"{bedlevel.ROWS} rows of {bedlevel.COLS} rung numbers, top row first: "
                                       "'5 5 6 7 8 / 5 6 6 7 9 / 5 5 6 8 9'")
    a = ap.parse_args()
    cfg_path = pathlib.Path(a.config)
    cfg = json.loads(cfg_path.read_text())
    if (a.check or a.check_readings is not None) and not bedlevel.valid(cfg.get("bed_level")):
        sys.exit("No bed map is on: plot the bed level sheet and save its readings first (Machine, Pen depth).")
    if a.readings is not None or a.check_readings is not None:
        try:
            readings = bedlevel.parse_readings(a.readings if a.readings is not None else a.check_readings)
        except ValueError as e:
            sys.exit(str(e))
        if a.readings is not None:
            xs, ys = bedlevel.points(*bedlevel.sheet_rect(cfg["paper"]))
            level = bedlevel.build_map(readings, cfg["servo"], xs, ys)
        else:
            before = cfg["bed_level"]["lift"]
            level = bedlevel.refine(cfg["bed_level"], readings, cfg["servo"])
            print("Adjusted by the check sheet:")
            for r, ra, rb in zip("ABC", before, level["lift"]):
                print(f"  {r}: " + "  ".join(f"{b - a:+5d}" for a, b in zip(ra, rb)))
        level["measured"] = datetime.date.today().isoformat()
        cfg["bed_level"] = level
        if a.backup_dir:
            bd = pathlib.Path(a.backup_dir)
            bd.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            (bd / f"{cfg_path.stem}_{stamp}{cfg_path.suffix}").write_bytes(cfg_path.read_bytes())
        tmp = cfg_path.with_suffix(cfg_path.suffix + ".tmp")
        tmp.write_text(json.dumps(cfg, indent=2) + "\n")
        tmp.replace(cfg_path)
        flat = [v for r in level["lift"] for v in r]
        print(f"Bed level saved and on: {bedlevel.COLS} x {bedlevel.ROWS} points, pen-down moves between "
              f"{min(flat):+d} and {max(flat):+d} servo units (+ = lighter, where the bed is higher).")
        for r, row in zip("ABC", level["lift"]):
            print(f"  {r}: " + "  ".join(f"{v:+5d}" for v in row))
        if a.readings is not None and bedlevel.depth_note(readings):
            print()
            print(bedlevel.depth_note(readings))
        return 0

    pen = colour = None
    if a.pen and not a.no_pen_label:
        pens = json.loads(pathlib.Path(a.pens_file).read_text())
        if a.pen not in pens:
            sys.exit(f"unknown pen {a.pen!r}")
        pen, colour = a.pen, pens[a.pen].get("colour")
    svg, (w, h), _ = build(cfg, pen, colour, a.check, a.brief)
    out = pathlib.Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    svg_path = out / f"level{'_check' if a.check else ''}_{stamp}.svg"
    svg_path.write_text(svg, encoding="utf-8")
    print(f"Wrote {svg_path}  ({w:.0f} x {h:.0f} mm, {bedlevel.COLS} x {bedlevel.ROWS} ladders of {len(bedlevel.RUNGS)} rungs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
