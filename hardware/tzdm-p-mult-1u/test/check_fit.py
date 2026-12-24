#!/usr/bin/env python3
"""Mechanical checks of the committed 1U board and panel files (standard library only).

    python3 hardware/tzdm-p-mult-1u/test/check_fit.py [--write]

Reads the saved KiCad files, not layout.py, and compares each result with test/fit-report.md. --write updates the
report. Every check is then shown to fail on a faulty design. "Worst" subtracts the tolerances listed below. Nothing
here is fit proof: no jack, panel or nut has been measured.
"""
from __future__ import annotations

import copy
from itertools import combinations
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
CAD = HERE.parent / 'cad'
sys.path[:0] = [str(CAD), str(HERE.parents[1] / 'shared/gen')]
import layout as L  # noqa: E402
import model_geometry as G  # noqa: E402
import spec  # noqa: E402
from core import child, children, parse  # noqa: E402

REPORT = HERE / 'fit-report.md'
ORIGIN = 100.0          # board_tools.ORIGIN
EPS = 1e-4
BODY_TOL = G.P['tolerance']
EDGE_TOL = 0.10         # JLCPCB regular routing +/-0.2 on a dimension, so 0.1 per edge; also assumed for the panel
BORE_TOL = 0.10         # trial, as on tzdm-ao
SHIFT = (L.JACK_BORE_D - G.P['thread_d'] + BORE_TOL + BODY_TOL) / 2  # farthest the threads can move in the bores
FIX_PLAY = (L.FIX_D - 3.0) / 2  # M3 screw, trial: the panel can sit this far off the rail centre. Sideways it is lined up by hand to the same 0.1
SCREW_HEAD_D = 5.5      # trial
PLUG_D, WIDE_PLUG_D = 8.0, 10.0  # trial
SWEEP = 0.6             # trial allowance on plug diameters and positions, as on tzdm-ao
NUT_TOL = 0.10          # trial
PANELS = {'1.5 mm aluminium': (1.5, 0.10)}  # aluminium tolerance is a trial
BOARD_T_TOL = 0.16


def numbers(node, *keys):
    return [tuple(float(v) for v in child(node, k)[1:3]) for k in keys]


def outline(tree):
    points = [p for g in children(tree, 'gr_line') if child(g, 'layer')[1] == 'Edge.Cuts' for p in numbers(g, 'start', 'end')]
    xs, ys = zip(*points)
    return tuple(round(v - ORIGIN, 4) for v in (min(xs), min(ys), max(xs), max(ys)))


def read() -> dict:
    board, panel = (parse((CAD / f'{L.VARIANT}{s}.kicad_pcb').read_text()) for s in ('', '-panel'))
    jacks, holes = {}, {}
    for tree in (board, panel):
        for fp in children(tree, 'footprint'):
            ref = next(p[2] for p in children(fp, 'property') if p[1] == 'Reference')
            at = [float(v) for v in child(fp, 'at')[1:]]
            x, y, rot = round(at[0] - ORIGIN, 4), round(at[1] - ORIGIN, 4), (at + [0.0])[2] % 360
            if tree is board:
                jacks[ref] = (x, y, rot)
            else:
                holes[ref] = (x, y, *map(float, drill[2:4] if (drill := child(children(fp, 'pad')[0], 'drill'))[1] == 'oval' else drill[1:2]))
    return dict(jacks=jacks, holes=holes, board=outline(board), panel=outline(panel),
                board_t=float(child(child(board, 'general'), 'thickness')[1]), panels=copy.deepcopy(PANELS))


def edge_gap(shape, box):
    """Smallest distance (x, y) from a shape to the inside of a box."""
    if shape[0] == 'circle':
        _, x, y, d = shape
        shape = ('rect', x - d / 2, y - d / 2, x + d / 2, y + d / 2)
    return min(shape[1] - box[0], box[2] - shape[3]), min(shape[2] - box[1], box[3] - shape[4])


