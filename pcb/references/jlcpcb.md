# JLCPCB: capabilities, assembly, files, cost, order sheet

The figures here were read from JLCPCB's pages on 2026-12-13. They change. When an order depends on one, read the page again and correct this file.

Sources:

- PCB capabilities: jlcpcb.com/capabilities/pcb-capabilities
- Assembly prices and types: jlcpcb.com/help/article/pcb-assembly-price and the assembly FAQ in the help centre
- Order number on the board: jlcpcb.com/help/article/how-to-mark-on-pcb (the article was called "How to remove order number" earlier)
- Parts: jlcpcb.com/parts, and the search API the bundled scripts use

## Contents

- Capabilities and the design rules to set
- Assembly types
- Fees and the cost formula
- Parts classes and stock
- Order files
- CPL rotation and offset
- Order number and marks
- The order sheet
- At the website
- What not to do

## Capabilities and the design rules to set

Standard 1 oz boards, 1 to 2 layers unless noted. "Rule" is what to put into the KiCad project so DRC enforces it with margin.

| Item | JLCPCB | Rule to set |
|---|---|---|
| Track width / spacing, 1-2 layers | 0.10 / 0.10 mm | 0.15 / 0.15 mm; net classes 0.2 mm spacing |
| Track width / spacing, 4+ layers | finer than 2 layers; read the page | at least the 2-layer rule unless the design needs less |
| Via hole / diameter | 0.15 / 0.25 mm minimum; holes of 0.3 mm and up at no extra cost | 0.3 / 0.6 mm |
| Via annular ring | follows from hole and diameter above | 0.15 mm |
| Plated component hole ring | 0.18 mm minimum, 0.25 mm recommended | 0.2 mm (custom rule on pads with holes over 0.4 mm) |
| Plated hole to track | 0.28 mm, 0.35 mm recommended | 0.3 mm hole clearance |
| Via hole to track | 0.2 mm | covered by the above |
| Hole to hole | 0.45 mm between pad holes | 0.5 mm |
| Plated slot | 0.5 mm wide, length at least twice the width | check slots in footprints |
| Non-plated hole | 0.5 mm minimum | |
| Copper to routed edge | 0.2 mm | 0.3 mm |
| Copper to V-cut | more than to a routed edge; read the page when panelising | |
| Silkscreen line / text height | 0.15 mm / 1.0 mm | text height 1.0, thickness 0.15; check graphics separately |
| Silkscreen to pad | 0.15 mm | 0.15 mm |
| Solder mask bridge | 0.10 mm (green; other colours more) | |
| Board thickness | 0.4 to 2.0 mm standard steps, 1.6 mm default | |
| Cheapest price class | 1-2 layers within 100 x 100 mm, 5 pieces | keep the outline inside it |

In .kicad_pro: `board.design_settings.rules` takes `min_clearance`, `min_track_width`, `min_hole_clearance`, `min_hole_to_hole`, `min_copper_edge_clearance`, `min_via_diameter`, `min_through_hole_diameter`, `min_via_annular_width`, `min_text_height`, `min_text_thickness`, `min_silk_clearance`. The board file carries the same values in its design settings; set both from one place in the generator.

DRC checks text height but not the width of silkscreen graphics. Check those in the fab script or with board_report.py.

## Assembly types

**Economic PCBA:** single side, 2 to 50 pieces, board thickness 0.8 to 1.6 mm, a limited set of colours and finishes (green with HASL or ENIG among them on 1.6 mm), parts from the Basic and Extended lists, no edge rails or fiducials needed, JLCPCB adds tooling holes. Cheapest; use it whenever the board fits.

**Standard PCBA:** both sides, larger quantities, all colours and thicknesses, through-hole assembly, tighter parts, needs fiducials and often edge rails or a panel for small boards. Higher setup fees.

