"""Field node enclosure parts (CadQuery). The numbers live in params.py.

Seven printed parts:
  body     wet rain chamber + dry electronics pod + solar face + light tower + post saddle
  funnel   100 cm2 collector that drops into the body and carries the bucket hanger
  bucket   tipping bucket, hangs from the funnel on a 2 mm pin
  lid      closes the pod from below; carries the board, battery and the light-sensor mast
  shield   louvred radiation shield that hangs under the lid
  carrier  bottom cap of the shield; holds the temp/humidity board
  screen   coarse leaf guard that sits in the funnel

All parts are modelled in their installed position. build.py turns each one to
its print orientation before export.
"""
from math import atan2, cos, degrees, radians, sin, sqrt

import cadquery as cq

from params import *  # noqa: F401,F403

BIG = 400.0
V = cq.Vector


# ---------------------------------------------------------------- helpers ----
def _s(o):
    return o.val() if isinstance(o, cq.Workplane) else o


def box(x0, x1, y0, y1, z0, z1):
    return _s(cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0)))


def cyl(r, z0, z1, x=0.0, y=0.0):
    return _s(cq.Workplane("XY").circle(r).extrude(z1 - z0).translate((x, y, z0)))


def ycyl(r, y0, y1, x=0.0, z=0.0):
    """Cylinder with its axis along Y."""
    return _s(cq.Workplane("XZ").center(x, z).circle(r).extrude(y1 - y0).translate((0, y1, 0)))


def prism_yz(pts, x0, x1):
    """(y, z) polygon extruded along X."""
    return _s(cq.Workplane("YZ").polyline(pts).close().extrude(x1 - x0).translate((x0, 0, 0)))


def prism_xz(pts, y0, y1):
    """(x, z) polygon extruded along Y."""
    return _s(cq.Workplane("XZ").polyline(pts).close().extrude(y1 - y0).translate((0, y1, 0)))


def prism_xy(pts, z0, z1):
    return _s(cq.Workplane("XY").polyline(pts).close().extrude(z1 - z0).translate((0, 0, z0)))


def revolve(pts, angle=360.0):
    """(r, z) polygon revolved about the Z axis."""
    return _s(cq.Workplane("XZ").polyline(pts).close().revolve(angle, (0, 0, 0), (0, 1, 0)))


def fuse(*shapes):
    r = shapes[0]
    for s in shapes[1:]:
        r = r.fuse(s)
    try:
        return r.clean()
    except Exception:
        return r


def rot_z(shape, deg, cx=0.0, cy=0.0):
    return shape.rotate(V(cx, cy, 0), V(cx, cy, 1), deg)


def offset_face(face, d):
    """Grow (d > 0) or shrink (d < 0) a flat face outline."""
    w = face.outerWire()
    f = cq.Face.makeFromWires(w.offset2D(d, "arc")[0])
    if (d < 0) != (f.Area() < face.Area()):
        f = cq.Face.makeFromWires(w.offset2D(-d, "arc")[0])
    return f


def extrude(face, z0, z1):
    s = cq.Solid.extrudeLinear(face, V(0, 0, z1 - z0))
    return s.translate(V(0, 0, z0 - face.Center().z))


# ------------------------------------------------------- shared geometry ----
def pod_box(inset, z0, z1):
    """Pod plan outline as a prism; inset = 0 for the outside, WALL for the cavity."""
    yn = Y_PART - (WALL if inset else 0.0)
    wp = cq.Workplane("XY").box(2 * (POD_HW - inset), yn - (Y_POD_S + inset), z1 - z0, centered=False)
    wp = wp.translate((-(POD_HW - inset), Y_POD_S + inset, z0))
    return _s(wp.edges("|Z").edges("<Y").fillet(POD_R - inset))


def region_north():
    """Everything on the wet side of the partition."""
    pts = [(Y_PART, -5), (BIG, -5), (BIG, BIG), (Y_PART - (BIG - Z_LEAN), BIG), (Y_PART, Z_LEAN)]
    return prism_yz(pts, -BIG, BIG)


