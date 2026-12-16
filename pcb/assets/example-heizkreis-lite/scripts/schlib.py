"""Schematic writer used by heizkreis_sch.py: KiCad symbol handling, a shelf-packing sheet layout and the
"wire stub plus label" connection style (every pin gets a short wire and a label or power symbol at its end).

Adapted from the teelicht project's gen_sch.py.  The project script sets PROJECT, PROJLIB, NS, ROOT_UUID,
SHEET_UUID, POWER_NETS, GLOBAL_NETS, IC_SYMBOLS and REV before it builds sheets.
"""
import copy
import datetime
import os
import uuid

from sexp import Str, parse, dump, find_block, children, child

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
KICAD_SYM = r"C:\Program Files\KiCad\10.0\share\kicad\symbols"
PROJECT = "project"
PROJLIB = "Project"
REV = "A"
TODAY = datetime.date.today().isoformat()
NS = uuid.UUID("00000000-0000-0000-0000-000000000000")
IC_WIDTH = {}
NOT_IN_BOM = ("#",)          # reference prefixes written with (in_bom no)


def uid(key):
    return str(uuid.uuid5(NS, key))


ROOT_UUID = None
SHEET_UUID = {}
POWER_NETS = {"GND": ("power", "GND")}
GLOBAL_NETS = set()

# ----------------------------------------------------------------------------- symbol library handling
_libcache = {}


def lib_text(lib):
    if lib not in _libcache:
        path = os.path.join(KICAD_SYM, lib + ".kicad_sym")
        _libcache[lib] = open(path, encoding="utf-8").read()
    return _libcache[lib]


def raw_symbol(lib, name):
    return parse(find_block(lib_text(lib), "symbol", name))


def flatten(lib, name):
    """Return (node, pins) for lib:name with derived symbols flattened the way KiCad does."""
    node = raw_symbol(lib, name)
    ext = child(node, "extends")
    if ext:
        parent = raw_symbol(lib, ext[1])
        new = copy.deepcopy(parent)
        pname = parent[1]
        # top level flags from the derived symbol override the parent's
        for c in node[2:]:
            if not isinstance(c, list) or c[0] in ("extends", "property", "symbol"):
                continue
            existing = child(new, c[0])
            if existing:
                new[new.index(existing)] = copy.deepcopy(c)
            else:
                new.insert(2, copy.deepcopy(c))
        # properties: derived replaces same-named, others appended after last property
        for prop in children(node, "property"):
            match = [q for q in children(new, "property") if q[1] == prop[1]]
            if match:
                new[new.index(match[0])] = copy.deepcopy(prop)
            else:
                last = children(new, "property")[-1]
                new.insert(new.index(last) + 1, copy.deepcopy(prop))
        # rename sub units
        for sub in children(new, "symbol"):
            if sub[1].startswith(pname + "_"):
                sub[1] = Str(name + sub[1][len(pname):])
        node = new
    node[1] = Str(lib + ":" + name)
    pins = []
    for sub in children(node, "symbol"):
        for pin in children(sub, "pin"):
            at = child(pin, "at")
            pins.append(dict(type=pin[1], x=float(at[1]), y=float(at[2]), angle=int(float(at[3])),
                             length=float(child(pin, "length")[1]),
                             name=str(child(pin, "name")[1]), number=str(child(pin, "number")[1])))
    return node, pins


def power_symbol(lib, name, netname):
    """Project power symbol derived from power:VBUS with a new name."""
    node, pins = flatten("power", "VBUS")
    node[1] = Str(lib + ":" + name)
    for prop in children(node, "property"):
        if prop[1] == "Value":
            prop[2] = Str(netname)
    for sub in children(node, "symbol"):
        sub[1] = Str(sub[1].replace("VBUS", name))
        for pin in children(sub, "pin"):
            child(pin, "name")[1] = Str(netname)
    for p in pins:
        p["name"] = netname
    return node, pins


IC_SYMBOLS = {}   # name -> (reference, footprint, datasheet, description, left pins, right pins)


