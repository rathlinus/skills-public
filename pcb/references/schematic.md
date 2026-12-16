# Schematic: block by block

Check every block against the part's datasheet and the vendor's design guidelines. For a review, go pin by pin through each IC and connector and write down what each pin connects to and why that is right; "matches the reference design" is only an answer when you have the reference design open.

## Contents

- General rules
- Radio modules and MCUs (with ESP32 and nRF52 notes)
- Power input and regulators
- USB
- ESD and overvoltage protection
- Connectors and cables
- Buttons, LEDs, test pads
- 1-Wire, I2C, SPI, UART
- Relays, drivers, inductive loads
- Batteries and charging
- Scripted schematics
- ERC

## General rules

- Every pin of every part is either connected, or deliberately left open and marked no-connect. A floating input (enable, reset, mode pins, unused op-amp inputs) is a fault waiting for humidity.
- One name per net, the same on every sheet. Power nets are global; signals crossing sheets use the same label on both sides.
- Every IC supply pin has its decoupling capacitor, value from the datasheet, on the same net as the pin.
- Draw polarity where it exists: diodes, LEDs, tantalum and electrolytic capacitors, and check the symbol's pin numbers against the footprint's pad numbers for each (a diode symbol with pin 1 = K against a footprint with pad 1 = A is the classic).
- Three-pin parts in SOT-23 come in several pinouts under similar names. Check the exact part: BAV99 (1 anode, 2 cathode, 3 common), BAT54S/C/A, transistors BEC against EBC, MOSFETs GSD, regulators in SOT-23-5.
- Values on the schematic are the values in the BOM. The LCSC number sits on the symbol.

## Radio modules and MCUs

For any module:

- Pinout from the datasheet table of the exact variant, pad by pad, including the ground pad.
- Which GPIOs the module uses internally (flash, PSRAM, crystal, antenna switch) and does not bring out or must not be used.
- Boot strapping pins: list each, its required level at reset for normal boot and for download mode, its internal default, and everything the board connects to it. A pull-up from a bus, an LED to ground, or a sensor that holds a line low during power-up decides the boot mode.
- Enable or reset pin: the RC the vendor recommends, and a button if the board has one.
- Supply: bulk capacitance near the module for transmit bursts (the vendor says how much), current peak against the regulator's limit and dropout.
- Pins that output a signal at boot (boot log UART, clock outputs, glitches on certain GPIOs) must not drive something that minds.
- ADC-capable, touch-capable, input-only and open-drain-only pins: check that each use fits the pin.
- The antenna: PCB antenna or connector, and what the layout owes it (see layout.md).

ESP32 family notes (verify against the current Espressif datasheet and hardware design guidelines for the exact chip):

- ESP32-C3: strapping GPIO2, GPIO8, GPIO9. GPIO9 low at reset enters download mode, so BOOT pulls it low and a 10 k pull-up holds it high; no large capacitor on it. GPIO8 must be high for download mode to work and should not be pulled low. GPIO2 wants a pull-up. EN gets 10 k to 3V3 and 1 µF to ground. USB D- is GPIO18 and D+ GPIO19 (the built-in USB serial/JTAG needs no bridge chip); Espressif suggests reserving series resistors on them. GPIO20/21 are UART0 RX/TX and free when logging runs over USB. GPIO12 to 17 belong to the flash on modules. Wi-Fi transmit peaks near 350 mA.
- ESP32-C6: strapping GPIO4, 5, 8, 9, 15; USB on GPIO12/13.
- ESP32-S3: strapping GPIO0, 3, 45, 46; USB on GPIO19/20; octal flash variants take GPIO33 to 37.
- Classic ESP32: strapping GPIO0, 2, 5, 12, 15; GPIO34 to 39 input only; GPIO6 to 11 flash; needs a USB-UART bridge.
- ESP32-C2 modules need a USB-UART bridge and their crystal frequency (26 or 40 MHz) must match the firmware build.
- A firmware pin test without firmware: build a throwaway ESPHome config with the planned pins for the exact chip and framework and see that it validates and compiles. It catches pins the framework refuses and strapping warnings. Delete it afterwards if the user does not want firmware yet.

