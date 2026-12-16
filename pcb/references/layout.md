# Footprints, layout, silkscreen and mechanics

## Contents

- Footprints
- Which way round a plug sits (worked example)
- Placement
- Antennas
- Routing
- Ground and pours
- Thermal
- Silkscreen
- Mechanics
- Panels
- Looking at the result

## Footprints

A footprint is right when it matches the part's drawing, and placeable when it matches the fab's idea of the part. Check both.

- Pad count, numbering, pitch, pad size and row spacing against the datasheet's recommended land pattern.
- Pin 1 and polarity marks: square pad or mark on the silkscreen outside the body, visible after assembly.
- Through-hole: hole = pin diagonal or diameter plus 0.2 to 0.3 mm, ring at least the fab's recommended value. Slots for flat tabs (USB shells) as slots, plated when they are soldered, and long enough for the fab's slot rule.
- Mounting pegs as non-plated holes of the drawing's size plus tolerance.
- Courtyard covering the body and, for connectors, the plug and what the fingers need.
- Exposed pads: paste split into windows on large pads, thermal vias where the datasheet asks.
- Clones of a known part (USB-C sockets, tact switches, JST-compatible headers): compare the clone's own drawing with the footprint. Take the dimension list: pitch, row distance, peg positions, shell tab positions, body size, pin position inside the body.
- JLCPCB's footprint for the LCSC number (`easyeda_fp.py`) is a second source for pad positions and the reference for CPL rotation and origin.
- 3D model: one that matches the body size, even a stand-in, so collisions and heights show in the render.

Change footprints in the project library (or the generator that writes it), not on the board. A board footprint that differs from its library gives a `lib_footprint_mismatch` warning and loses the change on the next library update.

KiCad's stock footprints draw silkscreen 0.12 mm wide, which is under JLCPCB's 0.15 mm. Widen it when loading footprints.

## Which way round a plug sits (worked example)

The heizkreis headers are vertical JST XH 3-pin. The user's sensors came with a plug fitted, and a photo showed the plug's face with the three contact windows, wires up: yellow, black, red from the left. To turn that into pad nets:

1. Colours to signals. DS18B20 probes use red supply, yellow data, black ground. A convention, so it goes into the unverified list until a meter confirms it.
2. Which face is in the photo. JST's XHP housing drawing shows the contact windows on the face opposite the two ribs.
3. How the plug mates. The ribs slide into the slots of the header's slotted wall. So the window face looks at the wall without slots.
4. The header on the board. In KiCad's B3B-XH-A footprint the slotted wall is on the -y side and pins 1, 2, 3 run along +x. Someone looking at the unslotted wall from outside sees pin 1 on the left.
5. Result: the left wire in the photo, yellow, lands on pin 1. Pin 1 = DQ, pin 2 = GND, pin 3 = 3V3.
6. Cross-check with a second fact: the housing's circuit-1 mark in the drawing agrees with the header's pin 1.
7. Failure analysis: had the plug been read mirrored, DQ and 3V3 would swap and GND stay in the middle, which stops the sensor working but does not destroy it.
8. Verify on the built board: read each header's pad nets and positions from the .kicad_pcb and check all three board edges, because headers are rotated per edge.

Do the same for any connector: mate's drawing, board footprint's orientation, one cross-check, failure analysis, verification on the output. Print the pin names on the silkscreen next to the connector so the board is the reference when someone crimps a cable.

## Placement

- Connectors first, at the edges, in the orientation their cables come from. Leave room for the plug body and fingers; check neighbouring plugs side by side with the housing's real width.
- Then the parts with rules: module with its antenna at an edge, regulator with room for copper, crystal next to its IC, decoupling capacitors at their pins, ESD parts at their connectors, bus pull-ups and series resistors near the port they belong to.
- Group by function so the board reads like the schematic.
- All assembled parts on one side when the assembly type is single-sided.
- Polarised parts in one or two orientations, which makes inspection easy.
- Keep parts 3 mm or more from V-cut or break-away edges and clear of mounting screws and washers.
- Tall parts not in front of things that must be reached (buttons behind a row of headers).
- Leave a free strip for text, the revision and test pads.

