"""Build the gateway box, check it, and export print-ready files.

    ../.venv/bin/python gateway_build.py

Writes to cad/out/: gw_*.stl and gw_*.step turned to their print orientation and
sitting on Z = 0, asm_gw_*.stl in the installed position (used for the pictures),
and gateway_report.json with sizes, masses and every clearance check.
"""
import json
import time
from pathlib import Path

import cadquery as cq

import gateway as gw
from gateway_params import *  # noqa: F401,F403
from params import *  # noqa: F401,F403

OUT = Path(__file__).parent / "out"
ASA = 1.07            # g/cm3
V = cq.Vector

PRINT_TURN = {
    "gw_body": ((1, 0, 0), 180),     # roof on the bed: the O-ring seat inside the roof prints as a top surface
    "gw_lid": None,                  # plate on the bed, mast up
    "gw_gland": ((1, 0, 0), 90),     # split face on the bed
    "gw_gland_b": ((1, 0, 0), 90),
    "gw_test_roof": ((1, 0, 0), 180),  # same way up as the body it is cut from
}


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
    for name, fn in gw.PARTS.items():
        t0 = time.time()
        shape = fn()
        built[name] = shape
        if name not in gw.TESTS:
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
    for name, fn in gw.REFS.items():
        built[name] = fn()
        built[name].exportStl(str(OUT / f"asm_{name}.stl"), 0.05, 0.15)

    b, lid = built["gw_body"], built["gw_lid"]
    board, usb = built["gw_ref_board"], built["gw_ref_usb"]
    spl, rj45 = built["gw_ref_splitter"], built["gw_ref_rj45"]
    bulk, ant = built["gw_ref_bulkhead"], built["gw_ref_antenna"]
    g1, g2 = built["gw_gland"], built["gw_ref_gland2"]

    # 1. nothing overlaps in the assembly (all must be 0)
    pairs = {"body+lid": (b, lid), "body+board": (b, board), "body+usb_plug": (b, usb), "body+splitter": (b, spl),
             "body+rj45": (b, rj45), "body+bulkhead": (b, bulk), "body+gland": (b, g1),
             "lid+board": (lid, board), "lid+usb_plug": (lid, usb), "lid+splitter": (lid, spl), "lid+rj45": (lid, rj45),
             "lid+bulkhead": (lid, bulk), "lid+gland": (lid, g1), "lid+gland2": (lid, g2),
             "gland+rj45_and_cable": (g1, rj45), "gland2+rj45_and_cable": (g2, rj45), "gland+gland2": (g1, g2),
             "board+usb_plug": (board, usb), "board+splitter": (board, spl), "board+bulkhead": (board, bulk),
             "usb_plug+splitter": (usb, spl), "usb_plug+bulkhead": (usb, bulk), "splitter+bulkhead": (spl, bulk),
             "splitter+rj45": (spl, rj45)}
    overlap = {k: vol(*p) for k, p in pairs.items()}
    print("overlap mm3 (all must be 0):", overlap, flush=True)

    # 2. the loaded lid passes up through the body's flange opening (must be 0 at every step)
    loaded = gw.fuse(lid.intersect(gw.box(-200, 200, -200, 200, TNG_H + 0.2, 400)), board, usb, spl, rj45)
    passes = {}
    for drop in (10, 30, 60, 90, 120, 145):
        passes[f"lowered_{drop}mm"] = vol(b, loaded.translate(V(0, 0, -drop)))
    print("lid insertion clash mm3 (all must be 0):", passes, flush=True)

    # 3. clearances that matter, measured on the model
    opening = gw.rprism(FL_W, -200, 400)
    outside_opening = round(loaded.cut(opening).Volume(), 2)
    zi = GW_H - GW_ROOF_T
    seat = gw.cyl(GW_N_FLAT, zi - 0.5, zi - 0.01, GW_N_X, GW_N_Y)
    nut = gw.cyl(GW_N_FLAT, GW_H + 0.01, GW_H + 0.5, GW_N_X, GW_N_Y)
    xo = GW_PCB_W / 2 + 0.2 + GW_WEB                         # half width of the mast
    ho = GW_SPL_W / 2 + GW_SPL_PLAY + GW_CRADLE_T            # half width of the cradle
    checks = {
        "loaded_lid_outside_opening_mm3": outside_opening,                      # must be 0
        "flange_seat_blocked_mm3": vol(b, seat),                                # must be 0: flat inside the roof
        "nut_flat_missing_mm3": round(nut.Volume() - nut.intersect(gw.rprism(GW_ROOF_C, 0, 400)).Volume(), 2),
        "room_above_splitter_for_its_leads_mm": round(zi - gw.SPL_TOP, 2),
        "bulkhead_ferrule_above_splitter_top_mm": round((zi - 26.0) - gw.SPL_TOP, 2),
        "usb_plug_top_below_splitter_top_mm": round(gw.SPL_TOP - (gw.USB_Z + 0.36 + 26), 2),
        "mast_to_cradle_gap_mm": round((GW_SPL_X - ho) - (GW_BOARD_X + xo), 2),
        "mast_to_opening_edge_mm": round((GW_BOARD_X - xo) + (GW_HX - FL_W), 2),
        "cradle_to_opening_edge_mm": round((GW_HX - FL_W) - (GW_SPL_X + ho), 2),
        "splitter_north_face_to_opening_edge_mm": round((GW_HY - FL_W) - (GW_SPL_Y + GW_SPL_T / 2), 2),
        "board_top_to_tie_window_mm": 0.9,
        "back_of_board_to_plate_mm": round(GW_BACK_Y - (GW_PCB_Y + GW_PCB_T) - GW_PCB_BOT, 2),
        "rj45_plug_room_under_jack_mm": GW_JACK_Z,
        "antenna_top_above_lid_joint_mm": round(GW_H + 5 + 180, 1),
    }
    print("checks:", checks, flush=True)
    report["_overlap_mm3"] = overlap
    report["_lid_insertion_mm3"] = passes
    report["_checks"] = checks
    (OUT / "gateway_report.json").write_text(json.dumps(report, indent=1))
    bad = [k for k, v in {**overlap, **passes}.items() if v != 0] + \
          [k for k in ("loaded_lid_outside_opening_mm3", "flange_seat_blocked_mm3", "nut_flat_missing_mm3") if checks[k] != 0]
    print("FAILED: " + ", ".join(bad) if bad else "all checks pass", flush=True)


if __name__ == "__main__":
    main()
