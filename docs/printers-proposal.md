# Printers: the TS-Pico as any 1980s printer (proposal)

Today the TS-Pico is one printer: `SAVE "tpi:picopt"` turns LPRINT and
LLIST into text files and COPY into a BMP
([flows/printer.md](reference/flows/printer.md)). This note proposes making
it **any** printer a 2068 owner might have had: the TS2040, an Epson-style
dot matrix on a Centronics interface, an Okimate, a CGP-115 plotter. Each
would come out on the SD card as something that looks like that printer's
paper.

Two sibling projects already do the looks:

- **[Okifake](https://github.com/factus10/okifake)** renders images and
  text as Okimate 10 and 20 thermal-transfer printouts: the band-and-pass
  model, the traced Okimate 10 font, paper texture and aging.
- **[AlpsPlot](https://github.com/factus10/alps-plotter)** emulates the
  Alps four-pen plotter (Commodore 1520, Atari 1020, Tandy CGP-115, Sharp
  MZ-700 and CE-150). It already reads the 1020/CGP-115 byte stream
  (`alpsplot.js`, "byte streams as each machine receives them").

Both are dependency-free JavaScript with a Node CLI.

**Status: proposal, 2026-11-30.** Nothing is built. The decisions in
[Open questions](#open-questions) are David's.

## The idea in one line

**The TS-Pico records the bytes the printer would have received, and the
JavaScript engines turn those bytes into paper.** The card does the
part only it can do: being on the bus. The rendering runs where it is
cheap to write, test and look at: a browser, or the CLI in CI.

A recorded stream is byte-exact, so it has a second use. It can be sent to a
real vintage printer later (`cat PRN0001.PRN > /dev/lp0`, or through a
USB-parallel cable).

## How bytes reach a printer from a 2068

| Path | What sends the bytes | Raw? | v2 boards | v3 |
|---|---|---|---|---|
| `tpi:picopt` (today) | The ROM's character router, one transaction per character ([flows/printer.md](reference/flows/printer.md#one-character-lprint-hi)) | No: see below | yes | yes |
| An `f:` stream in binary mode (today) | The ROM's channel driver, `CH_OUT` ([rom/exrom-fdd.md](reference/rom/exrom-fdd.md#ch_out)) | Yes | yes | yes |
| The TS2040 at port FBh | Port I/O: the stock ZX Printer routines, and programs that drive it directly | Pixel rows | no | yes |
| A Centronics interface | Port I/O, from the interface's own LPRINT driver | Yes | no | yes |

**Why `picopt` is not raw.** Before a character reaches the Pico, HOME
expands bytes A5h and up into keyword letters. Bytes 80h–A4h arrive as the
character plus its 8×8 pattern, and 10h–17h are taken as controls with
parameters. A text listing survives that. An ESC sequence or bit-image
graphics data does not: any data byte of A5h or more turns into a keyword.

**Why an `f:` stream is.** A custom channel's output routine gets each byte
before any token expansion. The firmware's `channels.py` says the ROM
"sends what BASIC prints to a stream as raw 2068 bytes — tokens, control
codes, CR", and a `b` in the mode passes them through unchanged
([firmware/channels.md](reference/firmware/channels.md)). So this may
already work, with no change at all:

```
OPEN #3,"f:job.prn","wb"
LPRINT CHR$ 27;"E";"BOLD";CHR$ 27;"F"
LLIST
CLOSE #3
```

Stream 3 is LPRINT's and LLIST's stream. *Inferred, not tested:* that the
ROM lets stream 3 be reopened to `f:`, and that LPRINT then goes to the file.
Step 1 checks this.

**Why v2 boards can't see ports.** On v2.2, v2.5 and v2.6, the glue logic
decodes one 16-port block ($00–0F or $10–1F, set by JP4; U5 74LVC138 on
v2.6), and the Pico gets only A0 ([hardware.md](reference/hardware.md#the-z80-bus-ports-0eh-and-0fh)).
Port FBh and a Centronics interface's ports never reach it. Firmware cannot
fix that, only a board change.

**Why v3 can.** Core 1 decodes A0–A7 itself and already answers the 8251 at
73h/77h, the Kempston joystick at 1Fh and the speech board at 17/37
([firmware/tsbus.md](reference/firmware/tsbus.md)). The TS2040 and a
Centronics port are more handlers of the same kind.

## The printers

What a 2068 owner could have plugged in, and what the TS-Pico would
need for each:

| Printer | How the 2068 drove it | Capture | Renderer |
|---|---|---|---|
| **TS2040** (the Alphacom 32, a thermal printer) | Port FBh, the stock ZX Printer protocol: COPY, LPRINT and LLIST with `tpi:ts2040` | v3 only: core 1 at FBh | new: thermal paper, 256 dots a line. Close to Okifake's thermal preset |
| **Epson-style dot matrix** (MX-80, FX-80 and the many compatibles) | A Centronics interface; LPRINT through a raw stream | any board (stream); v3 (interface ports) | new: ESC/P subset. A start is the dot-matrix font work in [dotmatrix-pdf](https://github.com/factus10/dotmatrix-pdf) |
| **Okimate 20**, and the **Okimate 10** with a parallel module *(to confirm that one existed)* | A Centronics interface | as above | Okifake, plus a parser for the Okimate command set (the MCS-820 handbook is in `okifake/manuals/`; ptouchman's Okimate 20 emulator in `okifake/reference/` already interprets real print streams) |
| **Tandy CGP-115** plotter (Centronics and serial versions) | LPRINT with `CHR$(18)` graphics mode, `CHR$(17)` text, `CHR$(29)` next pen | as above | AlpsPlot, today. It needs only a raw-stream input option |
| Commodore 1520, Atari 1020 | Not on a 2068 | — | Their languages are the CGP-115's, more or less, so AlpsPlot covers the look |

The interfaces themselves (Aerco, Tasman, Oliger and others) need research
before anything is built on v3: which ports, which bits mean strobe and
BUSY, and what their drivers expect. The modem work found the 8251's
behavior by disassembling MTERM ([v3-modem-proposal.md](v3-modem-proposal.md#what-the-2068s-software-expects));
the same approach works here, with the interface drivers and Tasword
Two's printer setup as the sources.

## The TS2040 on v3

The 2068's ROM still has the ZX Printer routines, moved to the EXROM
unchanged ([rom/exrom-chunk1.md](reference/rom/exrom-chunk1.md#the-printer-path-1630h183bh),
EXROM 17DCh–180Eh). What they do with port FBh:

- **OUT FBh:** bit 7 is the stylus (one pixel), bit 1 is slow (the last two
  lines of a COPY), bit 2 stops the motor (the tail at HOME 0A30h).
- **IN FBh:** bit 0 is the encoder (the next pixel may go), bit 7 is the
  start of a line, and bit 6 set means no printer. 17EFh's `ADD A,A / RET M`
  returns at once when bit 6 is set.

*Taken from the stock code and the ZX Printer's documented ports; not
checked against a real TS2040.*

Core 1 would answer IN FBh with "present, at the start of a line" and then
"ready" for every pixel, as it answers 1Fh for the joystick. It would
collect the 256 stylus bits of each line and hand finished lines to core 0
through a queue, as the speech ports do. Core 0 writes them to the card as
a 1-bit picture, 256 dots wide. The printer is far faster than a real one,
and nothing in the stock code depends on the printer's speed. The setting
(config.ini `TS2040`, true or false) answers FBh only when it is on, so a
real ZX Printer or TS2040 on the bus still works when it is off.

One interaction to handle: with `tpi:picopt`, COPY-BUFF is still called at
the end of every LPRINT line. It finds no printer today. With an emulated
TS2040 it would find one and print the line again as pixels. So the two
need to be exclusive: answer FBh only while TPMODE bit 0 is clear
(`tpi:ts2040`), which is what that switch already means.

## Where the bytes go

- **Folder and names.** `/VLPRINT/PRNnnnn.PRN` for raw streams, beside
  today's `.TXT`, numbered by `printer.next_name`. TS2040 output as
  `/VLPRINT/PRNnnnn.PBM` (a 1-bit image any tool opens), or BMP to match
  COPY.
- **The stream is byte-exact.** No header inside the file, so it still goes
  to a real printer unchanged. The printer model is a renderer setting,
  with a default from config.ini (`PRINTER_MODEL`).

## Steps

1. **Check that `OPEN #3,"f:…","wb"` captures LPRINT and LLIST raw**, in
   `tools/emu` (the real firmware behind ZEsarUX), then on a 2068. If it
   does, any board can record a stream today, and the user manual gets a
   short section on it (keyword first: `OPEN #3`, then LPRINT).
2. **A `p:` spec** *(if step 1 works but is awkward)*: `OPEN #3,"p:"` opens
   the next `/VLPRINT/PRNnnnn.PRN` in binary mode, so nobody has to pick a
   file name or remember the `b`. A small ROM change in `SPEC_KIND` and a
   firmware change in `channels.py`. Any board.
3. **Raw-stream input to AlpsPlot** (`--stream job.prn --machine cgp115`,
   and a drop target on the page). That gives the first complete printer:
   a 2068 program plots, the card records it, and AlpsPlot draws it.
4. **The TS2040 on v3**: core 1 at FBh, core 0 writes the lines, a thermal
   renderer. Test with COPY and with LLIST under `tpi:ts2040`.
5. **An ESC/P renderer**: text, bold, double strike, condensed, line
   spacing, and the bit-image commands (ESC K, L and \*) that 2068 screen-dump
   programs used. Test streams from period software.
6. **An Okimate command parser for Okifake.**
7. **Centronics interfaces on v3**, after the research above: the ports
   for the interface (or interfaces) most 2068 software supports, so
   programs with their own printer drivers print to the card unchanged.
8. **Optional, v3:** render on the card into PSRAM; send a job over WiFi
   to a browser page running the engines; show it on the PicoVideo
   ([v3-ts2068-emulator-proposal.md](v3-ts2068-emulator-proposal.md)).

Steps 1–3 work on every board and need no bus work. Step 4 is the first v3
step. The renderers (3, 5, 6) live in their own repositories and can go at
their own pace.

## Open questions

1. **Where the renderers live.** In Okifake and AlpsPlot, with a new
   repository for the ESC/P and thermal ones, or one "print shop" page
   that loads all of them and takes a `.PRN` and a model?
   *Recommendation:* each engine in its own repository, as now, and one
   small page that picks the engine.
2. **Which printer first after the CGP-115.** The TS2040 is the 2068's
   own printer. An Epson renderer covers the most software.
3. **Which Centronics interface(s)** to emulate on v3, once the research
   says what 2068 software expects.
4. **Render on the card or not.** Rendering on the card makes the
   TS-Pico self-contained, but it means porting the engines out of
   JavaScript. *Recommendation:* not until steps 1–7 show which printers
   people use.
5. **The model setting.** A config.ini default (`PRINTER_MODEL`), a
   renderer option, or both.
