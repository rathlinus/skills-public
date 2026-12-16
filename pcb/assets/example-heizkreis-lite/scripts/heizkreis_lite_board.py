"""Build heizkreis-lite.kicad_pcb from the netlist: outline, holes, placement, pours, silkscreen.

  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts/heizkreis_lite_board.py

Reads heizkreis-lite.net (kicad-cli sch export netlist) and writes heizkreis-lite.kicad_pcb with every part placed,
the hole keep-outs and the GND pours on both sides.  The tracks come from scripts/route.py (Freerouting).

Board frame used below: x to the right, y down, origin at the top-left board corner.  The board sits at (OX, OY) on
the KiCad page.  The ports run clockwise round three edges, each a vertical JST XH 3-pin header (cable plugs in from
above) close to the board edge, its polarizing slots toward the inside: 1-8 along the top edge from the left, 9-12
down the right edge, 13-20 along the bottom edge from the right.  Read clockwise every header has 3V3, DQ, GND.  No
through-hole pad lies inside x 12..90, y 8..51, where the back silkscreen carries the meme.  The left edge holds the USB-C (upper part) and the antenna end of the
ESP32-C3-WROOM-02 (lower part), with the board cut away under the antenna; the AMS1117 sits right of the USB-C, the
buttons right of the module, test pads and LEDs in the middle.
"""
import json
import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sexp import parse, children, child  # noqa: E402
import heizkreis_lite_sch as S  # noqa: E402

NETLIST = os.path.join(HW, "heizkreis-lite.net")
OUT = os.path.join(HW, "heizkreis-lite.kicad_pcb")
KICAD_FP = r"C:\Program Files\KiCad\10.0\share\kicad\footprints"
REV, REV_DATE = "C", "2026-12-13"

W, H = 100.0, 60.0
OX, OY = 30.0, 30.0
HOLE_IN = 3.8                               # M3 hole centres from both edges
HOLES = [(HOLE_IN, HOLE_IN), (W - HOLE_IN, HOLE_IN), (HOLE_IN, H - HOLE_IN), (W - HOLE_IN, H - HOLE_IN)]
HOLE_KEEPOUT_R = 3.5                        # no copper within 3.5 mm of a hole centre (7 mm: M3 washer)

mm = pcbnew.FromMM
SILK_MIN_W = 0.15                           # JLCPCB: silkscreen lines 0.15 mm, text 1.0 mm high at least


