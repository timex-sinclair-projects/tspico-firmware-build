# The ROMs: images, layout, banking and the build

Source: the images [`src/rom/TSPICO.ROM`](../../../src/rom/TSPICO.ROM)
(the base image), [`src/rom/TSPICO-SYNC.ROM`](../../../src/rom/TSPICO-SYNC.ROM)
(the SYNC layer), [`src/rom/TSPICO-24.ROM`](../../../src/rom/TSPICO-24.ROM) (ROM 2.4),
[`src/rom/TSPICO-25.ROM`](../../../src/rom/TSPICO-25.ROM) (ROM 2.5, the release ROM),
[`src/rom/TSPICO-ZX48-V4.BIN`](../../../src/rom/TSPICO-ZX48-V4.BIN); the
build [`tools/build-rom.py`](../../../tools/build-rom.py) and
[`tools/build-rom.sh`](../../../tools/build-rom.sh); the analysis tools
[`tools/romdiff.py`](../../../tools/romdiff.py) and
[`tools/romdisasm.sh`](../../../tools/romdisasm.sh); the listings in
[`docs/rom-analysis/disasm/`](../../rom-analysis/disasm/).

The TS-Pico replaces the 2068's ROMs. The Pico serves them from a flash or
SRAM slot, so the 2068 runs a modified HOME ROM and a modified, doubled
EXROM, and those carry the Z80 half of everything in this reference: the
driver that talks to ports 0Eh and 0Fh, the hooks that send LOAD, SAVE,
LPRINT and the disk keywords to the Pico, and the reports the 2068 prints
when something fails. This chapter is the map: which images exist and
which one ships, how a 32K image is laid out, how HOME and EXROM call each
other across the 2068's bank switching, how to tell which ROM a machine
has, how ROMs 2.4 and 2.5 are built and checked, and how to read the listings. The
code itself is in the chapters that follow:

| Chapter | Covers |
|---|---|
| [sysvars.md](sysvars.md) | the TS-Pico system variables at 5Dxxh and the stock ones the ROM code uses |
| [home.md](home.md) | every HOME hook and patch, from 1.1 to ROM 2.2 |
| [exrom-driver.md](exrom-driver.md) | EXROM 1800h–1BFFh: the Pico driver, the BIOS table, the SAVE and LOAD paths, the reports |
| [exrom-chunk1.md](exrom-chunk1.md) | EXROM 2000h–22FDh and the chunk-0 helpers: the function chain, the accessors, the printer path |
| [exrom-sync.md](exrom-sync.md) | the SYNC layer at 2300h: SYNC, BREAK, recovery |
| [exrom-fdd.md](exrom-fdd.md) | the disk-command module at 3000h: disk commands, `f:`, channels |
| [zx48.md](zx48.md) | the ZX Spectrum ROM, ZX v4 |

The firmware side of each exchange is in [../firmware/](../firmware/), and
the wire protocol is [PROTOCOL.md](../../PROTOCOL.md). The build history,
patch by patch with the bytes, is [ROM_CHANGES.md](../../ROM_CHANGES.md);
this chapter links to it rather than repeating it.

## The images

All checksums below were computed from the files in the repository.

