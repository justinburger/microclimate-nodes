"""Gateway box parts (CadQuery). The numbers live in gateway_params.py.

Three printed parts, four pieces:
  gw_body   bell with the roof, the antenna bulkhead hole and the pole saddle
  gw_lid    closes the body from below; carries the Heltec V3 on a mast and the
            PoE splitter in a cradle beside it
  gw_gland  one half of the Ethernet cable gland (print two; gw_gland_b is the
            same for a fatter cable)

Power and data. One Ethernet cable carrying PoE comes up through the lid, straight
into the splitter's jack. The splitter's USB-C lead goes over to the board, which
stands USB end up to meet it. The board still talks over WiFi; the cable is power.

The lid joint (tongue, groove, 2 mm cord, four M3 screws into heat-set inserts)
and the saddle (V-block with two hose-clamp tunnels) are the node's.

All parts are modelled in their installed position. build.py turns each one to
its print orientation: the body prints roof down, so the inside of the roof,
where the bulkhead O-ring seals, is a smooth top surface.

REFS are stand-ins for the bought parts (board, splitter, plugs, bulkhead,
antenna). They are never printed; they are there for the clearance checks and
the pictures.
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
FLOOR_Z = GW_TIP_Z + GW_PCB_TIP         # slot floor: the board's two shoulders rest here
USB_Z = GW_TIP_Z + GW_PCB_L             # the board's upper end, where the USB-C socket is
KEY_Z = GW_TIP_Z + 1.5                  # keyhole for the antenna lead, level with the U.FL socket
SPL_TOP = GW_JACK_Z + GW_SPL_L          # top of the splitter, where its two leads come out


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
    """The mast and board are drawn about X = 0 on the +Y side; they live on the south side, at GW_BOARD_X."""
    return shape.mirror("XZ").translate(V(GW_BOARD_X, 0, 0))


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
    """Board cradle, drawn about X = 0 with its back plate on the +Y side. The board stands USB end up."""
    zt = GW_MAST_Z
    xo = RAIL_XE + GW_WEB
    yf = SLOT_Y0 - GW_LIP_T
    parts = [box(-xo, xo, GW_BACK_Y, GW_BACK_Y + GW_BACK_T, 0, zt)]
    for sx in (1, -1):
        rail = box(RAIL_XI, xo, yf, GW_BACK_Y + 0.01, 0, zt)
        # slot for the board edge; its flat floor carries the shoulder beside the board's narrow tip
        rail = rail.cut(box(RAIL_XI - 1, RAIL_XE, SLOT_Y0, SLOT_Y1, FLOOR_Z, zt + 1))
        # window above the board's upper end: a small tie through it stops the board lifting out
        rail = rail.cut(box(RAIL_XI - 1, xo + 1, SLOT_Y0, SLOT_Y1, USB_Z + 0.9, USB_Z + 4.1))
        parts.append(rail if sx > 0 else rail.mirror("YZ"))
    m = fuse(*parts)
    # keyhole through the west lip, level with the U.FL socket: the antenna lead presses in from the
    # front and runs straight across to its plug, so a tug on the lead never reaches the plug
    # (the mouth's roof rises at 45 degrees toward the front, so it prints without support)
    yk = yf + 2.3
    m = m.cut(prism_yz([(yf - 1, KEY_Z - 0.7), (yk, KEY_Z - 0.7), (yk, KEY_Z + 0.7), (yf - 1, KEY_Z + 0.7 + (yk - yf + 1))],
                       -xo - 1, -RAIL_XI + 1))
    m = m.cut(xcyl(1.15, -xo - 1, -RAIL_XI + 1, yk, KEY_Z))
    return m


def _cradle():
    """Three-sided pocket for the PoE splitter, open to the north. The splitter stands on two ledges, jack down."""
    xs, ys = GW_SPL_X, GW_SPL_Y
    hi = GW_SPL_W / 2 + GW_SPL_PLAY             # inside half width
    ho = hi + GW_CRADLE_T
    yb = ys - GW_SPL_T / 2 - GW_SPL_PLAY        # inside face of the back wall
    yn = ys + GW_SPL_T / 2                      # the side walls end level with the splitter's north face
    zt = GW_JACK_Z + GW_CRADLE_H
    east = fuse(box(xs + hi, xs + ho, yb - 0.01, yn, 0, zt),
                # ledge under one side of the jack end, on a 45 degree corbel so it prints without support
                prism_xz([(xs + hi + 0.01, GW_JACK_Z - 2.0 - GW_LEDGE), (xs + hi - GW_LEDGE, GW_JACK_Z - 2.0),
                          (xs + hi - GW_LEDGE, GW_JACK_Z), (xs + hi + 0.01, GW_JACK_Z)], yb - 0.01, yn))
    c = fuse(box(xs - ho, xs + ho, yb - GW_CRADLE_T, yb, 0, zt), east, east.mirror("YZ", V(xs, 0, 0)))
    # shallow groove round the outside for the tie that holds the splitter in
    g0, g1 = GW_TIE_Z
    c = c.cut(box(xs - ho - 1, xs + ho + 1, yb - GW_CRADLE_T - 1, yn + 1, g0, g1).cut(
        box(xs - ho + 0.8, xs + ho - 0.8, yb - GW_CRADLE_T + 0.8, yn + 5, g0 - 1, g1 + 1)))
    return c


def gw_lid():
    parts = [rprism(0.8, -LID_T, 0)]
    for cx, cy in ear_xy():
        r = EAR_R - 0.3
        tab = fuse(cyl(r, -LID_T, 0, abs(cx), cy), box(GW_HX - 3.0, abs(cx), cy - r, cy + r, -LID_T, 0))
        parts.append(tab if cx > 0 else tab.mirror("YZ"))
    parts.append(rprism((FL_W - TNG_W) / 2, 0, TNG_H).cut(rprism((FL_W + TNG_W) / 2, -1, TNG_H + 1)))
    parts.append(south(_mast()))
    parts.append(_cradle())
    lid = fuse(*parts)
    lid = lid.cut(stadium(GW_SPL_X, GW_SPL_Y, GW_PLUG_SLOT[0], GW_PLUG_SLOT[1], -LID_T - 1, 1))
    for cx, cy in ear_xy():
        lid = lid.cut(cyl(1.7, -LID_T - 1, 1, cx, cy))
    return lid.clean()


# ----------------------------------------------------------------- gland ----
def _gland_whole(bore):
    cx, cy = GW_SPL_X, GW_SPL_Y
    ln, wd = GW_PLUG_SLOT[0] - 0.4, GW_PLUG_SLOT[1] - 0.4
    zb = -LID_T - GW_GLAND_DROP
    g = fuse(stadium(cx, cy, ln, wd, zb, 0.01),                 # stem through the lid
             stadium(cx, cy, ln + 4, wd + 4, 0, 2.0))           # collar that sits on the lid, inside
    zg0, zg1 = -LID_T - 6.0, -LID_T - 2.4                       # groove for the zip tie, under the lid
    g = g.cut(stadium(cx, cy, ln + 6, wd + 6, zg0, zg1).cut(stadium(cx, cy, ln - 1.6, wd - 1.6, zg0 - 1, zg1 + 1)))
    return g.cut(cyl(bore / 2, zb - 1, 3, cx, cy))


def gw_gland(side=1, bore=GW_CABLE_DS[0]):
    """One half of the cable gland. The halves are identical; 0.25 mm comes off each so the tie can clamp."""
    cy = GW_SPL_Y
    keep = box(-BIG, BIG, cy + 0.25, BIG, -BIG, BIG) if side > 0 else box(-BIG, BIG, -BIG, cy - 0.25, -BIG, BIG)
    return _gland_whole(bore).intersect(keep).clean()


def gw_gland_b(side=1):
    """The same half with the larger bore, for a fatter cable."""
    return gw_gland(side, GW_CABLE_DS[1])


# ------------------------------------------------- stand-ins (not printed) ----
def ref_board():
    """Heltec WiFi LoRa 32 V3 in the cradle: outline and tall parts from Heltec's STEP model and datasheet."""
    hw, zb, zt = GW_PCB_W / 2, GW_TIP_Z, USB_Z
    c, zs = GW_PCB_CH, FLOOR_Z
    # outline in (x, z): the narrow tip with the U.FL socket down, the USB end up
    pts = [(-hw + 7.62, zb), (hw - 7.62, zb), (hw - 3.81, zs), (hw, zs), (hw, zt - c), (hw - c, zt),
           (-hw + c, zt), (-hw, zt - c), (-hw, zs), (-hw + 3.81, zs)]
    y0 = GW_PCB_Y
    b = fuse(prism_xz(pts, y0, y0 + GW_PCB_T),
             box(-9.28, 9.28, y0 - GW_PCB_TOP, y0, zt - 49.1, zt - 15.9),              # OLED and its frame
             box(-4.47, 4.47, y0 - 3.25, y0 + 0.85, zt - 7.5, zt + 0.36),               # USB-C socket
             box(-2.29, 2.29, y0 + GW_PCB_T, y0 + GW_PCB_T + GW_PCB_BOT, zt - 6.9, zt - 2.8),  # battery socket
             box(6.43, 9.38, y0 - 2.0, y0, zt - 5.9, zt - 0.9), box(-9.38, -6.43, y0 - 2.0, y0, zt - 5.9, zt - 0.9),
             box(-1.5, 1.5, y0 - 2.5, y0, zb - 0.2, zb + 3.1))                         # U.FL socket and plug
    return south(b)