def ic_symbol(lib, name):
    """Build a rectangle symbol with pins on the left and right from IC_SYMBOLS."""
    ref, fp, ds, desc, left, right = IC_SYMBOLS[name]
    rows = max(len(left), len(right))
    width = IC_WIDTH.get(name, 10.16)
    top = (rows - 1) * 2.54 / 2
    top = round(round(top / 2.54) * 2.54, 4)
    pin_txt = []
    for side, pins in ((-1, left), (1, right)):
        for i, p in enumerate(pins):
            if p is None:
                continue
            nums, pname, ptype = p
            x = side * (width + 5.08)
            y = top - i * 2.54
            angle = 0 if side < 0 else 180
            # "1+2+11": stacked pins at one position, the first visible, the others hidden and passive
            for k, num in enumerate(nums.split("+")):
                pin_txt.append('(pin %s line (at %s %s %d) (length 5.08)%s (name "%s" (effects (font (size 1.27 1.27)))) '
                               '(number "%s" (effects (font (size 1.27 1.27)))))'
                               % (ptype if k == 0 else "passive", fmt(x), fmt(y), angle,
                                  "" if k == 0 else " (hide yes)", pname, num))
    h_top = top + 2.54
    h_bot = top - rows * 2.54
    text = ('(symbol "%s:%s" (exclude_from_sim no) (in_bom yes) (on_board yes) '
            '(property "Reference" "%s" (at %s %s 0) (effects (font (size 1.27 1.27)))) '
            '(property "Value" "%s" (at %s %s 0) (effects (font (size 1.27 1.27)))) '
            '(property "Footprint" "%s" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes))) '
            '(property "Datasheet" "%s" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes))) '
            '(property "Description" "%s" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes))) '
            '(symbol "%s_0_1" (rectangle (start %s %s) (end %s %s) (stroke (width 0.254) (type default)) '
            '(fill (type background)))) '
            '(symbol "%s_1_1" %s))'
            % (lib, name, ref, fmt(-width), fmt(h_top + 1.27), name, fmt(-width), fmt(h_bot - 1.27), fp, ds, desc,
               name, fmt(-width), fmt(h_top), fmt(width), fmt(h_bot), name, " ".join(pin_txt)))
    node = parse(text)
    pins = []
    for sub in children(node, "symbol"):
        for pin in children(sub, "pin"):
            at = child(pin, "at")
            pins.append(dict(type=pin[1], x=float(at[1]), y=float(at[2]), angle=int(float(at[3])),
                             length=float(child(pin, "length")[1]),
                             name=str(child(pin, "name")[1]), number=str(child(pin, "number")[1])))
    return node, pins


_symcache = {}


def get_symbol(lib, name):
    key = lib + ":" + name
    if key not in _symcache:
        if lib == PROJLIB and name in IC_SYMBOLS:
            _symcache[key] = ic_symbol(lib, name)
        elif lib == PROJLIB:
            _symcache[key] = power_symbol(lib, name, name)
        else:
            _symcache[key] = flatten(lib, name)
    return _symcache[key]


# ----------------------------------------------------------------------------- geometry
def xform(x, y, rot):
    if rot == 0:
        return x, -y
    if rot == 90:
        return -y, -x
    if rot == 180:
        return -x, y
    if rot == 270:
        return y, x
    raise ValueError(rot)


def outward(angle, rot):
    """Unit vector (schematic coords) pointing away from the symbol body at a pin."""
    dx, dy = {0: (-1, 0), 180: (1, 0), 90: (0, -1), 270: (0, 1)}[angle]  # lib coords
    return xform(dx, dy, rot)


def fmt(v):
    v = round(v, 4)
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


STUB = 2.54
PWR_COUNTER = 0  # power symbol references are numbered globally across all sheets


