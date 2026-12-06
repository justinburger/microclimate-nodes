"""Wind speed node (CadQuery). The numbers live in wind_params.py.

A cup anemometer on the round pod of the temperature and humidity node. Printed parts:
  wind_body    the pod with the post saddle and a hollow tower on the roof
  wind_lid     closes the pod from below; carries the board, the AA holder on its edge
               and a mast that holds the reed switch up inside the tower
  wind_rotor   hub, three arms and three cone cups in one piece; one magnet in its base
  wind_cap     push-on cover over the upper bearing and the screw head
  wind_spacer  tube between the two bearings' inner rings

The rotor is a cartridge: an M3 x 25 screw through the upper bearing, the spacer and the
lower bearing, with a nut run up against the lower bearing. What is left of the screw goes
into an insert in the top of the tower until the nut sits on the tower.

All parts are modelled in their installed position. wind_build.py turns each one to its
print orientation. REFS are stand-ins for the bought parts and are never printed.
"""
from math import cos, pi, radians, sin, sqrt

import node
import thnode as th
from node import box, cyl, fuse, prism_yz, revolve, rot_z
from params import *  # noqa: F401,F403
from thnode_params import *  # noqa: F401,F403
from wind_params import *  # noqa: F401,F403

K45 = th.K45
Z_ROOF = TH_WALL_H + (TH_R - W_TOWER_R)                 # where the roof cone meets the tower
R_CAV = W_TOWER_R - WALL                                # hollow inside the tower
Z_CAV0 = TH_WALL_H + WALL - K45                         # where the pod's ceiling starts to slope
Z_CAVJ = Z_CAV0 + (th.R_IN - R_CAV)                     # where that slope meets the tower's hollow
Z_TT = W_TOWER_CH_Z + (W_TOWER_R - W_TOWER_TOP_R)       # top of the tower
Z_ROTOR = Z_ROOF + W_ROTOR_GAP                          # bottom face of the rotor

R_BORE = W_TOWER_R + W_HUB_GAP                          # bore of the hub
R_SEAT = (W_BRG_OD + W_BRG_FIT) / 2                     # bearing seats
R_HOLE = W_SPACER_OD / 2 + 0.6                          # hole through the web between the seats
R_TOP = R_SEAT + W_HUB_TOP_WALL                         # outside of the hub round the bearings
Z_BORE_C = W_TOWER_CH_Z + 1.5                           # where the bore starts to close in over the tower's shoulder
Z_B1 = Z_TT + W_NUT_T                                   # bottom of the lower bearing
Z_B1T = Z_B1 + W_BRG_H                                  # its top: the web sits on its outer ring here
Z_WEB_T = Z_B1T + W_WEB                                 # floor of the upper bearing's seat
Z_B2 = Z_B1T + W_SPACER                                 # bottom of the upper bearing
Z_HUB_TOP = Z_WEB_T + W_BRG_H + 0.4
Z_HEAD_TOP = Z_B2 + W_BRG_H + W_HEAD_H                  # top of the axle screw's head

R_POCKET = MAG_D / 2 + 0.08                             # magnet pocket (the bucket's press fit)
R_MAG = R_BORE + W_MAG_WALL + R_POCKET                  # axis to the centre of the magnet
R_BOSS = R_POCKET + W_BOSS_WALL
Z_REED = Z_ROTOR + W_MAG_FLOOR + MAG_T / 2              # the magnet's mid height: centre the reed's glass here
REED_Y = W_MAST_YN - W_REED_D / 2                       # axis to the centre of the reed
ASA, MAGNET_G, SEAL_G = 1.07e-3, 0.29, 0.02             # g/mm3; one 5 x 2 magnet; the silicone over it