def ref_usb():
    """The splitter's USB-C plug in the board (13 x 8 mm, 26 mm long with its boot) and the start of its lead."""
    z0 = USB_Z + 0.36
    return south(fuse(box(-6.5, 6.5, PLUG_Y - 4.0, PLUG_Y + 4.0, z0, z0 + 26), cyl(1.9, z0 + 25, z0 + 36, 0, PLUG_Y)))


def ref_splitter():
    """UCTRONICS U6115: the body, and the first 12 mm of the two leads that leave its top."""
    xs, ys = GW_SPL_X, GW_SPL_Y
    return fuse(box(xs - GW_SPL_W / 2, xs + GW_SPL_W / 2, ys - GW_SPL_T / 2, ys + GW_SPL_T / 2, GW_JACK_Z, SPL_TOP),
                cyl(3.0, SPL_TOP - 0.1, SPL_TOP + 12, xs - 5.0, ys), cyl(3.0, SPL_TOP - 0.1, SPL_TOP + 12, xs + 5.0, ys))


def ref_rj45():
    """A bare RJ45 plug in the splitter's jack, a short boot, and the cable down through the gland."""
    xs, ys = GW_SPL_X, GW_SPL_Y
    return fuse(box(xs - 5.85, xs + 5.85, ys - 4.0, ys + 4.0, GW_JACK_Z - 13.0, GW_JACK_Z),
                cyl(3.4, GW_JACK_Z - 24.0, GW_JACK_Z - 12.9, xs, ys),
                cyl((GW_CABLE_DS[0] - 0.4) / 2, -LID_T - 40, GW_JACK_Z - 23.9, xs, ys))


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
# bought parts in them before the long plate.
def test_rail():
    """Slice of the mast round the board seat: the board's tip end must drop into the rails and sit on its shoulders."""
    xo = RAIL_XE + GW_WEB + 0.5
    return gw_lid().intersect(box(GW_BOARD_X - xo, GW_BOARD_X + xo, -BIG, BIG, FLOOR_Z - 6.0, FLOOR_Z + 9.0))