nRF52840 notes: the module's DC/DC inductors decide whether REG1 DC/DC may be enabled; P0.09/P0.10 are NFC pins by default; P0.18 is reset when configured; low-frequency pins near the radio are marked in the datasheet and should carry only slow signals; a 32.768 kHz crystal is needed unless the firmware uses the RC oscillator; SWD (SWDIO, SWDCLK, ground, VTref) on a header or pads, because that is the only way to flash a blank module.

## Power input and regulators

- Input range at the regulator pin, not at the source: subtract cable and connector drop, a series diode, a polyfuse.
- Dropout at peak current and highest temperature. A 1.1 V dropout LDO from 5 V USB to 3.3 V has 0.6 V of margin at 5.0 V and none at 4.4 V.
- Output capacitor as the datasheet demands. AMS1117 and other old NPN-pass LDOs: 22 µF tantalum or more for stability. A ceramic alone can make them oscillate.
- Input capacitor rated for hot-plug overshoot.
- Dissipation P = (Vin,max - Vout) x I, temperature rise P x θJA at the real copper area, at the highest ambient. Give the result in the README. θJA in datasheets assumes a stated copper area; without it, expect worse.
- Short-circuit behaviour: current limit and thermal shutdown values, and what the rest of the board does meanwhile.
- Buck converters: inductor saturation current above the peak switch current, feedback divider values checked by formula, the enable pin's threshold and divider, bootstrap capacitor, soft start, and the layout from the datasheet.
- Reverse polarity and fusing on any input a user wires by hand.
- Power sequencing only matters with several rails feeding one IC; check its datasheet when it does.
- More than one source (USB and external supply): how they are combined, and that neither can back-feed the other.

## USB

- USB-C receptacle as a device: CC1 and CC2 each with their own 5.1 k to ground. One shared resistor breaks with e-marked cables. Without them a C-to-C charger gives no power.
- A 16-pin USB 2.0 receptacle has D+ and D- twice (A6/B6, A7/B7); join each pair. SBU pins open. VBUS pins all joined, GND pins all joined.
- Shield: to ground directly on simple boards; through a resistor and capacitor in parallel when the housing is metal and earthed. Decide and write it down.
- D+ to D+, D- to D-, checked at the MCU pin numbers. Swapped data lines are the most common USB fault.
- ESD array on D+ and D- next to the connector, low capacitance (a few pF). Check its pinout: SRV05-4 is 1, 3, 4, 6 I/O, 2 ground, 5 VCC; USBLC6-2 has a flow-through pair per line.
- VBUS: capacitance at the connector within the USB limit (10 µF maximum on VBUS for a device, in practice often exceeded on hobby boards), and current drawn within what the CC resistors advertise (default 500 mA on USB 2, up to 900 mA USB 3; 1.5 A or 3 A only if the source advertises it and nothing checks that on a simple board).
- Full speed (12 Mbit/s) tolerates a few centimetres of unmatched routing. High speed (480 Mbit/s) needs 90 ohm differential impedance and matched lengths.
- A USB-UART bridge needs the auto-reset circuit (two transistors on DTR/RTS) if the bootloader is to be entered without buttons.

## ESD and overvoltage protection

- Protection sits at the connector, before anything else on the line.
- Rail clamps (BAV99 to ground and supply) dump the pulse into the supply rail; the rail needs capacitance or its own TVS to absorb it. A series resistor between clamp and IC limits the current into the IC's own diodes.
- TVS standoff voltage above the working voltage, clamping voltage below the protected pin's absolute maximum.
- Capacitance of the protection against the signal's speed.
- Long cables in buildings pick up surges; a 33 to 100 ohm series resistor and a clamp on each line is the minimum for sensor buses leaving the board.

## Connectors and cables

- For each connector write a table: pin number, net, what the mating cable carries on that pin. Derive the third column from the real cable (photo, datasheet of the sensor or cable assembly), not from habit. Wire colours follow conventions that differ by vendor; a meter decides.
- Mirror check: the pin order seen on the plug is mirrored or not depending on which face you look at. Work it out with the connector's drawing: which face of the housing has the ribs, latch or contact windows, which wall of the header they mate with, and where pin 1 is on each. layout.md shows the method with JST XH.
- Prefer orders that fail safe: ground in the middle of three, so a reversed plug swaps signal and supply but never reverses the supply across the device.
- Keyed, shrouded connectors over bare pin headers wherever a user plugs something.
- Current per contact against the load, and wire gauge the crimp contact takes.
- Supply to off-board devices: what happens when the cable is shorted. Either a resettable fuse or current limit per port or group, or a written statement of the consequence.
- Name the mating housing and crimp contact with LCSC numbers in the README, and the tool needed.

