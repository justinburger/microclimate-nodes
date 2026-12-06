"""Soil node (CadQuery). The numbers live in soilnode_params.py.

A field node for soil: two Watermark 200SS moisture sensors and a soil temperature probe.
Printed parts:
  soil_body   round pod with a cone roof and the node's post saddle (the temperature and
              humidity node's body, 8 mm wider)
  soil_lid    closes the body from below; carries the board, the AA holder on its edge, a
              rack of six lever connectors and three holes for cable glands
  soil_plug   pin that blanks a gland with no cable in it

The three cables come up through the glands, straight into the connectors above them.
The pigtails from the board come under the rack's back wall into the same connectors.

All parts are modelled in their installed position. soilnode_build.py turns each one
to its print orientation.

REFS are stand-ins for the bought parts. They are never printed; they are there for
the clearance checks and the pictures.
"""
from math import cos, radians, sin, sqrt

import node
from node import BIG, box, cyl, fuse, prism_xy, prism_yz, revolve, rot_z
from params import *  # noqa: F401,F403
from soilnode_params import *  # noqa: F401,F403

K45 = WALL * sqrt(2)                    # vertical thickness of a 45 degree wall that is WALL thick
R_IN = SO_R - WALL                      # inside radius of the pod
R_OPEN = SO_R - FL_W                    # radius of the opening inside the flange: the loaded lid must pass it
Z_TOP = SO_WALL_H + (SO_R - SO_TOP_R)   # top of the roof
Z_FL = FL_H + (FL_W - WALL)             # where the flange has tapered back to the wall
R_EAR = SO_R + SO_EAR_OUT               # radius of the four screw centres

# the lid's layout along Y
BAT_BACK_Y = SO_BAT_FRONT_Y + SO_BAT_T          # back of the AA holder = outer face of the deck's south rail
DECK_YS = BAT_BACK_Y + 1.4                      # inside faces of the deck's two rails
DECK_YN = DECK_YS + MCU_W + 0.3
DECK_Y = (DECK_YS + DECK_YN) / 2
DECK_ZR = MCU_DECK + 1.6 + 1.2                  # top of the deck rails: 1.2 mm above the top of the board
DECK_XE = (MCU_L + 0.4) / 2                     # east (USB) end of the board's seat
GLAND_Y = DECK_YN + 1.4 + 0.5 + SO_GLAND_NUT_R  # the gland nuts just clear the deck's north rail
GLAND_X = (-2 * SO_WG_PITCH, 0.0, 2 * SO_WG_PITCH)      # one gland under each pair of connectors
RACK_HL = 3 * SO_WG_PITCH                       # half the length of the connector pocket
RACK_Y0 = GLAND_Y - SO_WG_POCKET / 2            # back of the pocket
RACK_Y1 = GLAND_Y + SO_WG_POCKET / 2            # front of the pocket
RACK_ZF = SO_RACK_Z + SO_RACK_FLOOR             # the connectors stand on this
RACK_ZT = RACK_ZF + SO_WG_L + 1.0               # top of the back wall
FIN_X = (-SO_WG_PITCH, SO_WG_PITCH)             # the two fins that carry the rack between the gland nuts


def ears():
    """Centres of the four lid screws."""
    return [(R_EAR * cos(radians(a)), R_EAR * sin(radians(a))) for a in SO_EAR_ANGLES]


# ------------------------------------------------------------------ body ----
def _saddle():
    """The node's post saddle: a V-block with two tunnels for hose-clamp bands."""
    y0, y1, h = SO_R - 6.0, SO_R + SAD_D, SO_WALL_H
    s = prism_yz([(y0, 0), (y1, 0), (y1, h - 10.0), (y1 - 10.0, h), (y0, h)], -SAD_HW, SAD_HW)
    vy = SO_R + 8.0
    hw = y1 - vy + 0.5
    s = s.cut(prism_xy([(0, vy), (hw, y1 + 0.5), (-hw, y1 + 0.5)], -1, h + 10))
    for za, zb in SO_CLAMPS:
        s = s.cut(box(-BIG, BIG, SO_R + 1.0, SO_R + 5.0, za, zb))
    return s


