"""Put line-and-polygon artwork onto a board's silkscreen, also on an already routed board, without rerouting.

  kpy silk_art.py board.kicad_pcb art.json [--side back|front] [--origin X Y] [--width W] [--tag NAME]

art.json, in mm, in view coordinates: u to the right, v down, as the side is seen by someone looking at it
(for the back: from below, so the script mirrors it):
  {"width": 0.25, "widths": [optional per line], "lines": [[[u, v], ...], ...],
   "polys": [{"outline": [[u, v], ...], "holes": [[[u, v], ...], ...]}, ...]}
Glyph outlines from a TTF (fontTools pen, flattened) go into "polys" with their counters as "holes".

--origin is where the board's (0, 0) sits on the KiCad page (generator scripts often draw at an offset such as
30 30); --width is the board width, needed to mirror the back.  Every coordinate goes through the same offset:
building one shape type with raw FromMM and another through the offset helper puts them 30 mm apart.

Earlier artwork with the same --tag is removed first (the tag is stored in each shape's group name), so the script
can be rerun after every change of the art.  Run DRC afterwards: silk_over_copper / silk clipped by mask shows
artwork that reaches a pad or hole.
"""
import argparse
import json

import pcbnew


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("art")
    ap.add_argument("--side", choices=("back", "front"), default="back")
    ap.add_argument("--origin", nargs=2, type=float, default=(0.0, 0.0))
    ap.add_argument("--width", type=float, help="board width in mm (required for --side back)")
    ap.add_argument("--tag", default="silk_art")
    a = ap.parse_args()
    if a.side == "back" and a.width is None:
        ap.error("--width is needed to mirror artwork onto the back")

    board = pcbnew.LoadBoard(a.board)
    layer = pcbnew.B_SilkS if a.side == "back" else pcbnew.F_SilkS
    ox, oy = a.origin

    def xy(u, v):
        x = (a.width - u) if a.side == "back" else u
        return pcbnew.VECTOR2I(pcbnew.FromMM(ox + x), pcbnew.FromMM(oy + v))

    for g in list(board.Groups()):                      # remove the previous run's artwork
        if g.GetName() == a.tag:
            for item in list(g.GetItems()):
                board.Remove(item)
            board.Remove(g)
    group = pcbnew.PCB_GROUP(board)
    group.SetName(a.tag)
    board.Add(group)

    with open(a.art, encoding="utf-8") as f:
        art = json.load(f)
    widths = art.get("widths") or [art["width"]] * len(art["lines"])
    n_seg = 0
    for pts, w in zip(art["lines"], widths):
        for (u1, v1), (u2, v2) in zip(pts, pts[1:]):
            s = pcbnew.PCB_SHAPE(board)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(xy(u1, v1))
            s.SetEnd(xy(u2, v2))
            s.SetWidth(pcbnew.FromMM(w))
            s.SetLayer(layer)
            board.Add(s)
            group.AddItem(s)
            n_seg += 1
    for p in art.get("polys", []):
        ps = pcbnew.SHAPE_POLY_SET()
        ps.NewOutline()
        for u, v in p["outline"]:
            q = xy(u, v)
            ps.Append(q.x, q.y)
        for h in p.get("holes", []):
            ps.NewHole()
            for u, v in h:
                q = xy(u, v)
                ps.Append(q.x, q.y, 0, ps.HoleCount(0) - 1)
        ps.Fracture()                                   # one outline with bridges; gerber and render need it
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_POLY)
        s.SetPolyShape(ps)
        s.SetFilled(True)
        s.SetWidth(0)
        s.SetLayer(layer)
        board.Add(s)
        group.AddItem(s)
    board.Save(a.board)
    print("artwork %s on %s: %d segments, %d polygons" % (a.tag, a.side, n_seg, len(art.get("polys", []))))


if __name__ == "__main__":
    main()
