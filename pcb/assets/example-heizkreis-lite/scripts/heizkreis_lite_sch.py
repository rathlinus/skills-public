"""Generate the heizkreis lite schematic, project file, design rules and library tables.

  python scripts/heizkreis_lite_sch.py

Writes heizkreis-lite.kicad_sch (root) with two sheets (sensors, mcu), heizkreis-lite.kicad_pro, heizkreis-lite.kicad_dru,
fp-lib-table, sym-lib-table and lib/HeizkreisLite.kicad_sym.  The connectivity below is the design.  The sensor
section is wired like the main board (../hardware/scripts/heizkreis_sch.py) without its PTCs; the module is an
ESP32-C3-WROOM-02 (Wi-Fi only, native USB), and the board runs from USB-C 5 V through an AMS1117-3.3.  Nets used on
more than one sheet become global labels.
"""
import copy
import json
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import schlib as G  # noqa: E402
import gen_project  # noqa: E402

PROJECT = "heizkreis-lite"
G.PROJECT = PROJECT
G.PROJLIB = "HeizkreisLite"
G.REV = "C"
G.NOT_IN_BOM = ("#", "TP", "H")
G.NS = uuid.UUID("8a41f0d2-3b7c-4e19-a6d5-2c9e07b4f851")
G.ROOT_UUID = G.uid("heizkreis-lite-root")
SHEETS = ["sensors", "mcu"]
G.SHEET_UUID = {s: G.uid("sheet-" + s) for s in SHEETS}
G.POWER_NETS = {"GND": ("power", "GND"), "+3V3": ("power", "+3V3"), "VBUS": ("power", "VBUS")}

R_FP = "Resistor_SMD:R_0603_1608Metric"
C_FP = "Capacitor_SMD:C_0603_1608Metric"
TANT_FP = "Capacitor_Tantalum_SMD:CP_EIA-3528-21_Kemet-B"
LED_FP = "LED_SMD:LED_0805_2012Metric"
LIB = "HeizkreisLite:"

PARTS = {}


def P(ref, lib, sym, value, fp, lcsc, sheet, conn, rot=0):
    assert ref not in PARTS, ref
    PARTS[ref] = dict(ref=ref, lib=lib, sym=sym, value=value, fp=fp, lcsc=lcsc, sheet=sheet, conn=conn, rot=rot,
                      extra={})


def R(ref, value, lcsc, sheet, p1, p2):
    P(ref, "Device", "R", value, R_FP, lcsc, sheet, {"1": p1, "2": p2}, rot=90)


def C(ref, value, lcsc, sheet, p1, p2, fp=C_FP):
    P(ref, "Device", "C", value, fp, lcsc, sheet, {"1": p1, "2": p2}, rot=90)


def CP(ref, value, lcsc, sheet, plus, minus):
    """polarised (tantalum) capacitor: pin 1 = +"""
    P(ref, "Device", "C_Polarized", value, TANT_FP, lcsc, sheet, {"1": plus, "2": minus})


def LED(ref, lcsc, sheet, a, k):
    P(ref, "Device", "LED", "green", LED_FP, lcsc, sheet, {"1": k, "2": a})


# LCSC numbers (checked with scripts/checks/jlc_parts.py, stock in fab/jlc_parts/summary.json).  Every resistor and
# capacitor is a JLCPCB Basic part.
L_R10K, L_R4K7, L_R33, L_R5K1, L_R470 = "C25804", "C23162", "C23140", "C23186", "C23179"
L_C100N, L_C1U, L_C10U, L_C10U25 = "C14663", "C15849", "C19702", "C15850"
# AMS1117 datasheet (Stability): "22 uF solid tantalum on the output will ensure stability for all operating
# conditions".  The cheapest Basic part that meets it is one 100 uF 6.3 V case B tantalum (Kyocera AVX
# TAJB107K006RNJ); the input gets a 10 uF 25 V ceramic.
L_TANT100U = "C16133"
L_LED = "C2297"           # KT-0805G green 0805
# USB ESD array: SRV05-4 (hongjiacheng, C7420376), a JLCPCB "preferred extended" part (no feeder fee): IEC 61000-4-2
# +-30 kV contact, 1 pF per line, 4 A 8/20 us.  USB_ESD = "USBLC6" goes back to the UMW USBLC6-2SC6 (C2687116,
# extended, 6 A 8/20 us, $3.09 feeder fee per order); same footprint and pin use.
USB_ESD = "SRV05-4"
# USB-C: DEALON USB-TYPE-C-018 (C2927038), JLCPCB's land pattern is the HRO TYPE-C-31-M-12 one
L_USBC = "C2927038"

