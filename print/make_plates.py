"""Lay out and slice every print for the Bambu Lab P2S into ONE Bambu Studio project.

    python3 make_plates.py

Reads the print-oriented STLs in ../cad/out/ and writes microclimate_nodes.3mf here: one
project with a named plate per print job (see PLATES). Open it in Bambu Studio, pick a
plate, and press Slice plate, then Print plate. It also writes a preview picture of each
plate and plates.json with the slicer's own time and filament figures.

Printer, process and filament are Bambu Studio's built-in presets, flattened into settings/
so the command line can load them, with the few changes listed in COMMON.

Layout. Every part has a fixed place: its centre on its plate in millimetres and its turn in
degrees. The P2S keeps the strip PROBE at the back of the plate for nozzle clumping
detection, which Bambu Studio turns on for ASA. It then refuses a plate when a part's
outline (a rubber band stretched around it) reaches the strip, and prints a small detection
tower in the back left corner. Slicing here runs with clumping detection on, so the same
check Bambu Studio makes is made on every run, and plates.json records how near each plate
comes to the strip.

Settings. Bambu Studio only takes a setting from a project file when the file lists it as
changed from the stock preset; anything not listed is silently reset to stock when the
project is opened, and the command line leaves that list empty. stamp_project() fills it in
after slicing. Without it the app would re-slice these thin-walled parts with 2 classic
walls, 15% grid infill and clumping detection off. A setting that only some parts need (the
wide brim under the funnel and the shield, the brim and solid plate of the lids) is stored on
those parts, which the app keeps.

Warping. The first print of the node lid (2026-11-29) lifted at a corner about 40 minutes in.
It is a 76 x 126 mm plate, 2.4 mm thick, and three things were against it: it sat in the front
left corner of the bed (8 mm from the left edge, 5 mm from the front, where the bed is
coolest), the automatic brim gave it none, and inside the plate the slicer put two sparse
layers capped by a bridge layer printed with the fan at 80%. Since then: wide flat parts stay
at least 20 mm from the bed edge, the lids carry FLAT_LID (wide brim, solid plate, so no
bridge layer and no fan burst), and the bed runs at 100 C as in Bambu's own ASA preset for
this printer (the generic ASA preset says 90).
"""
import json
import math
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

PROJECT = "microclimate_nodes"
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
    "brim_type": "auto_brim",
    "curr_bed_type": "Textured PEI Plate",
    "enable_wrapping_detection": "1",   # nozzle clumping detection, as Bambu Studio sets it for ASA
}

# changes from the stock Generic ASA filament preset: bed at 100 C on every plate type, the figure in
# "Bambu ASA @BBL P2S 0.4 nozzle" (Generic ASA says 90). Warmer bed = better hold and a warmer chamber.
FILAMENT_CHANGES = {k: ["100"] for k in (
    "textured_plate_temp", "textured_plate_temp_initial_layer", "hot_plate_temp", "hot_plate_temp_initial_layer",
    "eng_plate_temp", "eng_plate_temp_initial_layer")}

BED = 256.0
PLATE_STEP = BED * 1.2                  # Bambu Studio lays plates out in a grid, this far apart
PROBE = (153.0, 235.0, 216.0, 256.0)    # clumping-detection strip on the P2S plate: x0, y0, x1, y1

# The funnel stands on its 0.8 mm rim and the shield on five small pads: both get a wide brim.
WIDE_BRIM = {"brim_type": "outer_only", "brim_width": "6", "brim_object_gap": "0.1"}
# The lids are wide plates 2.4 mm (12 layers) thick. 7 bottom + 5 top layers make the plate solid; with the
# usual 5 + 5 the two layers in the middle are sparse and the layer over them is a bridge with the fan at 80%.
FLAT_LID = {**WIDE_BRIM, "bottom_shell_layers": "7"}

