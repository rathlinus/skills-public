# Scripted KiCad: the flow, the tools, the traps

Written for KiCad 10 on Windows. `kpy` = `"C:\Program Files\KiCad\10.0\bin\python.exe"` (KiCad's Python with pcbnew), `kcli` = `"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"`. Plain `python` cannot import pcbnew.

## Contents

- Project layout
- The rebuild flow
- What each script in the example does
- Starting a new board from the example
- kicad-cli commands
- pcbnew recipes
- Custom design rules
- Freerouting
- Traps met so far
- Working rules for changes

## Project layout

```
project/
  README.md                 how it works, rebuild flow, results of the last build, order sheet, not verified
  project.kicad_pro/.kicad_sch/.kicad_pcb/.kicad_dru      generated
  project.net               generated netlist (board script reads it)
  scripts/                  the generators; the only place fixes go
    checks/                 JLCPCB tools and the CPL fit
  lib/                      project symbol and footprint libraries, 3D models, artwork data
  datasheets/               every part's datasheet as fetched
  fab/                      erc.rpt, drc.rpt, checks.txt, route/, jlc_parts/, jlc_footprints/
    jlcpcb-order/           gerber zip, BOM, CPL, hand-solder list: the upload folder
  renders/                  top, bottom, angled, side
  archive/rev-x/            older revisions with their order files and scripts
```

## The rebuild flow

From the project folder, in this order (the example's README has the exact lines):

```
python scripts/gen_lib.py                 # project footprint library from KiCad's footprints plus edits
python scripts/<name>_sch.py              # schematic sheets, .kicad_pro with rules and net classes, .kicad_dru
kcli sch erc --severity-all -o fab/erc.rpt <name>.kicad_sch
kcli sch export netlist -o <name>.net <name>.kicad_sch
kpy scripts/<name>_board.py               # outline, holes, placement, keep-outs, pours, silkscreen (unrouted)
kpy scripts/route.py 30                   # Freerouting, zone fill, ground stitching
kcli pcb drc --severity-all --schematic-parity -o fab/drc.rpt <name>.kicad_pcb
kpy scripts/<name>_fab.py                 # order files, cost, order-file checks, CPL fit; ends with PROBLEMS
python scripts/checks/jlc_parts.py --boards 5
kcli pcb render ...                       # top, bottom, angled, side
```

Chain the steps in one shell command with a log file when rerunning, and read the summary lines: ERC messages, route.py's "unconnected", DRC's three "Found" lines, the fab script's PROBLEMS line and exit code, jlc_parts' problems line. The reports are written in KiCad's interface language (German on the machine these notes come from), so grep for "Found" and the rule names in brackets, which stay English.

route.py needs `FREEROUTING_JAR` and `FREEROUTING_JAVA` in the environment (the path of the Freerouting jar and of the java executable that runs it). Nothing is installed.

## What each script in the example does

In assets/example-heizkreis-lite/scripts:

| File | Role | Reuse |
|---|---|---|
| sexp.py | S-expression parser and writer for KiCad files | as is |
| schlib.py | Schematic writer: places symbols on sheets, gives every pin a wire stub with a label or power symbol | as is; set PROJECT, PROJLIB, UUIDs, power nets |
| gen_project.py | Base .kicad_pro (severities, defaults) | as is, then override the rules |
| gen_lib.py | Copies KiCad footprints into the project library and edits them (courtyards, silkscreen, models) | pattern |
| heizkreis_lite_sch.py | The parts list with pin-to-net dictionaries, net classes, the rule file | pattern; this is the design |
| heizkreis_lite_board.py | Outline, placement from constants, rule areas, zones, silkscreen text and artwork | pattern |
| route.py | DSN export, Freerouting, SES import, widening of necked tracks, fill, stitching vias, island vias, joining stray ground pads | mostly as is; file names and pour outline |
| heizkreis_lite_fab.py | Gerbers, drill, position file, BOM, CPL with corrections, hand-solder list, cost, heights, order-file checks | mostly as is; names, fees, corrections |
| checks/jlc_fit.py | Fits the CPL against JLCPCB's footprints | file names and the pad-mapping notes per part |
| checks/jlc_parts.py, jlc_search.py, fetch_datasheets.py, easyeda_fp.py | JLCPCB parts API, datasheets, footprints | generic copies are in the skill's scripts/ |
| meme.py | Back-side artwork: a 3D scene through a fitted pinhole camera with hidden lines removed, Impact captions as glyph polygons, gap and counter checks, writes the JSON that silk_art.py takes | pattern for any picture artwork |

## Starting a new board from the example

1. Copy the scripts folder, rename the project-specific files, and replace the project name in paths and docstrings.
2. Write the parts list in the schematic script from the requirements; keep the per-part comments with datasheet facts.
3. Set the rules in the project step from jlcpcb.md's table.
4. Replace placement with the new board's constants and blocks. Run the board step early and look at a render before routing.
5. Derive the CPL corrections with `jlc_fit.py --derive` once footprints are final; do not carry corrections over from another board without the fit.
6. Keep the fab script's checks and add one for anything board-specific that must not regress.

## kicad-cli commands

```
kcli sch erc --severity-all -o fab/erc.rpt name.kicad_sch
kcli sch export netlist -o name.net name.kicad_sch
kcli sch export pdf -o fab/name-sch.pdf name.kicad_sch
kcli pcb drc --severity-all --schematic-parity -o fab/drc.rpt name.kicad_pcb
kcli pcb drc --format json --severity-all -o fab/drc.json name.kicad_pcb        # for scripts
kcli pcb render --side top    --width 2400 --height 1500 --zoom 1.55 --quality high --background opaque -o renders/top.png name.kicad_pcb
kcli pcb render --side bottom --width 2400 --height 1500 --zoom 1.55 --quality high --background opaque -o renders/bottom.png name.kicad_pcb
kcli pcb render --side top --width 2400 --height 1600 --zoom 0.9 --rotate "-45,0,30" --perspective --quality high --background opaque -o renders/iso.png name.kicad_pcb
kcli pcb render --side front --width 2600 --height 700 --zoom 2.0 --quality high --background opaque -o renders/side-front.png name.kicad_pcb
```

Gerber, drill and position exports are in jlcpcb.md. `--schematic-parity` makes DRC compare the board with the schematic (missing or extra footprints, wrong nets); it is what proves the board still matches after a script change. Adjust zoom to the board size; crop renders with Pillow to look at details.

## pcbnew recipes

Units are nanometres: `pcbnew.FromMM(x)`, `pcbnew.ToMM(v)`. Board coordinates have y downward. The example draws the board at a page offset (30, 30) and sets the aux origin at the bottom-left corner for the exports.

```python
board = pcbnew.LoadBoard(path)                      # or pcbnew.NewBoard(path)
fp = board.FindFootprintByReference("U1")
fp.GetPosition(), fp.GetOrientationDegrees(), fp.GetFPIDAsString()
for pad in fp.Pads(): pad.GetNumber(), pad.GetNetname(), pad.GetPosition(), pad.GetSize(pcbnew.F_Cu), pad.GetDrillSize()
for t in board.GetTracks():                         # tracks and vias together
    t.GetClass() in ("PCB_TRACK", "PCB_VIA", "PCB_ARC"); t.GetWidth(); t.GetNetClassName(); t.GetLayerName(); t.GetLength()
for z in board.Zones(): z.GetIsRuleArea(); z.GetZoneName(); z.GetFilledPolysList(layer).OutlineCount()
pcbnew.ZONE_FILLER(board).Fill(board.Zones())       # refill before saving or measuring
pcbnew.ExportSpecctraDSN(board, dsn); pcbnew.ImportSpecctraSES(board, ses)
board.GetDesignSettings()                           # m_TrackMinWidth, m_MinClearance, m_HoleClearance, ...
pcbnew.SaveBoard(path, board)
```

- Rule area: `z.SetIsRuleArea(True)`, then `SetDoNotAllowTracks/Vias/ZoneFills/Pads/Footprints`. Zone connection style per zone: `SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)` for solid, thermal otherwise; zone priority decides which pour wins where two overlap.
- API names move between KiCad versions (`GetWidth(layer)` on vias, `GetSize(layer)` on pads in 9 and 10). When a call fails, `dir()` the object rather than guessing.
- Loading a footprint from a library: `pcbnew.FootprintLoad(pretty_dir, name)`; set reference, value, fields (LCSC), position, orientation, then `board.Add(fp)`. Nets come from the netlist: create `NETINFO_ITEM`s and assign per pad.
- Verify on the output. After a change that should alter nets or positions, read them back from the saved board in a few lines of pcbnew and print them. The script saying so is not evidence.

## Custom design rules

The .kicad_dru file holds what the project settings cannot express:

```
(version 1)
(rule "pth_annular_ring"
    (condition "A.Type == 'pad' && A.isPlated() && A.Hole_Size_X > 0.4mm")
    (constraint annular_width (min 0.2mm)))
(rule "onewire_usb_distance"
    (condition "A.NetClass == 'ONEWIRE' && B.NetClass == 'USB' && A.Type != 'pad' && B.Type != 'pad' && !A.intersectsCourtyard('U1') && !B.intersectsCourtyard('U1')")
    (constraint clearance (min 1.0mm)))
```

Mains boards get a creepage rule between the mains and low-voltage net classes the same way. A rule that the router must also respect has to be passed to it separately (class_class clearance in the DSN, or a rule area).

## Freerouting

`java -jar freerouting.jar -de board.dsn -do board.ses -mp <passes> -l en`. The wrapper in the example:

- deletes existing unlocked tracks and all filled zones before the DSN export (with a ground pour in the DSN, Freerouting treats ground as a plane and leaves pads the real fill cannot reach)
- adds class-to-class clearances to the DSN text
- imports the session, widens tracks under the board's minimum, refills zones
- adds stitching vias on a grid where they fit, one via into every pour piece that has none, and joins ground pads DRC still reports as unconnected
- prints `unconnected: N`; anything but 0 means more passes, a placement change, or a hand-written track in the script

Thirty passes are enough for a two-layer board with a few hundred connections. If routing fails to complete, look at placement first: a part turned 180 degrees or a connector's pin order often untangles a whole bus.

## Traps met so far

| Symptom | Cause | Fix |
|---|---|---|
| DRC `track_width` errors at fine-pitch pads after routing | Freerouting necks down below the board minimum | widen in the route wrapper after import |
| DRC `copper_edge_clearance` at an inner corner of the outline | Freerouting does not apply the edge rule there | rule area 0.4 mm round notches and cut-outs |
| DRC `lib_footprint_mismatch` | footprint edited on the board, not in the library | move the edit into the library generator |
| DRC `silk_edge_clearance` after changing the outline | footprint silkscreen now hangs over an edge | remove or move it in the library footprint |
| DRC `silk_overlap` after renaming labels | longer text reaches its neighbour | move the neighbour; rerun DRC after every text change |
| Fab check flags a pour piece | piece held only by an SMD pad, or by nothing | tell the two apart; stitch or remove the second kind |
| `UnicodeEncodeError` printing part data | cp1252 console and "Ω", "µ", "℃" | `sys.stdout.reconfigure(encoding="utf-8")` |
| PDF gives no text | drawing-only or Chinese fonts | render the page with pymupdf and read the image |
| A script edit silently did nothing | a multi-replace helper asserted on the first miss and wrote nothing | check the file changed (grep) before rerunning the flow |
| README figures wrong after a rerun | routing changed | reread lengths, counts and pieces from the new board |
| Filled silkscreen polygons land 30 mm away from the lines drawn next to them | polygon points built with raw `FromMM` while lines went through the helper that adds the page offset | send every coordinate through one helper; scripts/silk_art.py does |
| Letters render solid, counters filled | `SHAPE_POLY_SET` holes added but not fractured | `NewHole()`, `Append(x, y, 0, hole)`, then `Fracture()` before `SetPolyShape` |
| Artwork changed, board already routed | rerunning the board generator would drop the routing | apply the art to the routed board (silk_art.py, or a generator function that first removes its own shapes), then DRC and fab again |
| Freerouting breaks a net-class clearance DRC enforces | the DSN carries no custom `.kicad_dru` rules | write the class-to-class clearance into the DSN (the wrapper does) and keep DRC as the judge |
| Windows paths in shell strings turn into escapes | `\U`, `\t` in printf or echo -e | write files with a quoted heredoc or the Write tool |

## Working rules for changes

- Change the generator, rerun from the earliest step the change touches, through to the renders.
- One change at a time when a rerun is cheap; DRC tells you which change broke what.
- Never lower a DRC or ERC severity or add an exclusion to reach zero. If a rule is wrong for the board, change the rule with a comment saying why.
- Keep generated files and their generators in step; a hand edit in a generated file gets a note in the README or, better, moves into the script.
- Obsolete files go to archive/, not to the bin.
- A rework stopped halfway (the user changed course, a worker was cancelled) leaves the generators, the KiCad files and the order folder out of step. List what changed since the last good fab run (`find . -newer fab/checks.txt`), run DRC to see the state, and tell the user whether the order files still match the last checked build. Don't silently finish or revert it.
- Temporary analysis scripts, unzipped gerbers and pictures live in the session's scratch folder, not in the project.