# ----------------------------------------------------------------------------- custom symbols
G.IC_SYMBOLS.update({
    # Espressif ESP32-C3-WROOM-02 datasheet v1.7 table 3-1 (datasheets/espressif_esp32-c3-wroom-02_datasheet_en.pdf)
    "ESP32-C3-WROOM-02": ("U", LIB + "ESP32-C3-WROOM-02",
                          "https://www.espressif.com/sites/default/files/documentation/esp32-c3-wroom-02_datasheet_en.pdf",
                          "ESP32-C3 module, Wi-Fi 4, BLE 5, 4 MB flash, PCB antenna",
                          [("1", "3V3", "power_in"), ("2", "EN", "passive"), None,
                           ("18", "IO0", "bidirectional"), ("17", "IO1", "bidirectional"),
                           ("16", "IO2", "bidirectional"), ("15", "IO3", "bidirectional"),
                           ("3", "IO4", "bidirectional"), ("4", "IO5", "bidirectional"),
                           ("5", "IO6", "bidirectional"), ("6", "IO7", "bidirectional"), None,
                           ("9+19", "GND", "power_in")],
                          [("7", "IO8", "bidirectional"), ("8", "IO9/BOOT", "bidirectional"),
                           ("10", "IO10", "bidirectional"), None,
                           ("13", "IO18/USB_D-", "bidirectional"), ("14", "IO19/USB_D+", "bidirectional"), None,
                           ("11", "IO20/RXD", "bidirectional"), ("12", "IO21/TXD", "bidirectional")]),
    # HRO TYPE-C-31-M-12 (USB 2.0, 16 pins), every pin of its own (as on the main board)
    "USB_C_HRO_16P": ("J", LIB + "USB_C_Receptacle_HRO_TYPE-C-31-M-12",
                      "https://www.usb.org/sites/default/files/documents/usb_type-c.zip",
                      "USB 2.0-only 16P Type-C Receptacle connector",
                      [("A4+B9+A9+B4", "VBUS", "passive"), None, ("A5", "CC1", "bidirectional"),
                       ("B5", "CC2", "bidirectional"), None, ("A6+B6", "D+", "bidirectional"),
                       ("A7+B7", "D-", "bidirectional"), None, ("A8", "SBU1", "bidirectional"),
                       ("B8", "SBU2", "bidirectional")],
                      [("A1+A12+B1+B12", "GND", "passive"), None, ("SH", "SHIELD", "passive")]),
})
G.IC_WIDTH.update({"ESP32-C3-WROOM-02": 12.7})

# ----------------------------------------------------------------------------- sensors sheet (as on the main board,
# without the PTCs: a shorted sensor cable pulls 3V3 into the AMS1117's current limit and the board resets)
for n in range(1, 11):
    R("R%d" % (50 + n), "33", L_R33, "sensors", "OWG%d" % n, "OW%d" % n)
    R("R%d" % (60 + n), "4.7k", L_R4K7, "sensors", "+3V3", "OW%d" % n)
    # BAV99 (Nexperia datasheet table 2: pin 1 = A1, pin 2 = K2, pin 3 = K1/A2) as a rail clamp at the terminal:
    # the common node on the bus, diode 1 from GND, diode 2 to 3V3
    P("D%d" % (50 + n), "Diode", "BAV99", "BAV99", "Package_TO_SOT_SMD:SOT-23", "C2500", "sensors",
      {"1": "GND", "2": "+3V3", "3": "OW%d" % n})