In a script, compute positions from a few named constants (pitch, edge inset, block origin) so a change in pitch moves labels and neighbours with it.

## Antennas

From the module vendor's hardware design guidelines, in order of preference:

1. The antenna hangs over the board edge, feed point nearest the edge.
2. If it cannot, the board is cut away under the antenna and on both sides of it.
3. At minimum, no copper on any layer under and around the antenna.

Also: about 15 mm of free space round the antenna from metal and from housing walls where possible; no cables, connectors, batteries or shields next to it; the USB connector and its cable as far away as the board allows. A PCB antenna inside a closed metal cabinet will not work whatever the layout; say so and offer the U.FL variant with an external antenna.

When you cut a notch, check the module's pads against the notch edge (copper-to-edge rule), remove footprint silkscreen that would lie in the air, and keep a pin-1 mark that is still on the board.

## Routing

- Assign module GPIOs with the module's pin positions in view, not only the pin functions. A slow bus on the pin next to USB D+/D- cannot keep a clearance rule from the pair and the router leaves it unconnected; move that function to a pin elsewhere on the module.

Net classes carry the intent, so the router and DRC both know it:

- Power: width for the current with margin. On 1 oz outer copper, 0.5 mm carries about 1.4 A at 10 °C rise (IPC-2221); 0.25 mm about 0.8 A. Short neck-downs at fine-pitch pads are fine when DRC's minimum allows them.
- Signals: 0.2 to 0.25 mm on two layers. Wider than the fab's minimum costs nothing and yields better.
- USB full speed: keep the pair together, short, away from switching nodes and from sensitive or noisy long lines (a clearance rule between the USB class and other classes does this). High speed and other impedance-controlled pairs: width and gap from the stackup calculator of the fab, reference plane unbroken underneath, lengths matched.
- Crystals: short, no signals underneath, ground around.
- Switching converters: the hot loop (input capacitor, switch, diode or low-side FET) as small as possible, feedback trace away from the inductor and switch node.
- High-impedance and analogue inputs away from digital edges.

After routing, read what you got: `board_report.py` lists widths per class and layer, the narrowest track, via sizes, and the length of the nets you name. The README's statements about widths and lengths come from this, each time.

Autorouter facts (Freerouting 2.x):

- Results differ run to run. Every check downstream reruns after every routing.
- It necks tracks down below the class width at pads (0.125 mm seen); widen afterwards to the board's minimum or DRC flags them.
- It does not know KiCad's copper-to-edge rule on inner corners of the outline; put a rule area along notches and cut-outs.
- Pours go in after routing; delete filled zones before exporting the DSN and add them back, or the router treats them as obstacles.
- Class-to-class clearances can be passed in the DSN as Specctra `class_class` rules.

## Ground and pours