# ------------------------------------------------------------------ body ----
def wind_body():
    outer = revolve([(0, 0), (TH_R, 0), (TH_R, TH_WALL_H), (W_TOWER_R, Z_ROOF), (W_TOWER_R, W_TOWER_CH_Z),
                     (W_TOWER_TOP_R, Z_TT), (0, Z_TT)])
    parts = [outer]
    for a in TH_EAR_ANGLES:
        ear = fuse(cyl(EAR_R, 0, EAR_H, th.R_EAR, 0), box(TH_R - 1.0, th.R_EAR, -EAR_R, EAR_R, 0, EAR_H))
        parts.append(rot_z(ear, a))
    parts.append(th._saddle())
    b = fuse(*parts)
    # the pod, its sloping ceiling, and the hollow up the tower with a 45 degree point so it prints
    cav = revolve([(0, -1), (th.R_OPEN, -1), (th.R_OPEN, FL_H), (th.R_IN, th.Z_FL), (th.R_IN, Z_CAV0), (R_CAV, Z_CAVJ),
                   (R_CAV, W_CAV_TOP), (0, W_CAV_TOP + R_CAV)])
    b = b.cut(cav)
    g0, g1 = TH_R - (FL_W + GRV_W) / 2, TH_R - (FL_W - GRV_W) / 2
    b = b.cut(revolve([(g0, -1), (g1, -1), (g1, GRV_D), (g0, GRV_D)]))
    for ex, ey in th.ears():
        b = b.cut(cyl(INSERT_D / 2, -1, SCREW_HOLE, ex, ey))
    b = b.cut(cyl(INSERT_D / 2, Z_TT - W_AXLE_HOLE, Z_TT + 1))          # insert for the axle screw
    return b.clean()


# ------------------------------------------------------------------- lid ----
def _mast():
    """The antenna post, carried on up: it leans in over the board and ends as a thin mast inside the tower."""
    hw = TH_ANT_W / 2
    y0, y1 = TH_ANT_Y, TH_ANT_Y + TH_ANT_W
    yn, ys = W_MAST_YN, W_MAST_YN - W_MAST_T
    z1 = W_MAST_Z1
    zl = z1 + (y1 - yn) + 2.0                                           # top of the leaning part
    low = prism_yz([(y0, 0), (y1, 0), (y1, z1), (yn, z1 + (y1 - yn)), (yn, zl), (ys, zl), (ys, z1 + (y0 - ys)), (y0, z1)],
                   -hw, hw)
    for z in (12.0, 28.0):                                              # tie notches for the antenna
        low = low.cut(box(-hw - 1, -hw + 1.0, y0 - 1, y1 + 1, z, z + 3.2))
        low = low.cut(box(hw - 1.0, hw + 1, y0 - 1, y1 + 1, z, z + 3.2))
    w = W_MAST_W / 2
    up = box(-w, w, ys, yn, zl - 1.0, W_MAST_TOP)
    up = up.cut(box(-W_REED_D / 2, W_REED_D / 2, yn - W_REED_D, yn + 1, Z_REED - W_REED_L / 2 - 7.0, W_MAST_TOP + 1))  # groove
    for z in (Z_REED - 12.0, Z_REED + 9.5):                             # tie notches, clear of the glass
        up = up.cut(box(-w - 1, -w + 0.8, ys - 1, yn + 1, z, z + 3.0))
        up = up.cut(box(w - 0.8, w + 1, ys - 1, yn + 1, z, z + 3.0))
    for x0, x1 in ((-w - 1, -w + 0.4), (w - 0.4, w + 1)):               # a nick in each side: the middle of the glass goes here
        up = up.cut(box(x0, x1, ys - 1, yn + 1, Z_REED - 0.3, Z_REED + 0.3))
    return fuse(low, up)


def wind_lid():
    r = EAR_R - 0.3
    parts = [cyl(TH_R - 0.8, -LID_T, 0)]
    for a in TH_EAR_ANGLES:
        parts.append(rot_z(fuse(cyl(r, -LID_T, 0, th.R_EAR, 0), box(TH_R - 3.0, th.R_EAR, -r, r, -LID_T, 0)), a))
    t0, t1 = TH_R - (FL_W + TNG_W) / 2, TH_R - (FL_W - TNG_W) / 2
    parts.append(revolve([(t0, 0), (t1, 0), (t1, TNG_H), (t0, TNG_H)]))
    parts += [th._deck(), th._battery_brackets(), _mast()]
    lid = fuse(*parts)                                                  # no hole through this lid: nothing hangs under it
    for ex, ey in th.ears():
        lid = lid.cut(cyl(1.7, -LID_T - 1, 1, ex, ey))
    return lid.clean()