def region_south():
    """Everything on the dry side, set back by the partition thickness."""
    k = WALL * sqrt(2)
    zk = Z_LEAN - (k - WALL)
    pts = [(Y_PART - WALL, -5), (Y_PART - WALL, zk), (Y_PART - k - (BIG - Z_LEAN), BIG), (-BIG, BIG), (-BIG, -5)]
    return prism_yz(pts, -BIG, BIG)


def region_solar(inner=False):
    """Everything below the solar face plane."""
    ya = Y_POD_S - 1.0
    pts = [(ya, -5), (BIG, -5), (BIG, solar_z(BIG, inner)), (ya, solar_z(ya, inner))]
    return prism_yz(pts, -BIG, BIG)


_FP = None


def footprints():
    """Plan outline of the dry bay at Z = 0: exact (F) and with rounded corners (Fs)."""
    global _FP
    if _FP is None:
        seg = cyl(R_SO, 0, 1).intersect(box(-BIG, BIG, -BIG, Y_PART, 0, 1))
        sol = fuse(seg, pod_box(0, 0, 1))
        f = cq.Workplane("XY").add(sol).faces("<Z").val()
        fs = offset_face(offset_face(f, -8.0), 8.0)
        _FP = (f, fs)
    return _FP


def mag_rest():
    """Magnet centre (x, z) in node coordinates when its end of the bucket is down."""
    t = radians(TIP_DEG)
    return MAG_X * cos(t) + MAG_Z * sin(t), Z_P - MAG_X * sin(t) + MAG_Z * cos(t)


def stop_top():
    """Height of the top of the stop bars so the bucket rests at TIP_DEG."""
    t = radians(TIP_DEG)
    zb = BK_FLOOR - BK_T                       # underside of the bucket floor
    xc = STOP_X + 1.5                          # the bar's outer top corner is the contact
    xb = (xc - zb * sin(t)) / cos(t)
    return Z_P - xb * sin(t) + zb * cos(t)


def on_solar_face(shape, s_centre, x_centre):
    """Move a shape built flat on XY (Z = outward) onto the solar face."""
    t = radians(TILT)
    yc = Y_POD_S + s_centre * cos(t)
    return shape.rotate(V(0, 0, 0), V(1, 0, 0), TILT).translate(V(x_centre, yc, solar_z(yc)))


# ------------------------------------------------------------------ body ----
def _saddle():
    y0, y1 = R_SO - 1.0, R_SO + SAD_D
    lower = box(-SAD_HW, SAD_HW, y0, y1, 0, 30)
    upper = prism_yz([(y0, 56), (y1, 56 + SAD_D + 1), (y1, 106), (y0, 106)], -SAD_HW, SAD_HW)
    s = fuse(lower, upper)
    vy = R_SO + 8.0
    hw = y1 - vy + 0.5
    s = s.cut(prism_xy([(0, vy), (hw, y1 + 0.5), (-hw, y1 + 0.5)], -1, 200))
    for za, zb in ((8, 23), (84, 99)):           # tunnels for the hose-clamp bands
        s = s.cut(box(-BIG, BIG, R_SO + 1.0, R_SO + 5.0, za, zb))
    return s


def _funnel_bosses():
    out = []
    xa, xb = R_SO - 1.0, R_SO + 9.5
    for sx in (1, -1):
        s = fuse(box(xa, xb, -5.5, 5.5, Z_SEAT - 9, Z_SEAT),
                 prism_xz([(xa, Z_SEAT - 9), (xb, Z_SEAT - 9), (xa, Z_SEAT - 9 - (xb - xa))], -5.5, 5.5))
        out.append(s if sx > 0 else s.mirror("YZ"))
    return out


