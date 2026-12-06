"""Field node enclosure: every dimension that matters, in one place.

Units are millimetres. Axes: +Z up, +Y north, +X east. Z = 0 is the bottom of
the body (the face that sits on the print bed and that the lid closes against).
Change a number here, run build.py, and every part follows.
"""
from math import cos, radians, tan

# ---- printing -------------------------------------------------------------
WALL = 1.6          # 4 perimeters with a 0.4 nozzle: watertight in ASA

# ---- power ----------------------------------------------------------------
SOLAR = False       # False = 2 x AA lithium (chosen 2026-11-26). True adds the panel recess and wire slot.

# ---- rain collector -------------------------------------------------------
RA = 56.42          # aperture radius: exactly 100.0 cm2, so 1 mm of rain = 10 mL
LIPW = 1.6          # funnel lip wall
R_SI = RA + LIPW + 0.5      # body bore the funnel drops into
R_SO = R_SI + WALL          # body outer radius (about 120 mm across)
Z_P = 22.0          # tipping-bucket pivot height
TIP_DEG = 30.0      # bucket rest angle either side of level
NOZ_RI = 2.5        # funnel nozzle bore radius (5 mm hole)
NOZ_L = 3.0
Z_NOZ = Z_P + 27.0          # nozzle tip
Z_C0 = Z_NOZ + NOZ_L        # cone starts
Z_C1 = Z_C0 + (RA - NOZ_RI)  # cone reaches full aperture (45 degree cone)
Z_RIM = 130.0       # funnel rim = light window height
Z_SEAT = Z_RIM - 16.0       # top of body; funnel collar sits here

# ---- partition between the wet chamber and the dry bay ---------------------
Y_PART = -16.0      # wet-side face of the partition
Z_LEAN = 58.0       # above this the partition leans south at 45 deg under the cone

# ---- dry pod (south side) and solar face -----------------------------------
POD_HW = 50.0       # pod half width
POD_R = 10.0        # pod south corner radius
TILT = 60.0         # solar face tilt from horizontal (steep: winter sun, sheds dirt)
SOL_T = 2.4 if SOLAR else WALL      # south roof thickness (2.4 leaves 1.6 mm behind a panel recess)
Z_FRONT = 8.0       # height of the pod's vertical south lip
PANEL_L = 52.0      # solar panel: Voltaic P122, 52 x 52 x 2.6 mm
PANEL_W = 52.0
PANEL_T = 2.6
PANEL_X = -17.5     # panel centre, east-west
Y_POD_S = -94.0     # pod south face

# ---- light tower ------------------------------------------------------------
TW_INX, TW_INY = 27.0, 20.5     # inside of the tower (room for the board + plug)
TX, TY = 29.5, -72.0
WIN_T = 0.8         # printed diffuser window: 4 layers of white ASA
WIN_CB = 5.0        # corbel inside the tower top: shrinks the bridged window, blocks side light
TW_HEAD = 25.0      # top of the tower gets double walls over this height (opaque to side light)
LUX_PCB = (17.8, 16.6)          # Adafruit 4162 VEML7700 board

# ---- lid joint ---------------------------------------------------------------
FL_W = 6.5          # flange width at the body bottom
FL_H = 6.0          # flange height
GRV_W = 2.4         # groove in the flange that takes the lid's tongue
GRV_D = 4.2
TNG_W = 1.6
TNG_H = 2.6         # leaves 1.6 mm for a 2 mm soft cord in the groove
LID_T = 2.4
EARS = [(58.1, -24.0), (-58.1, -24.0), (53.0, -84.0), (-53.0, -84.0)]
EAR_R = 5.5
EAR_H = 11.0        # height of the screw ears on the body
INSERT_D = 4.0      # hole for an M3 x 5.7 mm brass heat-set insert
INSERT_L = 6.4
SCREW_HOLE = 10.2   # depth of the lid screw holes: the insert, then room for the tip of an M3 x 12
                    # (through the shield's leg and the lid it reaches 7.1 mm, through the lid alone 9.6 mm)

# ---- tipping bucket (bucket frame: pivot axis at the origin) ------------------
BK_L = 30.0         # half length (pivot to open end)
BK_W = 24.0         # outer width
BK_T = 1.2          # wall
BK_WALL_H = 9.0     # side wall height above the floor at the open ends
BK_PEAK_H = 13.0    # side wall height at the centre
BK_DIV_H = 12.0     # divider height above the floor, up to the counterweight head
BK_HEAD_HW = 3.0    # half width of the printed counterweight ridge on the divider
BK_HEAD_H = 8.0     # height of its straight part (raise to tip on more water)
BK_FLOOR = -1.6     # top of floor relative to the pivot axis
PIN_D = 2.0         # stainless dowel pin, 2 x 30 mm
MAG_D, MAG_T = 5.0, 2.0     # N35 disc magnets, one in each end of the south wall
MAG_X, MAG_Z = 25.0, 3.6    # magnet centre in the bucket frame
CAGE_Y0, CAGE_Y1 = 12.5, 15.0   # hanger plates either side of the bucket
CAGE_HX = 12.0
STOP_X = 10.0

# ---- hall switch pocket on the dry side of the partition ----------------------
HALL_W, HALL_H, HALL_T = 4.3, 3.6, 1.7      # TO-92 body pocket (DRV5032FALPG)

# ---- post saddle --------------------------------------------------------------
SAD_HW = 16.0
SAD_D = 20.0

# ---- radiation shield ----------------------------------------------------------
SH_X, SH_Y = 4.0, -57.0
SH_RO = 46.0        # louvre outer radius
SH_RT = 20.0        # inner tube inside radius (40 mm chamber)
SH_TT = 1.2
SH_PITCH = 12.0
SH_N = 5            # louvres below the roof cone
SH_CT = 1.4         # cone thickness measured vertically (1.0 mm normal)
SHT_PCB = (25.5, 17.7)          # Adafruit SHT41 / SHT45 board
SNAP_Z = 10.6       # height of the carrier's snap bump above the shield's bottom edge
SNAP_H = 0.9        # how far the bump stands out (0.6 mm of it catches in the 1.2 mm tube wall)

# ---- electronics (edit to match the parts in hand) ------------------------------
MCU_L, MCU_W = 50.8, 22.86      # Heltec Mesh Node T114 Rev. 2.0, bare board (no display)
MCU_DECK = 11.0                 # height of the board's seat: sensor cable, battery plug and wiring go underneath
BAT_L, BAT_W, BAT_T = 59.0, 34.0, 16.0  # pocket for a 2 x AA holder with leads (the JWISLAND holder is 58 x 33 x 14 mm)

# ---- derived -----------------------------------------------------------------------
TAN_T = tan(radians(TILT))
V_T = SOL_T / cos(radians(TILT))    # vertical thickness of the solar face


def solar_z(y, inner=False):
    """Height of the solar face plane at a given y."""
    return Z_FRONT + (y - Y_POD_S) * TAN_T - (V_T if inner else 0.0)
