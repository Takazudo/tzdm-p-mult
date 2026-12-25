"""The circuit: one sheet of four connected jacks, used once by the 1U variant and twice by the 3U variant.

This is the only maintained electrical source. Every pin of every jack is listed; None is a deliberate no-connect.
"""
from __future__ import annotations

from core import Instance, Part

LIB = 'tzdm-p-mult'
SHEET = 'mult4'
FOOTPRINT = 'Jack_3.5mm_HOAUC_PJ301CM'
JACKS = 4
GND = 'GND'
TIP = 'TIP'  # local to each sheet instance: /A/TIP and /B/TIP are separate nets

VARIANTS = {
    'tzdm-p-mult-1u': ('tzdm-p-mult-1u: one group of 4 connected jacks, Intellijel 1U', (Instance('A', 0),)),
    'tzdm-p-mult-3u': ('tzdm-p-mult-3u: two separate groups of 4 connected jacks, Eurorack 3U', (Instance('A', 0), Instance('B', 4))),
}


def parts() -> list[Part]:
    return [Part('J', n, 60.96 + 45.72 * (n - 1), 60.96, {'T': TIP, 'S': GND, 'TN': None}, 'PJ301CM', f'{LIB}:{FOOTPRINT}',
                 {'MPN': 'HYCW-PJ301CM-146B', 'Manufacturer': 'HOAUC', 'LCSC': 'C56407603'}) for n in range(1, JACKS + 1)]


def groups(variant: str) -> dict[str, list[str]]:
    """Group name to its jack references, in order."""
    return {i.name: [f'J{n + i.first}' for n in range(1, JACKS + 1)] for i in VARIANTS[variant][1]}


def nets(variant: str) -> dict[tuple[str, str], str | None]:
    """(reference, pin) to KiCad net name; None is unconnected."""
    out = {}
    for group, refs in groups(variant).items():
        for ref in refs:
            out |= {(ref, 'T'): f'/{group}/{TIP}', (ref, 'S'): GND, (ref, 'TN'): None}
    return out