def _grid():
    bars = [box(x - 0.8, x + 0.8, Y_PART - 0.2, R_SI + 1, 0, 1.2) for x in range(-54, 55, 6)]
    bars += [box(-R_SI - 1, R_SI + 1, y - 0.8, y + 0.8, 0, 1.2) for y in (-4.0, 20.0, 40.0)]
    g = fuse(*bars)
    return g.intersect(cyl(R_SI + 0.4, 0, 1.2)).intersect(box(-BIG, BIG, Y_PART - 0.2, BIG, 0, 2))


def _hall_block():
    xh, zh = mag_rest()
    yb = Y_PART - WALL
    z0 = zh - HALL_H / 2 - 0.6
    blk = fuse(box(xh - 3.6, xh + 3.6, yb - 3.0, yb + 0.2, z0, zh + HALL_H / 2 + 1.2),
               prism_yz([(yb + 0.2, z0 - 3.2), (yb + 0.2, z0), (yb - 3.0, z0)], xh - 3.6, xh + 3.6))
    pocket = box(xh - HALL_W / 2, xh + HALL_W / 2, yb - HALL_T, yb, z0 - 5, zh + HALL_H / 2)
    return blk, pocket


def body(solar=SOLAR):
    """solar=False leaves the south face plain (no panel recess or wire slot) for AA-powered nodes."""
    north, south = region_north(), region_south()
    shell = cyl(R_SO, 0, Z_SEAT)
    pod = pod_box(0, 0, Z_SEAT).intersect(region_solar())
    hx, hy = TW_INX / 2, TW_INY / 2
    tower = box(TX - hx - WALL, TX + hx + WALL, TY - hy - WALL, TY + hy + WALL, 0, Z_RIM)
    ox, oy = 2 * (hx + WALL), 2 * (hy + WALL)
    zh = Z_RIM - TW_HEAD                         # thick-walled head, chamfered underneath at 45 degrees
    head = _s(cq.Workplane("XY").workplane(offset=zh - WALL).center(TX, TY).rect(ox, oy)
              .workplane(offset=WALL).rect(ox + 2 * WALL, oy + 2 * WALL).loft())
    tower = fuse(tower, head, box(TX - ox / 2 - WALL, TX + ox / 2 + WALL, TY - oy / 2 - WALL, TY + oy / 2 + WALL, zh, Z_RIM))
    outer = fuse(shell, pod, tower, _saddle(), *_funnel_bosses(),
                 *[cyl(EAR_R, 0, EAR_H, ex, ey) for ex, ey in EARS])

    wet = cyl(R_SI, -1, Z_SEAT + 1).intersect(north)
    dry = fuse(cyl(R_SI, -1, Z_SEAT - 1).intersect(south),
               pod_box(WALL, -1, Z_SEAT - 3).intersect(region_solar(True)).intersect(south),
               box(TX - hx, TX + hx, TY - hy, TY + hy, -1, Z_RIM - WIN_T - WIN_CB),
               _s(cq.Workplane("XY").workplane(offset=Z_RIM - WIN_T - WIN_CB).center(TX, TY).rect(2 * hx, 2 * hy)
                  .workplane(offset=WIN_CB).rect(2 * hx - 2 * WIN_CB, 2 * hy - 2 * WIN_CB).loft()))
    b = outer.cut(wet).cut(dry)
    b = b.cut(cyl(R_SO + 1.6, Z_SEAT, Z_RIM + 1))        # room for the funnel collar beside the tower

    f, fs = footprints()
    flange = extrude(f, 0, FL_H).cut(extrude(offset_face(fs, -FL_W), -1, FL_H + 1))
    b = fuse(b, flange, _grid())
    groove = extrude(offset_face(fs, -(FL_W - GRV_W) / 2), -1, GRV_D).cut(
        extrude(offset_face(fs, -(FL_W + GRV_W) / 2), -2, GRV_D + 1))
    b = b.cut(groove)

    blk, pocket = _hall_block()
    b = fuse(b, blk).cut(pocket)

    s_c = 4.0 + PANEL_L / 2
    recess = on_solar_face(box(-PANEL_W / 2 - 0.3, PANEL_W / 2 + 0.3, -PANEL_L / 2 - 0.3, PANEL_L / 2 + 0.3, -0.8, 6), s_c, PANEL_X)
    slot = on_solar_face(box(-3, 3, -9, 9, -8, 1), s_c, PANEL_X)
    if solar:
        b = b.cut(recess).cut(slot)

    for ex, ey in EARS:
        b = b.cut(cyl(INSERT_D / 2, -1, SCREW_HOLE, ex, ey))
    for sx in (1, -1):
        b = b.cut(cyl(INSERT_D / 2, Z_SEAT - INSERT_L, Z_SEAT + 1, sx * (R_SO + 4.5), 0))
    return b.clean()