def V(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


# ----------------------------------------------------------------------------- sensor ports
BLOCK = 10.5                                # port spacing along the edges (the XH header body is 9.9 long)
X0 = 8.0                                    # left end of the top and bottom rows (8 ports, 8.0 to 92.0)
Y0 = 9.0                                    # top end of the right column (4 ports, 9.0 to 51.0)
FRONT_IN = 0.4                              # header face 0.4 inside the board edge (silk outline 0.15 clear)
XH_FRONT = 3.4                              # pin row to the plain face (KiCad footprint +y), toward the edge
XH_BACK = 2.35                              # pin row to the face with the polarizing slots (-y), toward the inside
TOP_Y = FRONT_IN + XH_FRONT                 # pin row, top row (rotated 180)
BOT_Y = H - FRONT_IN - XH_FRONT             # bottom row (rotation 0)
RIGHT_X = W - FRONT_IN - XH_FRONT           # right column (rotated 90)
BACK_TOP, BACK_BOT, BACK_RIGHT = TOP_Y + XH_BACK, BOT_Y - XH_BACK, RIGHT_X - XH_BACK


def block_origin(port):
    """(x, y, rotation) of the centre pin of a port's header, clockwise from the top-left corner."""
    if port <= 8:
        return X0 + (port - 0.5) * BLOCK, TOP_Y, 180
    if port <= 12:
        return RIGHT_X, Y0 + (port - 8.5) * BLOCK, 90
    return X0 + (20.5 - port) * BLOCK, BOT_Y, 0


def side(port):
    return "top" if port <= 8 else "right" if port <= 12 else "bottom"


def pin_xy(port, pin):
    """board position of a header's pin; pin 1 (DQ) is the footprint origin, 2.5 left of pin 2 at rotation 0"""
    ox, oy, rot = block_origin(port)
    d = (pin - 2) * 2.5
    return {0: (ox + d, oy), 180: (ox - d, oy), 90: (ox, oy - d)}[rot]


# bus clusters (33R, 4.7k, BAV99) stand behind the joint between the bus's two blocks, clear of the port labels
CLUSTER_DY = 3.4                            # from the back face of the blocks
CLUSTER_DX_RIGHT = 4.6                      # right column: further in, clear of the pin names


def joint(bus):
    a, b = block_origin(2 * bus - 1), block_origin(2 * bus)
    return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2


U1_XY = (13.5, 37.0)                        # ESP32-C3-WROOM-02 turned 90: antenna end on the left edge
LDO_XY = (26.5, 16.5)
# Antenna: Espressif's hardware design guidelines (PCB layout, positioning a module on a base board) ask for the
# antenna to hang over the board edge or, if it cannot, for the base board to be cut off below the antenna and on
# both sides of it.  The board has a notch in its left edge there: 6.5 mm deep (the module's antenna area ends
# 6.4 mm from the edge, its first pads start at 7.05) and 28.5 mm long, 5.25 mm past the 18 mm antenna at each end.
NOTCH = (0.0, U1_XY[1] - 14.25, 6.5, U1_XY[1] + 14.25)          # x0, y0, x1, y1
OUTLINE = [(0.0, 0.0), (W, 0.0), (W, H), (0.0, H), (0.0, NOTCH[3]), (NOTCH[2], NOTCH[3]), (NOTCH[2], NOTCH[1]),
           (0.0, NOTCH[1])]
# +3V3 copper round the AMS1117's tab (its heat sink) on the front; the tracks of other nets cut through it
LDO_POUR = (LDO_XY[0] + 1.7, LDO_XY[1] - 5.0, LDO_XY[0] + 15.0, LDO_XY[1] + 4.3)


def placement():
    P = {}
    for ref, (port, bus) in S.SENSOR_PORTS.items():
        P[ref] = pin_xy(port, 1) + (block_origin(port)[2],)
    for k in range(1, 11):
        jx, jy = joint(k)
        sd = side(2 * k - 1)
        if sd == "top":
            y = BACK_TOP + CLUSTER_DY
            P["R%d" % (60 + k)], P["R%d" % (50 + k)] = (jx - 2.6, y, 90), (jx - 1.0, y, 90)
            P["D%d" % (50 + k)] = (jx + 1.75, y, 90)       # BAV99, pin 3 (bus) toward the terminals
        elif sd == "bottom":
            y = BACK_BOT - CLUSTER_DY
            P["R%d" % (60 + k)], P["R%d" % (50 + k)] = (jx + 2.6, y, 90), (jx + 1.0, y, 90)
            P["D%d" % (50 + k)] = (jx - 1.75, y, 270)
        else:
            x = BACK_RIGHT - CLUSTER_DX_RIGHT
            P["R%d" % (60 + k)], P["R%d" % (50 + k)] = (x, jy - 2.6, 0), (x, jy - 1.0, 0)
            P["D%d" % (50 + k)] = (x, jy + 1.75, 0)
    # USB-C on the left edge above the antenna notch, ESD array and CC resistors next to it
    P["J1"] = (3.65, 15.5, 270)
    P["U3"] = (11.6, 15.35, 180)
    P["R1"] = (11.45, 11.5, 90)
    P["C5"] = (9.75, 11.5, 90)
    P["R2"] = (11.45, 19.5, 90)
    # module; decoupling and the EN RC under its 3V3 and EN pins (bottom side), buttons to its right
    ux, uy = U1_XY
    P["U1"] = (ux, uy, 90)
    P["C6"] = (8.6, 48.5, 90)
    P["C7"] = (10.3, 48.5, 90)
    P["R3"] = (12.0, 48.5, 90)
    P["C8"] = (13.7, 48.5, 90)
    P["R4"] = (23.5, 46.0, 0)
    P["SW1"] = (27.0, 39.0, 0)
    P["SW2"] = (34.5, 39.0, 0)
    # AMS1117 right of the USB-C: ceramic input capacitor below its pins, tantalum below the tab
    lx, ly = LDO_XY
    P["U2"] = (lx, ly, 0)
    P["C1"] = (lx - 3.4, ly + 6.0, 0)
    P["C2"] = (lx + 2.2, ly + 6.2, 0)
    # LEDs and test pads in the middle
    P["D1"] = (62.0, 26.0, 0)
    P["R6"] = (62.0, 28.0, 0)
    P["D2"] = (70.0, 26.0, 0)
    P["R7"] = (70.0, 28.0, 0)
    for i in range(len(S.TEST_PADS)):
        P["TP%d" % (i + 1)] = (52.0 + 4.0 * i, 37.0, 0)
    for i, (x, y) in enumerate(HOLES):
        P["H%d" % (i + 1)] = (x, y, 0)
    return P


# ----------------------------------------------------------------------------- netlist and footprints
def read_netlist():
    n = parse(open(NETLIST, encoding="utf-8").read())
    comps = []
    for c in children(child(n, "components"), "comp"):
        fields = {}
        for f in children(child(c, "fields") or [], "field"):
            fields[str(child(f, "name")[1])] = str(f[2]) if len(f) > 2 else ""
        sheet = child(c, "sheetpath")
        comps.append(dict(ref=str(child(c, "ref")[1]), value=str(child(c, "value")[1]),
                          footprint=str(child(c, "footprint")[1]), fields=fields,
                          sheet_tstamps=str(child(sheet, "tstamps")[1]), tstamp=str(child(c, "tstamps")[1])))
    nets = []
    for net in children(child(n, "nets"), "net"):
        name = str(child(net, "name")[1])
        nodes = [(str(child(x, "ref")[1]), str(child(x, "pin")[1])) for x in children(net, "node")]
        nets.append((name, nodes))
    return comps, nets


def lib_path(nick):
    if nick == "HeizkreisLite":
        return os.path.join(HW, "lib", "HeizkreisLite.pretty")
    return os.path.join(KICAD_FP, nick + ".pretty")


# KiCad 10 ships footprints whose STEP file is missing (the USB-C's stand-in is set in lib/ by gen_lib.py)
MODEL_STANDIN = {
    # no STEP in KiCad 10 at all: built from the XKB drawing by lib/3dmodels/make_switch_ts1187a.py
    "SW_Push_1P1T_XKB_TS-1187A": ("${KIPRJMOD}/lib/3dmodels/SW_Push_1P1T_XKB_TS-1187A.step", (0, 0, 0)),
}


def load_footprint(c):
    nick, name = c["footprint"].split(":", 1)
    fp = pcbnew.FootprintLoad(lib_path(nick), name)
    if fp is None:
        raise SystemExit("footprint not found: " + c["footprint"])
    fp.SetFPID(pcbnew.LIB_ID(nick, name))
    if name in MODEL_STANDIN:
        path, off = MODEL_STANDIN[name]
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = path if path.startswith("${") else "${KICAD10_3DMODEL_DIR}/" + path
        m.m_Offset = pcbnew.VECTOR3D(*off)
        m.m_Scale = pcbnew.VECTOR3D(1, 1, 1)
        m.m_Rotation = pcbnew.VECTOR3D(0, 0, 0)
        fp.Models().clear()
        fp.Models().push_back(m)
    fp.SetReference(c["ref"])
    fp.SetPath(pcbnew.KIID_PATH(c["sheet_tstamps"].rstrip("/") + "/" + c["tstamp"]))
    fp.SetValue(c["value"])
    for fname, fval in c["fields"].items():
        if fname in ("Footprint",):
            continue
        fp.SetField(fname, fval)
    for field in fp.GetFields():
        if field.GetName() != "Reference":
            field.SetLayer(pcbnew.F_Fab)
            field.SetVisible(False)
    # JLCPCB's silkscreen lines are 0.15 mm at least; KiCad's footprints draw theirs 0.12 mm wide
    for g in fp.GraphicalItems():
        if g.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and g.GetClass() == "PCB_SHAPE" and \
                0 < g.GetWidth() < mm(SILK_MIN_W):
            g.SetWidth(mm(SILK_MIN_W))
    fp.Reference().SetLayer(pcbnew.F_Fab)
    fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.6), mm(0.6)))
    fp.Reference().SetTextThickness(mm(0.1))
    return fp


