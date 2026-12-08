# Review brief: faster bank crossings with the TS-2068 Megabank fitted

The branch is `claude/megabank-fast-crossing`, from `origin/main` 19da8a5. Nothing is committed yet: the
changes are in the working tree of this worktree. This folder (`review/`) is for the review only and is
not meant to be committed.

**What I'd like from the reviewer:** check that the change is correct (Z80, the board's HSR rule, the
frame layout, the 64-column relocation, register contracts), that the behaviour differences listed below
are safe, and that the tests prove what they claim. The specific questions are in
[the questions for the reviewer](#questions-for-the-reviewer). Please don't take my reasoning on trust:
the code and the hand counts are here so they can be checked.

Files in this folder:

| File | What |
|---|---|
| `REVIEW.md` | this brief |
| `fast-crossing.diff` | `git diff --text 19da8a5 -- src/rom/fdd/bankapi.asm src/test/rom_bankapi_hosttest.py` (bankapi.asm is `binary` in `.gitattributes`, so a plain `git diff` hides it) |
| `bankapi-before.asm`, `bankapi-after.asm` | the whole file at 19da8a5 and now |
| `TSPICO-25-before.ROM` | the ROM at 19da8a5 (crc 24DF0AA6), for A/B runs and for running the new tests against the old code |
| `ab_speed.py` | the timing harness; copy it to `tools/emu/` to run it (it imports `session.py` from its own folder) |

## 1. The report

Ryan reported that with the RAM board fitted, ordinary operations seem slower than without it.

## 2. The cause

ROM 2.5 crosses between the EXROM (where the TS-Pico module runs) and HOME through the Timex bank API in
RAM at 6200h: `CALL_BANK` calls `SAVE_STATUS` (a 19-byte frame on the bank stack), `BANK_ENABLE`, the
target, and then `RESTORE_STATUS`. `tpi:` commands cross for every character they print. With a board,
each crossing also:

- In `BANK_ENABLE`, ran two passes over all 8 chunks, each reading OWNn through FDh/FCh and calling
  `NEWOWN`, even when nothing was mapped and nothing could change.
- In `RESTORE_STATUS`, wrote all 16 board registers back: OWN0–7 (each write also sets SUBn = n), then
  SUB0–7.

`SAVE_STATUS` reads the 16 registers and the select whether or not a board is fitted, so it is the same
cost both ways.

### How it was measured

The emulator is ZEsarUX, the Megabank build at `~/Documents/github/zesarux-tspico-lab/work/zesarux-megabank`.
The board model is enabled with env `MEGABANK=1` and disabled with `0`. The ROM is the same in both cases;
the boot's `MB_DETECT` finds the count (`PEEK 23742`, MAXBNK, is 64 or 0).

`ab_speed.py` types one immediate line, bracketed as `RANDOMIZE USR 60000: <case>: RANDOMIZE USR 60001`.
60000 and 60001 hold RETs. ZRCP breakpoints at those two PCs run `let var0=TSTATESP` and
`let var1=TSTATESP`, and the case's cost is `var1 - var0` in T-states. Further breakpoints count hits at
`BANK_ENABLE` (6499h), `SAVE_STATUS` (651Eh), `RESTORE_STATUS` (654Ah) and `CALL_BANK`. Ignore the
"frames counted" line: it includes the typing time, so it doesn't measure the case.

Running it:

```
cp review/ab_speed.py tools/emu/
ZESARUX=$HOME/Documents/github/zesarux-tspico-lab/work/zesarux-megabank \
TSPICO_ROM=$PWD/src/rom/TSPICO-25.ROM CASES=2,3 MEGABANK=1 python3 tools/emu/ab_speed.py
```

Run it again with `MEGABANK=0`, and with `TSPICO_ROM=$PWD/review/TSPICO-25-before.ROM` for the old code.
`CASES` are indices into the table at the top of the file: 2 is `SAVE "tpi:info"`, 3 is `SAVE "tpi:path"`.

**Gotcha:** `tools/emu/session.py` runs `pkill -f` on the emulator and host names. That kills any shell
whose own command line contains those strings, so run the harness from a script file, not an inline
`bash -c "...zesarux..."`.

## 3. The results

These are the extra T-states with the board, i.e. `MEGABANK=1` minus `MEGABANK=0` for the same ROM.

| Case (crossings) | No board | Board, 19da8a5 | + `BANK_ENABLE` fast path | + `RESTORE` fast path (now) |
|---|---|---|---|---|
| `SAVE "tpi:path"` (48) | ~904,000–905,500 T | +215,800 | +127,100 | +91,800 |
| `SAVE "tpi:info"` (588) | ~3.88–3.94 M T | +2.56 M | +1.25 M | +0.97 M |

For `tpi:info`, the restore fast path saves (1.25 M − 0.97 M) / 588 ≈ 485 T per crossing, against my hand
estimate of ~530. About 1,640 T per crossing are left: `OWNMAP` in `BANK_ENABLE` (~900) and the 8 reads
in the restore (~730). Each figure is a single emulator run. The no-board figure varied by about 0.2%
between runs.

## 4. The changes, one by one

All the changes are in `src/rom/fdd/bankapi.asm`, which `tools/build-rom.py --megabank` assembles twice
(RB = 0 and RB = 97C0h) and splices over RAM 6316h–6571h of the bank code. The 64-column copy runs 97C0h
higher; every word that differs between the two assemblies is added to the relocation table
automatically. That table went from 61 to 66 entries (33 from bankapi.asm).

The entry points are fixed (GET_WORD 6316h, PUT_WORD 633Bh, GET_STATUS 6405h, GET_CHUNK 644Dh,
GET_NUMBER 645Eh, BANK_ENABLE 6499h, SAVE_STATUS 651Eh, RESTORE_STATUS 654Ah). The code between them is
packed, and each region ends in an `ASSERT`. There was about 8 bytes free in all, which drove the shape
of change B.

### A. `BANK_ENABLE`'s fast path (10 bytes)

After `TIMEX_HSR` has worked out H, the HSR Timex's code would set:

```
        ld      a,(NBANKS)
        and     a
        jr      z,.f4              ; (existing) no board
        call    ISBOARD            ; B: the board's bank, or 0
        ld      a,b
        and     a
        jr      nz,.slow           ; a board bank: the loops
        call    OWNMAP             ; A = 0: the chunks any bank owns
        and     a
        jr      z,.f4              ; none, and none asked for: no OWNn changes
.slow:  ld      l,0
        ld      c,l                ; (was ld c,0: 1 byte saved)
        ld      d,1
        ...                        ; pass A, the HSR AND, pass B (unchanged)
.f4:    ld      a,h
        out     (HSR),a
```

**Why the passes do nothing in this case.** Take B = 0 (not a board bank), with every OWNn in {0, FEh, FFh}.

- `NEWOWN` turns FEh/FFh into 0.
- For a chunk asked for, it returns B = 0.
- For a chunk not asked for, it returns 0 too: `cp b` gives Z, then `xor a`.

So NEWOWN gives 0 for every chunk, and pass A then:

- Builds L = 0.
- Leaves H alone. Its `.pa0` branch reaches `cp b` only when the current OWNn is non-zero, i.e. FEh/FFh.
  Then it is not equal to B = 0, so H is unchanged.
- Writes `HSR & H`.

Pass B writes OWNn only where NEWOWN's 0 differs from the current value. That only happens for FEh/FFh,
which it rewrites to 0.

So the only differences with the fast path are:

1. FEh/FFh owners are not rewritten to 0. The hardware, `OWNMAP` and `GET_NUMBER` all treat 0, FEh and
   FFh as "none".
2. The HSR goes from its old value to H in one write, not old → old & H → H. No OWNn changes in between,
   so the order the HSR rule needs (clear bits before their owners go, set bits after their owners come)
   is not involved.

### B. `RESTORE_STATUS`'s fast path, chunk by chunk (+5 bytes net, the code reshaped)

**Before:**

```
RESTORE_STATUS (654Ah): push af/bc/de; DI_SAVE; D = frame FFh; IX+1; E = frame HSR;
                        out (HSR), HSR & E; jp RESTORE_BOARD
RESTORE_BOARD (63CEh):  FFh bit 7 from D (in/xor/and 7F/xor/out); C = FCh;
                        no board -> jp NOBOARD;
                        16 times: inc ix; select b; out (c),(ix)     ; OWN0-7, SUB0-7
RESTORE_TAIL (63F0h):   inc ix; select = (ix); out (HSR),E; EI_RESTORE; pop de/bc/af; ret
NOBOARD (6566h):        ld bc,16; add ix,bc; jp RESTORE_TAIL
```

**After.** RESTORE_STATUS's slot (654Ah–6571h) now ends:

```
        in      a,(HSR)
        and     e
        out     (HSR),a            ; bits that go, before their owners do
        ld      b,d
        call    SETDEC             ; FFh bit 7 from the frame, the rest as now
        ld      bc,8
        add     ix,bc              ; IX at the saved OWN7
        ld      a,(NBANKS)
        jp      RESTORE_BOARD      ; ends exactly at 6572h
```

Then, at 63C8h:

```
RESTORE_BOARD:
        and     a
        jr      z,NOBOARD          ; no board: nothing to write
.lp:    inc     ix                 ; IX at the saved SUBn
        ld      a,b
        out     (PORT_SEL),a
        in      a,(PORT_DAT)       ; OWNn now
        or      (ix-8)             ; and as saved
        jr      z,.nx              ; 0 both: no owner before or after
        ld      a,(ix-8)
        out     (PORT_DAT),a       ; OWNn (sets SUBn = n)
        ld      a,b
        or      8
        out     (PORT_SEL),a
        ld      a,(ix+0)
        out     (PORT_DAT),a       ; SUBn
.nx:    inc     b
        bit     3,b
        jr      z,.lp
RESTORE_TAIL:                      ; 63EBh, unchanged
        inc     ix
        ld      a,(ix+0)
        out     (PORT_SEL),a       ; the select as it was
        ld      a,e
        out     (HSR),a            ; bits that come, after their owners
        EI_RESTORE
        pop     de
        pop     bc
        pop     af
        ret
NOBOARD:                           ; 63FEh
        add     ix,bc              ; BC = 8 still
        jr      RESTORE_TAIL
```

`SETDEC` (6540h) is a new label on the last six instructions of `TIMEX_HSR`, which already did exactly
what RESTORE_BOARD did inline with D:

```
SETDEC: in a,(DEC) / xor b / and $7F / xor b / out (DEC),a / ret
```

**The frame.** The frame is IX+0 .. IX+18: FFh, HSR, OWN0–7 (IX+2..9), SUB0–7 (IX+10..17), select
(IX+18). RESTORE_STATUS enters with IX = frame, then does `inc ix`, so IX = frame+1. After
`add ix,8`, IX = frame+9, the saved OWN7. The loop's `inc ix` makes IX = frame+10+n, the saved SUBn, and
`(ix-8)` = frame+2+n, the saved OWNn. After the loop, IX = frame+17. RESTORE_TAIL's `inc ix` gives
frame+18, the select, which is where the IX output contract says it must end. On the no-board path,
frame+9+8 = frame+17, the same. In the loop, B is the chunk number (0 after `ld bc,8`), and the loop runs
while bit 3 is clear, i.e. 0–7.

**The skip rule.** The skip is `OWNn now | OWNn saved == 0`. That means both are exactly 0.

- An FEh/FFh, either now or in the frame, is not skipped. It is written back as before, including an FEh
  in the frame.
- When the skip applies, the chunk had no owner when saved and has none now. The only state not restored
  is SUBn. SUBn only selects the 8K page shown in an owned chunk (spec table: "Bits 0–2: the 8K of the
  owning bank that appears in chunk n"), and any write to OWNn resets it to n. So in an unowned chunk it
  can only be seen by reading the register back.

**Per-chunk vs all-OWN-then-all-SUB order.** The old loop wrote OWN0..7, then SUB0..7. The new one writes
OWNn, SUBn for each chunk n that needs it. The end state is the same. A chunk that becomes owned gets its
HSR bit only in RESTORE_TAIL, after all the owner writes, so a half-written page is never live for
writes. A chunk that loses its owner had its bit cleared by the `HSR & E` at the start, before any owner
write. Both are as before.

**Register contracts.**

- RESTORE_STATUS: "AF, BC, DE kept; IX = the last". BC is clobbered (B by `ld b,d`, BC by `ld bc,8`), but
  it was pushed and is popped in RESTORE_TAIL.
- HL is not touched (before or after).
- The `call SETDEC` uses 2 stack bytes inside the DI section. CALL_BANK's bank stack and the frame are
  elsewhere: the frame is at IX, and SP is the caller's.

### C. `ISBOARD` (−6 bytes)

**Before:**

```
ISBOARD: ld a,(NBANKS) / and a / jr z,.no / push hl / ld a,b / ld hl,MBBASE / sub (hl)
         ld hl,NBANKS / cp (hl) / pop hl / ret c / .no: ld b,0 / ret
```

**After:** the first three instructions are gone. With a count of 0, `cp (hl)` never sets carry, since no
unsigned value is below 0, so the result is the same: B = 0.

Banks below BASE: `B - BASE` wraps to `256 - (BASE - B)`. That is ≥ 256 − BASE, which is ≥ count,
because MB_DETECT cuts SIZE so that BASE + count − 1 ≤ 253. For example, BASE 193 with 61 banks:
bank 254 (EXROM) gives 61, which is not < 61.

ISBOARD has three callers: GET_STATUS (which has no NBANKS test of its own), BANK_ENABLE (after its
NBANKS test) and nothing else. The freed bytes paid for B.

### D. Byte budget after the change

| Region | Limit | Ends at now | Free |
|---|---|---|---|
| ISBOARD … RESTORE_BOARD, RESTORE_TAIL, NOBOARD | 6404h (MBBASE) | 6402h | 2 |
| GET_STATUS, TO_HOME | 644Dh | 644Ah | 3 |
| GET_NUMBER | 648Bh | 648Bh | 0 |
| BANK_ENABLE | 651Eh | 651Eh | 0 |
| SAVE_STATUS, TIMEX_HSR (SETDEC) | 654Ah | 6549h | 1 |
| RESTORE_STATUS | 6572h | 6572h | 0 |

## 5. Hand T-state counts

These are the board's per-crossing costs.

- **Old restore loop:** 16 × (inc ix 10, ld a,b 4, out 11, ld a,(ix) 19, out (c) 12, inc b 4, bit 8,
  jr 12) ≈ 1,280.
- **New restore loop with nothing owned:** 8 × (inc ix 10, ld a,b 4, out 11, in 11, or (ix-8) 19,
  jr z 12, inc b 4, bit 8, jr 12) ≈ 730. Add `ld b,d` 4, `call`/`ret` 27, `ld bc,8` 10, `add ix` 15,
  `jp` 10, and `and`/`jr` 11, against the old inline FFh code.
- **`OWNMAP` with A = 0:** about 112 per chunk, ≈ 900. This is now the largest board-only cost on a
  crossing.

## 6. Tests

These ran on this working tree with the new ROM (crc EE83AACC):

| Test | Result |
|---|---|
| `python3 src/test/rom_bankapi_hosttest.py` (Z80 interpreter, 32- and 64-column) | 114/114 (was 94; 20 new: 10 cases × 2 modes) |
| `python3 src/test/rom_megabank_hosttest.py` | 43/43 |
| `python3 src/test/rom_rchan_hosttest.py` | 56/56 |
| `python3 src/test/megabank_hosttest.py` | ALL PASS |
| `python3 tools/build-rom.py --megabank --verify` | OK |
| `python3 src/test/reference_hosttest.py` | ALL PASS |
| `tools/emu/megabank_smoke.py`, `tools/emu/mbchan_emu.py` (ZEsarUX, `MEGABANK=1`) | 54/54 and 38/38 |

**The new host-test cases** are in `rom_bankapi_hosttest.py`, after "SAVE_STATUS / RESTORE_STATUS":

1. With nothing owned, `BANK_ENABLE EXROM 03h` writes nothing to FCh.
2. A `SAVE_STATUS` … `RESTORE_STATUS` round trip with nothing owned writes nothing to FCh, and IX = the
   19th byte.
3. Nothing owned in the frame, and chunk 5 mapped (bank 6, SUB5 = 3) in between: the restore gives
   OWN5 = 0, SUB5 = 5, HSR 0, and the HSR rule holds.
4. Chunk 5 owned in the frame (bank 6, page 3) and HOME in between: the restore gives OWN5 = 6,
   SUB5 = 3, HSR 20h.
5. OWN2 = FEh: `BANK_ENABLE HOME` leaves it as FEh (the documented difference).
6. FEh in the frame and 0 now: the restore writes FEh back.
7. ISBOARD with BASE 193 and 61 banks: bank 253 is the board's; bank 192 is not; EXROM (FEh = BASE + 61)
   is not.

The existing SAVE/RESTORE case still passes: it saves with bank 4 in chunks 4–5 and SUB5 = 2, maps 9,
HOME and 2 in between, then checks that OWN, SUB, HSR and the select all come back.

**Against the old ROM.** Run with `ROM` pointed at `TSPICO-25-before.ROM`, 6 of the 114 fail: cases 2, 5
and 6 in both modes. Case 2 fails because the old code writes the 16 registers. Case 5 fails because the
old code normalises FEh to 0. Case 6 fails as a consequence of 5: the frame captured 0. Case 1 passes on
the old ROM too, because the old passes only *write* on a change; they just read a lot. Its point is to
pin the behaviour. The timing is what shows the gain.

## 7. Behaviour differences, all deliberate

1. `BANK_ENABLE` for HOME/EXROM/DOCK (or a bank the board doesn't have), with no chunk owned, leaves an
   OWNn of FEh/FFh as it is. Before, it was rewritten as 0.
2. `RESTORE_STATUS` leaves SUBn alone for a chunk that is unowned (OWNn = 0) both in the frame and now.
   Before, SUBn got the frame's value. That differs only if something wrote SUBn while OWNn was 0, and
   it can only be seen by reading SUBn back.
3. With no board, nothing changes but timing: `call SETDEC` + `ld bc,8`/`add ix` instead of the inline
   code and `ld bc,16`. That is about 30 T more per crossing, with interrupts off. The old NOBOARD
   comment (frame interrupts lost in the folder menu's key loop when the no-board restore was ~1,300 T
   longer) is the reason to keep this small.

## Questions for the reviewer

1. Is any OWNn/HSR order in the new restore loop able to break the HSR rule? The rule: an owned chunk
   must have its HSR bit set; clear the bit before the owner goes, set it after the owner comes. Consider
   the cases "owned before, different owner now" and "owned now, not before".
2. Is there anything, in the ROM (`fddcmd.asm`, `rchan.asm`), the Pico firmware (`src/TS/board_v3.py`,
   `ramdisk.py`) or a user program following the spec, that reads SUBn of an unowned chunk, or that
   depends on FEh/FFh being normalised to 0 by a crossing?
3. Are the ISBOARD wraparound argument and its use from GET_STATUS without an NBANKS test right for every
   BASE/count that `MB_DETECT` can produce, including BASE 0 (no board)?
4. Is the IX arithmetic right on both paths? The contract: IX ends on the frame's 19th byte.
5. 64-column copy: are all new absolute references relocated (`call SETDEC`, `jp RESTORE_BOARD`, the two
   `ld hl,` in ISBOARD, `ld a,(NBANKS)`)? `build-rom.py` diffs the two assemblies; the 64-column host
   suite clears 6000h–683Fh so a missed one fails.
6. Interrupts: every board/HSR write is still between DI_SAVE and EI_RESTORE. The host test checks this
   too.
7. Is the cost worth it, and is there a better next step? The biggest board-only cost left is `OWNMAP`'s
   generic loop (~900 T) in the BANK_ENABLE fast path. A dedicated "is any chunk owned?" loop (out, in,
   cp FEh, and a, early exit) would be ~55 T a chunk, but needs bytes the regions don't have. A RAM flag
   for "nothing mapped" can't be trusted, because the spec lets programs write OWNn directly.

## Not done

- No test on a real 2068 with the board. Suggested: `mbbank.tap`, `hwcheck`, and timing a `tpi:` command
  with and without the board.
- Nothing committed. The repo's rules for a ROM change are all done in the working tree:
  - `src/rom/TSPICO-25.ROM` copied from `build/`.
  - The slot-1 crc in `flash/manifest.json`, `docs/ROM_CHANGES.md`, `docs/reference/rom/overview.md` and
    `docs/reference/firmware/boot.md`.
  - `docs/reference/rom/exrom-fdd.md` (the fast-path paragraph and the helper table).
  - Re-stamped `docs/reference/README.md`, and a regenerated `docs/reference/appendix/index.md`.