# Sensor ports: one vertical JST XH 3-pin header per port (B3B-XH-A pattern, 2.5 mm; hanxia HX-XH2.54-3PZZ, LCSC
# C42391661), pins DQ, GND, 3V3.  Ports 1..20; 1-Wire bus k carries ports 2k-1 and 2k.
# The order is that of the user's DS18B20 cables, which come with an XH plug: seen on the plug's face with the contact
# windows, wires up, yellow (DQ), black (GND), red (VDD) from the left.  JST's XHP drawing has the windows on the face
# opposite the two ribs, and the ribs go into the header's slotted wall, so that face looks at the wall without slots
# and yellow lands on pin 1.
SENSOR_PORTS = {}        # ref -> (port number, bus)
for port in range(1, 21):
    bus = (port + 1) // 2
    r = "J%d" % (10 + port)
    P(r, "Connector_Generic", "Conn_01x03", "XH 3P", LIB + "JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical", "C42391661", "sensors",
      {"1": "OW%d" % bus, "2": "GND", "3": "+3V3"})
    SENSOR_PORTS[r] = (port, bus)
PORT_ROLES = ((1, "DQ"), (2, "GND"), (3, "3V3"))

# ----------------------------------------------------------------------------- mcu sheet
# USB-C, 5.1k CC pull-downs (UFP, default USB power), ESD array on D+/D-
P("J1", G.PROJLIB, "USB_C_HRO_16P", "USB-TYPE-C-018", LIB + "USB_C_Receptacle_HRO_TYPE-C-31-M-12", L_USBC,
  "mcu", {"A4": "VBUS", "B9": "VBUS", "A9": "VBUS", "B4": "VBUS", "A5": "CC1", "B5": "CC2", "A6": "USB_DP",
          "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN", "A8": "NC", "B8": "NC", "A1": "GND", "A12": "GND",
          "B1": "GND", "B12": "GND", "SH": "GND"})
R("R1", "5.1k", L_R5K1, "mcu", "CC1", "GND")
R("R2", "5.1k", L_R5K1, "mcu", "CC2", "GND")
if USB_ESD == "SRV05-4":
    # hongjiacheng SRV05-4 datasheet: pins 1, 3, 4, 6 I/O, 5 VCC, 2 GND.  D+ on channels 1 and 6, D- on 3 and 4:
    # on the board the line runs straight under the part from one pad to the opposite one (flow-through).
    P("U3", "Power_Protection", "SRV05-4", "SRV05-4", "Package_TO_SOT_SMD:SOT-23-6", "C7420376", "mcu",
      {"1": "USB_DP", "6": "USB_DP", "3": "USB_DN", "4": "USB_DN", "2": "GND", "5": "VBUS"})
else:
    P("U3", "Power_Protection", "USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6", "C2687116", "mcu",
      {"1": "USB_DP", "6": "USB_DP", "3": "USB_DN", "4": "USB_DN", "2": "GND", "5": "VBUS"})
C("C5", "100n", L_C100N, "mcu", "VBUS", "GND")
# 3.3 V: AMS1117-3.3 (AMS datasheet: 1 GND, 2 VOUT and tab, 3 VIN), no diode in front of it
C("C1", "10u 25V", L_C10U25, "mcu", "VBUS", "GND", fp="Capacitor_SMD:C_0805_2012Metric")
P("U2", "Regulator_Linear", "AMS1117-3.3", "AMS1117-3.3", "Package_TO_SOT_SMD:SOT-223-3_TabPin2", "C6186", "mcu",
  {"1": "GND", "2": "+3V3", "3": "VBUS"})
