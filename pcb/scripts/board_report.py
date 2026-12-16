"""Measure a routed KiCad board: the numbers to hold against the fab's capabilities and the design's intent.

  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" <skill>/scripts/board_report.py board.kicad_pcb [net ...]

Run it with KiCad's own Python (it needs pcbnew).  It only reads the board.  Printed:

- board size from Edge.Cuts and the design-rule minimums stored in the board
- track widths per net class and layer (count and length), narrowest track overall
- via sizes and drills, how many are on GND
- for every net named on the command line (suffix match, e.g. USB_DP VBUS +3V3): length per width and layer
- zones: filled pieces per layer with their areas, and for each piece whether a via or through-hole pad holds it,
  only an SMD pad, or nothing (a piece held by nothing is a floating island)
- rule areas
- silkscreen: text heights and stroke widths, graphic line widths, on the board and inside footprints
- drilled pads: hole, pad size and the ring left (smallest per footprint), slots, non-plated holes
- distance of the closest copper pad to the board's bounding box per side

DRC is the authority on rule violations.  This report is for what DRC does not say: how wide the power tracks
really are, how long the USB pair is, how small the silkscreen got, whether a pour fell apart.
"""
import collections
import sys

import pcbnew

mm = pcbnew.ToMM


def main():
    board = pcbnew.LoadBoard(sys.argv[1])
    nets = sys.argv[2:]
    bb = board.GetBoardEdgesBoundingBox()
    ox, oy = mm(bb.GetLeft()), mm(bb.GetTop())
    print("board %.2f x %.2f mm, %d copper layers, %d footprints" % (
        mm(bb.GetWidth()), mm(bb.GetHeight()), board.GetCopperLayerCount(), len(board.GetFootprints())))
    ds = board.GetDesignSettings()
    for name in ("m_TrackMinWidth", "m_MinClearance", "m_ViasMinSize", "m_MinThroughDrill", "m_ViasMinAnnularWidth",
                 "m_HoleClearance", "m_HoleToHoleMin", "m_CopperEdgeClearance", "m_MinSilkTextHeight",
                 "m_MinSilkTextThickness", "m_SilkClearance"):
        if hasattr(ds, name):
            print("  rule %-26s %.3f" % (name[2:], mm(getattr(ds, name))))

    tracks = collections.defaultdict(lambda: [0, 0.0])
    vias = collections.Counter()
    per_net = {n: collections.defaultdict(float) for n in nets}
    narrow = None
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vias[(round(mm(t.GetWidth(pcbnew.F_Cu)), 3), round(mm(t.GetDrill()), 3), t.GetNetname() == "GND")] += 1
            continue
        w = round(mm(t.GetWidth()), 3)
        key = (t.GetNetClassName(), w, t.GetLayerName())
        tracks[key][0] += 1
        tracks[key][1] += mm(t.GetLength())
        if narrow is None or w < narrow[0]:
            narrow = (w, t.GetNetname())
        for n in nets:
            if t.GetNetname().endswith(n):
                per_net[n][(w, t.GetLayerName())] += mm(t.GetLength())
    print("tracks (net class, width, layer: segments, length):")
    for k in sorted(tracks):
        print("  %-12s %.3f %-5s %5d  %7.1f mm" % (k + tuple(tracks[k])))
    if narrow:
        print("  narrowest: %.3f mm on %s" % narrow)
    print("vias (pad, drill, on GND: count):", dict(vias))
    for n in nets:
        print("net %s: %s, total %.1f mm" % (n, {k: round(v, 1) for k, v in sorted(per_net[n].items())},
                                           sum(per_net[n].values())))

    # what can hold a pour piece: vias and through-hole pads (both layers), SMD pads (their layer only)
    anchors = []
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            anchors.append((t.GetPosition(), t.GetNetCode(), None, "via"))
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetDrillSize().x > 0:
                anchors.append((p.GetPosition(), p.GetNetCode(), None, "tht"))
            else:
                anchors.append((p.GetPosition(), p.GetNetCode(), p.GetLayer(), "smd"))
    for z in board.Zones():
        if z.GetIsRuleArea():
            o = z.Outline().BBox()
            print("rule area %-16s x %.2f..%.2f y %.2f..%.2f tracks %s vias %s pour %s" % (
                z.GetZoneName(), mm(o.GetLeft()) - ox, mm(o.GetRight()) - ox, mm(o.GetTop()) - oy, mm(o.GetBottom()) - oy,
                "no" if z.GetDoNotAllowTracks() else "ok", "no" if z.GetDoNotAllowVias() else "ok",
                "no" if z.GetDoNotAllowZoneFills() else "ok"))
            continue
        for layer in z.GetLayerSet().Seq():
            polys = z.GetFilledPolysList(layer)
            kinds = collections.Counter()
            areas = []
            for i in range(polys.OutlineCount()):
                piece = pcbnew.SHAPE_POLY_SET()
                piece.AddOutline(polys.Outline(i))
                for h in range(polys.HoleCount(i)):
                    piece.AddHole(polys.Hole(i, h))
                areas.append(polys.Outline(i).Area() / 1e12)
                held = set()
                for pos, net, lay, kind in anchors:
                    if net == z.GetNetCode() and (lay is None or lay == layer) and polys.Outline(i).PointInside(pos):
                        held.add(kind)
                kinds["via or THT pad" if held & {"via", "tht"} else "SMD pad only" if held else "NOTHING"] += 1
            print("zone %-10s %-5s net %-8s pieces %d, smallest %.1f mm2, largest %.1f mm2, held by: %s" % (
                z.GetZoneName(), board.GetLayerName(layer), z.GetNetname(), len(areas), min(areas or [0]),
                max(areas or [0]), dict(kinds)))

    silk = collections.Counter()
    for d in board.GetDrawings():
        if "Silk" not in d.GetLayerName():
            continue
        if d.GetClass() == "PCB_TEXT":
            silk[(d.GetLayerName(), "text", "height %.2f stroke %.2f" % (mm(d.GetTextHeight()), mm(d.GetTextThickness())))] += 1
        elif hasattr(d, "GetWidth"):
            silk[(d.GetLayerName(), "graphic", "width %.2f" % mm(d.GetWidth()))] += 1
    for fp in board.GetFootprints():
        for g in fp.GraphicalItems():
            if "Silk" in g.GetLayerName() and hasattr(g, "GetWidth") and g.GetClass() != "PCB_TEXT":
                silk[(g.GetLayerName(), "footprint graphic", "width %.2f" % mm(g.GetWidth()))] += 1
        for f in fp.GetFields():
            if f.IsVisible() and "Silk" in f.GetLayerName():
                silk[(f.GetLayerName(), "footprint field " + f.GetName(),
                      "height %.2f stroke %.2f" % (mm(f.GetTextHeight()), mm(f.GetTextThickness())))] += 1
    print("silkscreen:")
    for k in sorted(silk):
        print("  %-8s %-28s %-28s x%d" % (k + (silk[k],)))

    holes = {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            dx, dy = mm(p.GetDrillSize().x), mm(p.GetDrillSize().y)
            if dx <= 0:
                continue
            npth = p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
            sx, sy = mm(p.GetSize(pcbnew.F_Cu).x), mm(p.GetSize(pcbnew.F_Cu).y)
            ring = None if npth else min((sx - dx) / 2, (sy - dy) / 2)
            key = (str(fp.GetFPID().GetLibItemName()), npth, round(dx, 3), round(dy, 3), round(sx, 3), round(sy, 3))
            holes[key] = (holes.get(key, (0, ring))[0] + 1, ring)
    print("drilled pads (footprint, hole, pad, ring: count):")
    for k in sorted(holes, key=str):
        n, ring = holes[k]
        print("  %-48s %s hole %.2f x %.2f pad %.2f x %.2f %s x%d" % (
            k[0][:48], "NPTH" if k[1] else "PTH ", k[2], k[3], k[4], k[5],
            "" if ring is None else "ring %.3f" % ring, n))

    edge = {"left": 1e9, "right": 1e9, "top": 1e9, "bottom": 1e9}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                continue
            b = p.GetBoundingBox()
            for side, v in (("left", mm(b.GetLeft()) - ox), ("top", mm(b.GetTop()) - oy),
                            ("right", mm(bb.GetRight()) - mm(b.GetRight())), ("bottom", mm(bb.GetBottom()) - mm(b.GetBottom()))):
                if v < edge[side]:
                    edge[side] = v
                    edge[side + "_ref"] = fp.GetReference() + "." + p.GetNumber()
    print("closest pad to the bounding box:", ", ".join(
        "%s %.2f mm (%s)" % (s, edge[s], edge.get(s + "_ref")) for s in ("left", "right", "top", "bottom")))


if __name__ == "__main__":
    main()