# ----------------------------------------------------------------------------- drawing helpers
def add_track(board, net, pts, width, layer, locked=True):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(V(x1, y1))
        t.SetEnd(V(x2, y2))
        t.SetWidth(mm(width))
        t.SetLayer(layer)
        t.SetNet(net)
        t.SetLocked(locked)
        board.Add(t)


def add_via(board, net, x, y, locked=True):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(V(x, y))
    v.SetWidth(mm(0.6))
    v.SetDrill(mm(0.3))
    v.SetNet(net)
    v.SetLocked(locked)
    board.Add(v)


def add_zone(board, layer, pts, net, name, priority=0, clearance=0.3, solid=False):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    outline = z.Outline()
    outline.NewOutline()
    for x, y in pts:
        outline.Append(V(x, y))
    z.SetNet(net)
    z.SetAssignedPriority(priority)
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetLocalClearance(mm(clearance))
    z.SetMinThickness(mm(0.25))
    z.SetThermalReliefGap(mm(0.4))
    z.SetThermalReliefSpokeWidth(mm(0.4))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetZoneName(name)
    board.Add(z)
    return z


def add_hole_keepout(board, x, y, r):
    add_keepout(board, [(x + r * math.cos(2 * math.pi * i / 32), y + r * math.sin(2 * math.pi * i / 32))
                        for i in range(32)], "hole_keepout")


