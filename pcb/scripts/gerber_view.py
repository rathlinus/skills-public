"""Render every gerber layer of an order folder or zip to a PNG, to look at what the fab will get.

  python <skill>/scripts/gerber_view.py <folder or .zip with the gerbers and .drl files> <output folder> [px per mm]

Minimal RS-274X rasteriser for KiCad's gerbers (flashes, lines, arcs, regions, LPD/LPC, KiCad's aperture macros)
plus Excellon holes and slots.  Each PNG shows one layer in white, the outline in yellow and the holes as red
rings; back layers are mirrored, so they look like the board turned over.  Per layer it prints the counts, the
extent in gerber coordinates (mm) and any command it did not understand: an empty "unknown" list means the
picture is complete.  Needs Pillow.  This is a second opinion next to KiCad's own render, which draws the board
file and not the files that get uploaded.
"""
import glob, math, os, re, sys, tempfile, zipfile
from PIL import Image, ImageDraw
S = 24  # px/mm
X0, Y0, W, H = -2.0, -2.0, 104.0, 64.0          # window in gerber mm, set from the outline in main()
def P(x, y): return ((x - X0) * S, (Y0 + H - y) * S)
def render(path, drills=()):
    txt = open(path).read()
    img = Image.new("L", (int(W * S), int(H * S)), 0); d = ImageDraw.Draw(img)
    ap = {}; macros = {}
    for m in re.finditer(r"%AM([^*]+)\*(.*?)%", txt, re.S): macros[m.group(1)] = m.group(2)
    for m in re.finditer(r"%ADD(\d+)([A-Za-z0-9_]+),?([^*]*)\*%", txt):
        ap[int(m.group(1))] = (m.group(2), [float(v) for v in m.group(3).split("X") if v] if m.group(3) else [])
    fs = re.search(r"%FSLAX(\d)(\d)Y", txt); div = 10 ** int(fs.group(2))
    assert "%MOMM*%" in txt, "not mm"
    cur = (0, 0); a = None; region = False; pts = []; interp = 1; pol = 255; stats = {"flash": 0, "draw": 0, "region": 0, "unknown": set()}
    body = re.sub(r"%AM.*?%", "", txt, flags=re.S)
    for cmd in re.split(r"\*", body):
        cmd = cmd.replace("%", "").replace("\n", "").replace("\r", "").strip()
        if not cmd: continue
        if cmd.startswith("LP"): pol = 255 if cmd[2] == "D" else 0; continue
        if cmd == "G36": region = True; pts = []; continue
        if cmd == "G37":
            region = False
            if len(pts) > 2: d.polygon([P(*p) for p in pts], fill=pol); stats["region"] += 1
            pts = []; continue
        m = re.fullmatch(r"(?:G54)?D(\d+)", cmd)
        if m and int(m.group(1)) >= 10: a = int(m.group(1)); continue
        if cmd in ("G01", "G1"): interp = 1; continue
        if cmd in ("G02", "G2"): interp = 2; continue
        if cmd in ("G03", "G3"): interp = 3; continue
        m = re.fullmatch(r"(G0?[123])?(?:X(-?\d+))?(?:Y(-?\d+))?(?:I(-?\d+))?(?:J(-?\d+))?D0?([123])", cmd)
        if not m:
            if not re.match(r"G04|G75|G74|G70|G71|MO|FS|TF|TA|TO|TD|AD|M02|IP|OF|LN|SR", cmd): stats["unknown"].add(cmd[:20])
            continue
        if m.group(1): interp = int(m.group(1)[-1])
        x = int(m.group(2)) / div if m.group(2) else cur[0]; y = int(m.group(3)) / div if m.group(3) else cur[1]
        op = int(m.group(6))
        if op == 2:
            if region and len(pts) > 2: d.polygon([P(*p) for p in pts], fill=pol); stats["region"] += 1
            pts = [(x, y)]
        elif op == 1:
            seg = [(x, y)]
            if interp in (2, 3):
                cx, cy = cur[0] + int(m.group(4) or 0) / div, cur[1] + int(m.group(5) or 0) / div
                r = math.hypot(cur[0] - cx, cur[1] - cy); a0 = math.atan2(cur[1] - cy, cur[0] - cx); a1 = math.atan2(y - cy, x - cx)
                if interp == 2 and a1 >= a0: a1 -= 2 * math.pi
                if interp == 3 and a1 <= a0: a1 += 2 * math.pi
                n = max(4, int(abs(a1 - a0) * r * S / 2)); seg = [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(1, n + 1)]
            if region: pts += seg
            else:
                w = ap[a][1][0] if ap[a][1] else 0.1
                allp = [cur] + seg
                d.line([P(*p) for p in allp], fill=pol, width=max(1, round(w * S)))
                for p in allp:
                    q = P(*p); r_ = w * S / 2; d.ellipse([q[0] - r_, q[1] - r_, q[0] + r_, q[1] + r_], fill=pol)
                stats["draw"] += 1
        elif op == 3:
            kind, par = ap[a]; q = P(x, y); stats["flash"] += 1
            if kind == "C": r_ = par[0] * S / 2; d.ellipse([q[0] - r_, q[1] - r_, q[0] + r_, q[1] + r_], fill=pol)
            elif kind in ("R", "O"):
                box = [q[0] - par[0] * S / 2, q[1] - par[1] * S / 2, q[0] + par[0] * S / 2, q[1] + par[1] * S / 2]
                (d.rectangle if kind == "R" else lambda b, fill: d.rounded_rectangle(b, radius=min(par[0], par[1]) * S / 2, fill=fill))(box, fill=pol)
            else:
                # aperture macro: draw from its primitives (KiCad: RoundRect = 4 circles + polygon; FreePoly; Rotated rect)
                body_ = macros.get(kind, ""); done = False
                vals = {i + 1: v for i, v in enumerate(par)}
                def ev(e):
                    e = re.sub(r"\$(\d+)", lambda mm_: repr(vals.get(int(mm_.group(1)), 0.0)), e).replace("x", "*").replace("X", "*")
                    return float(eval(e))
                for prim in body_.split("*"):
                    f = [t for t in prim.strip().split(",") if t != ""]
                    if not f or f[0].startswith("0"): continue
                    try:
                        code = int(f[0])
                        if code == 1:
                            dia, cx, cy = ev(f[2]), ev(f[3]), ev(f[4]); qq = P(x + cx, y + cy); r_ = dia * S / 2
                            d.ellipse([qq[0] - r_, qq[1] - r_, qq[0] + r_, qq[1] + r_], fill=pol); done = True
                        elif code == 4:
                            n = int(ev(f[2])); xy = [ev(t) for t in f[3:3 + 2 * (n + 1)]]; rot_ = math.radians(ev(f[3 + 2 * (n + 1)])) if len(f) > 3 + 2 * (n + 1) else 0
                            pp = [(xy[i] * math.cos(rot_) - xy[i + 1] * math.sin(rot_), xy[i] * math.sin(rot_) + xy[i + 1] * math.cos(rot_)) for i in range(0, len(xy), 2)]
                            d.polygon([P(x + u, y + v) for u, v in pp], fill=pol); done = True
                        elif code in (20, 2):
                            w_, x1, y1, x2, y2 = ev(f[2]), ev(f[3]), ev(f[4]), ev(f[5]), ev(f[6]); rot_ = math.radians(ev(f[7])) if len(f) > 7 else 0
                            R_ = lambda u, v: (u * math.cos(rot_) - v * math.sin(rot_), u * math.sin(rot_) + v * math.cos(rot_))
                            (u1, v1), (u2, v2) = R_(x1, y1), R_(x2, y2); d.line([P(x + u1, y + v1), P(x + u2, y + v2)], fill=pol, width=max(1, round(w_ * S))); done = True
                        elif code == 21:
                            w_, h_, cx, cy = ev(f[2]), ev(f[3]), ev(f[4]), ev(f[5]); rot_ = math.radians(ev(f[6])) if len(f) > 6 else 0
                            cs = [(cx - w_ / 2, cy - h_ / 2), (cx + w_ / 2, cy - h_ / 2), (cx + w_ / 2, cy + h_ / 2), (cx - w_ / 2, cy + h_ / 2)]
                            d.polygon([P(x + u * math.cos(rot_) - v * math.sin(rot_), y + u * math.sin(rot_) + v * math.cos(rot_)) for u, v in cs], fill=pol); done = True
                    except Exception as ex:
                        stats["unknown"].add("macro %s: %s" % (kind, ex))
                if not done: stats["unknown"].add("aperture " + kind)
        cur = (x, y)
    return img, stats