# ----------------------------------------------------------------- rotor ----
def _cup():
    """One cone cup with its pad, its arm and the fin under it. Cup centre on the +X axis, open toward +Y."""
    z0 = Z_ROTOR
    zc = z0 + W_FLANGE_T + W_CUP_R - W_CUP_SINK                         # height of the cup's axis
    kc = W_CUP_T * sqrt(2)
    cone = revolve([(0, 0), (W_CUP_R, W_CUP_R), (W_CUP_R - kc, W_CUP_R), (0, kc)])      # point at the origin, open upward
    cone = cone.rotate(node.V(0, 0, 0), node.V(1, 0, 0), -90).translate(node.V(W_CUP_RC, -W_CUP_R, zc))
    zb = zc - W_CUP_R                                                   # the rim's lowest point, just inside the pad
    fin = prism_yz([(0, zb), (-W_CUP_R, zb), (-W_CUP_R, zc)], W_CUP_RC - 0.8, W_CUP_RC + 0.8)
    pad = box(W_CUP_RC - 7.0, W_CUP_RC + 7.0, -W_CUP_R - 1.0, 1.5, z0, z0 + W_FLANGE_T)
    arm = box(R_BORE + 0.5, W_CUP_RC - 6.0, -W_CUP_R / 2 - W_ARM_W / 2, -W_CUP_R / 2 + W_ARM_W / 2, z0, z0 + W_FLANGE_T)
    return fuse(cone, fin, pad, arm)


def _hub():
    z0 = Z_ROTOR
    k = W_HUB_WALL * sqrt(2)
    ro = R_BORE + W_HUB_WALL
    z_o1 = Z_BORE_C + k - W_HUB_WALL                                    # outside starts to close in
    z_o2 = Z_BORE_C + R_BORE + k - R_TOP                                # and reaches the top radius
    z_seat = Z_BORE_C + (R_BORE - R_SEAT)                               # bore reaches the seat radius
    return revolve([(W_FLANGE_R, z0), (W_FLANGE_R, z0 + W_FLANGE_T), (ro, z0 + W_FLANGE_T), (ro, z_o1), (R_TOP, z_o2),
                    (R_TOP, Z_HUB_TOP), (R_SEAT, Z_HUB_TOP), (R_SEAT, Z_WEB_T), (R_HOLE, Z_WEB_T),
                    (R_HOLE, Z_B1T + (R_SEAT - R_HOLE)), (R_SEAT, Z_B1T), (R_SEAT, z_seat), (R_BORE, Z_BORE_C), (R_BORE, z0)])


def boss_xy(i):
    """Centre of boss i: 0 carries the magnet, 1 and 2 are the balance weights."""
    a = radians(W_MAG_ANGLE + 120.0 * i)
    return R_MAG * cos(a), R_MAG * sin(a)


def wind_rotor(weight_h=None):
    """weight_h is the height of the two balance weights; left out, it is solved so the rotor with its magnet balances."""
    if weight_h is None:
        weight_h = balance_height()
    z0 = Z_ROTOR
    parts = [_hub()] + [rot_z(_cup(), W_CUP_ANGLE0 + 360.0 / W_CUPS * i) for i in range(W_CUPS)]
    zb = z0 + W_MAG_FLOOR + W_MAG_DEEP
    for i in range(3):
        x, y = boss_xy(i)
        parts.append(cyl(R_BOSS, z0, zb if i == 0 else z0 + weight_h, x, y))
    r = fuse(*parts)
    x, y = boss_xy(0)
    r = r.cut(cyl(R_POCKET, z0 + W_MAG_FLOOR, zb + 1, x, y))            # magnet pocket, open at the top
    r = r.cut(cyl(R_BORE, z0 - 1, Z_BORE_C))                            # keep the bore clear where bosses and arms meet it
    return r.clean()


