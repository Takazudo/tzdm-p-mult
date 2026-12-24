#!/usr/bin/env python3
"""End-to-end check of the shared board tools on throwaway boards (KiCad's python + trimesh).

    /usr/bin/python3 hardware/shared/test/test_tools.py [--keep DIR]

Builds a widely spaced trial board and panel per variant in a temporary copy of the hardware folder, then requires:
clean DRC with schematic parity, board nets that match the specification, identical bytes on a second build, an
assembly model with every jack in it, and a finding for an open tip bus and for a short between groups. The trial
spacing is not a design: each variant's own geometry lives in its cad folder.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]


def build(T, cad: Path, variant: str, fault: str = ''):
    groups = T.spec.groups(variant)
    refs = [r for members in groups.values() for r in members]
    positions = {r: (8.0, 10.0 + 16.0 * i, 0.0) for i, r in enumerate(refs)}
    height = 16.0 * len(refs) + 4.0
    board = T.new_board(1.6, f'{variant} tool trial', 'trial')
    T.place_jacks(board, variant, positions)
    T.outline(board, 0, 0, 16, height)
    for group, members in groups.items():
        ys = [positions[r][1] + 4.92 for r in members]
        T.track(board, f'/{group}/TIP', [(8.0, ys[0]), (2.0, ys[0]), (2.0, ys[-1]), (8.0, ys[-1])])
        for y in ys[1:-1] if fault != 'open' else []:
            T.track(board, f'/{group}/TIP', [(2.0, y), (8.0, y)])
    if fault == 'short':
        T.track(board, '/A/TIP', [(2.0, 60.0), (2.0, 90.0)])
    T.gnd_pour(board, 0.5, 0.5, 15.5, height - 0.5)
    T.text(board, variant[-2:].upper(), 12.5, 2.0)
    pcb, panel = cad / f'{variant}.kicad_pcb', cad / f'{variant}-panel.kicad_pcb'
    T.save(board, pcb, T.INTERLOCKED_JACKS)
    front = T.new_board(1.6, f'{variant} panel trial', 'trial')
    T.outline(front, -1, -1, 17, height + 1)
    for r, (x, y, _) in positions.items():
        T.npth(front, f'H{r[1:]}', x, y, 6.2, r)
    T.panel_project(panel.with_suffix('.kicad_pro'))
    T.save(front, panel, None)
    return pcb, panel


def exercise(T, X, G, verify, work: Path, variant: str) -> None:
    cad = work / 'hardware' / variant / 'cad'
    project = (cad / f'{variant}.kicad_pro').read_bytes()
    pcb, panel = build(T, cad, variant)
    findings = T.drc(pcb) + T.drc(panel, parity=False) + verify.check_nets(variant, T.pad_nets(pcb))
    if findings:
        raise SystemExit(f'FAIL {variant}:\n  ' + '\n  '.join(findings))
    first = (pcb.read_bytes(), panel.read_bytes())
    build(T, cad, variant)
    assert (pcb.read_bytes(), panel.read_bytes()) == first, 'second build differs'
    assert (cad / f'{variant}.kicad_pro').read_bytes() == project, 'project file changed'
    out = work / 'out' / variant
    out.mkdir(parents=True)
    placed = {r: (j['x'], j['y'], j['rot']) for r, j in X.jacks(pcb).items()}
    for name in ('a.glb', 'b.glb'):
        G.write_glb(pcb, panel, out / name, placed, 1.6, 1.6)
    glb = (out / 'a.glb').read_bytes()
    assert glb == (out / 'b.glb').read_bytes(), 'second model differs'
    nodes = {n.get('name', '') for n in json.loads(glb[20:20 + struct.unpack('<I', glb[12:16])[0]])['nodes']}
    assert {f'{r}~body~front~derived' for r in placed} <= nodes, 'a jack is missing from the model'
    assert X.gerbers(pcb, out / 'gerber')
    X.bom(pcb, out / 'bom.csv')
    X.placement(pcb, out / 'placement.csv')
    X.check_placement(pcb, out / 'bom.csv', out / 'placement.csv')
    X.assembly_drawing(pcb, out / 'assembly.svg', variant)
    X.layer_svg(pcb, out / 'rear.svg', 'B.Cu,B.Silkscreen,Edge.Cuts', mirror=True)
    X.render(pcb, out / 'front.png', 'top', 600, 900)
    print(f'PASS {variant}: DRC and parity clean, nets match, rebuild identical, model holds {len(placed)} jacks')
    faults = {'open': ('unconnected_items',)}
    if len(T.spec.groups(variant)) > 1:
        faults['short'] = ('[/A/TIP]', '[/B/TIP]')
    for fault, want in faults.items():
        broken, _ = build(T, cad, variant, fault)
        if not any(all(w in f for w in want) for f in T.drc(broken)):
            raise SystemExit(f'FAIL {variant}: {fault} was not reported')
        print(f'PASS {variant}: rejects ' + ('an open tip bus' if fault == 'open' else 'a short between the groups'))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep', type=Path, help='new directory to keep the trial files in')
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        work = a.keep or Path(d) / 'work'
        shutil.copytree(ROOT / 'hardware', work / 'hardware', ignore=shutil.ignore_patterns('*.lck'))
        sys.path.insert(0, str(work / 'hardware/shared/gen'))
        import board_tools
        import exports
        import model_geometry
        import verify
        for variant in board_tools.spec.VARIANTS:
            exercise(board_tools, exports, model_geometry, verify, work, variant)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
