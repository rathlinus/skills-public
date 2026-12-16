"""Back silkscreen meme: the attic photo with the crooked radiator as line art, captioned
"HEIZUNG AUF 19 GRAD GESTELLT ..." / "FOLGT MIR FÜR MEHR ENERGIESPARTIPPS!" in Impact.

Plain Python (Pillow, fontTools).  The picture is a 3D scene in metres (room, laminate, radiator, socket, the
radiator's shadow) seen through one pinhole camera fitted to the photo, with hidden lines removed.  It is projected
into the photo's pixel frame (400 x 433 px) and mapped into a frame of 38.8 x 42 mm centred on u = 49 mm.  Writes
lib/back_meme.json with the geometry in view coordinates (mm, seen from below the board, u to the right, v down) and
renders/meme-preview.png.  heizkreis_lite_board.py mirrors it onto B.SilkS.

  python scripts/meme.py [photo.png [marked-up photo.png]]

With the photo as argument it also writes renders/meme-overlay.png, the line art over the photo, to check the fit;
blue strokes from a marked-up copy of the photo are drawn on top.
"""
import json
import math
import os
import sys

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

HW = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = r"C:\Windows\Fonts\impact.ttf"
OUT_JSON = os.path.join(HW, "lib", "back_meme.json")
OUT_PNG = os.path.join(HW, "renders", "meme-preview.png")
OUT_OVERLAY = os.path.join(HW, "renders", "meme-overlay.png")
LINE_W = 0.25          # outlines
THIN_W = 0.2           # hatching and small details
PHOTO_W, PHOTO_H = 400, 433          # the photo the camera is fitted to; its pixels are the image-plane units
# the picture: 16:9, the whole free area on the back (connector pads sit just outside), no border
PIC_U0, PIC_V0, PIC_W, PIC_H = 10.8, 8.0, 76.4, 43.0
S = PIC_H / PHOTO_H                  # mm per image-plane pixel: the photo's height fills the picture's height
VIEW_X0 = -140.0                     # the picture's left edge on the image plane; the photo spans 0..400
VIEW_X1 = VIEW_X0 + PIC_W / S        # wider than the photo on both sides, so the radiator stays centre-left
CENTER_U = PIC_U0 + PIC_W / 2
EDGE_INSET = 0.15                    # mm: lines stop this far inside the picture, so stroke ends stay inside it
# caption lines: text and baseline (v, mm), centred on CENTER_U, all at one cap height
CAPTIONS = [("HEIZUNG AUF 19 GRAD GESTELLT ...", 40.4),
            ("FOLGT MIR FÜR MEHR ENERGIESPARTIPPS!", 45.0)]
CAPTION_CAP = 2.6
CAPTION_THIN = 0.04    # mm taken off every glyph edge, so the counters of A, R, P and O stay open on the board
CAPTION_TRACK = 0.04   # mm extra between letters; Impact sets them almost touching
DOT_LIFT = 0.07        # mm the umlaut dots move up, away from the letter below
CAPTION_CLEAR = 0.35   # mm kept free of line art around the caption text


# ----------------------------------------------------------------------------- text as filled outlines
class FlatPen(BasePen):
    def __init__(self, glyphset, steps=6):
        super().__init__(glyphset)
        self.contours, self.cur, self.steps = [], None, steps

    def _moveTo(self, p):
        self.cur = [p]

    def _lineTo(self, p):
        self.cur.append(p)

    def _curveToOne(self, p1, p2, p3):
        p0 = self.cur[-1]
        for i in range(1, self.steps + 1):
            t = i / self.steps
            a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
            self.cur.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))

    def _qCurveToOne(self, p1, p2):
        p0 = self.cur[-1]
        for i in range(1, self.steps + 1):
            t = i / self.steps
            a, b, c = (1 - t) ** 2, 2 * t * (1 - t), t * t
            self.cur.append((a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1]))

    def _closePath(self):
        if self.cur and len(self.cur) > 2:
            self.contours.append(self.cur)
        self.cur = None

    _endPath = _closePath


def area(c):
    return 0.5 * sum(c[i][0] * c[i - 1][1] - c[i - 1][0] * c[i][1] for i in range(len(c)))