CP("C2", "100u 6.3V", L_TANT100U, "mcu", "+3V3", "GND")
# ESP32-C3-WROOM-02: 1-Wire buses on GPIO 0-2, 4-8, 10 and 20 (GPIO2 and GPIO8 are strapping pins that must read 1
# at reset: the bus pull-ups do that), BOOT on GPIO9, USB on GPIO18/19, TX test pad on GPIO21.  The status LED sits
# on GPIO3 (pin 15, next to USB D+): a bus there could not keep 1 mm from the USB pair.
BUS_GPIO = {1: "IO0", 2: "IO1", 3: "IO2", 4: "IO20", 5: "IO10", 6: "IO8", 7: "IO7", 8: "IO6", 9: "IO5", 10: "IO4"}
PIN_OF = {"IO0": "18", "IO1": "17", "IO2": "16", "IO20": "11", "IO4": "3", "IO5": "4", "IO6": "5", "IO7": "6",
          "IO8": "7", "IO10": "10"}
ESP = {"1": "+3V3", "2": "EN", "8": "BOOT", "9": "GND", "19": "GND", "13": "USB_DN", "14": "USB_DP",
       "15": "STAT_LED", "12": "TXD0"}
for bus, gpio in BUS_GPIO.items():
    ESP[PIN_OF[gpio]] = "OWG%d" % bus
P("U1", G.PROJLIB, "ESP32-C3-WROOM-02", "ESP32-C3-WROOM-02-N4", LIB + "ESP32-C3-WROOM-02", "C2934560", "mcu", ESP)
C("C6", "10u", L_C10U, "mcu", "+3V3", "GND")
C("C7", "100n", L_C100N, "mcu", "+3V3", "GND")
R("R3", "10k", L_R10K, "mcu", "+3V3", "EN")
C("C8", "1u", L_C1U, "mcu", "EN", "GND")
R("R4", "10k", L_R10K, "mcu", "+3V3", "BOOT")                    # GPIO9 strap: 1 = boot from flash
# XKB TS-1187A-B-A-B, 5.1 x 5.1 x 1.5 mm: A-B and C-D are connected inside; the footprint numbers the A/B row "1"
# and the C/D row "2"
TS1187 = "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A"
P("SW1", "Switch", "SW_Push", "RESET", TS1187, "C318884", "mcu", {"1": "EN", "2": "GND"})
P("SW2", "Switch", "SW_Push", "BOOT", TS1187, "C318884", "mcu", {"1": "BOOT", "2": "GND"})
# LEDs: KT-0805G, about 1 mA at 2.4 V (datasheet curve), 2.6-3.1 V at 5 mA: 470R from 3.3 V gives 1-2 mA
R("R6", "470", L_R470, "mcu", "+3V3", "PWR_A")
LED("D1", L_LED, "mcu", "PWR_A", "GND")
R("R7", "470", L_R470, "mcu", "STAT_LED", "STAT_A")              # status LED on GPIO3, active high
LED("D2", L_LED, "mcu", "STAT_A", "GND")
TP_FP = "TestPoint:TestPoint_Pad_D1.5mm"
TEST_PADS = (("+3V3", "3V3"), ("GND", "GND"), ("TXD0", "TX"), ("VBUS", "5V"))
for i, (net, label) in enumerate(TEST_PADS):
    P("TP%d" % (i + 1), "Connector", "TestPoint", label, TP_FP, "", "mcu", {"1": net})
for i in range(1, 5):
    P("H%d" % i, "Mechanical", "MountingHole", "M3", "MountingHole:MountingHole_3.2mm_M3", "", "mcu", {})
for i, net in enumerate(("GND", "VBUS")):          # +3V3 is driven by U2
    P("#FLG%d" % (i + 1), "power", "PWR_FLAG", "PWR_FLAG", "", None, "mcu", {"1": net})

