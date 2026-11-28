"""Lay out and slice the gateway box plates for the Bambu Lab P2S.

    python3 make_gateway_plate.py                     # both plates
    python3 make_gateway_plate.py gateway_fit_test    # one plate

Same printer, process and filament settings as make_plates.py (it imports them),
but its own settings files and results file, so it never collides with a node
plate being sliced at the same time. Reads ../cad/out/gw_*.stl and writes one
sliced project per plate here (open it in Bambu Studio and press Print).
"""
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import make_plates as mp

ROOT = Path(__file__).resolve().parent
PLATES = {
    # print first: a few grams that prove the board seat, the bulkhead hole and the cable opening
    "gateway_fit_test": ["gw_test_rail", "gw_test_roof", "gw_test_slot", "gw_gland", "gw_gland"],
    # the box: body, lid with the board mast, and the two halves of the cable gland
    "gateway_plate": ["gw_body", "gw_lid", "gw_gland", "gw_gland"],
}
PROCESS = {"brim_type": "auto_brim"}


def slice_plate(PLATE, PARTS, datadir):
    sdir = ROOT / "settings"
    sdir.mkdir(exist_ok=True)
    files = {}
    for kind, name, over in (("machine", mp.MACHINE, {}), ("process", mp.PROCESS, {**mp.COMMON, **PROCESS}),
                             ("filament", mp.FILAMENT, {})):
        d = mp.flatten(kind, name)
        d.update(over)
        d["inherits"] = ""
        d["from"] = "system"
        files[kind] = sdir / f"gateway_{kind}.json"
        files[kind].write_text(json.dumps(d, indent=1))
    out = ROOT / f"{PLATE}.3mf"
    if out.exists():
        out.unlink()
    cmd = [mp.APP, "--datadir", str(datadir), "--debug", "2", "--orient", "0", "--arrange", "1",
           "--load-settings", f"{files['machine']};{files['process']}", "--load-filaments", str(files["filament"]),
           "--slice", "0", "--export-3mf", str(out)] + [str(mp.STL / f"{p}.stl") for p in PARTS]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1500)
    log = (r.stdout + r.stderr).strip().splitlines()
    notes = [ln for ln in log if re.search(r"warn|error|conflict|floating|collision|outside|fail", ln, re.I)
             and "tree support default" not in ln]
    info = {"plate": PLATE, "exit": r.returncode, "file": out.name if out.exists() else None, "notes": notes[-12:]}
    if out.exists():
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            cfg = z.read("Metadata/slice_info.config").decode()
            info["plates_in_file"] = len([n for n in names if re.fullmatch(r"Metadata/plate_\d+\.gcode", n)])
            info["hours"] = [round(int(x) / 3600, 2) for x in re.findall(r'key="prediction" value="(\d+)"', cfg)]
            info["grams"] = [float(x) for x in re.findall(r'key="weight" value="([\d.]+)"', cfg)]
            info["support_used"] = re.findall(r'key="support_used" value="(\w+)"', cfg)
            info["objects"] = re.findall(r'<object [^>]*name="([^"]+)"', cfg)
            for n in names:
                if re.fullmatch(r"Metadata/(plate|top)_1\.png", n):
                    (ROOT / f"{PLATE}_{Path(n).name}").write_bytes(z.read(n))
    return info


if __name__ == "__main__":
    dd = Path(sys.argv[sys.argv.index("--datadir") + 1]) if "--datadir" in sys.argv else Path(tempfile.mkdtemp(prefix="bbl-gw-"))
    dd.mkdir(parents=True, exist_ok=True)
    which = [a for a in sys.argv[1:] if a in PLATES] or list(PLATES)
    results = [slice_plate(nm, PLATES[nm], dd) for nm in which]
    print(json.dumps(results, indent=1))
    rp = ROOT / "gateway_plates.json"
    old = {r["plate"]: r for r in json.loads(rp.read_text())} if rp.exists() else {}
    old.update({r["plate"]: r for r in results})
    rp.write_text(json.dumps(list(old.values()), indent=1))
