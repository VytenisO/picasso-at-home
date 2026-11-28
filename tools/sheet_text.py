"""Text on the test sheets, in single-stroke Hershey Sans: what each row and column tests, and a header naming the
sheet (and, unless left off, the pen and the date). Drawn with the sheet's own strokes, so it plots with them.

Coordinates are mm, y down. text() puts the baseline at y; capitals reach about 1.5 x size above it.
"""
import datetime

import hershey

SIZE = 1.5          # mm x-height of value labels
HEAD = 1.8          # and of the header


def width(s, size=SIZE):
    return hershey.text_strokes(s, "Hershey Sans", size)[1]


def text(s, x, y, size=SIZE, align="left"):
    """-> polylines for s with its baseline at y; align left/center/right about x."""
    polys, w, _ = hershey.text_strokes(s, "Hershey Sans", size)
    dx = {"left": 0.0, "center": -w / 2, "right": -w}[align]
    return [[(round(x + px + dx, 3), round(y + py, 3)) for px, py in p] for p in polys if len(p) >= 2]


def header(title, pen=None, colour=None, x=5.0, y=3.0):
    """The sheet's title line: 'Title - pen NAME (colour) - date' (pen and date only when pen is given)."""
    s = title
    if pen:
        s += f" - pen {pen}" + (f" ({colour})" if colour else "") + f" - {datetime.date.today().isoformat()}"
    return text(s, x, y, HEAD)


def svg_paths(polys):
    """Polylines -> '<path d=.../>' elements."""
    return "".join('<path d="' + " L".join(f"{'M' if k == 0 else ''}{x:.3f},{y:.3f}" for k, (x, y) in enumerate(p))
                   + '"/>' for p in polys)