# ---------------------------------------------------------------- funnel ----
def funnel():
    k = WALL * sqrt(2)                         # radial thickness of the 45 degree cone wall
    ro = RA + LIPW
    rn = NOZ_RI + 1.6
    rc = R_SO + 1.0                            # collar radius
    prof = [(NOZ_RI, Z_NOZ), (NOZ_RI, Z_C0), (RA, Z_C1), (RA, Z_RIM),
            (RA + 0.8, Z_RIM), (ro, Z_RIM - 0.8),
            (ro, Z_SEAT + (rc - ro)), (rc, Z_SEAT), (ro, Z_SEAT),
            (ro, Z_C0 + (ro - NOZ_RI - k)), (rn, Z_C0 + (rn - NOZ_RI - k)), (rn, Z_NOZ)]
    f = revolve(prof)
    envelope = revolve([(0, Z_NOZ), (rn, Z_NOZ), (rn, Z_C0 + (rn - NOZ_RI - k)),
                        (ro, Z_C0 + (ro - NOZ_RI - k)), (ro, Z_RIM + 1), (0, Z_RIM + 1)])

    zt = stop_top()
    zb = zt - 3.5
    parts = [f]
    for sy in (1, -1):                          # hanger plates either side of the bucket
        p = box(-CAGE_HX, CAGE_HX, CAGE_Y0, CAGE_Y1, zb, Z_C1).cut(envelope)
        parts.append(p if sy > 0 else p.mirror("XZ"))
    for sx in (1, -1):                          # stop bars under the bucket floor
        parts.append(box(sx * STOP_X - 1.5, sx * STOP_X + 1.5, -CAGE_Y1, CAGE_Y1, zb, zt))
    xe0, xe1 = ro - 0.2, R_SO + 9.5             # screw ears on the collar
    for sx in (1, -1):
        ear = fuse(box(xe0, xe1, -5.5, 5.5, Z_SEAT, Z_SEAT + 3),
                   *[prism_xz([(xe0, Z_SEAT + 3), (xe1, Z_SEAT + 3), (xe0, Z_SEAT + 3 + (xe1 - xe0))], ya, yb)
                     for ya, yb in ((-5.5, -3.7), (3.7, 5.5))])
        ear = ear.cut(cyl(1.7, Z_SEAT - 1, Z_SEAT + 4, R_SO + 4.5, 0))
        parts.append(ear if sx > 0 else ear.mirror("YZ"))
    f = fuse(*parts)
    f = f.cut(ycyl(PIN_D / 2 + 0.03, -20, 20, 0, Z_P))   # press fit for the pivot pin
    f = f.cut(cyl(R_SO + 30, Z_RIM, Z_RIM + 30))          # nothing stands above the rim
    return f.clean()


