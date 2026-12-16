"""Route heizkreis-lite.kicad_pcb with Freerouting and fill the zones (adapted from the main board's route_selv.py).

  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts/route.py [passes]

Needs Freerouting 2.6.0 (https://github.com/freerouting/freerouting/releases, freerouting-2.6.0.jar) and a Java 25
runtime (it is built for class file version 69), found through the environment variables FREEROUTING_JAR and
FREEROUTING_JAVA.  Nothing is installed: a JRE zip unpacked anywhere is enough.

Steps:
1. Load heizkreis-lite.kicad_pcb (placed by heizkreis_lite_board.py), export Specctra DSN to fab/route/.  The keep-outs
   around the mounting holes go along as keep-outs, the antenna notch is part of the outline.  The DSN gets a 1.1 mm USB-to-1-Wire clearance
   (add_class_class), Freerouting's version of the onewire_usb_distance rule in heizkreis-lite.kicad_dru.
2. Run Freerouting on it, write fab/route/heizkreis-lite.ses.
3. Load heizkreis-lite.kicad_pcb again, import the session, fill the zones, save.
   GND goes to Freerouting without its pour, so it is routed with tracks like every other net.
4. Finish GND: remove GND vias that sit too close to another one, add stitching vias on a 4 mm grid wherever
   one fits and one in every piece of pour that holds none, then let kicad-cli DRC list what is still
   unconnected and join each GND pad to the nearest GND via or pad with a short track where that track
   collides with nothing.
"""
import json
import math
import os
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import heizkreis_lite_board as B  # noqa: E402

BOARD = os.path.join(HW, "heizkreis-lite.kicad_pcb")
WORK = os.path.join(HW, "fab", "route")
mm = pcbnew.FromMM

def bridge_jumper_pads(board):
    """Freerouting does not know KiCad's jumper pads: both pins of a terminal pole carry the same pad number and
    are one clamp.  Join them with a temporary track for the DSN only (never saved), so the router does not try
    to connect them through the keep-out."""
    for fp in board.GetFootprints():
        if not fp.GetDuplicatePadNumbersAreJumpers():
            continue
        by = {}
        for pad in fp.Pads():
            by.setdefault(pad.GetNumber(), []).append(pad)
        for pads in by.values():
            for a, b in zip(pads, pads[1:]):
                t = pcbnew.PCB_TRACK(board)
                t.SetStart(a.GetPosition())
                t.SetEnd(b.GetPosition())
                t.SetWidth(mm(0.5))
                t.SetLayer(pcbnew.F_Cu)
                t.SetNet(a.GetNet())
                t.SetLocked(True)
                board.Add(t)


def fill(board):
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())


KICAD_CLI = os.path.join(os.path.dirname(sys.executable), "kicad-cli.exe")
VIA_D, VIA_DRILL, GRID = 0.6, 0.3, 4.0
MIN_TRACK = 0.15
POUR = B.OUTLINE                     # the board outline with the antenna notch


class Copper:
    """Copper on both layers for collision tests of new vias and tracks."""

    def __init__(self, board):
        self.items = []     # (net name, layer set, shape, is_hole_item)
        for fp in board.GetFootprints():
            for pad in fp.Pads():
                for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
                    if pad.IsOnLayer(layer):
                        self.items.append((pad.GetNetname(), layer, pad.GetEffectiveShape(layer), pad))
        for t in board.GetTracks():
            for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
                if t.IsOnLayer(layer):
                    self.items.append((t.GetNetname(), layer, t.GetEffectiveShape(layer), t))

    def free(self, layer, shape_test, gnd_gap=0.25, other_gap=0.35):
        for net, lay, shp, it in self.items:
            if lay != layer:
                continue
            gap = gnd_gap if net == "GND" else other_gap
            if shape_test(shp, mm(gap)):
                return False
        return True


def inside(poly, x, y):
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c


def edge_dist(poly, x, y):
    best = 1e9
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
    return best


def add_via(board, net, x_nm, y_nm):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pcbnew.VECTOR2I(int(x_nm), int(y_nm)))
    v.SetWidth(mm(VIA_D))
    v.SetDrill(mm(VIA_DRILL))
    v.SetNet(net)
    board.Add(v)
    return v


