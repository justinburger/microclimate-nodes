"""Lay out and slice the print plates for the Bambu Lab P2S, using Bambu Studio's command line.

    python3 make_plates.py                 # all plates
    python3 make_plates.py node_plate_A    # one plate

Reads the print-oriented STLs in ../cad/out/, writes one sliced project per plate
here (open it in Bambu Studio and press Print), and prints the slicer's own time
and filament figures. Printer, process and filament come from Bambu Studio's
built-in presets, flattened into settings/ so the command line can load them.
"""
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STL = ROOT.parent / "cad" / "out"
APP = "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"
PRESETS = "/Applications/BambuStudio.app/Contents/Resources/profiles/BBL"
DATADIR = Path(sys.argv[sys.argv.index("--datadir") + 1]) if "--datadir" in sys.argv else ROOT / ".bbl-data"

MACHINE = "Bambu Lab P2S 0.4 nozzle"
PROCESS = "0.20mm Standard @BBL P2S"
FILAMENT = "Generic ASA @BBL P2S"       # swap for "Bambu ASA @BBL P2S 0.4 nozzle" if that is the spool

# changes from the stock 0.20 mm profile, for thin watertight ASA walls
COMMON = {
    "wall_generator": "arachne",        # variable-width walls: fills 1.6 / 1.2 / 1.0 mm walls solid
    "wall_loops": "4",
    "top_shell_layers": "5",
    "bottom_shell_layers": "5",
    "sparse_infill_density": "15%",
    "sparse_infill_pattern": "gyroid",
    "enable_support": "0",
    "curr_bed_type": "Textured PEI Plate",
}

PLATES = {
    # print first: 20 g of small cuts that prove the fits before the long prints
    "fit_test": {"parts": ["test_tower", "test_mast", "test_corner_body", "test_corner_lid", "test_hall", "test_deck",
                           "test_snap", "carrier", "bucket"],
                 "process": {"brim_type": "auto_brim"}},
    # one node = plate A + plate B
    "node_plate_A": {"parts": ["body", "lid", "bucket", "carrier", "screen"],
                     "process": {"brim_type": "auto_brim"}},
    # funnel stands on its 0.8 mm rim and the shield on five small pads: both get a brim
    "node_plate_B": {"parts": ["funnel", "shield"],
                     "process": {"brim_type": "outer_only", "brim_width": "6", "brim_object_gap": "0.1"}},
}


def flatten(kind, name):
    """Resolve a built-in preset's 'inherits' and 'include' chain into one standalone dict."""
    d = json.load(open(f"{PRESETS}/{kind}/{name}.json"))
    out = flatten(kind, d["inherits"]) if d.get("inherits") else {}
    for inc in d.get("include", []):
        t = json.load(open(f"{PRESETS}/{kind}/{inc}.json"))
        out.update({k: v for k, v in t.items() if k not in ("name", "instantiation")})
    out.update({k: v for k, v in d.items() if k != "include"})
    return out


def write_settings(plate, extra):
    sdir = ROOT / "settings"
    sdir.mkdir(exist_ok=True)
    files = {}
    for kind, name, fname, over in (("machine", MACHINE, "machine.json", {}),
                                    ("process", PROCESS, f"process_{plate}.json", {**COMMON, **extra}),
                                    ("filament", FILAMENT, "filament.json", {})):
        d = flatten(kind, name)
        d.update(over)
        d["inherits"] = ""
        d["from"] = "system"
        (sdir / fname).write_text(json.dumps(d, indent=1))
        files[kind] = str(sdir / fname)
    return files


def slice_plate(plate):
    spec = PLATES[plate]
    f = write_settings(plate, spec["process"])
    out = ROOT / f"{plate}.3mf"
    if out.exists():
        out.unlink()
    DATADIR.mkdir(parents=True, exist_ok=True)
    cmd = [APP, "--datadir", str(DATADIR), "--debug", "2", "--orient", "0", "--arrange", "1",
           "--load-settings", f"{f['machine']};{f['process']}", "--load-filaments", f["filament"],
           "--slice", "0", "--export-3mf", str(out)] + [str(STL / f"{p}.stl") for p in spec["parts"]]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1500)
    log = (r.stdout + r.stderr).strip().splitlines()
    notes = [ln for ln in log if re.search(r"warn|error|conflict|floating|collision|outside|fail", ln, re.I)]
    info = {"plate": plate, "exit": r.returncode, "file": out.name if out.exists() else None, "notes": notes[-12:]}
    if out.exists():
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            info["plates_in_file"] = len([n for n in names if re.fullmatch(r"Metadata/plate_\d+\.gcode", n)])
            cfg = z.read("Metadata/slice_info.config").decode()
            secs = [int(x) for x in re.findall(r'key="prediction" value="(\d+)"', cfg)]
            grams = [float(x) for x in re.findall(r'key="weight" value="([\d.]+)"', cfg)]
            info["hours"] = [round(s / 3600, 2) for s in secs]
            info["grams"] = grams
            info["support_used"] = re.findall(r'key="support_used" value="(\w+)"', cfg)
            for n in names:
                if re.fullmatch(r"Metadata/(plate|top)_1\.png", n):
                    (ROOT / f"{plate}_{Path(n).name}").write_bytes(z.read(n))
    return info


if __name__ == "__main__":
    which = [a for a in sys.argv[1:] if a in PLATES] or list(PLATES)
    results = [slice_plate(p) for p in which]
    for r in results:
        print(json.dumps(r, indent=1))
    rp = ROOT / "plates.json"
    old = {r["plate"]: r for r in json.loads(rp.read_text())} if rp.exists() else {}
    old.update({r["plate"]: r for r in results})
    rp.write_text(json.dumps(list(old.values()), indent=1))