# ---------------------------------------------------------------- bucket ----
def bucket():
    """Tipping bucket in its own frame: pivot axis along Y through the origin."""
    hw = BK_W / 2
    zf, zu = BK_FLOOR, BK_FLOOR - BK_T
    floor = box(-BK_L, BK_L, -hw, hw, zu, zf)
    prof = [(-BK_L, zu), (BK_L, zu), (BK_L, zf + BK_WALL_H), (0, zf + BK_PEAK_H), (-BK_L, zf + BK_WALL_H)]
    walls = [prism_xz(prof, hw - BK_T, hw), prism_xz(prof, -hw, -hw + BK_T)]
    zd = zf + BK_DIV_H
    divider = box(-BK_T / 2, BK_T / 2, -hw, hw, zf, zd + 0.1)
    w, f = BK_HEAD_HW, BK_HEAD_HW - BK_T / 2          # counterweight ridge: flare, block, 45 degree roof
    head = prism_xz([(-BK_T / 2, zd), (BK_T / 2, zd), (w, zd + f), (w, zd + f + BK_HEAD_H),
                     (0, zd + f + BK_HEAD_H + w), (-w, zd + f + BK_HEAD_H), (-w, zd + f)], -hw, hw)
    hub = prism_xz([(-3.2, zu), (3.2, zu), (3.2, 0.4), (1.4, 2.6), (-1.4, 2.6), (-3.2, 0.4)], -hw, hw)
    pil = [box(sx * MAG_X - 4, sx * MAG_X + 4, -hw, -hw + BK_T + 1.6, zf, zf + BK_WALL_H) for sx in (1, -1)]
    b = fuse(floor, *walls, divider, head, hub, *pil)
    b = b.cut(ycyl(PIN_D / 2 + 0.2, -hw - 1, hw + 1, 0, 0))
    for sx in (1, -1):
        b = b.cut(ycyl(MAG_D / 2 + 0.08, -hw - 1, -hw + MAG_T + 0.2, sx * MAG_X, MAG_Z))
    return b.clean()


def bucket_installed(tilt=TIP_DEG):
    """Bucket placed on its pivot, east end down by `tilt` degrees."""
    return bucket().rotate(V(0, 0, 0), V(0, 1, 0), tilt).translate(V(0, 0, Z_P))