def drop_crowded_vias(board):
    """Pairs of same-net vias whose holes come closer than 0.5 mm (Freerouting sometimes steps to the other layer
    and straight back): the second via goes, the tracks that ended on it end on the first one, and the short
    track between the two goes as well; the first via goes too when all its tracks are then on one layer."""
    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
    gone = set()
    drop = []
    for i, a in enumerate(vias):
        for b in vias[i + 1:]:
            if id(a) in gone or id(b) in gone or a.GetNetCode() != b.GetNetCode():
                continue
            pa, pb = a.GetPosition(), b.GetPosition()
            if (pa - pb).EuclideanNorm() >= mm(VIA_DRILL + 0.5):
                continue
            for t in tracks:
                if id(t) in gone:
                    continue
                s_, e_ = t.GetStart(), t.GetEnd()
                if {(s_.x, s_.y), (e_.x, e_.y)} == {(pa.x, pa.y), (pb.x, pb.y)}:
                    gone.add(id(t))
                    drop.append(t)
                    continue
                if (s_.x, s_.y) == (pb.x, pb.y):
                    t.SetStart(pa)
                if (e_.x, e_.y) == (pb.x, pb.y):
                    t.SetEnd(pa)
            gone.add(id(b))
            drop.append(b)
            # if every track left on the first via is on one layer (and no pour of its net reaches it), it goes too
            layers = {t.GetLayer() for t in tracks if id(t) not in gone and
                      pa in (t.GetStart(), t.GetEnd())}
            if len(layers) == 1 and a.GetNetname() != "GND":
                gone.add(id(a))
                drop.append(a)
    for t in drop:
        board.Delete(t)
    return len(drop)


def stitch(board):
    gnd = board.FindNet("GND")
    cu = Copper(board)
    holes = [(p.GetPosition(), max(p.GetDrillSize().x, p.GetDrillSize().y))
             for fp in board.GetFootprints() for p in fp.Pads() if p.GetDrillSize().x > 0]
    holes += [(v.GetPosition(), v.GetDrill()) for v in board.GetTracks() if v.GetClass() == "PCB_VIA"]
    added = 0
    x = 2.0
    while x < B.W:
        y = 2.0
        while y < B.H:
            if inside(POUR, x, y) and edge_dist(POUR, x, y) > 1.0 and \
                    all(math.hypot(x - hx, y - hy) > B.HOLE_KEEPOUT_R + 0.5 for hx, hy in B.HOLES) and \
                    not any(x0 - 0.5 < x < x1 + 0.5 and y0 - 0.5 < y < y1 + 0.5 for x0, y0, x1, y1 in (B.LDO_POUR,)):
                c = B.V(x, y)
                ok = all((c - h).EuclideanNorm() >= mm(VIA_DRILL / 2 + 0.6) + d / 2 for h, d in holes)
                if ok:
                    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
                        if not cu.free(layer, lambda shp, g: shp.Collide(c, g + mm(VIA_D / 2)), 0.35, 0.4):
                            ok = False
                            break
                if ok:
                    add_via(board, gnd, c.x, c.y)
                    holes.append((c, mm(VIA_DRILL)))
                    added += 1
            y += GRID
        x += GRID
    return added


def join_pairs(board, pairs, once_per_start=False):
    """pairs of (x, y) in mm page coordinates of GND items DRC reports as unconnected: join them on F.Cu or B.Cu
    with a 0.3 mm track if that collides with nothing."""
    cu = Copper(board)
    gnd = board.FindNet("GND")
    joined = 0
    started = set()
    for a, b in pairs:
        if once_per_start and a in started:
            continue
        pa, pb = pcbnew.VECTOR2I(mm(a[0]), mm(a[1])), pcbnew.VECTOR2I(mm(b[0]), mm(b[1]))
        if (pa - pb).EuclideanNorm() > mm(4.0):
            continue
        seg = pcbnew.SHAPE_SEGMENT(pa, pb, mm(0.3))
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            items_a = [it for net, lay, shp, it in cu.items if lay == layer and net == "GND" and shp.Collide(pa, 0)]
            items_b = [it for net, lay, shp, it in cu.items if lay == layer and net == "GND" and shp.Collide(pb, 0)]
            if not items_a or not items_b:
                continue
            clear = all(net == "GND" or not shp.Collide(seg, mm(0.3))
                        for net, lay, shp, it in cu.items if lay == layer)
            if clear:
                t = pcbnew.PCB_TRACK(board)
                t.SetStart(pa)
                t.SetEnd(pb)
                t.SetWidth(mm(0.3))
                t.SetLayer(layer)
                t.SetNet(gnd)
                board.Add(t)
                cu.items.append(("GND", layer, t.GetEffectiveShape(layer), t))
                joined += 1
                started.add(a)
                break
    return joined


