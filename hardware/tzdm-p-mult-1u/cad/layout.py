"""Single geometry source of the tzdm-p-mult-1u board and panel (standard library only).

Front view in millimetres: origin at the panel's top-left corner, X right, Y down. Rotations are KiCad's.
"""
VARIANT = 'tzdm-p-mult-1u'
REVISION = '0.1'

# Intellijel 1U technical specifications (as read for tzdm-ao): 39.65 face, dia 3.2 fixing holes 3.0 from the top and
# bottom edges, the first 7.5 from the left edge, 22.5 between the rail lips.
PANEL_H = 39.65
RAIL_OPENING = 22.5
FIX_D = 3.2
FIX_Y = (3.0, PANEL_H - 3.0)
FIX_X0, HP = 7.5, 5.08
PANEL_W = 25.00           # 5HP. Project choice: Doepfer's width table has no 5HP row (4HP 20.00, 6HP 30.00)
FIX_X = FIX_X0 + HP       # the grid position nearest the panel centre, so one screw per edge holds the panel evenly

BOARD_W, BOARD_H = 24.80, 21.60
BOARD_X = (PANEL_W - BOARD_W) / 2
BOARD_Y = (PANEL_H - BOARD_H) / 2
BOARD = (BOARD_X, BOARD_Y, BOARD_X + BOARD_W, BOARD_Y + BOARD_H)

# Two facing columns, sleeve terminals inward. The right column sits STAGGER lower so that the sleeve pads interleave.
COLUMN = 12.20
PITCH = 10.00
STAGGER = 2.10
_X = ((PANEL_W - COLUMN) / 2, (PANEL_W + COLUMN) / 2)
_Y = (PANEL_H - PITCH - STAGGER) / 2
JACKS = {
    'J1': (_X[0], _Y, 270.0),
    'J2': (_X[1], _Y + STAGGER, 90.0),
    'J3': (_X[0], _Y + PITCH, 270.0),
    'J4': (_X[1], _Y + PITCH + STAGGER, 90.0),
}
JACK_BORE_D = 6.6         # thread dia 6 +/-0.15, as on tzdm-ao

BOARD_T = 1.6
PANEL_T = 1.6             # the modelled panel; the 2.0 aluminium option is reported by test/check_fit.py

# Rear copper: both tip pads of a column are joined along the board edge, and the columns through the free centre lane.
_TIP = 4.92
TIP_X = (_X[0] - _TIP, _X[1] + _TIP)
LANE_Y = PANEL_H / 2
TIP_TRACKS = [
    [(TIP_X[0], JACKS['J1'][1]), (TIP_X[0], JACKS['J3'][1])],
    [(TIP_X[1], JACKS['J2'][1]), (TIP_X[1], JACKS['J4'][1])],
    [(TIP_X[0], LANE_Y), (TIP_X[1], LANE_Y)],
]
TIP_WIDTH = 0.8
POUR_INSET = 0.5

# Rear silkscreen: (text, x, y)
_MID = PANEL_W / 2
SILK = [
    (VARIANT, _MID, BOARD[1] + 1.6),
    (f'rev {REVISION}', _MID, BOARD[3] - 1.6),
    ('TIP', TIP_X[0] + 2.4, LANE_Y - 1.4),
    ('TIP', TIP_X[1] - 2.4, LANE_Y - 1.4),
    ('GND', _MID, LANE_Y - 1.4),
    *((ref, x + (-0.8 if rot == 270 else 0.8), y) for ref, (x, y, rot) in JACKS.items()),
]