def evaluate(d: dict) -> list[tuple]:
    """(key, text, nominal, worst, limit on worst); a limit of None only reports."""
    rows = []
    add = lambda key, text, nominal, loss, limit: rows.append((key, text, nominal, nominal - loss, limit))
    jacks, holes = d['jacks'], d['holes']
    if set(jacks) != set(spec.groups(L.VARIANT)['A']) or set(holes) != {'H1', 'H2', *(f'B_{r}' for r in jacks)}:
        raise SystemExit(f'unexpected parts {sorted(jacks)} or holes {sorted(holes)}')
    pw, ph = d['panel'][2] - d['panel'][0], d['panel'][3] - d['panel'][1]
    body = {r: G.place(G.BODY, *j) for r, j in jacks.items()}
    pad = {(r, n): G.place(G.pad_shape(n), *j) for r, j in jacks.items() for n in G.pads()}
    tab = {r: G.place(next(f['shape'] for f in G.jack_shell() if f['name'] == 'sleeve-tab'), *j) for r, j in jacks.items()}
    pairs = list(combinations(sorted(jacks), 2))
    both = pairs + [(b, a) for a, b in pairs]
    disc = lambda r, dia: ('circle', *jacks[r][:2], dia)
    screws = [('circle', x + slide, y, SCREW_HEAD_D) for x, y, length, _ in map(holes.get, ('H1', 'H2')) for slide in ((3.0 - length) / 2, 0, (length - 3.0) / 2)]  # both ends of the slot too

    add('panel size', f'Panel is {L.PANEL_W:.2f} x {L.PANEL_H:.2f}', -max(abs(pw - L.PANEL_W), abs(ph - L.PANEL_H)), 0, 0)
    slots = [holes['H1'], holes['H2']]
    off = max(abs(a - b) for slot, want in zip(slots, L.FIX) for a, b in zip(slot, (*want, L.FIX_L, L.FIX_D)))
    add('screw slots', f'Screw slots {L.FIX_L} x {L.FIX_D}, top right and bottom left, {L.FIX_X} from the side and 3.0 from the edge', -off, 0, -0.01)
    add('slot to side', 'Panel material beside a screw slot, at its round end', min(min(x, L.PANEL_W - x) - length / 2 for x, _, length, _ in slots), EDGE_TOL + BORE_TOL / 2, 0.5)
    apart = abs(slots[0][0] - slots[1][0])
    add('slot on strip', 'Play of an M3 screw in both slots on a threaded strip, holes every 5.08. Below 0 the screw must be thinner than 3.0; sliding nuts have no such limit',
        (min(s[2] for s in slots) - 3.0 - abs(apart - L.HP * round(apart / L.HP))) / 2, 0, -0.1)
    add('bore axis', 'Panel bore to jack axis offset, limit 0.05', -max(math.dist(holes[f'B_{r}'][:2], j[:2]) for r, j in jacks.items()), 0, -0.05)
    add('bore play', 'Radial play of the thread in its bore', min((holes[f'B_{r}'][2] - G.P['thread_d']) / 2 for r in jacks),
        (BORE_TOL + BODY_TOL) / 2, 0)
    add('step', 'Step of the jack beyond the edge of its hole, at the corners', math.hypot(G.P['step_w'], G.P['step_l']) / 2 - max(holes[f'B_{r}'][2] for r in jacks) / 2, SHIFT + BODY_TOL / 2, 0.5)

    add('body to body', 'Jack body to jack body', min(G.clearance(body[a], body[b]) for a, b in pairs), 2 * BODY_TOL, 0)
    add('sleeve pad to body', 'Sleeve pad copper to another jack body', min(G.clearance(pad[a, 'S'], body[b]) for a, b in both), BODY_TOL, 0)
    add('sleeve tab to body', 'Sleeve tab to another jack body', min(G.clearance(tab[a], body[b]) for a, b in both), 2 * BODY_TOL, 0)
    add('sleeve pads', 'Sleeve pad to sleeve pad of another jack (both GND)', min(G.clearance(pad[a, 'S'], pad[b, 'S']) for a, b in pairs), 0, 0.15)
    add('pads of different nets', 'Closest pads of different jacks on different nets',
        min(G.clearance(pad[a, m], pad[b, n]) for a, b in both for m in G.pads() for n in G.pads() if m != n or m == 'TN'), 0, 0.15)

    gaps = [edge_gap(s, d['board']) for s in body.values()]
    add('body to board side', 'Jack body to board edge, sides', min(g[0] for g in gaps), BODY_TOL + EDGE_TOL, 0)
    add('body to board top', 'Jack body to board edge, top and bottom', min(g[1] for g in gaps), BODY_TOL + EDGE_TOL, 0)
    add('pad to board edge', 'Pad copper to board edge (JLCPCB minimum 0.20)', min(min(edge_gap(s, d['board'])) for s in pad.values()), EDGE_TOL, 0.20)
    side, _ = edge_gap(('rect', *d['board']), d['panel'])
    add('board to face', 'Board to panel side edge, jacks centred (the 25.40 slot is 0.40 wider than the panel)', side, 2 * EDGE_TOL, -0.10)
    add('board to face, shifted', 'Same, jacks pushed fully sideways, reported only', side, 2 * EDGE_TOL + SHIFT, None)
    lip = (d['panel'][3] - L.RAIL_OPENING) / 2
    rails = (-math.inf, lip, math.inf, lip + L.RAIL_OPENING)
    add('board to rail', 'Board to rail lip, jacks centred', edge_gap(('rect', *d['board']), rails)[1], EDGE_TOL + FIX_PLAY, 0)
    add('board to rail, shifted', 'Same, jacks pushed fully up or down, reported only', edge_gap(('rect', *d['board']), rails)[1], EDGE_TOL + FIX_PLAY + SHIFT, None)
    # The larger bores let the board sit off centre; the body then meets the rail, so centre the threads before the nuts are tightened.
    add('body to rail', 'Jack body to rail lip, jacks centred', min(edge_gap(s, rails)[1] for s in body.values()), BODY_TOL + FIX_PLAY, 0)
    add('body to rail, shifted', 'Same, jacks pushed fully up or down, reported only', min(edge_gap(s, rails)[1] for s in body.values()), BODY_TOL + FIX_PLAY + SHIFT, None)

    add('nuts', f'Washer to washer (dia {G.P["washer_d"]:g})', min(G.clearance(disc(a, G.P['washer_d']), disc(b, G.P['washer_d'])) for a, b in pairs), 2 * NUT_TOL, 0.5)
    add('plugs', f'Plug to plug (dia {PLUG_D:g} trial)', min(G.clearance(disc(a, PLUG_D), disc(b, PLUG_D)) for a, b in pairs), SWEEP, 0)
    add('screw to plug', f'Screw head (dia {SCREW_HEAD_D} trial) to plug (dia {PLUG_D:g})', min(G.clearance(s, disc(r, PLUG_D)) for s in screws for r in jacks), SWEEP, 0)
    add('plug to face', f'Plug (dia {PLUG_D:g}) inside the panel side edge', min(edge_gap(disc(r, PLUG_D), d['panel'])[0] for r in jacks), SWEEP + EDGE_TOL, 0)
    add('wide plugs', f'Plug to plug (dia {WIDE_PLUG_D:g}), reported only', min(G.clearance(disc(a, WIDE_PLUG_D), disc(b, WIDE_PLUG_D)) for a, b in pairs), SWEEP, None)
    add('screw to wide plug', f'Screw head to plug (dia {WIDE_PLUG_D:g}), reported only', min(G.clearance(s, disc(r, WIDE_PLUG_D)) for s in screws for r in jacks), SWEEP, None)

    for name, (t, tol) in d['panels'].items():
        add(f'thread {name}', f'Thread left in front of the trial nut, {name} panel', G.P['bushing_h'] - G.P['collar_h'] - t - G.P['washer_h'] - G.P['nut_h'],
            BODY_TOL + tol + NUT_TOL, 0.3)
    add('terminals', 'Terminal length past the board rear', G.P['terminal_len'] - d['board_t'], BODY_TOL + BOARD_T_TOL, 0.5)
    return rows