def stitch_islands(board):
    """a via in every piece of GND fill that holds no GND via or GND through-hole pad, where one fits."""
    vias = [t.GetPosition() for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    tht = [p.GetPosition() for f in board.GetFootprints() for p in f.Pads()
           if p.GetNetname() == "GND" and p.GetDrillSize().x > 0]
    holes = [(p.GetPosition(), max(p.GetDrillSize().x, p.GetDrillSize().y))
             for fp in board.GetFootprints() for p in fp.Pads() if p.GetDrillSize().x > 0]
    holes += [(v.GetPosition(), v.GetDrill()) for v in board.GetTracks() if v.GetClass() == "PCB_VIA"]
    cu = Copper(board)
    gnd = board.FindNet("GND")
    added = 0
    for z in board.Zones():
        if z.GetNetname() != "GND":
            continue
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            if not z.IsOnLayer(layer):
                continue
            polys = z.GetFilledPolysList(layer)
            for i in range(polys.OutlineCount()):
                o = polys.Outline(i)
                if any(o.PointInside(v) for v in vias + tht):
                    continue
                bb = o.BBox()
                step = mm(0.25)
                done = False
                y = bb.GetTop() + step
                while y < bb.GetBottom() and not done:
                    x = bb.GetLeft() + step
                    while x < bb.GetRight() and not done:
                        c = pcbnew.VECTOR2I(int(x), int(y))
                        if o.PointInside(c) and \
                                all((c - h).EuclideanNorm() >= mm(VIA_DRILL / 2 + 0.6) + d / 2 for h, d in holes) and \
                                all(cu.free(l, lambda shp, g: shp.Collide(c, g + mm(VIA_D / 2)), 0.0, 0.4)
                                    for l in (pcbnew.F_Cu, pcbnew.B_Cu)):
                            # the via must lie inside the island with its whole pad
                            if all(o.PointInside(pcbnew.VECTOR2I(int(c.x + mm(VIA_D / 2) * dx), int(c.y + mm(VIA_D / 2) * dy)))
                                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                                add_via(board, gnd, c.x, c.y)
                                holes.append((c, mm(VIA_DRILL)))
                                vias.append(c)
                                added += 1
                                done = True
                        x += step
                    y += step
    return added


def drc_report():
    rpt = os.path.join(WORK, "drc.json")
    subprocess.run([KICAD_CLI, "pcb", "drc", "--format", "json", "--severity-all", "-o", rpt, BOARD],
                   capture_output=True)
    return json.load(open(rpt, encoding="utf-8"))


def gnd_targets(board, at):
    """GND pads and vias near a point, nearest first (for joining an isolated GND pad)."""
    out = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() == "GND" and p.GetPosition() != at:
                out.append(p.GetPosition())
    out += [t.GetPosition() for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    out = [q for q in out if (q - at).EuclideanNorm() <= mm(3.0)]
    return sorted(out, key=lambda q: (q - at).EuclideanNorm())


def finish_gnd():
    board = pcbnew.LoadBoard(BOARD)
    print("crowded vias (and their jogs) removed:", drop_crowded_vias(board))
    print("stitching vias added:", stitch(board))
    fill(board)
    print("island vias added:", stitch_islands(board))
    fill(board)
    board.Save(BOARD)
    for _ in range(4):
        rep = drc_report()
        un = rep.get("unconnected_items", [])
        pairs = []
        for v in un:
            its = v.get("items", [])
            if len(its) != 2 or not all("[GND]" in it.get("description", "") for it in its):
                continue
            pts = [(it["pos"]["x"], it["pos"]["y"]) for it in its if "Zone" not in it.get("description", "")]
            if len(pts) == 2:
                pairs.append(tuple(pts))
            elif len(pts) == 1:
                at = pcbnew.VECTOR2I(mm(pts[0][0]), mm(pts[0][1]))
                for q in gnd_targets(board, at)[:6]:
                    pairs.append((pts[0], (pcbnew.ToMM(q.x), pcbnew.ToMM(q.y))))
        print("unconnected:", len(un), "GND joins to try:", len(pairs))
        if not pairs:
            break
        board = pcbnew.LoadBoard(BOARD)
        if not join_pairs(board, pairs, once_per_start=True):
            break
        fill(board)
        print("island vias added:", stitch_islands(board))
        fill(board)
        board.Save(BOARD)
    # GND vias that only one layer reaches and that carry no track: the pour does not need them
    rep = drc_report()
    dangling = [(it["pos"]["x"], it["pos"]["y"]) for v in rep.get("violations", []) if v.get("type") == "via_dangling"
                for it in v.get("items", [])]
    if dangling:
        board = pcbnew.LoadBoard(BOARD)
        ends = set()
        for t in board.GetTracks():
            if t.GetClass() == "PCB_TRACK":
                ends.add((t.GetStart().x, t.GetStart().y))
                ends.add((t.GetEnd().x, t.GetEnd().y))
        drop = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and
                any(abs(pcbnew.ToMM(t.GetPosition().x) - x) < 0.01 and abs(pcbnew.ToMM(t.GetPosition().y) - y) < 0.01
                    for x, y in dangling) and (t.GetPosition().x, t.GetPosition().y) not in ends]
        for t in drop:
            board.Delete(t)
        fill(board)
        board.Save(BOARD)
        print("dangling vias removed:", len(drop))



def add_class_class(dsn):
    """Freerouting does not read the KiCad DRU rule that keeps 1-Wire tracks 1.0 mm from USB.  Give it the same
    rule as a Specctra class_class clearance (with a margin), placed at the end of the network section."""
    with open(dsn, encoding="utf-8") as f:
        s = f.read()
    rule = ("    (class_class (classes USB ONEWIRE)\n"
            "      (rule (clearance 1100))\n"
            "    )\n")
    i = s.index("  (wiring")
    j = s.rindex("  )", 0, i)
    s = s[:j] + rule + s[j:]
    with open(dsn, "w", encoding="utf-8") as f:
        f.write(s)

def main():
    passes = sys.argv[1] if len(sys.argv) > 1 else "40"
    jar = os.environ.get("FREEROUTING_JAR")
    java = os.environ.get("FREEROUTING_JAVA", "java")
    if not jar or not os.path.exists(jar):
        raise SystemExit("set FREEROUTING_JAR to freerouting-2.6.0.jar (and FREEROUTING_JAVA to a Java 25 java.exe)")
    os.makedirs(WORK, exist_ok=True)
    dsn = os.path.join(WORK, "heizkreis-lite.dsn")
    ses = os.path.join(WORK, "heizkreis-lite.ses")

    board = pcbnew.LoadBoard(BOARD)
    # GND is routed as a net with tracks: with the pour in the DSN Freerouting treats GND as a plane and leaves
    # pads that the real fill cannot reach.  The pours come back with the board reloaded below.
    # Tracks already on the board (from an earlier run) go, so every run starts from the placed board.
    for t_ in [t_ for t_ in board.GetTracks() if not t_.IsLocked()]:
        board.Delete(t_)
    for z in [z for z in board.Zones() if not z.GetIsRuleArea()]:      # GND pours and the +3V3 pour at the LDO
        board.Delete(z)
    bridge_jumper_pads(board)
    fill(board)
    if not pcbnew.ExportSpecctraDSN(board, dsn):
        raise SystemExit("DSN export failed")
    add_class_class(dsn)
    print("exported", dsn)

    if os.path.exists(ses):
        os.remove(ses)
    cmd = [java, "-jar", jar, "-de", dsn, "-do", ses, "-mp", passes, "-l", "en"]
    print(" ".join(cmd))
    r = subprocess.run(cmd, cwd=WORK)
    if r.returncode != 0 or not os.path.exists(ses):
        raise SystemExit("freerouting failed (%s)" % r.returncode)

    board = pcbnew.LoadBoard(BOARD)
    for t_ in [t_ for t_ in board.GetTracks() if not t_.IsLocked()]:
        board.Delete(t_)
    if not pcbnew.ImportSpecctraSES(board, ses):
        raise SystemExit("SES import failed")
    # Freerouting necks tracks down to 0.125 mm where they leave the USB-C's 0.3 mm pads; the board's minimum is
    # 0.15 mm (heizkreis-lite.kicad_pro)
    thin = [t_ for t_ in board.GetTracks() if t_.GetClass() == "PCB_TRACK" and t_.GetWidth() < mm(MIN_TRACK)]
    for t_ in thin:
        t_.SetWidth(mm(MIN_TRACK))
    print("tracks widened to %.2f mm: %d" % (MIN_TRACK, len(thin)))
    fill(board)
    board.Save(BOARD)
    print("routed and saved", BOARD)
    finish_gnd()


if __name__ == "__main__":
    main()
