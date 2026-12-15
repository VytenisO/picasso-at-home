"""Bed level: the pen-down follows a warped or tilted bed.

The plotter lowers the pen to one servo value everywhere, so where the bed sits lower the pen touches lighter or not
at all, and where it sits higher it presses harder. The level sheet (level_test.py) draws a ladder of strokes at
COLS x ROWS points across the whole paper (its margin too), from deeper than the saved pen-down to lighter. At each point the
operator reads the lightest rung that still marks. That rung's touch, against the average of all points, is how much
lower or higher the bed is there, in servo units. plot_svg.py adds it to the pen-down for every stroke (bilinear
between the points), and along long strokes as the pen moves.

machine.json "bed_level": {"enabled": bool, "x": [machine mm] * COLS, "y": [machine mm] * ROWS,
  "lift": [[servo units, + = lighter there] * COLS] * ROWS, "measured": "YYYY-MM-DD"}
"""
COLS, ROWS = 5, 3
# Rung k (1 = top) is drawn at pressure RUNGS[k-1]: a fraction of the swing from the saved pen-down toward pen-up,
# negative = deeper than pen-down (level sheet only, never below DEEPEST).
RUNGS = [round(-0.18 + 0.06 * k, 2) for k in range(11)]
DEEPEST = -0.2
MAX_CORRECTION = 0.5         # largest correction, as a fraction of the swing, either way (a badly warped bed
                             # measured 2026-12-01 spread over two thirds of the swing)
ZERO_RUNGS = 2               # a ladder where nothing marked counts this many rungs deeper than rung 1
FOLLOW_MM = 15.0             # along a stroke, the pen-down is updated this often
FOLLOW_MIN_UNITS = 6         # and only when it changes at least this much
EDGE = 12.0                  # mm: the level sheet reaches into the paper margin, up to this close to the paper edge


def parse_readings(text):
    """'5 5 6 7 8 / 5 6 6 7 9 / 5 5 6 8 9' (ROWS rows of COLS rung numbers, top row first; 0 = nothing marked)
    -> [[int]]. Raises ValueError."""
    rows = [r.replace(",", " ").split() for r in str(text).replace(";", "/").replace("\n", "/").split("/") if r.strip()]
    if len(rows) != ROWS or any(len(r) != COLS for r in rows):
        raise ValueError(f"Readings: {ROWS} rows of {COLS} rung numbers, rows separated by /, e.g. "
                         "5 5 6 7 8 / 5 6 6 7 9 / 5 5 6 8 9")
    try:
        out = [[int(v) for v in r] for r in rows]
    except ValueError:
        raise ValueError("Readings: whole rung numbers only")
    if any(not 0 <= v <= len(RUNGS) for r in out for v in r):
        raise ValueError(f"Readings: rung numbers 1 to {len(RUNGS)}, or 0 where nothing marked")
    if all(v == 0 for r in out for v in r):
        raise ValueError("Readings: nothing marked anywhere. Check the pen height first")
    return out


def build_map(readings, servo, xs, ys):
    """Readings -> the bed_level "lift" grid in servo units (+ = the bed is higher there, so the pen goes lighter).
    0 (nothing marked) counts as ZERO_RUNGS rungs deeper than the deepest: it did not mark even there, by an
    unknown margin."""
    swing = abs(int(servo["pen_up"]) - int(servo["pen_down"]))
    step = RUNGS[1] - RUNGS[0]
    touch = [[(RUNGS[v - 1] if v else RUNGS[0] - ZERO_RUNGS * step) for v in r] for r in readings]
    mean = sum(sum(r) for r in touch) / (ROWS * COLS)
    cap = MAX_CORRECTION * swing
    lift = [[round(max(-cap, min(cap, (t - mean) * swing))) for t in r] for r in touch]
    return {"enabled": True, "x": [round(v, 2) for v in xs], "y": [round(v, 2) for v in ys], "lift": lift}


def depth_note(readings):
    """What to do with the pen depth when most ladders stopped near the deep or the light end of the sheet: the
    measurement is best with room both ways, so the average should land mid-ladder."""
    marked = [v for r in readings for v in r]
    avg = sum(marked) / len(marked)
    if avg > 8:
        return (f"Most ladders marked down to rung {avg:.0f} of {len(RUNGS)}: the pen is pressing deep for this bed, "
                "with little room to go lighter where the bed is high. Raise the pen depth (Machine, Pen depth) until "
                "the average stops around rung 6, then plot the sheet again. The shape of the bed is what is "
                "measured, so the pen depth itself is left to you.")
    if avg < 3:
        return (f"Most ladders stopped at rung {avg:.0f} of {len(RUNGS)}: the pen is light for this bed, with little "
                "room to go deeper where the bed is low. Lower the pen depth (Machine, Pen depth) until the average "
                "stops around rung 6, then plot the sheet again.")
    return ""


def refine(level, readings, servo):
    """Readings of the check sheet (the same ladders, plotted with this map on) -> the map with what is left added.
    With a perfect map every ladder stops at the same rung; one that reaches further down is still high there, so it
    gets lighter, by the same rule as build_map."""
    swing = abs(int(servo["pen_up"]) - int(servo["pen_down"]))
    extra = build_map(readings, servo, level["x"], level["y"])["lift"]
    cap = MAX_CORRECTION * swing
    lift = [[round(max(-cap, min(cap, a + b))) for a, b in zip(ra, rb)] for ra, rb in zip(level["lift"], extra)]
    return {**level, "enabled": True, "lift": lift}


def valid(level):
    try:
        return (bool(level) and level.get("enabled", True) and len(level["x"]) >= 2 and len(level["y"]) >= 2
                and len(level["lift"]) == len(level["y"]) and all(len(r) == len(level["x"]) for r in level["lift"]))
    except (TypeError, KeyError, AttributeError):
        return False


def lift_at(level, x, y):
    """Servo units to add toward pen-up at machine (x, y) mm: bilinear between the points, held at the edges."""
    xs, ys, g = level["x"], level["y"], level["lift"]

    def locate(v, a):
        if v <= a[0]:
            return 0, 0.0
        if v >= a[-1]:
            return len(a) - 2, 1.0
        i = max(k for k in range(len(a) - 1) if a[k] <= v)
        return i, (v - a[i]) / (a[i + 1] - a[i])
    i, fx = locate(x, xs)
    j, fy = locate(y, ys)
    top = g[j][i] * (1 - fx) + g[j][i + 1] * fx
    bot = g[j + 1][i] * (1 - fx) + g[j + 1][i + 1] * fx
    return top * (1 - fy) + bot * fy


def sheet_rect(paper):
    """The level sheet covers the whole paper, margin included, EDGE inside its edges: machine mm x, y, w, h."""
    return (paper["x0"] + EDGE, paper["y0"] + EDGE, paper["width"] - 2 * EDGE, paper["height"] - 2 * EDGE)


def points(sheet_x, sheet_y, width, height):
    """Machine mm of the level points on a level sheet at (sheet_x, sheet_y), size width x height."""
    mx, top, bottom = 10.0, 16.5, 13.0          # the outer ladders (and their labels) just inside the sheet's edge
    xs = [sheet_x + mx + (width - 2 * mx) * k / (COLS - 1) for k in range(COLS)]
    ys = [sheet_y + top + (height - top - bottom) * k / (ROWS - 1) for k in range(ROWS)]
    return xs, ys
