# TS-Pico ROM changes since v1.7

An assembly-level account of what changed on top of Gustavo Pane's v1.7 ROM:

- ROM 2.0: SYNC, BREAK and recovery.
- ROM 2.1: the disk commands, `f:` files and file channels.
- ROM 2.2: two fixes to the 2.1 module.
- ROM 2.3: keys as typed, the Pico ends the 86h loop, a new string reader.
- ROM 2.4: COPY and MOVE as two verbs, `LIST "x"`, `RESTORE #`, the `v:` and `x:`
  channels and `CAT #`.
- ROM 2.5: the TS-2068 Megabank: the boot reset, the mover, `r:` files and
  channels, the Timex bank API on the board, and a fast channel entry.
- The ZX Spectrum ROM v3.

Addresses are Z80 addresses. In the 32 K image, HOME sits at file offset 0000h
and EXROM at 4000h, so a file offset equals the Z80 address within each half.
Each patch below replaces exactly the bytes shown. The build checks the base
bytes before it writes anything. Everything is assembled with sjasmplus. The
sources are listed [at the end](#sources).

## Lineage

| ROM | File | What it is |
|---|---|---|
| **v1.7** | `src/rom/TSPICO.ROM`, crc 09D4CA63 | Gustavo's ROM, the base for everything here. The only public release before this was v1.1. |
| **2.0** | `src/rom/TSPICO-SYNC.ROM`, from `tspico-sync.asm` | v1.7 plus SYNC, BREAK abort, the Pico-reset report and a BIOS wait that never raises a report. Its new code is at EXROM 2300h. It was never released on its own. |
| **2.1** | `src/rom/TSPICO-21.ROM` until 2.2, crc E813BF90 | 2.0 plus 15 HOME/EXROM patches and a 1901-byte module at EXROM 3000h–376Ch. It shipped with firmware 2.1.0–2.1.2. |
| **2.2** | `src/rom/TSPICO-22.ROM`, crc 8363E100 | 2.1 plus a 16th patch (EXROM 20BEh) and two module fixes: `tpi:tape` keeps the printer switch ([TAPE_MODE](#tape_mode-tpitape-keeps-the-printer-switch), #176) and a pre-load of 0 is Report J ([PRELOAD](#preload-a-pre-load-of-0-is-report-j), #179). The module is 1919 bytes, 3000h–377Eh. It shipped with firmware 2.2 and 2.2.1. |
| **2.3** | `src/rom/TSPICO-23.ROM` until 2.4, crc D7352D58 (as released in 2.3.1) | 2.2 plus four patches and `PS_READ`: keys go to the Pico as typed (0572h) and function 86h/88h goes on round its loop after `N`, the Pico ending it with 03h (21F0h, #227); command pre-headers carry the ROM's version, 23h, in byte 2 (1BB5h and the module); the string reader passes control-code values and bytes ≥ 80h through (045Fh → `PS_READ` at 377Fh, #228). FDD_VERSION 8. It shipped with firmware 2.3 and 2.3.1. |
| **2.4** | `src/rom/TSPICO-24.ROM`, crc 96D7CEAA | 2.3 plus three patches and module code: COPY goes through the disk hook (19D7h, 25D6h) and MOVE renames ([below](#rom-24-copy-and-move)); `LIST "x"` shows a file and `RESTORE #n` rewinds one (19AFh, 19D0h, [below](#rom-24-list-and-restore)); `OPEN #n,"v:"` opens the v3 card's speech ([below](#rom-24-the-speech-channel), #375) and `OPEN #n,"x:"` a command channel ([below](#rom-24-the-command-channel), #404); `CAT #n` writes a listing into a file ([below](#rom-24-cat-n), #404). Version marker 24h. The module is 2456 bytes, 3000h–3997h, FDD_VERSION 9. Needs the matching firmware. It shipped with firmware 2.4; it is still built and checked in CI as the previous release. |
| **2.5** | `src/rom/TSPICO-25.ROM`, crc 43AB2ACC (`TSPICO-MB.ROM`, the Megabank test ROM, until it was promoted) | 2.4 built with `tools/build-rom.py --megabank`: the module assembled `-DMEGABANK`, with the TS-2068 Megabank's code after it, `rchan.asm` at EXROM 2400h, `bankapi.asm` and `xcross.asm` over the RAM bank code, and 20 more patches ([below](#rom-25-the-ts-2068-megabank)). Rebuilt for #446 (no keyboard echo after `INPUT #`, item 7 [below](#rom-25-the-ts-2068-megabank)), #455 (the Pico's text leaves the scroll count alone, item 8), #444 (`CAT ""` sends `tpi:idir`, six bytes at EXROM 3705h in the module) the direct crossing (item 9), the reader that prints a piece at a time (item 10) and #531 (a `TAB` code in a line `LIST #` sends to an `r:` file, item 11); the image in release v2.5 was crc 44F90522, and in v2.5.5 and v2.5.6 888F8389, with the same version marker. Releases v2.5.7 and v2.5.8 have 677EA944; no release has 43AB2ACC yet. Version marker 25h, FDD_VERSION 9. It runs with or without the board. This is the release ROM and the slot-1 image. |
| **ZX v3** | `src/rom/TSPICO-ZX48-V3.BIN`, from `tspico-zx48-v3.asm` | The ZX v2 Spectrum ROM (crc B3D40C73), with a WAIT_RDY fix and `LOAD "tpi:…"`. |
| **ZX v4** | `src/rom/TSPICO-ZX48-V4.BIN`, from the same source with `-DZXV=4` | v3 plus `SAVE "tpi:dir"`: it sends the op with bit 7 set and reads the reply in pieces (length 1–255, the bytes, … then 0), so a reply can be longer than 255 bytes. Flash slot 0's image (the flash image and the upgrade UF2) from 2026-10-03. |

From 2.0 on, the ROM and the firmware share one version number. ROM 2.0 and
later need firmware that understands the SYNC byte. Older firmware reads it as
the first byte of a command, so every command after it is misaligned.

## ROM 2.0: SYNC, BREAK and recovery

The problem: v1.7 has no way to get back in step when the Z80 and the Pico
disagree about where a transaction is. That happens after BREAK, after a crash
on either side, or after a dropped byte. The usual result is a long wait and
Report J, and every command after it fails the same way. 2.0 adds five things:

1. **SYNC.** Every transaction starts with `OUT (0Fh),03h`, then waits up to
   about 1 s for READY and IDLE. The Pico treats 03h on the status port as
   "abandon whatever you were doing", so each command starts from idle.
2. **BREAK aborts cleanly.** CAPS SHIFT+SPACE sends the same 03h, waits for
   the Pico to clean up, and raises Report D. v1.7 fell through to Report J
   instead.
3. **BREAK during long transfers.** BREAK is checked every 256 bytes in the
   SAVE and LOAD byte loops. It is also checked in the key wait of response
   functions 82h, 84h and 86h.
4. **A new report.** The Pico can drop a transaction on its own. It then
   raises READY with status bit 2 (RECOVERED, active low) clear. The ROM
   reports `T TS-Pico reset, try again` (ERR_NR 1Ch) at once, where it used
   to wait about 20 s for Report J.
5. **The BIOS keeps its contract.** WF_NPH and C_END now return with carry
   set on failure, without raising a report. A holds the reason: 02h for a
   timeout (as before), 0Ch for BREAK, 1Ch for a Pico reset.

The status port gained two bits in firmware 2.0:

- bit 3, IDLE: 1 means no transaction is open;
- bit 2, RECOVERED: 0 means the Pico dropped a transaction.

Bit 6, READY, is unchanged. Old firmware returns FFh, which reads as ready,
idle and not recovered, so the new tests never misfire on it.

### Patch sites

| Bank | Addr | v1.7 | 2.0 | Why |
|---|---|---|---|---|
| HOME | 0065h | `db 17h` | `db 20h` | Version marker (`PEEK 101`). |
| HOME | 0F12h–0F1Fh | `LD A,B / LD DE,0F65h / CALL 073Fh / XOR A / LD DE,1115h / CALL 073Fh` | `LD A,B / LD (5DCDh),HL / LD HL,EX_REPORT_MSG / CALL 03FCh / 4×NOP` | The report printer hands the message and the ", " to EXROM, which knows the new report 1Ch. Other codes print from HOME's table as before. |
| EXROM | 189Ah | `CALL 229Dh` | `CALL SYNC_WRITE` | SAVE: the header's pre-header. |
| EXROM | 1998h | `CALL 229Dh` | `CALL SYNC_WRITE` | LOAD, VERIFY and MERGE: every block. |
| EXROM | 1BAAh | `CALL 229Dh` | `CALL SYNC_WRITE` | TPI: and NET: commands. |
| EXROM | 1651h | `CALL 229Dh` | `CALL SYNC_WRITE` | LPRINT and LLIST characters. |
| EXROM | 16F6h | `CALL 229Dh` | `CALL SYNC_WRITE` | COPY in Pico printer mode. |
| EXROM | 06AAh | `POP BC / JP 1A61h` | `JP BRK_ABORT / NOP` | BREAK seen by the ready-wait aborts the Pico and raises D. v1.7 went to J. |
| EXROM | 18FDh | `INC IX / DEC DE` | `CALL STEP` | SAVE byte loop: checks BREAK every 256 bytes. |
| EXROM | 19EFh | `INC IX / DEC DE` | `CALL STEP` | LOAD byte loop: checks BREAK every 256 bytes. |
| EXROM | 0479h | `CALL 0546h` | `CALL KEYWAIT` | The key wait in response functions 82h, 84h and 86h. |
| EXROM | 1A58h | `CALL 0655h` | `CALL RD_STATUS` | WAIT_PICO_READY's status read. READY with RECOVERED low raises T at once. |
| EXROM | 184Ch | `JP 1A54h` | `JP BIOS_WF_NPH` | BIOS WF_NPH returns carry and a code, and never raises a report. |
| EXROM | 184Fh | `JP 2279h` | `JP BIOS_C_END` | BIOS C_END does the same wait, then runs v1.7's tail at 227Fh. |
| EXROM | 1853h | `db 17h` | `db 20h` | BIOS G_VERS: `LD BC,0020h`. |
| EXROM | 1C6Ch | boot line | `" 2026 TS-Pico ROM v2.0   "` | Same length as v1.7's line. |

### New code at EXROM 2300h

This code goes in the free FFh space after v1.7's last routine, which ends at
22FDh.

```z80
SYNC_WRITE:                     ; start a transaction; preserves every register (AF' is live in LOAD)
        push af
        push bc
        ld   a,03h
        out  (0Fh),a                ; SYNC
        call SYNC_WAIT
        pop  bc
        pop  af
        jp   229Dh                  ; v1.7's OUT (0Eh),A / AND A / RET

SYNC_WAIT:                      ; READY+IDLE, or give up after 65536 polls (~1.05 s)
        ld   bc,0
.poll:  in   a,(0Fh)
        and  48h                    ; bit 6 READY, bit 3 IDLE
        cp   48h
        ret  z
        dec  bc
        ld   a,b
        or   c
        jr   nz,.poll
        ret                         ; carry on: a silent Pico still gets J from the next wait

BRK_ABORT:                      ; tell the Pico, let it clean up, Report D
        ld   a,03h
        out  (0Fh),a
        call SYNC_WAIT
        rst  8
        db   0Ch                    ; RST 8 reloads SP from ERR_SP: safe at any depth, under DI

BRK_TEST:                       ; NC = CAPS SHIFT+SPACE; reads the port, so works under DI
        bit  6,(iy+7Dh)             ; the break-inhibit flag, as v1.7's 22F0h
        scf
        ret  nz
        ld   a,7Fh
        in   a,(0FEh)               ; SPACE
        rra
        ret  c
        ld   a,0FEh
        in   a,(0FEh)               ; CAPS SHIFT
        rra
        ret

STEP:                           ; replaces INC IX / DEC DE; BREAK test when E reaches 0
        inc  ix
        dec  de
        ld   a,e
        or   a
        ret  nz
        call BRK_TEST
        ret  c
        jp   BRK_ABORT

KEYWAIT:                        ; BREAK test in front of POLL_KEYPRESS (0546h), same Z contract
        call BRK_TEST
        jp   nc,BRK_ABORT
        jp   0546h

RD_STATUS:                      ; READ_STATUS (0655h), then: READY with RECOVERED low -> T
        call 0655h
        bit  6,a
        ret  z
        bit  2,a
        ret  nz
        rst  8
        db   1Ch                    ; T TS-Pico reset, try again

EX_REPORT_MSG:                  ; from HOME 0F12h via 03FCh; A = ERR_NR+1
        cp   1Dh
        jr   z,.pico
        ld   de,0F65h               ; HOME's report table, through the EXROM->HOME PO-MSG at 03EDh
        call 03EDh
        jr   .sep
.pico:  ld   hl,MSG_PICO_RESET      ; "TS-Pico reset, try again", bit 7 on the last char
.chr:   ld   a,(hl)
        and  7Fh
        push hl
        call EX_HOME_PRINT          ; HOME RST 10 via the 03DDh thunk
        pop  hl
        bit  7,(hl)
        inc  hl
        jr   z,.chr
.sep:   xor  a
        ld   de,1115h               ; ", "
        jp   03EDh

BIOS_WF_NPH:                    ; same ~19.9 s budget and debounced BREAK as v1.7; never raises
        push af
        push bc
        ld   b,0E2h
.poll:  call 069Fh                  ; CHECK_BREAK
        jr   nc,.brk
        in   a,(0Fh)
        bit  6,a
        jr   nz,.ready
        djnz .poll
        ld   c,02h                  ; timeout (as v1.7)
        jr   .fail
.ready: bit  2,a
        ld   c,1Ch                  ; RECOVERED
        jr   z,.fail
        pop  bc
        pop  af
        scf
        ccf                         ; NC, A and BC preserved
        ret
.brk:   ld   a,03h
        out  (0Fh),a
        call SYNC_WAIT
        ld   c,0Ch                  ; BREAK
.fail:  ld   a,c
        pop  bc
        inc  sp
        inc  sp                     ; drop the saved AF
        scf
        ret

BIOS_C_END:
        call BIOS_WF_NPH
        ret  c
        jp   227Fh                  ; v1.7's C_END read-status tail, unchanged
```

## ROM 2.1: HOME and EXROM patches

ROM 2.1 does three things:

- It gives CAT, MOVE, ERASE and FORMAT real meanings.
- It adds `SAVE/LOAD "f:path"` for plain files on the SD card.
- It adds file channels through `OPEN #`, `PRINT #`, `INPUT #` and `CLOSE #`.

Almost all of the work happens in a module at EXROM 3000h. The ROM patches
are only entry points into it, and most of them reuse dead HOME code:

- the 14-byte disk-command stub at 25D6h;
- the unreferenced SYSCON remnant at 1488h–14C6h, which no CALL, JP, LD or JR
  reaches.

Two problems turned up along the way, and they shaped every entry point.

- **Interrupts during a bank switch.** The 2068's switch writes port FFh, then
  F4h, with interrupts on. Between the two writes, chunk 0 can be the empty
  DOCK bank. An interrupt there runs RST 38h over FFh bytes until the machine
  is wiped. Stock code switches banks only a few times per command, but a
  channel switches for every character. In ZEsarUX that hit the window within
  a few hundred characters. So every HOME entry into the module is
  `DI / LD HL,vector / CALL 03FCh / EI`, which runs the whole round trip with
  interrupts off.
- **The bank stack leaks on errors.** The 03FCh thunk pushes a frame on the
  RAM bank stack at (65CEh) and pops it on return. A report raised inside a
  thunked call unwinds the Z80 stack but not the bank stack. Each such error
  left the bank stack 4–8 bytes lower, and after about 16 errors it overwrote
  the bank-switch code below it. The fix is an error trap in HOME at 14B2h,
  installed by the module's [GUARDED](#guarded-and-the-home-trap) wrapper.

| Bank | Addr | Before (2.0) | After (2.1) | Why |
|---|---|---|---|---|
| HOME | 1946h | `d0 c0 c4 c8` | `d2 c2 c6 ca` | These are the syntax-table offsets for CAT, FORMAT, MOVE and ERASE. They now skip the `0A 2C` (string, comma) prefix to the class-05h and routine pair, so a bare keyword is accepted. |
| HOME | 25D6h–25E3h | `CALL 2889h / JR NZ / CALL 2569h / CALL 1B44h / JP 2567h` | `DI / LD HL,3000h / CALL 03FCh / EI / RET / 5×00` | All four keywords fall into this disk-command stub. It now enters the module with B = the token, on both the syntax pass and the run-time pass. |
| EXROM | 01D2h | `JP 1A73h` | `JP 3003h` | This is SAVE-ETC's only jump to SESSION_SETUP. F_HOOK takes `"f:"` names; any other name goes on to 1A73h. |
| EXROM | 2213h | `CP 86h / RET NZ / CALL 02B9h` | `CP 87h / JP Z,3006h / RET` | The old second `CP 86h` follows 21FDh's JR NZ, so it could never match. It is now response function 88h: 86h's Y/N loop on the lower screen. |
| HOME | 1488h | dead SYSCON open path | `DI / LD HL,300Fh / CALL 03FCh / EI / RET C / JP 1465h` | The OPEN # trampoline. The module takes `f:` and `d:` specs and returns C. Anything else goes to the stock 1465h. |
| HOME | 1494h | 〃 | `DI / LD HL,3012h / CALL 03FCh / EI / RET C / JP 13BEh` | The CLOSE # trampoline, with the same pattern. |
| HOME | 14A0h | 〃 | `DI / LD HL,3009h / CALL 03FCh / EI / RET` | The output routine of every 'F' channel record. |
| HOME | 14A9h | 〃 | `DI / LD HL,300Ch / CALL 03FCh / EI / RET` | The input routine of every 'F' record. Records hold these fixed addresses, so nothing in a record moves. |
| HOME | 14B2h | 〃 | `POP HL / LD (65CEh),HL / POP HL / LD (5C3Dh),HL / LD SP,HL / EI / RET` | H_TRAP puts the bank stack back, re-enables interrupts and goes on to the previous ERR_SP handler. |
| HOME | 14BDh | `CALL 65D0h / POP DE / …` | `DI / LD HL,3018h / CALL 03FCh / EI / RET` | The OPEN # syntax trampoline, in the last 9 dead bytes. |
| HOME | 145Eh | `CALL 1465h` | `CALL 1488h` | OPEN # goes through the trampoline. 1465h has no other caller. |
| HOME | 1438h | `CALL 2569h` | `CALL 14BDh` | OPEN # syntax now parses `,mode[,reclen]`. Stock skipped everything after the comma, so a number's hidden five-byte form was never stored, and Report C followed at run time. |
| HOME | 13A5h | `CALL 13BEh` | `CALL 1494h` | CLOSE # goes through the trampoline. On an unknown channel letter, stock runs off the end of CL_TAB and crashes. |
| HOME | 03F3h | `LD (5DCDh),HL / LD HL,2000h / JP 03FCh` | `DI / LD (5DCDh),HL / LD HL,3015h / JR 041Ch` | This is the BEEPER thunk. BEEPER ends in EI, so the switch back to HOME ran with interrupts on. The editor clicks once per character, so INPUT # from a file crashed within a few hundred characters. |
| HOME | 041Ch | `00 00 10 d3 fe` (dead) | `CALL 03FCh / EI / RET` | The BEEPER thunk's tail. These bytes are left over from the relocated BEEPER, and nothing references them. |
| EXROM | 184Fh | `JP 23CDh` | `JP 301Bh` | BIOS C_END becomes [C_END2](#c_end2-a-timeout-is-j-not-f). 2.0's C_END returned A = 02h for a timeout and for status 3 alike, so callers reported a silent Pico as F. |
| EXROM | 20BEh | `CALL 1861h / JR 2108h` | `JP 301Eh / 00 00` | `tpi:tape` goes to [TAPE_MODE](#tape_mode-tpitape-keeps-the-printer-switch), which clears TPMODE bit 1 only. 2.0 and 2.1 set TPMODE to 0, turning the printer switch off too (#176; new in 2.2). |
| HOME | 0065h | `20h` | `21h` | Version marker. |
| EXROM | 1852h | `LD BC,0020h` | `LD BC,0021h` | BIOS G_VERS. |
| EXROM | 1C7Eh | `"v2.0"` | `"v2.1"` | Boot banner. |

The build also checks anchor bytes elsewhere in the base ROM, including 23CDh,
227Fh and the BIOS table. A base that moves any of them fails the build
instead of jumping into the wrong code.

## ROM 2.1: the module at EXROM 3000h

This section describes the module as ROM 2.2 ships it; 2.2 added TAPE_MODE and PRELOAD.

The module is `src/rom/fdd/fddcmd.asm`. It is 1919 bytes, from 3000h to 377Eh,
with FDD_VERSION 8 and the signature `"FDDCMD"` at 30A8h. It starts with a jump
table, so the ROM patches point at fixed vectors rather than at routines that
move when the module is rebuilt.

### Vector table

| Vector | Target | Reached from |
|---|---|---|
| 3000h | `G_MAIN → FDD_MAIN` | HOME 25D6h, the disk-keyword hook |
| 3003h | `F_HOOK` | EXROM 01D2h, the SAVE/LOAD name check |
| 3006h | `LOWER_LOOP` | EXROM 2213h, response function 88h |
| 3009h | `G_OUT → CH_OUT` | HOME 14A0h, an F record's output |
| 300Ch | `G_IN → CH_IN` | HOME 14A9h, an F record's input |
| 300Fh | `G_OPEN → CH_OPEN_HOOK` | HOME 1488h, OPEN # |
| 3012h | `G_CLOSE → CH_CLOSE_HOOK` | HOME 1494h, CLOSE # |
| 3015h | `G_BEEP` | HOME 03F3h → 041Ch, BEEPER |
| 3018h | `G_OSYN → OPEN_SYNTAX` | HOME 14BDh, OPEN # syntax |
| 301Bh | `C_END2` | EXROM 184Fh, BIOS C_END |
| 301Eh | `TAPE_MODE` | EXROM 20BEh, `SAVE "tpi:tape"` |

### GUARDED and the HOME trap

Every entry that comes through the 03FCh thunk runs inside this frame. In both
ROMs, RST 8 ends with `LD SP,(ERR_SP)` and a RET with HOME paged, so the trap
has to live in HOME, at 14B2h.

```z80
G_MAIN: ld   hl,FDD_MAIN
        jr   GUARDED                ; G_OUT, G_IN, G_OPEN, G_OSYN and G_CLOSE are the same
GUARDED:
        push hl
        ld   hl,(5C3Dh)
        ex   (sp),hl                ; [old ERR_SP]
        push hl
        ld   hl,(65CEh)
        inc  hl
        inc  hl
        inc  hl
        inc  hl
        ex   (sp),hl                ; [the bank stack as it was before the thunk]
        push hl
        ld   hl,14B2h
        ex   (sp),hl                ; [H_TRAP]
        ld   (5C3Dh),sp
        call JP_HL
        di                          ; the switch back to HOME must not be interrupted
        inc  sp
        inc  sp
        inc  sp
        inc  sp                     ; drop the trap and the bank-stack value
        ex   (sp),hl
        ld   (5C3Dh),hl             ; restore ERR_SP
        pop  hl
        ret

; HOME 14B2h, H_TRAP -- an error inside the module lands here
        pop  hl
        ld   (65CEh),hl             ; the bank stack back as it was
        pop  hl
        ld   (5C3Dh),hl
        ld   sp,hl                  ; on to the previous handler, as RST 8 would have
        ei
        ret
```

### Disk commands

FDD_MAIN starts by setting IY to 5C3Ah. It then runs EI, because the hook
entered under DI, and CAT's "Scroll?" and the Y/N prompts wait with HALT.
Finally it dispatches on the token in B.

The two passes work like this:

- **Syntax pass** (FLAGS bit 7 clear): each command checks its string
  arguments through HOME's class-0Ah routine and returns.
- **Run-time pass**: the command builds a TPI command in the calculator-stack
  workspace. It sends it through the stock `SAVE "tpi:…"` machinery, entering
  at SESSION_NAMED (1AACh), which is just past the 6–31 character name gate.
  That lets an argument be up to 64 characters. The Pico's response and its
  scrolling display are the stock ones.

| BASIC | Sent as | Token |
|---|---|---|
| `CAT` | `tpi:dir` | CFh |
| `CAT ""` | `tpi:tapdir` (the mounted TAP); from ROM 2.5's rebuild for #444, `tpi:idir` (the file menu), and the tape is `CAT ">"`, sent as `tpi:dir >` | CFh |
| `CAT x$` | `tpi:dir x` | CFh |
| `MOVE TO x$` | `tpi:cd x` (`""` sends `tpi:cd -`, the previous directory) | D1h |
| `MOVE a$ TO b$` | `tpi:copy a\|b` (a FAT name can't contain `\|`) | D1h |
| `ERASE x$` | `tpi:erase x` | D2h |
| `FORMAT x$` | `tpi:format x` | D0h |

#### ROM 2.4: COPY and MOVE

ROM 2.4 changes the MOVE rows and adds COPY (#341):

| BASIC | Sent as | Token |
|---|---|---|
| `MOVE TO x$` | `tpi:cd x` (`"-"` is the previous directory, as `tpi:cd -`) | D1h |
| `MOVE TO ""` | `tpi:cd` (the folder menu) | D1h |
| `MOVE a$ TO b$` | `tpi:ren a\|b` | D1h |
| `COPY a$ TO b$` | `tpi:copy a\|b` | FFh |
| `COPY` | the stock COPY (the screen to the printer) | FFh |

COPY's parameter list at HOME 19D7h becomes class 05h with the routine
25E0h (`LD B,FFh / JR 25D6h`), so COPY reaches the disk hook on both passes.
The stock COPY ends with a jump back into HOME and never returns, so the
module can't call it: for a bare COPY at run time the module returns carry
set with HL = 0A02h and the hook ends `RET NC / JP (HL)`. The new code
(FDD_ENTRY, FDD_COPY, CMD_CD_MENU) is at 37B5h–37EDh, after `PS_READ`.

#### ROM 2.4: LIST and RESTORE

| BASIC | Sent as | Token |
|---|---|---|
| `LIST x$` | `tpi:list x` (text as itself, anything else as a hex dump) | F0h |
| `LIST`, `LIST n`, `LIST #n` | the stock LIST | F0h |
| `RESTORE #n` | `tpi:chwr 170100` on stream n: TAB 1, the start of the file | E5h |
| `RESTORE`, `RESTORE n` | the stock RESTORE | E5h |

LIST's parameter list at HOME 19AFh (class 05h, 1545h) and RESTORE's at
19D0h (class 03h, 1E9Dh) both become class 05h with routine 25D6h itself,
so B holds no token: FDD_ENTRY tells them apart by T-ADDR, which class 05h
leaves at 19B0h or 19D1h. A string after LIST (told by its first
characters, STR_NEXT; the module can't scan the expression without
evaluating it twice or doubling its hidden numbers) is `tpi:list`; anything
else goes back to 1545h with carry set, on both passes. RESTORE does
class 03h's part itself (the number, or USE-ZERO at 1C51h) and goes back to
1E9Dh at run time; `RESTORE #n` flushes the stream, drops what it had read
ahead and sends TAB 1, which the firmware's channel code already took as a
seek, so the firmware needs nothing new for it. Report O when stream n
isn't an OPEN # file. The new code (FDD_LIST, FDD_RESTORE, STR_NEXT,
HC_USE_ZERO, CMD_LIST) takes the module to 38EBh. `tpi:label` (the card's
name, also `FORMAT ":name"`) is firmware only.

#### ROM 2.4: the speech channel

`OPEN #n,"v:"` (#375) opens the v3 card's speech: every line `PRINT #n`
prints is said. CH_OPEN_HOOK (335Ch) takes a `v:` spec as it takes `d:`:
the whole spec goes to the Pico (`tpi:chopen r v:`), which answers F on a
board with no speech and Q for anything after the `v:` or a record length.
The record is an ordinary 'F' record, so CLOSE #, the quiet key click and
the rest are unchanged; R_FLAGS bit 1 marks it, and CH_OUT then sends the
buffer at each CR as it does for a record file, so a line is said when it
is printed rather than when 64 bytes have gathered or at CLOSE #. The new
code (SPEC_KIND, DV_TEST, PUSH_LETTER, REC_FLAGS) is at the end of the
module, 38ECh–391Ah. The hook's call sites got shorter, so PS_READ keeps
its address behind 14 free bytes (3771h–377Eh) and the channel routines
from OPEN_SYNTAX to CH_SEND sit 14–15 bytes lower than before. The letter
is `v` (voice) because the stock code takes `s` as the screen, reading only
a spec's first character.

#### ROM 2.4: the command channel

`OPEN #n,"x:"` (#404) opens a stream a program talks to the Pico through:
each line printed to it is a command (`path`, `dir`, `mount`, `info`), and
`INPUT #n` reads the answer, one value a line. DV_TEST takes `x` as it
takes `d` and `v`, so the whole spec goes to the Pico (`tpi:chopen r x:`),
which answers Q for anything after the `x:` or a record length. REC_FLAGS
sets R_FLAGS bit 1 for it, as for speech, so CH_OUT sends each line at its
CR, and bit 2, which makes CH_OUT forget what CH_IN read ahead whenever the
stream is written: a new command's answer replaces the last, and a program
that read only part of a `dir` must not get the rest of it after its next
command. CH_OUT's TAB test and the new bit-2 test both call IN_DROP, in the
same 12 bytes as before, so nothing up to PS_READ moves. DV_TEST, REC_FLAGS
and IN_DROP grew the end of the module to 3930h; PUSH_LETTER and REC_FLAGS
are 3 bytes higher.

#### ROM 2.4: CAT #n

`CAT #n`, `CAT #n;"x"` and `CAT #n,"x"` (#404) write what `CAT` and
`CAT "x"` would show into the file open on stream n, as plain text: one
line a row, no colors and no `Scroll?`. `CAT #n;""` is the mounted TAP.
FDD_CAT's first call is now CAT_HASH in AT_END's place, the same 3 bytes,
so nothing up to PS_READ moves. For anything but `#` it is AT_END. For `#`
it does the whole statement on both passes: the stream, then the end of
the statement or `;`/`,` and a string. At run time STRM_REC checks the
stream (Report O unless it's an OPEN # file, as for RESTORE #n, which now
shares it) and flushes it, IN_DROP drops what was read ahead, and the
channel command `tpi:chcat [x]` goes out with PMR1 = the stream and PMR2 =
1 when a string came. The Pico writes the listing into the file itself and
answers with a bare status: Q for a stream open to read, `d:`, `v:` or
`x:`, F for a name that isn't there. The ROM can't print the listing into
the stream: printing into a Pico-backed stream in the middle of the reply
would send a channel command, whose SYNC ends the reply. STRM_REC and
CAT_HASH take the module to 3997h; the code after FDD_RESTORE is 1 byte
higher.

### SAVE / LOAD "f:path"

F_HOOK (3208h) peeks at the name on the calculator stack. If the name doesn't
start with `f:` (in any case), it goes on to SESSION_SETUP (1A73h) exactly as
before. For an `f:` name, F_HOOK first makes a session id the way
SESSION_SETUP does: FRAMES+1, and never 0. It then sends `tpi:fopen <path>`
by hand through the BIOS (SEND_FOPEN, 3280h):

```
pre-header  'B', 00h (T-ADDR: a command), BANK, PMR1 lo = T-ADDR (0 SAVE, 1 LOAD, 2 VERIFY, 3 MERGE),
            PMR1 hi = the token after the name (CODE / SCREEN$ / DATA / LINE, else 0),
            PMR2 = session id, LEN lo, LEN hi = 0, XOR
            -> RX the preloaded status, BIOS_WF_NPH
body        'D', LEN, 00h, "tpi:fopen ", path, XOR
            -> BIOS C_END; an error status raises its report (F, Q, R ...)
```

After that, F_HOOK edits the name in place:

- For SAVE, it cuts the name to the path without `f:`, at most 10 characters.
- For LOAD, VERIFY and MERGE, it sets the length to 0, as for `LOAD ""`,
  because the one-shot tape holds one file.

Finally it clears MODE_SV bits 7–4, sets BC = 0011h and jumps to SAVE-ETC at
01D5h, the same place SESSION_SETUP's non-command exit goes. The Pico then
writes the SAVE to the path, or serves the file as a one-shot tape for the
LOAD.

### Response function 88h

The Pico sends 88h for the "Replace name? (Y/N)" prompt, when an `f:` SAVE
would overwrite an existing file. 88h is 86h's loop on the lower screen, so
the prompt doesn't draw over the picture that `SAVE "f:x" SCREEN$` is about to
save. The firmware sends 88h only after a `tpi:fopen`, and only this module
sends `tpi:fopen`.

```z80
LOWER_LOOP:                     ; 2213h: CP 87h / JP Z,3006h / RET, with A = function-1
        call 02B9h                  ; READ_STATUS (the first half of 01C3h)
        push af
        ld   a,0FDh                 ; stream -3, K: the lower screen (01C3h opens FEh)
        call 0426h                  ; OPEN_STREAM
        pop  af
        jp   21E6h                  ; 86h's loop body, which ends in its own POP AF / RET
```

### C_END2: a timeout is J, not F

```z80
C_END2: call BIOS_WF_NPH             ; 184Ch, as in 2.0
        jp   nc,227Fh               ; ready: v1.7's read-status tail
        cp   02h
        scf
        ret  nz                     ; 0Ch BREAK / 1Ch Pico reset, as before
        ld   a,09h                  ; the timeout: A = 09h -> Report J
        ret                         ; carry still set
```

On failure, A is now always ready for the status-to-report routine at 1BF3h:

- an error status: status−1 (01h R, 02h F … 09h J);
- a timeout: 09h;
- BREAK: 0Ch;
- a Pico reset: 1Ch.

0Ch and 1Ch can't be status−1 values, because the firmware's highest status is
11. WF_NPH itself is unchanged.

### PRELOAD: a pre-load of 0 is Report J

New in ROM 2.2.
`SEND_FOPEN` and `CH_SEND` build their exchanges by hand through the BIOS, and
read the pre-load status with `BIOS_RX_A` -- and ignored it, so with no Pico (a
0) they went on into `BIOS_WF_NPH`'s timeout. They now call `PRELOAD` (3778h,
at the end of the module, so nothing else moved): `CALL BIOS_RX_A / RET NZ /
JP WF_FAIL`, Report J at once for a 0, as the ROM's own exchanges give it
(1A35h). Any other value goes on, as before: the ROM's "not 1 is a refusal"
would catch only a refused header LOAD's error, which the firmware stages for
two seconds for the LOAD's retry and which a channel command in that time
(an `ON ERR` handler doing `PRINT #`) would report as its own (#179).
`rom_preload_hosttest.py` runs it from the committed image.

### TAPE_MODE: tpi:tape keeps the printer switch

New in ROM 2.2.
TPMODE (5DDBh) holds two switches: bit 1 sends LOAD and SAVE to the Pico,
bit 0 sends printing to it. `tpi:sdcard`, `tpi:picopt` and `tpi:ts2040` each
change their own bit, but `tpi:tape` (EXROM 20BEh, unchanged since v1.1) did
`CALL 1861h`, which is `XOR A` into S_MODE: TPMODE = 0. So `tpi:picopt`,
`tpi:tape`, `tpi:sdcard` quietly sent printing back to the 2068 (#176).

```z80
TAPE_MODE:                          ; 3021h, from JP TAPE_VEC at 20BEh
        ld   a,(5DDBh)              ; A held the length test's 8
        res  1,a                    ; cassette; bit 0, the printer, untouched
        jp   2105h                  ; CALL S_MODE / CALL 042Fh / JP 1B72h: "0 OK"
```

The five bytes at 20BEh can't hold the reload, the `RES` and the jump, so they
became `JP 301Eh` and two `00`s that nothing reaches. `rom_tpmode_hosttest.py`
runs the switch words from the committed image in the Z80 interpreter.

### File channels: OPEN #, PRINT #, INPUT #, CLOSE #

`OPEN #n,"f:path"[,"mode"[,reclen]]` builds an 'F' record in CHANS and points
stream n at it. A `"d:[pattern]"` spec opens a directory listing the same way.

Each record takes 200h bytes just before CHANS' closing 80h. The record is
placed so that both bytes of its STRMS offset are below 80h, because channel
select at 1239h tests D OR E. The allocation is a multiple of 256, so
reclaiming one record never changes the low byte of another's offset.

Record layout:

| Offset | Contents |
|---|---|
| +0 | output routine (14A0h) |
| +2 | input routine (14A9h) |
| +4 | `'F'` |
| +5 | stream |
| +6 | pad |
| +7 | bytes waiting to go out |
| +8 | bytes in |
| +9 | next byte in |
| +10 | flags (bit 0: record file) |
| +11 | 64-byte output buffer, then the 255-byte input buffer |

Each channel command is a 'B' command sent through the BIOS, with PMR1 = the
stream (CH_SEND, 3650h). Before its SYNC, CH_SEND waits up to about 1 s for
IDLE. The Pico answers a channel command with READY before it is IDLE again,
and a SYNC sent before then would be lost along with the pre-header behind it.

- `tpi:chopen` is sent on OPEN #.
- `tpi:chwr <hex>` is sent from CH_FLUSH, with the payload as hex so the
  command stays under 256 bytes. CH_FLUSH runs:
  - when 64 output bytes have built up;
  - at each CR in a record file, so a record that is too long gives Report Q
    on the PRINT that made it;
  - before each INPUT # fetch, so `INPUT #4;TAB n` seeks first;
  - on close.
- `tpi:chrd` is sent from CH_FETCH, with PMR2 = 255.
  - The reply is a status (1 = data, 7 = end of file, anything else a
    report), then a count, the bytes and an XOR.
  - The bytes are read with a 16-iteration delay between them (about 75 µs).
    This is the LOAD cadence for the Pico's 4-deep FIFO.
  - An XOR mismatch raises Report R.
  - At end of file, CH_IN returns NC NZ, which WAIT-KEY (11CFh) turns into
    Report 8.
- `tpi:chclose` is sent on CLOSE #, after a final flush. The record is then
  reclaimed, and C goes back to 13A8h, which only resets the STRMS entry.

Every exchange keeps CURCHL, because the command goes out in the middle of a
PRINT # or INPUT # statement.

G_BEEP (3029h) skips the editor's key click (HL = 00C8h) when CURCHL is an 'F'
record. It also puts DI back after BEEPER's EI.

### Routine index

| Addr | Routine | Addr | Routine |
|---|---|---|---|
| 3021h | TAPE_MODE | 332Dh | C_FAIL |
| 3029h | G_BEEP | 3338h | C_END2 |
| 3045h | G_MAIN … G_CLOSE (to 305Eh) | 334Fh | LOWER_LOOP |
| 3061h | GUARDED | 335Ch | CH_OPEN_HOOK |
| 3087h | FDD_MAIN | 348Eh | OPEN_SYNTAX |
| 30AFh | FDD_VERSION (08h) | 34B3h | CH_CLOSE_HOOK |
| 30B0h | FDD_CAT | 3562h | CH_OUT |
| 30D4h | FDD_ONE_ARG (ERASE, FORMAT) | 35A1h | CH_IN |
| 30EAh | FDD_MOVE | 35D4h | CH_FLUSH |
| 31E5h | TPI_SEND (→ SESSION_NAMED 1AACh) | 35ECh | CH_FETCH |
| 3208h | F_HOOK | 3641h | CH_STATUS |
| 3280h | SEND_FOPEN | 3650h | CH_SEND |
| 331Fh | WF_FAIL (J / D / T) | 3778h | PRELOAD (#179) |

## ROM 2.5: the TS-2068 Megabank

ROM 2.5 is ROM 2.4 built with `tools/build-rom.py --megabank`, for the
TS-2068 Megabank RAM board (its spec is in the TS-2068-Megabank repository,
`docs/spec.md`). It runs with or without the board. The wire format is [PROTOCOL.md §6.3](PROTOCOL.md); the code is in
the programmer's reference,
[exrom-fdd.md](reference/rom/exrom-fdd.md#the-megabank-build--dmegabank-rom-25).

What it adds over 2.4:

1. **The boot reset and detection** (#426). EXROM 0A3Eh, where Timex's bank
   search starts, jumps to `MB_BOOT`: OWN0–OWN7 and WPROT = 0, then
   `MB_DETECT` reads the board's ID, BASE and SIZE and sets the bank count
   (0 with no board).
2. **The mover**, response function 89h (#426). 2213h becomes `JP FN_EXT`,
   which runs 88h as before and 89h: operations that copy, compare and
   stream between 2068 memory, the board and the Pico, ended by op 0 and
   the command's answer.
3. **`r:` files** (#426, #427). `SAVE`/`LOAD`/`VERIFY`/`MERGE "r:name"` set
   TPMODE bit 5; SA-BYTES (0068h) and LD-BYTES (00FCh) go to `R_SA` and
   `R_LD`, which send each block as `tpi:rblk` and let the firmware move it
   with the mover. CAT, ERASE, FORMAT, MOVE and COPY take `r:` names in the
   firmware.
4. **The Timex bank API on the board** (#429). `src/rom/fdd/bankapi.asm`
   replaces the RAM bank code at 6316h–6571h, every entry point kept, so
   BANK_ENABLE and the rest drive the board, with Wes Brzozowski's
   XFER_BYTES fixes and a 19-byte save frame. The EXROM's crossings into
   HOME take chunks 0–1 only (FFFCh, not FF00h), so a program's board page
   keeps its HSR bit across a command. With no board, `RESTORE_STATUS`
   skips the board's 16 registers (`NOBOARD`): writing them kept interrupts
   off for about 1300 T-states on every crossing, and in the emulator the
   folder menu missed key presses.
5. **`r:` channels** (#430, #432, #436). `OPEN #n,"r:name"[,"mode"[,reclen]]`,
   `PRINT #`, `INPUT #` and `CLOSE #` on the RAM disk, in
   `src/rom/fdd/rchan.asm` at EXROM 2400h–2C77h. The ROM reads and writes
   the bytes itself; `PRINT #` collects text in the channel record.
6. **The fast channel entry** (#433, #434). `f:` and `r:` channel I/O and
   the BEEPER thunk go through `FASTH` at HOME 1265h (CHAN-OPEN's
   unreachable banked-channel branch, now Report O) instead of Timex's bank
   call. Each switch waits in a loop that is the same in HOME and the EXROM,
   so it still works when the card follows the switch a few reads late, as
   the v3 card does.
7. **No keyboard echo after `INPUT #`** (#446). HOME's RDCH sets TV_FLAG
   bit 3 before every character it reads, and only a key read clears it, so
   an `INPUT #` from a file left it set and the next `scroll?` prompt printed
   the edit line after itself (`scroll?RUN`), then garbage, even Report K.
   `MB_IN`, every read from an `f:` or `r:` record, clears it. ROM 2.4
   keeps the bug.
8. **The Pico's text leaves the scroll count alone** (#455). `PS_READ`
   prints through EXROM 05FAh, which sets SCR_CT to FFh before every
   character so the Pico's text never stops at `scroll?`, and nothing put it
   back. After `CAT`, `tpi:info`, `tpi:path` or a Replace? question, the
   program's next 255 scrolls didn't stop either, and a listing ran off the
   screen. `PS_READ` now keeps the count it found and puts it back on both
   exits (`PS_END`, `PS_LOOPEND`, in the free bytes before 377Fh, so nothing
   after `PS_READ` moves). ROM 2.4 keeps the bug.
9. **The direct crossing.** `src/rom/fdd/xcross.asm`, in the RAM of Timex's
   function dispatcher (6200h, which nothing called) and interrupt handler.
   The EXROM's calls into HOME, one for every character the module prints,
   went through CALL_BANK: a frame, 17 port reads, BANK_ENABLE and
   RESTORE_STATUS, about 4,000 T-states with no board and 8,400 with one,
   when all that has to change is two bits of F4h and one of FFh. `X_CALL`
   takes the call when it has no parameters and asks only for HOME's chunks
   0–1 (or for every chunk when the rest are HOME already) and passes
   anything else to CALL_BANK; `X_INT` does the same for the frame
   interrupt while the EXROM is paged, which Timex's handler paid for 60
   times a second. Each switch waits for the card with interrupts off
   (item 6's late switch). One crossing is 895 T-states with or without the
   board, the interrupt 1,176 instead of 3,533 or 7,672 (the Z80
   interpreter). In ZEsarUX `SAVE "tpi:info"` takes 1.91 million T-states
   instead of 3.88 million with no board, and 1.93 million instead of 6.45
   million with one. On a 2068 (2026-12-08,
   `basic/SD/TAP/test/xcross.bas`) `tpi:info`'s screen is sent and printed
   in 492 ms instead of 2,199 on the v3 card and in 512 instead of 2,203 on
   the v2 board, the Megabank board fitted for both; every bank switch
   measured, 4,096 over the two boards, had taken effect by the first read.
   Not yet run in 64-column mode, nor on a 2068 without the board.
10. **The Pico's text a piece at a time.** `PS_READ` (377Fh) is `JP
   PS_FAST`, a reader at the end of the Megabank code (3E53h) that takes
   the same bytes and prints the same characters, with the same exits, but
   gathers up to 32 bytes in a buffer on the stack and prints them with
   HOME's PR-STRING (21DBh) through one crossing, instead of one crossing a
   character through `PRINT_A`. The ZX ROM's `TPI_CMD` already printed its
   pieces this way, and a listing printed about 1.4 times as fast in ZX48
   mode as on the 2068 (Ryan, 2026-12-09). In the Z80 interpreter the cost
   on top of RST 10h's own falls from 1,063 T-states a character to 368,
   most of it a wait before each read that keeps it no faster than the ZX
   ROM's (217 T): the reads are blind, as before, and the firmware's
   streams are proven at that pace. `rom_psfast_hosttest.py`. On a 2068
   with the v2 board (2026-12-15) `tpi:info`'s screen is sent and printed
   in 372 ms instead of 517, and every screen checked looked as before; not
   yet run on the v3 card.
11. **`LIST #` to an `r:` file of a line with a `TAB` code in it (#531).** The
   code (23 and two bytes, inside a string or a `REM`) was taken as
   `PRINT #4;TAB n`: the position moved, the rest of the listing went over the
   start of the file, and `TAB 0` gave Report Q. The firmware's fix for `f:`
   files (#529) can't reach `r:`, whose bytes the ROM keeps. Now, when a 23
   comes, `RCH_LIST` reads the line back from the board, and in a program
   line the code is the line's: spaces to its column in text, its bytes in
   binary. `PRINT #4;TAB n`, record files and mode `u` are as they were. The
   new code is at EXROM 2C8Fh, after the fast entry's landing; `r:` channel
   records keep two more bytes, so their buffer is 55 bytes, not 57.
   `rom_rchan_hosttest.py`, and in ZEsarUX with the Megabank model. Not yet
   run on a 2068.

The patches (`MB_PATCHES` in build-rom.py), after the 2.4 patches:

| Site | Before → after | What |
|---|---|---|
| EXROM 0A3Eh | `2A BC 5C` → `JP 3998h` | the bank search → `MB_BOOT` |
| EXROM 0068h | `JP 1879h` → `JP 39F5h` | SA-BYTES → `R_SA` |
| EXROM 00FCh | `JP 196Dh` → `JP 3A06h` | LD-BYTES → `R_LD` |
| EXROM 1115h (RAM 6315h) | `FFh` → `00h` | the bank count starts at 0 |
| EXROM 13F8h (RAM 65F8h) | 8 bytes → `LD BC,19` and NOPs | CALL_BANK's frame |
| EXROM 152Fh (RAM 672Fh) | 6 bytes → `LD BC,17` and NOPs | XFER_BYTES's frame |
| EXROM 1522h, 152Bh, 15FFh | `F5`, `0A`, `F1` → `00`, `08`, `00` | XFER_BYTES: no `PUSH AF`/`POP AF`, so A returns the result |
| EXROM 156Ah | `47` → `5F` | XFER_BYTES: the same-bank mask to E |
| EXROM 15C2h | `2B` → `2C` | XFER_BYTES: the no-room exit keeps A = 1 |
| EXROM 14DFh | `75 04 DD 74` → `73 04 DD 72` | XFER_BYTES's copier: the destination from DE |
| EXROM 14F3h | `07 0F 38` → `0B 3C 28` | XFER_BYTES: the end address and the direction |
| EXROM 03DEh | `LD HL,FF00h` → `JP 3E43h` | CALL_HOME → `MB_CALL_HOME` |
| EXROM 08DFh, 001Eh | `00` → `FC` | the other crossings: FF00h → FFFCh |
| HOME 1241h | `JR NC,1265h` → `JR NC,123Dh` | the banked-channel branch gives Report O |
| HOME 1265h–1292h | CHAN-OPEN's banked branch → `FASTH` | the fast entry |
| EXROM 128Bh–1296h | 12 `00`s → the switch loops and the landing | the EXROM's half of the fast entry |
| EXROM 2C8Ch | `FF FF FF` → `JP 2400h` | the landing in chunk 1 → `FX_ENTRY` |

Seven 2.4 patches have other bytes in 2.5 (`mb_after`): 2213h (`JP FN_EXT`),
the channel stubs at HOME 1488h and the BEEPER tail at 041Ch (both to
`FASTH`), and the four version patches (25h). `bankapi.asm` and
`xcross.asm` are each assembled twice, at 0 and 97C0h, and the 64-column
relocation table at EXROM 1D00h is rebuilt from the difference: 71 entries.
`xcross.asm`'s four `JP`s are not in `MB_PATCHES`: `xcross_splice` writes
them from the assembly's symbols, after checking the bytes they replace:

| Site | Before → after | What |
|---|---|---|
| EXROM 1000h–1106h (RAM 6200h–6306h) | Timex's function dispatcher and interrupt handler → `xcross.asm` | `X_CALL`, `X_INT`, `X_TICK` |
| EXROM 0FA1h, 0FA5h | `JP FD90h`, `JP 65D0h` → `JP F9C0h`, `JP 6200h` | the bank-call dispatcher → `X_CALL` (64 columns, normal) |
| EXROM 0042h, 0046h | `JP FA6Eh`, `JP 62AEh` → `JP FA49h`, `JP 6289h` | the interrupt entry → `X_INT` (64 columns, normal) |

## ZX Spectrum ROM v3

The base is the ZX v2 ROM (crc B3D40C73). v3 makes one fix and one addition.

### The fix: WAIT_RDY at 3874h

v2's WAIT_RDY used D as its outer counter and left D = 4. Its callers hold the
block length in DE: LD-BYTES (0563h), and SA-BYTES through 388Ah. So every
ZX48 LOAD and SAVE moved 0400h + (length AND FFh) bytes.

- A 6912-byte screen stopped after 1024 bytes, with Report R.
- A 17-byte header read 1041 bytes, filling zeros past the end of the block
  over whatever followed the header buffer. The checksum still passed.

The rewrite keeps the same entry point, the same 22 bytes and the same ~3.8 s
timeout, but it counts with B and HL. Both callers set B and HL again before
they use them, and DE and IX are kept.

```z80
WAIT_RDY_V3:                    ; 3874h; carry set = READY, clear = timed out; corrupts A, B, HL
        ld   b,4                    ; 4 x 65536 polls
.outer: ld   hl,0
.poll:  in   a,(0Fh)
        and  40h
        jr   nz,.ready
        dec  hl
        ld   a,h
        or   l                      ; also clears carry
        jr   nz,.poll
        djnz .outer
        ret
.ready: scf
        ret                         ; ends before SAVE_WAIT at 388Ah
```

### The addition: LOAD "tpi:name" in ZX48 mode

`LOAD "tpi:name"` mounts a file on the TS-Pico the way it does in 2068 mode.
A Spectrum program can then be mounted and loaded without going back to the
2068 ROM.

SAVE, LOAD, VERIFY and MERGE all fetch their name at 0631h, in SA-ALL, with
`CALL STK-FETCH`. That call now goes to TPI_CHK at 38B8h, before the ROM cuts
the name to 10 characters. TPI_CHK calls STK-FETCH itself, then:

- for any name that doesn't start with `tpi:` (in any case), it returns
  unchanged;
- for a `tpi:` name, it drops SA-ALL's return address, so the final RET goes
  to STMT-RET, and runs TPI_CMD.

TPI_CMD's exchange with the Pico:

```
Z80 ->  OUT (0Eh),'T'                                   ; 54h
Z80 <-  WAIT_RDY (~3.8 s, else J: no Pico, or firmware without 'T')
Z80 ->  op (T-ADDR: 0 SAVE, 1 LOAD, 2 VERIFY, 3 MERGE), length, name after "tpi:"
        ; each byte followed by ~50 us (TPI_OUT/TPI_DLY) for the Pico's 4-deep RX FIFO
Z80 <-  READY, up to 128 x ~0.24 s (~30 s; mounting copies the file to flash),
        BREAK_KEY (1F54h) between rounds -> Report D
Z80 <-  status: FFh = OK, else an ERR_NR (0Eh F, 19h Q ...)
Z80 <-  message length; the message into the workspace (RST 30h, BC-SPACES),
        then CHAN_OPEN 2 / PR_STRING / CR on the upper screen
```

The statement then ends with "0 OK" and the program goes on, or with the
report. TPI_ERR raises a report by hand, the way RST 8 would:

1. `LD (IY+0),A`
2. copy CH_ADD to X_PTR
3. `LD SP,(ERR_SP)`
4. `JP 16C5h` (SET_STK)

The new code runs from 38B8h to below 3D00h, and the banner byte at 38B7h
changes from '2' to '3'. Any other LOAD, SAVE, VERIFY or MERGE works exactly as
in v2.

## Version bytes

| Where | v1.7 | 2.0 | 2.1 | 2.2 | 2.3 | 2.4 | 2.5 |
|---|---|---|---|---|---|---|---|
| HOME 0065h (`PEEK 101`) | 17h | 20h | 21h | 22h | 23h | 24h | 25h |
| BIOS G_VERS (EXROM 1852h, `LD BC,nnnn`) | 0017h | 0020h | 0021h | 0022h | 0023h | 0024h | 0025h |
| Boot line (EXROM 1C6Ch) | v1.7 | `" 2026 TS-Pico ROM v2.0"` | `"… v2.1"` | `"… v2.2"` | `"… v2.3"` | `"… v2.4"` | `"… v2.5"` |
| Pre-header byte 2 (EXROM 1BB5h, `ROM_ID`) | FFh | FFh | FFh | FFh | 23h | 24h | 25h |
| Module FDD_VERSION (EXROM 30AFh) | — | — | 08h | 08h | 08h | 09h | 09h |

v1.1 reads 15h at 0065h.

## Sources

| File | What it does |
|---|---|
| [`src/rom/patches/tspico-sync.asm`](../src/rom/patches/tspico-sync.asm) | ROM 2.0, as patches over `src/rom/TSPICO.ROM` (v1.7). [`src/test/rom_sync_hosttest.py`](../src/test/rom_sync_hosttest.py) checks its sites and the v1.7 bytes. |
| [`src/rom/fdd/fddcmd.asm`](../src/rom/fdd/fddcmd.asm) | The 2.1 module, and with `-DMEGABANK` 2.5's Megabank code. |
| [`src/rom/fdd/bankapi.asm`](../src/rom/fdd/bankapi.asm), [`src/rom/fdd/rchan.asm`](../src/rom/fdd/rchan.asm) | 2.5's Timex bank API and `r:` channels. |
| [`tools/build-rom.py`](../tools/build-rom.py) | Assembles the module, splices it in at EXROM 3000h and applies the 2.1 patches. Each patch states its before and after bytes, and the build fails if the base doesn't match. |
| [`src/rom/patches/tspico-zx48-v3.asm`](../src/rom/patches/tspico-zx48-v3.asm) | ZX v3. [`src/test/rom_zx48_hosttest.py`](../src/test/rom_zx48_hosttest.py) checks it. |
| [`tools/build-rom.sh`](../tools/build-rom.sh) | Builds all of them (needs sjasmplus 1.20+). |

The firmware side of each change is in `src/TS/`: the SYNC capture, the IDLE
and RECOVERED bits, `tpi:fopen`, the channel commands, and the 'T' command for
ZX48 mode. [PROTOCOL.md](PROTOCOL.md) describes it byte for byte.
