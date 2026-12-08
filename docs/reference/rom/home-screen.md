# HOME's screen block: `screen.asm`

Source: [`src/rom/home/screen.asm`](../../../src/rom/home/screen.asm) (HOME
0500h–09E6h, 1,255 bytes), assembled and compared with the image by
[`tools/build-rom.py`](../../../tools/build-rom.py)'s `screen_check`; tested
by [`rom_screen_hosttest.py`](../../../src/test/rom_screen_hosttest.py).

Everything in HOME that puts a character on the screen is one run of code:
PRINT-OUT and its control codes, the character plotter, the attribute
writer, the scroll logic, CLS, and the three routines that know how the
display file is laid out. It is Timex's code, which is Sinclair's with a few
changes, and it is the same bytes in ROM 2.0 (the SYNC layer), 2.4 and 2.5.
The TS-Pico changed one word of it: PRINT-OUT's first `CALL`, which goes to
the character router at 0A09h ([home.md](home.md#0a02h0a2fh-copy-the-character-router-copy-buff)).

`screen.asm` is that run as assembler source. It changes no image:
`build-rom.py` assembles it on every build and stops unless the result is
the image's 0500h–09E6h byte for byte. It is in the tree to be varied. A ROM
image for another screen shape
([64-column-proposal.md](../../64-column-proposal.md)) is this file with its
`SHAPE` lines changed, and everything outside it left alone.

## Positions

`B` is the line, 24 for the top row and counting down. `C` is the column,
33 for the left edge and counting down, so `C` = 1 means the row is full and
the next character wraps first. `HL` is the position's address, in the
display file or in the printer's buffer. Three sets of variables hold a
position: the upper screen's, the lower screen's and the printer's. FLAGS
bit 1 says the printer is in use; TV_FLAG bit 0 says the lower screen is.
`PO_FETCH` loads `B`, `C` and `HL` from whichever applies and `PO_STORE`
puts them back.

For the lower screen `B` counts from the lower screen's own top:
`CL_SET` adds DF_SZ and takes 24 off before working out the address, so
`B` = 23 with DF_SZ = 2 is the bottom row of the display.

## Where the rest of the ROM comes in

The block is entered at nineteen addresses. The source ends with an
`ASSERT` for each, so a variant that moves one does not assemble. Eighteen
are routines. The nineteenth is a `RET`.

| Label | HOME | Entered from |
|---|---|---|
| `PRINT_OUT` | 0500h | the initial channel records of K, S and P (the words at 11AAh, 11AFh, 11B9h); `CALL 0500h` at 0CC7h and 1620h; Timex's function table (EXROM 1FC4h) |
| `PO_BACK` | 053Ah | Timex's function table (EXROM 1EECh) |
| `PO_RIGHT` | 0554h | Timex's function table (EXROM 1EEAh) |
| `PO_ENTER` | 0566h | Timex's function table (EXROM 1EE8h) |
| `PO_AT` | 05B2h | Timex's function table (EXROM 1FC2h) |
| `EXROM_RET` | 0619h | EXROM 17C7h: `LD HL,0619h / JP 08DDh`, which switches to HOME and returns to this address. It has to be a `RET` |
| `PO_FETCH` | 061Ah | the character router, 0A0Fh (`JP NC,061Ah`) |
| `PO_FETCH_T` | 061Eh | the character router, 0A16h, with its own test of FLAGS bit 1 still in the flags |
| `PO_GR_1` | 066Dh | 0A7Ah: a block graphic for the Pico's printer |
| `PO_ATTR` | 0710h | 265Dh (the end of PLOT); Timex's function table (EXROM 1FC0h) |
| `PO_MSG` | 073Fh | 0DEAh (the report printer); EXROM 03F0h, 0518h, 0872h; Timex's function table (EXROM 1EE6h) |
| `PO_TOKENS` | 0745h | 0A6Fh: the token expander |
| `TEMPS` | 0888h | 0C83h, 0CB3h, 12B0h, 1C01h, 1C32h, 216Fh, 263Bh, 27D3h; Timex's function table (EXROM 1FBEh) |
| `CLS` | 08A6h | 0DDFh, 191Ch, 1F4Dh; the command table (the word at 19C0h); EXROM 220Dh; Timex's function table (EXROM 1EE4h) |
| `CLS_LOWER` | 08A9h | 09FBh, 0C27h, 0E6Fh, 0EFDh, 223Dh, 2268h; EXROM 08C1h, 22EAh; Timex's function table (EXROM 1FBCh) |
| `CL_ALL` | 08EAh | 0E6Ch, 14E9h; Timex's function table (EXROM 1FBAh) |
| `CL_SET` | 0914h | 0A47h, 0CEAh, 2265h, 231Bh |
| `CL_SC_ALL` | 0939h | Timex's function table (EXROM 1EE2h) |
| `CL_LINE` | 097Fh | 14F3h (the automatic listing) |

How the list was made, and how the test keeps it: every `CALL` and `JP`
(plain or conditional on Z or C) in HOME outside the block whose operand is
inside it; every `LD HL,nnnn` in the EXROM that is followed by a `JP` or
`CALL` (the EXROM's way of calling HOME) with `nnnn` inside it; and every
word of Timex's function table, EXROM 1EDCh–1FC5h, that points inside it.
Four HOME bytes look like such a `CALL` or `JP` and are not: 1994h (the
command table's entry for FOR), 1C79h and 2E33h (the operand of a `CP`),
and 37C4h (the displacement of a `JR`). A scan for instructions cannot
find everything, so the test also takes seven places from the listings: the
data words that hold `PRINT_OUT`'s and `CLS`'s addresses (the channel
records and the command table), and three `LD HL,nnnn` in the EXROM that
come a few instructions before their jump (0518h, 0872h, 08C1h).

## What the block uses from outside

| Name | HOME | What |
|---|---|---|
| `TKN_TABLE` | 0098h | the keyword table |
| `PO_ROUTE` | 0A09h | the TS-Pico's character router. The genuine ROM calls `PO_FETCH` here |
| `COPY_BUFF` | 0A23h | send the ZX Printer's buffer (the TS-Pico's hook jumps to the EXROM) |
| `KEY_INPUT` | 0C0Eh | channel K's input routine, which `CL_CHAN` puts back in its record |
| `WAIT_KEY` | 11CFh | wait for a key, for "scroll?" |
| `CHAN_OPEN` | 1230h | make the channel of stream `A` current |
| `REPORT_B` | 1F29h | `B Integer out of range` |
| `CO_TEMP_5` | 23BBh | INK to OVER with their parameter |

| Variable | Address | What |
|---|---|---|
| `TVDATA` | 5C0Eh | a control code, and its first parameter in the byte after |
| `CHARS` | 5C36h | the font, less 256 |
| `FLAGS` | 5C3Bh | bit 0: no leading space before a keyword; bit 1: the printer; bit 4: Timex's keyword codes print as characters |
| `TV_FLAG` | 5C3Ch | bit 0: the lower screen; bit 4: an automatic listing; bit 5: the lower screen is to be cleared |
| `LIST_SP` | 5C3Fh | the stack pointer an automatic listing ends with |
| `BORDCR` | 5C48h | the lower screen's attribute |
| `CURCHL` | 5C51h | the current channel's record |
| `DF_SZ` | 5C6Bh | lines in the lower screen |
| `UDG` | 5C7Bh | the user-defined graphics |
| `COORDS` | 5C7Dh | the last point plotted; `CL_ALL` zeroes it |
| `PR_CC` | 5C80h | the printer buffer's position |
| `ECHO_E` | 5C82h | the end of the edit line's echo |
| `DF_CC` | 5C84h | the upper screen's position, as an address |
| `DFCCL` | 5C86h | the lower screen's |
| `S_POSN` | 5C88h | the upper screen's position: `C`, then `B` |
| `SPOSNL` | 5C8Ah | the lower screen's |
| `SCR_CT` | 5C8Ch | scrolls left before "scroll?" is asked |
| `ATTR_P` | 5C8Dh | the permanent colours, and their mask in the byte after |
| `ATTR_T` | 5C8Fh | the temporary colours, and their mask |
| `P_FLAG` | 5C91h | OVER, INVERSE, INK 9 and PAPER 9: temporary in the even bits, permanent in the odd |
| `MEMBOT` | 5C92h | a block graphic's 8 bytes are built here |

`BLOCK` (0500h) and `BLOCK_SIZE` (1,255) are the block's place and length;
`BLOCK_END` (09E7h) is the label after its last byte, where HOME's next
routine starts.

| Constant | Value | What |
|---|---|---|
| `BLOCK` | 0500h | the `ORG` |
| `BLOCK_SIZE` | 04E7h | 09E7h less `BLOCK`. An `ASSERT` holds the assembly to it |
| `BLOCK_END` | 09E7h | one past the last byte |

## The routines, in address order

### PRINT-OUT and the control codes (0500h–05EFh)

| Label | HOME | What it does |
|---|---|---|
| `PRINT_OUT` | 0500h | The output routine of channels K, S and P; `A` is the code. Calls `PO_ROUTE` first. 20h and above go to `PO_ABLE`. Timex: 0Ch does too while FLAGS bit 4 is clear, and prints as the keyword DELETE |
| `PO_CTRL` | 0513h | 06h–17h jump through `CTLCHRTAB` with the position fetched on the way (the routine's address is pushed and `PO_FETCH` returns to it). Anything else below 20h is `PO_QUEST` |
| `CTLCHRTAB` | 0528h | 18 bytes, one a code from 06h: the distance from the byte to its routine. 06h comma, 08h and 09h cursor left and right, 0Dh ENTER, 10h–15h `PO_1_OPER`, 16h and 17h `PO_2_OPER`; the rest `PO_QUEST` |
| `PO_BACK` | 053Ah | Cursor left. At the left edge it goes to the last column of the line above, and stays put on the top row |
| `PO_BACK_2` | 054Fh | The printer, or the top row: back to the left edge |
| `PO_BACK_3` | 0551h | `JP CL_SET` with the new position |
| `PO_RIGHT` | 0554h | Cursor right: a space printed with OVER 1, P_FLAG put back after |
| `PO_ENTER` | 0566h | ENTER. The printer: `COPY_BUFF`. The screen: the left edge, `PO_SCR`, one line down, `CL_SET` |
| `PO_COMMA` | 0576h | Comma: spaces to column 0 or 16, whichever comes next, through `PO_FILL` |
| `PO_QUEST` | 0580h | A code with nothing to print: `?` |
| `PO_TV_2` | 0584h | The first parameter of AT or TAB: into `TVDATA`+1, and the next character goes to `PO_CONT` |
| `PO_2_OPER` | 058Ch | AT, TAB: the next character goes to `PO_TV_2` |
| `PO_1_OPER` | 0591h | INK to OVER: the next character goes to `PO_CONT` |
| `PO_TV_1` | 0594h | The control code into `TVDATA` |
| `PO_CHANGE` | 0597h | The current channel's output address = `DE`. This is how a control code takes the characters that follow it |
| `PO_CONT` | 059Eh | The last parameter. Puts `PRINT_OUT` back in the channel, then INK to OVER go to `CO_TEMP_5`, TAB to `PO_TAB`, and AT falls into `PO_AT` with `B` the row and `C` the column as given |
| `PO_AT` | 05B2h | AT. Turns the row and column into `B` and `C`; a column past 31 or a row past 21 is `REPORT_B`. On the lower screen it goes to `PO_SCR`, which lets the lower screen grow; a row inside the lower screen is `REPORT_5` |
| `PO_AT_ERR` | 05C3h | The range check's `JP C,REPORT_B`, and the rest of AT |
| `PO_AT_SET` | 05D6h | `JP CL_SET` |
| `PO_TAB` | 05D9h | TAB: `A` = the first parameter, the column's low byte |
| `PO_FILL` | 05DAh | Spaces up to column `A` mod 32, none if already there. Sets FLAGS bit 0 |
| `PO_SPACE` | 05E7h | The loop: a space through `PO_SAVE`, `D` times |

### The position, and one character (05F0h–070Fh)

| Label | HOME | What it does |
|---|---|---|
| `PO_ABLE` | 05F0h | Print the code in `A` (`PO_ANY`) and fall into `PO_STORE` |
| `PO_STORE` | 05F3h | `B`, `C`, `HL` to the upper screen's variables (`S_POSN`, `DF_CC`) |
| `PO_ST_E` | 0607h | or the lower screen's (`SPOSNL`, `ECHO_E`, `DFCCL`) |
| `PO_ST_PR` | 0613h | or the printer's (P_POSN, the column only, and `PR_CC`) |
| `EXROM_RET` | 0619h | `PO_ST_PR`'s `RET`. The EXROM returns to HOME through it, so it is pinned |
| `PO_FETCH` | 061Ah | The opposite of `PO_STORE`: tests FLAGS bit 1 |
| `PO_FETCH_T` | 061Eh | and takes the printer's if it was set, else the upper or the lower screen's by TV_FLAG bit 0 |
| `PO_F_PR` | 0634h | The printer's: `C` from P_POSN, `HL` from `PR_CC` |
| `PO_ANY` | 063Bh | One printable code. Timex's part: 0Ch becomes 7Ah, DELETE's place among the keywords |
| `PO_ANY_1` | 0643h | 7Ch (STICK) and 7Eh (FREE) always print as keywords; 7Bh, 7Dh and 7Fh (ON ERR, SOUND, RESET) do while FLAGS bit 4 is clear, and as `{`, `}` and © otherwise |
| `PO_ANY_2` | 0659h | Sinclair's PO-ANY: below 80h a character (`PO_CHAR`), 80h–8Fh a block graphic built by `PO_GR_1` and plotted from `MEMBOT`, 90h and above `PO_T_UDG` |
| `PO_GR_1` | 066Dh | A block graphic's 8 bytes at `MEMBOT` from the low four bits of `B`: bits 0 and 1 are the top half's right and left quarters, bits 2 and 3 the bottom half's |
| `PO_GR_2` | 0673h | One half: the byte for two bits of `B` |
| `PO_GR_3` | 0681h | stored four times |
| `PO_T_UDG` | 0687h | 90h–A4h: a UDG, `PO_CHAR_2` with the UDG area as the font. A5h and above: `PO_T` |
| `PO_T` | 0694h | A keyword: `PO_TOKENS`, then `PO_FETCH` again, because the keyword's characters went out through `RST 10h` and moved the position |
| `PO_CHAR` | 069Ah | A character of the font at `CHARS` |
| `PO_CHAR_2` | 069Fh | `BC` = a font's base, `A` = the index. Clears FLAGS bit 0, and sets it again for a space, so that a keyword after a space has no leading space of its own |
| `PO_CHAR_3` | 06ABh | `DE` = the base + 8 × `A`: the character's 8 bytes |
| `PR_ALL` | 06B4h | The plotter. `DE` = the 8 bytes, `B`, `C`, `HL` the position. If the row is full (`C` = 1): the next line, the left edge, and for the printer `COPY_BUFF` |
| `PR_ALL_1` | 06C8h | At the left edge, `PO_SCR` (which scrolls if this is the foot). Then `B` = FFh for OVER 1 |
| `PR_ALL_2` | 06D9h | `C` = FFh for INVERSE 1; `A` = 8, the bytes to write; for the printer, FLAGS2 bit 1 (the buffer is in use) and the carry |
| `PR_ALL_3` | 06EBh | `DE` = the position, `HL` = the bytes |
| `PR_ALL_4` | 06ECh | One byte: what is there `AND B`, `XOR` the character's byte, `XOR C`. The screen: `INC D`, the next pixel line |
| `PR_ALL_5` | 06F6h | The next byte; after eight, `PO_ATTR` (the screen only), and the position one column on |
| `PR_ALL_6` | 0708h | The printer: the next line of its buffer is 32 bytes on |

### Attributes, messages and keywords (0710h–078Fh)

| Label | HOME | What it does |
|---|---|---|
| `PO_ATTR` | 0710h | The attribute of the cell whose last pixel byte is at `HL`: what is there, with `ATTR_T` under its mask. PAPER 9 (P_FLAG bit 6): black paper, or white if the ink is dark |
| `PO_ATTR_1` | 072Fh | INK 9 (P_FLAG bit 4): black ink, or white if the paper is dark |
| `PO_ATTR_2` | 073Dh | Store it |
| `PO_MSG` | 073Fh | Message `A` of the table at `DE`. Entries end in a byte with bit 7 set, and the table starts with one such byte |
| `PO_TOKENS` | 0745h | Keyword `A` of `TKN_TABLE`: a token's code less A5h, or one of Timex's 7Ah–7Fh as it is (1Fh is taken off: they follow COPY in the table) |
| `PO_TOK_1` | 074Eh | The number kept on the stack for `PO_TR_SP` |
| `PO_TABLE` | 074Fh | `PO_SEARCH`, then a leading space unless the entry does not start with a letter or FLAGS bit 0 is set |
| `PO_EACH` | 075Dh | The entry's characters through `PO_SAVE`. A trailing space follows if it ended in a letter or `$` |
| `PO_TR_SP` | 0770h | except after RND, INKEY$ and PI (numbers below 3) |
| `PO_SAVE` | 0776h | `RST 10h` with `DE` and the alternate registers kept. So the characters go through the current channel's output routine, whatever it is |
| `PO_SEARCH` | 077Ch | `DE` = entry `A` of the table at `DE`. Carry if `A` is below 20h or the entry does not start with a letter |
| `PO_STEP` | 077Fh | The loop: past `A` + 1 end markers |

### Scrolling (0790h–0887h)

| Label | HOME | What it does |
|---|---|---|
| `PO_SCR` | 0790h | Called with `B` = the line before a character is put at the start of a line, and by ENTER and AT. Nothing for the printer. Returns through `CL_SET`. The upper screen: nothing unless the line is the lower screen's first. Then, in an automatic listing (TV_FLAG bit 4) that has shown the current line (BREG), the listing ends: stream 0 opened, `SP` from `LIST_SP` |
| `REPORT_5` | 07C1h | `5 Out of screen` |
| `PO_SCR_2` | 07C3h | Counts `SCR_CT` down. At zero it asks "scroll?" on the lower screen with the colours and P_FLAG kept, and waits for a key: SPACE, STOP, N or n is `REPORT_D`. `SCR_CT` starts again from 24 less the line |
| `PO_SCR_3` | 080Dh | `CL_SC_ALL`, then the attributes of the line the scroll freed are exchanged with the bottom row's |
| `PO_SCR_3A` | 082Bh | The exchange, 32 bytes |
| `SCROLL_MSG` | 0833h | The message table for "scroll?": 80h, then the text with bit 7 set on the `?` |
| `REPORT_D` | 083Bh | `D BREAK - CONT repeats` |
| `PO_SCR_4` | 083Dh | The lower screen. `B` below 2 is `REPORT_5`. If the line plus DF_SZ is past the display, the lower screen grows by the difference |
| `PO_SCR_4A` | 0857h | One line more: DF_SZ up by one. When it reaches the upper screen's print line, that line moves up too and the whole display scrolls |
| `PO_SCR_4B` | 0868h | `CL_SCROLL` for that line; after the last, the colours back and the upper screen's position stored again (its address moved) |

### Colours and clearing (0888h–0938h)

| Label | HOME | What it does |
|---|---|---|
| `TEMPS` | 0888h | The permanent colours and their mask to `ATTR_T`; for the lower screen `BORDCR` and no mask |
| `TEMPS_1` | 0896h | P_FLAG's permanent bits to the temporary places; the lower screen: the temporary bits clear |
| `TEMPS_2` | 08A0h | The temporary bits only are changed |
| `CLS` | 08A6h | The command: `CL_ALL`, then `CLS_LOWER` |
| `CLS_LOWER` | 08A9h | Clears the lower screen's DF_SZ lines (`CL_LINE`) in the border's colours, gives the lines above its bottom two the upper screen's colours, and makes DF_SZ 2 |
| `CLS_1` | 08C2h | A row of attributes, 32 |
| `CLS_2` | 08C4h | One attribute |
| `CLS_3` | 08C9h | For each line more than two |
| `CL_CHAN` | 08CFh | Channel K opened, and its record's routines put back: output `PRINT_OUT`, input `KEY_INPUT` |
| `CL_CHAN_A` | 08DBh | The two words; then the lower screen's position to its first line, left edge (`B` = 23, `C` = 33) and `CL_SET` |
| `CL_ALL` | 08EAh | `COORDS` zeroed, FLAGS2 bit 0 cleared, `CL_CHAN`, channel S opened, `TEMPS`, all 24 lines cleared, channel S's output routine put back to `PRINT_OUT`, `SCR_CT` = 1, the position to the top left |
| `CL_SET` | 0914h | `B`, `C` = a position: its address worked out (`CL_ADDR`), and all three stored (`PO_STORE`). The printer: the address is in its buffer at 5B00h |
| `CL_SET_1` | 0929h | The line's address |
| `CL_SET_2` | 092Fh | plus 33 − `C` |

`CL_CHAN` and `CL_ALL` are why a program cannot keep its own output routine
in channel K or S across a `CLS`: both write `PRINT_OUT`'s address back.
(`PO_CONT` does the same after every control code with a parameter.)

### The display file's layout (0939h–09E6h)

| Label | HOME | What it does |
|---|---|---|
| `CL_SC_ALL` | 0939h | Scroll 23 lines up by one |
| `CL_SCROLL` | 093Bh | Scroll the lowest `B` lines up by one. Each of the 8 pixel lines is moved in turn |
| `CL_SCR_1` | 0940h | One pixel line |
| `CL_SCR_2` | 0948h | A row at the top of a block of 8 rows goes to the last row of the block above |
| `CL_SCR_3` | 0954h | The other rows of a block move 32 bytes back in one `LDIR`. After the 8 pixel lines the attributes move up a row, and the bottom line is cleared by falling into `CL_LINE` with `B` = 1 |
| `CL_LINE` | 097Fh | Clear the lowest `B` lines and set their attributes: `ATTR_P`, or `BORDCR` for the lower screen. Out: `C` = 33 |
| `CL_LINE_1` | 0985h | One pixel line |
| `CL_LINE_2` | 0988h | The rows of one block: a zero spread along them by `LDIR` |
| `CL_LINE_3` | 09BBh | The attributes, the same way |
| `CL_ATTR` | 09C3h | From where the pixel loop left `HL`: `DE` = the attribute address of that row, `BC` = 32 × the lines |
| `CL_ADDR` | 09D6h | `HL` = the display file address of the start of line `B` |

## `SHAPE`: what a variant changes

Fifty lines of the source carry the comment `SHAPE`. Each knows one of four
things, and a variant for another screen changes exactly these:

| What | Where |
|---|---|
| The row is 32 columns: the left edge is `C` = 33, the row is full at `C` = 1, a comma zone is 16, TAB is mod 32 | `PO_BACK`, `PO_ENTER`, `PO_COMMA`, `PO_AT`, `PO_FILL`, `PR_ALL`, `PO_SCR_3`, `CL_CHAN_A`, `CL_ALL`, `CL_SET_2`, `CL_LINE_3` |
| The screen is 24 lines | `PO_BACK`, `PO_AT`, `PO_SCR_2`, `PO_SCR_4`, `PO_SCR_4A`, `CL_ALL`, `CL_SET`, `CL_SC_ALL`, `CL_ADDR` |
| A character is 8 bytes, each 256 after the last; rows are 32 bytes apart in three blocks of 8 | `PR_ALL_2`, `PR_ALL_4`, `CL_SCROLL` to `CL_SCR_3`, `CL_LINE` to `CL_LINE_2`, `CL_ADDR` |
| The attributes are at 5800h, one byte a cell, 32 a row | `PO_ATTR`, `PO_SCR_3`, `CLS_LOWER`, `CLS_1`, `CL_SCR_3`, `CL_ATTR` |

The printer's lines (`PR_ALL_6`, and 5B00h in `CL_SET`) are marked too: its
buffer is 32 columns whatever the screen is.

Code outside the block also knows the shape, in about a dozen places a
variant has to patch as well: the editor's echo (0C8Fh, 0C9Fh, 0CAFh,
0CDEh, 0CEFh), INPUT (224Ch, 2254h, 2259h), 2319h, 14D3h, SCREEN$ (288Eh)
and PLOT's address routine (2603h) in HOME; in the EXROM, the display
constants of the printer and COPY code at 0322h, 175Ah, 177Ah, 1797h, 17CEh
and 1C4Ch. The disk module does not touch the screen.

## The build and the test

`build-rom.py`'s `screen_check` runs after the patches, on the finished
image: it assembles `screen.asm` in the build's temporary directory and
stops, naming the first address that differs, unless `screen.bin` is the
image's HOME 0500h–09E6h. Both ROM 2.4's and ROM 2.5's builds run it, so CI
fails if the source and either committed ROM part company
([overview.md](overview.md#toolsbuild-rompy-the-disk-command-layer)).

`rom_screen_hosttest.py` checks three things, in the Z80 interpreter where
it needs one:

1. **The bytes.** The assembly is 0500h–09E6h of `TSPICO-SYNC.ROM`,
   `TSPICO-24.ROM` and `TSPICO-25.ROM`.
2. **The entries.** The scan described above, on ROM 2.5; every address it
   finds must have an `ASSERT` in the source. It finds all nineteen.
3. **The screen.** ROM 2.5's HOME with the assembled block in place, RAM
   set up as after a `CLS` (the channel records, the streams, CHARS, a UDG),
   and characters sent through `RST 10h`. After each step the whole display
   file, the attributes and `S_POSN` are compared with a model of the
   32-column screen written in Python: characters, a full row and its wrap,
   ENTER, ENTER after a full row, AT, TAB forward and back, commas,
   keywords and their spaces, Timex's keyword codes, a UDG and block
   graphics, INVERSE and OVER, the scroll at the foot by ENTER and by a
   wrap, CLS, and the lower screen.

The model (`class Screen`) is the part a variant's test replaces: the same
steps against a 64- or 80-column model.

Not tested here: "scroll?" and its key, the automatic listing's stop, the
lower screen growing, the printer's side of each routine, and colours other
than the default. Nothing in this chapter has run on a 2068 as source; the
bytes it assembles to are the ROM's, which has.
