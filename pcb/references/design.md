# Requirements, architecture and part choice

## Contents

- What to pin down first
- Questions that are the user's
- Architecture choices
- Choosing parts at JLCPCB
- Reading a datasheet
- Margins worth having
- Cost thinking for small orders
- Revisions and the archive

## What to pin down first

Write these into the README before drawing anything; most later mistakes trace back to one of them being assumed.

- Function: what the board measures, switches, drives or talks to, and through which firmware (ESPHome, Zephyr, ESP-IDF, bare metal).
- Supply: source (USB 5 V, 24 V DC, battery, mains), its range, the peak and average current of every consumer, what happens on a short.
- Every connector: what plugs in, from which side, its mate's part number, the pin order of the existing cable, how often it is plugged.
- Environment: temperature where it sits (a manifold cabinet reaches 50 °C), moisture, a metal enclosure round a radio, vibration.
- Mechanics: outline, mounting holes and screw size, height limits, which edges must stay reachable, the housing if there is one.
- Quantity and budget: 5 prototype boards and 500 boards lead to different part choices.
- Safety class: anything above 50 V AC or 120 V DC is a different kind of project (creepage, clearance, fusing, isolation, standards). Say so and get the insulation concept settled first. Selling a device brings CE, RED for radios and battery rules; that is a question for the user, not something a layout solves.

## Questions that are the user's

Ask these at the start, with a recommendation first, and keep working on what does not depend on them.

- Radio and MCU family, when the firmware does not fix it.
- Supply and connector families.
- Board size, mounting, housing.
- Assembled by the fab or by hand; which parts the user is willing to solder.
- Colour and finish only when they cost money or the board is shown to customers.
- Text or artwork on the board.

Everything else (resistor values, package sizes, which regulator of several equal ones, design rules, test pads) is yours to decide.

## Architecture choices

**Module or chip.** A certified radio module with a PCB antenna or U.FL connector costs a little more than the bare chip and removes the RF layout, the crystal, the matching network and most of the certification risk. For small runs always take the module. Take the U.FL variant when the board goes into metal.

**Regulator.** A linear regulator is right when (Vin - Vout) x I stays well under a watt: 5 V to 3.3 V at 100 mA average is 0.17 W. Above that, or from 12 V and 24 V, use a buck converter and follow its datasheet layout to the letter. Check dropout at the lowest input (USB can be 4.75 V at the port and less at the end of a cable), the output capacitor's type and ESR range (old LDOs such as the AMS1117 need tantalum or a ceramic with series resistance for stability; modern ones are stable with ceramics), and the quiescent current for battery devices.

**Layers.** Two layers are enough for a module, a regulator and slow signals. Go to four when there is a bare RF chip, a switching converter above an amp, DDR or other fast buses, or when a two-layer ground pour cannot stay in one piece. At JLCPCB four layers within 100 x 100 mm cost a few dollars more for five boards, so do not fight for two layers at the price of a broken ground.

**Protection, by what the port faces.** A port a person touches or a cable leaves the housing through gets ESD protection (a TVS array on USB data, clamp diodes or TVS on sensor lines) close to the connector. A supply input a user can reverse gets reverse protection. Outputs that leave the board get a series resistor or a resettable fuse when a short would take the whole rail down; if you leave it out, write down what happens on a short.

**Test and bring-up.** Give every rail and the serial or debug lines a test pad with a label. Add a power LED and one firmware-controlled LED. Boot and reset buttons on anything with a bootloader strap. These cost cents and save the first evening.

## Choosing parts at JLCPCB

JLCPCB places parts from its own stock. Three classes matter for cost:

- **Basic:** no fee. A few hundred common parts (0402 to 1206 resistors and capacitors, common diodes, transistors, a few regulators and logic ICs).
- **Preferred Extended:** in stock on feeders, no fee in Economic assembly.
- **Extended:** a feeder loading fee per distinct part type per order (about $3 in 2026). Five extended types add about $15 to an order of any size.

