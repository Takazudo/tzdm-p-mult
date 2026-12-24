#!/usr/bin/env python3
"""Write every generated 3U file from layout.py (KiCad's python + trimesh).

    /usr/bin/python3 hardware/tzdm-p-mult-3u/cad/build.py [--renders DIR]

--renders also writes KiCad pictures to DIR. They are for looking at and are not committed.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.dont_write_bytecode = True
CAD = Path(__file__).resolve().parent
sys.path[:0] = [str(CAD), str(CAD.parents[1] / 'shared/gen'), str(CAD.parents[1] / 'shared/panel')]
import pcbnew  # noqa: E402

import board_tools as T  # noqa: E402
import exports as X  # noqa: E402
import layout as L  # noqa: E402
import model_geometry as G  # noqa: E402
import panel_art as A  # noqa: E402
from panel import PANEL as FACE  # noqa: E402

PCB, PANEL = CAD / f'{L.VARIANT}.kicad_pcb', CAD / f'{L.VARIANT}-panel.kicad_pcb'


def draw_board():
    board = T.new_board(L.BOARD_T, L.VARIANT, L.REVISION)
    T.place_jacks(board, L.VARIANT, L.JACKS)
    (x0, x1), (y0, y1) = L.BOARD_X, L.BOARD_Y
    T.outline(board, x0, y0, x1, y1)
    tip = G.pads()['T']['at'][1]
    for group, refs in L.GROUPS.items():
        ys = [L.JACKS[r][1] + tip for r in refs]
        net = f'/{group}/TIP'
        T.track(board, net, [(L.JACK_X, ys[0]), (L.BUS_X, ys[0]), (L.BUS_X, ys[-1]), (L.JACK_X, ys[-1])], width=L.TRACK_W)
        for y in ys[1:-1]:
            T.track(board, net, [(L.BUS_X, y), (L.JACK_X, y)], width=L.TRACK_W)
    T.gnd_pour(board, x0 + L.POUR_INSET, y0 + L.POUR_INSET, x1 - L.POUR_INSET, y1 - L.POUR_INSET)
    silk(board)
    return board


def silk(board):
    """Rear marks in the free band of each jack between the switch and tip pads."""
    for group, refs in L.GROUPS.items():
        for ref in refs:
            y = L.JACKS[ref][1]
            T.text(board, f'{group}  {ref}', L.JACK_X, y + 1.9, size=1.2, thickness=0.18)
    top, bottom = L.JACKS['J1'][1], L.JACKS['J8'][1]
    T.text(board, 'UP', L.JACK_X, top - 0.2, size=1.2, thickness=0.18)
    for side in (-1, 1):  # arrow heads beside UP
        x = L.JACK_X + side * 2.6
        for wing in (-0.7, 0.7):
            T.line(board, pcbnew.B_SilkS, (x, top - 1.0), (x + wing, top + 0.2))
    T.text(board, L.REVISION, L.JACK_X, bottom - 0.2)
    side = L.BOARD_X[1] - 1.1
    T.text(board, L.VARIANT, side, L.JACKS['J3'][1] + 1.0, angle=90)
    for ref in ('J1', 'J5', 'J8'):
        T.text(board, 'GND', side, L.JACKS[ref][1] - 5.4, angle=90)
    y = (L.JACKS['J4'][1] + L.JACKS['J5'][1]) / 2 - 0.7  # between J4's tip pad and J5's sleeve pad
    for a, b in ((0.9, 3.3), (6.5, 8.9)):
        T.line(board, pcbnew.B_SilkS, (a, y), (b, y), 0.2)


def draw_panel():
    if faults := A.check(FACE):
        raise SystemExit('FAIL panel print: ' + '; '.join(faults))
    panel = T.new_board(L.PANEL_T, f'{L.VARIANT} panel', L.REVISION)
    T.outline(panel, 0, 0, L.PANEL_W, L.PANEL_H)
    for ref, (x, y, _) in L.JACKS.items():
        T.npth(panel, f'B{ref[1:]}', x, y, L.JACK_BORE_D, ref)
    A.screws_on(panel, FACE)
    A.print_on(panel, FACE)
    return panel


def mark_groups(svg: Path) -> None:
    """Add the two group brackets between the views of the shared assembly drawing (its fixed margins: 6 and 12)."""
    x, items = 6 + L.BOARD_W + 1.5, []
    for group, refs in L.GROUPS.items():
        a, b = (12 + L.JACKS[r][1] - L.BOARD_Y[0] for r in (refs[0], refs[-1]))
        a, b = a - 5, b + 5
        items += [f'<path d="M{x:.2f} {a:.2f}h1.5v{b - a:.2f}h-1.5" style="fill:none;stroke:#111;stroke-width:.25"/>',
                  f'<text x="{x + 2.6:.2f}" y="{(a + b) / 2:.2f}" style="font-weight:bold">Group {group}</text>',
                  f'<text x="{x + 2.6:.2f}" y="{(a + b) / 2 + 2.6:.2f}">{refs[0]} to {refs[-1]}</text>']
    svg.write_text(svg.read_text().replace('\n</svg>', '\n' + '\n'.join(items) + '\n</svg>'))


def build() -> None:
    T.save(draw_board(), PCB, T.INTERLOCKED_JACKS)
    T.panel_project(PANEL.with_suffix('.kicad_pro'))
    T.save(draw_panel(), PANEL, None)


def export() -> None:
    drawings, fab = CAD / 'drawings', CAD / 'fab'
    drawings.mkdir(exist_ok=True)
    fab.mkdir(exist_ok=True)
    X.gerbers(PCB, fab / 'gerber')
    X.gerbers(PANEL, fab / 'panel-gerber')
    X.bom(PCB, fab / f'{L.VARIANT}-bom.csv')
    X.placement(PCB, fab / f'{L.VARIANT}-placement.csv')
    X.check_placement(PCB, fab / f'{L.VARIANT}-bom.csv', fab / f'{L.VARIANT}-placement.csv')
    assembly = drawings / f'{L.VARIANT}-assembly.svg'
    X.assembly_drawing(PCB, assembly, L.VARIANT)
    mark_groups(assembly)
    X.layer_svg(PCB, drawings / 'board-rear-copper.svg', 'B.Cu,Edge.Cuts', mirror=True)
    (drawings / 'panel-front.svg').write_text(A.svg(FACE))
    placed = {r: (j['x'], j['y'], j['rot']) for r, j in X.jacks(PCB).items()}
    G.write_glb(PCB, A.meshes(FACE, L.BOARD_T + G.FRONT_Z), CAD / f'assembly/{L.VARIANT}-assembly.glb', placed, L.BOARD_T, L.PANEL_T,
                nuts=A.nut_colours(FACE))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--renders', type=Path)
    a = ap.parse_args()
    build()
    export()
    # The docs page shows the same drawing; verification/publication.py requires identical bytes.
    public = CAD.parents[2] / f'doc/public/img/{L.VARIANT}/layout.svg'
    public.parent.mkdir(parents=True, exist_ok=True)
    public.write_bytes((CAD / f'drawings/{L.VARIANT}-assembly.svg').read_bytes())
    if a.renders:
        a.renders.mkdir(parents=True, exist_ok=True)
        for pcb, name in ((PCB, 'board'), (PANEL, 'panel')):
            for side, view in (('top', 'front'), ('bottom', 'rear')):
                X.render(pcb, a.renders / f'{name}-{view}.png', side, 500, 1800)


if __name__ == '__main__':
    main()