# ----------------------------------------------------------------------------- MPN per part from the JLC answers
for p in PARTS.values():
    if p["ref"].startswith("#"):
        continue
    if p["lcsc"]:
        d = json.load(open(os.path.join(HW, "fab", "jlc_parts", p["lcsc"] + ".json"), encoding="utf-8"))
        p["extra"]["MPN"] = d.get("componentModelEn") or d.get("mpn") or ""
        if not p["extra"]["MPN"]:
            raise SystemExit("no MPN for %s (%s)" % (p["ref"], p["lcsc"]))
    else:
        p["extra"]["MPN"] = "n/a"

# nets on more than one sheet become global labels
_sheets_of = {}
for p in PARTS.values():
    for net in p["conn"].values():
        if net != "NC" and net not in G.POWER_NETS:
            _sheets_of.setdefault(net, set()).add(p["sheet"])
G.GLOBAL_NETS = {n for n, s in _sheets_of.items() if len(s) > 1}

NOTES = {
    "sensors": "Sensors: 10 1-Wire buses, 2 ports each, 33R series, 4.7k pull-up, BAV99 clamp to GND and 3V3; sensor "
               "3V3 straight from the 3V3 rail.",
    "mcu": "USB-C 5 V in (5.1k CC pull-downs, ESD array on D+/D-), AMS1117-3.3 with ceramic input and tantalum "
           "output capacitor, ESP32-C3-WROOM-02, RESET and BOOT buttons, power and status LEDs, test pads.",
}


def schematic():
    out = {}
    for name in SHEETS:
        sh = G.Sheet(name)
        parts = [p for p in PARTS.values() if p["sheet"] == name]
        sh.flow(parts, xmax=400.0)
        extra = ('\t(text "%s" (exclude_from_sim no) (at 22.86 20.32 0) (effects (font (size 2 2)) (justify left bottom)) '
                 '(uuid "%s"))\n' % (NOTES[name], G.uid("note/" + name)))
        out[name] = sh.render(G.title_block("heizkreis lite - " + name), extra).replace('(paper "A4")', '(paper "A3")')
    root = G.Sheet("root")
    items = []
    x, y = 38.1, 40.64
    for i, name in enumerate(SHEETS):
        items.append(
            '(sheet (at %s %s) (size 50.8 25.4) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) '
            '(fields_autoplaced yes) (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000)) (uuid "%s") '
            '(property "Sheetname" "%s" (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left bottom))) '
            '(property "Sheetfile" "%s.kicad_sch" (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left top))) '
            '(instances (project "%s" (path "/%s" (page "%d")))))'
            % (G.fmt(x), G.fmt(y), G.SHEET_UUID[name], name, G.fmt(x), G.fmt(y - 0.7), name, G.fmt(x),
               G.fmt(y + 25.4 + 0.6), PROJECT, G.ROOT_UUID, i + 2))
        x += 76.2
    items.append('(text "heizkreis lite rev C: ESP32-C3 with 20 DS18B20 inputs (JST XH) on 10 1-Wire buses, USB-C 5 V, '
                 'bare board with four M3 holes." '
                 '(exclude_from_sim no) (at 38.1 100 0) (effects (font (size 1.5 1.5)) (justify left bottom)) (uuid "%s"))'
                 % G.uid("root-note"))
    root.items = items
    out[PROJECT] = root.render(G.title_block("heizkreis lite"))
    return out


