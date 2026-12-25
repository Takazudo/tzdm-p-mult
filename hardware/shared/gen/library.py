#!/usr/bin/env python3
"""Project symbol, footprint and 3D model library.

    python3 library.py --central PATH   # rebuild from a tzdm-central checkout at CENTRAL_COMMIT
    python3 library.py --check     # offline: committed files match the receipt and the generated model
    python3 library.py --check --central PATH   # also rebuild from the checkout and compare

The symbol and footprint are copies of the tzdm-central ones with only the library name changed: pads and drills are
untouched. The WRL model is generated from the drawing-derived features in model_geometry.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spec  # noqa: E402
from core import block  # noqa: E402

LIBDIR = HERE.parent / 'lib'
CENTRAL_COMMIT = '70f7b1be24107650977f50a60f91b6d41b603843'
SYM = f'{spec.LIB}.kicad_sym'
FP = f'{spec.LIB}.pretty/{spec.FOOTPRINT}.kicad_mod'
WRL = f'{spec.LIB}.3dshapes/{spec.FOOTPRINT}.wrl'
RECEIPT = 'library-receipts.json'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def wrl() -> bytes:
    import model_geometry
    return model_geometry.wrl().encode()


def build(central: Path) -> dict[str, bytes]:
    def show(path):
        return subprocess.run(['git', '-C', str(central), 'show', f'{CENTRAL_COMMIT}:{path}'], check=True, capture_output=True).stdout
    sources = {SYM: 'catalog/symbols/PJ301CM.kicad_sym', FP: f'catalog/footprints/{spec.FOOTPRINT}.kicad_mod'}
    raw = {k: show(p) for k, p in sources.items()}
    symbol = block(raw[SYM].decode(), '(symbol "PJ301CM"').replace('tzdm-central:', f'{spec.LIB}:')
    out = {
        SYM: ('(kicad_symbol_lib\n  (version 20241209)\n  (generator "tzdm_p_mult_library")\n  (generator_version "10.0")\n  '
              + symbol + '\n)\n').encode(),
        FP: raw[FP].replace(b'/shared/lib/tzdm-central.3dshapes/', f'/shared/lib/{spec.LIB}.3dshapes/'.encode()),
        WRL: wrl(),
    }
    receipt = {
        'source': {'repository': 'https://github.com/Takazudo/tzdm-central', 'commit': CENTRAL_COMMIT},
        'files': {k: {'sha256': sha(v), **({'from': sources[k], 'source_sha256': sha(raw[k]), 'change': 'library name only'}
                                         if k in sources else {'generated_by': 'hardware/shared/gen/model_geometry.py'})}
                  for k, v in out.items()},
    }
    return out | {RECEIPT: (json.dumps(receipt, indent=2) + '\n').encode()}


def check() -> list[str]:
    receipt = json.loads((LIBDIR / RECEIPT).read_text())
    problems = [f'{k}: differs from the receipt' for k, v in receipt['files'].items() if sha((LIBDIR / k).read_bytes()) != v['sha256']]
    present = {str(p.relative_to(LIBDIR)) for p in LIBDIR.rglob('*') if p.is_file()}
    problems += [f'{k}: not in the receipt' for k in sorted(present - set(receipt['files']) - {RECEIPT})]
    if (LIBDIR / WRL).read_bytes() != wrl():
        problems.append(f'{WRL}: differs from model_geometry.py')
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--central', type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    if not a.check and not a.central:
        ap.error('--central PATH is required to rebuild')
    files = build(a.central) if a.central else {}
    if a.check:
        problems = check() + [f'{k}: differs from a rebuild' for k, v in files.items() if (LIBDIR / k).read_bytes() != v]
        for p in problems:
            print('FAIL', p)
        if not problems:
            print('PASS library matches its receipt' + (' and a rebuild from tzdm-central' if a.central else ''))
        return 1 if problems else 0
    for k, v in files.items():
        (LIBDIR / k).parent.mkdir(parents=True, exist_ok=True)
        (LIBDIR / k).write_bytes(v)
    print(f'{len(files)} files written')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
