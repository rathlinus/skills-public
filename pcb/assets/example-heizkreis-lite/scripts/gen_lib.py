"""Project footprints for heizkreis lite that KiCad 10 does not ship.

  python scripts/gen_lib.py

Writes into lib/HeizkreisLite.pretty:

- USB_C_Receptacle_HRO_TYPE-C-31-M-12.kicad_mod: KiCad's footprint of the same name with the silkscreen lines that
  run onto the board edge removed and KiCad's GCT USB4105 STEP as a stand-in model.
- ESP32-C3-WROOM-02.kicad_mod: KiCad's RF_Module footprint with the exposed pad's thermal vias thinned out to a
  1.1 mm grid and drilled 0.3 mm, the silkscreen over the antenna removed (the board is cut away there) and a
  new pin-1 triangle next to pad 1, KiCad's model.

- JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical.kicad_mod: KiCad's footprint of the same name (2.5 mm pitch, 0.95 mm
  holes, which fits the hanxia HX-XH2.54-3PZZ drawing's 0.9 +0.1 mm) with the courtyard cut back along the row and
  the pin-1 mark outside the outline removed, KiCad's model.

The TS-1187A buttons use KiCad's Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A with the STEP from
lib/3dmodels/make_switch_ts1187a.py.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
LIB = os.path.join(HW, "lib", "HeizkreisLite.pretty")
KICAD3D = "${KICAD10_3DMODEL_DIR}"
KICAD_FP = r"C:\Program Files\KiCad\10.0\share\kicad\footprints"


def usb_c():
    """KiCad's HRO TYPE-C-31-M-12 footprint without the silkscreen past y = 3.5 (the front face sits on the board edge
    at y = 3.65) and with a stand-in model of the same body."""
    import sys
    sys.path.insert(0, HERE)
    from sexp import parse, dump, child
    name = "USB_C_Receptacle_HRO_TYPE-C-31-M-12"
    node = parse(open(os.path.join(KICAD_FP, "Connector_USB.pretty", name + ".kicad_mod"), encoding="utf-8").read())
    keep = []
    for c in node:
        if isinstance(c, list) and c and c[0] == "fp_line" and child(c, "layer")[1] == "F.SilkS":
            ys = [float(child(c, k)[2]) for k in ("start", "end")]
            if max(ys) > 3.5:
                continue
        if isinstance(c, list) and c and c[0] == "model":
            continue
        keep.append(c)
    text = dump(keep) + "\n"
    model_ = ('\t(model "%s/Connector_USB.3dshapes/USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.step" '
              '(offset (xyz 0 0.365 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n' % KICAD3D)
    i = text.rstrip().rfind(")")
    return name, text[:i] + model_ + ")\n"


def wroom02():
    """KiCad's ESP32-C3-WROOM-02 with the thermal vias in the exposed pad thinned out to a 1.1 mm grid and drilled
    0.3 mm (KiCad draws twelve 0.2 mm vias; JLCPCB's standard minimum is 0.3 mm)."""
    import math
    import sys
    sys.path.insert(0, HERE)
    from sexp import parse, dump, child
    name = "ESP32-C3-WROOM-02"
    node = parse(open(os.path.join(KICAD_FP, "RF_Module.pretty", name + ".kicad_mod"), encoding="utf-8").read())
    keep, kept, dropped = [], [], 0
    for c in node:
        if isinstance(c, list) and c and c[0] == "pad" and len(c) > 2 and str(c[2]) == "thru_hole":
            at = child(c, "at")
            x, y = float(at[1]), float(at[2])
            if any(math.hypot(x - a, y - b) < 1.0 for a, b in kept):
                continue
            kept.append((x, y))
            child(c, "drill")[1] = 0.3
        # silkscreen over the antenna (footprint y < -6.6): the board is cut away there (NOTCH in
        # heizkreis_lite_board.py), so the antenna outline and the pin-1 triangle at its corner go
        if isinstance(c, list) and c and c[0] in ("fp_line", "fp_poly", "fp_rect") and child(c, "layer")[1] == "F.SilkS":
            pts = child(c, "pts")[1:] if c[0] == "fp_poly" else [child(c, "start"), child(c, "end")]
            if min(float(q[2]) for q in pts) < -6.6:
                dropped += 1
                continue
        keep.append(c)
    if dropped != 4:
        raise SystemExit("ESP32-C3-WROOM-02: expected 4 silkscreen items over the antenna, found %d" % dropped)
    text = dump(keep) + "\n"
    # new pin-1 triangle outside pad 1 (3V3, at -8.75, -6.0), pointing at it
    mark = ('\t(fp_poly (pts (xy -9.8 -6) (xy -10.4 -6.35) (xy -10.4 -5.65)) (stroke (width 0.15) (type solid)) '
            '(fill yes) (layer "F.SilkS"))\n')
    i = text.rstrip().rfind(")")
    return name, text[:i] + mark + ")\n"


def jst_xh3():
    """KiCad's JST XH B3B-XH-A vertical header with the courtyard cut back to the body plus 0.25 mm along the row
    (-2.7 to 7.7): the headers stand 10.5 mm apart, and KiCad's courtyard (10.9 mm long) would overlap."""
    import sys
    sys.path.insert(0, HERE)
    from sexp import parse, dump, child
    name = "JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical"
    node = parse(open(os.path.join(KICAD_FP, "Connector_JST.pretty", name + ".kicad_mod"), encoding="utf-8").read())
    done = 0
    for c in node:
        if isinstance(c, list) and c and c[0] == "fp_rect" and child(c, "layer")[1] == "F.CrtYd":
            child(c, "start")[1], child(c, "end")[1] = -2.7, 7.7
            done += 1
    if done != 1:
        raise SystemExit("JST XH courtyard not found")
    # the L-shaped pin-1 mark outside the outline would touch the next header's outline; the triangle inside the
    # outline, the square pad 1 and the board's pin names mark pin 1
    keep = [c for c in node if not (isinstance(c, list) and c and c[0] == "fp_line" and
                                    child(c, "layer")[1] == "F.SilkS" and
                                    min(float(child(c, "start")[1]), float(child(c, "end")[1])) < -2.6)]
    if len(node) - len(keep) != 2:
        raise SystemExit("JST XH pin-1 mark not found")
    return name, dump(keep) + "\n"


def main():
    os.makedirs(LIB, exist_ok=True)
    for name, text in [jst_xh3(), usb_c(), wroom02()]:
        path = os.path.join(LIB, name + ".kicad_mod")
        open(path, "w", encoding="utf-8").write(text)
        print("wrote", path)


if __name__ == "__main__":
    main()