# One entry per plate, in the order to print them: (plate name, parts).
# A part is (name, x, y, turn) or (name, x, y, turn, settings for that part only).
PLATES = [
    # print first: 38 g of small cuts that prove the fits before the long prints
    ("Node fit test", [
        ("test_tower", 162.302, 140.084, 0), ("test_mast", 124.456, 181.715, 90), ("test_corner_body", 86.347, 131.959, 155.25),
        ("test_corner_lid", 108.251, 111.173, -90), ("test_hall", 128.594, 127.646, 0), ("test_deck", 103.802, 155.076, 45),
        ("test_snap", 161.653, 75.223, 7.71), ("carrier", 102, 68, 90), ("bucket", 152.851, 110.423, 0)]),
    # one node = the next two plates
    # (funnel kept left so its brim stays 14 mm clear of the probe strip; the sensor carrier lies on its
    #  side to the right of both)
    ("Node: funnel + shield", [
        ("funnel", 106.0, 174.0, 35.63, WIDE_BRIM), ("shield", 129.301, 66.326, -175.14, WIDE_BRIM), ("carrier", 212, 152, 0)]),
    # (body and lid placed by hand: the automatic layout put the body in the probe strip and the lid on the detection tower;
    #  the lid sits 22 mm in from the left edge and near the middle front to back, see "Warping" above)
    ("Node: body + lid", [
        ("body", 177.6, 98.0, 0), ("lid", 59.8, 136.9, 90, FLAT_LID), ("bucket", 196.0, 207.0, 0), ("screen", 59.7, 35.2, 0)]),
    # the gateway's weather box: a few grams that prove the board seat, the splitter cradle, the bulkhead hole
    # and the cable opening (the gland halves come in two bores, for thinner and fatter Ethernet cable)...
    ("Gateway fit test", [
        ("gw_test_cradle", 110, 140, 0), ("gw_test_roof", 150, 140, 0), ("gw_test_rail", 110, 110, 0),
        ("gw_gland", 150, 108, 0), ("gw_gland", 175, 108, 0), ("gw_gland_b", 150, 90, 0), ("gw_gland_b", 175, 90, 0)]),
    # ...then the box: body, lid with the board mast and the splitter cradle, and the cable gland halves
    ("Gateway box", [
        ("gw_body", 128, 150, 0), ("gw_lid", 128, 80, 0, FLAT_LID),
        ("gw_gland", 205, 60, 0), ("gw_gland", 205, 80, 0), ("gw_gland_b", 205, 100, 0), ("gw_gland_b", 205, 120, 0)]),
    # the temperature and humidity node (no rain gauge, no light sensor): each plate is one complete node.
    # The lid, shield and carrier are the same on both; only the body differs (post saddle or hanging eye).
    # (the lid sits 21 mm in from the left and front edges; the post body is turned so its saddle points left,
    #  which keeps its round end clear of the probe strip; the tall bodies stand on two thin rings, so they
    #  get the wide brim too)
    ("Temp + humidity node: post mount", [
        ("th_body_post", 94, 181, 90, WIDE_BRIM), ("th_lid", 70, 70, 0, FLAT_LID), ("th_shield", 186, 68, 0, WIDE_BRIM),
        ("carrier", 212, 176, 0)]),
    ("Temp + humidity node: hanging", [
        ("th_body_hang", 104, 181, 0, WIDE_BRIM), ("th_lid", 70, 70, 0, FLAT_LID), ("th_shield", 186, 68, 0, WIDE_BRIM),
        ("carrier", 212, 176, 0)]),
    # the soil node: two Watermark sensors and a soil temperature probe. One plate is one node.
    # (the lid sits 21 mm in from the left edge and 23 mm from the front; the body is turned so its saddle
    #  points to the front, which keeps its brim 6 mm clear of the probe strip; the two pins blank unused glands)
    ("Soil node", [
        ("soil_body", 186, 155, 180, WIDE_BRIM), ("soil_lid", 78, 80, 0, FLAT_LID),
        ("soil_plug", 228, 30, 0), ("soil_plug", 242, 30, 0)]),
    # the wind speed node: the temperature and humidity node's pod with a hollow tower on the roof, and a
    # three-cup rotor that turns on the tower. One node is these two plates.
    # (body and lid sit where the temperature and humidity node's do; the lid carries a 102 mm mast)
    ("Wind node: body + lid", [
        ("wind_body", 94, 181, 90, WIDE_BRIM), ("wind_lid", 70, 70, 0, FLAT_LID)]),
    # (the rotor stands on its hub, three arms and three pads, so it gets the wide brim; the cap prints on
    #  its top; two spacers, one spare)
    ("Wind node: rotor", [
        ("wind_rotor", 128, 120, 0, WIDE_BRIM), ("wind_cap", 40, 40, 0), ("wind_spacer", 60, 40, 0),
        ("wind_spacer", 74, 40, 0)]),
    # one sensor carrier on its own: a spare, or the replacement for either of the first two designs,
    # which printed standing up (the first cracked, the second did not hold). This one lies on its side.
    ("Sensor carrier", [
        ("carrier", 128, 128, 0)]),
    # the temperature and humidity node for a wooden post, a wall or a fence board: one whole node, like plates 6 and 7.
    # (the body is turned so its screw plate points left, which keeps its round end clear of the probe strip;
    #  it is 146 mm tall and stands on the pod's rim, the neck and the foot of the plate, so it gets the wide brim)
    ("Temp + humidity node: wood post", [
        ("th_body_wood", 90, 181, 90, WIDE_BRIM), ("th_lid", 70, 70, 0, FLAT_LID), ("th_shield", 186, 68, 0, WIDE_BRIM),
        ("carrier", 212, 176, 0)]),
]


