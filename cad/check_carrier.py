"""Does the sensor carrier go in, stay in, and come out? Geometry tests against the shield, and the spring sums.

    ../.venv/bin/python check_carrier.py

The carrier's spring arm is moved through every step of its use against a model of the shield
tube, and the overlap between the two solids is measured each time:

  seated     the arm at rest in the window: nothing overlaps
  pull       the carrier pulled straight down: the hook must run into the sill, however far the arm is bent
  shove      the carrier pushed sideways as far as its plug allows: the hooks must still be on their sills
  push in    the carrier raised into the tube: how far the tube bends the arm, and where the hook jumps out
  twist      the carrier turned: how far the window's edge bends the arm, and the angle at which it is free

This is run for the shield as drawn and for shields that printed small, large, or with a sagged
window, because the shield is already printed and cannot be changed. The spring sums use the
maker's figures for ASA printed flat. Exit code 1 if any line fails.
"""
import sys
from math import atan, degrees, radians, sqrt, tan

import node
from node import V, carrier_dims, carrier_seat, cyl, revolve, rot_z
from params import *  # noqa: F401,F403

ZB = node._shield_z()[3]
HEAD = node._carrier_head(ZB)
TOL = 0.02                      # mm3 of overlap counted as touching, not clashing
E_ASA = (1900.0, 2400.0)        # MPa, printed flat (bending along the layers): low and high figures
S_ASA = 37.0                    # MPa tensile strength, printed flat
MU = (0.2, 0.5)                 # ASA on ASA, slippery to grippy
FAILS = []


def tube(r=SH_RT, sill=SNAP_Z, win_h=SNAP_WIN_H, win_deg=18.0, h=26.0):
    """The bottom of the shield tube with its two snap windows, drawn about the carrier's axis."""
    t = revolve([(r, ZB), (r + SH_TT, ZB), (r + SH_TT, ZB + h), (r, ZB + h)])
    w = revolve([(r - 1, ZB + sill), (r + SH_TT + 1, ZB + sill), (r + SH_TT + 1, ZB + sill + win_h), (r - 1, ZB + sill + win_h)], win_deg)
    for a in (0.0, 180.0):
        t = t.cut(rot_z(w, a - win_deg / 2))
    return t


def latch(flex=0.0, drop=0.0, turn=0.0, dx=0.0, dy=0.0, side=1):
    """One hook and its arm: pushed in by flex, lowered by drop, turned about the axis, shoved sideways."""
    s = HEAD.translate(V(-flex, 0, 0))               # only the block and hook can touch the tube; the pair of strips slides it without tilting
    if side < 0:
        s = s.mirror("YZ")
    if turn:
        s = rot_z(s, turn)
    return s.translate(V(dx, dy, -drop))


def overlap(a, b):
    try:
        return a.intersect(b).Volume()
    except Exception:  # noqa: BLE001
        return 0.0


def least_flex(t, lo=0.0, hi=2.6, steps=8, **kw):
    """Smallest bend of the arm at which it no longer overlaps the tube (None if even hi overlaps)."""
    if overlap(latch(hi, **kw), t) > TOL:
        return None
    if overlap(latch(lo, **kw), t) <= TOL:
        return lo
    for _ in range(steps):
        mid = (lo + hi) / 2
        if overlap(latch(mid, **kw), t) > TOL:
            lo = mid
        else:
            hi = mid
    return hi


def row(ok, text):
    print(("  ok    " if ok else "  FAIL  ") + text, flush=True)
    if not ok:
        FAILS.append(text)


def arm_spring():
    """Force per mm at the hook and bending strain per mm, for the pair of strips.

    Each strip is built in at both ends (crossbar above, hook block below) and the block slides
    sideways without turning, so each bends in an S: force = 12 E I d / L^3, strain = 3 t d / L^2.
    """
    d = carrier_dims()
    w = CAR_BED + CAR_ARM_TOP
    inertia = w * CAR_ARM_T ** 3 / 12                 # one strip
    z_h1 = d["z_catch"] + CAR_NOSE_ROOT + d["slope"]
    length = CAR_ARM_ROOT - z_h1 - 1.2                # the rounded corners stiffen about 0.6 mm at each end
    k = [2 * 12 * e * inertia / length ** 3 for e in E_ASA]
    return k, 3 * CAR_ARM_T / length ** 2, inertia, length, w


