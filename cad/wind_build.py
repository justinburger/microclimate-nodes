"""Build the wind speed node, check it, and export print-ready files.

    ../.venv/bin/python wind_build.py

Writes to cad/out/: wind_*.stl and wind_*.step turned to their print orientation and
sitting on Z = 0, asm_wind_*.stl in the installed position (used for the pictures),
and wind_report.json with sizes, masses and every check.
"""
import json
import time
from math import acos, degrees, pi
from pathlib import Path

import cadquery as cq

import thnode as th
import wind as w
from params import *  # noqa: F401,F403
from thnode_params import *  # noqa: F401,F403
from wind_params import *  # noqa: F401,F403

OUT = Path(__file__).parent / "out"
V = cq.Vector
PRINT_TURN = {"wind_cap": ((1, 0, 0), 180)}      # the cap prints on its top; everything else prints as it is used


def to_print(name, shape):
    turn = PRINT_TURN.get(name)
    if turn:
        shape = shape.rotate(V(0, 0, 0), V(*turn[0]), turn[1])
    verts, _ = shape.tessellate(0.1)
    xs, ys, zs = [v.x for v in verts], [v.y for v in verts], [v.z for v in verts]
    if name == "wind_rotor":                     # keep the rotor's axis at the origin of its file
        return shape.translate(V(0, 0, -min(zs)))
    return shape.translate(V(-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, -min(zs)))


def turned(name, shape):
    """For the pictures only: the rotor turned so its magnet is beside the reed switch."""
    if name in ("wind_rotor", "wind_ref_magnet"):
        return shape.rotate(V(0, 0, 0), V(0, 0, 1), 90.0 - W_MAG_ANGLE)
    return shape


def vol(a, b):
    try:
        return round(a.intersect(b).Volume(), 2)
    except Exception as e:  # noqa: BLE001
        return f"error {e}"


def field_mt(d):
    """Field of the magnet beside it at distance d mm, treating it as a point: good enough beyond about 8 mm."""
    return W_MAG_BR_V / (4 * pi * d ** 3) * 1000.0


