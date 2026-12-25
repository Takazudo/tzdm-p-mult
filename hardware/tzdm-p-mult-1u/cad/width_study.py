#!/usr/bin/env python3
"""Can four HYCW-PJ301CM-146B jacks fit a 1U face of a given width? (standard library only)

    python3 hardware/tzdm-p-mult-1u/cad/width_study.py

Each jack is its body plus its sleeve pad, in any of the four rotations, anywhere in the full face width times the
full 22.5 rail opening, with zero clearance. That is more generous than any buildable board.

4HP is searched on a 0.2 grid. The search is then repeated with every jack edge moved in by 0.1: rounding a position to
the grid moves it by at most 0.1 in X and Y, so if the smaller jacks do not fit either, no off-grid position works.

The search is small because of a covering argument. Every body contains a 9 x 9 square, and in a face this small such
a square always contains at least one of four fixed points. Bodies cannot overlap, so four jacks take one point each.
The search keeps, per point, the positions that contain only that point, and repeatedly drops each position that has
no compatible partner at some other point. If a list becomes empty, the four jacks do not fit.
"""
from __future__ import annotations

from pathlib import Path
import sys

sys.dont_write_bytecode = True
CAD = Path(__file__).resolve().parent
sys.path[:0] = [str(CAD), str(CAD.parents[1] / 'shared/gen')]
import layout as L  # noqa: E402
import model_geometry as G  # noqa: E402

ROTATIONS = (0, 90, 180, 270)
GRID = 0.2
EPS = 1e-6
FOUR_HP = 20.00


def jack(x, y, rot, shrink=0.0):
    """(body, body-wide sleeve strip) rectangles; the strip runs from the sleeve pad edge to the body."""
    s = G.pad_shape('S')
    strip = ('rect', s[1], s[2], s[3], G.BODY[2] + 2 * shrink)  # still overlaps the shrunk body
    return tuple(G.place(G.grow(r, -shrink), x, y, rot) for r in (G.BODY, strip))


def inside(shapes, width, height):
    return all(r[1] >= -EPS and r[2] >= -EPS and r[3] <= width + EPS and r[4] <= height + EPS for r in shapes)


def compatible(a, b):
    return all(p[1] >= q[3] - EPS or q[1] >= p[3] - EPS or p[2] >= q[4] - EPS or q[2] >= p[4] - EPS for p in a for q in b)


def search(width, height=L.RAIL_OPENING, shrink=0.0) -> list[int]:
    """Positions left per covering point. A zero proves that four jacks do not fit."""
    side, inset = G.P['body_w'] - 2 * shrink, 0.05
    xs, ys = (side - inset, width - side + inset), (side - inset, height - side + inset)
    if not (0 < xs[1] - xs[0] < side and 0 < ys[1] - ys[0] < side):
        raise ValueError('the four points do not cover this face')
    lists = [[] for _ in range(4)]
    for rot in ROTATIONS:
        for i in range(round(width / GRID) + 1):
            for j in range(round(height / GRID) + 1):
                shapes = jack(i * GRID, j * GRID, rot, shrink)
                if not inside(shapes, width, height):
                    continue
                _, x0, y0, x1, y1 = shapes[0]
                hit = [n for n in range(4) if x0 < xs[n % 2] < x1 and y0 < ys[n // 2] < y1]
                if not hit:
                    raise AssertionError('covering argument failed')
                if len(hit) == 1:
                    lists[hit[0]].append(shapes)
    before = None
    while before != (before := [len(x) for x in lists]):
        for i in range(4):
            lists[i] = [a for a in lists[i] if all(any(compatible(a, b) for b in lists[j]) for j in range(4) if j != i)]
    return before


def main() -> int:
    ok = True
    for shrink, label in ((0.0, 'on the 0.2 grid'), (0.1, 'at any position (jacks 0.1 smaller per edge)')):
        left = search(FOUR_HP, shrink=shrink)
        ok &= min(left) == 0
        print(f'{"PASS" if min(left) == 0 else "FAIL"} 4HP ({FOUR_HP:.2f}): four jacks do not fit {label}')
    top = (L.PANEL_H - L.RAIL_OPENING) / 2
    placed = [jack(x, y - top, rot) for x, y, rot in L.JACKS.values()]
    fits = lambda width: all(inside(p, width, L.RAIL_OPENING) for p in placed) and all(
        compatible(a, b) for i, a in enumerate(placed) for b in placed[:i])
    ok &= fits(L.PANEL_W)
    print(f'{"PASS" if fits(L.PANEL_W) else "FAIL"} 5HP ({L.PANEL_W:.2f}): the layout.py positions fit by the same rules')
    # The search must not reject a face that fits: with columns 12.0 apart the same pattern is exactly 24.0 wide.
    alive = min(search(24.0)) > 0
    ok &= alive
    print(f'{"PASS" if alive else "FAIL"} self-test: the search keeps candidates at 24.00, where the same pattern fits')
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