| Image | File | Size | crc32 | PEEK 101 | What it is | Where it is used |
|---|---|---|---|---|---|---|
| genuine HOME | `ROMs/GENUINE-2068-home.bin` | 16K | `BF44EC3F` | — | the stock TS2068 HOME ROM, bytes 0–16383 of ZEsarUX's `ts2068.rom` | the baseline every HOME diff is measured against |
| genuine EXROM | `ROMs/GENUINE-2068-exrom.bin` | 8K | `AE16233A` | — | the stock 8K EXROM, bytes 16384–24575 of the same file | the EXROM baseline |
| 1.1 | `ROMs/TSPICO-11-home`, `-exrom` | 16K + 16K | `E8714BED`, `268649F6` | 15h | Gustavo Pane's ROM as the boards shipped; the only public release before ROM 2.2 | what users still have (the upgrade UF2 replaces it; [../firmware/upgrade.md](../firmware/upgrade.md)) |
| the base image | `src/rom/TSPICO.ROM` (= `ROMs/TSPICO-17-home` + `-exrom`) | 32K | `09D4CA63` | 17h | 1.1 plus 104 EXROM bytes (a ready-wait and guard in the Y/N loop, and BREAK at the SAVE prompt) and the version byte | build input: the base `tspico-sync.asm` patches; never released |
| the SYNC layer | `src/rom/TSPICO-SYNC.ROM` | 32K | `56BD89A4` | 20h | the base image plus SYNC, BREAK abort, Report T and the BIOS contract; 274 bytes in 15 hunks, new code at EXROM 2300h–23D3h | build input: the base `build-rom.py` patches; never released |
| **ROM 2.4** (#349, #375, #404) | `src/rom/TSPICO-24.ROM` | 32K | `96D7CEAA` | 24h | the SYNC layer plus the disk-command layer: 23 patches and the module at EXROM 3000h–3997h; 2575 bytes in 22 hunks. ROM 2.3 (`TSPICO-23.ROM` until this rename, `D7352D58`, 23h; in the v2.3 and v2.3.1 releases) was the same less three patches (19D7h, 19AFh, 19D0h) and the module's COPY, LIST, RESTORE and channel code, FDD_VERSION 8; ROM 2.2 (`TSPICO-22.ROM`, `8363E100`, 22h; in v2.2 and v2.2.1) was 2.3 less four more patches and `PS_READ` | the previous release (v2.4): still built and checked in CI, in no flash slot since 2.5 |
| **ROM 2.5** (#426–#434) | `src/rom/TSPICO-25.ROM` (`TSPICO-MB.ROM`, the Megabank test ROM, until it was promoted) | 32K | `43AB2ACC` | 25h | Rebuilt for #446 (no keyboard echo after `INPUT #`), #455 (the Pico's text keeps SCR_CT), #444 (`CAT ""` sends `tpi:idir`), the direct crossing, the string reader that prints a piece at a time (`PS_FAST`) and #531 (a TAB code in a line `LIST #` sends to an `r:` file); no release carries it yet: releases v2.5.7 and v2.5.8 carried crc `677EA944`, v2.5.5 and v2.5.6 carried crc `888F8389`, release v2.5 crc `44F90522`, same version marker. ROM 2.4 built with `--megabank`: the module with `-DMEGABANK` (Megabank code at EXROM 3998h–3ECCh), the boot reset and bank count at EXROM 0A3Eh, the Timex bank API on the board (bankapi.asm over RAM 6316h–6571h, a new 64-column relocation table, the frame, Brzozowski and crossing patches), the direct crossing (xcross.asm over RAM 6200h–6306h: the EXROM's calls into HOME and the frame interrupt without CALL_BANK), the `r:` block gates at 0068h and 00FCh, the `r:` channels (rchan.asm at EXROM 2400h–2D7Bh), function 89h (the mover) at 2213h, and the version marked 2.5 ([exrom-fdd.md](exrom-fdd.md#the-megabank-build--dmegabank-rom-25)). It runs with or without the TS-2068 Megabank | **flash slot 1**: the release ROM, in the flash image, the upgrade UF2 and the web updater |
| ZX build input | `ROMs/TSPICO-ZX48-V2.BIN` | 16K | `B3D40C73` | — | the TS-Pico ZX Spectrum ROM before this project | the base `tspico-zx48-v3.asm` patches |
| **ZX v4** | `src/rom/TSPICO-ZX48-V4.BIN` | 16K | `2BA800EF` (`083655BF` padded to the 32K slot) | — | the ZX build input plus a WAIT_RDY fix, `LOAD "tpi:…"` and `SAVE "tpi:dir"` | **flash slot 0**, the DOCK at power-on |

The base image's HOME is 1.1's but for the version byte. The md5s of the
older halves are in [docs/rom-analysis/README.md](../../rom-analysis/README.md#rom-images);
`tools/romdiff.py` checks every image in `ROMs/` against its `EXPECT_CRC`
at each run and names any that differ, because other TS2068 ROM images are
in circulation and every hunk count is only meaningful against these exact
baselines. The slot-0 crc32 in
`flash/manifest.json` is of the image padded with `00h` to 32K, which is
why it differs from the file's own.

ROMs 2.4 and 2.5 are built in layers, each the image below it plus patches:

1. **The base image**, `src/rom/TSPICO.ROM`: 1.1 with two small EXROM
   fixes. It is never modified.
2. **The SYNC layer**, `src/rom/patches/tspico-sync.asm`, built by
   `tools/build-rom.sh` as `src/rom/TSPICO-SYNC.ROM`: SYNC, BREAK abort,
   Report T and the BIOS contract, new code at EXROM 2300h
   ([exrom-sync.md](exrom-sync.md)).
3. **The disk-command layer**, the module `src/rom/fdd/fddcmd.asm` at EXROM
   3000h plus the HOME and EXROM patches in `tools/build-rom.py`, which
   writes `src/rom/TSPICO-24.ROM` ([exrom-fdd.md](exrom-fdd.md)).
4. **ROM 2.5**, `tools/build-rom.py --megabank`: the same
   layer with the module assembled `-DMEGABANK`, the patches in
   `MB_PATCHES` and `mb_after` bytes on seven existing ones, and the Timex
   bank API: `src/rom/fdd/bankapi.asm`, assembled at two offsets and
   spliced over the RAM bank code with the 64-column relocation table
   rebuilt from the difference ([exrom-fdd.md](exrom-fdd.md#the-timex-bank-api-bankapiasm-phase-8)),
   the direct crossing: `src/rom/fdd/xcross.asm`, assembled the same way
   over RAM 6200h–6306h, with the EXROM's four `JP`s to CALL_BANK and to
   Timex's interrupt handler pointed at it (`xcross_splice`, which takes
   the targets from the assembly's symbols; `xcross_check_probes` checks
   the bytes it tells the two ROMs apart by in the finished image)
   ([exrom-fdd.md](exrom-fdd.md#the-direct-crossing-xcrossasm)), and
   the `r:` channels: `rchan.bin`, from the same assembly, spliced at EXROM
   `RCH_ORG` (2400h), which must equal the source's `RCH_BASE` and be free
   `FFh` ([exrom-fdd.md](exrom-fdd.md#the-r-channels-rchanasm-phase-9)); written to
   `build/TSPICO-25.ROM` and committed as `src/rom/TSPICO-25.ROM`, the
   release ROM and the slot-1 image. CI checks it, and the manifest's
   slot-1 crc32 against it.
5. **TS-Pico 64**, `tools/build-rom.py --col64`: ROM 2.5's build with
   HOME's screen block assembled for 64 columns and a boot that ends in the
   2068's 512-pixel mode ([below](#ts-pico-64---col64)). It is written to
   `build/TSPICO-64.ROM`, is not committed and is in no flash slot: a
   separate image under trial
   ([64-column-proposal.md](../../64-column-proposal.md), which has what
   ran in the emulator and on a 2068). CI uploads it with the other ROMs
   and a release carries it as `TS64.ROM`
   ([../firmware/boot.md](../firmware/boot.md#releases-releaseyml)).

`TSPICO.ROM` and `TSPICO-SYNC.ROM` are build inputs, not releases; the
build history ([ROM_CHANGES.md](../../ROM_CHANGES.md#lineage)) has the
detail. The ROM and the firmware share one version number: firmware 2.5.x
runs ROM 2.5 ([../firmware/boot.md](../firmware/boot.md#releases-releaseyml)).
From ROM 2.3 on, function 86h goes on after `N` and the string reader takes
only 00h or 03h for the end (#227, #228), and ROM 2.4 adds COPY, `LIST "x"`,
`RESTORE #`, `CAT #` and the `v:` and `x:` channels, so it needs the
firmware written for it, and that firmware needs it; it sends its version
in byte 2 of each command pre-header, which `tpi:info` shows. ROM 2.5 adds
the TS-2068 Megabank: the boot reset, the mover (function 89h), `r:` names
and channels on its RAM disk, the Timex bank API on the board and the fast
channel entry. It runs with or without the board.
ROM 2.5, like 2.2 to 2.4, needs firmware that understands the SYNC byte; the firmware that
came with 1.1 reads it as the first byte of a command.

## The 32K file

A 2068 ROM image here is one 32K file: **HOME at file offset 0000h, EXROM
at 4000h**. Within each half, **file offset = Z80 address**: EXROM address
1A54h is file offset 5A54h, HOME address 1A54h is file offset 1A54h. There
is no header and no relocation. The ZX images are a single 16K ROM at
offset 0. Every address in this reference is a Z80 address, and it says
"HOME" or "EXROM" where that is not obvious.

### HOME

| Z80 | Contents |
|---|---|
| 0000h–3CDBh | the genuine HOME ROM, with hooks: 10 hunks (242 bytes) in 1.1, the version byte in the base image, 14 bytes from the SYNC layer, 107 bytes from the disk-command layer (99 in ROM 2.2) |
| 3CDCh–3CFDh | new TS-Pico code in the genuine ROM's `FFh` filler, including the HOME→EXROM thunk at 3CE3h |
| 3D00h–3FFFh | the character set, untouched |

HOME stayed 16K and had no room to grow, which is why the TS-Pico's logic
lives in the EXROM and HOME carries only hooks into it. The disk-command
layer's HOME patches reuse dead code (the disk-keyword stub at 25D6h, an unreferenced SYSCON
remnant at 1488h–14C6h) rather than free space. All of it: [home.md](home.md).

### EXROM

The genuine EXROM is 8K. **The TS-Pico EXROM is 16K**, a flat ROM at Z80
0000h–3FFFh occupying the 2068's chunks 0 and 1 at the same time:

| EXROM | Size | Contents | Since | Chapter |
|---|---|---|---|---|
| 0000h–17FFh | | the genuine EXROM, patched (36 hunks, 2326 bytes in v1.1) | 1.1 | [exrom-chunk1.md](exrom-chunk1.md) (the paths), [home.md](home.md) |
| 1800h–1BFFh | 1K | the Pico driver and the BIOS table, in the genuine ROM's empty hole | 1.1 | [exrom-driver.md](exrom-driver.md) |
| 1C00h–1FFFh | | genuine, patched (the banner at 1C6Ch) | 1.1 | [exrom-driver.md](exrom-driver.md) |
| 2000h–22ADh | 686 | chunk 1's first code: the landing pad, the function chain, the accessors | 1.1 (22A1h–22ADh the base image) | [exrom-chunk1.md](exrom-chunk1.md) |
| 22AEh–22FDh | 80 | the SAVE-prompt BREAK routine | the base image | [exrom-chunk1.md](exrom-chunk1.md) |
| 2300h–23D3h | 212 | SYNC, BREAK abort, the BIOS wait | the SYNC layer | [exrom-sync.md](exrom-sync.md) |
| 23D4h–2FFFh | 3116 | `FFh`, free (ROM 2.5 only: 2400h–2D7Bh, 2428 bytes, the `r:` channels, `rchan.asm`, with the fast entry's `JP FX_ENTRY` at 2C8Ch–2C8Eh in the middle) | | [exrom-fdd.md](exrom-fdd.md#the-r-channels-rchanasm-phase-9) |
| 3000h–3997h | 2456 | the disk-command module (3771h–377Eh 14 free `FFh`; 377Fh–37B4h `PS_READ`, from ROM 2.3; 37B5h–38ECh the COPY, LIST and RESTORE entry; 38EDh–3931h the speech and command channels' helpers, #375, #404; 3932h–3997h `CAT #n`, #404) | the disk-command layer | [exrom-fdd.md](exrom-fdd.md) |
| 3931h–3FFFh | 1743 | `FFh`, free | | |

Chunk 0 is effectively full: the 1K hole at 1800h was used for the driver,
and the stock "call into HOME" sequence, repeated through the ROM, was
factored from 21 bytes to 9 at 17 sites to reclaim room
([SYMBOLS.md](../../rom-analysis/SYMBOLS.md#cross-rom-machinery)); about
84 bytes are left. **New EXROM code goes in chunk 1.** The fdd module's
README reserves 3000h–3FFFh for that module.

**Why both chunks must be paged at once.** The two halves call each other
directly, with no bank switch between: in v1.1, 48 `CALL`/`JP`s from chunk 0
into chunk 1 and 34 back (e.g. `02B9h: CALL 2298h`, `2198h: CALL 02B9h`),
counted in [MEMORY_MAP.md](../../rom-analysis/MEMORY_MAP.md#why-we-know-both-chunks-are-mapped-at-once).
A raw byte scan of ROM 2.2 finds more in each direction, and over-counts:
data bytes that happen to look like a `CALL`. `CALL 2298h` from 02B9h means something only
if 2298h is visible at the same time. So anything that models the TS-Pico
EXROM as 8K — an emulator, a cartridge tool — fails at the first such
call; ZEsarUX's EXROM had to be widened for this reason.

## Banking: how HOME and the EXROM reach each other

The 2068 divides its 64K into eight 8K **chunks**. Two ports decide what
each shows:

| Port | Name | Role |
|---|---|---|
| F4h | HSR, the horizontal select register | one bit per chunk: 1 = take that chunk from the cartridge bus (the DOCK or the EXROM) instead of HOME |
| FFh | display and bank control | bit 7: the EXROM (1) or the DOCK (0), for the chunks the HSR selects |

So the 16K EXROM is HSR bits 0 and 1 set, with FFh bit 7 set. On the
TS-Pico both the "EXROM" and the "DOCK" come from the Pico's memory slots
(the BOOT and DOCK slots of [../hardware.md](../hardware.md) and
[../firmware/pio.md](../firmware/pio.md)); the 2068 does not know.

HOME and the EXROM both claim 0000h–3FFFh, so one cannot call the other
directly. Every crossing goes through a **thunk**, which pushes the target
address and a bank word, then hands over to the 2068's own bank-switching
code:

| Thunk | Direction | Returns | How it is called | Pushes |
|---|---|---|---|---|
| HOME 3CE3h | HOME → EXROM | no | `EXX` / `LD HL,target` / `JP 3CE3h` | target, `FEFCh` |
| HOME 0A50h | HOME → EXROM | no | `LD (5DCDh),HL` / `LD HL,target` / `JP 0A50h` | target, `FEFCh` |
| HOME 03FCh | HOME → EXROM | **yes** | `LD (5DCDh),HL` / `LD HL,target` / `JP` or `CALL 03FCh`; ROM 2.2 wraps every use in `DI` … `EI` | target, `FEFCh`, two zero words |
| EXROM 03DDh | EXROM → HOME | **yes** | `PUSH IX` / `EXX` / `LD HL,target` / `JP 03DDh` | target, `FF00h`, two zero words; `POP IX` after |
| EXROM 08DDh | EXROM → HOME | no | `EXX` / `LD HL,target` / `JP 08DDh` (genuine bytes, the tail of BADBAS, reused) | |

The bank word is `B` = the bank (`FFh` HOME, `FEh` EXROM, `00h` DOCK) and
`C` = the chunks, active low (a 0 bit takes that chunk from the bank).
`FEFCh` is "EXROM, chunks 0 and 1", where the genuine ROM pushed `FEFEh`,
chunk 0 only; `FF00h` is "HOME, every chunk". That one-byte change, and
the HSR mask in the boot code (HOME 0E0Ch, `01` → `03`), are what make the
EXROM 16K.

The thunks end in the genuine `CALL_B`/`GOTO_B` dispatchers (EXROM
0F99h/0F8Ah; HOME keeps a byte-identical copy at 040Dh), which touch no
ports: they test VIDMOD (5CC2h) and jump to the bank-switch code **in RAM**
— 6572h/65D0h with normal video, FD32h/FD90h when VIDMOD is non-zero
(64-column video, where the 2068 moves that code to high RAM to clear the
second display file; [DIFF_HOME_vs_STOCK.md](../../rom-analysis/DIFF_HOME_vs_STOCK.md)). The port work is in
`BANK_ENABLE`, genuine code at EXROM 1299h that the 2068 copies to RAM at
6499h at boot; the TS-Pico widened its HSR masks from chunk 0 to chunks 0+1
(three hunks). ROM 2.5 puts a shorter way in front of CALL_BANK for the
EXROM's calls into HOME, and under the frame interrupt while the EXROM is
paged: `X_CALL` and `X_INT`, in RAM at 6200h
([exrom-fdd.md](exrom-fdd.md#the-direct-crossing-xcrossasm)). One more byte of the copied code differs from the genuine
ROM: CALL_BANK's read of its parameter count, a bug fix
([exrom-driver.md](exrom-driver.md#call_bank-13d0h)). The routines in RAM keep a **bank stack** whose pointer is
the word at 65CEh; the returning thunks push a frame there and pop it on
the way back. System variables: [sysvars.md](sysvars.md).

Two things about this machinery shaped the disk-command layer
([ROM_CHANGES.md](../../ROM_CHANGES.md#rom-21-home-and-exrom-patches)):

- **The switch is not atomic.** It writes port FFh, then F4h, with
  interrupts enabled. Between the two, chunk 0 can be the empty DOCK; an
  interrupt there runs `RST 38h` over `FFh` bytes. Stock code switches a
  few times per command and never hit it; a file channel switches for
  every character and hit it within a few hundred in ZEsarUX. So every
  entry into the module is `DI / LD HL,vector / CALL 03FCh / EI`, and the
  BEEPER thunk was moved under `DI` too.
- **The TS-Pico follows a bank switch late.** It serves both ROMs and
  learns of an F4h or FFh write from the bus, some time after the 2068's
  own logic has switched (a v3 card: a polled loop, about a microsecond,
  not bounded). Stock code switches from RAM and jumps into ROM several
  instructions later. Code that switches from ROM must have the same bytes
  in both ROMs after the `OUT` until one read tells them apart: the
  Megabank ROM's fast channel entry does
  ([exrom-fdd.md](exrom-fdd.md#the-r-channels-rchanasm-phase-9)).
- **A report raised inside a returning thunk leaks the bank stack.** RST 8
  unwinds the Z80 stack to ERR_SP but not the bank stack at 65CEh: each
  error left it 4–8 bytes lower, and after about 16 errors it overwrote the
  bank-switch code below it. The module runs every entry inside
  `GUARDED`, which installs an error handler in HOME at 14B2h (`H_TRAP`)
  that puts 65CEh back before going on to the old handler
  ([exrom-fdd.md](exrom-fdd.md), [home.md](home.md)).

Every HOME→EXROM call site and its target: [home.md](home.md). The
EXROM→HOME sites (17 factored through 03DDh, 11 unfactored genuine inline
copies): [SYMBOLS.md](../../rom-analysis/SYMBOLS.md#cross-rom-machinery).

## Which ROM is this?

Four places say, and they are changed together:

| Where | 1.1 | ROM 2.2 | ROM 2.3 | ROM 2.4 | ROM 2.5 |
|---|---|---|---|---|---|
| HOME 0065h (`PEEK 101`) | 15h | 22h (34) | 23h (35) | 24h (36) | 25h (37) |
| BIOS G_VERS (EXROM 1844h → 1852h, `LD BC,nnnn`) | | 0022h | 0023h | 0024h | 0025h |
| the banner at EXROM 1C6Ch, at start-up | | "2026 TS-Pico ROM v2.2" | "… v2.3" | "… v2.4" | "… v2.5" |
| byte 2 of a command pre-header (EXROM 1BB5h, the module's `ROM_ID`), which the Pico reads | FFh | FFh | 23h | 24h | 25h |
| the module's FDD_VERSION (EXROM 30AFh) | | 8 | 8 | 9 | 9 |

A BASIC program tests `PEEK 101`; machine code calls G_VERS through the
BIOS table ([exrom-driver.md](exrom-driver.md)). FDD_VERSION counts
revisions of the module, not of the ROM: `PEEK 101` identifies the ROM. It
follows the signature `"FDDCMD"` at 30A8h ([exrom-fdd.md](exrom-fdd.md)).
The two build inputs carry their own marks (17h and 20h at 0065h), which
the disk-command layer's last three patches overwrite. The firmware does not read any of
them: its `ROM_VERSION` is a string in `config.ini`
([../firmware/boot.md](../firmware/boot.md#configini)).

## Where the ROM touches ports 0Eh and 0Fh

Every `IN`/`OUT` on the TS-Pico's two ports in ROM 2.2 (HOME has none):

| EXROM | Instruction | In | Purpose |
|---|---|---|---|
| 065Bh | `IN A,(0Fh)` | READ_STATUS | the status read every ready-wait uses, after a BREAK check |
| 2298h | `IN A,(0Eh)` | the read accessor | every data byte from the Pico |
| 229Dh | `OUT (0Eh),A` | the write accessor | every data byte to the Pico |
| 2304h | `OUT (0Fh),A` (03h) | SYNC_WRITE | SYNC at the start of a transaction |
| 2311h | `IN A,(0Fh)` | SYNC_WAIT | waiting for READY + IDLE after SYNC |
| 2320h | `OUT (0Fh),A` (03h) | BRK_ABORT | the abort on BREAK |
| 23A7h | `IN A,(0Fh)` | BIOS WF_NPH | the BIOS ready-wait |
| 23C0h | `OUT (0Fh),A` (03h) | BIOS WF_NPH | its BREAK abort |
| 3654h | `IN A,(0Fh)` | CH_SEND | a channel command waits for IDLE before its SYNC |
| 2020h, 2023h | `OUT (0Fh),A` (20h, then 00h) | — | dead: after a `RET`, never called ([PROTOCOL_FROM_ROM.md](../../rom-analysis/PROTOCOL_FROM_ROM.md#0x2000-0x203e-is-a-relocation-landing-pad-not-an-api-table)) |
| 2236h | `OUT (0Fh),A` (00h) | — | after a `RET`; nothing jumps or calls here *(inferred unreachable)* |

Data always goes through the two accessors and status through 065Bh, so a
change to the bus protocol on the Z80 side starts there. The firmware
reads any write to port 0Fh as SYNC or BREAK
([PROTOCOL.md §4.1](../../PROTOCOL.md#41-sync)); the
dead writes at 2020h/2023h/2236h would be read that way if they ever ran.
A scan for `DBh`/`D3h` opcode bytes finds many false hits: `DB 5D` is
usually the low byte of an `LD (5Dxxh),A` to a TS-Pico system variable.

## Building the ROMs

Nothing here assembles a whole ROM. Each layer is the image below it plus
patches, and every patch states the bytes it expects to replace, so a base
that has changed under it fails the build instead of being silently
corrupted. Both tools use sjasmplus (CI builds v1.22.0 from source; it
makes byte-identical output).

### `tools/build-rom.sh`: the SYNC layer and the ZX ROM

Runs sjasmplus three times in `src/rom/` and then the two tests that check
the results:

| Source | Base | Output |
|---|---|---|
| `patches/tspico-sync.asm` | `TSPICO.ROM` (the base image, crc `09D4CA63`) | `TSPICO-SYNC.ROM` (the SYNC layer) |
| `patches/tspico-zx48-v3.asm` | `ROMs/TSPICO-ZX48-V2.BIN` | `TSPICO-ZX48-V3.BIN`, the same ROM without `SAVE "tpi:dir"`; tested, not shipped |
| the same with `-DZXV=4` | `ROMs/TSPICO-ZX48-V2.BIN` | `TSPICO-ZX48-V4.BIN` (ZX v4) |

Each source `INCBIN`s its base image and overlays its patches with `FPOS`
+ `ORG` (hence `-Wno-fileorg`), writing a listing (`.lst`) beside it.
[`rom_sync_hosttest.py`](../../../src/test/rom_sync_hosttest.py) checks every
SYNC-layer patch site and the base-image bytes it replaced;
[`rom_zx48_hosttest.py`](../../../src/test/rom_zx48_hosttest.py) the ZX ones.
CI does not run this script — it runs the two tests on the committed
images — so a change to these sources is rebuilt by hand and the image
committed. The script's header notes that `src/rom/TSPICO.ROM`, the base
image, is never modified (slot 1 is `TSPICO-25.ROM`; until #181 the header
called `TSPICO.ROM` the shipping slot-1 ROM). The ZX sources:
[zx48.md](zx48.md); the SYNC layer's source: [exrom-sync.md](exrom-sync.md).

### `tools/build-rom.py`: the disk-command layer

1. Requires sjasmplus; reads `src/rom/TSPICO-SYNC.ROM` and refuses unless
   its crc32 is `BASE_ROM_CRC` = `56bd89a4`.
2. Assembles `src/rom/fdd/fddcmd.asm` in a temporary directory: the module
   binary (`SAVEBIN`) and its symbols. `FDD_DISPATCH` must equal `FDD_ORG`
   = 3000h (the module's `FDD_BASE`; keep the two in step).
3. Checks every **anchor** (below) in the base: code the module calls or
   jumps into but does not patch.
4. Splices the module in at EXROM 3000h (file 7000h), after asserting that
   the region is all `FFh` and the module ends before EXROM 4000h.
5. Applies the **patches** (below): for each, the bytes at the site must be
   exactly `before`, and `before` and `after` must be the same length.
6. `screen_check`: assembles `src/rom/home/screen.asm` (`SCREEN_SRC`),
   HOME's screen block from source, and stops unless it is the finished
   image's HOME 0500h–09E6h (`SCREEN_BLOCK`) byte for byte. Nothing is
   spliced: the standard images cannot change by it
   ([home-screen.md](home-screen.md)).
7. Writes `build/TSPICO-fdd.ROM` and its halves `TSPICO-fdd-home.bin`,
   `TSPICO-fdd-exrom.bin`, prints the crc32, and lists every hunk that
   differs from the base (bytes within 8 of each other are one hunk).
8. `--verify`: fails if any changed byte lies outside the module region and
   the patch sites. `--keep` copies the module's `.bin` and `.sym` to
   `build/`.

`--rebase` is for when a new base ROM is merged: it checks every patch's
`before` bytes and every anchor against the new base and that 3000h–3FFFh
is still free, and only then rewrites `BASE_ROM_CRC` in its own source. A
moved site refuses, naming it: a patch that no longer fits needs a person,
not a new checksum. It leaves `ROMs/` and `romdiff.py`'s `EXPECT_CRC` alone.

After a change to the module or the patches: `python3 tools/build-rom.py
--verify` and copy `build/TSPICO-fdd.ROM` over `src/rom/TSPICO-24.ROM`;
then `python3 tools/build-rom.py --megabank --verify`, copy
`build/TSPICO-25.ROM` over `src/rom/TSPICO-25.ROM`, and set slot 1's crc32
in `flash/manifest.json` (`tools/build-flash.py check` prints it). CI
([../firmware/boot.md](../firmware/boot.md#ci-buildyml)) runs both builds
with `--verify`, fails if either committed image differs from its fresh
build by a single byte, checks the manifest's crc32, and runs
`rom_cend_hosttest.py` on `C_END2`, `rom_tpmode_hosttest.py` on the
switch words, `rom_preload_hosttest.py` on `PRELOAD` and
`rom_fn86_hosttest.py` on the string reader and function 86h's loop in a Z80
interpreter, all four on `TSPICO-25.ROM`.

A patch that jumps into the module names a fixed address in its `after`
bytes. `FIXED_SYMS` lists each such module symbol with the address the
patches use (`PS_READ`: 377Fh), and the build fails if the assembled module
puts it anywhere else.

#### The patches

Twenty-three, applied in this order (the last four are ROM 2.3's; 19D7h, 19AFh and 19D0h are ROM 2.4's). The reason for each is in the source's
`note`, and in full, with what it calls, in the chapter named.

| Site | Before → after | What it does | Chapter |
|---|---|---|---|
| HOME 1946h | `d0 c0 c4 c8` → `d2 c2 c6 ca` | the syntax-table offsets of CAT, FORMAT, MOVE, ERASE skip the string-and-comma prefix: a bare keyword is accepted | [home.md](home.md) |
| EXROM 01D2h | `JP 1A73h` → `JP 3003h` | SAVE-ETC's only jump to SESSION_SETUP now goes through F_HOOK, which takes `f:` names | [exrom-fdd.md](exrom-fdd.md) |
| EXROM 2213h | `CP 86h / RET NZ / CALL 02B9h` → `CP 87h / JP Z,3006h / RET` | the unreachable second `CP 86h` becomes response function 88h, the lower-screen Y/N loop | [exrom-chunk1.md](exrom-chunk1.md) |
| HOME 25D6h | the 14-byte disk-keyword stub → `DI / LD HL,3000h / CALL 03FCh / EI / RET NC / JP (HL)`, then `LD B,FFh / JR 25D6h` at 25E0h | CAT, FORMAT, MOVE, ERASE and COPY enter the module with B = the token, LIST and RESTORE with T-ADDR saying which, on both passes; a bare COPY, LIST that isn't `LIST "x"`, and RESTORE that isn't `RESTORE #n` come back with carry and jump to HOME's own routine | [home.md](home.md#25d6h25e3h-the-disk-keywords) |
| HOME 19D7h | `00 02 0A` → `05 E0 25` | COPY's parameter list: class 05h and routine 25E0h, so COPY reaches the hook on both passes | [home.md](home.md#19d7h19d9h-copys-parameter-list) |
| HOME 19AFh | `05 45 15` → `05 D6 25` | LIST's parameter list: routine 25D6h, so `LIST "x"` can show a file; the module hands the other forms to 1545h | [home.md](home.md#19b0h19b1h-lists-parameter-list) |
| HOME 19D0h | `03 9D 1E` → `05 D6 25` | RESTORE's parameter list: class 05h and routine 25D6h, so `RESTORE #n` reaches the module; the module does class 03h's part for the other forms | [home.md](home.md#19d0h19d2h-restores-parameter-list) |
| HOME 1488h | 55 bytes of dead SYSCON code → four trampolines and H_TRAP | OPEN # (1488h), CLOSE # (1494h), an `F` record's output (14A0h) and input (14A9h), the error trap (14B2h) | [home.md](home.md) |
| HOME 03F3h | the BEEPER thunk → `DI / LD (5DCDh),HL / LD HL,3015h / JR 041Ch` | BEEPER's round trip under `DI` | [home.md](home.md) |
| HOME 041Ch | 5 dead bytes → `CALL 03FCh / EI / RET` | the BEEPER thunk's tail | [home.md](home.md) |
| HOME 145Eh | `CALL 1465h` → `CALL 1488h` | OPEN # through its trampoline | [home.md](home.md) |
| HOME 1438h | `CALL 2569h` → `CALL 14BDh` | OPEN # syntax parses `,mode[,reclen]` | [home.md](home.md) |
| HOME 14BDh | 9 dead bytes → `DI / LD HL,3018h / CALL 03FCh / EI / RET` | the OPEN # syntax trampoline | [home.md](home.md) |
| HOME 13A5h | `CALL 13BEh` → `CALL 1494h` | CLOSE # through its trampoline | [home.md](home.md) |
| EXROM 184Fh | `JP 23CDh` → `JP 301Bh` | BIOS C_END becomes C_END2: a timeout is J, not F | [exrom-driver.md](exrom-driver.md), [exrom-fdd.md](exrom-fdd.md) |
| EXROM 20BEh | `CALL 1861h / JR 2108h` → `JP 301Eh` + 2 × `00` | `tpi:tape` clears only the LOAD/SAVE switch (TPMODE bit 1), through the module's TAPE_MODE; 1.1 set TPMODE to 0, turning the printer switch off too (#176) | [sysvars.md](sysvars.md#5ddbh-tpmode-peek-24027), [exrom-fdd.md](exrom-fdd.md) |
| EXROM 1C7Eh | the SYNC layer's four version characters → `"v2.4"` | the banner | [exrom-driver.md](exrom-driver.md) |
| HOME 0065h | `20h` → `24h` | `PEEK 101` | [home.md](home.md) |
| EXROM 1852h | `LD BC,0020h` → `LD BC,0024h` | BIOS G_VERS | [exrom-driver.md](exrom-driver.md) |
| EXROM 1BB5h | `LD A,(5DCFh)` → `LD A,24h / NOP` | a command pre-header's byte 2 is the ROM's version, not BANK_SV (always FFh): the firmware knows which ROM sent each command (#227) | [exrom-driver.md](exrom-driver.md#build_preheader_b-1ba0h) |
| EXROM 21F0h | `AND 5Fh / CP 'N' / JP NZ,22A1h` → `JP 22A1h` + 4 × `00` | function 86h (and 88h): `N` goes round the loop like any key; the Pico ends it with 03h (#227) | [exrom-chunk1.md](exrom-chunk1.md#fn_86_yn_prompt-21e3h) |
| EXROM 0572h | `AND 0DFh` → 2 × `00` | `POLL_KEYPRESS` no longer upper-cases a letter: the key goes as typed (#227) | [exrom-chunk1.md](exrom-chunk1.md#get_key_and_send-0471h) |
| EXROM 045Fh | `PUSH AF / JR 0465h` → `JP 377Fh` | `PRINT_STRING_FROM_PICO` becomes the module's `PS_READ`: control-code values and bytes ≥ 80h are text (#228) | [exrom-fdd.md](exrom-fdd.md#ps_read) |

The difference the disk-command layer makes, measured on the committed
images (`TSPICO-SYNC.ROM` → `TSPICO-24.ROM`): 2575 bytes in 22 hunks: 107
in HOME, 31 in the EXROM outside the module, and 2437 in the module's
region — 19 of the module's 2456 bytes are `FFh`, the same as the free space
they replaced (14 of them the free run before `PS_READ`, which splits the
module into two hunks). The three version patches replace the SYNC layer's own version marks
(its banner characters, `20h` and `0020h`). In ROM 2.5 the four version
patches write `"v2.5"`, 25h, `0025h` and `LD A,25h` instead (their
`mb_after` bytes, [exrom-fdd.md](exrom-fdd.md#the-megabank-build--dmegabank-rom-25)). The byte-by-byte account is in the build
history ([ROM_CHANGES.md](../../ROM_CHANGES.md#rom-21-home-and-exrom-patches)).

#### The anchors

Base-ROM code the module relies on without patching it. Each is a few
bytes the build checks before it builds (and `--rebase` before it
rebases); the module's `EQU`s name the same addresses, and the two lists
must be kept in step.

| Address | What the module relies on |
|---|---|
| EXROM 1A73h | SESSION_SETUP's entry, which TPI_SEND repeats |
| EXROM 1AACh | SESSION_SETUP past its 5–31-character name gate (SESSION_NAMED) |
| EXROM 03DDh | the EXROM→HOME returning thunk |
| EXROM 0008h | the EXROM's `RST 8` error restart (Reports C, F from the module) |
| HOME 1BEFh | syntax class 0Ah, a string expression |
| HOME 1FBBh | TEST-ROOM |
| EXROM 01D5h | stock SAVE-ETC after SESSION_SETUP's non-command exit |
| EXROM 1A45h | that exit, which F_HOOK copies |
| EXROM 1BF3h | STATUS_TO_REPORT: status − 1 in A → report |
| EXROM 2300h | SYNC_WRITE (the SYNC layer) |
| EXROM 23CDh | the SYNC layer's BIOS C_END |
| EXROM 227Fh | C_END's tail after its wait (C_END2 jumps here) |
| EXROM 1846h | the BIOS table: TX_A, RX_A, C_END, WF_NPH |
| EXROM 01C3h | function 86h's opening (READ_STATUS, then open stream FEh), which LOWER_LOOP reuses |
| EXROM 04F1h | open stream FEh through 0426h |
| EXROM 21E3h | the 86h handler and its loop at 21E6h |
| HOME 03FCh | the returning HOME→EXROM thunk |
| HOME 0A02h | the stock COPY's start, which a bare COPY resumes (H_COPY) |
| HOME 1545h | LIST's routine, which LIST, `LIST n` and `LIST #n` resume (H_LIST) |
| HOME 1E9Dh | RESTORE's routine after class 03h: FIND-INT2 first (H_RESTORE) |
| HOME 1C51h | USE-ZERO: 0 on the calculator stack at run time, nothing at the syntax pass (H_USE_ZERO) |
| EXROM 2000h | `JP` to the relocated BEEPER (G_BEEP calls it) |
| EXROM 2105h | `CALL S_MODE / CALL 042Fh / JP 1B72h`: where `tpi:sdcard` and `tpi:picopt` store TPMODE and say "0 OK"; TAPE_MODE ends here (MODE_SET_OK) |
| HOME 12BBh | MAKE-ROOM (OPEN # appends a record) |
| HOME 1750h | RECLAIM (CLOSE # removes it) |
| HOME 1230h | CHAN-OPEN; its `D OR E ≥ 80h` test sets the offset rule for records |
| HOME 140Fh | the OPEN/CLOSE # stream fetch: (5CCBh) = n |
| HOME 1461h | OPEN # storing DE in the STRMS entry after the 145Eh call |
| HOME 13A8h | CLOSE # resetting the STRMS entry after the 13A5h call |
| HOME 11EDh | `RST 10` output through CURCHL's record, HL restored after |

### TS-Pico 64: `--col64`

`python3 tools/build-rom.py --col64 --verify` builds `build/TSPICO-64.ROM`
(and `TSPICO-64-home.bin`, `TSPICO-64-exrom.bin`). `--col64` implies
`--megabank`, and the build is ROM 2.5's with four differences:

1. The module is assembled with `-DCOL64` as well: `RBASE` and `C64_BOOT`
   ([exrom-fdd.md](exrom-fdd.md#the-ts-pico-64-build--dcol64)).
2. `COL64_PATCHES` are applied after `PATCHES` and `MB_PATCHES`. A patch
   may give `jp=` a module symbol in place of `after`: the bytes are a `JP`
   to where the assembly put it.
3. `screen_check` runs as in every build, on the image as it then is, so
   the standard block is still checked against the source.
4. `screen_splice` then assembles `screen.asm` with `-DCOL64` and puts its
   1,255 bytes over HOME 0500h–09E6h
   ([home-screen.md](home-screen.md#the-64-column-block--dcol64)), and
   prints how many of them are unused.

| Bank | Address | Was | Now | Why |
|---|---|---|---|---|
| HOME | 0DDFh | `CALL 08A6h` | three `NOP` | The boot's CLS. The 64-column `CL_LINE` clears the second display file, 6000h–77FFh, which at this point is the machine stack and where the bank code is about to go. `C64_BOOT` clears the screen after the mode switch has moved them |
| HOME | 0DE7h | `LD DE,1117h / CALL 073Fh` | six `NOP` | Timex's copyright line, for the same reason. `C64_BOOT` prints it |
| HOME | 14B4h | `CE 65` (65CEh) | `8E FD` (FD8Eh) | The operand of H_TRAP's `LD (65CEh),HL` ([home.md](home.md#the-hooks-in-address-order)). The trap puts the bank stack pointer back when a report is raised inside the module; in this mode the pointer is 97C0h higher, and 65CEh is in the second display file. Unpatched, every such report drew two bytes on the screen (row 6, columns 29 and 31) and left the pointer four bytes lower. Found on a 2068, 2026-12-08, by `CAT "r:"` |
| HOME | 161Eh | `LD (HL),00h` | `LD (HL),04h` | The cursor. OUT-FLASH prints the K, L, C, E or G with FLASH 1 in ATTR_T and P_FLAG = 0; mode 6 has no attributes, so the image prints it with P_FLAG = 4, INVERSE 1 |
| HOME | 2254h | `LD C,21h` | `LD C,41h` | INPUT's left edge: the one place outside the block that sets a screen column itself |
| EXROM | 091Bh | `JP 099Ah` | `JP C64_BOOT` | The boot's last jump, after `CALL 096Ch` has set BASIC's pointers. NEW runs it too |
| EXROM | 09F1h | `CALL 6572h` | `CALL 0F8Ah` | The boot's return to HOME, through GOTO_BANK at its mode-0 address. After `C64_BOOT` the bank code is 97C0h higher and 6572h is in the second display file; 0F8Ah is Timex's own entry that picks the address by VIDMOD |
| EXROM | 1C49h | `LD HL,1C5Dh` | `JP 1C57h` | The TS-Pico's banner line, skipped at this point of the boot (it is printed before the mode switch). `C64_BOOT` prints it |
| EXROM | 1C79h | `" ROM v2.5   "` | `" 64 ROM v2.5"` | The banner reads "© 2026 TS-Pico 64 ROM v2.5" |

The image keeps ROM 2.5's version marker (25h): the firmware cannot tell it
from ROM 2.5, and does not need to, since the Pico's side of the protocol is
the same. CI builds it with `--verify`
([../firmware/boot.md](../firmware/boot.md#ci-buildyml)) and runs the
block's host test; it does not compare the image with a committed file,
because there is none.

What ran: `rom_screen_hosttest.py`'s 64-column, scroll and printer checks
([home-screen.md](home-screen.md#the-build-and-the-test)), and the image
in ZEsarUX with the firmware behind it, by hand-written scripts that are
not in the tree. On a 2068 with a v3 card, 2026-12-08, the image as first
built booted into 64 columns, printed and scrolled a 60-line program and
came back from `NEW`
([64-column-proposal.md](../../64-column-proposal.md#trying-ts-pico-64-on-a-2068));
the image with the faster scroll then ran there moving two lines at a time
(`SCROLL_BY` 2) and was timed; the image as committed, a line at a time,
booted there, loaded the timing program from the card and was timed (77 ms
a scrolled line against ROM 2.5's 57) and took a long edit line; the rest
of the checklist has not been run on it. On a v2 card the same image was loaded by the ROM
Loader the same day: it booted into 64 columns, the three memory checks
matched, `NEW` came back in the mode, the timing program gave the same
frame counts and 77 ms, and a long `LIST`, editing a line, an edit line
growing from two rows to three, `tpi:info`, `CAT` and `LOAD` worked.
`SAVE "r:test"` and `CAT "r:"` gave report J there, the second with two
stray marks on the screen: the marks were the error trap writing to 65CEh
(the 14B4h patch above, made since, run in ZEsarUX with the board's
model, and seen on the v2 card on 2026-12-09: `CAT "r:"` in the patched
image gave its report on a clean screen); the J is the v2 card's answer to every `r:`
command from a 2.5 ROM, since `TS/ramdisk.py` is in the v3 card's build
only: firmware 2.5.5 failed at the import and answered a bare J, which
ZEsarUX reproduces, marks and all, with its firmware host started without
the module; the firmware now answers "r: needs a v3 card"
([tspico-disk.md](../firmware/tspico-disk.md#rd_needs_v3quietfalse)), as
it did on that card. The card's own log was not read. The patched image
(crc32 28A4C0EB) then went into the v3 card's slot 6, under firmware
2.5.6: it booted into 64 columns, `CAT "r:"` listed the RAM disk and
`LOAD "r:nosuch"` gave report F on a clean screen. That `LOAD` does not
reach the trap (in ZEsarUX the unpatched image gives the same clean F);
a failing disk keyword does (`ERASE "r:nosuch"` there: the two marks and
a pointer 4 bytes lower in the unpatched image, neither in the patched
one), and `ERASE "r:nosuch"` and `CAT "r:zz*"` then passed on the v3 card,
as reported: the patch seen on both cards. `SAVE`, `LOAD` and `FORMAT`
on the RAM disk worked there as well, also as reported; the `r:` channels,
`COPY`, `MOVE` and `tpi:ram` have not been run in the image on a 2068.
Known gaps: PLOT, DRAW, CIRCLE
and SCREEN$ use the first display file only; COPY is unchanged; a dock
cartridge starts before `C64_BOOT`; the Pico's own listings are laid out
for 32 columns; and the EXROM's calls to fixed bank-code addresses on
paths the boot does not take (002Dh, 0953h, 0967h) were not looked at.

### `tools/romdiff.py`

Diffs pairs of images in `ROMs/` and prints the hunks (`--json OUT` also
writes them, as `docs/rom-analysis/hunks.json`): genuine → 1.1 HOME (242
bytes, 10 hunks), genuine → 1.1 EXROM chunk 0 (2326 bytes, 36 hunks), and
the two steps from 1.1 to the base image (15 EXROM bytes in 2 hunks, then
89 EXROM bytes in 4 hunks and 1 HOME byte). It checks each image's crc32
against `EXPECT_CRC` and says so when one differs. It stops at the base
image; the layers above it are checked by `rom_sync_hosttest.py` and
reported by `build-rom.py`'s hunk report and the hand-written build history
[ROM_CHANGES.md](../../ROM_CHANGES.md).

## Reading the listings

[`tools/romdisasm.sh`](../../../tools/romdisasm.sh) regenerates
`docs/rom-analysis/disasm/` with `z80dasm` (org 0 for every image, since
file offset = Z80 address):

| File | What |
|---|---|
| `tspico-22-exrom.labelled.asm` | **ROM 2.2's EXROM, labeled. The one this reference cites.** |
| `tspico-22-exrom-symbols.sym` | its labels, generated: the curated names of `docs/rom-analysis/tspico-exrom-symbols.sym`, plus every label of `tspico-sync.asm` (2300h) and `fddcmd.asm` (3000h) from a fresh sjasmplus assembly, EXROM addresses (0100h–3FFFh) only, less the `EQU`s a source marks `; HOME` (a HOME address is not an EXROM label; until #183 `H_EXPT_STR` named EXROM 1BEFh). Edit the sources, not this |
| `tspico-22-home.asm`, `.sym` | ROM 2.2's HOME, a raw sweep with `z80dasm`'s own `lXXXXh` labels |
| `tspico-11-exrom.labelled.asm`, `tspico-15w-exrom.labelled.asm` | 1.1's EXROM and an intermediate one on the way to the base image, labeled with the curated names |
| `tspico-11-exrom.asm`, `tspico-15w-exrom.asm`, `tspico-home.asm`, `genuine-2068-*.asm` (+ `.sym`) | raw sweeps |

How to use them:

- **Find an address** by its comment: every line ends with the address in
  lower-case hex and the bytes, `;1a54  cd 55 06`. In HOME,
  `grep -n ';0f12' tspico-22-home.asm`; an address in the middle of an
  instruction is not found, so try the bytes before it.
- **They are linear sweeps.** Text, tables and `FFh` filler disassemble as
  nonsense, and a sweep that starts inside an instruction stays out of
  step until it happens to resynchronize. Find a known label first and
  read from there. The hand-checked listings in the Markdown documents
  outrank the sweeps.
- **Status − 1.** The function chain reads the Pico's first byte, does
  `DEC A` (EXROM 228Ah), then compares: every `CP nn` there matches status
  `nn + 1`. `CP 85h` is function 86h. Likewise `STATUS_TO_REPORT` at
  1BF3h takes A = status − 1 ([exrom-chunk1.md](exrom-chunk1.md),
  [exrom-driver.md](exrom-driver.md)).
- **Labels.** The curated names (WAIT_PICO_READY, READ_STATUS,
  STATUS_TO_REPORT …) are inferred from what the code does, not Gustavo's;
  the names at 2300h and 3000h are the sources' own. To improve the regions
  inherited from 1.1, add a name to `docs/rom-analysis/tspico-exrom-symbols.sym` and
  rerun the script (it needs sjasmplus as well as z80dasm for the ROM 2.2
  listings).

## The analysis documents

[`docs/rom-analysis/`](../../rom-analysis/README.md) holds the
reverse-engineering behind these chapters. Where the ROM and a document
disagree, the ROM wins; the documents flag disagreements rather than
smooth them over.

| Document | Read it for |
|---|---|
| [README.md](../../rom-analysis/README.md) | the images and their checksums, the main findings, the caveats |
| [MEMORY_MAP.md](../../rom-analysis/MEMORY_MAP.md) | layout, banking, the thunks, the proof that the EXROM is 16K |
| [PROTOCOL_FROM_ROM.md](../../rom-analysis/PROTOCOL_FROM_ROM.md) | the wire protocol as the ROM implements it: the ready-wait and its ~19.9 s, status − 1, reports, the function chain, the pre-header, the system variables |
| [SYMBOLS.md](../../rom-analysis/SYMBOLS.md) | an address → name index for both ROMs |
| [DIFF_HOME_vs_STOCK.md](../../rom-analysis/DIFF_HOME_vs_STOCK.md), [DIFF_EXROM_vs_STOCK.md](../../rom-analysis/DIFF_EXROM_vs_STOCK.md) | what v1.1 changed from the genuine ROMs |
| [DIFF_V11_vs_V15W.md](../../rom-analysis/DIFF_V11_vs_V15W.md) | the 15-byte fix to 1.1's Y/N loop that the base image carries |
| [REVIEW_ROM_V17_SAVE_BREAK.md](../../rom-analysis/REVIEW_ROM_V17_SAVE_BREAK.md) | the base image's BREAK at the SAVE prompt |
| [BREAK_AND_ABORT.md](../../rom-analysis/BREAK_AND_ABORT.md) | what BREAK does, and what 1.1 never told the Pico |
| [ERROR_TRAPPING.md](../../rom-analysis/ERROR_TRAPPING.md) | how ON ERR reports a code; the 2068's keyword tokens |
| [PATCH_ZX48_HANDSHAKE.md](../../rom-analysis/PATCH_ZX48_HANDSHAKE.md) | the ZX build input, `ROMs/TSPICO-ZX48-V2.BIN` |
| [`hunks.json`](../../rom-analysis/hunks.json) | `romdiff.py`'s output |

Those documents describe 1.1; where ROM 2.2 changed something (the dead
`CP 86h`, now function 88h; the BIOS C_END), the chapters here say so.
[ROM_CHANGES.md](../../ROM_CHANGES.md), the build history, is the account
of the layers and of ZX v4.

## Where comments and the code disagree

None known: #181 and #182 brought the build scripts' comments and
`docs/rom-analysis/README.md`'s list of port sites into line.
