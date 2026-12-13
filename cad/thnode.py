"""Temperature and humidity node (CadQuery). The numbers live in thnode_params.py.

The field node without the rain gauge and the light sensor. Printed parts:
  th_body_post   round pod with a cone roof and the node's post saddle on one side
  th_body_hang   the same pod with a hanging eye on the roof instead of the saddle
  th_body_wood   the same pod on a back plate that screws to a wooden post or a wall
  th_lid         closes either body from below; carries the board, the AA holder on
                 its edge and a post for the antenna
  th_shield      the node's radiation shield, with four equal legs to this lid's screws
  carrier        the node's sensor carrier, unchanged (the same printed part)

Use one body or the other; everything else is common to both. The sensor cable runs
from the carrier up the middle of the shield and through the collar in the centre of
the lid, under the board.

All parts are modelled in their installed position. thnode_build.py turns each one
to its print orientation.

REFS are stand-ins for the bought parts. They are never printed; they are there for
the clearance checks and the pictures.
"""
from math import cos, radians, sin, sqrt

import cadquery as cq

import node
from node import BIG, V, box, cyl, fuse, prism_xy, prism_xz, prism_yz, revolve, rot_z, ycyl
from params import *  # noqa: F401,F403
from thnode_params import *  # noqa: F401,F403

K45 = WALL * sqrt(2)                    # vertical thickness of a 45 degree wall that is WALL thick
R_IN = TH_R - WALL                      # inside radius of the pod
R_OPEN = TH_R - FL_W                    # radius of the opening inside the flange: the loaded lid must pass it
Z_TOP = TH_WALL_H + (TH_R - TH_TOP_R)   # top of the roof
Z_FL = FL_H + (FL_W - WALL)             # where the flange has tapered back to the wall
R_EAR = TH_R + TH_EAR_OUT               # radius of the four screw centres
DECK_ZR = MCU_DECK + 1.6 + 1.2          # top of the deck rails: 1.2 mm above the top of the board
DECK_XE = (MCU_L + 0.4) / 2             # east (USB) end of the board's seat
DECK_YN = TH_DECK_Y + (MCU_W + 0.3) / 2     # inside faces of the deck's two rails
DECK_YS = TH_DECK_Y - (MCU_W + 0.3) / 2
WP_BACK = TH_WP_Y + TH_WP_T + TH_WP_RAIL        # the faces of the two rails: where the post is


def ears():
    """Centres of the four lid screws."""
    return [(R_EAR * cos(radians(a)), R_EAR * sin(radians(a))) for a in TH_EAR_ANGLES]


def xcyl(r, x0, x1, y=0.0, z=0.0):
    """Cylinder with its axis along X."""
    return node._s(cq.Workplane("YZ").center(y, z).circle(r).extrude(x1 - x0).translate((x0, 0, 0)))


# ------------------------------------------------------------------ body ----
def _saddle():
    """The node's post saddle: a V-block with two tunnels for hose-clamp bands."""
    y0, y1, h = TH_R - 6.0, TH_R + SAD_D, TH_WALL_H
    s = prism_yz([(y0, 0), (y1, 0), (y1, h - 10.0), (y1 - 10.0, h), (y0, h)], -SAD_HW, SAD_HW)
    vy = TH_R + 8.0
    hw = y1 - vy + 0.5
    s = s.cut(prism_xy([(0, vy), (hw, y1 + 0.5), (-hw, y1 + 0.5)], -1, h + 10))
    for za, zb in TH_CLAMPS:
        s = s.cut(box(-BIG, BIG, TH_R + 1.0, TH_R + 5.0, za, zb))
    return s


