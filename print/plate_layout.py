"""Draw what each plate of microclimate_nodes.3mf actually prints on its first layer, with the
P2S clumping-detection strip, as plate_layout.png. Needs matplotlib:

    ../.venv/bin/python plate_layout.py
"""
import re
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

import make_plates as mp

ROOT = Path(__file__).resolve().parent


def first_layer(gcode):
    """Extruding moves of the first layer as ((x0, y0, x1, y1), is_brim)."""
    x = y = None
    layer, feature, started, out = 0, "", False, []
    for ln in gcode.splitlines():
        if ln.startswith("; Z_HEIGHT"):
            started = True
        elif ln.startswith("; CHANGE_LAYER"):
            layer += 1
            if layer > 1:
                break
        elif ln.startswith("; FEATURE:"):
            feature = ln[10:].strip()
        elif started and ln.startswith("G1 "):
            mx, my, me = (re.search(rf"{c}(-?[\d.]+)", ln) for c in "XYE")
            nx = float(mx.group(1)) if mx else x
            ny = float(my.group(1)) if my else y
            if me and float(me.group(1)) > 0 and None not in (x, y, nx, ny):
                out.append(((x, y, nx, ny), feature == "Brim"))
            x, y = nx, ny
    return out


with zipfile.ZipFile(ROOT / f"{mp.PROJECT}.3mf") as z:
    fig, axes = plt.subplots(1, len(mp.PLATES), figsize=(4.4 * len(mp.PLATES), 4.8))
    for i, (ax, (name, _)) in enumerate(zip(axes, mp.PLATES), 1):
        gcode = z.read(f"Metadata/plate_{i}.gcode").decode(errors="ignore")
        for (x0, y0, x1, y1), brim in first_layer(gcode):
            ax.plot([x0, x1], [y0, y1], color="#8ec5d6" if brim else "#3a9d5d", linewidth=0.6)
        p = mp.PROBE
        ax.add_patch(Rectangle((p[0], p[1]), p[2] - p[0], p[3] - p[1], facecolor="none", edgecolor="#c0392b", hatch="////"))
        ax.set_xlim(0, mp.BED)
        ax.set_ylim(0, mp.BED)
        ax.set_aspect("equal")
        ax.set_title(f"Plate {i}: {name}\n{mp.probe_gap(gcode)} mm clear of the strip", fontsize=10)
    fig.suptitle(f"{mp.PROJECT}.3mf, first layer (green), brim (blue), clumping-detection strip (red)", fontsize=11)
    fig.tight_layout()
    fig.savefig(ROOT / "plate_layout.png", dpi=110)