def soil_body():
    outer = revolve([(0, 0), (SO_R, 0), (SO_R, SO_WALL_H), (SO_TOP_R, Z_TOP), (0, Z_TOP)])
    parts = [outer]
    for a in SO_EAR_ANGLES:                     # screw ears: a boss beside the wall, joined to it
        ear = fuse(cyl(EAR_R, 0, EAR_H, R_EAR, 0), box(SO_R - 1.0, R_EAR, -EAR_R, EAR_R, 0, EAR_H))
        parts.append(rot_z(ear, a))
    parts.append(_saddle())
    b = fuse(*parts)

    # cavity: flange at the bottom (tapered back to the wall so it prints), straight wall, cone, flat top
    z_cap = Z_TOP - SO_CAP_T
    cav = revolve([(0, -1), (R_OPEN, -1), (R_OPEN, FL_H), (R_IN, Z_FL), (R_IN, SO_WALL_H + WALL - K45),
                   (SO_WALL_H + SO_R - K45 - z_cap, z_cap), (0, z_cap)])
    b = b.cut(cav)
    g0, g1 = SO_R - (FL_W + GRV_W) / 2, SO_R - (FL_W - GRV_W) / 2
    b = b.cut(revolve([(g0, -1), (g1, -1), (g1, GRV_D), (g0, GRV_D)]))      # groove for the lid's tongue and the cord
    for ex, ey in ears():
        b = b.cut(cyl(INSERT_D / 2, -1, SCREW_HOLE, ex, ey))
    return b.clean()


# ------------------------------------------------------------------- lid ----
def _deck():
    """Seat for the Heltec T114: front (shield can) up, long axis east-west, USB end at the open east end.

    The node's seat, with shorter ledge pads at the far end: this node solders a pin header and three
    resistors into header holes 9 to 13 of one row, which sit over the node's longer pads.
    """
    xe, xw, zr = DECK_XE, -DECK_XE, DECK_ZR
    ys, yn = DECK_YS, DECK_YN
    parts = [box(xw - 1.4, xe, ys - 1.4, ys, 0, zr), box(xw - 1.4, xe, yn, yn + 1.4, 0, zr),
             box(xw - 1.4, xw, ys - 1.4, yn + 1.4, 0, zr)]                  # two rails and the west end wall
    for xa, xb in ((xe - 9.6, xe - 0.6), (xw, xe - SO_PAD_FAR)):
        parts += [box(xa, xb, ys, ys + 1.0, 0, MCU_DECK), box(xa, xb, yn - 1.0, yn, 0, MCU_DECK)]
    parts += [box(xe, xe + 1.4, ys - 1.4, ys + 3.5, 0, zr), box(xe, xe + 1.4, yn - 3.5, yn + 1.4, 0, zr)]   # east corner stops
    return fuse(*parts)


def _battery_brackets():
    """Two end brackets that hold the 2 x AA holder on its long edge, open side toward the lid's edge.

    The holder's back rests on the deck's south rail; a return at each end carries that face up to the
    top of the bracket.
    """
    t, h = SO_BRK_T, SO_BRK_H
    xe = SO_BAT_L / 2
    yb, yf = BAT_BACK_Y, SO_BAT_FRONT_Y
    east = fuse(box(xe, xe + t, yf - t, yb + 1.4, 0, h),                    # end wall
                box(xe - 7.5, xe + t, yb, yb + 1.4, 0, h),                  # back return, standing on the deck's rail
                box(xe - 3.0, xe + t, yf - t, yf, 0, h))                    # front return: over the holder's end only
    return fuse(east, east.mirror("YZ"))