def _eye():
    """Lug standing out of the top of the roof cone, with a teardrop hole (its peak prints without support)."""
    r = TH_EYE_HOLE / 2
    zc = Z_TOP + TH_EYE_Z
    zt = zc + r * sqrt(2) + 4.0
    hw, c = TH_EYE_W / 2, 6.0
    zr = Z_TOP - TH_EYE_ROOT                    # the lug grows out of the cone from here (the cavity cut trims its root)
    lug = prism_yz([(-hw, zr), (hw, zr), (hw, zt - c), (hw - c, zt), (-hw + c, zt), (-hw, zt - c)],
                   -TH_EYE_T / 2, TH_EYE_T / 2)
    k = r / sqrt(2)
    hole = fuse(xcyl(r, -TH_EYE_T, TH_EYE_T, 0, zc),
                prism_yz([(-k, zc + k), (k, zc + k), (0, zc + r * sqrt(2))], -TH_EYE_T, TH_EYE_T))
    return lug.cut(hole)


def _wood_mount():
    """Back plate for wood screws, held off the pod by a hollow neck and tied to the roof by a web.

    The post is 28 mm from the pod's wall and 32 mm from the shield under it, so air moves between them.
    Two rails on the back are all that touches the post. The four screw holes go through the rails and
    sit above the roof line: a driver reaches them over the pod.
    """
    hw, top = TH_WP_W / 2, TH_WP_TOP
    y0, y1 = TH_WP_Y, TH_WP_Y + TH_WP_T
    parts = [box(-hw, hw, y0, y1, 0, top)]                                              # the plate
    for sx in (-1, 1):
        xa, xb = sorted((sx * (TH_WP_SCREW_X - TH_WP_RAIL_W / 2), sx * (TH_WP_SCREW_X + TH_WP_RAIL_W / 2)))
        parts.append(box(xa, xb, y1, WP_BACK, 0, top))                                  # a rail
        xa, xb = sorted((sx * (hw - TH_WP_NECK_T), sx * hw))
        parts.append(box(xa, xb, TH_R - 8.0, y0 + 0.5, 0, TH_WALL_H))                   # a side wall of the neck
    # web on the centre line: from the bed up the inside of the neck, then over the roof to the plate at 45 degrees
    zf = 70.0 + (y0 + 1.0 - 22.0)
    parts.append(prism_yz([(TH_R - 2.0, 0), (y0 + 1.0, 0), (y0 + 1.0, zf), (22.0, 70.0), (TH_R - 2.0, 40.0)],
                          -TH_WP_FIN_T / 2, TH_WP_FIN_T / 2))
    m = fuse(*parts)
    for sx in (-1, 1):                                                                  # eased top corners
        m = m.cut(prism_xz([(sx * (hw - 8.0), top + 1), (sx * (hw + 1), top + 1), (sx * (hw + 1), top - 8.0)], y0 - 1, WP_BACK + 1))
        for z in TH_WP_SCREW_Z:
            m = m.cut(ycyl(TH_WP_HOLE / 2, y0 - 1, WP_BACK + 1, sx * TH_WP_SCREW_X, z))
    return m


def th_body(mount="post"):
    """mount = "post" for the saddle, "hang" for the eye on the roof, "wood" for the screw plate."""
    outer = revolve([(0, 0), (TH_R, 0), (TH_R, TH_WALL_H), (TH_TOP_R, Z_TOP), (0, Z_TOP)])
    parts = [outer]
    for a in TH_EAR_ANGLES:                     # screw ears: a boss beside the wall, joined to it
        ear = fuse(cyl(EAR_R, 0, EAR_H, R_EAR, 0), box(TH_R - 1.0, R_EAR, -EAR_R, EAR_R, 0, EAR_H))
        parts.append(rot_z(ear, a))
    if mount == "post":
        parts.append(_saddle())
    elif mount == "wood":
        parts.append(_wood_mount())
    else:
        parts.append(_eye())
    b = fuse(*parts)

    # cavity: flange at the bottom (tapered back to the wall so it prints), straight wall, cone, flat top
    z_cap = Z_TOP - TH_CAP_T
    cav = revolve([(0, -1), (R_OPEN, -1), (R_OPEN, FL_H), (R_IN, Z_FL), (R_IN, TH_WALL_H + WALL - K45),
                   (TH_WALL_H + TH_R - K45 - z_cap, z_cap), (0, z_cap)])
    b = b.cut(cav)
    g0, g1 = TH_R - (FL_W + GRV_W) / 2, TH_R - (FL_W - GRV_W) / 2
    b = b.cut(revolve([(g0, -1), (g1, -1), (g1, GRV_D), (g0, GRV_D)]))      # groove for the lid's tongue and the cord
    for ex, ey in ears():
        b = b.cut(cyl(INSERT_D / 2, -1, SCREW_HOLE, ex, ey))
    return b.clean()