def inside(pt, c):
    x, y, n, hit = pt[0], pt[1], len(c), False
    for i in range(n):
        (x1, y1), (x2, y2) = c[i - 1], c[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def offset(c, d):
    """Move every edge of a closed contour by d mm towards the side that shrinks it (d > 0) or grows it (d < 0)."""
    pts = [p for i, p in enumerate(c) if math.dist(p, c[i - 1]) > 1e-6]
    n = len(pts)

    def shifted(sign):
        out = []
        for i in range(n):
            a, p, b = pts[i - 1], pts[i], pts[(i + 1) % n]
            n1 = (-(p[1] - a[1]), p[0] - a[0])
            n2 = (-(b[1] - p[1]), b[0] - p[0])
            l1, l2 = math.hypot(*n1), math.hypot(*n2)
            n1, n2 = (n1[0] / l1, n1[1] / l1), (n2[0] / l2, n2[1] / l2)
            m = (n1[0] + n2[0], n1[1] + n2[1])
            lm = math.hypot(*m)
            if lm < 1e-9:
                m, k = n1, 1.0
            else:
                m = (m[0] / lm, m[1] / lm)
                k = min(2.0, 1.0 / max(0.5, m[0] * n1[0] + m[1] * n1[1]))
            out.append((p[0] + sign * abs(d) * k * m[0], p[1] + sign * abs(d) * k * m[1]))
        return out

    a, b = shifted(1), shifted(-1)
    small, big = (a, b) if abs(area(a)) < abs(area(b)) else (b, a)
    return small if d > 0 else big


def text_polys(text, cap_h, center_u, base_v, max_w, thin=0.0, track=0.0):
    font = TTFont(FONT)
    gs, cmap, hmtx = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
    cap_units = font["OS/2"].sCapHeight or 0.8 * font["head"].unitsPerEm
    scale = cap_h / cap_units
    adv = sum(hmtx[cmap[ord(ch)]][0] for ch in text)
    extra = track * (len(text) - 1)
    width = adv * scale + extra
    if width > max_w:
        scale = (max_w - extra) / adv
        width = max_w
    u0, polys = center_u - width / 2, []
    for ch in text:
        name = cmap[ord(ch)]
        pen = FlatPen(gs)
        gs[name].draw(pen)
        cs = [[(u0 + x * scale, base_v - y * scale) for x, y in c] for c in pen.contours]
        if cs:
            big = max(cs, key=lambda c: abs(area(c)))
            sign = area(big) > 0
            outers = [c for c in cs if (area(c) > 0) == sign]
            holes = [c for c in cs if (area(c) > 0) != sign]
            top = min(p[1] for p in big)
            for o in outers:
                hs = [h for h in holes if inside(h[0], o)]
                if o is not big and max(p[1] for p in o) <= top + 1e-6:          # umlaut dots: lift them clear
                    o = [(x, y - DOT_LIFT) for x, y in o]
                if thin:
                    o, hs = offset(o, thin), [offset(h, -thin) for h in hs]
                polys.append({"outline": o, "holes": hs})
        u0 += hmtx[name][0] * scale + track
    return polys


# ----------------------------------------------------------------------------- the scene, in metres
# x to the right, y up, z away from the camera into the room.  The camera stands at x = 0, z = 0.  Its height,
# direction and focal length are fitted to the photo's room lines (back skirting, right skirting, the line where
# the sloped ceiling meets the right wall, the ceiling edge on the back wall), with the skirting 0.07 m tall.  The
# photo was taken low, from 0.6 m.
CAM_H = 0.596
CAM_YAW = math.radians(12.63)    # turned right, towards the right wall
CAM_PITCH = math.radians(19.54)  # looking down
CAM_F = 464.5                    # focal length in photo pixels; principal point in the middle of the photo
ROOM_R = 0.414                   # the right (knee) wall stands at x = ROOM_R
ROOM_D = 1.892                   # the back (gable) wall stands at z = ROOM_D
KNEE_H = 0.471                   # height of the right wall, where the sloped ceiling starts
ROOF = 1.042                     # the ceiling rises this much per metre towards the left (46 degrees)
SKIRT_H = 0.07
BOARD_W, BOARD_L = 0.19, 1.28    # laminate, laid along the room's depth
# radiator: a 0.57 x 0.40 x 0.10 m panel standing on its end in the corner under the slope, the panel parallel to
# the right wall, its foot against the wall and its top leaning 13.6 degrees out into the room.  Size, lean and
# place are fitted to the radiator's outline in the photo (top face, both visible faces, bottom corner).
RAD_C = (0.3005, 0.291, 1.436)   # centre
RAD_LEAN = math.radians(13.6)
RAD_L, RAD_W, RAD_T = 0.5725, 0.097, 0.40   # long axis, thickness (across, to the wall), width along the wall
LIGHT = (1.0, -0.8, -0.45)       # sun from above left: travels right, down and a little towards the camera
SOCKET = (0.285, 0.705, 0.08)    # height of its centre, depth of its centre, plate size


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


CAM_POS = (0.0, CAM_H, 0.0)
CAM_FWD = (math.sin(CAM_YAW) * math.cos(CAM_PITCH), -math.sin(CAM_PITCH), math.cos(CAM_YAW) * math.cos(CAM_PITCH))
CAM_RIGHT = (math.cos(CAM_YAW), 0.0, -math.sin(CAM_YAW))
CAM_UP = v_cross(CAM_FWD, CAM_RIGHT)
NEAR = 0.05


def depth(p):
    return v_dot(v_sub(p, CAM_POS), CAM_FWD)


def project(p):
    """World point -> photo pixel."""
    d = v_sub(p, CAM_POS)
    z = v_dot(d, CAM_FWD)
    return (PHOTO_W / 2 + CAM_F * v_dot(d, CAM_RIGHT) / z, PHOTO_H / 2 - CAM_F * v_dot(d, CAM_UP) / z)


def project_line(pts):
    """3D polyline -> photo-pixel polyline, cut where it passes behind the camera's near plane."""
    out = []
    for a, b in zip(pts, pts[1:]):
        da, db = depth(a) - NEAR, depth(b) - NEAR
        if da < 0 and db < 0:
            continue
        if da < 0:
            a = v_add(a, v_mul(v_sub(b, a), da / (da - db)))
        if db < 0:
            b = v_add(a, v_mul(v_sub(b, a), da / (da - db)))
        pa, pb = project(a), project(b)
        if out and math.dist(out[-1], pa) < 1e-6:
            out.append(pb)
        else:
            out += [pa, pb]
    return out


def facing(center, normal):
    return v_dot(v_sub(CAM_POS, center), normal) > 0


def hull(pts):
    pts = sorted(set((round(x, 6), round(y, 6)) for x, y in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


class Box:
    """A box from an origin and three edge vectors; knows its faces, visible edges and silhouette."""

    def __init__(self, o, ea, eb, ec):
        self.o, self.e = o, (ea, eb, ec)
        self.v = {(i, j, k): v_add(v_add(v_add(o, v_mul(ea, i)), v_mul(eb, j)), v_mul(ec, k))
                  for i in (0, 1) for j in (0, 1) for k in (0, 1)}

    def point(self, i, j, k):
        """Point at fractions i, j, k along the three edges."""
        return v_add(v_add(v_add(self.o, v_mul(self.e[0], i)), v_mul(self.e[1], j)), v_mul(self.e[2], k))

    def faces(self):
        """(axis, side, outward normal, corner keys in order, visible)"""
        out = []
        for ax in range(3):
            o1, o2 = [a for a in range(3) if a != ax]
            n = v_cross(self.e[o1], self.e[o2])
            for side in (0, 1):
                nn = n if side == 1 else v_mul(n, -1)
                # make the normal point out of the box
                c = self.point(*[0.5 if a != ax else side for a in range(3)])
                mid = self.point(0.5, 0.5, 0.5)
                if v_dot(v_sub(c, mid), nn) < 0:
                    nn = v_mul(nn, -1)
                keys = []
                for i, j in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    k = [0, 0, 0]
                    k[ax], k[o1], k[o2] = side, i, j
                    keys.append(tuple(k))
                out.append((ax, side, nn, keys, facing(c, nn)))
        return out

    def visible(self, ax, side):
        return any(f[4] for f in self.faces() if f[0] == ax and f[1] == side)

    def edges(self):
        seen, out = set(), []
        for _, _, _, keys, vis in self.faces():
            if not vis:
                continue
            for a, b in zip(keys, keys[1:] + keys[:1]):
                key = tuple(sorted((a, b)))
                if key not in seen:
                    seen.add(key)
                    out.append([self.v[a], self.v[b]])
        return out

    def silhouette(self):
        return hull([project(p) for p in self.v.values()])


def circle3(c, e1, e2, r, n=32):
    return [v_add(c, v_add(v_mul(e1, r * math.cos(2 * math.pi * i / n)), v_mul(e2, r * math.sin(2 * math.pi * i / n))))
            for i in range(n + 1)]


def hatch(poly, angle, spacing, minlen=3.0):
    """Parallel lines at angle (degrees) spaced `spacing`, clipped to the polygon; any 2D coordinates."""
    a = math.radians(angle)
    d, nrm = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    ps = [p[0] * nrm[0] + p[1] * nrm[1] for p in poly]
    out = []
    k = math.floor(min(ps) / spacing) + 0.5
    while k * spacing < max(ps):
        c = k * spacing
        ts = []
        for i in range(len(poly)):
            p, q = poly[i - 1], poly[i]
            sp, sq = ps[i - 1] - c, ps[i] - c
            if (sp > 0) != (sq > 0):
                t = sp / (sp - sq)
                ts.append((p[0] + (q[0] - p[0]) * t) * d[0] + (p[1] + (q[1] - p[1]) * t) * d[1])
        ts.sort()
        for j in range(0, len(ts) - 1, 2):
            if ts[j + 1] - ts[j] > minlen:
                out.append([(c * nrm[0] + ts[j] * d[0], c * nrm[1] + ts[j] * d[1]),
                            (c * nrm[0] + ts[j + 1] * d[0], c * nrm[1] + ts[j + 1] * d[1])])
        k += 1
    return out


def lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(len(a)))


def M(p):
    """Photo pixel -> view mm."""
    return (PIC_U0 + (p[0] - VIEW_X0) * S, PIC_V0 + p[1] * S)


def cut(line, occluders, step=0.25):
    """Keep the parts of a photo-pixel polyline that lie inside the photo and outside every occluder polygon."""
    pts = []
    for a, b in zip(line, line[1:]):
        n = max(1, int(math.dist(a, b) / step))
        pts += [lerp(a, b, k / n) for k in range(n)]
    pts.append(line[-1])
    runs, cur = [], []
    e = EDGE_INSET / S
    for p in pts:
        ok = VIEW_X0 + e <= p[0] <= VIEW_X1 - e and e <= p[1] <= PHOTO_H - e and \
            not any(inside(p, o) for o in occluders)
        if ok:
            cur.append(p)
        else:
            if len(cur) > 1:
                runs.append(cur)
            cur = []
    if len(cur) > 1:
        runs.append(cur)
    return [simplify(r, 0.03) for r in runs if math.dist(r[0], r[-1]) > 2.0 or len(r) > 12]


# ----------------------------------------------------------------------------- building the drawing
def scene():
    """(polyline in photo pixels, stroke width mm) pairs, hidden lines removed."""
    up = (-math.sin(RAD_LEAN), math.cos(RAD_LEAN), 0.0)
    across = (math.cos(RAD_LEAN), math.sin(RAD_LEAN), 0.0)       # from the room side to the wall side
    back = (0.0, 0.0, 1.0)                                         # from the near end to the far end
    o = v_sub(v_sub(v_sub(RAD_C, v_mul(up, RAD_L / 2)), v_mul(across, RAD_W / 2)), v_mul(back, RAD_T / 2))
    rad = Box(o, v_mul(up, RAD_L), v_mul(across, RAD_W), v_mul(back, RAD_T))     # i up, j to the wall, k away

    # bracket: a square bar from the far end, near the top, back to a plate on the back wall
    bar_s = 0.04
    bar_o = v_sub(v_sub(rad.point(0.9, 0.08, 1), v_mul(up, bar_s / 2)), v_mul(across, bar_s / 2))
    bar = Box(bar_o, v_mul(up, bar_s), v_mul(across, bar_s), (0.0, 0.0, ROOM_D - bar_o[2]))
    pc = rad.point(0.9, 0.08, 1)
    plate = [(pc[0] - 0.05, pc[1] - 0.05, ROOM_D), (pc[0] + 0.05, pc[1] - 0.05, ROOM_D),
             (pc[0] + 0.05, pc[1] + 0.05, ROOM_D), (pc[0] - 0.05, pc[1] + 0.05, ROOM_D),
             (pc[0] - 0.05, pc[1] - 0.05, ROOM_D)]

    # valve: a short brass body standing on the floor against the wall, just in front of the radiator's near end
    v_r, v_h = 0.016, 0.075
    near_z = rad.point(0, 1, 0)[2]
    v_base = (ROOM_R - v_r - 0.004, 0.0, near_z - v_r - 0.004)
    cap_top = circle3(v_add(v_base, (0, v_h, 0)), (1, 0, 0), (0, 0, 1), v_r)
    cap_bot = circle3(v_base, (1, 0, 0), (0, 0, 1), v_r)
    valve_sil = hull([project(p) for p in cap_top + cap_bot])
    rad_sil, bar_sil = rad.silhouette(), bar.silhouette()
    front_objs = [rad_sil, bar_sil, valve_sil]
    # floor lines and the shadow hatch keep HALO px away from the radiator, so no gap under 0.3 mm opens up
    haloed = [offset(s, -HALO) for s in front_objs]
    out = []

    def add(line3, w, occ):
        for part in cut(project_line(line3), occ):
            out.append((part, w))

    # room ------------------------------------------------------------------------------------------------------
    R, D = ROOM_R, ROOM_D
    left = -4.0
    room = [
        [(left, 0, D), (R, 0, D)],                    # back wall meets the floor
        [(left, SKIRT_H, D), (R, SKIRT_H, D)],        # top of the back skirting
        [(R, 0, D), (R, 0, 0.0)],                     # right wall meets the floor
        [(R, SKIRT_H, D), (R, SKIRT_H, 0.0)],         # top of the right skirting
        [(R, 0, D), (R, KNEE_H, D)],                  # the corner between back and right wall
        [(R, KNEE_H, D), (R, KNEE_H, 0.0)],           # right wall meets the sloped ceiling
        [(R, KNEE_H, D), (R - 4.0, KNEE_H + 4.0 * ROOF, D)],   # back wall meets the sloped ceiling
    ]
    for l in room:
        add(l, LINE_W, front_objs)

    # laminate: long joints along the depth, end joints staggered by 0.43 m from board to board
    n = 1
    while R - n * BOARD_W > -3.0:
        x = R - n * BOARD_W
        add([(x, 0, D), (x, 0, 0.0)], THIN_W, haloed)
        n += 1
    for i in range(n):
        x0, x1 = R - (i + 1) * BOARD_W, R - i * BOARD_W
        z = D - ((i * 0.43) % BOARD_L) - 0.12
        while z > 0.3:
            if z < D - 0.15:
                add([(x0, 0, z), (x1, 0, z)], THIN_W, haloed)
            z -= BOARD_L

    # socket: a square plate on the right wall with the round recess
    sy, sz, ss = SOCKET
    sq = [(R, sy - ss / 2, sz - ss / 2), (R, sy - ss / 2, sz + ss / 2), (R, sy + ss / 2, sz + ss / 2),
          (R, sy + ss / 2, sz - ss / 2), (R, sy - ss / 2, sz - ss / 2)]
    add(sq, LINE_W, front_objs)
    add(circle3((R, sy, sz), (0, 1, 0), (0, 0, 1), 0.018), LINE_W, front_objs)

    # the radiator's shadow on the right wall, hatched with lines along the depth (y = const on the wall)
    L = LIGHT
    corners = list(rad.v.values())
    shadow = hull([(p[2] + (R - p[0]) / L[0] * L[2], p[1] + (R - p[0]) / L[0] * L[1]) for p in corners])
    for (z0, y0), (z1, y1) in hatch(shadow, 0, SHADOW_STEP, 0.02):
        if SKIRT_H + 0.01 < y0 < KNEE_H - 0.01:                   # on the wall, clear of skirting and ceiling
            for part in cut(project_line([(R, y0, z0), (R, y1, z1)]), haloed):
                if math.dist(part[0], part[-1]) > 6.0:            # no stubs in the thin visible strip
                    out.append((part, THIN_W))

    # radiator: visible edges, grille on the top face, slots and bleed vent on the near end -------------------------
    in_front = [valve_sil]
    for e in rad.edges():
        add(e, LINE_W, in_front)
    # the top face shows only about 1 mm across, too little room for the grille's slots on the board
    if rad.visible(2, 0):
        for j in (0.2, 0.78):
            add([rad.point(0.85, j, 0), rad.point(0.76, j, 0)], LINE_W, in_front)
        add(circle3(rad.point(0.9, 0.5, 0), up, across, 0.016), THIN_W, in_front)

    # bracket behind the far end, valve in front
    for part in cut(bar_sil + bar_sil[:1], [rad_sil]):              # the bar is too thin for its inner edges
        out.append((part, THIN_W))
    add(plate, THIN_W, [rad_sil, bar_sil])
    add(cap_top, THIN_W, [])
    for part in cut(valve_sil + valve_sil[:1], []):
        out.append((part, LINE_W))
    return declutter(out)


SHADOW_STEP = 0.025    # m between the shadow's hatch lines on the wall
HALO = 5.5             # photo px (0.53 mm)


def declutter(lines, gap=0.3):
    """Drop thin lines (floor, hatching, grille) that pass closer than `gap` mm to another line without touching it,
    since such a sliver would fill in on the silkscreen.  Thick outlines always stay."""
    def seg_d(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
        return math.dist(p, (a[0] + t * dx, a[1] + t * dy))

    def dense(l, step=0.5):
        pts = []
        for a, b in zip(l, l[1:]):
            n = max(1, int(math.dist(a, b) / step))
            pts += [lerp(a, b, k / n) for k in range(n)]
        return pts + [l[-1]]

    keep = list(lines)
    changed = True
    while changed:
        changed = False
        for i, (li, wi) in enumerate(keep):
            if wi != THIN_W:
                continue
            for j, (lj, wj) in enumerate(keep):
                if i == j:
                    continue
                dmin = min(min(seg_d(p, a, b) for a, b in zip(lj, lj[1:])) for p in dense(li)) * S
                if 0.005 < dmin - (wi + wj) / 2 + (wi + wj) / 2 and 0 < dmin - (wi + wj) / 2 < gap:
                    del keep[i]
                    changed = True
                    break
            if changed:
                break
    return keep


def bbox(polys):
    us = [a for p in polys for a, _ in p["outline"]]
    vs = [b for p in polys for _, b in p["outline"]]
    return min(us), min(vs), max(us), max(vs)


def clip_out(line, boxes, step=0.05):
    """Split a polyline (mm) so no part lies inside any of the boxes."""
    pts = []
    for i in range(len(line) - 1):
        a, b = line[i], line[i + 1]
        n = max(1, int(math.dist(a, b) / step))
        pts += [lerp(a, b, k / n) for k in range(n)]
    pts.append(line[-1])
    out, cur = [], []
    for p in pts:
        if any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for x0, y0, x1, y1 in boxes):
            if len(cur) > 1:
                out.append(cur)
            cur = []
        else:
            cur.append(p)
    if len(cur) > 1:
        out.append(cur)
    return [simplify(c) for c in out if math.dist(c[0], c[-1]) > 0.3 or len(c) > 3]


def simplify(c, tol=0.01):
    """Drop resampled points that lie on a straight run."""
    out = [c[0]]
    for i in range(1, len(c) - 1):
        a, b, p = out[-1], c[i + 1], c[i]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1e-9
        if abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / L > tol:
            out.append(p)
    out.append(c[-1])
    return out


def main():
    caption_polys, boxes = [], []
    for text, base in CAPTIONS:
        ps = text_polys(text, CAPTION_CAP, CENTER_U, base, PIC_W - 4.0, CAPTION_THIN, CAPTION_TRACK)
        caption_polys += ps
        x0, y0, x1, y1 = bbox(ps)
        boxes.append((x0 - CAPTION_CLEAR, y0 - CAPTION_CLEAR, x1 + CAPTION_CLEAR, y1 + CAPTION_CLEAR))
    lines, widths = [], []
    def length(l):
        return sum(math.dist(a, b) for a, b in zip(l, l[1:]))

    zone = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    for l, w in scene():
        full = [M(p) for p in l]
        for part in clip_out(full, boxes):
            mid = part[len(part) // 2]
            if (length(part) < 2.5 and length(part) < 0.95 * length(full)) or \
                    (length(part) < 5.0 and zone[0] < mid[0] < zone[2] and zone[1] < mid[1] < zone[3]):
                continue                                          # stubs cut off by or caught between the captions
            lines.append(part)
            widths.append(w)

    r = lambda v: round(v, 3)  # noqa: E731
    data = {"width": LINE_W, "widths": widths,
            "lines": [[[r(a), r(b)] for a, b in l] for l in lines],
            "polys": [{"outline": [[r(a), r(b)] for a, b in p["outline"]],
                       "holes": [[[r(a), r(b)] for a, b in h] for h in p["holes"]]} for p in caption_polys]}
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f)

    # preview at 20 px/mm on board colours, the board outline 100 x 60 as seen from below
    s = 20
    img = Image.new("RGB", (100 * s, 60 * s), (40, 70, 40))
    paint(ImageDraw.Draw(img), data, s, 0, 0, (240, 240, 240), (40, 70, 40))
    img.save(OUT_PNG)

    if len(sys.argv) > 1:   # overlay: the photo in its place in the wide picture, line art on top in red
        k = 25
        photo = Image.new("RGB", (round(PIC_W * k), round(PIC_H * k)), (255, 255, 255))
        ph = Image.open(sys.argv[1]).convert("RGB").resize((round(PHOTO_W * S * k), round(PIC_H * k)), Image.LANCZOS)
        ox = round(-VIEW_X0 * S * k)
        photo.paste(Image.blend(ph, Image.new("RGB", ph.size, (255, 255, 255)), 0.35), (ox, 0))
        d = ImageDraw.Draw(photo)
        paint(d, data, k, PIC_U0, PIC_V0, (230, 0, 0), None, alpha_holes=True)
        if len(sys.argv) > 2:   # a marked-up copy of the photo: its blue strokes go on top, to check the fit
            mark = Image.open(sys.argv[2]).convert("RGB")
            mp = mark.load()
            for y in range(PHOTO_H):
                for x in range(PHOTO_W):
                    r_, g_, b_ = mp[x, y]
                    if b_ > 150 and r_ < 90 and b_ - r_ > 100:
                        d.rectangle([ox + x * S * k, y * S * k, ox + (x + 1) * S * k, (y + 1) * S * k],
                                    fill=(0, 60, 255))
        photo.save(OUT_OVERLAY)

    caps = [bbox([p for p in caption_polys if b[1] <= p["outline"][0][1] <= b[3]]) for b in boxes]
    print("picture u %.2f..%.2f v %.2f..%.2f (%.2f x %.2f mm)" % (PIC_U0, PIC_U0 + PIC_W, PIC_V0, PIC_V0 + PIC_H,
                                                                   PIC_W, PIC_H))
    for (text, *_), (x0, y0, x1, y1) in zip(CAPTIONS, caps):
        print("caption %-40s u %.2f..%.2f width %.2f" % (text, x0, x1, x1 - x0))
    print("wrote", OUT_JSON, "polys", len(data["polys"]), "lines", len(data["lines"]))


def paint(d, data, s, ou, ov, ink, bg, alpha_holes=False):
    P = lambda a, b: ((a - ou) * s, (b - ov) * s)  # noqa: E731
    for p in data["polys"]:
        d.polygon([P(a, b) for a, b in p["outline"]], fill=ink)
        for h in p["holes"]:
            d.polygon([P(a, b) for a, b in h], fill=bg or (255, 255, 255))
    for l, w in zip(data["lines"], data["widths"]):
        d.line([P(a, b) for a, b in l], fill=ink, width=max(1, round(w * s)), joint="curve")


if __name__ == "__main__":
    main()