def failures(rows):
    return [key for key, _, _, worst, limit in rows if limit is not None and worst < limit - EPS]


def report(d: dict, rows) -> str:
    depth = G.FRONT_Z + G.P['terminal_len']
    box = d['board']
    f = lambda v: f'{v + 0.0:.3f}'.replace('-0.000', '0.000')
    lines = ['# 1U fit report', '', 'Generated by `check_fit.py --write` from the committed board and panel files. Millimetres.', '',
             f'Board {box[2] - box[0]:.2f} x {box[3] - box[1]:.2f} x {d["board_t"]}. Panel {d["panel"][2]:.2f} x {d["panel"][3]:.2f}. '
             f'Depth behind the panel {depth:.1f} nominal, {depth + 2 * BODY_TOL:.1f} worst (board to panel {G.FRONT_Z:g} + terminals {G.P["terminal_len"]}).', '',
             '| Jack | X | Y | Rotation |', '| --- | --- | --- | --- |',
             *(f'| {r} | {x:.2f} | {y:.3f} | {rot:g} |' for r, (x, y, rot) in sorted(d['jacks'].items())), '',
             '| Check | Nominal | Worst | Limit on worst |', '| --- | --- | --- | --- |',
             *(f'| {text} | {f(n)} | {f(w)} | {"none" if lim is None else f"{lim:.2f}"} |' for _, text, n, w, lim in rows), '',
             'Offsets and size errors are shown as negative numbers.', '',
             f'Tolerances: jack body {BODY_TOL} per edge (drawing), board and panel outline {EDGE_TOL} per edge (JLCPCB regular routing, ±0.2 per dimension, read '
             f'2026-12-22), bore {BORE_TOL} on diameter, largest jack shift in the bores {SHIFT:.3f}, panel shift on M3 screws {FIX_PLAY:.2f}, plugs {SWEEP}, nut {NUT_TOL}. Nut, washer, screw head, plug and '
             'bore values are project trials without a supplier source.', '']
    return '\n'.join(lines)


