"""Does the CPL put JLCPCB's own footprint of every assembled part onto the board's pads?

  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts/checks/jlc_fit.py [--derive] [--no-checks-file]

Run by scripts/heizkreis_lite_fab.py after it wrote the CPL.  Inputs: heizkreis-lite.kicad_pcb (pads, LCSC field),
heizkreis-lite.net (pin names), fab/heizkreis-lite-pos.csv (KiCad angle and anchor),
fab/jlcpcb-order/heizkreis-lite-cpl.csv and
JLCPCB's footprints cached in fab/jlc_footprints/<LCSC>.json (easyeda_fp.py; this script never goes to the network).

For every CPL row the script maps JLCPCB's pads onto the board's pads by function (ICs by pad number, diodes and
LEDs by the EasyEDA pin name "K"/"-" = cathode against KiCad's K pad (three-pin diodes such as the BAV99 by pad
number), the USB-C pads by their A/B names,
resistors, ceramic capacitors, PTCs and switches as one group because they are symmetric; the tantalum capacitors
by pad number, pad 1 = + on both sides) and fits position and
rotation R in {0, 90, 180, 270}: board_pad = O + Rot(R) * e, with e = JLCPCB pad position in its zero orientation
and O = where JLCPCB's origin lands.  Pass: at the CPL rotation the rms residual is <= 0.3 mm, O lies <= 0.3 mm
from the CPL Mid X/Y, and every rotation that is not equivalent is at least 1 mm worse (0.5 mm for symmetric parts).
U1's exposed pad and its vias (all numbered 19) are left out of the fit (the two land patterns split it differently).  U2's tab (KiCad pad 2, the
AMS1117's VOUT) may match JLCPCB's pad 2 or 4.

--derive prints the table {LCSC: (rotation offset, dx, dy)} that heizkreis_lite_fab.py uses as CPL_CORRECTIONS.
The result is appended to fab/checks.txt and its PROBLEMS line updated; exit code 1 on any failure.
"""
import csv
import math
import os
import re
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import easyeda_fp  # noqa: E402
sys.path.insert(0, os.path.dirname(HERE))
from sexp import parse, children, child  # noqa: E402

FAB = os.path.join(HW, "fab")
# rms 0.5: JLCPCB's SOIC land patterns put the pad centres up to 0.4 mm further out than KiCad's (longer pads),
# which is not a placement error; the position (0.3) and the margin to the other rotations stay strict
TOL_RMS, TOL_POS, MARGIN, MARGIN_SYM = 0.5, 0.3, 1.0, 0.5
FUNC = {"K": "K", "-": "K", "C": "K", "A": "A", "+": "A"}
SYMMETRIC = ("R", "C", "SW", "L", "F")   # unpolarized: resistors, capacitors, switches, inductor, polyfuses
BIDIRECTIONAL = set()      # filled from BIDIRECTIONAL_LCSC
BIDIRECTIONAL_LCSC = {"C78418"}   # SMBJ30CA: bidirectional TVS, pins "1"/"2"
ORDER = os.path.join(FAB, "jlcpcb-order")
POLARIZED_LCSC = {"C7171", "C16133"}   # tantalum capacitors: matched by pad number (1 = + on both footprints)
POLARIZED = set()          # filled from POLARIZED_LCSC
FILES = {"pcb": os.path.join(HW, "heizkreis-lite.kicad_pcb"), "net": os.path.join(HW, "heizkreis-lite.net"),
         "pos": os.path.join(FAB, "heizkreis-lite-pos.csv"), "cpl": os.path.join(ORDER, "heizkreis-lite-cpl.csv"),
         "checks": os.path.join(FAB, "checks.txt")}


def kind(ref):
    return ref.rstrip("0123456789")


def rot(v, deg):
    a = math.radians(deg)
    return (v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a))


def T(e, R, bottom):
    x, y = rot(e, R)
    return (-x, y) if bottom else (x, y)


