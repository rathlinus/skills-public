"""JLCPCB order files and the fabrication checks for heizkreis-lite.kicad_pcb (rev C).

  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts/heizkreis_lite_fab.py [--boards 5] [--derive]

Writes into fab/jlcpcb-order/:
  heizkreis-lite-gerbers.zip   copper, mask, paste, silk, outline and drill files (kicad-cli, aux origin)
  heizkreis-lite-bom.csv       JLCPCB BOM of the SMD parts (Comment, Designator, Footprint, LCSC Part #)
  heizkreis-lite-cpl.csv       JLCPCB CPL of the same parts (Designator, Mid X, Mid Y, Layer, Rotation)
  heizkreis-lite-tht.csv       through-hole parts to solder by hand, with their LCSC numbers for ordering
and fab/heizkreis-lite-pos.csv (kicad-cli position file) and fab/checks.txt: parts cost per board, extended part
types and the feeder fee, the total per order with the bare PCB and JLCPCB's assembly fees, the tallest parts, the
gerber, outline and silkscreen checks, then the JLCPCB footprint fit (checks/jlc_fit.py, run at the end).
"""
import csv
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
sys.path.insert(0, HERE)

PCB = os.path.join(HW, "heizkreis-lite.kicad_pcb")
FAB = os.path.join(HW, "fab")
ORDER = os.path.join(FAB, "jlcpcb-order")
POS = os.path.join(FAB, "heizkreis-lite-pos.csv")
CPL = os.path.join(ORDER, "heizkreis-lite-cpl.csv")
BOM = os.path.join(ORDER, "heizkreis-lite-bom.csv")
THT = os.path.join(ORDER, "heizkreis-lite-tht.csv")
ZIP = os.path.join(ORDER, "heizkreis-lite-gerbers.zip")
CHECKS = os.path.join(FAB, "checks.txt")
PARTS = os.path.join(FAB, "jlc_parts")
BIN = os.path.dirname(sys.executable)
KICAD_CLI = os.path.join(BIN, "kicad-cli.exe")
MODEL_DIR = os.path.join(os.path.dirname(BIN), "share", "kicad", "3dmodels")

LAYERS = "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"

# JLCPCB CPL corrections per LCSC number {LCSC: (rotation offset, dx, dy)}: rotation offset is added to KiCad's
# angle, (dx, dy) is JLCPCB's footprint origin relative to the KiCad anchor in JLCPCB's zero-orientation frame of
# the part.  Every entry comes from scripts/checks/jlc_fit.py --derive (JLCPCB's own footprint fitted onto the
# board pads); offsets below 0.1 mm are set to 0.  jlc_fit.py checks the written CPL in every build.
CPL_CORRECTIONS = {
    "C2927038": (0, 0.0, 1.57),     # J1 USB-C: JLCPCB's origin sits 1.57 mm toward the board inside
    "C2934560": (0, 0.0, 0.0),      # U1 ESP32-C3-WROOM-02-N4
    "C6186": (180, 0.0, 0.0),       # U2 AMS1117-3.3 SOT-223
    "C7420376": (270, 0.0, 0.0),    # U3 SRV05-4 SOT-23-6
    "C2297": (0, 0.0, 0.0),         # D1, D2 KT-0805G
    "C2500": (180, 0.0, 0.0),       # D51-D60 BAV99 SOT-23
    "C318884": (0, 0.0, 0.0),       # SW1, SW2 TS-1187A
    "C16133": (0, 0.0, 0.0),        # C2 tantalum 100u 6.3V case B
    "C15850": (0, 0.0, 0.0),        # C1 10u 25V 0805
    "C14663": (0, 0.0, 0.0), "C15849": (0, 0.0, 0.0), "C19702": (0, 0.0, 0.0),                             # capacitors
    "C23162": (0, 0.0, 0.0), "C23186": (0, 0.0, 0.0), "C23140": (0, 0.0, 0.0), "C25804": (0, 0.0, 0.0),
    "C23179": (0, 0.0, 0.0),                                                                               # resistors
}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("failed: %s\n%s%s" % (" ".join(cmd), r.stdout, r.stderr))
    return r.stdout


