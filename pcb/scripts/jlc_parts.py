"""Resolve LCSC part numbers through JLCPCB's parts API and keep the raw answers.

  python <skill>/scripts/jlc_parts.py [--bom fab/jlcpcb-order/<name>-bom.csv] [--boards 5] [C1234 ...]

For every LCSC number of the BOM and of the hand-soldered THT list next to it (plus any given on the command line) this POSTs the number to JLCPCB's
`selectSmtComponentList` search, keeps the exact-match record in fab/jlc_parts/<LCSC>.json and prints
MPN, manufacturer, package, Basic/Extended, stock and the key electrical attributes.  With a BOM it also
checks stock >= boards x quantity x 1.1 per line.  Summary: fab/jlc_parts/summary.json (with the query
date).  Run it from the project folder (or set PCB_PROJECT); without --bom it takes the one *-bom.csv in
fab/jlcpcb-order.  BOM parts whose record has componentProductType other than 0 are a problem: JLCPCB
marks bottom-terminated modules (all ESP32 MINI modules, for example) with 2, and Economic assembly does not place
them.  --standard allows them for a Standard assembly order.  Any Python 3 with curl on PATH.
"""
import argparse
import csv
import glob
import datetime
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")      # attribute values carry "Ω" (a cp1252 console cannot print it)
HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.environ.get("PCB_PROJECT") or os.getcwd()      # the project folder: run from it, or set PCB_PROJECT
OUT = os.path.join(HW, "fab", "jlc_parts")
URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
KEYS = ("Resistance", "Power(Watts)", "Tolerance", "Capacitance", "Voltage Rating", "Temperature Coefficient",
        "Contact Current", "Operating Force", "Height", "Forward Voltage", "Current Rating", "Drain to Source Voltage")


def query(code):
    body = json.dumps({"keyword": code, "currentPage": 1, "pageSize": 5})
    r = subprocess.run(["curl", "-s", "--max-time", "60", "-X", "POST", URL, "-H", "Content-Type: application/json",
                        "-d", body], capture_output=True, check=True)
    d = json.loads(r.stdout.decode("utf-8"))
    lst = (d.get("data") or {}).get("componentPageInfo", {}).get("list") or []
    hits = [x for x in lst if x.get("componentCode") == code]
    return hits[0] if hits else None


def summarise(code, it):
    attrs = {a["attribute_name_en"]: a["attribute_value_name"] for a in (it.get("attributes") or [])}
    return {"lcsc": code, "mpn": it.get("componentModelEn"), "brand": it.get("componentBrandEn"),
            "package": it.get("componentSpecificationEn"), "type": it.get("componentTypeEn"),
            "library": it.get("componentLibraryType"), "stock": it.get("stockCount"),
            "describe": it.get("describe"), "datasheet_url": it.get("dataManualUrl"),
            "attrs": {k: v for k, v in attrs.items() if k in KEYS}}


def main():
    ap = argparse.ArgumentParser()
    boms = glob.glob(os.path.join(HW, "fab", "jlcpcb-order", "*-bom.csv"))
    ap.add_argument("--bom", default=boms[0] if boms else "")
    ap.add_argument("--boards", type=int, default=5)
    ap.add_argument("--standard", action="store_true", help="the order uses Standard assembly")
    ap.add_argument("codes", nargs="*")
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    need, smd = {}, set()
    if args.bom and os.path.exists(args.bom):
        smd = {r["LCSC Part #"] for r in csv.DictReader(open(args.bom, encoding="utf-8"))}
    lists = [args.bom, args.bom.replace("-bom.csv", "-tht.csv")] if args.bom else []
    for path in [p for p in dict.fromkeys(lists) if os.path.exists(p)]:
        for r in csv.DictReader(open(path, encoding="utf-8")):
            qty = len([d for d in r["Designator"].split(",") if d.strip()])
            need[r["LCSC Part #"]] = (qty, r["Designator"], r["Comment"])
    codes = list(dict.fromkeys(list(need) + args.codes))
    today = datetime.date.today().isoformat()
    rows, problems = [], []
    for code in codes:
        it = query(code)
        if it is None:
            problems.append("%s not found by the parts API" % code)
            rows.append({"lcsc": code, "error": "not found"})
            print("%-9s NOT FOUND" % code)
            continue
        json.dump(it, open(os.path.join(OUT, code + ".json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        s = summarise(code, it)
        s["queried"] = today
        # parts JLCPCB no longer sells or places (discontinued, replaced, blacklisted)
        s["orderable"] = str(it.get("isBuyComponent")) == "1" and not it.get("noBuyReason") and not it.get("mergedComponentCode")
        if not s["orderable"]:
            problems.append("%s: not orderable (isBuyComponent %s, %s, replaced by %s)" % (
                code, it.get("isBuyComponent"), it.get("noBuyReason"), it.get("mergedComponentCode")))
        s["product_type"] = it.get("componentProductType")
        if code in smd and str(s["product_type"]) != "0" and not args.standard:
            problems.append("%s: componentProductType %s, JLCPCB places it in Standard assembly only, not Economic" % (
                code, s["product_type"]))
        if code in need:
            qty, refs, comment = need[code]
            s["bom_qty"], s["bom_refs"], s["bom_comment"] = qty, refs, comment
            s["stock_needed"] = int(-(-args.boards * qty * 1.1 // 1))
            s["stock_ok"] = (s["stock"] or 0) >= s["stock_needed"]
            if not s["stock_ok"]:
                problems.append("%s (%s): stock %s < %d needed" % (code, refs, s["stock"], s["stock_needed"]))
        rows.append(s)
        print("%-9s %-24s %-26s %-18s %-6s stock %-9s %s%s" % (
            code, (s["mpn"] or "")[:24], (s["brand"] or "")[:26], (s["package"] or "")[:18], s["library"], s["stock"],
            "; ".join("%s=%s" % kv for kv in s["attrs"].items()),
            ("  need %d %s" % (s["stock_needed"], "ok" if s["stock_ok"] else "SHORT")) if "stock_needed" in s else ""))
    json.dump({"queried": today, "boards": args.boards, "parts": rows, "problems": problems},
              open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("problems:", problems or "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