def test_roof():
    """Disc of the roof with the bulkhead hole: checks the hole, the O-ring seat and how much thread is left."""
    zi = GW_H - GW_ROOF_T
    return gw_body().intersect(cyl(17.0, zi - 0.01, GW_H + 1, GW_N_X, GW_N_Y)).intersect(rprism(GW_ROOF_C + 0.5, zi - 1, GW_H + 1))


def test_cradle():
    """Foot of the splitter cradle on a patch of the lid, with the cable opening: the splitter must stand on
    the ledges, an RJ45 plug must pass the opening, and the two gland halves must close round the cable in it."""
    ho = GW_SPL_W / 2 + GW_SPL_PLAY + GW_CRADLE_T + 1.0
    return gw_lid().intersect(box(GW_SPL_X - ho, GW_SPL_X + ho, GW_SPL_Y - GW_SPL_T / 2 - GW_CRADLE_T - 1.5,
                                  GW_SPL_Y + GW_SPL_T / 2 + 1.0, -LID_T - 1, GW_JACK_Z + 6.0))


TESTS = {"gw_test_rail": test_rail, "gw_test_roof": test_roof, "gw_test_cradle": test_cradle}

PARTS = {"gw_body": gw_body, "gw_lid": gw_lid, "gw_gland": gw_gland, "gw_gland_b": gw_gland_b}
PARTS.update(TESTS)
REFS = {"gw_ref_board": ref_board, "gw_ref_usb": ref_usb, "gw_ref_splitter": ref_splitter, "gw_ref_rj45": ref_rj45,
        "gw_ref_bulkhead": ref_bulkhead, "gw_ref_antenna": ref_antenna, "gw_ref_gland2": lambda: gw_gland(-1)}
