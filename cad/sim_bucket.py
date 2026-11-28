"""Static tipping model for the bucket: how much water does it take to tip?

The bucket rests east end down at TIP_DEG. Water from the nozzle lands in the
raised west compartment and pools in the wedge between the floor and the
divider. It tips when the water's moment about the pivot beats the moment of
the bucket's own weight. Mass and centre of gravity come from the CAD solid.

    ../.venv/bin/python sim_bucket.py
"""
from math import cos, pi, radians, sin

import cadquery as cq
import numpy as np

import node
from params import *  # noqa: F401,F403

ASA, NDFEB = 1.07e-3, 7.5e-3          # g/mm3


def bucket_mass():
    b = node.bucket()
    m_asa = b.Volume() * ASA
    c = cq.Shape.centerOfMass(b)
    m_mag = pi * (MAG_D / 2) ** 2 * MAG_T * NDFEB
    m = m_asa + 2 * m_mag
    return m, m_asa * c.x / m, (m_asa * c.z + 2 * m_mag * MAG_Z) / m, m_mag


def tip_volume(theta_deg=TIP_DEG, verbose=True):
    m, xcg, zcg, m_mag = bucket_mass()
    t = radians(theta_deg)
    d = 0.04
    xs = np.arange(-BK_L + d / 2, -BK_T / 2, d)
    zs = np.arange(BK_FLOOR + d / 2, BK_FLOOR + BK_DIV_H + 2 * BK_HEAD_HW + BK_HEAD_H, d)
    X, Z = np.meshgrid(xs, zs)
    # solid inside the compartment: the hub hump round the pivot pin
    hump = np.where(X > -1.4, 2.6, np.where(X > -3.2, 0.4 + (X + 3.2) * (2.2 / 1.8), BK_FLOOR))
    wall_top = BK_FLOOR + BK_WALL_H + (BK_PEAK_H - BK_WALL_H) * (1 - np.abs(X) / BK_L)
    head = (X > -BK_HEAD_HW) & (Z > BK_FLOOR + BK_DIV_H + (np.abs(X) - BK_T / 2))
    free = (Z > hump) & (Z < wall_top) & ~head
    width = np.where((X < -MAG_X + 4) & (X > -MAG_X - 4) & (Z < BK_FLOOR + BK_WALL_H), BK_W - 2 * BK_T - 1.6, BK_W - 2 * BK_T)
    H = -X * sin(t) + Z * cos(t)        # world height of each cell
    XW = X * cos(t) + Z * sin(t)        # world x of each cell
    h_spill = BK_L * sin(t) + BK_FLOOR * cos(t)      # floor lip at the open end
    hold = m * (xcg * cos(t) + zcg * sin(t))         # g.mm, holds the east end down
    cell = d * d * width / 1000.0                    # mL (= g of water) per cell
    order = np.argsort(H[free])
    hsort = H[free][order]
    vol = np.cumsum(cell[free][order])
    mom = np.cumsum((cell[free] * XW[free])[order])  # g.mm, negative = west of pivot
    net = hold + mom
    idx = np.argmax(net < 0) if np.any(net < 0) else None
    cap_idx = np.searchsorted(hsort, h_spill)
    cap = vol[min(cap_idx, len(vol) - 1)]
    res = {"mass_g": round(m, 2), "zcg_mm": round(zcg, 2), "hold_gmm": round(hold, 1),
           "capacity_mL": round(float(cap), 2)}
    if idx is None or idx >= cap_idx:
        res["tip_mL"] = None
    else:
        res["tip_mL"] = round(float(vol[idx]), 2)
        res["water_depth_mm"] = round(float(hsort[idx] - hsort[0]), 1)
    if verbose:
        print(theta_deg, "deg:", res)
    return res


if __name__ == "__main__":
    r = tip_volume()
    if r["tip_mL"]:
        print(f"rain per tip with a {pi * RA * RA / 100:.1f} cm2 funnel: {r['tip_mL'] * 1000 / (pi * RA * RA):.3f} mm")
    for th in (20, 25, 30):
        tip_volume(th)
    # where the nozzle stream (5 mm wide, centred on the pivot) passes the ridge at rest
    t = radians(TIP_DEG)
    zlo = BK_FLOOR + BK_DIV_H + BK_HEAD_HW - BK_T / 2
    print("ridge west face at rest, world x: %.2f to %.2f (stream edge at %.1f)" % (
        -BK_HEAD_HW * cos(t) + zlo * sin(t), -BK_HEAD_HW * cos(t) + (zlo + BK_HEAD_H) * sin(t), NOZ_RI))
    print("ridge apex above pivot: %.1f, nozzle tip above pivot: %.1f" % (zlo + BK_HEAD_H + BK_HEAD_HW, Z_NOZ - Z_P))
