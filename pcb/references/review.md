# Pre-order review and report

Use this when asked whether a board is ready to order, or after any change before calling it ready. Work through the areas in order, check each item against its source, fix what you find in the generator, and rerun. Keep a running list of findings with the source for each; it becomes the report.

## Before starting

- Read the project's README for the rebuild flow, tool paths and the decisions already made. Treat its statements about the design as claims to check, not as facts.
- Note the rules the user set for the job (folders not to touch, no git, no installs, artwork to leave alone) and keep to them.
- Run the existing flow once unchanged and record the starting state: ERC, DRC, fab PROBLEMS, stock. A board that was "clean" before can still have problems the checks do not look for.
- Fetch every datasheet that is missing.

## 1. Schematic, pin by pin

Source: datasheets and vendor design guidelines. Details in schematic.md.

- Module or MCU pinout against the datasheet table; internal pins unused
- Strapping pins: required level, what holds them, with everything attached
- Reset or enable RC, boot and reset buttons
- USB: data lines to the right pins, CC resistors, VBUS, shield
- Regulator: capacitors and their type, dropout from the lowest input, dissipation and temperature
- Protection parts: pinouts, placement in the signal path
- Pull-ups, series resistors, their values against the bus
- LEDs: current from the datasheet's forward voltage
- Connectors: pin table against the real mating cable
- Test pads; no floating inputs; no shorted nets
- Firmware view: do the pin choices work in the framework (a throwaway compile test if allowed)

## 2. Footprints

Source: datasheet drawings, JLCPCB's footprints. Details in layout.md.

- Pads, pitch, pin 1, polarity for every part type
- CPL rotation and offset fitted against JLCPCB's footprint
- Connectors: pitch, hole, pin 1, key direction, the mate's orientation
- Clone parts against their own drawing
- Antenna area as the vendor asks

## 3. Board against the fab

Source: the fab's capabilities page, read now. Details in jlcpcb.md.

- Project rules at least as strict as the fab's; tighten where looser
- Track and space, via and drill, rings, hole to track, copper to edge, slots, non-plated holes
- Silkscreen line width and text height, silkscreen on pads
- Pours: pieces, islands, what holds each piece
- Power track widths as routed; sensitive pairs as routed
- DRC with `--severity-all --schematic-parity`: 0 violations, 0 unconnected, 0 footprint errors

## 4. Mechanics

- Plugs fit side by side and at corners; latches and fingers free
- Screw head and washer clearance at mounting holes
- Edge connectors flush and pluggable
- Buttons and LEDs reachable and visible
- 3D render without collisions; heights

## 5. Order files

- Regenerated from the current board
- Every gerber layer looked at; outline closed; drill units; mask and paste present
- BOM and CPL in the fab's format; every placed part has its part number; designators agree
- Hand-solder list complete
- Stock and prices refreshed for the quantity

## 6. Silkscreen

- Port numbers and pin labels against the netlist, on every edge of the board
- Legibility at the printed size
- Artwork within the rules and clear of pads and holes
- Order number handling per the fab's current page; say which

## 7. Whole flow, once more

After the last fix: every step of the rebuild flow, all renders, and you look at the renders. Then update the README: results of the last build with the date, anything that changed, the order sheet, the unverified list.

## Severity

Sort findings so the user sees what matters:

- **Would not work or would be damaged:** wrong pinout, mirrored connector, reversed polarity, missing pull-up on a strap, regulator outside its limits. Fix.
- **Fab would reject or build badly:** below a capability limit, unplaceable part, wrong CPL rotation, open outline. Fix.
- **Works worse than it should:** antenna placement, thin power tracks, dim LED, no heat-sink copper. Fix when it is cheap and inside the product decisions; otherwise report with the option.
- **Product decision that looks doubtful:** report with the alternative and its cost, leave as is.
- **Checked and correct:** list briefly, so the user knows what was looked at.

## The report

Start with the verdict in one sentence: ready to upload or not, the check results in a few words, the order total. Then:

**Problems found**: a table with the problem and the action, one row each. Then a short list of what was left as it is, with the reason.

**Final results**: ERC, DRC, the fab script's verdict, drill and outline figures, silkscreen minimums, pours, stock with the tightest part, any firmware test, and that the gerbers and renders were looked at. Numbers, not adjectives.

**Cost**: parts, fees, PCB, assembly, total and per board, and what is not included. Mark list prices as not quoted.

**Order sheet**: the table from jlcpcb.md, filled in, with the files to upload and the one that must not be uploaded.

**Unverified until a board is built**: everything that rests on a page, a calculation or an assumption instead of a measurement. Typical entries: prices not from a quote; placement not seen in the fab's preview; connector mate fit and wire colours; radio range; regulator temperature; LED brightness; no firmware run on the board; standby current.

Write it for someone who was not there: full sentences, the terms explained once, file paths as links. No decision is left as a question at the end; if one is open, it was asked at the start or you chose and said so.

## README sections a board project needs

- What the board is, in three sentences, with size, layers and what is on each side
- Rebuild: the commands in order, tool paths, environment variables
- Results of the last build, dated
- Design rules against the fab's, as a table
- Order files and the order sheet
- Cost for the usual quantity
- Parts: the BOM with reasons for non-obvious choices and the alternatives rejected
- Power: the budget, dissipation, behaviour on a short
- Pin assignment table (GPIO, net, connector pin), strapping pins
- Layout notes: placement logic, antenna, clearances
- Cables: mating parts, pin order and how it was derived
- Not verified
- Revision history, with older revisions in archive/

The README describes how things are now. Why something changed belongs in the revision table or the report.