def add_keepout(board, pts, name):
    """rule area on both copper layers: no tracks, vias or pour"""
    z = pcbnew.ZONE(board)
    ls = pcbnew.LSET()
    ls.addLayer(pcbnew.F_Cu)
    ls.addLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    o = z.Outline()
    o.NewOutline()
    for x, y in pts:
        o.Append(V(x, y))
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(False)          # the hole itself is an NPTH pad
    z.SetDoNotAllowFootprints(False)
    z.SetZoneName(name)
    board.Add(z)


def add_text(board, text, x, y, layer=pcbnew.F_SilkS, size=1.2, thick=0.18, angle=0, justify=None, bold=False,
             width=None):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(V(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(width or size), mm(size)))
    t.SetTextThickness(mm(thick))
    t.SetTextAngleDegrees(angle)
    t.SetBold(bold)
    if layer in (pcbnew.B_SilkS,):
        t.SetMirrored(True)
    if justify == "left":
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    elif justify == "right":
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
    board.Add(t)
    return t


MEME_JSON = os.path.join(HW, "lib", "back_meme.json")      # from scripts/meme.py, in view coordinates seen from below


def back_silkscreen(board):
    """The back carries only the radiator meme; the front keeps only what wiring needs."""
    B = pcbnew.B_SilkS
    for d in list(board.GetDrawings()):                    # rerunnable on a routed board
        if d.GetLayer() == B:
            board.Remove(d)
    with open(MEME_JSON, encoding="utf-8") as f:
        meme = json.load(f)
    to_xy = lambda u, v: (W - u, v)                          # noqa: E731  mirror: the back is seen from below
    widths = meme.get("widths") or [meme["width"]] * len(meme["lines"])
    for pts, w in zip(meme["lines"], widths):
        for (u1, v1), (u2, v2) in zip(pts, pts[1:]):
            add_line(board, *to_xy(u1, v1), *to_xy(u2, v2), layer=B, width=w)
    for p in meme["polys"]:
        ps = pcbnew.SHAPE_POLY_SET()
        ps.NewOutline()
        for u, v in p["outline"]:
            q = V(*to_xy(u, v))
            ps.Append(q.x, q.y)
        for h in p["holes"]:
            ps.NewHole()
            for u, v in h:
                q = V(*to_xy(u, v))
                ps.Append(q.x, q.y, 0, ps.HoleCount(0) - 1)
        ps.Fracture()
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_POLY)
        s.SetPolyShape(ps)
        s.SetFilled(True)
        s.SetWidth(0)
        s.SetLayer(B)
        board.Add(s)


def add_line(board, x1, y1, x2, y2, layer=pcbnew.F_SilkS, width=0.15):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(V(x1, y1))
    s.SetEnd(V(x2, y2))
    s.SetLayer(layer)
    s.SetWidth(mm(width))
    board.Add(s)
    return s


