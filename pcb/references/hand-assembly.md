# Hand assembly and rework

For boards the user solders by hand (a bare-PCB order, a few prototypes) and for the question "I put part X in the wrong place, what now?".

## Soldering maps

A soldering map is a page per board: top view drawn from the footprint positions, parts grouped by zone, a table per zone with reference, part and note. What goes wrong at the bench is mixing up parts, not finding the place, so the map has to tell parts apart:

- For every part, the package and how to recognise it on the tape or in the bag: the top marking code from the datasheet, number of leads, body size. "PESD5V0S1BA" in a table says nothing to someone holding two tiny black parts.
- Draw each body to scale with its own number of leads. A 2-lead SOD-323 and a 6-lead SOT-23-6 drawn as the same coloured block will be swapped.
- Name the pairs that look alike and how they differ (two diodes in similar packages, 100 nF and 1 µF in 0603), and say which place gets which.
- Per placement the order is: parts with a direction first, then the rest, pogo pins and tall parts last. Mark pin 1 and its silkscreen marker on the drawing.
- Before power: measure each supply output against GND for a short.

## A wrong part, or one the wrong way round

1. Find out exactly which references got which part before answering. "I used X everywhere" can mean the places where X belongs; look up X in the BOM and ask which references if it isn't clear.
2. List the pads and nets of the place: `python <skill>/scripts/part_pins.py board.kicad_pcb U1`. It reads the board and, when the pads carry no pin names, the netlist next to it.
3. Work out which pads the wrong part bridges (a 2-lead part on a 6-pad footprint lands on two neighbouring pads; which two depends on how it was placed) and what it does between those nets at the operating voltage: a TVS or Zener stays off below its breakdown, a resistor or capacitor loads the net, a diode the wrong way round may short a supply. Say whether anything could have been damaged, and why.
4. Rework steps: remove with hot air or two irons, clean the pads with wick, check for bridges, fit the right part with pin 1 at the marker, measure for shorts before power.
5. Give the LCSC number of the right part and warn about variants with the same base name that behave differently (latch-off vs. auto-retry, fixed vs. adjustable).
