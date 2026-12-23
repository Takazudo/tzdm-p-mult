#!/usr/bin/env python3
"""3U board checks with KiCad: rebuild, design rules, nets, copper isolation and failing mutations.

    /usr/bin/python3 hardware/tzdm-p-mult-3u/test/board.py
"""
from __future__ import annotations

import filecmp
from pathlib import Path
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[3]
VARIANT = 'tzdm-p-mult-3u'
SOURCES = {'layout.py', 'panel.py', 'build.py', 'width_study.py', 'width-study.md', 'fp-lib-table', 'sym-lib-table',
           f'{VARIANT}.kicad_pro', f'{VARIANT}.kicad_sch'}


def tree(cad: Path) -> set[str]:
    return {f.relative_to(cad).as_posix() for f in cad.rglob('*') if f.is_file() and f.suffix not in ('.pyc', '.kicad_prl', '.lck')}


def main() -> int:
    committed = REPO / 'hardware' / VARIANT / 'cad'
    with tempfile.TemporaryDirectory() as d:
        shutil.copytree(REPO / 'hardware', Path(d) / 'hardware', ignore=shutil.ignore_patterns('*.lck'))
        cad = Path(d) / 'hardware' / VARIANT / 'cad'
        for name in tree(cad) - SOURCES:
            (cad / name).unlink()
        sys.path[:0] = [str(cad), str(cad.parent / 'test')]
        import build as B
        import copper
        T, L = B.T, B.L

        B.build()
        B.export()
        if tree(cad) != tree(committed):
            raise SystemExit(f'FAIL generated files differ: {sorted(tree(cad) ^ tree(committed))}')
        _, changed, errors = filecmp.cmpfiles(cad, committed, sorted(tree(cad)), shallow=False)
        if changed or errors:
            raise SystemExit(f'FAIL rebuild differs from the committed files: {changed + errors}')
        print(f'PASS rebuild: {len(tree(cad) - SOURCES)} generated files are identical, with the assembly model and parts list')

        groups = T.spec.groups(VARIANT)
        assert {g: list(r) for g, r in L.GROUPS.items()} == groups, 'layout groups differ from the specification'
        import verify
        findings = (T.drc(B.PCB) + T.drc(B.PANEL, parity=False) + verify.check_nets(VARIANT, T.pad_nets(B.PCB))
                    + copper.check(B.PCB, groups))
        if findings:
            raise SystemExit('FAIL\n  ' + '\n  '.join(findings))
        print('PASS design rules with schematic parity: 0 violations, 0 unconnected; nets match the specification')
        print('PASS copper: A tips, B tips and sleeves are three separate pieces, and every switch pad is alone')

        tip = B.G.pads()['T']['at'][1]
        a, b = (L.JACKS[r][1] + tip for r in ('J4', 'J5'))

        def bridge(pcb):  # drawn on net A, so only its copper tells
            T.track(pcb, '/A/TIP', [(L.BUS_X, a), (L.BUS_X, b)])

        def cut(pcb):
            for t in list(pcb.GetTracks()):
                if min(t.GetStart().y, t.GetEnd().y) < T.at(0, a - 3)[1] < max(t.GetStart().y, t.GetEnd().y):
                    pcb.Delete(t)

        def no_ground(pcb):
            for z in list(pcb.Zones()):
                pcb.Delete(z)

        def switch(pcb):
            y = L.JACKS['J2'][1] + B.G.pads()['TN']['at'][1]
            T.track(pcb, '/A/TIP', [(L.JACK_X, y), (L.BUS_X, y)])

        faults = {'a bridge between the groups': (bridge, 'group A tips'), 'a cut tip bus': (cut, 'group A tips'),
                  'missing ground copper': (no_ground, 'sleeves'), 'a connected switch pad': (switch, 'J2 switch pad')}
        for label, (change, want) in faults.items():
            pcb = B.draw_board()
            change(pcb)
            T.save(pcb, B.PCB, T.INTERLOCKED_JACKS)
            seen, rules = [f for f in copper.check(B.PCB, groups) if want in f], T.drc(B.PCB)
            if not seen or not rules:
                raise SystemExit(f'FAIL accepts {label}: copper {seen}, design rules {rules}')
            print(f'PASS rejects {label}: {seen[0]}; design rules report {len(rules)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