# ------------------------------------------------------------------- lid ----
def lid():
    f, fs = footprints()
    parts = [extrude(offset_face(fs, -0.8), -LID_T, 0)]
    parts += [cyl(EAR_R - 0.3, -LID_T, 0, ex, ey) for ex, ey in EARS]
    parts.append(extrude(offset_face(fs, -(FL_W - TNG_W) / 2), 0, TNG_H).cut(
        extrude(offset_face(fs, -(FL_W + TNG_W) / 2), -1, TNG_H + 1)))

    # mast up the light tower: a square tube ending in a platform for the light sensor,
    # which sits just under the corbelled window
    z_floor = Z_RIM - WIN_T - 5.9               # top of the platform (board + 1 mm foam tape go on it)
    cx, cy = TW_INX - 0.5, TW_INY - 0.5         # platform fills the tower, so no light gets past it
    tube = box(TX - 7, TX + 7, TY - 7, TY + 7, 0, z_floor - 8).cut(box(TX - 5.4, TX + 5.4, TY - 5.4, TY + 5.4, 0.8, z_floor - 8))
    flare = _s(cq.Workplane("XY").workplane(offset=z_floor - 9.2).center(TX, TY).rect(14, 14)
               .workplane(offset=8.0).rect(cx, cy).loft())
    plat = box(TX - cx / 2, TX + cx / 2, TY - cy / 2, TY + cy / 2, z_floor - 1.2, z_floor + 0.6).cut(
        box(TX - cx / 2 + 1, TX + cx / 2 - 1, TY - cy / 2 + 1, TY + cy / 2 - 1, z_floor, Z_RIM))
    mast = fuse(tube, flare, plat)
    mast = mast.cut(box(TX - cx / 2 + 1, TX - cx / 2 + 5, TY - 4, TY + 4, z_floor - 12, z_floor + 1))  # cable drop
    parts.append(mast)

    # battery pocket: 2 x AA holder, held by four low rails (leads leave at the corners)
    bx0, by0 = -41.2, -85.0
    xm = bx0 + BAT_W / 2
    parts += [box(bx0 - 1.2, bx0, by0 + 8, by0 + BAT_L - 8, 0, 6), box(bx0 + BAT_W, bx0 + BAT_W + 1.2, by0 + 8, by0 + BAT_L - 8, 0, 6),
              box(xm - 4, xm + 4, by0 - 1.2, by0, 0, 6), box(xm - 4, xm + 4, by0 + BAT_L, by0 + BAT_L + 1.2, 0, 6)]

    # board deck: the Heltec T114 lies display side up, long axis north-south, USB end north, on four
    # ledge pads MCU_DECK above the lid. Everything wired to it goes underneath: the sensor cable comes
    # up through the collar below the board, the battery plug goes into the socket on its underside,
    # and the other leads come in under the open north end. The pads stop short of the header holes
    # that carry wires (9.6 to 31.4 mm from the USB end), so solder joints never sit on a pad.
    tw = bx0 + BAT_W + 1.2                      # the west rail stands against the battery pocket's east rail
    te = tw + 1.4 + MCU_W + 0.3                 # inside face of the east rail
    tn = -25.0                                  # north (USB) end of the board's seat
    ts = tn - MCU_L - 0.4
    zr = MCU_DECK + 1.6 + 1.2                   # rails stand 1.2 mm above the top of the board
    parts += [box(tw, tw + 1.4, ts - 1.4, tn, 0, zr), box(te, te + 1.4, ts - 1.4, tn, 0, zr),
              box(tw, te + 1.4, ts - 1.4, ts, 0, zr)]                       # two rails and the south end wall
    for ya, yb in ((tn - 9.6, tn - 0.6), (ts, tn - 31.4)):
        parts += [box(tw + 1.4, tw + 2.4, ya, yb, 0, MCU_DECK), box(te - 1.0, te, ya, yb, 0, MCU_DECK)]
    parts += [box(tw, tw + 4.9, tn, tn + 1.4, 0, zr), box(te - 3.5, te + 1.4, tn, tn + 1.4, 0, zr)]   # north corner stops; the USB socket sits between them

    parts.append(cyl(6.0, 0, 3.0, SH_X, SH_Y))   # raised collar round the sensor cable hole
    lid_ = fuse(*parts)
    lid_ = lid_.cut(cyl(4.0, -LID_T - 1, 4, SH_X, SH_Y))
    for ex, ey in EARS:
        lid_ = lid_.cut(cyl(1.7, -LID_T - 1, 1, ex, ey))
    return lid_.clean()


# ---------------------------------------------------------------- shield ----
def _shield_z():
    zt = -LID_T                                   # top of the shield touches the lid
    z_att0 = zt - (SH_RT - 9.0) - SH_CT           # roof cone underside at the tube
    atts = [z_att0 - k * SH_PITCH for k in range(1, SH_N + 1)]
    z_bot = atts[-1] - SH_CT - 16.0              # 16 mm skirt below the last louvre for the carrier's snap tabs
    return zt, z_att0, atts, z_bot