def moment(shape):
    """Out-of-balance of the rotor with its magnet and sealant in place, g mm, along and across the magnet's direction."""
    c, m = shape.Center(), shape.Volume() * ASA
    mx, my = m * c.x, m * c.y
    x, y = boss_xy(0)
    mx, my = mx + (MAGNET_G + SEAL_G) * x, my + (MAGNET_G + SEAL_G) * y
    a = radians(W_MAG_ANGLE)
    return mx * cos(a) + my * sin(a), -mx * sin(a) + my * cos(a)


def balance_height():
    h0, h1 = 3.0, 9.0
    m0, m1 = moment(wind_rotor(h0))[0], moment(wind_rotor(h1))[0]
    return round(h0 - m0 * (h1 - h0) / (m1 - m0), 2)


def wind_cap():
    ri, ro = R_TOP + W_CAP_FIT, R_TOP + W_CAP_FIT + W_CAP_WALL
    z0, zi = Z_HUB_TOP - W_CAP_SKIRT, Z_HEAD_TOP + 0.8
    return revolve([(ri, z0), (ro, z0), (ro, zi + W_CAP_WALL - 1.0), (ro - 1.0, zi + W_CAP_WALL), (0, zi + W_CAP_WALL), (0, zi), (ri, zi)])


def wind_spacer():
    return revolve([(W_SPACER_ID / 2, Z_B1T), (W_SPACER_OD / 2, Z_B1T), (W_SPACER_OD / 2, Z_B2), (W_SPACER_ID / 2, Z_B2)])


# ------------------------------------------------- stand-ins (not printed) ----
def _ring(ri, ro, z0, z1):
    return revolve([(ri, z0), (ro, z0), (ro, z1), (ri, z1)])


def ref_bearings():
    return fuse(_ring(W_BRG_ID / 2, W_BRG_OD / 2, Z_B1, Z_B1T), _ring(W_BRG_ID / 2, W_BRG_OD / 2, Z_B2, Z_B2 + W_BRG_H))


def ref_axle():
    """M3 x 25 screw and the nut that sits on the tower."""
    zh = Z_B2 + W_BRG_H
    return fuse(cyl(1.5, zh - W_AXLE, zh), cyl(W_HEAD_D / 2, zh, zh + W_HEAD_H), _ring(1.5, W_NUT_AC / 2, Z_TT, Z_TT + W_NUT_T))


def ref_magnet():
    x, y = boss_xy(0)
    return cyl(MAG_D / 2, Z_ROTOR + W_MAG_FLOOR, Z_ROTOR + W_MAG_FLOOR + MAG_T, x, y)


def ref_reed():
    """Glass reed switch in the mast's groove, with its two leads."""
    return fuse(cyl(1.1, Z_REED - W_REED_L / 2, Z_REED + W_REED_L / 2, 0, REED_Y), cyl(0.3, Z_REED - 13, Z_REED + 13, 0, REED_Y))


def ref_post():
    """A 1/2 in EMT stake in the saddle, cut off level with the top of the saddle."""
    r = 17.9 / 2
    return cyl(r, -170, TH_WALL_H, 0, TH_R + 8.0 + r * sqrt(2) + 0.05)


def metres_per_turn():
    return 2 * pi * W_CUP_RC / 1000.0 * W_K


PARTS = {"wind_body": wind_body, "wind_lid": wind_lid, "wind_rotor": wind_rotor, "wind_cap": wind_cap, "wind_spacer": wind_spacer}
REFS = {"wind_ref_board": th.ref_board, "wind_ref_battery": th.ref_battery, "wind_ref_bearings": ref_bearings,
        "wind_ref_axle": ref_axle, "wind_ref_magnet": ref_magnet, "wind_ref_reed": ref_reed, "wind_ref_post": ref_post}
