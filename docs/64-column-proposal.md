# Proposal: 64- and 80-column ROM images

Status: proposal, 2026-12-08, second draft, with build steps 1 and 2 done.
**TS-Pico 64 builds** (`python3 tools/build-rom.py --col64`, which writes
`build/TSPICO-64.ROM`) **and runs in ZEsarUX**; what it does and does not
do is in [TS-Pico 64, as built](#ts-pico-64-as-built). TS-Pico 80 is not
built: sketches of its text back-end ran in ZEsarUX. Nothing has run on a
2068 or a PicoVideo.

The first draft put 64 columns into the standard ROM as a mode. This one
takes the OS-64 route instead: **separate boot images**, each with its own
HOME, chosen with `tpi:boot`. What the first draft found is kept in
[the last section](#the-first-draft-64-columns-as-a-mode-of-the-standard-rom),
because two of its findings shape this design.

Depends on the direct crossing
([#487](https://github.com/timex-sinclair-projects/tspico-firmware-build/pull/487)).

## The short answer

Two images, built from the standard ROM's source with one block of HOME
swapped:

| | TS-Pico 64 | TS-Pico 80 |
|---|---|---|
| Needs | any 2068 | a PicoVideo |
| Screen | 64 × 24, the 2068's own 512-pixel mode (6) | 80 × 24, PicoVideo's text mode (5) |
| Edit line, `INPUT`, reports | 64 columns | 80 columns |
| Colour | one ink and paper for the screen (as built: none per character, on a PicoVideo either) | per character |
| RAM for BASIC | about 31.7K (the second display file and the moved bank code take 6.9K) | the full 38.6K |
| Printing a character | 8 bytes written, as now | 2 bytes written |
| `PLOT`, `DRAW`, `CIRCLE` | draw in the first display file only: the picture is twice as wide, with every other 8 pixels blank | none: a text screen |
| Can be tried in ZEsarUX | yes | only by reading memory |

Switching is a restart: `SAVE "tpi:boot" CODE m,s: NEW`. The BASIC program
in memory is lost, so save it first. That is the price of this route, and
the thing the first draft's mode did not cost.

The standard ROM is not changed at all.

## Why a separate image is the better shape

Every hard part of the first draft came from one HOME having to print in
32 columns and 64. With a HOME that only does one width:

- the edit line, `INPUT` and reports are full width, because they print
  through the same routines as everything else;
- `CLS` and scrolling are right, with no late clearing and no torn screen;
- there is no driver in RAM, no print vector, and no mode command with a
  stack to patch;
- the module's three fixed bank-code addresses (`BANK_SP`, `MB_NBANKS`,
  `MB_MBBASE`) are assembly-time constants per image.

The cost is a second and third ROM to build, test and release, and the
restart to switch.

## Boot slot, not dock

OS-64 was a dock cartridge because that was the only way to replace the
ROM. The TS-Pico serves the boot ROM itself, from slots:

- An image is 32K (HOME + EXROM), one slot. On v2 it is written to a flash
  slot with the ROM loader; on v3 it is a file in `/slots/`.
- `tpi:boot CODE m,s` to anything but flash slot 1 lasts **one power-on**,
  then slot 1 comes back ([boot.md](reference/firmware/boot.md)). So an
  image that cannot show a picture (the 80-column one with no PicoVideo)
  is escaped with a power cycle.
- The dock stays free for ZX48 mode, cartridges and the PicoCart.

## How much of HOME changes

I mapped the Spectrum ROM's screen routines onto ROM 2.5's HOME by matching
code. The result is better than expected:

- **All the screen code is one contiguous block: 0500h–09E6h, 1,255
  bytes.** PRINT-OUT, the cursor moves, `AT`/`TAB`, the character plotter
  (PR-ALL, 06B4h), the attribute writer (0710h), the scroll logic (0790h),
  `CLS`, CL-SET (0914h), the scroller (0939h), the line clearer (097Fh)
  and the address calculator (09D6h).
- **Code outside reaches into it at nineteen addresses.** HOME's own
  calls, the channel records and the command table, the HOME addresses the
  EXROM loads to call, and Timex's function table in the EXROM. Eighteen
  are routines; one (0619h) is a `RET` the EXROM returns to HOME through.
  The list, and how it was made, is in
  [reference/rom/home-screen.md](reference/rom/home-screen.md). (An
  earlier draft said nine; that count missed the EXROM's side.)
- **Outside the block, very little knows the screen's shape.** The editor's
  copy of the edit line (0C83h–0CF0h), `INPUT` and the automatic listing
  pass positions through CL-SET and need no change, since the block keeps
  its register convention. Building TS-Pico 64 found one literal 33, in
  `INPUT` (2254h). `PLOT`'s address routine (2603h) and `SCREEN$` (288Eh)
  work out display addresses of their own.
- **The module does not touch the screen directly** (`fddcmd.asm`,
  `rchan.asm`: no display addresses, no S_POSN). The EXROM's printer and
  `COPY` code does (1750h–17D0h) and needs a decision per image.

So an image is: the standard ROM, a new block assembled at 0500h with its
entry points where they were, a dozen small patches, and a boot hook.
`build-rom.py` already splices assembled modules into the ROM and checks
anchors; an image is a build variant, not a fork of the tree.

**Does the new block fit in 1,255 bytes?**

- 64 columns: yes, as built, with 113 bytes to spare. The standard block
  has no spare byte, and 64 columns with the attribute code kept came out
  about 84 bytes over. Mode 6 shows no attributes, so the block writes
  none; that frees about 140 bytes and pays for the two files and for
  keeping the TS2040's 32-column buffer right.
- 80 columns: not established, no block has been written. My estimate is
  smaller than stock by some 200 bytes: plotting a character becomes two
  stores, and the scroller and clearer become block moves.

If a block overflows, the scroller and clearer can move to the EXROM
behind a thunk, the way `COPY` and BEEP already did. They are slow
operations; the crossing is not felt.

## TS-Pico 64

**Layout: Timex's own.** The boot path ends by calling Timex's mode
service (EXROM 0E8Eh, A = 6) once. That moves the stack and bank code to
F7C0h–FFFFh and BASIC up past the second display file, and HOME's thunks
already follow VIDMOD. In the emulator the service ran cleanly in and out,
and the direct crossing's 64-column copy carried `tpi:path` and `tpi:info`.
Nothing new has to be designed for the layout. Three things the image adds:

1. **RAMTOP and P_RAMT are lowered** to below the moved UDGs (F718h).
   Timex's service does not do it; a `DIM` then overwrote the bank code
   (first draft, finding 1). With P_RAMT at F7BFh the machine simply looks
   like one with 2K less RAM, and `CLEAR` cannot be set above it.
2. **`NEW` must come back in the mode.** In the emulator `NEW` in mode 6
   re-initialised the 2068 to mode 0 with the bank code back at 6200h. So
   the call belongs in the initialisation path `NEW` shares with reset.
3. **The module's fixed addresses** are assembled 97C0h higher for this
   image.

**The block.** Each character cell is 8 pixels in one file: even columns in
the first (4000h), odd in the second (6000h). The plotter picks the file
from the column; the scroller and clearer do both files.

**Colour.** Mode 6 has one ink and paper pair, in port FFh bits 3–5. On a
PicoVideo, mode 7 is the same picture with the two files' attribute areas
used per cell, so `INK` and `PAPER` would work per character. What a stock
2068 shows for mode 7 I do not know, so the image would use mode 6 unless
it finds a PicoVideo (ULA+ register 7Fh reads back its firmware version).

**Speed.** Printing costs what it does now. A scroll moves both files,
about twice the stock scroll (2.3 times, as built).

### TS-Pico 64, as built

`python3 tools/build-rom.py --col64 --verify` makes `build/TSPICO-64.ROM`:
ROM 2.5 with the block assembled from `screen.asm -DCOL64`, eight patches
and a 92-byte boot hook in the module. The reference has the detail:
[the block](reference/rom/home-screen.md#the-64-column-block--dcol64),
[the patches](reference/rom/overview.md#ts-pico-64---col64),
[the hook](reference/rom/exrom-fdd.md#the-ts-pico-64-build--dcol64). The
image is not committed and is in no flash slot. Load it as a boot image to
try it.

What it does:

- Boots, and comes back from `NEW`, in 64 columns: Timex's and the
  TS-Pico's lines, then the editor. The banner reads "TS-Pico 64 ROM
  v2.5".
- `PRINT`, `AT` (columns 0–63), `TAB`, commas (four zones of 16), cursor
  left and right, INVERSE and OVER, UDGs and block graphics, the scroll
  and "scroll?", `CLS`, `LIST` and the automatic listing, the edit line
  (which grows past 64 columns onto a second row), `INPUT`, and the
  reports all use the full width.
- The cursor is an inverse letter. There is no FLASH in mode 6.
- `LPRINT` and `LLIST` to a TS2040 are 32 columns, as in the standard ROM:
  the printer's buffer is not the screen.
- RAMTOP is F717h and P_RAMT F7BFh. BASIC has 31,742 bytes, 6,912 fewer
  than under ROM 2.5. `CLEAR` cannot go above the UDGs.
- The Pico's commands (`tpi:`, `CAT`, `LOAD`, `SAVE`) work as in ROM 2.5;
  the Megabank code is in the image and its RAM addresses follow the mode.

What it does not do:

- **Colour per character.** INK, PAPER, BRIGHT and FLASH set their
  variables and change nothing on the screen. On a
  PicoVideo, mode 7 would need the attribute code back, which is what did
  not fit; it would go to the EXROM.
- **`PLOT`, `DRAW`, `CIRCLE`**: unchanged, so they draw in the first
  display file only. `SCREEN$` reads the first file only, so it sees even
  columns.
- **`COPY`** is unchanged: it sends the first display file.
- **Dock cartridges** start before the hook, in mode 0 with the 64-column
  block. Hold D at the boot to skip the cartridge, or use the standard
  ROM.
- **The Pico's own listings** (`CAT`, help) are laid out for 32 columns.
  They print correctly, on the left half.
- **Programs that POKE the display file or the attributes**, or change
  the video mode themselves, will not show what they expect.

One bug was found in the emulator and fixed. When the edit line grows the
lower screen up to the print line, HOME asks the scroller for all 24
lines. The standard code then moves the top line to an address in the ROM,
where it does nothing. My first 64-column scroller moved it into RAM, over
Timex's variables and the start of the BASIC program. The scroller now
takes 24 as 23, and the host test watches for any write outside the
display.

## TS-Pico 80

PicoVideo's mode 5 is a real text mode: 80 × 24 character codes at 16384,
their attributes at 18304, and the font held in the board (256 characters,
loadable). 3,840 bytes of the first display file; no second file.

**Layout: stock.** Nothing moves. All of BASIC's RAM is there.

**The block.** A character is its code stored in a cell and ATTR_T stored
1,920 bytes on. Scrolling is two block moves of at most 1,840 bytes.
`SCREEN$` is a read of the cell.

**The boot hook:**
1. Look for a PicoVideo (register 7Fh). If there is none, ask the Pico to
   restart from slot 1, so nobody is left with a blank screen.
2. Set mode 5 (port FFh).
3. Load the font: the ROM's 96 characters into codes 20h–7Fh, the 16 block
   graphics into 80h–8Fh, the UDGs into 90h–A4h. The rest of the board's
   code-page-437 font is left alone, so a program can POKE box-drawing
   characters straight into the screen.

**UDGs** are glyphs in the board, not pixels on the screen. The block
reloads a UDG's eight bytes each time one is printed. A UDG redefined
after printing changes everywhere it is already shown; on a bitmap screen
it would not.

**Graphics.** `PLOT`, `DRAW`, `CIRCLE` and `POINT` have no bitmap and would
scribble on the text. They report an error in this image.

**A bonus for programs:** `POKE 16384+80*row+col,code` puts a character on
the screen.

## What both need outside the ROM

- **The Pico's listings.** The catalogue and the other `tpi:` screens are
  laid out for 32 columns. Text with its own line ends prints correctly at
  any width (`tpi:path` did in both sketches). A layout that uses the
  width needs the Pico to know it: the image says so once at boot.
  Firmware work.
- **`COPY` and the printer.** The EXROM sends the screen to the Pico as a
  bitmap. In the 80 image that is meaningless and should send text or be
  refused; in the 64 image it needs both files or is refused.
- **Releases and CI.** Three ROMs built and host-tested instead of one. A
  page in `docs/reference/rom/` per image for its block.

## What ran

### TS-Pico 64, the built image

In the Z80 interpreter (`src/test/rom_screen_hosttest.py`, which CI runs):
the 64-column block against a model of the 64-column screen, 26 steps from
single characters to thirty scrolls; the same block printing to the
TS2040's 32-column buffer; and the lower screen growing to the print line,
against the standard block. 98 checks with the standard block's, all
passing.

In ZEsarUX, with the real firmware behind the ROM (`tools/emu/`) and no
Megabank model, by scripts that are not in the tree. The screen was read
back from the two display files and matched against the ROM's font:

| | result |
|---|---|
| The boot | mode 6, the three lines, the cursor; CHANS 7B00h, RAMTOP F717h, P_RAMT F7BFh, UDG F718h |
| `PRINT AT 3,40`, `TAB 60`, `TAB 5` after it, five commas, INVERSE, a UDG, a block graphic | all placed correctly |
| `LOAD` of a 30-line program from the Pico, `LIST` through three pages of "scroll?", the automatic listing, a line entered | correct; lines wrap at column 64 |
| An 80-character edit line | the lower screen grows to two rows and the listing moves up; found the scroll bug above, correct since the fix |
| A program printing 40 two-row lines, through three "scroll?" prompts, then `INPUT` with a prompt | correct |
| `SAVE "tpi:info"`, `SAVE "tpi:path"`, `CAT`, `SAVE` of a program to the card | correct; the Pico's text is on the left half |
| `DIM a$(31000)`, then `DIM b$(3000)` | the first fits; the second is `4 Out of memory`. The UDGs and the bank code are intact |
| `CLEAR 60000`; `CLEAR 63500` | RAMTOP EA60h; `M RAMTOP no good` |
| `PLOT 10,10: DRAW 100,50` | as expected for an unchanged PLOT: the line is drawn in the first file only, twice as wide and in dashes of 8 pixels |
| `NEW`, twice, once with RAMTOP at 60000 | back in mode 6 with the same layout, RAMTOP kept, the UDGs' contents kept, `tpi:path` works |

**Not tried:** a 2068; the Megabank (`r:` names, the mover) in this image;
a TS2040 (`LPRINT` was run with no printer); a dock cartridge; `COPY`;
colour; BREAK during a scroll; programs longer than a few screens.

### The sketches, before anything was built

All in ZEsarUX with the TS-Pico bridge and ROM 2.5 with the direct
crossing; no Megabank model. Both sketches are RAM drivers hung on a
9-byte patch of HOME's character router, which is the first draft's
mechanism, not this one's. They test the back-ends' logic (positions,
wrapping, scrolling, the listing's stop), not the block, the lower screen
or the boot hooks.

| | result |
|---|---|
| Timex's service: mode 6 on and off, twice; `tpi:path` and `tpi:info` in the mode | clean |
| `DIM a$(31900)` in the mode with RAMTOP not lowered | overwrote the UDGs; the switch back crashed |
| `NEW` in the mode | the 2068 comes back in mode 0, bank code at 6200h, printing and `tpi:path` work |
| 64 columns ([`drv64.asm`](64-column-proposal/drv64.asm), 436 bytes): `AT`, `TAB`, commas, wrap at 64, a UDG, `CLS`, 31 lines typed in and the automatic listing, `LIST`, a 30-row scroll, `tpi:path` | all placed correctly, read back from the two display files against the ROM's font |
| 80 columns ([`drv80.asm`](64-column-proposal/drv80.asm), 391 bytes), stock layout: `AT 5,70`, `TAB 60`, six comma zones, wrap at 80, 26 lines typed in and the automatic listing, `LIST`, a 30-row scroll, `tpi:path` | all placed correctly, read back as character codes from 4000h, with the attribute beside each |

**Not tried anywhere:** the 80-column block, its lower screen and boot
hook; mode 5 or mode 7 on a PicoVideo; the font load; anything on a 2068.

## Risks

- **TS-Pico 64 has only run in an emulator.** ZEsarUX runs the ROM's
  code faithfully, but the picture, the timing of the mode switch during
  the boot and the Megabank's part have not been seen on a 2068.
- **The standard code leans on the ROM being read-only** in at least one
  place (the 24-line scroll above). A variant's block can turn such a
  stray write into damage. The host test now fails on any write outside
  the display, but only on the paths it runs.
- **The 80 image cannot be seen in the emulator.** Its logic can be tested
  by reading the text out of memory, but the first look at it is on
  hardware. A mode-5 renderer in the lab's ZEsarUX build would fix that;
  it is a job of its own.
- **Programs that know the screen.** Machine code that prints through
  RST 10h works. Code that writes to the display file, or calls into the
  middle of the old block, does not. These images are for BASIC, files
  and text, not for games.
- **Three ROMs drift apart** unless the variants are built from one source
  on every push. That is the reason to make them build variants from the
  first commit.

## Build order

1. **The stock block from source.** Done: `src/rom/home/screen.asm` is
   0500h–09E6h as an assembly module, and `build-rom.py` stops unless it
   is the standard ROM's bytes there. No image changed. Its fifty `SHAPE`
   lines are what a variant differs in, its nineteen `ASSERT`s are the
   entry points a variant keeps, and `rom_screen_hosttest.py` prints
   through it against a model of the 32-column screen, which a variant's
   test swaps for its own.
2. **TS-Pico 64**, in the emulator. Done: the block (`screen.asm
   -DCOL64`), eight patches, the boot hook (`C64_BOOT`), the build
   (`build-rom.py --col64`, which CI runs), host tests on the block at 64
   columns, and ZEsarUX end to end ([what ran](#what-ran)).
3. **TS-Pico 64 on a 2068**, v3 then v2, with and without the Megabank.
4. **TS-Pico 80**: the text block, the font load, the detection. Host
   tests and memory-level emulator runs, then a 2068 with a PicoVideo.
5. **The Pico's wide listings**, for both.

64 first because every step of it can be checked without hardware, and
what it teaches about the sites outside the block carries over to 80.

## Open questions

1. **Is losing the program on a switch acceptable?** It is what makes
   everything else simple.
2. **Two images, or one that does both widths?** I propose two. One image
   would need both back-ends in HOME (about 200 bytes more than the block
   holds) and one memory layout for both, which either costs the 80-column
   user 6.9K for nothing or brings back run-time relocation.
3. **64 first, or 80 first?** 80 is the smaller block and the better
   result; 64 works for everyone and can be tested here.
4. **What does a stock 2068 show for video mode 7?** If it is the same as
   mode 6, the 64 image can always use 7 and needs no detection.
5. **`PLOT` in the 80 image:** an error, as proposed, or silently ignored
   so that programs with a little graphics still run?
6. **`COPY` in each image:** refuse, or do the work to send text?
7. **Names and slots.** "TS-Pico 64" and "TS-Pico 80" are placeholders.
   Should the images ship in the release with fixed slot numbers?

## The first draft: 64 columns as a mode of the standard ROM

Kept for the record; not proposed. It fitted (HOME 0 bytes net, EXROM about
640 of 881 free, 7.4K of RAM while on) and its driver ran in the emulator,
but the edit line stayed 32 columns, a bare `CLS` left half the old text,
long edit lines tore the screen, and the mode command needed a stack fix
with no precedent. Its findings, all from trying:

1. **Timex's service does not lower RAMTOP.** Used above.
2. **A channel hook does not last.** The ROM writes PRINT-OUT's address
   back into the channel at HOME 059Eh, 08D7h and 0907h; `CLS` is one.
3. **`CLS` clears only the first display file.**
4. **The service cannot be called naively from inside a `tpi:` command**:
   the return address into the moving bank code goes stale. Calling it
   from the boot path, as here, avoids that.
5. **A print vector costs HOME nothing.** The router's first 9 bytes at
   0A09h can become `LD HL,(5DDCh) / INC H / DEC H / JP Z,061Ah / JP (HL)`.
   Not needed by this design; it is how the sketches were run.

The experiment files are in
`~/Downloads/tspico-direct-crossing-766c85e/c64/` (not in the repository:
they carry local paths).