## Buttons, LEDs, test pads

- Buttons to ground with a pull-up, on pins that tolerate being low at reset only when that is the point (BOOT).
- LED current: I = (V - Vf) / R with Vf from the datasheet at that current. Green, blue and white LEDs have 2.6 to 3.3 V forward voltage; from 3.3 V almost nothing is left across the resistor and the current is small and varies widely. Red and yellow (about 2 V) are predictable from 3.3 V. Modern LEDs are visible at 1 mA indoors. State the computed current.
- An LED on a GPIO: within the pin's drive current, and not on a strapping pin unless the level at reset is right with the LED attached.
- Test pads on every rail, ground, UART TX (and RX), reset, and on any signal that will need a scope during bring-up.

## 1-Wire, I2C, SPI, UART

- 1-Wire: one pull-up per bus to the sensor supply (4.7 k for short lines, lower for long ones or many sensors), series resistor and clamp at the port for lines leaving the board. Powered (three-wire) mode over parasite mode. Several sensors on one bus need their ROM addresses in the firmware; one sensor per bus does not. Bit-banged 1-Wire works on any GPIO; hardware-timed drivers (RMT on ESP32) have a limited number of channels, so check the firmware's driver when planning many buses.
- I2C: pull-ups once per bus, sized for the bus capacitance and speed (4.7 k at 100 kHz, 2.2 k at 400 kHz), addresses of all devices distinct, level compatible.
- SPI: chip-select pull-ups so devices stay deselected during boot; flash pins of the module left alone.
- UART: TX to RX crossed, levels compatible, the boot log pin considered.

## Relays, drivers, inductive loads

- A flyback diode across every coil, or a driver with built-in diodes (ULN2003 with COM tied to the coil supply).
- Coil current times the number of relays that can be on together against the supply and the driver's total current.
- State at reset: outputs of a port expander or MCU during boot must not switch loads. Pull the driver inputs to the safe level.
- Contacts switching mains: clearance and creepage between coil and contact side and between contacts and everything else (8 mm reinforced as a working figure for 230 V; check the standard that applies), slots in the board where distance is short, fusing, and the relay's rating for the load type (inductive, capacitive inrush).

## Batteries and charging

- Protection against deep discharge, overcharge and short, either in the cell or on the board.
- Charger current set for the cell (0.5 C or less for small cells), charge termination, temperature sensing where the cell requires it.
- Quiescent current of everything that stays on, added up, against the capacity and the target standby time. Measure on the first board; leakage through ESD diodes, pull-ups and dividers adds up to the microamps that decide a year of battery life.
- A way to disconnect or ship the battery (transport mode, pull tab, switch).

## Scripted schematics

The example project generates the schematic from a parts list in Python (heizkreis_lite_sch.py with schlib.py): each part is one call with reference, symbol, value, footprint, LCSC number, sheet and a pin-to-net dictionary. That makes the netlist reviewable as text and a pin swap a one-line change. Keep it that way:

- One dictionary per part, pins named as in the datasheet.
- A comment at each non-obvious connection giving the datasheet fact behind it ("SRV05-4: pins 1, 3, 4, 6 I/O, 5 VCC, 2 GND").
- Roles used by other scripts (which pin of a port is which, for the silkscreen) exported from the same place, so labels cannot drift from the netlist.
- After a change: regenerate, ERC, export the netlist, rebuild the board. Check the result on the built board (pad nets), not only in the script.

## ERC

`kcli sch erc --severity-all -o fab/erc.rpt project.kicad_sch` must give 0 errors and 0 warnings. Do not lower severities to get there. Power pins driven by a connector need a PWR_FLAG; unconnected pins need a no-connect mark; these are the two usual warnings and both have a correct fix.