def _rack():
    """Pocket for six lever connectors, wire ends down, carried over the gland nuts on two fins and two end walls.

    The connectors stand on a narrow ledge at the back and a ledge with a low lip at the front; between
    the ledges the floor is open, so a wire comes straight up from a gland into its connector. The back
    wall starts SO_RACK_WINDOW above the lid: the pigtails from the board pass under it.
    """
    w = SO_RACK_WALL
    y0, y1, hl = RACK_Y0, RACK_Y1, RACK_HL
    ys = DECK_YN + 1.4                                                      # the deck's north rail, outer face
    back = box(-hl - w, hl + w, y0 - w, y0, SO_RACK_WINDOW, RACK_ZT)
    ledge = prism_yz([(y0, SO_RACK_Z - 0.9), (y0, RACK_ZF), (y0 + 0.9, RACK_ZF), (y0 + 0.9, SO_RACK_Z)], -hl, hl)
    front = fuse(box(-hl - w, hl + w, y1 - 1.5, y1 + 1.4, SO_RACK_Z, RACK_ZF),
                 box(-hl - w, hl + w, y1, y1 + 1.4, RACK_ZF, RACK_ZF + SO_RACK_LIP))
    parts = [back, ledge, front]
    for x in FIN_X:                                                         # fins between the gland nuts
        parts.append(box(x - 0.8, x + 0.8, ys - 0.01, y1 + 1.4, 0, RACK_ZF))
        parts.append(prism_yz([(ys - 0.01, 0), (y0, 0), (y0, RACK_ZT - 3.0), (y0 - w, RACK_ZT - 3.0), (ys - 0.01, DECK_ZR)],
                              x - 0.8, x + 0.8))                            # and a buttress behind the back wall
    for s in (-1, 1):                                                       # end walls
        xa, xb = (hl, hl + w) if s > 0 else (-hl - w, -hl)
        parts.append(box(xa, xb, y0 - w, y1 + 1.4, 0, RACK_ZF + SO_RACK_LIP))
        parts.append(box(xa, xb, y0 - w, y1, 0, RACK_ZT))
    # low ribs either side of each gland's locknut: the nut sits between them on two of its flats, so the gland
    # can be tightened from below with one hand
    half = SO_GLAND_NUT_AF / 2 + 0.25
    for gx in GLAND_X:
        parts.append(box(gx - 9.0, gx + 9.0, ys - 0.01, GLAND_Y - half, 0, SO_NUT_RIB_H))
        parts.append(box(gx - 9.0, gx + 9.0, GLAND_Y + half, GLAND_Y + half + 1.4, 0, SO_NUT_RIB_H))
    rack = fuse(*parts)
    # marks on the top of the back wall: one notch over the first pair, two over the second, three over the third
    for n, gx in enumerate(GLAND_X, start=1):
        for k in range(n):
            x = gx + (k - (n - 1) / 2) * 4.0
            rack = rack.cut(box(x - 0.8, x + 0.8, y0 - w - 1, y0 + 1, RACK_ZT - 1.6, RACK_ZT + 1))
    return rack


def _antenna_post():
    """Post for the board's antenna: tie it on upright with a small cable tie in each pair of notches."""
    x0, y0, a = SO_ANT_X, SO_ANT_Y, SO_ANT_W
    post = box(x0, x0 + a, y0, y0 + a, 0, SO_ANT_H)
    for z in (20.0, SO_ANT_H - 10.0):
        post = post.cut(box(x0 - 1, x0 + 1.0, y0 - 1, y0 + a + 1, z, z + 3.2))
        post = post.cut(box(x0 + a - 1.0, x0 + a + 1, y0 - 1, y0 + a + 1, z, z + 3.2))
    return post


def soil_lid():
    r = EAR_R - 0.3
    parts = [cyl(SO_R - 0.8, -LID_T, 0)]
    for a in SO_EAR_ANGLES:
        parts.append(rot_z(fuse(cyl(r, -LID_T, 0, R_EAR, 0), box(SO_R - 3.0, R_EAR, -r, r, -LID_T, 0)), a))
    t0, t1 = SO_R - (FL_W + TNG_W) / 2, SO_R - (FL_W - TNG_W) / 2
    parts.append(revolve([(t0, 0), (t1, 0), (t1, TNG_H), (t0, TNG_H)]))    # tongue
    parts += [_deck(), _battery_brackets(), _rack(), _antenna_post()]
    lid = fuse(*parts)
    for gx in GLAND_X:
        lid = lid.cut(cyl(SO_GLAND_HOLE / 2, -LID_T - 1, 1, gx, GLAND_Y))
    for ex, ey in ears():
        lid = lid.cut(cyl(1.7, -LID_T - 1, 1, ex, ey))
    return lid.clean()


