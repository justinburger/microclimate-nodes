"""Build the temperature and humidity node, check it, and export print-ready files.

    ../.venv/bin/python thnode_build.py

Writes to cad/out/: th_*.stl and th_*.step turned to their print orientation and
sitting on Z = 0, asm_th_*.stl in the installed position (used for the pictures),
and th_report.json with sizes, masses and every clearance check.
"""
import json
import time
from pathlib import Path

import cadquery as cq

import thnode as th
from params import *  # noqa: F401,F403
from thnode_params import *  # noqa: F401,F403

OUT = Path(__file__).parent / "out"
ASA = 1.07            # g/cm3
V = cq.Vector

PRINT_TURN = {
    "th_body_post": None,            # as installed, flange on the bed
    "th_body_hang": None,
    "th_body_wood": None,
    "th_lid": None,                  # plate on the bed, deck and post up
    "th_shield": ((1, 0, 0), 180),   # top ring and leg pads on the bed, like the node's shield
}
SCREW = 12.0                         # the node's lid screw, M3 x 12
STACK = 2.5 + LID_T                  # what it passes through before the body: the shield's leg pad and the lid


def to_print(name, shape):
    turn = PRINT_TURN.get(name)
    if turn:
        shape = shape.rotate(V(0, 0, 0), V(*turn[0]), turn[1])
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
    for name, fn in th.PARTS.items():
        t0 = time.time()
        shape = fn()
        built[name] = shape
        shape.exportStl(str(OUT / f"asm_{name}.stl"), 0.05, 0.15)
        pr = to_print(name, shape)
        pr.exportStl(str(OUT / f"{name}.stl"), 0.03, 0.12)
        pr.exportStep(str(OUT / f"{name}.step"))
        verts, _ = pr.tessellate(0.1)
        dims = [round(max(c) - min(c), 1) for c in ([v.x for v in verts], [v.y for v in verts], [v.z for v in verts])]
        v = shape.Volume() / 1000.0
        report[name] = {"solids": len(shape.Solids()), "valid": bool(shape.isValid()), "volume_cm3": round(v, 1),
                        "solid_mass_g": round(v * ASA, 1), "print_bbox_mm": dims, "seconds": round(time.time() - t0, 1)}
        print(name, report[name], flush=True)
    for name, fn in th.REFS.items():
        built[name] = fn()
        built[name].exportStl(str(OUT / f"asm_{name}.stl"), 0.05, 0.15)

    post, hang, lid, shield = (built[k] for k in ("th_body_post", "th_body_hang", "th_lid", "th_shield"))
    carrier, board, batt, stake = (built[k] for k in ("th_ref_carrier", "th_ref_board", "th_ref_battery", "th_ref_post"))
    wood, wpost, rpost, screws, drivers = (built[k] for k in ("th_body_wood", "th_ref_wood_post", "th_ref_round_post",
                                                                 "th_ref_wood_screws", "th_ref_drivers"))

    # 1. nothing overlaps in the assembly (all must be 0)
    pairs = {"body_post+lid": (post, lid), "body_hang+lid": (hang, lid), "lid+shield": (lid, shield),
             "body_post+shield": (post, shield), "body_hang+shield": (hang, shield), "shield+carrier": (shield, carrier),
             "lid+carrier": (lid, carrier), "lid+board": (lid, board), "lid+battery": (lid, batt),
             "board+battery": (board, batt), "body_post+board": (post, board), "body_post+battery": (post, batt),
             "body_hang+board": (hang, board), "body_hang+battery": (hang, batt),
             "stake+shield": (stake, shield), "stake+lid": (stake, lid), "stake+body_post": (stake, post),
             # the wood post body: against a 4 x 4 and against a 100 mm round post, with its screws and a driver on each
             "body_wood+lid": (wood, lid), "body_wood+shield": (wood, shield), "body_wood+board": (wood, board),
             "body_wood+battery": (wood, batt), "wood_post+body_wood": (wpost, wood), "wood_post+shield": (wpost, shield),
             "wood_post+lid": (wpost, lid), "wood_post+carrier": (wpost, carrier), "round_post+body_wood": (rpost, wood),
             "round_post+shield": (rpost, shield), "round_post+lid": (rpost, lid), "wood_screws+body_wood": (screws, wood),
             "drivers+body_wood": (drivers, wood), "drivers+lid": (drivers, lid)}
    overlap = {k: vol(*p) for k, p in pairs.items()}
    print("overlap mm3 (all must be 0):", overlap, flush=True)

    # 2. the loaded lid passes up through the flange opening of either body (must be 0 at every step)
    loaded = th.fuse(lid.intersect(th.box(-200, 200, -200, 200, TNG_H + 0.2, 400)), board, batt)
    passes = {}
    for nm, body in (("post", post), ("hang", hang), ("wood", wood)):
        for drop in (10, 25, 45, 70):
            passes[f"{nm}_lowered_{drop}mm"] = vol(body, loaded.translate(V(0, 0, -drop)))
    print("lid insertion clash mm3 (all must be 0):", passes, flush=True)

    # 3. clearances that matter
    verts, _ = loaded.tessellate(0.1)
    r_loaded = max((v.x ** 2 + v.y ** 2) ** 0.5 for v in verts)
    sverts, _ = stake.tessellate(0.1)
    stake_near = min((v.x ** 2 + v.y ** 2) ** 0.5 for v in sverts)
    checks = {
        "loaded_lid_radius_mm": round(r_loaded, 2),
        "flange_opening_radius_mm": th.R_OPEN,
        "loaded_lid_to_opening_mm": round(th.R_OPEN - r_loaded, 2),                 # must be positive
        "screw_tip_depth_in_body_mm": round(SCREW - STACK, 2),
        "screw_hole_depth_mm": SCREW_HOLE,
        "screw_hole_spare_mm": round(SCREW_HOLE - (SCREW - STACK), 2),              # must be positive
        "screw_hole_spare_lid_only_mm": round(SCREW_HOLE - (SCREW - LID_T), 2),     # fit test: lid without the shield
        "pod_overhangs_shield_mm": round(TH_R - SH_RO, 2),
        "stake_to_shield_mm": round(stake_near - SH_RO, 2),
        "roof_top_above_lid_joint_mm": round(th.Z_TOP, 1),
        "wood_post_to_pod_wall_mm": round(th.WP_BACK - TH_R, 1),
        "wood_post_to_shield_mm": round(th.WP_BACK - SH_RO, 1),
        # nearest the 45 degree roof comes to the axis of a lower screw, less the chuck's radius
        "chuck_above_roof_at_lower_screws_mm": round((min(TH_WP_SCREW_Z) - (TH_WALL_H + TH_R - TH_WP_SCREW_X)) / 2 ** 0.5 - TH_WP_CHUCK_R, 1),
        "wood_screw_in_the_post_mm": round(TH_WP_SCREW_L - TH_WP_T - TH_WP_RAIL, 1),
        "smallest_round_post_diameter_mm": round(2 * ((TH_WP_SCREW_X - TH_WP_RAIL_W / 2) ** 2 + TH_WP_RAIL ** 2) / (2 * TH_WP_RAIL), 0),
        "antenna_post_top_to_roof_inside_mm": round(TH_WALL_H + TH_R - th.K45 - ((TH_ANT_W / 2) ** 2 + (TH_ANT_Y + TH_ANT_W) ** 2) ** 0.5 - TH_ANT_H, 2),
    }
    print("checks:", checks, flush=True)
    report["_overlap_mm3"] = overlap
    report["_lid_insertion_mm3"] = passes
    report["_checks"] = checks
    (OUT / "th_report.json").write_text(json.dumps(report, indent=1))
    bad = [k for k, v in {**overlap, **passes}.items() if v != 0] + \
          [k for k in ("loaded_lid_to_opening_mm", "screw_hole_spare_mm", "screw_hole_spare_lid_only_mm", "stake_to_shield_mm",
                       "antenna_post_top_to_roof_inside_mm", "chuck_above_roof_at_lower_screws_mm") if checks[k] <= 0]
    print("FAILED: " + ", ".join(bad) if bad else "all checks pass", flush=True)


if __name__ == "__main__":
    main()