def th_body_post():
    return th_body("post")


def th_body_hang():
    return th_body("hang")


def th_body_wood():
    return th_body("wood")


# ------------------------------------------------------------------- lid ----
def _deck():
    """Seat for the Heltec T114: front (shield can) up, long axis east-west, USB end at the open east end.

    Same seat as the node's: four ledge pads MCU_DECK above the lid that stop short of the header holes
    that carry wires (9.6 to 31.4 mm from the USB end). Everything wired to the board goes underneath.
    """
    xe, xw, zr = DECK_XE, -DECK_XE, DECK_ZR
    ys, yn = DECK_YS, DECK_YN
    parts = [box(xw - 1.4, xe, ys - 1.4, ys, 0, zr), box(xw - 1.4, xe, yn, yn + 1.4, 0, zr),
             box(xw - 1.4, xw, ys - 1.4, yn + 1.4, 0, zr)]                  # two rails and the west end wall
    for xa, xb in ((xe - 9.6, xe - 0.6), (xw, xe - 31.4)):
        parts += [box(xa, xb, ys, ys + 1.0, 0, MCU_DECK), box(xa, xb, yn - 1.0, yn, 0, MCU_DECK)]
    parts += [box(xe, xe + 1.4, ys - 1.4, ys + 3.5, 0, zr), box(xe, xe + 1.4, yn - 3.5, yn + 1.4, 0, zr)]   # east corner stops
    return fuse(*parts)


def _battery_brackets():
    """Two end brackets that hold the 2 x AA holder standing on its long edge, open side toward the lid's edge."""
    t, h = TH_BRK_T, TH_BRK_H
    xe = TH_BAT_L / 2
    yb, yf = TH_BAT_BACK_Y, TH_BAT_BACK_Y - TH_BAT_T
    east = fuse(box(xe, xe + t, yf - t, yb + t, 0, h),                      # end wall
                box(xe - 7.5, xe + t, yb, DECK_YS - 1.4 + 0.01, 0, h),      # back return, joined to the deck's rail
                box(xe - 3.0, xe + t, yf - t, yf, 0, h))                    # front return: over the holder's end only
    return fuse(east, east.mirror("YZ"))


def _antenna_post():
    """Post for the board's antenna: tie it on upright with a small cable tie in each pair of notches."""
    hw, y0 = TH_ANT_W / 2, TH_ANT_Y
    post = box(-hw, hw, y0, y0 + TH_ANT_W, 0, TH_ANT_H)
    for z in (20.0, TH_ANT_H - 10.0):
        post = post.cut(box(-hw - 1, -hw + 1.0, y0 - 1, y0 + TH_ANT_W + 1, z, z + 3.2))
        post = post.cut(box(hw - 1.0, hw + 1, y0 - 1, y0 + TH_ANT_W + 1, z, z + 3.2))
    return post


def th_lid():
    r = EAR_R - 0.3
    parts = [cyl(TH_R - 0.8, -LID_T, 0)]
    for a in TH_EAR_ANGLES:
        parts.append(rot_z(fuse(cyl(r, -LID_T, 0, R_EAR, 0), box(TH_R - 3.0, R_EAR, -r, r, -LID_T, 0)), a))
    t0, t1 = TH_R - (FL_W + TNG_W) / 2, TH_R - (FL_W - TNG_W) / 2
    parts.append(revolve([(t0, 0), (t1, 0), (t1, TNG_H), (t0, TNG_H)]))    # tongue
    parts += [_deck(), _battery_brackets(), _antenna_post()]
    parts.append(cyl(6.0, 0, 3.0))              # raised collar round the sensor cable hole
    lid = fuse(*parts)
    lid = lid.cut(cyl(4.0, -LID_T - 1, 4))
    for ex, ey in ears():
        lid = lid.cut(cyl(1.7, -LID_T - 1, 1, ex, ey))
    return lid.clean()