def shield(centre=None, ears=None):
    """The radiation shield. By default it hangs under the node's lid; thnode.py passes its own centre and ears."""
    cx0, cy0 = centre or (SH_X, SH_Y)
    ears = ears or EARS
    zt, z_att0, atts, z_bot = _shield_z()
    ro, rt = SH_RO, SH_RT + SH_TT
    roof = revolve([(5.0, zt), (9.0, zt), (ro, zt - (ro - 9.0)), (ro, zt - (ro - 9.0) - SH_CT),
                    (9.1, zt - 1.5), (5.0, zt - 1.5)])
    tube = revolve([(SH_RT, z_att0 + 0.5), (rt, z_att0 + 0.5 - SH_TT), (rt, z_bot), (SH_RT, z_bot)])   # top follows the roof cone
    parts = [roof, tube]
    ri = rt - 0.3
    for za in atts:
        parts.append(revolve([(ri, za), (ro, za - (ro - ri)), (ro, za - (ro - ri) - SH_CT), (ri, za - SH_CT)]))
    sh = fuse(*parts)

    # windows through the tube between louvres
    tops = [z_att0] + atts
    for i in range(len(tops) - 1):
        z_hi, z_lo = tops[i] - SH_CT - 1.5, tops[i + 1] + 1.5
        # twelve narrow windows per band: a curved lintel wider than about 6 mm cannot be bridged
        w = revolve([(SH_RT - 1, z_lo), (rt + 1, z_lo), (rt + 1, z_hi), (SH_RT - 1, z_hi)], 15.0)
        for j in range(12):
            sh = sh.cut(rot_z(w, j * 30.0 + (15.0 if i % 2 else 0.0)))

    # two small windows in the skirt: the carrier's snap tabs click into them
    snap = revolve([(SH_RT - 1, z_bot + SNAP_Z), (rt + 1, z_bot + SNAP_Z), (rt + 1, z_bot + SNAP_Z + 2.8), (SH_RT - 1, z_bot + SNAP_Z + 2.8)], 18.0)
    for a in (0.0, 180.0):
        sh = sh.cut(rot_z(snap, a - 9.0))

    # legs up to the four lid screws
    under_roof = revolve([(0, zt - 1.5), (9.1, zt - 1.5), (ro + 40, zt - (ro + 40 - 9.0) - SH_CT), (ro + 40, -BIG), (0, -BIG)])
    legs = []
    for ex, ey in ears:
        dx, dy = ex - cx0, ey - cy0
        rp, az = sqrt(dx * dx + dy * dy), degrees(atan2(dy, dx))
        r_hit = (rp - 2.0 + 9.0) / 2.0
        r_end = r_hit - 1.5
        leg = prism_xz([(rp - 2.0, zt), (r_end, zt - (rp - 2.0 - r_end)), (r_end, zt - (rp - 2.0 - r_end) - 6.0), (rp - 2.0, zt - 6.0)], -2.5, 2.5)
        pad = cyl(EAR_R - 0.3, zt - 2.5, zt, rp, 0).cut(cyl(1.7, zt - 4, zt + 1, rp, 0))
        # thin web filling the triangle between the leg and the lid plane: in print it stands on the
        # bed under the leg, so the leg is never a free cantilever
        web = prism_xz([(rp - 2.0, zt), (r_end, zt), (r_end, zt - (rp - 2.0 - r_end))], -0.6, 0.6)
        leg = fuse(leg, web).cut(under_roof).cut(cyl(1.7, zt - 8, zt + 1, rp, 0))
        legs.append(rot_z(fuse(leg, pad), az))
    sh = fuse(sh, *legs)
    return sh.translate(V(cx0, cy0, 0)).clean()


def carrier(centre=None):
    cx0, cy0 = centre or (SH_X, SH_Y)
    zt, z_att0, atts, z_bot = _shield_z()
    rp = SH_RT - 0.3
    cap = cyl(SH_RT + SH_TT + 2.0, z_bot - 2.0, z_bot)
    ring = cyl(rp, z_bot, z_bot + 5.0).cut(cyl(rp - 1.6, z_bot, z_bot + 6))
    gap = revolve([(rp - 3, z_bot), (rp + 1, z_bot), (rp + 1, z_bot + 7), (rp - 3, z_bot + 7)], 28.0)
    # snap tab: a 1 mm finger standing on the cap with a 45 degree bump that clicks into the shield
    tab = revolve([(rp - 1.0, z_bot), (rp, z_bot), (rp, z_bot + SNAP_Z + 3.6), (rp - 1.0, z_bot + SNAP_Z + 3.6)], 22.0)
    zb = z_bot + SNAP_Z + 0.1
    bump = revolve([(rp - 0.2, zb), (rp + SNAP_H, zb + SNAP_H + 0.2), (rp + SNAP_H, zb + 1.5), (rp - 0.2, zb + 2.6)], 16.0)
    parts = [cap]
    for a in (0.0, 180.0):
        ring = ring.cut(rot_z(gap, a - 14.0))
        parts += [rot_z(tab, a - 11.0), rot_z(bump, a - 8.0)]
    pw = SHT_PCB[1] + 1.0
    stem_top = z_bot + 20.0 + SHT_PCB[0] + 3.0
    stem = box(-3.2, -1.2, -pw / 2, pw / 2, z_bot, stem_top)          # board stands on edge, clear of the tabs
    rib = box(-9.0, -3.2, -1.2, 1.2, z_bot, z_bot + 18.0)
    c = fuse(*parts, ring, stem, rib)
    for a in range(0, 360, 45):                   # vents and drain
        c = c.cut(rot_z(cyl(2.4, z_bot - 3, z_bot + 1, 12.5, 0), a + 22.5))
    return c.translate(V(cx0, cy0, 0)).clean()


