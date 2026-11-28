"""Printability check: find downward-facing surfaces in each part's print orientation.

Anything facing down more steeply than 45 degrees and not sitting on the bed has
to be a bridge (supported at both ends) or it needs support. This lists those
surfaces grouped by height so each one can be accounted for.

    ../.venv/bin/python check_print.py
"""
import sys
from pathlib import Path

import numpy as np

OUT = Path(__file__).parent / "out"


def load(path):
    raw = path.read_bytes()
    n = int.from_bytes(raw[80:84], "little")
    dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    return np.frombuffer(raw, dtype=dt, count=n, offset=84)["v"].astype(float)


def check(name):
    v = load(OUT / f"{name}.stl")
    e1, e2 = v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]
    cr = np.cross(e1, e2)
    area = np.linalg.norm(cr, axis=1) / 2
    ok = area > 1e-9
    nz = np.zeros(len(v))
    nz[ok] = cr[ok, 2] / (2 * area[ok])
    zc = v[:, :, 2].mean(axis=1)
    down = (nz < -0.72) & (zc > 0.3)          # steeper than about 44 degrees from vertical
    flat = down & (nz < -0.999)
    slope = down & ~flat
    print(f"{name}: surface {area.sum() / 100:.0f} cm2, on bed {area[(nz < -0.99) & (zc <= 0.3)].sum() / 100:.1f} cm2, "
          f"flat overhang/bridge {area[flat].sum() / 100:.2f} cm2, sloped beyond 45 deg {area[slope].sum() / 100:.2f} cm2")
    # group flat down-facing faces by height
    rows = []
    for z in np.unique(np.round(zc[flat], 1)):
        sel = flat & (np.abs(zc - z) < 0.06)
        pts = v[sel].reshape(-1, 3)
        rows.append((area[sel].sum(), z, pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max()))
    for a, z, x0, x1, y0, y1 in sorted(rows, reverse=True)[:9]:
        print(f"    z={z:6.1f}  area {a:7.1f} mm2  x[{x0:6.1f},{x1:6.1f}] y[{y0:6.1f},{y1:6.1f}]")
    if area[slope].sum() > 1:
        pts = v[slope].reshape(-1, 3)
        print(f"    sloped: z[{pts[:, 2].min():.1f},{pts[:, 2].max():.1f}] x[{pts[:, 0].min():.1f},{pts[:, 0].max():.1f}] "
              f"y[{pts[:, 1].min():.1f},{pts[:, 1].max():.1f}] steepest nz {nz[slope].min():.3f}")


if __name__ == "__main__":
    for nm in sys.argv[1:] or ["body", "funnel", "bucket", "lid", "shield", "carrier", "screen"]:
        check(nm)
