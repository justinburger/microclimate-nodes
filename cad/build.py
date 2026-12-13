"""Build every part, check it, and export print-ready files.

    ../.venv/bin/python build.py            # everything
    ../.venv/bin/python build.py body lid   # only some parts

Writes to cad/out/: one STL and one STEP per part, already turned to its print
orientation and sitting on Z = 0, plus assembly STLs (installed position) used
for the preview pictures, and report.json with sizes and masses.
"""
import json
import sys
import time
from pathlib import Path

import cadquery as cq

import node
from params import *  # noqa: F401,F403

OUT = Path(__file__).parent / "out"
ASA = 1.07            # g/cm3
V = cq.Vector

# how each part is turned for printing: (axis, degrees) applied to the installed model
PRINT_TURN = {
    "body": None,                    # as installed, flange on the bed
    "funnel": ((1, 0, 0), 180),      # rim down
    "bucket": None,                  # floor on the bed (built level for printing)
    "lid": None,                     # plate on the bed, mast up
    "shield": ((1, 0, 0), 180),      # top ring and leg pads on the bed
    "carrier": ((1, 0, 0), 90),      # lying on its flat side, so the spring arms bend along their layers
    "screen": None,
    "test_snap": ((1, 0, 0), 180),   # same way up as the shield it is cut from
}


def to_print(name, shape):
    turn = PRINT_TURN.get(name)          # fit-test pieces print as cut, like the part they come from
    if turn:
        shape = shape.rotate(V(0, 0, 0), V(*turn[0]), turn[1])
    verts, _ = shape.tessellate(0.1)
    xs, ys, zs = [v.x for v in verts], [v.y for v in verts], [v.z for v in verts]
    return shape.translate(V(-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, -min(zs)))


def main():
    OUT.mkdir(exist_ok=True)
    names = sys.argv[1:] or list(node.PARTS)
    for stale in ("body_plain",):
        for f in OUT.glob(f"*{stale}*"):
            f.unlink()
    report = {}
    built = {}
    for name in names:
        t0 = time.time()
        shape = node.PARTS[name]()
        built[name] = shape
        # the carrier is printed with its arms sprung out; in the assembly it is shown as it sits in the shield
        asm = node.carrier_seated() if name == "carrier" else shape
        built[name] = asm
        asm.exportStl(str(OUT / f"asm_{name}.stl"), 0.05, 0.15)
        pr = to_print(name, node.bucket() if name == "bucket" else shape)
        pr.exportStl(str(OUT / f"{name}.stl"), 0.03, 0.12)
        pr.exportStep(str(OUT / f"{name}.step"))
        verts, _ = pr.tessellate(0.1)
        xs, ys, zs = [v.x for v in verts], [v.y for v in verts], [v.z for v in verts]
        dims = [round(max(c) - min(c), 1) for c in (xs, ys, zs)]
        vol = shape.Volume() / 1000.0
        report[name] = {
            "solids": len(shape.Solids()),
            "valid": bool(shape.isValid()),
            "volume_cm3": round(vol, 1),
            "solid_mass_g": round(vol * ASA, 1),
            "print_bbox_mm": dims,
            "seconds": round(time.time() - t0, 1),
        }
        print(name, report[name], flush=True)

    # the temperature board in the carrier: a stand-in for the pictures and for the overlap check
    if "carrier" in built:
        built["ref_sht"] = node.ref_sht()
        built["ref_sht"].exportStl(str(OUT / "asm_ref_sht.stl"), 0.05, 0.15)

    # parts must not overlap in the assembly
    pairs = [("body", "funnel"), ("body", "bucket"), ("body", "lid"), ("funnel", "bucket"),
             ("lid", "shield"), ("shield", "carrier"), ("funnel", "screen"), ("body", "shield"),
             ("carrier", "ref_sht"), ("shield", "ref_sht")]
    clashes = {}
    for a, b in pairs:
        if a in built and b in built:
            try:
                v = built[a].intersect(built[b]).Volume()
            except Exception as e:  # noqa: BLE001
                v = f"error {e}"
            clashes[f"{a}+{b}"] = round(v, 2) if isinstance(v, float) else v
    if clashes:
        print("overlap volume mm3:", clashes, flush=True)
        report["_overlap_mm3"] = clashes
    old = {}
    rp = OUT / "report.json"
    if rp.exists():
        old = json.loads(rp.read_text())
    old.update(report)
    rp.write_text(json.dumps(old, indent=1))


if __name__ == "__main__":
    main()
