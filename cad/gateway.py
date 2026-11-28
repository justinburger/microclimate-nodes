"""Gateway box parts (CadQuery). The numbers live in gateway_params.py.

Three printed parts, four pieces:
  gw_body   bell with the roof, the antenna bulkhead hole and the pole saddle
  gw_lid    closes the body from below; carries the Heltec V3 on a mast
  gw_gland  one half of the USB cable gland (print two)

The lid joint (tongue, groove, 2 mm cord, four M3 screws into heat-set inserts)
and the saddle (V-block with two hose-clamp tunnels) are the node's.

All parts are modelled in their installed position. build.py turns each one to
its print orientation: the body prints roof down, so the inside of the roof,
where the bulkhead O-ring seals, is a smooth top surface.

REFS are stand-ins for the bought parts (board, plug, bulkhead, antenna). They
are never printed; they are there for the clearance checks and the pictures.
"""
from math import sqrt

import cadquery as cq

from gateway_params import *  # noqa: F401,F403
from node import BIG, V, _s, box, cyl, fuse, prism_xy, prism_xz, prism_yz
from params import *  # noqa: F401,F403

K45 = WALL * sqrt(2) - WALL             # extra height a 45 degree wall needs to stay WALL thick
PLUG_Y = GW_PCB_Y - GW_USB_OFF          # USB plug axis, distance south of centre (mast frame: +Y)
RAIL_XI = GW_PCB_W / 2 - GW_EDGE        # inner edge of the rail lips
RAIL_XE = GW_PCB_W / 2 + 0.2            # bottom of the rail slot (0.2 mm side play)
SLOT_Y0 = GW_PCB_Y - 0.15               # slot faces, mast frame
SLOT_Y1 = SLOT_Y0 + GW_SLOT
FLOOR_Z = GW_USB_Z + (RAIL_XI - (GW_PCB_W / 2 - GW_PCB_CH))   # where the board's corner cuts land


# ---------------------------------------------------------------- helpers ----
def rprism(inset, z0, z1):
    """Footprint outline shrunk by `inset`, as a prism."""
    wp = cq.Workplane("XY").box(2 * (GW_HX - inset), 2 * (GW_HY - inset), z1 - z0, centered=(True, True, False))
    return _s(wp.translate((0, 0, z0)).edges("|Z").fillet(GW_R - inset))


def _outline(inset, z):
    return cq.Workplane("XY").add(rprism(inset, 0, 1)).faces("<Z").val().outerWire().translate(V(0, 0, z))


def taper(i0, z0, i1, z1):
    """Solid between the outline at inset i0, height z0 and the outline at inset i1, height z1."""
    return cq.Solid.makeLoft([_outline(i0, z0), _outline(i1, z1)], True)


def stadium(cx, cy, length, width, z0, z1):
    """Slot shape, long axis along X."""
    h = (length - width) / 2
    return fuse(box(cx - h, cx + h, cy - width / 2, cy + width / 2, z0, z1),
                cyl(width / 2, z0, z1, cx - h, cy), cyl(width / 2, z0, z1, cx + h, cy))


def xcyl(r, x0, x1, y=0.0, z=0.0):
    """Cylinder with its axis along X."""
    return _s(cq.Workplane("YZ").center(y, z).circle(r).extrude(x1 - x0).translate((x0, 0, 0)))


def south(shape):
    """The mast, board and gland are drawn on the +Y side; they live on the south side, away from the pole."""
    return shape.mirror("XZ")


def ear_xy():
    return [(sx * (GW_HX + GW_EAR_OUT), sy * GW_EAR_Y) for sx in (1, -1) for sy in (1, -1)]