# ----------------------------------------------------------------------------- silkscreen
def silkscreen(board, P):
    for ref, (port, bus) in S.SENSOR_PORTS.items():
        sd = side(port)
        ox, oy, _ = block_origin(port)
        for pin, role in S.PORT_ROLES:
            px, py = pin_xy(port, pin)
            if sd == "top":
                add_text(board, role, px, BACK_TOP + 1.0, size=1.0, thick=0.15, width=0.7)
            elif sd == "bottom":
                add_text(board, role, px, BACK_BOT - 1.0, size=1.0, thick=0.15, width=0.7)
            else:
                add_text(board, role, BACK_RIGHT - 0.45, py, size=1.0, thick=0.15, width=0.7, justify="right")
        if sd == "top":
            add_text(board, "%d" % port, ox, BACK_TOP + 2.55, size=1.0, thick=0.18, bold=True)
        elif sd == "bottom":
            add_text(board, "%d" % port, ox, BACK_BOT - 2.55, size=1.0, thick=0.18, bold=True)
        else:
            add_text(board, "%d" % port, BACK_RIGHT - 3.95, oy, size=1.0, thick=0.18, bold=True)
    for ref, label in (("SW1", "RESET"), ("SW2", "BOOT")):
        x, y, _ = P[ref]
        add_text(board, label, x, y - 4.0, size=1.0, thick=0.15)
    add_text(board, "PWR", P["D1"][0], P["D1"][1] - 1.9, size=1.0, thick=0.15)
    add_text(board, "STATUS", P["D2"][0], P["D2"][1] - 1.9, size=1.0, thick=0.15)
    for i, (net, label) in enumerate(S.TEST_PADS):
        x, y, _ = P["TP%d" % (i + 1)]
        add_text(board, label, x, y + 2.0, size=1.0, thick=0.15)
    back_silkscreen(board)


def build():
    comps, nets = read_netlist()
    if os.path.exists(OUT):
        os.remove(OUT)
    board = pcbnew.NewBoard(OUT)
    board.SetCopperLayerCount(2)
    bds = board.GetDesignSettings()
    bds.m_TrackMinWidth = mm(0.15)
    bds.m_MinClearance = mm(0.15)
    bds.m_ViasMinSize = mm(0.6)
    bds.m_MinThroughDrill = mm(0.3)
    bds.m_HoleToHoleMin = mm(0.5)
    bds.m_HoleClearance = mm(0.3)
    bds.m_ViasMinAnnularWidth = mm(0.15)
    bds.m_CopperEdgeClearance = mm(0.3)
    bds.m_SolderMaskExpansion = mm(0.05)
    bds.m_SolderMaskMinWidth = mm(0.0)
    bds.m_MinSilkTextHeight = mm(1.0)
    bds.m_MinSilkTextThickness = mm(0.15)
    bds.m_SilkClearance = mm(0.15)
    bds.SetAuxOrigin(V(0, H))
    bds.SetGridOrigin(V(0, H))

    netinfo = {}
    for name, nodes in nets:
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    node_net = {(ref, pin): name for name, nodes in nets for ref, pin in nodes}
    board.SynchronizeNetsAndNetClasses(True)

    P = placement()
    for c in comps:
        fp = load_footprint(c)
        board.Add(fp)
        for pad in fp.Pads():
            key = (c["ref"], pad.GetNumber())
            if key in node_net:
                pad.SetNet(netinfo[node_net[key]])
        if c["ref"] not in P:
            raise SystemExit("no placement for " + c["ref"])
        x, y, rot = P[c["ref"]]
        fp.SetPosition(V(x, y))
        fp.SetOrientationDegrees(rot)
        fp.Reference().SetTextAngleDegrees(0)
    missing = set(P) - {c["ref"] for c in comps}
    if missing:
        raise SystemExit("placed but not in the netlist: %s" % sorted(missing))

    for (x1, y1), (x2, y2) in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
        add_line(board, x1, y1, x2, y2, pcbnew.Edge_Cuts, 0.1)
    for x, y in HOLES:
        add_hole_keepout(board, x, y, HOLE_KEEPOUT_R)
    # Freerouting does not know the board's 0.3 mm copper-to-edge rule and cuts the notch's corners closer than that
    nx0, ny0, nx1, ny1 = NOTCH
    add_keepout(board, [(nx0 - 1.0, ny0 - 0.4), (nx1 + 0.4, ny0 - 0.4), (nx1 + 0.4, ny1 + 0.4), (nx0 - 1.0, ny1 + 0.4)],
                "notch_keepout")

    for layer, nm in ((pcbnew.F_Cu, "GND_F"), (pcbnew.B_Cu, "GND_B")):
        add_zone(board, layer, OUTLINE, netinfo["GND"], nm)
    x0, y0, x1, y1 = LDO_POUR
    add_zone(board, pcbnew.F_Cu, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], netinfo["+3V3"], "3V3_LDO", priority=1,
             solid=True)
    silkscreen(board, P)

    tb = board.GetTitleBlock()
    tb.SetTitle("heizkreis lite")
    tb.SetRevision(REV)
    tb.SetDate(REV_DATE)
    board.SetTitleBlock(tb)
    board.Save(OUT)
    print("saved", OUT, "footprints:", len(board.GetFootprints()), "nets:", len(nets))


if __name__ == "__main__":
    build()