def rest(t, r=SH_RT, sill=SNAP_Z, win_h=SNAP_WIN_H, **kw):
    """Where the hook really comes to rest in this tube, found by moving the solids, not from the sums.

    Start with the carrier pushed hard up and let the hook go out as far as the window allows. Then
    let the carrier hang as low as the sill allows, let the hook out again, and repeat until it
    settles. Returns (bend, how far below hard-up); (bend, None) if the hook cannot get into the window.
    """
    flex = least_flex(t, drop=0.0, **kw)
    if flex is None or r_tip() - flex - r < 0.3:
        return flex, None
    drop = 0.0
    for _ in range(3):
        lo, hi = drop, 1.8                             # lowest position without the hook cutting into the sill
        for _ in range(8):
            mid = (lo + hi) / 2
            if overlap(latch(flex, mid, **kw), t) > TOL:
                hi = mid
            else:
                lo = mid
        drop = lo
        flex = least_flex(t, drop=max(0.0, drop - 0.02), **kw)   # a hair above the sill, so touching is not counted as cutting
    return flex, drop


def r_tip():
    return carrier_dims()["r_tip"]


def sway_pull(e, inertia, length, a_out, a_in):
    """Straight pull per arm at which the pair of strips gives way sideways.

    Each strip is built in at both ends, but the hook block can slide sideways, so the pair can
    sway. The pull puts a_out times itself into the outer strip as a push and a_in times itself
    into the inner strip as a pull. A pushed strip loses sideways stiffness and a pulled one gains
    it; the pair gives way when the two add up to nothing. Stiffness factors are the standard
    ones for a beam-column: u^3 / (3 (tan u - u)) in compression, v^3 / (3 (v - tanh v)) in tension.
    """
    from math import pi, tanh
    pe = pi ** 2 * e * inertia / length ** 2
    lo, hi = 0.1, 4 * pe / a_out * 0.999               # the outer strip also buckles by itself at 4 Pe
    def total(p):
        uu = pi / 2 * sqrt(a_out * p / pe)
        vv = pi / 2 * sqrt(a_in * p / pe)
        return uu ** 3 / (3 * (tan(uu) - uu)) + vv ** 3 / (3 * (vv - tanh(vv)))
    if total(hi) > 0:
        return hi
    for _ in range(40):
        mid = (lo + hi) / 2
        if total(mid) > 0:
            lo = mid
        else:
            hi = mid
    return lo


def ramp(alpha_deg, mu):
    """Axial (or turning) force needed per unit of spring force to ride up a ramp that is alpha from the direction of travel."""
    t = tan(radians(alpha_deg))
    return (mu + t) / (1 - mu * t) if mu * t < 1 else float("inf")