# ------------------------------------------------------------------ body ----
def _ear(cx, cy):
    """Screw ear on a side wall. Its top slopes back to the wall at 45 degrees so it prints roof-down."""
    x, xo, zt = abs(cx), abs(cx) + EAR_R, GW_EAR_H
    zw = zt + (xo - GW_HX) + 1.0
    col = fuse(cyl(EAR_R, 0, zw, x, cy), box(GW_HX - 1.0, x, cy - EAR_R, cy + EAR_R, 0, zw))
    keep = prism_xz([(GW_HX - 1.0, 0), (xo, 0), (xo, zt), (GW_HX - 1.0, zw)], cy - EAR_R - 1, cy + EAR_R + 1)
    e = col.intersect(keep)
    return e if cx > 0 else e.mirror("YZ")


def _saddle():
    y0, y1 = GW_HY - 1.0, GW_HY + SAD_D
    z_end = GW_H - GW_ROOF_C - 0.5              # the saddle fades into the wall just under the roof
    s = prism_yz([(y0, 0), (y1, 0), (y1, z_end - (y1 - y0)), (y0, z_end)], -SAD_HW, SAD_HW)
    vy = GW_HY + 8.0
    hw = y1 - vy + 0.5
    s = s.cut(prism_xy([(0, vy), (hw, y1 + 0.5), (-hw, y1 + 0.5)], -1, GW_H + 10))
    for za, zb in GW_CLAMPS:                    # tunnels for the hose-clamp bands
        s = s.cut(box(-BIG, BIG, GW_HY + 1.0, GW_HY + 5.0, za, zb))
    return s


def gw_body():
    H, C, T = GW_H, GW_ROOF_C, GW_ROOF_T
    outer = fuse(rprism(0, 0, H - C + 0.01), taper(0, H - C, C, H),
                 _saddle(), *[_ear(cx, cy) for cx, cy in ear_xy()])

    zf = FL_H + (FL_W - WALL)                   # the flange tapers back to the wall (prints without support)
    zw = H - C - K45                            # inside walls are vertical up to here
    i_top = WALL + (H - T - zw)                 # inset of the flat inside of the roof
    cav = fuse(rprism(FL_W, -1, FL_H + 0.01), taper(FL_W, FL_H, WALL, zf),
               rprism(WALL, zf - 0.01, zw + 0.01), taper(WALL, zw, i_top, H - T))
    b = outer.cut(cav)

    groove = rprism((FL_W - GRV_W) / 2, -1, GRV_D).cut(rprism((FL_W + GRV_W) / 2, -2, GRV_D + 1))
    b = b.cut(groove)
    b = b.cut(cyl(GW_N_HOLE / 2, H - T - 1, H + 1, GW_N_X, GW_N_Y))
    for cx, cy in ear_xy():
        b = b.cut(cyl(INSERT_D / 2, -1, GW_SCREW_HOLE, cx, cy))
    return b.clean()


# ------------------------------------------------------------------- lid ----
def _mast():
    """Board cradle, drawn with its back plate on the +Y side."""
    zt = GW_MAST_Z
    xo = RAIL_XE + GW_WEB
    yf = SLOT_Y0 - GW_LIP_T
    parts = [box(-xo, xo, GW_BACK_Y, GW_BACK_Y + GW_BACK_T, 0, zt)]
    for sx in (1, -1):
        rail = box(RAIL_XI, xo, yf, GW_BACK_Y + 0.01, 0, zt)
        # slot for the board edge; its floor slopes at 45 degrees to seat the board's corner cut
        rail = rail.cut(prism_xz([(RAIL_XI - 1, FLOOR_Z - 1), (RAIL_XE, FLOOR_Z + (RAIL_XE - RAIL_XI)),
                                  (RAIL_XE, zt + 1), (RAIL_XI - 1, zt + 1)], SLOT_Y0, SLOT_Y1))
        # window for the zip tie that stops the board lifting out
        z_tip = GW_USB_Z + GW_PCB_L
        rail = rail.cut(box(RAIL_XI - 1, xo + 1, SLOT_Y0, SLOT_Y1, z_tip + 0.9, z_tip + 4.1))
        parts.append(rail if sx > 0 else rail.mirror("YZ"))
    m = fuse(*parts)
    # keyhole in the top of one lip: the antenna lead presses in here, so a tug never reaches the U.FL plug
    yk = yf + 2.3
    m = m.cut(box(RAIL_XI - 1, xo + 1, yk - 0.7, yk + 0.7, zt - 4.0, zt + 1))
    m = m.cut(xcyl(1.15, RAIL_XI - 1, xo + 1, yk, zt - 4.0))
    return m


