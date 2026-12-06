"""Build the soil node, check it, and export print-ready files.

    ../.venv/bin/python soilnode_build.py

Writes to cad/out/: soil_*.stl and soil_*.step turned to their print orientation and
sitting on Z = 0, asm_soil_*.stl in the installed position (used for the pictures),
and soil_report.json with sizes, masses and every clearance check.
"""
import json
import time
from pathlib import Path

import cadquery as cq

import soilnode as so
from params import *  # noqa: F401,F403
from soilnode_params import *  # noqa: F401,F403

OUT = Path(__file__).parent / "out"
ASA = 1.07            # g/cm3
V = cq.Vector
SCREWS = {"M3x10": 10.0, "M3x12": 12.0}     # lid screws that fit: nothing hangs under this lid, so the screw passes the lid only


def to_print(shape):
    """Every part of this node prints as it is modelled: flange, plate or head on the bed."""
    verts, _ = shape.tessellate(0.1)
    xs, ys, zs = [v.x for v in verts], [v.y for v in verts], [v.z for v in verts]
    return shape.translate(V(-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, -min(zs)))


def vol(a, b):
    try:
        return round(a.intersect(b).Volume(), 2)
    except Exception as e:  # noqa: BLE001
        return f"error {e}"


def main():
    OUT.mkdir(exist_ok=True)
    report, built = {}, {}
    for name, fn in so.PARTS.items():
        t0 = time.time()
        shape = fn()
        built[name] = shape
        shape.exportStl(str(OUT / f"asm_{name}.stl"), 0.05, 0.15)
        pr = to_print(shape)
        pr.exportStl(str(OUT / f"{name}.stl"), 0.03, 0.12)
        pr.exportStep(str(OUT / f"{name}.step"))
        verts, _ = pr.tessellate(0.1)
        dims = [round(max(c) - min(c), 1) for c in ([v.x for v in verts], [v.y for v in verts], [v.z for v in verts])]
        v = shape.Volume() / 1000.0
        report[name] = {"solids": len(shape.Solids()), "valid": bool(shape.isValid()), "volume_cm3": round(v, 1),
                        "solid_mass_g": round(v * ASA, 1), "print_bbox_mm": dims, "seconds": round(time.time() - t0, 1)}
        print(name, report[name], flush=True)
    for name, fn in so.REFS.items():
        built[name] = fn()
        built[name].exportStl(str(OUT / f"asm_{name}.stl"), 0.05, 0.15)

    body, lid = built["soil_body"], built["soil_lid"]
    board, header, batt, conn, glands, cables, stake = (built["soil_ref_" + k] for k in (
        "board", "header", "battery", "connectors", "glands", "cables", "post"))

    # 1. nothing overlaps in the assembly (all must be 0)
    pairs = {"body+lid": (body, lid), "lid+board": (lid, board), "lid+header": (lid, header), "lid+battery": (lid, batt),
             "lid+connectors": (lid, conn), "lid+glands": (lid, glands), "lid+cables": (lid, cables),
             "board+battery": (board, batt), "board+connectors": (board, conn), "header+connectors": (header, conn),
             "connectors+glands": (conn, glands), "connectors+cables": (conn, cables),
             "body+board": (body, board), "body+header": (body, header), "body+battery": (body, batt),
             "body+connectors": (body, conn), "body+glands": (body, glands),
             "stake+body": (stake, body), "stake+lid": (stake, lid), "stake+glands": (stake, glands), "stake+cables": (stake, cables)}
    overlap = {k: vol(*p) for k, p in pairs.items()}
    print("overlap mm3 (all must be 0):", overlap, flush=True)

    # 2. the loaded lid passes up through the flange opening (must be 0 at every step)
    above = so.box(-200, 200, -200, 200, TNG_H + 0.2, 400)
    loaded = so.fuse(lid.intersect(above), board, header, batt, conn, glands.intersect(above))
    passes = {f"lowered_{drop}mm": vol(body, loaded.translate(V(0, 0, -drop))) for drop in (10, 25, 45, 70)}
    print("lid insertion clash mm3 (all must be 0):", passes, flush=True)

    # 3. clearances that matter
    verts, _ = loaded.tessellate(0.1)
    r_loaded = max((v.x ** 2 + v.y ** 2) ** 0.5 for v in verts)
    z_loaded = max(v.z for v in verts)
    sverts, _ = stake.tessellate(0.1)
    stake_near_y = min(v.y for v in sverts)
    nut_gap = min(abs(fx - gx) for fx in so.FIN_X for gx in so.GLAND_X) - 0.8 - SO_GLAND_NUT_R
    checks = {
        "loaded_lid_radius_mm": round(r_loaded, 2),
        "flange_opening_radius_mm": so.R_OPEN,
        "loaded_lid_to_opening_mm": round(so.R_OPEN - r_loaded, 2),                 # must be positive
        "tallest_thing_on_lid_mm": round(z_loaded, 1),
        "screw_hole_depth_mm": SCREW_HOLE,
        **{f"screw_hole_spare_{k}_mm": round(SCREW_HOLE - (v - LID_T), 2) for k, v in SCREWS.items()},  # must be positive
        "gland_nut_to_deck_rail_mm": round(so.GLAND_Y - SO_GLAND_NUT_R - (so.DECK_YN + 1.4), 2),
        "gland_nut_to_fin_mm": round(nut_gap, 2),                                   # must be positive
        "gland_centres_apart_mm": round(so.GLAND_X[1] - so.GLAND_X[0], 2),
        "cable_exit_to_stake_mm": round(stake_near_y - so.GLAND_Y, 1),
        "connector_floor_above_lid_mm": so.RACK_ZF,
        "far_pad_to_header_mm": round((MCU_L / 2 - 43.2) - (so.DECK_XE - SO_PAD_FAR), 2),  # must be positive
        "roof_top_above_lid_joint_mm": round(so.Z_TOP, 1),
    }
    print("checks:", checks, flush=True)
    report["_overlap_mm3"] = overlap
    report["_lid_insertion_mm3"] = passes
    report["_checks"] = checks
    (OUT / "soil_report.json").write_text(json.dumps(report, indent=1))
    bad = [k for k, v in {**overlap, **passes}.items() if v != 0] + \
          [k for k in ("loaded_lid_to_opening_mm", "screw_hole_spare_M3x10_mm", "screw_hole_spare_M3x12_mm",
                       "gland_nut_to_deck_rail_mm", "gland_nut_to_fin_mm", "far_pad_to_header_mm") if checks[k] <= 0] + \
          [k for k, v in report.items() if not k.startswith("_") and (v["solids"] != 1 or not v["valid"])]
    print("FAILED: " + ", ".join(bad) if bad else "all checks pass", flush=True)


if __name__ == "__main__":
    main()