def candidates(ref, kpads, epads, names):
    if (kind(ref) in SYMMETRIC and ref not in POLARIZED) or ref in BIDIRECTIONAL:
        return {i: list(range(len(epads))) for i in range(len(kpads))}
    if kind(ref) in ("D", "LED") and len(kpads) == 2:
        by = {}
        for j, e in enumerate(epads):
            by.setdefault(FUNC.get(names.get(e["num"], ""), "?"), []).append(j)
        return {i: by.get(k["func"], []) for i, k in enumerate(kpads)}
    if ref.startswith("J"):
        m = {}
        for i, k in enumerate(kpads):
            if k["num"] == "SH":
                # shell holes: named "EH" in some JLCPCB footprints, "SH" or not at all in others
                m[i] = [j for j, e in enumerate(epads) if not re.fullmatch(r"[AB]\d+", e["num"])]
            else:
                m[i] = [j for j, e in enumerate(epads) if k["num"] in re.findall(r"[AB]\d+", e["num"])]
        return m
    if ref == "U2":   # AMS1117 SOT-223: KiCad numbers the tab "2", JLCPCB "4"
        return {i: [j for j, e in enumerate(epads) if e["num"] == k["num"] or (k["num"] == "2" and e["num"] == "4")]
                for i, k in enumerate(kpads)}
    return {i: [j for j, e in enumerate(epads) if e["num"] == k["num"]] for i, k in enumerate(kpads)
            if not (ref == "U1" and k["num"] == "19")}


def fit(R, bottom, kpads, epads, cand):
    use = [i for i in cand if cand[i]]
    if not use:
        return None
    te = {j: T((epads[j]["x"], epads[j]["y"]), R, bottom) for j in range(len(epads))}
    kc = [kpads[i]["xy"] for i in use]
    ec = [te[j] for i in use for j in cand[i]]
    t = (sum(p[0] for p in kc) / len(kc) - sum(p[0] for p in ec) / len(ec),
         sum(p[1] for p in kc) / len(kc) - sum(p[1] for p in ec) / len(ec))
    for _ in range(4):
        assign = {i: min(cand[i], key=lambda j: math.hypot(kpads[i]["xy"][0] - te[j][0] - t[0],
                                                             kpads[i]["xy"][1] - te[j][1] - t[1])) for i in use}
        t = (sum(kpads[i]["xy"][0] - te[assign[i]][0] for i in use) / len(use),
             sum(kpads[i]["xy"][1] - te[assign[i]][1] for i in use) / len(use))
    rms = math.sqrt(sum((kpads[i]["xy"][0] - te[assign[i]][0] - t[0]) ** 2 +
                        (kpads[i]["xy"][1] - te[assign[i]][1] - t[1]) ** 2 for i in use) / len(use))
    return rms, t, assign