def main():
    OUT.mkdir(exist_ok=True)
    report, built = {}, {}
    weight_h = w.balance_height()
    for name, fn in w.PARTS.items():
        t0 = time.time()
        shape = fn(weight_h) if name == "wind_rotor" else fn()
        built[name] = shape
        turned(name, shape).exportStl(str(OUT / f"asm_{name}.stl"), 0.05, 0.15)
        pr = to_print(name, shape)
        pr.exportStl(str(OUT / f"{name}.stl"), 0.03, 0.12)
        pr.exportStep(str(OUT / f"{name}.step"))
        verts, _ = pr.tessellate(0.1)
        dims = [round(max(c) - min(c), 1) for c in ([v.x for v in verts], [v.y for v in verts], [v.z for v in verts])]
        v = shape.Volume() / 1000.0
        report[name] = {"solids": len(shape.Solids()), "valid": bool(shape.isValid()), "volume_cm3": round(v, 2),
                        "solid_mass_g": round(v * 1.07, 1), "print_bbox_mm": dims, "seconds": round(time.time() - t0, 1)}
        print(name, report[name], flush=True)
    for name, fn in w.REFS.items():
        built[name] = fn()
        turned(name, built[name]).exportStl(str(OUT / f"asm_{name}.stl"), 0.05, 0.15)

    body, lid, rotor, cap, spacer = (built[k] for k in ("wind_body", "wind_lid", "wind_rotor", "wind_cap", "wind_spacer"))
    board, batt, brgs, axle, magnet, reed, stake = (built["wind_ref_" + k] for k in
                                                    ("board", "battery", "bearings", "axle", "magnet", "reed", "post"))

    # 1. nothing overlaps in the assembly (all must be 0)
    pairs = {"body+lid": (body, lid), "body+rotor": (body, rotor), "body+reed": (body, reed), "body+board": (body, board),
             "body+battery": (body, batt), "body+bearings": (body, brgs), "lid+board": (lid, board), "lid+battery": (lid, batt),
             "board+battery": (board, batt), "lid+reed": (lid, reed), "rotor+bearings": (rotor, brgs), "rotor+axle": (rotor, axle),
             "rotor+spacer": (rotor, spacer), "rotor+cap": (rotor, cap), "rotor+magnet": (rotor, magnet), "cap+axle": (cap, axle),
             "spacer+axle": (spacer, axle), "spacer+bearings": (spacer, brgs), "stake+body": (stake, body), "stake+lid": (stake, lid)}
    overlap = {k: vol(*p) for k, p in pairs.items()}
    print("overlap mm3 (all must be 0):", overlap, flush=True)

    # 2. the rotor turns clear of the body and of a post in the saddle (must be 0 at every angle)
    spin = {}
    fixed = th.fuse(body, stake)
    for a in range(0, 120, 15):
        spin[f"turned_{a}"] = vol(fixed, rotor.rotate(V(0, 0, 0), V(0, 0, 1), a))
    print("rotor against body and post, mm3 (all must be 0):", spin, flush=True)

    # 3. the loaded lid, mast and reed included, goes up into the body (must be 0 at every step)
    loaded = th.fuse(lid.intersect(th.box(-200, 200, -200, 200, TNG_H + 0.2, 400)), board, batt, reed)
    passes = {f"lowered_{d}mm": vol(body, loaded.translate(V(0, 0, -d))) for d in (10, 25, 45, 70, 95, 120)}
    print("lid insertion clash mm3 (all must be 0):", passes, flush=True)

    # 4. balance, the magnet and the reed, and the numbers the guide quotes
    along, across = w.moment(rotor)
    near, far = w.R_MAG - w.REED_Y, w.R_MAG + w.REED_Y
    arc = []
    for mt in W_REED_MT:                                   # how far round the reed stays closed
        d = (W_MAG_BR_V / (4 * pi * mt / 1000.0)) ** (1 / 3)
        c = (w.R_MAG ** 2 + w.REED_Y ** 2 - d ** 2) / (2 * w.R_MAG * w.REED_Y)
        arc.append(round(2 * degrees(acos(max(-1.0, min(1.0, c)))), 0))
    lverts, _ = loaded.tessellate(0.1)
    r_loaded = max((v.x ** 2 + v.y ** 2) ** 0.5 for v in lverts)
    mverts, _ = lid.intersect(th.box(-200, 200, -200, 200, w.Z_CAVJ, 400)).tessellate(0.1)
    r_mast = max((v.x ** 2 + v.y ** 2) ** 0.5 for v in mverts)
    rverts, _ = rotor.tessellate(0.1)
    zh = w.Z_B2 + W_BRG_H                                   # underside of the screw head
    checks = {
        "balance_weight_height_mm": weight_h,
        "out_of_balance_g_mm": [round(along, 3), round(across, 3)],
        "rotor_mass_with_magnet_g": round(rotor.Volume() * w.ASA + w.MAGNET_G + w.SEAL_G, 1),
        "rotor_sweep_radius_mm": round(max((v.x ** 2 + v.y ** 2) ** 0.5 for v in rverts), 1),
        "metres_of_wind_per_turn_estimate": round(w.metres_per_turn(), 3),
        "turns_per_second_at_30_m_s": round(30.0 / w.metres_per_turn(), 1),
        "magnet_to_reed_near_mm": round(near, 2),
        "magnet_to_reed_far_mm": round(far, 2),
        "field_at_reed_near_mT": round(field_mt(near), 2),
        "field_at_reed_far_mT": round(field_mt(far), 3),
        "reed_closes_at_mT": list(W_REED_MT),
        "reed_closed_arc_deg": arc,
        "near_field_over_closing_field": round(field_mt(near) / max(W_REED_MT), 2),          # must be well above 1
        "opening_field_over_far_field": round(0.5 * min(W_REED_MT) / field_mt(far), 2),     # must be well above 1
        "mast_to_tower_wall_mm": round(w.R_CAV - r_mast, 2),                                # must be positive
        "mast_top_below_tower_hollow_top_mm": round(W_CAV_TOP - W_MAST_TOP, 2),
        "loaded_lid_to_opening_mm": round(th.R_OPEN - r_loaded, 2),                         # must be positive
        "tower_to_hub_bore_mm": W_HUB_GAP,
        "axle_tip_above_hole_bottom_mm": round((zh - W_AXLE) - (w.Z_TT - W_AXLE_HOLE), 2),  # must be positive
        "axle_thread_in_tower_mm": round(w.Z_TT - (zh - W_AXLE), 2),                        # the insert is 5.7 long
        "wall_under_axle_hole_mm": round((w.Z_TT - W_AXLE_HOLE) - (W_CAV_TOP + w.R_CAV - INSERT_D / 2), 2),
        "rotor_bottom_above_lid_joint_mm": round(w.Z_ROTOR, 1),
        "post_top_below_rotor_mm": round(w.Z_ROTOR - TH_WALL_H, 1),
        "top_of_cap_above_lid_joint_mm": round(w.Z_HEAD_TOP + 0.8 + W_CAP_WALL, 1),
    }
    print("checks:", checks, flush=True)
    report.update({"_overlap_mm3": overlap, "_rotor_turning_mm3": spin, "_lid_insertion_mm3": passes, "_checks": checks})
    (OUT / "wind_report.json").write_text(json.dumps(report, indent=1))
    bad = [k for k, v in {**overlap, **spin, **passes}.items() if v != 0] + \
          [k for k in ("mast_to_tower_wall_mm", "loaded_lid_to_opening_mm", "axle_tip_above_hole_bottom_mm", "wall_under_axle_hole_mm")
           if checks[k] <= 0] + \
          [k for k in ("near_field_over_closing_field", "opening_field_over_far_field") if checks[k] < 2.0] + \
          (["out_of_balance_g_mm"] if max(abs(along), abs(across)) > 0.2 else []) + \
          [k for k, r in report.items() if not k.startswith("_") and (r["solids"] != 1 or not r["valid"])]
    print("FAILED: " + ", ".join(bad) if bad else "all checks pass", flush=True)


if __name__ == "__main__":
    main()