class Sheet:
    def __init__(self, name):
        self.name = name
        self.items = []
        self.libsyms = {}
        self.path = "/" + ROOT_UUID + ("" if name == "root" else "/" + SHEET_UUID[name])
        self.bbox = None

    def add_libsym(self, lib, name):
        key = lib + ":" + name
        if key not in self.libsyms:
            self.libsyms[key] = get_symbol(lib, name)[0]
        return get_symbol(lib, name)

    def wire(self, x1, y1, x2, y2, key):
        self.items.append('(wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid "%s"))'
                          % (fmt(x1), fmt(y1), fmt(x2), fmt(y2), uid(key)))

    def label(self, name, x, y, direction, key):
        # direction: unit vector the stub points along (label sits at its far end)
        angle = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}[direction]
        if name in GLOBAL_NETS:
            just = "left" if angle in (0, 90) else "right"
            self.items.append(
                '(global_label "%s" (shape bidirectional) (at %s %s %d) (fields_autoplaced yes) '
                '(effects (font (size 1.27 1.27)) (justify %s)) (uuid "%s") '
                '(property "Intersheetrefs" "${INTERSHEET_REFS}" (at %s %s 0) '
                '(effects (font (size 1.27 1.27)) (hide yes))))'
                % (name, fmt(x), fmt(y), angle, just, uid(key), fmt(x), fmt(y)))
        else:
            just = "left bottom" if angle in (0, 90) else "right bottom"
            self.items.append('(label "%s" (at %s %s %d) (effects (font (size 1.27 1.27)) (justify %s)) (uuid "%s"))'
                              % (name, fmt(x), fmt(y), angle, just, uid(key)))

    def power(self, net, x, y, direction, key):
        lib, sym = POWER_NETS[net]
        is_gnd = net == "GND"
        if is_gnd:
            rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[direction]
        else:
            rot = {(0, -1): 0, (0, 1): 180, (-1, 0): 90, (1, 0): 270}[direction]
        global PWR_COUNTER
        PWR_COUNTER += 1
        ref = "#PWR%03d" % PWR_COUNTER
        self.symbol(ref, lib, sym, net, "", None, x, y, rot, key, fields_visible=("Value",))

    def no_connect(self, x, y, key):
        self.items.append('(no_connect (at %s %s) (uuid "%s"))' % (fmt(x), fmt(y), uid(key)))

    def symbol(self, ref, lib, sym, value, fp, lcsc, x, y, rot, key, fields_visible=("Reference", "Value"), extra=None):
        node, pins = self.add_libsym(lib, sym)
        props = []
        libprops = {p[1]: p for p in children(node, "property")}
        # bounding box of pins for placing texts
        xs = [xform(p["x"], p["y"], rot)[0] for p in pins] or [0]
        ys = [xform(p["x"], p["y"], rot)[1] for p in pins] or [0]
        bx = (min(xs) + max(xs)) / 2
        top = min(ys)
        bot = max(ys)
        pos = {"Reference": (x + bx + 1.27, y + top - 1.27), "Value": (x + bx + 1.27, y + bot + 1.27)}
        if lib in ("power", PROJLIB):
            d = 3.81 if sym != "GND" else -3.81
            if rot == 0:
                pos["Value"] = (x, y - d)
            elif rot == 180:
                pos["Value"] = (x, y + d)
            elif rot == 90:
                pos["Value"] = (x - d, y)
            else:
                pos["Value"] = (x + d, y)
        values = {"Reference": ref, "Value": value, "Footprint": fp or "",
                  "Datasheet": str(libprops["Datasheet"][2]) if "Datasheet" in libprops else "",
                  "Description": str(libprops["Description"][2]) if "Description" in libprops else ""}
        if lcsc is not None:
            values["LCSC"] = lcsc
        if extra:
            values.update(extra)
        for name, val in values.items():
            px, py = pos.get(name, (x, y))
            hide = "" if name in fields_visible else " (hide yes)"
            just = "" if lib in ("power", PROJLIB) else " (justify left)"
            props.append('(property "%s" "%s" (at %s %s 0) (effects (font (size 1.27 1.27))%s%s))'
                         % (name, val.replace('"', '\\"'), fmt(px), fmt(py), just, hide))
        pinlines = "".join('(pin "%s" (uuid "%s"))' % (p["number"], uid(key + "/pin/" + p["number"] + "/" + str(i)))
                           for i, p in enumerate(pins))
        self.items.append(
            '(symbol (lib_id "%s:%s") (at %s %s %d) (unit 1) (exclude_from_sim no) (in_bom %s) (on_board yes) (dnp no) '
            '(uuid "%s") %s %s (instances (project "%s" (path "%s" (reference "%s") (unit 1)))))'
            % (lib, sym, fmt(x), fmt(y), rot, "no" if ref.startswith(NOT_IN_BOM) else "yes", uid(key), " ".join(props),
               pinlines, PROJECT, self.path, ref))
        return pins

    def place_part(self, part, x, y):
        ref = part["ref"]
        rot = part["rot"]
        pins = self.symbol(ref, part["lib"], part["sym"], part["value"], part["fp"], part["lcsc"],
                           x, y, rot, "sym/" + ref, extra=part["extra"],
                           fields_visible=("Value",) if ref.startswith("#") else ("Reference", "Value"))
        conn = part["conn"]
        # group pins by end point (stacked pins share one stub)
        groups = {}
        for p in pins:
            px, py = xform(p["x"], p["y"], rot)
            ex, ey = round(x + px, 4), round(y + py, 4)
            groups.setdefault((ex, ey), []).append(p)
        for (ex, ey), ps in groups.items():
            nets = {conn.get(p["number"], "NC") for p in ps}
            if len(nets) != 1:
                raise ValueError("%s stacked pins with different nets at %s: %s" % (ref, (ex, ey), nets))
            net = nets.pop()
            p = ps[0]
            if net == "NC":
                self.no_connect(ex, ey, "nc/%s/%s" % (ref, p["number"]))
                continue
            d = outward(p["angle"], rot)
            sx, sy = ex + d[0] * STUB, ey + d[1] * STUB
            self.wire(ex, ey, sx, sy, "stub/%s/%s" % (ref, p["number"]))
            if net in POWER_NETS:
                self.power(net, sx, sy, d, "pwr/%s/%s" % (ref, p["number"]))
            else:
                self.label(net, sx, sy, d, "lbl/%s/%s" % (ref, p["number"]))

    def part_extent(self, part):
        """Half-size (w, h) of the space a part needs incl. stubs and labels."""
        node, pins = get_symbol(part["lib"], part["sym"])
        rot = part["rot"]
        xs, ys = [0], [0]
        for p in pins:
            px, py = xform(p["x"], p["y"], rot)
            d = outward(p["angle"], rot)
            net = part["conn"].get(p["number"], "NC")
            ext = 0 if net == "NC" else STUB + (1.3 * len(net) + 3 if net not in POWER_NETS else 5)
            xs += [px, px + d[0] * ext]
            ys += [py, py + d[1] * ext]
            if d[0] == 0 and net != "NC":  # vertical stub with horizontal text
                xs += [px - 1.3 * len(net) / 2, px + 1.3 * len(net) / 2]
            if d[1] == 0 and net != "NC":
                ys += [py - 3, py + 3]
        return min(xs) - 2.54, max(xs) + 2.54, min(ys) - 5.08, max(ys) + 5.08

    def flow(self, parts, x0=22.86, y0=25.4, xmax=280.0):
        """Shelf packing of parts, left to right, rows top to bottom."""
        x, y = x0, y0
        row_h = 0
        for part in parts:
            l, r, t, b = self.part_extent(part)
            w, h = r - l, b - t
            if x + w > xmax and x > x0:
                x = x0
                y += row_h
                row_h = 0
            cx = snap(x - l)
            cy = snap(y - t)
            self.place_part(part, cx, cy)
            x += w
            row_h = max(row_h, h)
        return y + row_h

    def render(self, title_block, extra_items=""):
        libs = "\n".join(dump(n, 2) for n in self.libsyms.values())
        body = "\n".join("\t" + i for i in self.items)
        sheet_inst = '\t(sheet_instances (path "/" (page "1")))\n' if self.name == "root" else ""
        return ('(kicad_sch\n\t(version 20250114)\n\t(generator "eeschema")\n\t(generator_version "9.0")\n'
                '\t(uuid "%s")\n\t(paper "A4")\n%s\t(lib_symbols\n%s\n\t)\n%s\n%s%s)\n'
                % (ROOT_UUID if self.name == "root" else SHEET_UUID[self.name], title_block, libs, body,
                   extra_items, sheet_inst))


def snap(v, g=2.54):
    return round(round(v / g) * g, 4)


def title_block(page_title):
    return ('\t(title_block\n\t\t(title "%s")\n\t\t(date "%s")\n\t\t(rev "%s")\n\t\t(company "")\n\t)\n'
            % (page_title, TODAY, REV))




def write_project_lib(path, names):
    """Project symbol library with the given project symbols (same content as embedded in the sheets)."""
    nodes = []
    for name in names:
        node = copy.deepcopy(get_symbol(PROJLIB, name)[0])
        node[1] = Str(name)
        for sub in children(node, "symbol"):
            sub[1] = Str(sub[1].split(":")[-1])
        nodes.append(node)
    text = ('(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "kicad_symbol_editor")\n\t(generator_version "10.0")\n'
            + "\n".join(dump(n, 1) for n in nodes) + "\n)\n")
    open(path, "w", encoding="utf-8").write(text)