def main():
    d = carrier_dims()
    k, strain_per_mm, inertia, length, w = arm_spring()
    print(f"hook as printed: tip at r {d['r_tip']:.2f}, block at r {d['r_head']:.2f}, catch {d['z_catch']:.2f} above the tube's edge; "
          f"each arm two strips {CAR_ARM_T} x {w:.0f} mm, {length:.1f} mm long, spring {k[0]:.2f} to {k[1]:.2f} N/mm at the hook")

    # ---- 1. seated, pulled and shoved, for the shield as drawn and as it may have printed
    print("\nseated / pulled, by shield:")
    narrow = 18.0 - degrees(0.6 / SH_RT)
    cases = [("as drawn", {}),
             ("tube 0.2 small", {"r": SH_RT - 0.2}), ("tube 0.2 large", {"r": SH_RT + 0.2}),
             ("sill sagged 0.3", {"sill": SNAP_Z + 0.3, "win_h": SNAP_WIN_H - 0.3}),
             ("sill sagged 0.55", {"sill": SNAP_Z + 0.55, "win_h": SNAP_WIN_H - 0.55}),
             ("window 0.2 low and 0.4 short", {"sill": SNAP_Z - 0.2, "win_h": SNAP_WIN_H - 0.4}),
             ("window 0.6 narrow", {"win_deg": narrow}),
             ("small tube, sagged 0.55, narrow", {"r": SH_RT - 0.2, "sill": SNAP_Z + 0.55, "win_h": SNAP_WIN_H - 0.55, "win_deg": narrow}),
             ("large tube, tall window", {"r": SH_RT + 0.2, "win_h": SNAP_WIN_H + 0.2})]
    for name, kw in cases:
        t = tube(**kw)
        r, sill, win_h = kw.get("r", SH_RT), kw.get("sill", SNAP_Z), kw.get("win_h", SNAP_WIN_H)
        flex, drop = rest(t, r, sill, win_h)
        if drop is None:
            row(False, f"{name:34s} the hook cannot enter the window")
            continue
        reach = d["r_tip"] - flex - r                           # how far the hook stands past the inside wall
        # pulled 0.4 mm further down: overlap / 0.4 is the area of hook standing on the sill
        area = overlap(latch(flex, drop + 0.4), t) / 0.4
        # the same pull with the hook pressed in a further 0.5 mm (a squeeze, a knock)
        held = overlap(latch(flex + 0.5, drop + 0.4), t) > 0.2
        # hard-up: there must be room for the hook to start into the window before the flange stops the carrier
        f_up = least_flex(t, drop=0.0)
        enters = f_up is not None and d["r_tip"] - f_up - r >= 0.6
        ok = 0.1 <= drop <= 0.95 and reach >= 1.0 and area >= 3.5 and held and enters
        row(ok, f"{name:34s} hook {reach:.2f} mm past the wall, {area:.1f} mm2 on the sill, arm pressing {k[0] * flex:.1f} to {k[1] * flex:.1f} N "
                f"(bent {flex:.2f}), hangs {drop:.2f} below hard-up, {d['r_tip'] - (f_up or 9) - r:.2f} past the wall at hard-up")

    t = tube()
    flex, drop = rest(t)
    print("\nshoved sideways as far as the plug lets it go (shield as drawn):")
    play = CAR_FIT
    for name, dx, dy in (("along the hooks", play, 0.0), ("across the hooks", 0.0, play), ("diagonal", play * 0.71, play * 0.71)):
        res = []
        for side in (1, -1):
            f, dr = rest(t, dx=dx, dy=dy, side=side)
            area = overlap(latch(f, (dr or 0) + 0.4, dx=dx, dy=dy, side=side), t) / 0.4
            res.append((d["r_tip"] - f - (SH_RT - side * dx), area))
        row(min(a for _, a in res) >= 3.5, f"{name:22s} sill area {res[0][1]:.1f} and {res[1][1]:.1f} mm2 (hooks {res[0][0]:.2f} and {res[1][0]:.2f} mm past the wall)")
    # a tube that printed 0.2 large gives the plug more room to move
    tl = tube(r=SH_RT + 0.2)
    fl, dl = rest(tl, SH_RT + 0.2)
    res = []
    for side in (1, -1):
        f, dr = rest(tl, SH_RT + 0.2, dx=play + 0.2, side=side)
        res.append(overlap(latch(f, (dr or 0) + 0.4, dx=play + 0.2, side=side), tl) / 0.4)
    row(min(res) >= 3.0, f"{'along, tube 0.2 large':22s} sill area {res[0]:.1f} and {res[1]:.1f} mm2")

    # ---- rocking: the two hooks lie on one line, so the whole carrier is turned about that line until it meets the tube
    print("\nrocked about the line through the hooks (whole carrier in a full-height tube):")
    tall = tube(h=62.0)
    f0, d0 = node.carrier_seat()
    whole = node.carrier(centre=(0.0, 0.0), flex=f0 + 0.6, drop=d0)      # hooks drawn well clear: only the plug and pads are being tried
    z_hook = ZB + carrier_dims()["z_catch"] - d0
    worst = 0.0
    for sign in (1, -1):
        lo, hi = 0.0, 4.0
        for _ in range(7):
            mid = (lo + hi) / 2
            turned = whole.rotate(V(0, 0, z_hook), V(1, 0, z_hook), sign * mid)
            if overlap(turned, tall) > 0.05:
                hi = mid
            else:
                lo = mid
        worst = max(worst, hi)
    handle = (CAR_FLANGE_T + CAR_WING[1] + carrier_dims()["z_catch"]) * tan(radians(worst))
    row(worst <= 1.2, f"it can lean {worst:.2f} degrees before the plug and the guide pads stop it: {handle:.2f} mm at the bottom of the handle")

    # ---- 2. pushing it in
    print("\npushed in:")
    alpha = degrees(atan(1 / d["slope"]))
    for name, kw in (("as drawn", {}), ("tube 0.2 small, sill sagged 0.55", {"r": SH_RT - 0.2, "sill": SNAP_Z + 0.55, "win_h": SNAP_WIN_H - 0.55})):
        t2 = tube(**kw)
        f_seat, drop_seat = rest(t2, kw.get("r", SH_RT), kw.get("sill", SNAP_Z), kw.get("win_h", SNAP_WIN_H))
        heights = (19.0, 17.5, 16.0, 15.0, 14.0, 12.0, 8.0, 4.0, 2.0, 1.2, 0.9, 0.7, 0.5, 0.3, 0.15, 0.0)
        prof = [(b, least_flex(t2, drop=b)) for b in heights]
        peak = max(f for _, f in prof if f is not None)
        blocked = [b for b, f in prof if f is None]
        # the click: the first height at which the hook has started out of the tube into the window
        out = [b for b, f in prof if f is not None and b <= 4.0 and f <= peak - 0.3]
        click_at = max(out) if out else None
        strain = peak * strain_per_mm
        f_lo, f_hi = k[0] * peak, k[1] * peak
        push = (2 * f_lo * ramp(alpha, MU[0]), 2 * f_hi * ramp(alpha, MU[1]))
        ok = not blocked and peak <= 2.4 and strain <= 0.011 and click_at is not None and click_at > 0.0
        row(ok, f"{name:32s} arms bend {peak:.2f} mm at most ({f_lo:.1f} to {f_hi:.1f} N each, strain {strain * 100:.2f} %), "
                f"push {push[0]:.0f} to {push[1]:.0f} N, hook starts out {click_at} mm before hard-up, rests {drop_seat:.2f} below it")
        print("          bend needed by height below hard-up: " + ", ".join(f"{b:g}:{'blocked' if f is None else f'{f:.2f}'}" for b, f in prof))
        row(push[1] <= 25.0 and push[0] >= 4.0, f"{'':32s} push force between 4 and 25 N")

    # ---- 3. turning it to take it out
    print("\nturned to release (shield as drawn):")
    free = d["r_tip"] - SH_RT                                   # bend at which the hook's tip is inside the tube
    angles = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12)
    prof = [(a, least_flex(t, drop=drop - 0.02, turn=a)) for a in angles]
    rel = [a for a, f in prof if f is not None and f >= free - 0.05]
    stuck = [a for a, f in prof if f is None]
    print("          bend needed by angle: " + ", ".join(f"{a}:{'blocked' if f is None else f'{f:.2f}'}" for a, f in prof))
    ok = bool(rel) and not stuck and 3 <= rel[0] <= 12 and abs(prof[0][1] - flex) < 0.08
    row(ok, f"hook is out of its window after turning {rel[0] if rel else '?'} degrees, and is not moved at all by the first {max([a for a, f in prof if f is not None and f <= flex + 0.05], default=0)}")
    if rel:
        clear = all(overlap(latch(free + 0.05, drop=dz, turn=rel[0]), t) <= TOL for dz in (drop, 1.0, 3.0, 8.0, 14.0, 20.0))
        row(clear, "turned that far, it slides straight out")
        tq = [2 * kk * free * ramp(45.0, m) * SH_RT / 1000 for kk, m in zip(k, MU)]
        tq0 = [2 * kk * flex * ramp(45.0, m) * SH_RT / 1000 for kk, m in zip(k, MU)]
        row(tq[0] >= 0.10 and tq[1] <= 0.80, f"torque to turn it out {tq[0]:.2f} to {tq[1]:.2f} N m at the end, {tq0[0]:.2f} to {tq0[1]:.2f} to start "
                                             f"({tq[0] / (CAR_WING[0] / 1000):.0f} to {tq[1] / (CAR_WING[0] / 1000):.0f} N on each tip of the handle)")
    fo = least_flex(t, drop=drop - 0.02, turn=-(rel[0] if rel else 8))
    row(fo is not None and fo >= free - 0.05, "turning the other way does the same")
    # pulled while only half turned: the hook must still be standing on its sill
    half = [a for a, f in prof if f is not None and flex + 0.1 < f < free - 0.4]
    if half:
        a = half[len(half) // 2]
        f = dict(prof)[a]
        row(overlap(latch(f, drop + 0.4, turn=a), t) / 0.4 >= 1.0, f"turned only {a} degrees and pulled: still held")

    # ---- 4. strength when pulled
    print("\npulled hard (sums):")
    pull = 60.0                                                 # N on the carrier: a hard tug; the part weighs about 0.2 N
    per = pull / 2
    area_seat = overlap(latch(flex, drop + 0.4), t) / 0.4
    bearing = per / area_seat
    row(bearing <= S_ASA / 3, f"{pull:.0f} N pull puts {bearing:.1f} MPa on each sill face ({area_seat:.1f} mm2); limit {S_ASA / 3:.0f}")
    # the load sits outboard of the strips; the pair carries that as a pull in one strip and a push in the other
    x_mid = CAR_ARM_X - CAR_ARM_T - CAR_ARM_GAP / 2
    off = SH_RT + SH_TT / 2 - x_mid
    spacing = CAR_ARM_GAP + CAR_ARM_T
    axial = per * (off + spacing / 2) / spacing     # the outer strip, in compression
    sig = axial / (w * CAR_ARM_T)
    row(sig <= S_ASA / 3, f"load sits {off:.1f} mm outboard of the strips: {axial:.0f} N along the harder-worked strip, {sig:.1f} MPa; limit {S_ASA / 3:.0f}")
    a_out = (off + spacing / 2) / spacing              # share of the pull pushing down the outer strip
    a_in = a_out - 1.0                                 # and pulling on the inner one
    give = [2 * sway_pull(e, inertia, length, a_out, a_in) for e in E_ASA]
    row(give[0] >= 1.5 * 45.0, f"the pair of strips gives way sideways at a straight pull of {give[0]:.0f} to {give[1]:.0f} N on the carrier "
                               f"(a hard pull on the handle is about 45 N; the carrier weighs 0.2 N)")
    # the strips themselves must stay clear of the tube and of the rail when pushed fully in
    x_out = SHT_PCB[1] / 2 + 0.25 + CAR_RAIL_WALL
    free_in = (CAR_ARM_X - 2 * CAR_ARM_T - CAR_ARM_GAP) - x_out
    row(free_in >= d['r_tip'] - (SH_RT - 0.2) + 0.5, f"room for the arm to move in: {free_in:.2f} mm; it needs {d['r_tip'] - (SH_RT - 0.2):.2f}")
    corner = sqrt(CAR_ARM_X ** 2 + max(CAR_BED, CAR_ARM_TOP) ** 2)
    row(corner <= SH_RT - 0.2 - 0.2, f"outer strip's corner is at r {corner:.2f}; a tube printed 0.2 small is {SH_RT - 0.2:.1f}")
    m_crown = per * (SH_RT + SH_TT / 2 - x_out)
    z_crown = w * CAR_CROWN_H ** 2 / 6
    row(m_crown / z_crown <= S_ASA / 3, f"crossbar end bending {m_crown / z_crown:.1f} MPa; limit {S_ASA / 3:.0f}")

    print("\n" + ("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