def flatten(kind, name):
    """Resolve a built-in preset's 'inherits' and 'include' chain into one standalone dict."""
    d = json.load(open(f"{PRESETS}/{kind}/{name}.json"))
    out = flatten(kind, d["inherits"]) if d.get("inherits") else {}
    for inc in d.get("include", []):
        t = json.load(open(f"{PRESETS}/{kind}/{inc}.json"))
        out.update({k: v for k, v in t.items() if k not in ("name", "instantiation")})
    out.update({k: v for k, v in d.items() if k != "include"})
    return out


def write_settings():
    sdir = ROOT / "settings"
    sdir.mkdir(exist_ok=True)
    files = {}
    for kind, name, over in (("machine", MACHINE, {}), ("process", PROCESS, COMMON), ("filament", FILAMENT, FILAMENT_CHANGES)):
        d = flatten(kind, name)
        d.update(over)
        d["inherits"] = ""
        d["from"] = "system"
        files[kind] = sdir / f"{kind}.json"
        files[kind].write_text(json.dumps(d, indent=1))
    return files


def studio(args):
    r = subprocess.run([APP, "--datadir", str(DATADIR), "--debug", "2", "--orient", "0"] + [str(a) for a in args],
                       capture_output=True, text=True, timeout=3000)
    return r.returncode, (r.stdout + r.stderr).strip().splitlines()


