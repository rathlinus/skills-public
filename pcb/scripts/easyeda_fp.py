"""JLCPCB's own footprint (EasyEDA package) for an LCSC number: fetch, cache, parse.

  python <skill>/scripts/easyeda_fp.py C8598 C165948 ...        (fetch missing ones and print the pads)
  python <skill>/scripts/easyeda_fp.py --refresh C8598           (fetch again even if cached)

Source: https://easyeda.com/api/products/<LCSC>/components, a plain request (it answered without a browser user
agent on 2026-10-29; if it ever refuses, ask instead of disguising the request).  The raw answer is cached in fab/jlc_footprints/<LCSC>.json;
jlc_fit.py only reads the cache, so the order build never depends on the network.

In `result.packageDetail.dataStr`: head.x/head.y = footprint origin; shape[] entries
PAD~shape~x~y~w~h~layer~net~number~holeR~points~rotation~id~holeLen~holePts~plated~... with units of
10 mil (0.254 mm) and y growing downward.  Symbol pin names come from `result.dataStr.shape[]` "P~" entries
(the third "^^" group holds the displayed name, e.g. "-"/"+" or "K"/"A").

parse() returns pads in mm with y UP, relative to JLCPCB's footprint origin, i.e. in the frame JLCPCB
rotates by the CPL rotation (counter-clockwise positive).
"""
import datetime
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.environ.get("PCB_PROJECT") or os.getcwd()      # the project folder: run from it, or set PCB_PROJECT
CACHE = os.path.join(HW, "fab", "jlc_footprints")
K = 0.254          # EasyEDA unit (10 mil) in mm


def fetch(code, refresh=False):
    os.makedirs(CACHE, exist_ok=True)
    dest = os.path.join(CACHE, code + ".json")
    if refresh or not os.path.exists(dest):
        r = subprocess.run(["curl", "-s", "-L", "--max-time", "60",
                            "https://easyeda.com/api/products/%s/components" % code], capture_output=True, check=True)
        d = json.loads(r.stdout.decode("utf-8"))
        if not d.get("success", True) or not d.get("result"):
            raise RuntimeError("%s: no EasyEDA component (%s)" % (code, str(d)[:200]))
        json.dump(d, open(dest, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return json.load(open(dest, encoding="utf-8"))


def pin_names(result):
    """Symbol pin number -> displayed pin name."""
    names = {}
    for s in (result.get("dataStr") or {}).get("shape", []):
        if not s.startswith("P~"):
            continue
        groups = s.split("^^")
        head = groups[0].split("~")
        num = head[3]
        name = ""
        if len(groups) > 3:
            f = groups[3].split("~")
            if len(f) > 4:
                name = f[4]
        names[num] = name
    return names


def parse(code, refresh=False):
    d = fetch(code, refresh)
    r = d["result"]
    pk = r["packageDetail"]
    ds = pk["dataStr"]
    hx, hy = float(ds["head"]["x"]), float(ds["head"]["y"])
    pads = []
    for s in ds["shape"]:
        f = s.split("~")
        if f[0] != "PAD":
            continue
        pads.append({"num": f[8], "shape": f[1], "x": round((float(f[2]) - hx) * K, 4),
                     "y": round(-(float(f[3]) - hy) * K, 4), "w": round(float(f[4]) * K, 4),
                     "h": round(float(f[5]) * K, 4), "layer": f[6], "hole_r": round(float(f[9] or 0) * K, 4),
                     "rot": float(f[11] or 0)})
    ut = pk.get("updateTime")
    return {"lcsc": code, "title": r.get("title"), "package": pk.get("title"),
            "package_updated": datetime.datetime.utcfromtimestamp(ut).date().isoformat() if ut else None,
            "pads": pads, "pin_names": pin_names(r)}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    refresh = "--refresh" in sys.argv
    for code in args:
        p = parse(code, refresh)
        print("== %s %s  package %s (edited %s)  pins %s" % (code, p["title"], p["package"], p["package_updated"],
                                                            p["pin_names"]))
        for pad in sorted(p["pads"], key=lambda q: q["num"]):
            print("   pad %-6s (%7.3f, %7.3f)  %.3f x %.3f  %-7s rot %5.1f layer %s" % (
                pad["num"], pad["x"], pad["y"], pad["w"], pad["h"], pad["shape"], pad["rot"], pad["layer"]))


if __name__ == "__main__":
    main()
