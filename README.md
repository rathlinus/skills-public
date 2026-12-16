# skills-public

Agent skills for Claude Code. Copy a skill's folder into `~/.claude/skills/` and Claude loads it when a task fits.

## pcb

Designs, reviews and orders printed circuit boards with KiCad 10 driven by Python scripts and JLCPCB as the fab. It covers requirements, part choice from JLCPCB stock, schematic and layout checklists, routing with Freerouting, order files with self-checks, and what to verify before paying.

- `pcb/SKILL.md`: the flow and the mistakes that cost a board spin
- `pcb/references/`: design, schematic, layout, JLCPCB, KiCad scripting, hand assembly, pre-order review
- `pcb/scripts/`: JLCPCB parts search, stock and Economic-assembly check, datasheet and footprint fetch, board report, gerber pictures
- `pcb/assets/example-heizkreis-lite/`: a complete scripted 2-layer ESP32-C3 board, from schematic to order files

Needs KiCad 10, Python 3 with pymupdf, Pillow, numpy and shapely, curl, and for routing Freerouting 2.6 with a Java runtime (set `FREEROUTING_JAR` and `FREEROUTING_JAVA`).

## Licence

AGPL-3.0, see LICENSE.