So for five boards, a $0.05 extended part costs $3.05, and a Basic part at $0.20 is cheaper. For 500 boards it turns round. Work it out for the real quantity.

Procedure for each part:

1. `python scripts/jlc_search.py "keyword" --basic`, then without `--basic`. Search by value and package ("10uF 0805 25V"), by function ("LDO 3.3V SOT-223") and by a known part number.
2. Prefer in this order: Basic, Preferred, Extended with deep stock. Take stock in the tens of thousands over a part with a few hundred left; it will be gone by the next order.
3. Fetch the datasheet (`fetch_datasheets.py`) and read it. A search hit's title is not a specification.
4. Put the LCSC number into the schematic as a field on the symbol, so BOM, CPL and the stock check all come from one place.
5. For a part where the cheapest clone differs mechanically from the original (connectors, switches, USB sockets), compare its drawing with the footprint dimension by dimension. A shell peg 0.2 mm off does not go into the board.

Through-hole parts: JLCPCB's Economic assembly is SMD on one side. Through-hole parts are either hand-soldered (keep them in a separate list with their LCSC numbers so they can be ordered from LCSC) or need Standard assembly with wave or hand soldering fees. Decide per board; for 20 connectors on 5 boards hand soldering is the cheap answer.

Record in the README why each non-obvious part was chosen and which cheaper ones were rejected and why. The next revision starts from that list.

## Reading a datasheet

For every active part and every connector, take from the datasheet itself:

- The pin table for the exact package and variant. Modules of one family differ in pinout (WROOM-02 vs MINI-1); regulators of one name differ between vendors (the tab of a SOT-223 is the output on an AMS1117 and ground on others).
- Absolute maximum and recommended ratings for every pin you use.
- The reference circuit and the reasons given for each part in it.
- Required capacitors: value, type, ESR, placement distance.
- Thermal data: junction-to-ambient resistance, and the copper area it assumes.
- The recommended land pattern and the mechanical drawing with tolerances.
- For modules: boot strapping pins and their defaults, pins used internally (flash, crystal), antenna keep-out and placement guidance, current peaks.

When a PDF has no extractable text (many Chinese connector drawings), render the page to an image and read the drawing. Note the page you took a figure from; a reviewer will ask.

Vendor hardware design guidelines (Espressif's, Nordic's, ST's application notes) carry the rules that are not in the datasheet: strapping pin behaviour, RC values on enable pins, antenna placement, USB series resistors. Read the one for the chip family once per project.

## Margins worth having

- Capacitor voltage rating at least twice the working voltage for ceramics (they lose capacitance under bias: a 10 µF 6.3 V 0603 at 5 V is a few µF), and for a USB input something that survives the hot-plug overshoot of a long cable (16 or 25 V).
- Resistor power under half the rating.
- Regulator current at least 1.5 times the peak load.
- Track width for twice the expected current, where room allows.
- Connector current rating above the fuse or current limit behind it.
- Junction temperatures with 20 °C to spare at the highest ambient.

## Cost thinking for small orders

The order total for a prototype run is dominated by fixed fees, not parts: assembly setup, stencil, feeder fees, shipping. What moves it:

- Number of Extended part types. Replace each with a Basic part where the circuit allows it.
- Board size class: JLCPCB's cheapest price holds for two layers within 100 x 100 mm. A board of 105 mm pays several times more.
- Assembly type: Economic (one side, limited options) against Standard.
- Both sides populated doubles setup and stencil. Keep everything on top.

Compute the total with the fab script and show it per order and per board, with what is not in it (shipping, duties, taxes) named.

## Revisions and the archive

When a revision replaces another, move the old order files, renders and scripts into archive/rev-x rather than deleting them; the old board may still be on someone's desk. State the revision on the silkscreen and in the README, and keep a short table of what changed between revisions and why.