def gw_lid():
    parts = [rprism(0.8, -LID_T, 0)]
    for cx, cy in ear_xy():
        r = EAR_R - 0.3
        tab = fuse(cyl(r, -LID_T, 0, abs(cx), cy), box(GW_HX - 3.0, abs(cx), cy - r, cy + r, -LID_T, 0))
        parts.append(tab if cx > 0 else tab.mirror("YZ"))
    parts.append(rprism((FL_W - TNG_W) / 2, 0, TNG_H).cut(rprism((FL_W + TNG_W) / 2, -1, TNG_H + 1)))
    parts.append(south(_mast()))
    lid = fuse(*parts)
    lid = lid.cut(south(stadium(0, PLUG_Y, GW_PLUG_SLOT[0], GW_PLUG_SLOT[1], -LID_T - 1, 1)))
    for cx, cy in ear_xy():
        lid = lid.cut(cyl(1.7, -LID_T - 1, 1, cx, cy))
    return lid.clean()


# ----------------------------------------------------------------- gland ----
def _gland_whole():
    ln, wd = GW_PLUG_SLOT[0] - 0.4, GW_PLUG_SLOT[1] - 0.4
    zb = -LID_T - GW_GLAND_DROP
    g = fuse(stadium(0, PLUG_Y, ln, wd, zb, 0.01),              # stem through the lid
             stadium(0, PLUG_Y, ln + 4, wd + 4, 0, 2.0))        # collar that sits on the lid, inside
    zg0, zg1 = -LID_T - 6.0, -LID_T - 2.4                       # groove for the zip tie, under the lid
    g = g.cut(stadium(0, PLUG_Y, ln + 6, wd + 6, zg0, zg1).cut(stadium(0, PLUG_Y, ln - 1.6, wd - 1.6, zg0 - 1, zg1 + 1)))
    return g.cut(cyl(GW_CABLE_D / 2, zb - 1, 3, 0, PLUG_Y))


def gw_gland(side=1):
    """One half of the cable gland. The halves are identical; 0.25 mm comes off each so the tie can clamp."""
    keep = box(-BIG, BIG, PLUG_Y + 0.25, BIG, -BIG, BIG) if side > 0 else box(-BIG, BIG, -BIG, PLUG_Y - 0.25, -BIG, BIG)
    return south(_gland_whole().intersect(keep)).clean()


def gw_gland_pair():
    return fuse(gw_gland(1), gw_gland(-1))


# ------------------------------------------------- stand-ins (not printed) ----
def ref_board():
    """Heltec WiFi LoRa 32 V3 in the cradle: outline and tall parts from Heltec's STEP model and datasheet."""
    hw, e0 = GW_PCB_W / 2, GW_USB_Z
    c = GW_PCB_CH
    # outline in (x, z): USB end down, the narrow tongue with the U.FL socket up
    zs = e0 + GW_PCB_L - 3.81
    pts = [(-hw + c, e0), (hw - c, e0), (hw, e0 + c), (hw, zs), (hw - 3.81, zs), (hw - 7.62, e0 + GW_PCB_L),
           (-hw + 7.62, e0 + GW_PCB_L), (-hw + 3.81, zs), (-hw, zs), (-hw, e0 + c)]
    y0 = GW_PCB_Y
    b = fuse(prism_xz(pts, y0, y0 + GW_PCB_T),
             box(-9.28, 9.28, y0 - GW_PCB_TOP, y0, e0 + 15.9, e0 + 49.1),              # OLED and its frame
             box(-4.47, 4.47, y0 - 3.25, y0 + 0.85, e0 - 0.36, e0 + 7.5),               # USB-C socket
             box(-2.29, 2.29, y0 + GW_PCB_T, y0 + GW_PCB_T + GW_PCB_BOT, e0 + 2.8, e0 + 6.9),  # battery socket
             box(6.43, 9.38, y0 - 2.0, y0, e0 + 0.9, e0 + 5.9), box(-9.38, -6.43, y0 - 2.0, y0, e0 + 0.9, e0 + 5.9),
             box(-1.5, 1.5, y0 - 2.5, y0, e0 + GW_PCB_L - 3.1, e0 + GW_PCB_L + 0.2))     # U.FL socket and plug
    return south(b)