def natural(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def lcsc(fp):
    return fp.GetFieldText("LCSC") if fp.HasField("LCSC") else ""


def assembled(fp):
    """parts JLCPCB places: SMD footprints that are in the BOM."""
    return not fp.IsExcludedFromBOM() and bool(fp.GetAttributes() & pcbnew.FP_SMD)


# ------------------------------------------------------------------ kicad-cli exports
def export():
    os.makedirs(ORDER, exist_ok=True)
    tmp = os.path.join(FAB, "gerbers")
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp)
    run([KICAD_CLI, "pcb", "export", "gerbers", "--layers", LAYERS, "--subtract-soldermask", "--no-x2",
         "--use-drill-file-origin", "--check-zones", "-o", tmp + os.sep, PCB])
    run([KICAD_CLI, "pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--generate-map",
         "--map-format", "gerberx2", "--drill-origin", "plot", "-u", "mm", "-o", tmp + os.sep, PCB])
    run([KICAD_CLI, "pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
         "--use-drill-file-origin", "-o", POS, PCB])
    files = sorted(os.listdir(tmp))
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(os.path.join(tmp, f), f)
    shutil.rmtree(tmp)
    return files


# ------------------------------------------------------------------ BOM, CPL, THT list
def write_cpl(board):
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    rows, unknown = [], []
    with open(POS, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ref = r["Ref"]
            fp = fps[ref]
            if not assembled(fp):
                continue
            code = lcsc(fp)
            if code not in CPL_CORRECTIONS:
                unknown.append("%s (%s)" % (ref, code or "no LCSC"))
            off, dx, dy = CPL_CORRECTIONS.get(code, (0, 0.0, 0.0))
            bottom = r["Side"] != "top"
            jrot = (((180 - float(r["Rot"])) if bottom else float(r["Rot"])) + off) % 360
            a = math.radians(jrot)
            ox, oy = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
            if bottom:
                ox = -ox
            rows.append({"Designator": ref, "Mid X": "%.4fmm" % (float(r["PosX"]) + ox),
                         "Mid Y": "%.4fmm" % (float(r["PosY"]) + oy),
                         "Layer": "Bottom" if bottom else "Top", "Rotation": "%.0f" % jrot})
    rows.sort(key=lambda d: (d["Layer"], natural(d["Designator"])))
    with open(CPL, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writeheader()
        w.writerows(rows)
    return rows, unknown


def groups(board, keep):
    g = {}
    for fp in board.GetFootprints():
        if fp.IsExcludedFromBOM() or not keep(fp):
            continue
        key = (lcsc(fp), str(fp.GetFPID().GetLibItemName()))
        g.setdefault(key, []).append((fp.GetReference(), fp.GetValue()))
    rows = []
    for (code, fpname), members in g.items():
        members.sort(key=lambda m: natural(m[0]))
        vals = []
        for _, v in members:
            if v not in vals:
                vals.append(v)
        rows.append({"Comment": "/".join(vals), "Designator": ",".join(m[0] for m in members),
                     "Footprint": fpname, "LCSC Part #": code, "qty": len(members)})
    rows.sort(key=lambda d: natural(d["Designator"].split(",")[0]))
    return rows


def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# ------------------------------------------------------------------ cost
def part_info(code):
    import json
    path = os.path.join(PARTS, code + ".json")
    if not os.path.exists(path):
        return None
    return json.load(open(path, encoding="utf-8"))


def unit_price(info, n):
    best = None
    for p in info.get("componentPrices") or []:
        if n >= p["startNumber"] and (p["endNumber"] == -1 or n <= p["endNumber"]):
            best = p["productPrice"]
    if best is None and info.get("componentPrices"):
        best = info["componentPrices"][0]["productPrice"]
    return best


# JLCPCB's Economic PCBA fees (jlcpcb.com/help/article/pcb-assembly-price, page of 2026-10-22, read 2026-12-13)
EXT_FEE = 3.07     # feeder loading per extended part type and order (Basic and preferred extended parts: none)
SETUP_FEE = 8.18   # per order, one assembly side
STENCIL_FEE = 1.53
JOINT_FEE = 0.0016  # per SMT solder joint
# bare PCB, 5 pieces, 2 layers, up to 100 x 100 mm (JLCPCB's special price for boards within 102 x 102 mm, as
# listed on jlcpcb.com; not confirmed by a quote).  Shipping, duties and taxes are not counted.
PCB_PRICE = 2.00


def cost(rows, boards):
    lines, total, missing, extended = [], 0.0, [], []
    for r in rows:
        info = part_info(r["LCSC Part #"])
        if not info:
            missing.append(r["Designator"])
            continue
        n = r["qty"] * boards
        p = unit_price(info, n)
        stock = info.get("stockCount", 0)
        lib = info.get("componentLibraryType", "")
        if lib == "expand" and info.get("preferredComponentFlag"):
            lib = "pref"  # preferred extended: JLCPCB loads it without the feeder fee
        if r.get("smd") and lib == "expand":
            extended.append(r["LCSC Part #"])
        line_cost = r["qty"] * p
        total += line_cost
        lines.append("  %-9s %-28s x%-3d $%7.4f  $%7.3f  %-6s stock %d%s" % (
            r["LCSC Part #"], r["Comment"][:28], r["qty"], p, line_cost, lib, stock,
            "  LOW (need %d)" % n if stock < n else ""))
    return lines, total, missing, extended


# ------------------------------------------------------------------ heights
def step_bbox(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        data = f.read()
    pts = {}
    for m in re.finditer(r"#(\d+)\s*=\s*CARTESIAN_POINT\s*\(\s*'[^']*'\s*,\s*\(\s*([-+0-9.Ee]+)\s*,\s*([-+0-9.Ee]+)"
                         r"\s*,\s*([-+0-9.Ee]+)\s*\)", data):
        pts[m.group(1)] = (float(m.group(2)), float(m.group(3)), float(m.group(4)))
    refs = re.findall(r"VERTEX_POINT\s*\(\s*'[^']*'\s*,\s*#(\d+)", data)
    used = [pts[r] for r in refs if r in pts] or list(pts.values())
    return used


def rotate(p, rot):
    """KiCad's model transform: v' = Rz(-rz) Ry(-ry) Rx(-rx) v (degrees)."""
    x, y, z = p
    rx, ry, rz = (math.radians(-a) for a in rot)
    y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
    x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
    x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
    return x, y, z


def model_height(m):
    path = m.m_Filename.replace("${KICAD10_3DMODEL_DIR}", MODEL_DIR).replace("${KIPRJMOD}", HW)
    if not os.path.exists(path):
        return None, path
    pts = step_bbox(path)
    rot = (m.m_Rotation.x, m.m_Rotation.y, m.m_Rotation.z)
    zs = [rotate(p, rot)[2] * m.m_Scale.z + m.m_Offset.z for p in pts]
    return max(zs), path


def heights(board):
    """the bare board has no housing: list the tallest parts, and flag footprints whose 3D model is missing."""
    lines, problems, tallest = [], [], []
    for fp in sorted(board.GetFootprints(), key=lambda f: natural(f.GetReference())):
        models = list(fp.Models())
        if not models:
            continue
        h, path = model_height(models[0])
        ref = fp.GetReference()
        if h is None:
            problems.append("%s: model file missing (%s)" % (ref, path))
            continue
        tallest.append((h, ref, str(fp.GetFPID().GetLibItemName())))
    tallest.sort(reverse=True)
    seen = set()
    for h, ref, fpname in tallest:
        if fpname in seen or h < 2.0:
            continue
        seen.add(fpname)
        lines.append("  %-5s %-40s %5.1f mm" % (ref, fpname, h))
    return lines, problems


# ------------------------------------------------------------------ back silkscreen area
MEME_AREA = (12.0, 8.0, 90.0, 51.0)   # board mm, x0 y0 x1 y1: the back silkscreen meme (view u 10..88 seen from below)
BOARD_H = 60.0


def back_pads_in_meme_area(board):
    """through-hole pads open on the back inside the meme area (tented ones, like the module's thermal vias, are
    covered by mask and do not count).  The aux origin sits on the board's bottom-left corner."""
    aux = board.GetDesignSettings().GetAuxOrigin()
    ox, oy = pcbnew.ToMM(aux.x), pcbnew.ToMM(aux.y) - BOARD_H
    out = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() not in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) or not p.IsOnLayer(pcbnew.B_Mask):
                continue
            bb = p.GetBoundingBox()
            x0, x1 = pcbnew.ToMM(bb.GetLeft()) - ox, pcbnew.ToMM(bb.GetRight()) - ox
            y0, y1 = pcbnew.ToMM(bb.GetTop()) - oy, pcbnew.ToMM(bb.GetBottom()) - oy
            if x1 > MEME_AREA[0] and x0 < MEME_AREA[2] and y1 > MEME_AREA[1] and y0 < MEME_AREA[3]:
                out.append("%s pad %s" % (fp.GetReference(), p.GetNumber()))
    return out


# ------------------------------------------------------------------ gerber, outline and silkscreen checks
SILK_MIN_W, SILK_MIN_H = 0.15, 1.0      # JLCPCB: silkscreen lines 0.15 mm wide, text 1.0 mm high at least
NEEDED = {"F_Cu.gtl": 5000, "B_Cu.gbl": 5000, "F_Mask.gts": 500, "B_Mask.gbs": 500, "F_Paste.gtp": 500,
          "F_Silkscreen.gto": 500, "B_Silkscreen.gbo": 500, "Edge_Cuts.gm1": 100, "PTH.drl": 100, "NPTH.drl": 50}


def order_file_checks(board):
    """(report lines, problems): the zip's layers, drill units and hole counts, the closed outline, silkscreen
    widths and heights, pieces of the GND pours."""
    lines, problems = [], []
    with zipfile.ZipFile(ZIP) as z:
        names = {n: z.getinfo(n).file_size for n in z.namelist()}
        drl = {n: z.read(n).decode("ascii", "replace") for n in names if n.endswith(".drl")}
    for suffix, least in NEEDED.items():
        hit = [n for n in names if n.endswith(suffix)]
        if not hit or names[hit[0]] < least:
            problems.append("gerber zip: %s missing or empty" % suffix)
    holes = {"PTH": 0, "NPTH": 0}
    for n, text in drl.items():
        kind = "NPTH" if "NPTH" in n else "PTH"
        if "METRIC" not in text:
            problems.append("%s is not metric" % n)
        holes[kind] += len(re.findall(r"^X-?[0-9.]+Y-?[0-9.]+", text, re.M))
        tools = sorted(float(t) for t in re.findall(r"^T\d+C([0-9.]+)", text, re.M))
        lines.append("%s: metric, tools %s mm" % (n, ", ".join("%g" % t for t in tools)))
        if tools and (tools[0] < (0.5 if kind == "NPTH" else 0.3)):
            problems.append("%s: tool %g mm below JLCPCB's minimum" % (n, tools[0]))
    want = {"PTH": 0, "NPTH": 0}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetDrillSize().x > 0:
                want["NPTH" if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH else "PTH"] += 1
    want["PTH"] += len([t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"])
    lines.append("holes in the drill files: %d plated, %d non-plated (board: %d, %d)" % (
        holes["PTH"], holes["NPTH"], want["PTH"], want["NPTH"]))
    if holes != want:
        problems.append("drill files hold %s holes, the board %s" % (holes, want))
    # outline: every end point of the Edge.Cuts segments is shared by exactly two of them
    ends = {}
    segs = [d for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts]
    for d in segs:
        for q in (d.GetStart(), d.GetEnd()):
            ends[(q.x, q.y)] = ends.get((q.x, q.y), 0) + 1
    closed = bool(segs) and all(v == 2 for v in ends.values())
    bb = board.GetBoardEdgesBoundingBox()
    lines.append("outline: %d segments, %s, %.2f x %.2f mm" % (len(segs), "closed" if closed else "OPEN",
                                                              pcbnew.ToMM(bb.GetWidth()) - 0.1, pcbnew.ToMM(bb.GetHeight()) - 0.1))
    if not closed:
        problems.append("board outline is not closed")
    # silkscreen
    silk = (pcbnew.F_SilkS, pcbnew.B_SilkS)
    items = [d for d in board.GetDrawings() if d.GetLayer() in silk]
    items += [g for fp in board.GetFootprints() for g in fp.GraphicalItems() if g.GetLayer() in silk]
    items += [f for fp in board.GetFootprints() for f in fp.GetFields() if f.IsVisible() and f.GetLayer() in silk]
    widths, heights = [], []
    for it in items:
        if it.GetClass() in ("PCB_TEXT", "PCB_FIELD"):
            heights.append(pcbnew.ToMM(it.GetTextHeight()))
            widths.append(pcbnew.ToMM(it.GetTextThickness()))
            if "JLCJLC" in it.GetText():
                problems.append("silkscreen holds a JLCJLCJLCJLC placeholder (JLCPCB prints no order number since "
                                "May 2026 and asks not to add it)")
        elif it.GetWidth() > 0:
            widths.append(pcbnew.ToMM(it.GetWidth()))
    lines.append("silkscreen: %d items, thinnest line %.2f mm, smallest text %.2f mm high (JLCPCB: %.2f, %.1f)" % (
        len(items), min(widths), min(heights), SILK_MIN_W, SILK_MIN_H))
    if min(widths) < SILK_MIN_W - 1e-6:
        problems.append("silkscreen line %.3f mm wide, JLCPCB's minimum is %.2f" % (min(widths), SILK_MIN_W))
    if min(heights) < SILK_MIN_H - 1e-6:
        problems.append("silkscreen text %.2f mm high, JLCPCB's minimum is %.1f" % (min(heights), SILK_MIN_H))
    # pours: every piece of fill must hold a via or through-hole pad of its net, or at least an SMD pad of it
    # (then the piece hangs on that pad's track; the DRC's unconnected check covers the track)
    anchors, smd = {}, {}
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            anchors.setdefault(t.GetNetname(), []).append(t.GetPosition())
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetDrillSize().x > 0 and p.GetNetname():
                anchors.setdefault(p.GetNetname(), []).append(p.GetPosition())
            elif p.GetNetname():
                smd.setdefault((p.GetNetname(), p.GetLayer()), []).append(p.GetPosition())
    for z in board.Zones():
        if z.GetIsRuleArea():
            continue
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            if not z.IsOnLayer(layer):
                continue
            polys = z.GetFilledPolysList(layer)
            n = polys.OutlineCount()
            loose = [i for i in range(n) if not any(polys.Outline(i).PointInside(a) for a in anchors.get(z.GetNetname(), []))]
            small = min(polys.Outline(i).Area() for i in range(n)) / 1e12 if n else 0
            bare = [i for i in loose if not any(polys.Outline(i).PointInside(a)
                                                for a in smd.get((z.GetNetname(), layer), []))]
            lines.append("pour %s (%s): %d piece(s), smallest %.1f mm2, held by an SMD pad only: %d, by nothing: %d"
                         % (z.GetZoneName(), z.GetNetname(), n, small, len(loose) - len(bare), len(bare)))
            if not n:
                problems.append("pour %s is empty" % z.GetZoneName())
            if bare:
                problems.append("pour %s: %d piece(s) of fill that no pad or via of %s holds" % (
                    z.GetZoneName(), len(bare), z.GetNetname()))
    return lines, problems


# ------------------------------------------------------------------ main
def main():
    boards = int(sys.argv[sys.argv.index("--boards") + 1]) if "--boards" in sys.argv else 5
    files = export()
    board = pcbnew.LoadBoard(PCB)
    cpl, unknown = write_cpl(board)
    smd = groups(board, assembled)
    for r in smd:
        r["smd"] = True
    tht = groups(board, lambda fp: not assembled(fp))
    write_csv(BOM, smd, ["Comment", "Designator", "Footprint", "LCSC Part #"])
    write_csv(THT, tht, ["Comment", "Designator", "Footprint", "LCSC Part #", "qty"])

    out = ["heizkreis lite fabrication checks (scripts/heizkreis_lite_fab.py)", ""]
    out.append("gerber zip: %d files: %s" % (len(files), ", ".join(files)))
    out.append("CPL rows: %d (all top side)" % len(cpl) if all(r["Layer"] == "Top" for r in cpl)
               else "CPL rows: %d" % len(cpl))
    out.append("BOM rows (SMD, assembled by JLCPCB): %d, parts %d" % (len(smd), sum(r["qty"] for r in smd)))
    out.append("THT rows (hand soldering): %d, parts %d: %s" % (
        len(tht), sum(r["qty"] for r in tht), "; ".join("%s %s" % (r["Designator"], r["Comment"]) for r in tht)))
    nolcsc = [r["Designator"] for r in smd + tht if not r["LCSC Part #"]]
    out.append("rows without LCSC number: %s" % (nolcsc or "none"))
    out.append("CPL parts without a JLCPCB correction (offset 0): %s" % (", ".join(unknown) or "none"))

    out.append("")
    out.append("parts cost per board at the price break for %d boards (JLCPCB parts API, fab/jlc_parts/):" % boards)
    sl, st, sm, ext = cost(smd, boards)
    tl, tt, tm, _ = cost(tht, boards)
    out.append(" SMD:")
    out += sl
    out.append(" THT:")
    out += tl
    out.append("  SMD $%.2f + THT $%.2f = $%.2f per board, without PCB, assembly and the $%.2f fee per"
               " extended part type and order" % (st, tt, st + tt, EXT_FEE))
    out.append("  extended SMD types with feeder fee: %d (%s) = $%.2f per order, $%.2f per board at %d boards"
               % (len(ext), ", ".join(ext), EXT_FEE * len(ext), EXT_FEE * len(ext) / boards, boards))
    if sm or tm:
        out.append("  no price data for: %s" % ", ".join(sm + tm))
    parts, fees = (st + tt) * boards, EXT_FEE * len(ext)
    joints = sum(len([p for p in fp.Pads() if p.GetNumber() and p.GetDrillSize().x == 0])
                 for fp in board.GetFootprints() if assembled(fp))
    assembly = SETUP_FEE + STENCIL_FEE + JOINT_FEE * joints * boards
    total = parts + fees + PCB_PRICE + assembly
    out.append("")
    out.append("assembly (Economic, top side): setup $%.2f + stencil $%.2f + %d SMT joints per board x %d x $%.4f"
               " = $%.2f" % (SETUP_FEE, STENCIL_FEE, joints, boards, JOINT_FEE, assembly))
    out.append("total for %d boards: parts $%.2f + feeder fees $%.2f + PCB $%.2f + assembly $%.2f = $%.2f,"
               " $%.2f per board (no shipping, duties or taxes)" % (
                   boards, parts, fees, PCB_PRICE, assembly, total, total / boards))

    hl, hp = heights(board)
    out.append("")
    out.append("tallest parts (STEP model height above the board top):")
    out += hl
    meme = back_pads_in_meme_area(board)
    out.append("")
    out.append("through-hole pads open on the back inside x %g..%g, y %g..%g (back silkscreen meme): %s"
               % (MEME_AREA[0], MEME_AREA[2], MEME_AREA[1], MEME_AREA[3], ", ".join(meme) or "none"))
    ol, op = order_file_checks(board)
    out.append("")
    out += ol
    problems = hp + op + ["CPL: no JLCPCB correction for %s" % u for u in unknown] + \
        ["THT pad in the back meme area: %s" % m for m in meme] + \
        ["no LCSC number: %s" % n for n in nolcsc] + ["no price data: %s" % n for n in sm + tm]
    out.append("")
    out.append("PROBLEMS: %s" % ("; ".join(problems) if problems else "none"))
    open(CHECKS, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print("\n".join(out))
    fit = subprocess.run([sys.executable, os.path.join(HERE, "checks", "jlc_fit.py")] +
                         [a for a in sys.argv[1:] if a == "--derive"])
    return 1 if problems or fit.returncode else 0


if __name__ == "__main__":
    sys.exit(main())
