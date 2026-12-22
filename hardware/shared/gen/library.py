#!/usr/bin/env python3
"""Project symbol, footprint and 3D model library.

    python3 library.py --ao PATH   # rebuild from a tzdm-ao checkout at AO_COMMIT
    python3 library.py --check     # offline: committed files match the receipt and the generated model
    python3 library.py --check --ao PATH   # also rebuild from the checkout and compare

The symbol and footprint are copies of the tzdm-ao ones with only the library name changed: pads and drills are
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
AO_COMMIT = 'ba6106f16a77505a587bb8daa672a2745f8407d5'
SYM = f'{spec.LIB}.kicad_sym'
FP = f'{spec.LIB}.pretty/{spec.FOOTPRINT}.kicad_mod'
WRL = f'{spec.LIB}.3dshapes/{spec.FOOTPRINT}.wrl'
RECEIPT = 'library-receipts.json'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def wrl() -> bytes:
    import model_geometry
    return model_geometry.wrl().encode()


def build(ao: Path) -> dict[str, bytes]:
    def show(path):
        return subprocess.run(['git', '-C', str(ao), 'show', f'{AO_COMMIT}:{path}'], check=True, capture_output=True).stdout
    sources = {SYM: 'hardware/shared/lib/tzdm-ao.kicad_sym', FP: f'hardware/shared/lib/tzdm-ao.pretty/{spec.FOOTPRINT}.kicad_mod'}
    raw = {k: show(p) for k, p in sources.items()}
    symbol = block(raw[SYM].decode(), '(symbol "WQP518MA"').replace('tzdm-ao:', f'{spec.LIB}:')
    out = {
        SYM: ('(kicad_symbol_lib\n  (version 20241209)\n  (generator "tzdm_p_mult_library")\n  (generator_version "10.0")\n  '
              + symbol + '\n)\n').encode(),
        FP: raw[FP].replace(b'/shared/lib/tzdm-ao.3dshapes/', f'/shared/lib/{spec.LIB}.3dshapes/'.encode()),
        WRL: wrl(),
    }
    receipt = {
        'source': {'repository': 'https://github.com/Takazudo/tzdm-ao', 'commit': AO_COMMIT},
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
    ap.add_argument('--ao', type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    if not a.check and not a.ao:
        ap.error('--ao PATH is required to rebuild')
    files = build(a.ao) if a.ao else {}
    if a.check:
        problems = check() + [f'{k}: differs from a rebuild' for k, v in files.items() if (LIBDIR / k).read_bytes() != v]
        for p in problems:
            print('FAIL', p)
        if not problems:
            print('PASS library matches its receipt' + (' and a rebuild from tzdm-ao' if a.ao else ''))
        return 1 if problems else 0
    for k, v in files.items():
        (LIBDIR / k).parent.mkdir(parents=True, exist_ok=True)
        (LIBDIR / k).write_bytes(v)
    print(f'{len(files)} files written')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