# ------------------------------------------------- shield and carrier ----
def th_shield():
    return node.shield(centre=(0.0, 0.0), ears=ears())


def th_carrier():
    """The node's carrier, at this node's axis. It is the same printed part as carrier.stl."""
    return node.carrier_seated(centre=(0.0, 0.0))


# ------------------------------------------------- stand-ins (not printed) ----
def ref_board():
    """Heltec T114 on its deck, with room for what stands on it: 4 mm above, and below between the pads."""
    xe, y0, y1 = MCU_L / 2, TH_DECK_Y - MCU_W / 2, TH_DECK_Y + MCU_W / 2
    return fuse(box(-xe, xe, y0, y1, MCU_DECK, MCU_DECK + 1.6),
                box(-xe, xe, y0, y1, MCU_DECK + 1.6, MCU_DECK + 5.6),
                box(xe - 0.1, xe + 2.0, TH_DECK_Y - 5.0, TH_DECK_Y + 5.0, MCU_DECK + 1.6, MCU_DECK + 5.6),  # USB socket overhang
                box(-xe, xe, y0 + 1.2, y1 - 1.2, MCU_DECK - 4.0, MCU_DECK))


def ref_battery():
    """2 x AA holder with its cells, standing on its long edge."""
    return box(-29.0, 29.0, TH_BAT_BACK_Y - 16.3, TH_BAT_BACK_Y - 0.3, 0, TH_BAT_H)


def ref_post():
    """A 1/2 in EMT stake (17.9 mm) sitting in the saddle's V."""
    r = 17.9 / 2
    yc = TH_R + 8.0 + r * sqrt(2) + 0.05                # where a round post rests in the 90 degree V
    return cyl(r, -170, TH_WALL_H + 60, 0, yc)


def ref_wood_post():
    """A 4 x 4 (89 mm square) against the rails of the wood post body."""
    return box(-44.5, 44.5, WP_BACK, WP_BACK + 89.0, -130, 180)


def ref_round_post():
    """A 100 mm round post resting on the inner edges of the two rails."""
    r, xi = 50.0, TH_WP_SCREW_X - TH_WP_RAIL_W / 2
    return cyl(r, -130, 180, 0, WP_BACK + sqrt(r * r - xi * xi) + 0.05)


def _each_screw():
    return [(sx * TH_WP_SCREW_X, z) for z in TH_WP_SCREW_Z for sx in (-1, 1)]


def ref_wood_screws():
    """Four #8 x 1-1/2 in pan-head wood screws, heads on the plate's front face."""
    return fuse(*[fuse(ycyl(2.1, TH_WP_Y, TH_WP_Y + TH_WP_SCREW_L, x, z), ycyl(4.3, TH_WP_Y - 3.0, TH_WP_Y, x, z))
                  for x, z in _each_screw()])


def ref_drivers():
    """What has to reach each screw head: a bit in its holder, and a drill chuck behind it."""
    ya = TH_WP_Y - 3.0
    return fuse(*[fuse(ycyl(TH_WP_BIT_R, ya - TH_WP_BIT_L, ya, x, z), ycyl(TH_WP_CHUCK_R, ya - TH_WP_BIT_L - 150.0, ya - TH_WP_BIT_L, x, z))
                  for x, z in _each_screw()])


PARTS = {"th_body_post": th_body_post, "th_body_hang": th_body_hang, "th_body_wood": th_body_wood, "th_lid": th_lid,
         "th_shield": th_shield}
REFS = {"th_ref_carrier": th_carrier, "th_ref_board": ref_board, "th_ref_battery": ref_battery, "th_ref_post": ref_post,
        "th_ref_wood_post": ref_wood_post, "th_ref_round_post": ref_round_post, "th_ref_wood_screws": ref_wood_screws,
        "th_ref_drivers": ref_drivers}
