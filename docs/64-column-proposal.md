# Proposal: 64- and 80-column ROM images

Status: proposal, 2026-12-08, second draft, with build steps 1 and 2 done.
**TS-Pico 64 builds** (`python3 tools/build-rom.py --col64`, which writes
`build/TSPICO-64.ROM`) **and runs in ZEsarUX**; what it does and does not
do is in [TS-Pico 64, as built](#ts-pico-64-as-built). TS-Pico 80 is not
built: sketches of its text back-end ran in ZEsarUX. On a 2068 with a v3
card (2026-12-08), TS-Pico 64 boots into 64 columns, its three memory
checks read as in the emulator, a 60-line program scrolls correctly, a
long edit line works, and `NEW` comes back in the mode; part of
[the hardware checklist](#trying-ts-pico-64-on-a-2068) is still open.
The scroll was visibly slow there, so its mover was made faster. Moving
two lines at a time as well, it measured faster than ROM 2.5 on the 2068
(39 ms a scrolled line against 57), but David prefers a line at a time, so
that is what the image is built with now. That build measures 77 ms a
scrolled line on the 2068, 1.35 times ROM 2.5's.
On a v2 card the image boots into 64 columns, its three memory checks
read the same, `NEW` comes back in the mode, the scroll times the same,
a long `LIST` and an edit line growing from two rows to three work, and
so do `tpi:info`, `CAT` and `LOAD`. `BORDER` works and `INK` and `PAPER`
change nothing, as expected. The Megabank's commands gave report J there
and drew two stray marks on the screen: the marks were a bug in the image,
fixed since; the J is a v2 card's answer to every `r:` command under any
2.5 ROM, since the RAM disk is in the v3 card's firmware only, and the
firmware now says so in words. Both fixes were seen on the v2 card the
next day: `CAT "r:"` prints the message and report J on a clean screen
([the v2 results](#trying-ts-pico-64-on-a-2068)).
The same day the fixed image went into the v3 card's slot 6, under
firmware 2.5.6: it boots into 64 columns, `CAT "r:"` lists the RAM disk,
and the commands that end in a report from the module (`ERASE` of a file
that is not there, a `CAT` the module refuses) passed, so the error-trap
fix has now been seen on both cards. Saving to the RAM disk, loading from
it and formatting it worked there too: point 7 of the checklist, the
Megabank, has had its pass on a 2068.
Nothing has run on a PicoVideo.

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

- 64 columns: yes, as built, with 39 bytes to spare (113 before the
  faster scroll took 74). The standard block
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
twice the bytes of the stock scroll. As first built it took twice as long
(86 ms against 43, counted in the interpreter), and on the 2068 that
showed: the first 22 lines of a screen print fast and each line after them
visibly slower. What was done about it:

- The mover. A pixel line of a file is three runs of 256 bytes, and the
  scroll now walks them with a run of sixteen `LDI`s, not 368 `LDIR`s of 32
  bytes: 61 ms a scroll in the interpreter, 1.4 times the stock one. This
  is in the image.
- Two lines at a time. A scroll takes about as long whatever the distance,
  so moving the screen up two lines when printing reaches its foot halves
  the cost a line: 31.5 ms in the interpreter, less than the stock ROM's
  44. The text jumps two lines, and every other line is printed with an
  empty line under it. This was built and tried on the 2068: it measured 39
  ms a scrolled line against ROM 2.5's 57, and David preferred a single-line
  scroll. So the image is built a line at a time. `SCROLL_BY` at the head
  of `screen.asm` is the number, 1 as committed; 2 is still tested.

A line at a time, 64 columns cannot scroll as fast as 32: the bytes are
twice as many and the mover is near what the Z80 can do. In the
interpreter the image's scroll is 62 ms a line, and the timing program in
ZEsarUX gives 58 where ROM 2.5 gives 45; on the 2068 it measured 77
against 57
([the tables](reference/rom/home-screen.md#the-64-column-block--dcol64)).

### TS-Pico 64, as built

`python3 tools/build-rom.py --col64 --verify` makes `build/TSPICO-64.ROM`:
ROM 2.5 with the block assembled from `screen.asm -DCOL64`, nine patches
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
the 64-column block against a model of the 64-column screen, 28 steps
from single characters to thirty lines past the foot; the same again for
the block built to scroll two lines at a time; "scroll?"
at the first scroll and once a screenful after it, at one, two and three
lines a scroll; a `SCR_CT` of 0 or 255 never asked; an upper screen of one
line; the same block printing to the TS2040's 32-column buffer; and the
lower screen growing to the print line, against the standard block. 172
checks with the standard block's, all passing. The scroll's T states are
printed, with a ceiling the 64-column block must stay under.

In ZEsarUX, with the real firmware behind the ROM (`tools/emu/`) and no
Megabank model, by scripts that are not in the tree. The screen was read
back from the two display files and matched against the ROM's font. All of
the table was run on the image as first built, bar its last two rows, and
all of it again on the image as it is now (the faster mover, a line at a
time, crc32 92735BF0): the first run's output and the last differ only in
the build's name in `tpi:info`. In between, the image that scrolled two
lines at a time (crc32 B93BF0A0) gave the same but for the empty line the
step leaves under an odd last line:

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
| A 30-line program of one-row lines; lines 305 to 308 entered at its end, then 15, then 309 | each automatic listing scrolls until the new line shows, with the cursor on it |
| `FOR i=1 TO 70: PRINT i,i*i,"to the right edge": NEXT i` | "scroll?" after lines 22, 44 and 66, every line present and in order, `0 OK` after 70; run again with N at the question: `D BREAK - CONT repeats` |

The Megabank in this image, run later (2026-12-08, the emulator's board
model on, after the 2068 below gave report J): `CAT "r:"` on a board with
no RAM disk prints "No RAM disk: FORMAT "r:" makes one" and report J, as
in ROM 2.5; then `FORMAT "r:"`, `SAVE "r:test"`, `CAT "r:"`, `NEW`,
`LOAD "r:test"` and `LIST` all work, and `LOAD "r:nosuch"` gives report F.
That run found the error trap's bug (below) and, rebuilt, shows it gone.

**Not tried:** a 2068; a TS2040 (`LPRINT` was run with no printer); a dock cartridge; `COPY`;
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

## Trying TS-Pico 64 on a 2068

Build step 3, started. This is the procedure, and what to look for.

Done so far, on a v3 card, 2026-12-08, as David reported it:

- The image was copied to flash slot 6, `SAVE "tpi:boot" CODE 2,6` reset
  the 2068 into it, and it came up in 64 columns (point 1, without the
  detail of the lines and colours).
- The three `PEEK`s gave the expected values (point 2): video mode 6,
  RAMTOP 63255, and the direct crossing at its 64-column address.
- The 60-line program printed and scrolled as described (point 4).
- `NEW` came back in 64 columns (point 8).

- The scroll's speed: "printing to the first 22 lines of a blank screen is
  super fast. scrolling lines after that is visibly slower."

That was the image as first built (crc32 F3E81F28). The second image
(crc32 B93BF0A0: the faster mover, two lines at a time) then went into slot
6, with a timing program in the card's `/TAP` folder (`scroll.tap`, not in
the tree: 22 lines printed without a scroll and 60 with one, timed against
FRAMES, and the difference a line). David's readings:

| | ms more for a scrolled line |
|---|---|
| ROM 2.5 | 57 |
| TS-Pico 64, second image | 39 |

In ZEsarUX the same program gave 45 and 29. And his verdict on the
two-line jump: "I'd prefer a single line scroll in 64 column mode if
possible." The image is now built that way ([Speed](#ts-pico-64)), and
that third image (crc32 92735BF0) is in slot 6. Run there, it "feels as
fast as the 2 line scroll", and the timing program said about 187 ms a
scrolled line, which cannot both be so: at 187 the 60 lines take some 13
seconds, against 4 for the second image. The figure is not explained. A
carry between FRAMES' bytes during one of the program's three reads would
add 71 or 194 ms, but is a chance in several hundred, and neither makes 187
of the 75 expected.

So a second program went into `/TAP` (`scroll2.tap`, not in the tree
either), which reads FRAMES until two reads agree and prints the frame
counts. David's readings from it, on the third image: 45 frames for the 22
lines, 401 for the 60, "77ms more". The arithmetic holds (401/60 less
45/22 is 4.64 frames, 77 ms at 60 a second), and 401 frames is under 7
seconds. So the 187 was a wrong reading, of unknown cause, and the image
as built scrolls at 77 ms a line on the 2068 where ROM 2.5 measured 57.
The emulator gives 38 and 310 frames for the same program; allowing for
its 50 frames a second, the 22 lines agree with the 2068 to within 1% and
the scroll is 13% slower on the 2068, which is not explained
([the reference page](reference/rom/home-screen.md#the-64-column-block--dcol64)).
The ROM 2.5 and second-image readings are from the first program and have
not been repeated with the second.

The long edit line (point 3) was then tried on the v3 card, with the third
image in slot 6: "I did the long edit line; worked just fine".

Still open on the v3 card: `LIST` and the automatic listing (5), the
Pico's commands (6), the Megabank (7, and whether the board was fitted for
the runs above), the two power cycles (9), and the screen's colours; the
image as now built has been booted, timed and given a long edit line.

On a v2 card, 2026-12-08: the image (crc32 92735BF0) went onto the SD card
as `/TAP/TS64.ROM`, for the ROM Loader to write; the slot suggested was
SRAM slot 5, as for the direct crossing's test on that card. David's
report is the timing program's three figures, "45, 401, 77": the same
frame counts and the same 77 ms as on the v3 card. The 60 lines at 401
frames are the 64-column scroll (ROM 2.5 would be nearer 330), so the
image booted from the slot and loaded a program from the card there. He
then confirmed the rest of what was asked: "can confirm the proper banner
and peek values. NEW worked." So points 1, 2, 4 and 8 hold on the v2 card
(1 without the detail of the colours).

Later the same day on the v2 card, points 3 and 5: "long list worked.
editing a line works. I edited a line that was 2 lines high; added enough
keywords to make it 3 lines. Works fine." So a `LIST` longer than the
screen, editing a line, and an edit line growing from two rows of the
lower screen to three all hold there. Whether "scroll?" was answered with
N, SPACE or STOP was not said. Then point 6: "tpi:info, CAT and LOAD all
work". Point 9 does not apply to an SRAM slot.

The colours on the v2 card: "border changes the border color. Neither INK
nor PAPER has any effect", which is what the image is built to do (mode 6
has no colour per character).

Point 7, the Megabank, on the v2 card: `SAVE "r:test"` gave report J, and
`CAT "r:"` gave report J with two short marks on the otherwise empty
screen (a photograph: "J Invalid I/O device, 0:1" and two dashes a third
of the way down). Two things, taken apart in the emulator:

- **The marks are a bug in the image, now fixed.** The module's error trap
  in HOME (14B2h) puts the bank stack pointer back when a report is raised
  inside the module. It wrote to 65CEh, the pointer's address in mode 0;
  in this image the pointer is at FD8Eh, and 65CEh is in the second display
  file, row 6, columns 29 and 31. So every such report drew two bytes
  there and left the real pointer four bytes lower each time, which after
  enough reports would have run it into the bank code. The emulator shows
  both, and neither after the fix (a ninth patch, HOME 14B4h; the image's
  crc32 is then 28A4C0EB). On the 2068 since: below.
- **The J is the v2 card's, not the image's.** The RAM disk's file system
  (`TS/ramdisk.py`) is frozen into the v3 card's firmware only
  (`src/boards/TSPICO_V3/manifest.py`; `src/manifest.py`, the v2 build's,
  has no line for it). On a v2 card an `r:` command from a 2.5 ROM gets as
  far as `RD_START`'s `from TS import ramdisk`, which raises; the command
  loop's catch-all answers with the one status byte J and no text
  (`FAIL_CMD`), which is the photograph: a report and no line above it.
  `SAVE "r:test"` goes the same way at its first block. This is by design
  (the Megabank spec's "Firmware"; [tspico-disk.md](reference/firmware/tspico-disk.md),
  "The Megabank's RAM disk") and is the same under ROM 2.5, whatever the
  firmware's number: 2.5.4 and 2.5.5 differ in the ROM they carry, not in
  this code. David, the next day: "on a v3 board, CAT "r:" works. on a v2
  board, I get a J error" (the v3 on firmware 2.5.4, the v2 on 2.5.5;
  which ROM the v3 was running was not said). ZEsarUX gives the
  photograph when its firmware host is started without the module, as a v2
  build is: the image as it was on the card (crc32 92735BF0) answers
  `CAT "r:"` with report J, no text, and the two marks at row 6, columns
  29 and 31, and a second `CAT "r:"` leaves the bank stack pointer four
  bytes lower again (FD8Ah, then FD86h). The v2 card's own
  `/activity.log`, which would name the failed import, has not been read.
  With the module there, as on a v3 card, a board with no RAM disk gives J
  with the line "No RAM disk: FORMAT "r:" makes one", and after
  `FORMAT "r:"` every command works, in ROM 2.5 and in this image alike.
- **The firmware now says why** (`RD_NEEDS_V3`,
  [tspico-disk.md](reference/firmware/tspico-disk.md#rd_needs_v3quietfalse)):
  on a build with no RAM disk an `r:` command is answered with "r: needs a
  v3 card" and J. In the same emulator set-up, ROM 2.5 and the fixed image
  each print that line above the report for `CAT "r:"`, `SAVE "r:test"`,
  `LOAD "r:test"`, `FORMAT "r:"` and `SAVE "tpi:ram"`; in the image no mark
  is drawn and the pointer stays at FD8Eh.

So on a v2 card point 7 comes down to one thing: `CAT "r:"` with the fixed
image should give the line of text and report J, and leave the screen
clean. **It does** (2026-12-09): the v2 card with the firmware built from
this change (CI's build of `f910031`, which the card reports as its
`BUILD_VERSION`) and the fixed image on its SD card as `TS64.ROM` (read
back there as crc32 28A4C0EB), loaded by the ROM Loader as before. David:
"CAT "r:" prints the message, J, clean screen". That is one command, once:
`SAVE "r:test"` and the other `r:` commands were not reported, and the
pointer was not read on the 2068.

**The fixed image on the v3 card** (2026-12-09). The card had been given
the 2.5.6 release's `firmware-v3.uf2` (David: "tpi:info shows firmware
2.5.6 on the v3"), and its `/slots/F06.bin`, read over USB as 32,768 bytes and
crc32 92735BF0, was replaced by the fixed image and read back as 28A4C0EB.
Booted from that slot, David: "it boots into 64 columns, CAT "r:" works".
That is the first `r:` command known to have run in the image on a 2068
(the v3's earlier `CAT "r:"` did not say which ROM it ran under), with the
board's code at its 64-column addresses. Then, asked to try a command that
fails: "LOAD "r:nosuch" gave an F error with no screen corruption. CAT
"r:" gives the appropriate directory listing." Report F is the firmware's
answer for a name the RAM disk does not have.

That `LOAD` turned out not to test the fix. In ZEsarUX with the board's
model, the image as it was before the fix (92735BF0) gives the same clean
report F for `LOAD "r:nosuch"`, twice, with the bank stack pointer where
it was: a tape-path failure does not come back through the module's trap.
The disk keywords do. There, after `FORMAT "r:"`, `ERASE "r:nosuch"`
prints "Not found: r:nosuch" and report F, and `CAT "r:zz*"` gives report
Q; in the old image each draws the two marks at row 6, columns 29 and 31,
and leaves the pointer 4 bytes lower (FD8Ah, FD86h, FD82h after three),
and in the fixed image none draws anything and the pointer stays at FD8Eh.
So the check for the fix on the v3 card is `ERASE "r:nosuch"`: the line of
text, report F, and nothing at row 6; and `CAT "r:zz*"`: report Q and
nothing at row 6. David, given those two and what each should show: "both
the ERASE and CAT tests passed". That is the fix seen on the v3 card, on
the path it changed. It is his summary, not a description of the screen,
and the pointer was not read on the 2068. Then the rest of point 7:
"save, load, and format worked." With those, every command point 7 names
has run in the image on a 2068 with the v3 card and the board. What was
saved, how the loaded program was checked and the order of the three were
not said. Not run there: the `r:` channels (`OPEN #`), `COPY` and `MOVE`
with `r:` names, and `SAVE "tpi:ram"`.

**Getting the image.** It is one 32K file, in three places:

- A release from
  [v2.5.6](https://github.com/timex-sinclair-projects/tspico-firmware-build/releases/tag/v2.5.6)
  on has it as `TS64.ROM`, among the release's files and in the bundle
  (`ts-pico-<tag>.zip`) as `SD card/TAP/TS64.ROM`. v2.5.5 and the releases
  before it do not have it.
- Every CI run of `build.yml` has it as `TSPICO-64.ROM` in the
  `tspico-fdd-rom` artifact, kept 30 days; downloading an artifact needs a
  GitHub login.
- From a checkout, with Python 3 and sjasmplus on the PATH:
  `python3 tools/build-rom.py --col64 --verify` writes
  `build/TSPICO-64.ROM`.

All three are the same build, so at one commit the same bytes: crc32
28A4C0EB as of 2026-12-09. v2.5.6, made that day, was the release step's
first run: its log gives `TS64.ROM crc32 28A4C0EB`, the release lists
`TS64.ROM` at 32,768 bytes, and the zip's listing in the log has
`SD card/TAP/TS64.ROM` and no `SD card/TAP/TAP` or `SD card/help/help`.
That is from the log and the release's file list: the zip and the released
file were not downloaded and opened. The artifact's first upload, on the
pull request that added it, reported five files where there had been four.

**Loading it, v3 card.** A boot image is a 32K file in `/slots` on the
Pico's flash. With the card on USB, and the image built as above (or
`TS64.ROM` from a release in place of `build/TSPICO-64.ROM`):

```
python3 tools/build-rom.py --col64 --verify
mpremote connect <port> fs cp build/TSPICO-64.ROM :/slots/F06.bin
mpremote connect <port> reset
```

Slots 4 to 9 are empty in the release's flash map, but look first
(`mpremote connect <port> fs ls :/slots`): a board may have something
there. An even slot whose next slot is empty too is the safe choice,
because a 64K dock image in an even slot takes the next one as its upper
half. Slot 1, the release ROM, is not touched. (The file can go on the SD
card instead, as `/slots/F06.bin`, for `CODE 3,6`.)

Then on the 2068: `SAVE "tpi:boot" CODE 2,6`. The v3 card resets the 2068
into the image. The setting is one-shot: the next power-on boots the image
once more, and the one after that is back to ROM 2.5. So a boot that hangs
or shows nothing is undone by switching off and on twice.

**Loading it, v2 card.** Mount `TSPICO-64.ROM` and `LOAD ""` runs the ROM
updater, which writes the flash slot you pick; use an empty one, then
`SAVE "tpi:boot" CODE 2,n: NEW`. As run on 2026-12-08: the file was
`/TAP/TS64.ROM`, `LOAD "tpi:TS64.ROM"` then `LOAD ""`, an SRAM slot
(answer 1, then 5), and `y` at the Loader's "Boot to ROM ... NOW". An
SRAM slot erases nothing in flash and is gone at power-off, when the v2
boots ROM 2.5 again.

**What to check**, in this order, with the result or a photo of anything
that differs:

1. The boot: three lines at the bottom in 64-column text, the last "© 2026
   TS-Pico 64 ROM v2.5", then the cursor as an inverse K. Which colours
   the screen has is worth noting: the image leaves them as Timex's mode
   switch sets them.
2. `PRINT PEEK 23746` is 6 (the video mode). `PRINT PEEK 23730+256*PEEK
   23731` is 63255 (RAMTOP). `PRINT PEEK 63936` is 245 (the direct
   crossing, at its 64-column address).
3. A line of more than 64 characters typed in: it runs onto a second row
   of the lower screen and the screen above moves up.
4. `10 FOR i=1 TO 60: PRINT i,i*i,"to the right edge": NEXT i` and `RUN`:
   three columns 16 apart, "scroll?" after 22 lines and after every 22
   more, and a clean scroll, a line at a time. How fast the lines come
   once the screen is full, against the first 22, is the thing to judge;
   `LOAD "tpi:scroll.tap"` then `LOAD ""` puts a number on it.
5. `LIST`, then ENTER for the automatic listing.
6. `SAVE "tpi:info"`, `CAT`, and a `LOAD` of a program from the card.
7. With the Megabank fitted, on a v3 card: `CAT "r:"` (and `FORMAT "r:"`
   if it says there is no RAM disk, which erases the board), then
   `SAVE "r:test"`, `NEW`, `LOAD "r:test"`, and `LIST`. The board's code
   runs from its 64-column addresses here. On a v2 card every `r:` command
   gives report J (the RAM disk is the v3 card's), with "r: needs a v3
   card" above it from firmware later than 2.5.5; there, `CAT "r:"` checks
   only that the report leaves the screen clean.
8. `NEW`: the three lines again, still 64 columns.
9. Off and on: the image once more. Off and on again: ROM 2.5.

## Risks

- **The Megabank's part of TS-Pico 64 has had one pass on a 2068.** The
  picture, the boot's mode switch, the editor, listings and
  the Pico's commands have been seen on a 2068 with both cards
  ([the results](#trying-ts-pico-64-on-a-2068)). Of the RAM disk's
  commands, which need the v3 card, `CAT "r:"` has listed the disk there
  in the fixed image, a `LOAD` of a missing file has given its report,
  and `ERASE "r:nosuch"` and `CAT "r:zz*"` have ended in theirs through
  the error trap with the screen left clean, and a `SAVE` to the RAM
  disk, a `LOAD` from it and `FORMAT "r:"` worked. Each was run by hand
  and reported in a line, once, on one board. The `r:` channels, `COPY`
  and `MOVE` between the RAM disk and the card, and the `tpi:ram` backup
  have not been run in the image on a 2068.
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
   -DCOL64`), nine patches, the boot hook (`C64_BOOT`), the build
   (`build-rom.py --col64`, which CI runs), host tests on the block at 64
   columns, and ZEsarUX end to end ([what ran](#what-ran)).
3. **TS-Pico 64 on a 2068**, v3 then v2, with and without the Megabank.
   Started on the v3 ([the checklist](#trying-ts-pico-64-on-a-2068)). Its
   first finding, the scroll's speed, has had three rounds there: the image
   as now built scrolls at 77 ms a line against ROM 2.5's 57.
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
