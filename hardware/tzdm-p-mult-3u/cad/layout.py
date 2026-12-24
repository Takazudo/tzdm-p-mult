"""Geometry of the 3U board and panel: the only maintained source. Standard library only.

Front-view panel millimetres, X right, Y down, origin at the top left corner of the panel.
"""
from __future__ import annotations

VARIANT = 'tzdm-p-mult-3u'
REVISION = 'r1'
GROUPS = {'A': ('J1', 'J2', 'J3', 'J4'), 'B': ('J5', 'J6', 'J7', 'J8')}

# Doepfer A-100 construction details (https://doepfer.de/a100_man/a100m_e.htm): 2HP face width, 3U height,
# hole diameter and hole Y.
HP = 2
HP_PITCH = 5.08
PANEL_W, PANEL_H = 9.80, 128.50
PANEL_T = 1.5                       # black anodised aluminium: https://tzdm.zudolab.dev/docs/architecture/panels/
FIX_L, FIX_D = 5.2, 3.2             # M3 slots, long side across the panel
FIX = {'H1': (6.295, 3.0), 'H2': (3.505, 125.5)}   # top right and bottom left; logo and name use the other two corners
JACK_BORE_D = 7.0                   # thread 6.0; the washer in front hides the rest: https://tzdm.zudolab.dev/docs/architecture/panels/

BOARD_T = 1.6
BOARD_W, BOARD_H = 9.0, 109.8       # 110 is the project height limit; 0.2 is left for the routed edge
BOARD_X = ((PANEL_W - BOARD_W) / 2, (PANEL_W + BOARD_W) / 2)
BOARD_Y = ((PANEL_H - BOARD_H) / 2, (PANEL_H + BOARD_H) / 2)

JACK_X = PANEL_W / 2
JACK_Y0 = 17.07
JACK_PITCH = 13.68
# reference: (x, y, KiCad rotation); rotation 0 has the sleeve pad up
JACKS = {ref: (JACK_X, round(JACK_Y0 + JACK_PITCH * i, 3), 0.0)
         for i, ref in enumerate(r for refs in GROUPS.values() for r in refs)}

TRACK_W = 0.8
BUS_X = 2.0                         # tip bus on the rear copper, left of the pads in the front view
POUR_INSET = 0.5
