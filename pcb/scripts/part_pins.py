"""Pads of one or more parts on a routed board: pad number, pin function, net, position.

Use it when a part was soldered in the wrong place, the wrong way round or bridged,
to see which nets the wrong part touches, and for any "what is on pin N of U3" question.
Reads the .kicad_pcb (what was built). Boards written by a script often carry no pin
names on their pads; then they come from the netlist next to it (board.net), if there is one.

    python part_pins.py board.kicad_pcb U1 [D2 ...]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import parse, children, child  # noqa: E402


def prop(fp, name):
    for p in children(fp, "property"):
        if len(p) > 2 and p[1] == name:
            return p[2]
    for t in children(fp, "fp_text"):  # KiCad 6
        if len(t) > 2 and t[1] == name.lower():
            return t[2]
    return None


def netlist_functions(pcb_path):
    """{(ref, pad): pinfunction} from <stem>.net, or {} if there is none."""
    path = os.path.splitext(pcb_path)[0] + ".net"
    if not os.path.exists(path):
        return {}
    out = {}
    for net in children(child(parse(open(path, encoding="utf-8").read()), "nets"), "net"):
        for node in children(net, "node"):
            fn = child(node, "pinfunction")
            if fn:
                out[(child(node, "ref")[1], child(node, "pin")[1])] = fn[1]
    return out


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    board = parse(open(sys.argv[1], encoding="utf-8").read())
    wanted = sys.argv[2:]
    found = set()
    names = netlist_functions(sys.argv[1])
    for fp in children(board, "footprint"):
        ref = prop(fp, "Reference")
        if ref not in wanted:
            continue
        found.add(ref)
        at = child(fp, "at")
        side = child(fp, "layer")[1]
        print(f"{ref}  {prop(fp, 'Value')}  {fp[1]}  at {at[1]},{at[2]} rot {at[3] if len(at) > 3 else 0}  {side}")
        rows = []
        for pad in children(fp, "pad"):
            net = child(pad, "net")
            fn = child(pad, "pinfunction")
            pat = child(pad, "at")
            rows.append((str(pad[1]), fn[1] if fn else names.get((ref, str(pad[1])), ""), net[-1] if net else "(no net)", pat[1], pat[2]))
        rows.sort(key=lambda r: (len(r[0]), r[0]))
        for num, fn, net, x, y in rows:
            print(f"  pad {num:>3}  {fn:<12} {net:<28} local {x},{y}")
    missing = [r for r in wanted if r not in found]
    if missing:
        sys.exit("not on the board: " + ", ".join(missing))


if __name__ == "__main__":
    main()