def ref_plug():
    """A bulky USB-C plug (13 x 8 mm, 26 mm long with its boot) and 4 mm cable."""
    zt = GW_USB_Z - 0.36
    p = fuse(box(-6.5, 6.5, PLUG_Y - 4.0, PLUG_Y + 4.0, zt - 26, zt), cyl(2.0, -LID_T - 40, zt - 25, 0, PLUG_Y))
    return south(p)


def ref_bulkhead():
    """N-female bulkhead pigtail: flange and O-ring inside, washer and nut outside."""
    zi, zo = GW_H - GW_ROOF_T, GW_H
    return fuse(cyl(12.0, zi - 4.0, zi, GW_N_X, GW_N_Y),            # flange (largest common size)
                cyl(3.5, zi - 26.0, zi - 3.9, GW_N_X, GW_N_Y),      # crimp ferrule and heat shrink
                cyl(7.94, zi - 0.1, zo + 19.0, GW_N_X, GW_N_Y),     # 5/8-24 thread
                cyl(12.0, zo, zo + 4.0, GW_N_X, GW_N_Y))            # washer and nut


def ref_antenna():
    """ALFA AOA-915-5ACM: 22 mm diameter, 180 mm long, N-male."""
    z0 = GW_H + 5.0
    return cyl(11.0, z0, z0 + 180.0, GW_N_X, GW_N_Y)


# ------------------------------------------------------- fit-test pieces ----
# Small cuts of the real parts, a few grams in all. Print them first and try the
# bought parts in them before the three and a half hour plate.
def test_rail():
    """Slice of the mast round the board seat: the board's USB end must drop into the rails and sit square."""
    return gw_lid().intersect(box(-BIG, BIG, -BIG, BIG, FLOOR_Z - 6.0, FLOOR_Z + 9.0))


def test_roof():
    """Disc of the roof with the bulkhead hole: checks the hole, the O-ring seat and how much thread is left."""
    zi = GW_H - GW_ROOF_T
    return gw_body().intersect(cyl(17.0, zi - 0.01, GW_H + 1, GW_N_X, GW_N_Y)).intersect(rprism(GW_ROOF_C + 0.5, zi - 1, GW_H + 1))


def test_slot():
    """The lid's cable opening: a USB-C plug must pass, and the two gland halves must close round the cable in it."""
    return gw_lid().intersect(box(-RAIL_XI + 0.3, RAIL_XI - 0.3, -(GW_BACK_Y - 0.3), -PLUG_Y + 9.0, -LID_T - 1, 0.0))


TESTS = {"gw_test_rail": test_rail, "gw_test_roof": test_roof, "gw_test_slot": test_slot}

PARTS = {"gw_body": gw_body, "gw_lid": gw_lid, "gw_gland": gw_gland}
PARTS.update(TESTS)
REFS = {"gw_ref_board": ref_board, "gw_ref_plug": ref_plug, "gw_ref_bulkhead": ref_bulkhead,
        "gw_ref_antenna": ref_antenna, "gw_ref_gland2": lambda: gw_gland(-1)}
