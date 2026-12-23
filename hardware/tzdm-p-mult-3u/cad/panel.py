"""Names and signal path printed on the panel. The positions come from layout.py; panel_art.py draws the rest."""
from __future__ import annotations

import layout as L
import panel_art as A

PANEL = A.Panel(
    'p-mult', L.PANEL_W, L.PANEL_H, [A.Part(r, 'link', x, y, bore=L.JACK_BORE_D) for r, (x, y, _) in L.JACKS.items()],
    [list(pair) for refs in L.GROUPS.values() for pair in zip(refs, refs[1:])])