def plate_origin(index, count):
    """Where Bambu Studio puts plate `index` (from 0) of `count`: a grid, filled row by row."""
    root = math.sqrt(count)
    cols = round(root) + 1 if root > round(root) else round(root)
    return (index % cols) * PLATE_STEP, -(index // cols) * PLATE_STEP


def place_parts(src, dst):
    """Copy a project file, giving it one plate per PLATES entry and putting every part in its place."""
    with zipfile.ZipFile(src) as z:
        files = {n: z.read(n) for n in z.namelist()}
    cfg = files["Metadata/model_settings.config"].decode()
    names = dict(re.findall(r'<object id="(\d+)">\s*<metadata key="name" value="([^"]+)"', cfg))
    slots = {}
    for pi, (_, parts) in enumerate(PLATES):
        for part in parts:
            slots.setdefault(f"{part[0]}.stl", []).append((pi,) + tuple(part[1:]))
    plate_of, extra = {}, {}

    def move(m):
        oid = m.group(2)
        pi, x, y, turn, *more = slots[names[oid]].pop(0)
        plate_of[oid] = pi
        if more:
            extra[oid] = more[0]
        ox, oy = plate_origin(pi, len(PLATES))
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        z0 = m.group(3).split()[-1]
        return f'{m.group(1)}{c:.9g} {s:.9g} 0 {-s:.9g} {c:.9g} 0 0 0 1 {x + ox:.6g} {y + oy:.6g} {z0}{m.group(4)}'
    model, n = re.subn(r'(<item objectid="(\d+)"[^>]*transform=")([^"]*)(")', move, files["3D/3dmodel.model"].decode())
    if any(slots.values()) or n != sum(len(p) for _, p in PLATES):
        raise SystemExit(f"placed {n} parts; unplaced: { {k: len(v) for k, v in slots.items() if v} }")
    files["3D/3dmodel.model"] = model.encode()

    # settings that belong to single parts
    for oid, settings in extra.items():
        lines = "".join(f'    <metadata key="{k}" value="{v}"/>\n' for k, v in settings.items())
        cfg, n = re.subn(rf'(  <object id="{oid}">\n    <metadata key="name" value="[^"]*"/>\n)', lambda m: m.group(1) + lines, cfg)
        assert n == 1, oid

    # one plate block per plate, each listing its own parts
    inst = {m.group(1): m.group(0) for m in re.finditer(
        r'    <model_instance>\s*<metadata key="object_id" value="(\d+)"/>.*?</model_instance>\n', cfg, re.S)}
    blocks = re.findall(r"  <plate>.*?  </plate>\n", cfg, re.S)
    bare = re.sub(r"    <model_instance>.*?</model_instance>\n", "", blocks[0], flags=re.S)
    new = ""
    for pi, (name, _) in enumerate(PLATES):
        blk = re.sub(r'(key="plater_id" value=")\d+', rf"\g<1>{pi + 1}", bare)
        blk = re.sub(r'(key="plater_name" value=")[^"]*', lambda m: m.group(1) + name, blk)
        blk = re.sub(r"_1\.(png|gcode)", rf"_{pi + 1}.\1", blk)
        mine = "".join(inst[o] for o in names if plate_of[o] == pi)
        new += blk.replace("  </plate>\n", mine + "  </plate>\n")
    first = cfg.index(blocks[0])
    for blk in blocks:
        cfg = cfg.replace(blk, "")
    files["Metadata/model_settings.config"] = (cfg[:first] + new + cfg[first:]).encode()
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            # leave out the preview pictures of the automatic layout: Bambu Studio keeps a picture it is
            # given and only draws the missing ones, so the first plates would show the wrong parts
            if not re.fullmatch(r"Metadata/.*\.png", name):
                z.writestr(name, data)


def probe_gap(gcode):
    """How near anything printed on a plate (brim and the detection tower included) comes to the probe strip, mm."""
    x = y = None
    best = 1e9
    started = False
    for ln in gcode.splitlines():
        if ln.startswith("; Z_HEIGHT"):
            started = True
        elif started and ln.startswith(("G1 ", "G2 ", "G3 ")):
            mx, my, me = (re.search(rf"{c}(-?[\d.]+)", ln) for c in "XYE")
            nx = float(mx.group(1)) if mx else x
            ny = float(my.group(1)) if my else y
            if me and float(me.group(1)) > 0 and nx is not None and ny is not None:
                dx = max(PROBE[0] - nx, 0, nx - PROBE[2])
                dy = max(PROBE[1] - ny, 0, ny - PROBE[3])
                best = min(best, (dx * dx + dy * dy) ** 0.5)
            x, y = nx, ny
    return round(best, 1)


NOT_PRESET = {"curr_bed_type"}          # belongs to the plate, not to the process preset


def stamp_project(path):
    """Mark the changed process and filament settings as changed, and make sure every plate carries its name."""
    stock = flatten("process", PROCESS)
    keys = sorted(k for k, v in COMMON.items() if k not in NOT_PRESET and stock.get(k) != v)
    stock_filament = flatten("filament", FILAMENT)
    filament_keys = sorted(k for k, v in FILAMENT_CHANGES.items() if stock_filament.get(k) != v)
    with zipfile.ZipFile(path) as z:
        files = [(i, z.read(i.filename)) for i in z.infolist()]
    tmp = Path(path).with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for info, data in files:
            if info.filename == "Metadata/project_settings.config":
                ps = json.loads(data)
                diff = ps.get("different_settings_to_system") or ["", "", ""]
                diff[0] = ";".join(keys)          # first entry is the process; then one per filament; last the printer
                for i in range(1, len(diff) - 1):
                    diff[i] = ";".join(filament_keys)
                ps["different_settings_to_system"] = diff
                data = json.dumps(ps, indent=4).encode()
            elif info.filename == "Metadata/model_settings.config":
                cfg = data.decode()
                for pi, (name, _) in enumerate(PLATES):
                    cfg = re.sub(rf'(key="plater_id" value="{pi + 1}"/>\s*<metadata key="plater_name" value=")[^"]*',
                                 lambda m: m.group(1) + name, cfg)
                data = cfg.encode()
            z.writestr(info.filename, data)
    tmp.replace(path)
    return keys + filament_keys


def build():
    f = write_settings()
    out = ROOT / f"{PROJECT}.3mf"
    DATADIR.mkdir(parents=True, exist_ok=True)
    # 1. let Bambu Studio build a project from the STLs (clumping detection off, so its own arrange cannot fail);
    # 2. give it our plates and put every part in its place; 3. slice that layout with detection on
    arrange = DATADIR / "arrange_process.json"
    arrange.write_text(json.dumps({**json.loads(f["process"].read_text()), "enable_wrapping_detection": "0"}))
    rough, laid = DATADIR / f"{PROJECT}_rough.3mf", DATADIR / f"{PROJECT}_laid.3mf"
    for tmp in (rough, laid):
        tmp.unlink(missing_ok=True)
    stls = [STL / f"{part[0]}.stl" for _, parts in PLATES for part in parts]
    code, log = studio(["--arrange", "1", "--load-settings", f"{f['machine']};{arrange}", "--load-filaments", f["filament"],
                        "--export-3mf", rough] + stls)
    if not rough.exists():
        raise SystemExit("\n".join(log[-15:]))
    place_parts(rough, laid)
    sliced = DATADIR / f"{PROJECT}_sliced.3mf"
    sliced.unlink(missing_ok=True)
    code, log = studio(["--arrange", "0", "--load-settings", f"{f['machine']};{f['process']}", "--load-filaments", f["filament"],
                        "--slice", "0", "--export-3mf", sliced, laid])
    if "--keep" not in sys.argv:
        for tmp in (rough, laid, arrange):
            tmp.unlink(missing_ok=True)
    notes = [ln for ln in log if re.search(r"error|conflict|floating|collision|outside|fail|unprintable|empty layer|too close", ln, re.I)]
    info = {"project": PROJECT, "exit": code, "file": None, "notes": notes[-12:]}
    if code == 0 and sliced.exists():
        info["changed_from_stock"] = stamp_project(sliced)
        sliced.replace(out)                      # only a clean slice replaces the project file
        info["file"] = out.name
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            cfg = z.read("Metadata/slice_info.config").decode()
            info["plates"] = []
            for blk in re.findall(r"<plate>(.*?)</plate>", cfg, re.S):
                i = int(re.search(r'key="index" value="(\d+)"', blk).group(1))
                sec = re.search(r'key="prediction" value="(\d+)"', blk)
                grams = re.search(r'key="weight" value="([\d.]+)"', blk)
                sup = re.search(r'key="support_used" value="(\w+)"', blk)
                info["plates"].append({
                    "plate": i,
                    "name": PLATES[i - 1][0],
                    "hours": round(int(sec.group(1)) / 3600, 2) if sec else None,
                    "grams": float(grams.group(1)) if grams else None,
                    "support_used": sup.group(1) if sup else None,
                    "objects": sorted(re.findall(r'<object [^>]*name="([^"]+)"', blk)),
                    "expected": sorted(f"{p[0]}.stl" for p in PLATES[i - 1][1]),
                    "probe_strip_gap_mm": probe_gap(z.read(f"Metadata/plate_{i}.gcode").decode(errors="ignore")),
                })
            for n in names:
                if re.fullmatch(r"Metadata/(plate|top)_\d+\.png", n):
                    (ROOT / f"{PROJECT}_{Path(n).name}").write_bytes(z.read(n))
        info["plates_as_planned"] = len(info["plates"]) == len(PLATES) and all(p["objects"] == p["expected"] for p in info["plates"])
    return info


if __name__ == "__main__":
    result = build()
    print(json.dumps(result, indent=1))
    (ROOT / "plates.json").write_text(json.dumps(result, indent=1))
