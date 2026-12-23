#!/usr/bin/env python3
"""KiCad checks of the committed 1U board: DRC with parity, nets, reproducible files (KiCad's python + trimesh).

    /usr/bin/python3 hardware/tzdm-p-mult-1u/test/check_board.py
"""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
VARIANT = Path(__file__).resolve().parents[1]
ROOT = VARIANT.parents[1]
sys.path[:0] = [str(VARIANT / 'cad'), str(ROOT / 'hardware/shared/gen')]
import board_tools as T  # noqa: E402
import exports as X  # noqa: E402
import layout as L  # noqa: E402
import verify  # noqa: E402

SOURCES = {'layout.py', 'panel.py', 'build.py', 'width_study.py', 'fp-lib-table', 'sym-lib-table'}
PUBLIC = Path(f'doc/public/img/{L.VARIANT}/layout.svg')


def fail(*lines):
    raise SystemExit('FAIL ' + '\n  '.join(lines))


def outputs(root: Path) -> dict[str, bytes]:
    cad = root / 'hardware' / L.VARIANT / 'cad'
    files = [p for p in [*cad.rglob('*'), root / PUBLIC]
             if p.is_file() and p.name not in SOURCES and p.suffix not in ('.kicad_prl', '.lck')]
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in files}


def rebuild(work: Path, edit=lambda source: source) -> Path:
    """Fresh build in a copy of the hardware folder, with every generated file removed first."""
    shutil.copytree(ROOT / 'hardware', work / 'hardware', ignore=shutil.ignore_patterns('*.lck'))
    cad = work / 'hardware' / L.VARIANT / 'cad'
    for name in ('drawings', 'fab', 'assembly'):
        shutil.rmtree(cad / name, ignore_errors=True)
    for f in [*cad.glob('*.kicad_pcb'), *cad.glob('*.kicad_dru'), *cad.glob('*-panel.kicad_pro')]:
        f.unlink()
    layout = cad / 'layout.py'
    source = layout.read_text()
    layout.write_text(edit(source))
    subprocess.run([sys.executable, str(cad / 'build.py')], check=True)
    return cad / f'{L.VARIANT}.kicad_pcb'


def findings(pcb: Path) -> list[str]:
    return T.drc(pcb) + verify.check_nets(L.VARIANT, T.pad_nets(pcb))


def swap(old: str, new: str):
    def edit(source):
        if source.count(old) != 1:
            fail(f'mutation target not found once: {old}')
        return source.replace(old, new)
    return edit


# label: (edit of layout.py, text that a finding must contain)
FAULTS = {
    'an open tip bus': (swap('    [(TIP_X[0], LANE_Y), (TIP_X[1], LANE_Y)],\n', ''), 'unconnected_items'),
    'a tip track across a sleeve pad': (swap('LANE_Y = PANEL_H / 2', "LANE_Y = JACKS['J1'][1]"), 'shorting_items'),
    'the first planned 24.4 board': (swap('BOARD_W, BOARD_H = 24.80', 'BOARD_W, BOARD_H = 24.40'), 'copper_edge_clearance'),
}


def main() -> int:
    pcb = VARIANT / f'cad/{L.VARIANT}.kicad_pcb'
    found = findings(pcb) + T.drc(pcb.with_name(f'{L.VARIANT}-panel.kicad_pcb'), parity=False)
    if found:
        fail('board or panel', *found)
    print('PASS DRC: 0 violations, 0 unconnected, 0 parity on the board; 0 violations on the panel; nets match')
    placed = {r: (round(j['x'] - T.ORIGIN[0], 4), round(j['y'] - T.ORIGIN[1], 4), j['rot'] % 360) for r, j in X.jacks(pcb).items()}
    want = {r: (round(x, 4), round(y, 4), rot % 360) for r, (x, y, rot) in L.JACKS.items()}
    if placed != want:
        fail(f'jacks at {placed}, layout.py gives {want}')
    with tempfile.TemporaryDirectory() as d:
        rebuild(Path(d) / 'same')
        have, fresh = outputs(ROOT), outputs(Path(d) / 'same')
        differ = sorted(n for n in have.keys() | fresh.keys() if have.get(n) != fresh.get(n))
        if differ:
            fail('committed files differ from a fresh build:', *differ)
        print(f'PASS rebuild: {len(fresh)} files identical, including the assembly model and the parts list')
        for i, (label, (edit, text)) in enumerate(FAULTS.items()):
            if not any(text in f for f in findings(rebuild(Path(d) / str(i), edit))):
                fail(f'accepts {label}')
            print(f'PASS rejects {label}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