def soil_plug():
    """Pin for a gland with no cable in it: the gland tightens on the shank, the head stops it going through."""
    return fuse(cyl(SO_PLUG_D / 2, 0, SO_PLUG_L), cyl(SO_PLUG_D / 2 + 2.0, 0, 2.0))


# ------------------------------------------------- stand-ins (not printed) ----
def ref_board():
    """Heltec T114 on its deck, with room for what stands on it: 4 mm above, and below between the pads."""
    xe, y0, y1 = MCU_L / 2, DECK_Y - MCU_W / 2, DECK_Y + MCU_W / 2
    return fuse(box(-xe, xe, y0, y1, MCU_DECK, MCU_DECK + 1.6),
                box(-xe, xe, y0, y1, MCU_DECK + 1.6, MCU_DECK + 5.6),
                box(xe - 0.1, xe + 2.0, DECK_Y - 5.0, DECK_Y + 5.0, MCU_DECK + 1.6, MCU_DECK + 5.6),  # USB socket overhang
                box(-xe, xe, y0 + 1.2, y1 - 1.2, MCU_DECK - 4.0, MCU_DECK))


def ref_header():
    """The pin header in holes 9 to 13 with its three resistors: pins up, and the stubs under the board."""
    xe = MCU_L / 2
    xa, xb = xe - 43.2, xe - 30.5
    return fuse(box(xa, xb, DECK_YN - 0.15 - 2.6, DECK_YN - 0.15, MCU_DECK + 1.6, MCU_DECK + 1.6 + 12.0),
                box(xa, xb, DECK_YN - 0.15 - 2.2, DECK_YN - 0.15 - 0.4, MCU_DECK - 3.2, MCU_DECK))


def ref_battery():
    """2 x AA holder with its cells, standing on its long edge."""
    return box(-29.0, 29.0, BAT_BACK_Y - 16.3, BAT_BACK_Y - 0.3, 0, SO_BAT_H)


def ref_connectors():
    """Six WAGO 221-412 in the rack."""
    y0 = RACK_Y0 + (SO_WG_POCKET - SO_WG_T) / 2
    return fuse(*[box((i - 3) * SO_WG_PITCH + (SO_WG_PITCH - SO_WG_W) / 2, (i - 3) * SO_WG_PITCH + (SO_WG_PITCH + SO_WG_W) / 2,
                      y0, y0 + SO_WG_T, RACK_ZF, RACK_ZF + SO_WG_L) for i in range(6)])


def ref_glands():
    """Three PG7 glands: locknut (two flats against the ribs) and thread end above the lid, body and dome nut below."""
    parts = []
    r = SO_GLAND_NUT_AF / sqrt(3)                       # centre to corner of the hexagon
    for gx in GLAND_X:
        parts.append(prism_xy([(gx + r * cos(radians(a)), GLAND_Y + r * sin(radians(a))) for a in range(0, 360, 60)], 0, SO_GLAND_NUT_H))
        parts.append(cyl(8.7, -LID_T - 24.0, -LID_T, gx, GLAND_Y))
    return fuse(*parts)


def ref_cables():
    """Three cables: up through the glands to just under the connectors, and down beside the post."""
    return fuse(*[cyl(2.6, -150, SO_RACK_Z - 3.0, gx, GLAND_Y) for gx in GLAND_X])


def ref_post():
    """A 1/2 in EMT stake (17.9 mm) sitting in the saddle's V."""
    r = 17.9 / 2
    yc = SO_R + 8.0 + r * sqrt(2) + 0.05                # where a round post rests in the 90 degree V
    return cyl(r, -170, SO_WALL_H + 60, 0, yc)


PARTS = {"soil_body": soil_body, "soil_lid": soil_lid, "soil_plug": soil_plug}
REFS = {"soil_ref_board": ref_board, "soil_ref_header": ref_header, "soil_ref_battery": ref_battery,
        "soil_ref_connectors": ref_connectors, "soil_ref_glands": ref_glands, "soil_ref_cables": ref_cables,
        "soil_ref_post": ref_post}