- Ground pour on both layers of a two-layer board, stitched with vias on a grid and round the edge, so the top pour is not a set of flaps.
- After filling, count the pieces per layer and what holds each one: a via or through-hole pad (good), only an SMD pad (acceptable, check it is not a long sliver), nothing (an island; remove it or stitch it). `board_report.py` prints this.
- Keep the return path under fast or sensitive signals unbroken; when a track must cross a split, add a stitching via pair next to it.
- Thermal relief on pads that are hand-soldered; solid connection on pads that carry heat or high current (regulator tab).
- No pour under antennas, and keep-outs round mounting holes for screw heads.
- Remove dead copper islands (KiCad's island removal on) unless they are stitched.

## Thermal

- A regulator's tab or exposed pad is its heat sink: connect it to as much copper of the tab's net as fits, on the same layer, with vias to a pour on the other layer if that net has one there.
- Work out the temperature (schematic.md) and compare with the copper area the datasheet's thermal resistance assumes.
- Keep heat sources away from temperature sensors and electrolytic capacitors.

## Silkscreen

- Fab minimums (JLCPCB: line 0.15 mm, text height 1.0 mm, 0.15 mm clear of pads). Legible in practice: height 1.0 mm with 0.15 mm strokes for dense labels, 1.2 to 1.5 mm where there is room.
- What must be printed: connector names and pin functions, port numbers, polarity of anything a user connects, button and LED names, test pad names, board name and revision. Leave out reference designators on dense boards if they do not fit at legal size; the assembly drawing has them.
- Text does not overlap pads, holes, vias that are not tented, or other text. DRC with all severities reports silk overlap and silk over the board edge; fix by moving text, not by lowering the severity.
- When a label changes length ("DQ" to "GND"), neighbours may collide. Rerun DRC after any text change.
- Labels generated from the same table as the netlist, so they cannot disagree with it.
- Artwork: every stroke and gap at or above the line minimum, enclosed white or dark areas (counters of letters) 0.3 mm or more, kept off pads and holes. Vias under artwork should be tented.
- Artwork area: compute the free rectangle from the through-hole pads, holes and keep-outs on that side before drawing, give it to whoever draws, and keep connectors out of it (the fab script can check that no THT pad is open inside it).
- Back-side artwork is drawn as seen from below and mirrored on the way in (x = board width - u).
- Captions from a TTF: take glyph outlines with fontTools, flatten the curves, keep counters as holes. At 1.5-2.5 mm cap height a heavy font (Impact) closes its counters; shrink the outlines slightly and add letter spacing until counters and gaps pass the minimum.
- A picture from a photo (a meme the user supplies): tracing the photo's edges gives bent, inconsistent perspective, because phone photos are distorted. Build the scene in 3D (room, objects as boxes, sizes in metres), fit one pinhole camera to the photo's main lines, project, remove hidden lines, and clip at the picture rectangle. If the user marks an object's outline on the photo, fit the object to it. Compare on an overlay of the drawing over the photo. A frame line around the picture is optional; the user dropped it.
- Order number: JLCPCB's rules on this changed in 2026 (see jlcpcb.md). Check the current page before adding or leaving out a placeholder.

## Mechanics

- Mounting holes: 3.2 mm for M3, non-plated unless they are ground connections, with a copper and part keep-out for the screw head or washer (M3 pan head about 6 mm, washer 7 mm). Compute the distance from the keep-out to the nearest part and pad.
- Outline closed, on Edge.Cuts only, inner corners with a radius the router bit can cut (1 mm bit, so 0.5 mm radius minimum; a sharp inner corner in the file comes out rounded).
- Connectors at the edge: how far the body overhangs or sits back, checked from the drawing (a USB-C mid-mount or edge socket has a defined position relative to the edge), so the plug seats fully through a housing wall.
- Plugs side by side: housing width against header pitch, latches and fingers.
- Height: tallest part per side from the 3D models, against the housing.
- Board thickness for edge connectors and card slots.
- Collisions: look at the 3D render from the top, at an angle and from the side.

## Panels

For more than a handful of small boards, a panel lowers handling cost and is needed by assembly below a certain board size. JLCPCB can panelise for a fee, or take your panel: V-cuts for straight edges between rectangular boards (keep copper 0.4 mm from the cut, parts further), mouse bites for other shapes, rails of 5 mm with tooling holes and fiducials for Standard assembly. Keep the panel within the fab's size steps and the assembly line's limits, and generate it by script from the single board so it cannot drift.

## Looking at the result

Renders and gerber pictures are part of the check, and you look at them yourself:

- Top, bottom, an angled view and a side view from kicad-cli (commands in kicad-scripting.md).
- Each gerber layer from the zip that will be uploaded (`gerber_view.py`).
- Look for: labels readable and next to the right thing, pin-1 marks visible, parts not overlapping, connectors facing outward, nothing over the antenna, mask openings on every pad, paste only on SMD pads, back paste empty when nothing is placed there, the outline with all cut-outs, holes where the drawing has them.
- Crop and enlarge dense areas; a full-board picture hides 1 mm text.