def holes(path):
    out = []; tool = {}; t = None
    for l in open(path):
        l = l.strip()
        m = re.match(r"T(\d+)C([0-9.]+)", l)
        if m: tool[int(m.group(1))] = float(m.group(2)); continue
        m = re.fullmatch(r"T(\d+)", l)
        if m: t = int(m.group(1)); continue
        m = re.match(r"X(-?[0-9.]+)Y(-?[0-9.]+)(?:G85X(-?[0-9.]+)Y(-?[0-9.]+))?", l)
        if m and t: out.append((float(m.group(1)), float(m.group(2)), tool[t], (float(m.group(3)), float(m.group(4))) if m.group(3) else None))
    return out


def extent(path):
    """bounding box of all coordinates in a gerber file (mm)"""
    txt = open(path).read()
    div = 10 ** int(re.search(r"%FSLAX(\d)(\d)Y", txt).group(2))
    xs = [int(v) / div for v in re.findall(r"X(-?\d+)", re.sub(r"%.*?%", "", txt, flags=re.S))]
    ys = [int(v) / div for v in re.findall(r"Y(-?\d+)", re.sub(r"%.*?%", "", txt, flags=re.S))]
    return min(xs), min(ys), max(xs), max(ys)


def main():
    global S, X0, Y0, W, H
    src, dst = sys.argv[1], sys.argv[2]
    if len(sys.argv) > 3:
        S = int(sys.argv[3])
    if os.path.isfile(src):
        tmp = tempfile.mkdtemp(prefix="gerbers_")
        zipfile.ZipFile(src).extractall(tmp)
        src = tmp
    os.makedirs(dst, exist_ok=True)
    files = sorted(f for f in os.listdir(src) if os.path.isfile(os.path.join(src, f)))
    edges = [f for f in files if re.search(r"Edge_Cuts|\.gm1$|\.gko$", f, re.I)]
    if not edges:
        sys.exit("no outline layer (Edge_Cuts / .gm1 / .gko) in " + src)
    x0, y0, x1, y1 = extent(os.path.join(src, edges[0]))
    X0, Y0, W, H = x0 - 2, y0 - 2, x1 - x0 + 4, y1 - y0 + 4
    print("outline %s: %.2f x %.2f mm" % (edges[0], x1 - x0, y1 - y0))
    hs = []
    for f in files:
        if f.lower().endswith((".drl", ".xln")):
            txt = open(os.path.join(src, f)).read()
            print("%-34s %s, %d holes" % (f, "METRIC" if "METRIC" in txt else "NOT METRIC: hole positions below are wrong",
                                          len(holes(os.path.join(src, f)))))
            hs += holes(os.path.join(src, f))
    edge, _ = render(os.path.join(src, edges[0]))
    for f in files:
        if not re.search(r"\.g[a-z0-9]{1,2}$", f, re.I) or f.lower().endswith((".gbrjob",)):
            continue
        img, st = render(os.path.join(src, f))
        bb = img.getbbox()
        ext = None if not bb else (round(bb[0] / S + X0, 2), round(Y0 + H - bb[3] / S, 2), round(bb[2] / S + X0, 2),
                                   round(Y0 + H - bb[1] / S, 2))
        print("%-34s flashes %5d draws %5d regions %4d extent %s unknown %s" % (
            f, st["flash"], st["draw"], st["region"], ext, sorted(st["unknown"])[:4]))
        rgb = Image.merge("RGB", (img, img, img))
        d = ImageDraw.Draw(rgb)
        rgb.paste((255, 200, 0), mask=edge)
        for x, y, dia, slot in hs:
            for hx, hy in [(x, y)] + ([slot] if slot else []):
                q = P(hx, hy)
                r_ = dia * S / 2
                d.ellipse([q[0] - r_, q[1] - r_, q[0] + r_, q[1] + r_], outline=(255, 0, 0), width=2)
            if slot:
                d.line([P(x, y), P(*slot)], fill=(255, 0, 0), width=max(1, round(dia * S)))
        if re.search(r"B_|\.gb[lsop]$", f, re.I):
            rgb = rgb.transpose(Image.FLIP_LEFT_RIGHT)
        rgb.save(os.path.join(dst, re.sub(r"[^A-Za-z0-9_-]", "_", f) + ".png"))


if __name__ == "__main__":
    main()