# ---------------------------------------------------------------- screen ----
def screen():
    r = 30.0
    z0 = Z_C0 + (r - NOZ_RI)                      # where a 30 mm disc sits in the cone
    disc = revolve([(0, z0), (r, z0), (r + 1.6, z0 + 1.6), (0, z0 + 1.6)])
    bars = [box(x - 0.8, x + 0.8, -r - 2, r + 2, z0, z0 + 1.6) for x in [i * 7.6 for i in range(-4, 5)]]
    bars += [box(-r - 2, r + 2, y - 0.8, y + 0.8, z0, z0 + 1.6) for y in [i * 7.6 for i in range(-4, 5)]]
    rim = disc.cut(revolve([(0, z0 - 1), (r - 1.6, z0 - 1), (r - 1.6, z0 + 3), (0, z0 + 3)]))
    return fuse(rim, fuse(*bars).intersect(disc)).clean()


# ------------------------------------------------------- fit-test pieces ----
# Small cuts of the real parts. Print these first: they prove the fits that matter
# before a nine hour body print.
def test_tower():
    """Top 30 mm of the light tower: window bridge, corbel and thick head."""
    hx, hy = TW_INX / 2 + 2 * WALL + 0.3, TW_INY / 2 + 2 * WALL + 0.3
    return body().intersect(box(TX - hx, TX + hx, TY - hy, TY + hy, Z_RIM - 30, Z_RIM + 1))


def test_mast():
    """Top 30 mm of the lid mast with the sensor platform. Must slide into test_tower."""
    return lid().intersect(box(TX - 16, TX + 16, TY - 13, TY + 13, Z_RIM - 36, Z_RIM + 1))


def test_corner_body():
    """South-west corner of the body flange: groove, screw ear and insert hole."""
    return body().intersect(box(-62, -28, -96, -68, 0, 11))


def test_corner_lid():
    """Matching corner of the lid: tongue and screw hole."""
    return lid().intersect(box(-62, -28, -96, -68, -LID_T - 1, 7))


def test_deck():
    """The board deck on a slab of the lid. The T114 must drop in flat and lift out freely."""
    return lid().intersect(box(-8.5, 21.5, -79.5, -22.8, -LID_T - 1, 16))


def test_hall():
    """The Hall switch pocket on a strip of the partition."""
    xh, zh = mag_rest()
    return body().intersect(box(xh - 7, xh + 7, Y_PART - WALL - 3.3, Y_PART + 0.01, 6.3, zh + 7))


def test_snap():
    """Bottom ring of the shield tube with the two snap windows. The carrier must click into it."""
    zt, z_att0, atts, z_bot = _shield_z()
    ring = cyl(SH_RT + SH_TT + 0.05, z_bot, z_bot + 15.4, SH_X, SH_Y)
    return shield().intersect(ring)


TESTS = {"test_snap": test_snap, "test_tower": test_tower, "test_mast": test_mast, "test_corner_body": test_corner_body,
         "test_corner_lid": test_corner_lid, "test_hall": test_hall, "test_deck": test_deck}

PARTS = {"body": body, "funnel": funnel, "bucket": bucket_installed, "lid": lid,
         "shield": shield, "carrier": carrier, "screen": screen}
PARTS.update(TESTS)