def change(d, **kw):
    out = copy.deepcopy(d)
    for path, value in kw.items():
        out[path] = value
    return out


def mutations(d):
    jacks, holes, (x0, y0, x1, y1) = d['jacks'], d['holes'], d['board']
    move = lambda ref, dx=0.0, dy=0.0, turn=0: change(d, jacks={**jacks, ref: (jacks[ref][0] + dx, jacks[ref][1] + dy, (jacks[ref][2] + turn) % 360)})
    drill = lambda **kw: change(d, holes={**holes, **kw})
    bx, by, bd = holes['B_J1']
    yield 'panel 0.5 too wide', 'panel size', change(d, panel=(0.0, 0.0, L.PANEL_W + 0.5, L.PANEL_H))
    yield 'slot shifted 0.5', 'screw slots', drill(H1=(holes['H1'][0] - 0.5, *holes['H1'][1:]))
    yield 'slot 0.4 nearer to the side', 'slot to side', drill(H2=(holes['H2'][0] - 0.4, *holes['H2'][1:]))
    yield 'round hole in place of a slot', 'slot on strip', drill(H1=(*holes['H1'][:2], L.FIX_D, L.FIX_D))
    yield 'bore shifted 0.2', 'bore axis', drill(B_J1=(bx + 0.2, by, bd))
    yield 'bore too small', 'bore play', drill(B_J1=(bx, by, 6.2))
    yield 'bore too wide for the step', 'step', drill(B_J1=(bx, by, 9.0))
    yield 'J3 raised 0.8', 'body to body', move('J3', dy=-0.8)
    yield 'J2 moved 0.2 inward', 'sleeve pad to body', move('J2', dx=-0.2)
    yield 'J2 moved 1.5 inward', 'sleeve tab to body', move('J2', dx=-1.5)
    yield 'J2 raised 0.2', 'sleeve pads', move('J2', dy=-0.2)
    yield 'J2 moved 0.5 inward and 1.5 up', 'pads of different nets', move('J2', dx=-0.5, dy=-1.5)
    yield 'J1 moved 0.2 outward', 'body to board side', move('J1', dx=-0.2)
    yield 'J1 raised 0.2', 'body to board top', move('J1', dy=-0.2)
    yield 'board 24.4 wide, as first planned', 'pad to board edge', change(d, board=(x0 + 0.2, y0, x1 - 0.2, y1))
    yield 'board 25.2 wide', 'board to face', change(d, board=(x0 - 0.2, y0, x1 + 0.2, y1))
    yield 'board 22.2 high', 'board to rail', change(d, board=(x0, y0 - 0.3, x1, y1 + 0.3))
    yield 'J1 raised 0.6', 'body to rail', move('J1', dy=-0.6)
    yield 'J3 raised 1.6', 'nuts', move('J3', dy=-1.6)
    yield 'J3 raised 1.5', 'plugs', move('J3', dy=-1.5)
    yield 'slot 9.0 higher', 'screw to plug', drill(H2=(9.0, holes['H2'][1] - 9.0, L.FIX_L, L.FIX_D))
    yield 'J1 moved 2.0 outward', 'plug to face', move('J1', dx=-2.0)
    yield 'panel 3.0 thick', 'thread 1.5 mm aluminium', change(d, panels={**d['panels'], '1.5 mm aluminium': (3.0, 0.1)})
    yield 'board 3.0 thick', 'terminals', change(d, board_t=3.0)


def main() -> int:
    d = read()
    rows = evaluate(d)
    for key in (bad := failures(rows)):
        print(f'FAIL {key}: {next(r[2:] for r in rows if r[0] == key)}')
    if bad:
        return 1
    text = report(d, rows)
    if '--write' in sys.argv[1:]:
        REPORT.write_text(text)
    if not REPORT.exists() or REPORT.read_text() != text:
        print('FAIL test/fit-report.md is stale; run check_fit.py --write')
        return 1
    limited = {r[0] for r in rows if r[4] is not None}
    print(f'PASS fit: {len(limited)} checks, report current')
    seen = set()
    for label, key, broken in mutations(d):
        if key not in failures(evaluate(broken)):
            print(f'FAIL {key} accepts: {label}')
            return 1
        seen.add(key)
    if seen != limited:
        print(f'FAIL checks without a failing case: {sorted(limited - seen)}')
        return 1
    print(f'PASS every fit check rejects a faulty design ({len(limited)} of {len(limited)})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