def project():
    pro = copy.deepcopy(gen_project.pro)
    pro["meta"]["filename"] = PROJECT + ".kicad_pro"
    nc = gen_project.netclass
    pro["net_settings"]["classes"] = [
        nc("Default", 0.25, 0.2, 2147483647),
        nc("POWER", 0.5, 0.2, -1),
        nc("USB", 0.25, 0.2, -1),
        nc("ONEWIRE", 0.25, 0.2, -1),
    ]
    power = ["+3V3", "VBUS"]
    onewire = ["OWG*", "OW*", "/sensors/OW*", "/sensors/OWG*", "/mcu/OWG*"]
    pro["net_settings"]["netclass_patterns"] = (
        [{"netclass": "POWER", "pattern": p} for p in power]
        + [{"netclass": "ONEWIRE", "pattern": p} for p in onewire]
        + [{"netclass": "USB", "pattern": p} for p in ("USB_DP", "USB_DN", "/mcu/USB_DP", "/mcu/USB_DN")])
    pro["board"]["design_settings"]["track_widths"] = [0.0, 0.25, 0.3, 0.4, 0.5, 0.8]
    # JLCPCB's capabilities for 2-layer boards (jlcpcb.com/capabilities/pcb-capabilities, read 2026-12-13): track and
    # spacing 0.10 mm, via 0.3/0.6 mm, plated hole to track 0.28 mm, pad hole to hole 0.45 mm, copper to a routed
    # edge 0.2 mm, silkscreen text 1.0 mm high with 0.15 mm lines, silkscreen to pad 0.15 mm.  The rules here are
    # at least as strict (heizkreis_lite_fab.py checks the silkscreen line widths, which KiCad has no rule for).
    pro["board"]["design_settings"]["rules"].update({
        "min_clearance": 0.15, "min_track_width": 0.15, "min_hole_clearance": 0.3, "min_hole_to_hole": 0.5,
        "min_copper_edge_clearance": 0.3, "min_via_diameter": 0.6, "min_through_hole_diameter": 0.3,
        "min_via_annular_width": 0.15, "min_text_height": 1.0, "min_text_thickness": 0.15,
        "min_silk_clearance": 0.15})
    return pro


DRU = '''(version 1)

# heizkreis lite design rules.  No mains on this board: only the JLCPCB 2-layer limits from heizkreis-lite.kicad_pro,
# one rule that keeps the 1-Wire tracks away from the USB data pair and one for JLCPCB's ring around plated holes.

# JLCPCB: annular ring of a plated component hole 0.18 mm at least, 0.25 mm recommended (vias and the
# module's 0.3 mm thermal vias: 0.15 mm, project rule).
(rule "pth_annular_ring"
    (condition "A.Type == 'pad' && A.isPlated() && A.Hole_Size_X > 0.4mm")
    (constraint annular_width (min 0.2mm)))

# 1-Wire tracks and vias at least 1 mm from the USB D+/D- tracks, outside the ESP32 module's courtyard.
(rule "onewire_usb_distance"
    (condition "A.NetClass == 'ONEWIRE' && B.NetClass == 'USB' && A.Type != 'pad' && B.Type != 'pad' && !A.intersectsCourtyard('U1') && !B.intersectsCourtyard('U1')")
    (constraint clearance (min 1.0mm)))
'''


def main():
    files = schematic()
    for name, text in files.items():
        open(os.path.join(HW, name + ".kicad_sch"), "w", encoding="utf-8").write(text)
    print("wrote %d sheets, %d parts" % (len(files), len([r for r in PARTS if not r.startswith("#")])))
    json.dump(project(), open(os.path.join(HW, PROJECT + ".kicad_pro"), "w", encoding="utf-8"), indent=2)
    open(os.path.join(HW, PROJECT + ".kicad_dru"), "w", encoding="utf-8").write(DRU)
    open(os.path.join(HW, "fp-lib-table"), "w", encoding="utf-8").write(
        '(fp_lib_table\n\t(version 7)\n\t(lib (name "HeizkreisLite") (type "KiCad") (uri "${KIPRJMOD}/lib/HeizkreisLite.pretty") '
        '(options "") (descr "heizkreis lite project footprints"))\n)\n')
    open(os.path.join(HW, "sym-lib-table"), "w", encoding="utf-8").write(
        '(sym_lib_table\n\t(version 7)\n\t(lib (name "HeizkreisLite") (type "KiCad") (uri "${KIPRJMOD}/lib/HeizkreisLite.kicad_sym") '
        '(options "") (descr "heizkreis lite project symbols"))\n)\n')
    G.write_project_lib(os.path.join(HW, "lib", "HeizkreisLite.kicad_sym"), list(G.IC_SYMBOLS))


if __name__ == "__main__":
    main()