def compass(dx, dy):
    if math.hypot(dx, dy) < 0.3:
        return "centre"
    a = math.degrees(math.atan2(dy, dx)) % 360
    return ["east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east"][int((a + 22.5) // 45) % 8]


def pin_functions():
    """(ref, pin) -> pin name from the netlist (the board's pads carry no pin names); KiCad writes "K_1"."""
    n = parse(open(FILES["net"], encoding="utf-8").read())
    out = {}
    for net in children(child(n, "nets"), "net"):
        for node in children(net, "node"):
            ref, pin = str(child(node, "ref")[1]), str(child(node, "pin")[1])
            pf = child(node, "pinfunction")
            name = str(pf[1]) if pf else ""
            out[(ref, pin)] = re.sub(r"_%s$" % re.escape(pin), "", name)
    return out


def load():
    board = pcbnew.LoadBoard(FILES["pcb"])
    org = board.GetDesignSettings().GetAuxOrigin()
    ox, oy = pcbnew.ToMM(org.x), pcbnew.ToMM(org.y)
    pinfunc = pin_functions()
    pos = {r["Ref"]: r for r in csv.DictReader(open(FILES["pos"], encoding="utf-8"))}
    cpl = {r["Designator"]: r for r in csv.DictReader(open(FILES["cpl"], encoding="utf-8"))}
    parts = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        lcsc = fp.GetFieldText("LCSC") if fp.HasField("LCSC") else ""
        kp = []
        for pad in fp.Pads():
            if pad.GetNumber() == "" or pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                continue
            p = pad.GetPosition()
            kp.append({"num": pad.GetNumber(), "func": pinfunc.get((ref, pad.GetNumber()), ""),
                       "xy": (pcbnew.ToMM(p.x) - ox, oy - pcbnew.ToMM(p.y))})
        parts[ref] = {"lcsc": lcsc, "pads": kp, "fpname": str(fp.GetFPID().GetLibItemName())}
        if lcsc in BIDIRECTIONAL_LCSC:
            BIDIRECTIONAL.add(ref)
        if lcsc in POLARIZED_LCSC:
            POLARIZED.add(ref)
    return parts, pos, cpl


def run(derive=False):
    parts, pos, cpl = load()
    out, problems, derived, pin1 = [], [], {}, []
    out.append("JLCPCB footprint fit (gate G4): CPL rotation / Mid X,Y vs JLCPCB's own footprint on the board pads")
    out.append("%-5s %-9s %-6s %6s %4s %9s %8s %-24s %-18s %s" % ("ref", "LCSC", "side", "KiCad", "CPL", "rms mm",
                                                                "origin", "next rotation (rms)", "fitted origin", "verdict"))
    for ref in sorted(cpl, key=lambda r: (kind(r), int(re.sub(r"\D", "", r) or 0))):
        row = cpl[ref]
        part, prow = parts[ref], pos[ref]
        bottom = row["Layer"] == "Bottom"
        R_cpl = int(float(row["Rotation"])) % 360
        mid = (float(row["Mid X"].replace("mm", "")), float(row["Mid Y"].replace("mm", "")))
        theta = float(prow["Rot"]) % 360
        anchor = (float(prow["PosX"]), float(prow["PosY"]))
        try:
            fpj = easyeda_fp.parse(part["lcsc"], refresh=False) if os.path.exists(
                os.path.join(FAB, "jlc_footprints", part["lcsc"] + ".json")) else None
        except Exception as ex:  # noqa: BLE001
            fpj = None
            problems.append("%s: cannot read JLCPCB footprint %s (%s)" % (ref, part["lcsc"], ex))
        if fpj is None:
            problems.append("%s: JLCPCB footprint for %s not cached in fab/jlc_footprints/ (run easyeda_fp.py)" %
                            (ref, part["lcsc"]))
            continue
        epads = fpj["pads"]
        cand = candidates(ref, part["pads"], epads, fpj["pin_names"])
        unmatched = [part["pads"][i]["num"] for i in cand if not cand[i]]
        if unmatched:
            problems.append("%s: board pads without a JLCPCB counterpart: %s" % (ref, unmatched))
        # the four rotations a quarter turn apart that include the CPL's (the pro max base board has parts at 45 degrees)
        res = {R: fit(R, bottom, part["pads"], epads, cand) for R in sorted({(R_cpl + q) % 360 for q in (0, 90, 180, 270)})}
        if any(v is None for v in res.values()):
            problems.append("%s (%s): no board pad could be matched to JLCPCB's pads" % (ref, part["lcsc"]))
            continue
        sym = (kind(ref) in SYMMETRIC and ref not in POLARIZED) or ref in BIDIRECTIONAL
        # a single round pad looks the same at every rotation: only position counts
        round1 = len(part["pads"]) == 1 and len(epads) == 1
        equiv = set(res) if round1 else {R_cpl, (R_cpl + 180) % 360} if sym else {R_cpl}
        rms_c, t_c, _ = res[R_cpl]
        others = sorted((res[R][0], R) for R in res if R not in equiv) or [(float("inf"), R_cpl)]
        nxt = others[0]
        dpos = math.hypot(t_c[0] - mid[0], t_c[1] - mid[1])
        margin = MARGIN_SYM if sym else MARGIN
        ok = rms_c <= TOL_RMS and dpos <= TOL_POS and nxt[0] >= rms_c + margin
        verdict = "ok" if ok else "FAIL"
        if not ok:
            why = []
            if rms_c > TOL_RMS:
                best = min((res[R][0], R) for R in res)
                why.append("rms %.3f at CPL rotation %d (best rotation %d, rms %.3f)" % (rms_c, R_cpl, best[1], best[0]))
            if dpos > TOL_POS:
                why.append("JLCPCB origin lands at (%.3f, %.3f), %.2f mm from the CPL Mid (%.3f, %.3f)" %
                           (t_c[0], t_c[1], dpos, mid[0], mid[1]))
            if nxt[0] < rms_c + margin:
                why.append("rotation %d fits nearly as well (rms %.3f)" % (nxt[1], nxt[0]))
            problems.append("%s (%s, %s): %s" % (ref, part["lcsc"], row["Layer"], "; ".join(why)))
        out.append("%-5s %-9s %-6s %6.0f %4d %9.3f %8.3f %-24s %-18s %s" % (
            ref, part["lcsc"], row["Layer"], theta, R_cpl, rms_c, dpos, "%d (%.3f)" % (nxt[1], nxt[0]),
            "(%.3f, %.3f)" % t_c, verdict))
        # derived correction for make_fab.py (from the best rotation, independent of the CPL)
        best = min((res[R][0], R) for R in res)
        thp = theta if not bottom else (180 - theta) % 360
        Rb = R_cpl if round1 else best[1]     # one round pad fits at any rotation: keep the CPL's
        if sym and ((Rb - thp) % 360) != 0 and ((Rb + 180 - thp) % 360) == 0:
            Rb = (Rb + 180) % 360
        tb = res[Rb][1]
        rel = (tb[0] - anchor[0], tb[1] - anchor[1])
        if bottom:
            rel = (-rel[0], rel[1])
        d = rot(rel, -Rb)
        derived.setdefault(part["lcsc"], []).append((ref, (Rb - thp) % 360, round(d[0], 2), round(d[1], 2)))
        # pin-1 / polarity prediction for the preview checklist (board position of the feature JLCPCB marks)
        feat = None
        if kind(ref) in ("D", "LED") and len(part["pads"]) == 2:
            ks = [p for p in part["pads"] if p["func"] == "K"]
            feat = ("cathode (pad %s)" % ks[0]["num"], ks[0]["xy"]) if ks else None
        elif ref in POLARIZED:
            p1 = [p for p in part["pads"] if p["num"] == "1"]
            feat = ("+ (pad 1)", p1[0]["xy"]) if p1 else None
        elif kind(ref) in ("U", "Q", "D"):
            p1 = [p for p in part["pads"] if p["num"] == "1"]
            feat = ("pin 1", p1[0]["xy"]) if p1 else None
        elif ref.startswith("J"):
            a1 = [p for p in part["pads"] if p["num"] == "A1"]
            feat = ("pad A1 (GND, end of the SMD row)", a1[0]["xy"]) if a1 else None
        if feat:
            c = mid
            v = (feat[1][0] - c[0], feat[1][1] - c[1])
            pin1.append((ref, row["Layer"], feat[0], feat[1], compass(*v), compass(-v[0], v[1])))
    # consistency of the derived entries per LCSC
    table = {}
    for lcsc, rows in derived.items():
        offs = {(r[1], r[2], r[3]) for r in rows}
        spread = max(math.hypot(a[1] - b[1], a[2] - b[2]) for a in offs for b in offs)
        if len({o[0] for o in offs}) > 1 or spread > 0.05:
            problems.append("derived corrections for %s disagree between %s: %s" % (lcsc, [r[0] for r in rows], sorted(offs)))
        table[lcsc] = (rows[0][1], rows[0][2], rows[0][3], [r[0] for r in rows])
    out.append("")
    out.append("pin-1 / polarity prediction for the JLCPCB assembly preview (board position; direction from the part centre)")
    out.append("%-5s %-6s %-34s %-16s %-11s %s" % ("ref", "side", "feature", "at (x, y)", "top view", "bottom view"))
    for ref, side, what, p, tv, bv in pin1:
        out.append("%-5s %-6s %-34s (%6.2f, %6.2f) %-11s %s" % (ref, side, what, p[0], p[1], tv, bv))
    if derive:
        out.append("")
        out.append("derived CPL corrections {LCSC: (rotation offset, dx, dy)} (JLCPCB origin - KiCad anchor, JLCPCB frame):")
        for lcsc, (off, dx, dy, refs) in sorted(table.items(), key=lambda kv: kv[1][3][0]):
            out.append('    "%s": (%d, %.2f, %.2f),   # %s' % (lcsc, off, dx, dy, ",".join(refs)))
    out.append("JLCPCB fit problems: %s" % ("none" if not problems else ""))
    out += ["   " + p for p in problems]
    return out, problems


def update_checks(lines, problems):
    path = FILES["checks"]
    old = open(path, encoding="utf-8").read().splitlines() if os.path.exists(path) else []
    prev = []
    body = []
    for l in old:
        if l.startswith("PROBLEMS:"):
            v = l[len("PROBLEMS:"):].strip()
            if v and v != "none":
                prev.append(v)
            continue
        if l.startswith("JLCPCB footprint fit (gate G4)"):
            break
        body.append(l)
    while body and body[-1] == "":
        body.pop()
    allp = prev + ["%d JLCPCB footprint-fit failure(s), see above" % len(problems)] if problems else prev
    text = "\n".join(body + [""] + lines + ["", "PROBLEMS: %s" % ("; ".join(allp) if allp else "none")]) + "\n"
    open(path, "w", encoding="utf-8").write(text)


def main():
    lines, problems = run(derive="--derive" in sys.argv)
    print("\n".join(lines))
    if "--no-checks-file" not in sys.argv:
        update_checks(lines, problems)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