Parts that Economic assembly cannot place (some connectors, tall or odd parts) are marked on the part's page; the upload step also flags them. In the parts API they have `componentProductType` 2 instead of 0. Every bottom-terminated module has it: all ESP32 MINI modules (C3, C6, H2), while the castellated WROOM modules (ESP32-C3-WROOM-02, ESP32-C6-WROOM-1) have 0. jlc_parts.py reports such a BOM line as a problem; pass --standard for a Standard assembly order. A module chosen for its size can force Standard assembly, so check this before drawing the board around it.

## Fees and the cost formula

Economic PCBA, late 2026:

| Fee | Amount |
|---|---|
| Setup | $8.18 per order |
| Stencil | $1.53 per order |
| Extended part type (feeder loading) | $3.09 per distinct Extended part (quoted 2026-12; was $3.07); Basic and Preferred Extended are free. Count only fee-bearing types: a fab script that counts every `expand` record overstates the fee |
| SMT joint | $0.0016 per joint |
| Bare PCB, 2 layers within 100 x 100 mm, 5 pieces | $2.00 list price (a special offer, check the quote) |

Order total = parts at the price break for the quantity + extended types x fee + PCB + setup + stencil + joints x boards x joint fee. Shipping, duties and taxes come on top; name them as not included.

Parts are bought in the quantity placed plus JLCPCB's attrition for small parts; the stock check uses boards x quantity x 1.1.

The fab script in the example project prints this breakdown into fab/checks.txt from the cached parts records. Keep the fee constants at the top of the script with the date they were read.

## Parts classes and stock

- `componentLibraryType` in the API: `base` (Basic), `expand` (Extended). Preferred Extended parts are fee-exempt in Economic assembly; the example's fab script reads the flag from the record (see its part_info and cost functions).
- Orderable: `isBuyComponent` is "1", no `noBuyReason`, no `mergedComponentCode` (a part replaced by another number). jlc_parts.py reports a part that fails any of these.
- Stock: `stockCount`. Modules and connectors go to zero for weeks. Query on the day of the order and name the tightest part in the report.
- Prices: the record holds price breaks; take the one for boards x quantity.
- A part not in JLCPCB's stock can be pre-ordered into "My Parts" from LCSC or elsewhere (global sourcing), which takes one to two weeks. Mention it as the way out when the cheapest part is out of stock; do not assume it.

## Order files

What gets uploaded:

1. **Gerber zip**: F.Cu, B.Cu (and inner layers), F/B mask, F/B paste, F/B silkscreen, Edge.Cuts, plus Excellon drill files for plated and non-plated holes in millimetres. Protel extensions (.gtl, .gbl, .gts, .gbs, .gto, .gbo, .gtp, .gbp, .gm1, .drl) are recognised without questions. All files share one origin.
2. **BOM** (CSV or XLSX), columns `Comment, Designator, Footprint, LCSC Part #`. One line per part type, designators comma-separated in one quoted cell. The LCSC number is what JLCPCB matches on; with it the other columns are descriptive.
3. **CPL** (CSV), columns `Designator, Mid X, Mid Y, Layer, Rotation`. Coordinates in mm with the unit suffix or plain numbers, same origin as the gerbers, Layer `Top` or `Bottom`, rotation in degrees counter-clockwise.

Only parts JLCPCB should place go into BOM and CPL. Hand-soldered parts go into a separate list (same columns plus quantity) that is not uploaded and serves as the LCSC shopping list.

KiCad export settings that have worked (kicad-cli 10):

```
kcli pcb export gerbers --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts \
     --subtract-soldermask --no-x2 --use-drill-file-origin --check-zones -o out/ board.kicad_pcb
kcli pcb export drill --format excellon --excellon-separate-th --generate-map --map-format gerberx2 \
     --drill-origin plot -u mm -o out/ board.kicad_pcb
kcli pcb export pos --format csv --units mm --side both --use-drill-file-origin -o pos.csv board.kicad_pcb
```

`--check-zones` refills the pours before plotting, so a stale fill cannot reach the fab. `--subtract-soldermask` cuts silkscreen off pads. The aux (drill file) origin at the board's bottom-left corner gives positive coordinates everywhere.

Checks the fab script runs on its own output, each of which has caught or would catch a real fault:

- the zip holds every needed layer, none empty that should have content, back paste empty when nothing is placed on the back
- drill files say METRIC, tool sizes at or above the fab's minimum, hole counts equal to the board's pads and vias, plated and non-plated separate
- the outline is closed and has the intended size
- silkscreen graphics and text at or above the minimums
- no forbidden text (order number placeholder, see below)
- every placed part has an LCSC number; every BOM designator is in the CPL and the other way round
- hand-solder list complete
- CPL fit against JLCPCB's footprints

## CPL rotation and offset

JLCPCB rotates its own footprint of the part by the CPL angle about its own origin. KiCad's footprint may have a different zero orientation (SOT-23, SOT-223, tantalum, connectors) and a different origin (connectors with the origin at pin 1 or at the body centre). So a per-part correction table `{LCSC: (rotation offset, dx, dy)}` turns KiCad's position file into the CPL.

Do not guess the table. `jlc_fit.py` in the example project fetches JLCPCB's footprint for each LCSC number (`easyeda_fp.py`), maps its pads onto the board's pads by pin function, and fits rotation and origin; `--derive` prints the corrections and the normal run fails the build when the CPL would put a part's pads somewhere else or a non-equivalent rotation fits as well. Bottom-side parts mirror: the rotation becomes 180 minus KiCad's, and x offsets change sign.

The fit proves geometry against JLCPCB's library, not against their placement preview. In the report keep "confirm pin 1 and polarity in the placement preview" as a step for the user, with a small table of where pin 1 or the cathode of each polarised part points on the board.

## Order number and marks

Since May 2026 JLCPCB prints no order number and adds no mark by default. The help page says not to put a "JLCJLCJLCJLC" placeholder on the silkscreen any more. Before that date the choices were a placeholder text where the number should go, or a paid or free "remove" option. Read the page before each order, because this has changed twice; then state in the report which handling you chose and why.

## The order sheet

Put this table into the README and the report, filled in for the board.

| Setting | Value |
|---|---|
| Gerber file | fab/jlcpcb-order/<name>-gerbers.zip |
| Base material, layers | FR-4, 2 |
| Dimensions, quantity | from the zip; 5 |
| Product type, delivery format | Industrial/consumer electronics; single PCB |
| Thickness | 1.6 mm |
| Colour, silkscreen | green, white |
| Surface finish | LeadFree HASL (ENIG for fine pitch, exposed contact pads or long shelf life) |
| Outer copper, via covering | 1 oz, tented |
| Mark on PCB | per the current help page |
| Castellated holes, edge plating, gold fingers, impedance control | no |
| PCB assembly | Economic or Standard; side; quantity; tooling holes added by JLCPCB; confirm parts placement: yes |
| BOM, CPL | the two CSV files |
| Parts not placed | which, and why |

Surface finish: lead-free HASL is the default for through-hole and 0603-and-up boards. ENIG is flat and suits fine pitch (0.5 mm and below), QFN and BGA, edge contacts and battery contact pads, at a surcharge. Leaded HASL is cheapest and not RoHS-compliant, so not for anything sold in the EU.

Colour: green is the cheapest and fastest, with the finest mask bridges. Other colours cost time or money and Economic assembly restricts them.

## At the website

The user does this; you prepare it. In order: upload the zip, check that the detected size and layer count are right, set the options from the order sheet, turn on assembly, upload BOM and CPL, look at the parts list for unmatched or out-of-stock lines, look at the placement preview for rotation of every polarised part, then the quote. "Confirm parts placement" makes JLCPCB's engineers send the placement for approval before production, which catches what the preview hides; it is worth its small fee on a first order.

## What not to do

- Do not upload, quote with an account, or order. Reading public pages and the parts API is fine.
- Do not disguise requests to get past a site's refusal. If a page or a datasheet host refuses a plain request, use another source (the LCSC datasheet link through fetch_datasheets.py often works for parts of other makers) or ask.
- Do not take a price or a fee from memory into a report. Query it or mark it as the list price of a given date.
