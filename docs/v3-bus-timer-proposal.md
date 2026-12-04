# The v3 card as a 2068 bus timer (proposal)

Status: proposal, 2026-11-30. Nothing is built yet. Nothing here has been
tried on hardware. What comes from the code, the schematics or Charlie
Day's results says so; the rest is marked as inferred or unverified.

This is a separate firmware for the v3 card that turns it into a timer for
the 2068's bus. It serves nothing and drives nothing: it lets the 2068 run
its own ROM, EXROM and RAM, and records when every memory and I/O cycle
happens, measured from the frame interrupt. A PicoCart in the dock supplies
a real cartridge for the DOCK cases.

## Why

Charlie Day is writing a TS2068 simulator (TS2068 Hardware Lab), and
needs the stock machine's timing. On 2026-11-28 he ran the Q10 probe from
ts2068-p4 (`test/basic/q10probe.tap`) and a paging probe of his own on two
stock 2068s, and read the counts off the screen. His results:

- **EXROM and empty DOCK paged into $4000 are contended, the same as HOME
  RAM.** Both machines gave the R40 row for EXR and DCK. That contradicts
  ts2068-p4's PLAN.md §3 ("RAM from the DOCK or any other bank does not go
  through the SCLD"), its machine module's fix of Fuse, and the model's
  numbers in its docs/NOTES.md, which have 0 lost for both.
- HOME RAM contention matches the `6,5,4,3,2,1,0,0` rows within 1 count.
- Port FBh behaves like FEh, FFh and F4h. The model's 40FB row didn't
  appear.
- Frame length agrees with 58,688 T-states. No snow.

And what his method can't show, from his own list:

1. **Where contention starts.** Loop counts average over many positions,
   so they can't place the first contended T-state in a line or a frame.
2. **A real cartridge.** An empty dock reads floating bus (B6h, F7h, and
   changing), which made his read-back check fail on one run.
3. **Port writes, ports F5h and F6h, and an interrupt arriving during DI.**

A timer on the bus answers 1 and 3 directly, and the PicoCart answers 2.
The same captures settle ts2068-p4's open Q10 parts (b) to (d): which SCLD
activity stops the Z80 clock and at which T-states, whether I/O is
contended, and whether refresh and other no-MREQ cycles stall too.

## What the v3 card can see

From the v3 GPIO map (tspico-hardware `docs/v3-architecture.md` §7) and
[tspico_v3_pins.h](../src/boards/TSPICO_V3/tspico_v3_pins.h):

| GPIO | Signal | What it tells the timer |
|---|---|---|
| 13, 14 | A14, A15 | for memory: which 16K (so $4000–$7FFF vs $8000 up); for I/O: bits 6 and 7 of the port's high byte, so 40xxh vs 80xxh |
| 15, 16 | /MREQ·/RD, /MREQ·/WR | every memory read and write |
| 17, 18 | /IORQ·/RD, /IORQ·/WR | every IN and OUT |
| 19, 20 | /ROSCS, /EXROM | whether a read went to the DOCK or the EXROM |
| 21 | /INT | the frame interrupt: time zero |

GP13–GP21 are nine contiguous pins, and none of them needs the address
buffers (U1, U2) or the data buffer (U3) turned on. So the card can record
all of them while every buffer stays off and the 2068's bus is untouched.

What it can't see:

- **The CPU clock.** It isn't routed to the card. T-states are worked out
  from strobe timing (see "From nanoseconds to T-states"). A bodge wire
  from the edge connector's clock to a spare GPIO (GP26–28 are free) would
  give the clock edges directly, if that turns out to be needed.
- **The low address byte and the data.** Reading them means sequencing
  U1/U2 onto MD as `tsbus`'s `addr_read` does, and on a read U3's
  direction points at the Z80, so read data is never visible. The timer
  doesn't need either: the probes are known code, so which port or address
  a cycle is comes from the program, and A14/A15 and /ROSCS/EXROM check it.
- **/M1 and interrupt acknowledge.** The acknowledge is /IORQ with /M1 and
  neither /RD nor /WR, so it doesn't reach the OR gates' outputs. What
  follows it (two stack writes, then a fetch) does *(inferred)*.

## Why a separate firmware

The timer can't live inside the normal MicroPython firmware:

- **PIO0 and PIO1 are full.** `serve` and `io_drive` are in PIO0;
  `addr_read`, `mem_write`, `io_snoop` and `sm_en` take PIO1's four state
  machines ([tsbus.md](reference/firmware/tsbus.md)).
- **PIO2 can't see GP13–GP15.** Its GPIO base is 16 (it's how `iord_watch`
  reaches GP17), so A14, A15 and /MEMRD are out of its reach.
- **The normal firmware isn't passive.** It serves the HOME ROM and EXROM
  and asserts /BE for them, so the 2068 would not be running its own
  chips. Contention is the SCLD's business whoever answers *(inferred)*, but
  Charlie's question is about a stock machine, and this way there's
  nothing to argue about.

So it's a small pico-sdk C program, flashed as its own UF2, with all three
PIO blocks free. Afterwards the normal firmware goes back on.

## How it works

### Start-up

The same safe state as `tspico_v3_safe_init()`
([board-v3.md](reference/firmware/board-v3.md)): GP8–GP10 high (all three
buffers off), BE_REQ and WAIT_REQ low (no /BE, no /WAIT), MD inputs with no
pulls, the expander's BUSRQ and NMI requests off. Then RESET_HOLD (GP29)
driven low, to let the 2068 run. Nothing else is ever driven toward the
2068.

### Capture

A PIO state machine watches GP13–GP21 and pushes the nine-bit state
whenever it changes; core 1, running from SRAM, takes each word from the RX
FIFO and stamps it with the core's cycle counter (DWT `CYCCNT`, 4 ns at
250 MHz). Each record is one 32-bit word: the nine pins and a 23-bit
delta from the record before (23 bits at 4 ns is 33 ms, two frames).

Capture starts at a falling edge of /INT and runs for a set number of
frames. A Z80 makes roughly 17,000 machine cycles a frame, each two
strobe edges, so a frame is about 34,000 records, 136 KB *(computed)*. Two
or three frames fit in SRAM with the rest of the program. The buffer is in
SRAM only: no DMA touches PSRAM, as in the normal firmware.

Then the program sends the records over USB CDC, and a host script,
`decode.py`, turns them into tables.

The precision to beat is a T-state, about 283 ns at 3.528 MHz. The PIO's
change loop takes two or three cycles (8–12 ns) and core 1's polling a
few more, so the stamp's jitter should be tens of nanoseconds
*(inferred)*. Phase 1 measures it. If it's too large, the fallback is to
count inside the PIO: a counting state machine started in step with the
watcher, and the stamp taken from the count.

### From nanoseconds to T-states

The Z80's strobes fall at fixed points in its clock cycle, so the time
between two read strobes is a whole number of T-states, and contention
(the SCLD stopping the clock) adds whole T-states *(inferred)*. `decode.py`
divides each gap by the clock period and rounds:

- **Runs of NOPs in uncontended RAM calibrate it.** Every gap is 4 T, so
  their spread is the jitter and their mean is the clock.
- **Residues far from a whole number are a finding**, not noise: they
  would mean the clock is stretched by part of a cycle. Then the bodge
  wire is worth fitting.
- **Each cycle's T-state in the frame** is the sum of the gaps since /INT.
  The contention pattern is then the extra T-states, cycle by cycle,
  against the frame position.

## The tests

Each is a short Z80 probe loaded from tape, run on a stock 2068 with the
v3 in the expansion slot. Charlie's probes run under the timer too, so his
counts and the timer's can be compared on the same run.

1. **Frame.** /INT's period and width, idle in BASIC. Checks 58,688
   T-states and the calibration.
2. **HOME contention map.** A NOP sled in HOME RAM at $4000 for one
   frame (every fetch contended), and code at $8000 reading $4000 in a
   loop (only the data read contended). Gives the delay at every T-state of
   the frame: where each line's contention starts and ends, the pattern
   within it, and where the border and retrace are free.
3. **Writes.** The same with `LD (4000h),A`, and with an `LD` that writes
   to $8000 as the control.
4. **EXROM and DOCK paged into $4000.** Tests 2 and 3 with F4h set and
   FFh bit 7 selecting EXROM or DOCK; empty dock first, then the PicoCart
   (below). This is the result that contradicts PLAN.md. The timer shows
   directly whether these reads are delayed, by how much and where.
5. **Ports.** IN and OUT on FBh, FEh, FFh, F4h, F5h and F6h, each with
   high byte 40h and 80h, at known frame positions. Gives the I/O
   contention per port and per high byte, writes included.
6. **No-MREQ cycles.** Instructions with internal cycles (`INC HL`, `EX
   (SP),HL`, `LDIR` into $4000) during the display. Whether the gaps grow
   only at memory accesses or also on cycles with no strobe: Q10 (d).
7. **Interrupt during DI.** A `DI` loop across the /INT edge, then `EI`
   at measured points while /INT is low and after it rises. When the stack
   writes and the fetch from 0038h come, if at all, shows whether a late
   EI still catches the interrupt.

### The PicoCart

The PicoCart answers every dock chunk, has RAM chunks, and drives D0–D7
only on dock reads ([dock-cartridge-proposal.md](dock-cartridge-proposal.md),
"The 2068 PicoCart"). With it in the dock, test 4 runs against a real
cartridge: ROM with known bytes for the read-back check, and RAM for
dock writes. It's a passive bystander to the timer: neither drives a line
the other uses.

It isn't the timer itself. It has no /INT to anchor to (not wired), it
sees only dock-side cycles, and it would need firmware of ours in place of
its designer's.

## Phases

1. **The spike.** The firmware's start-up, the capture loop and the USB
   dump; `decode.py`'s calibration. Done when test 1 gives 58,688 T-states
   and a NOP sled in $8000 gives every gap as 4 T, with the jitter known.
2. **HOME.** Tests 2, 3 and 6. Done when the map is reproducible from run
   to run and agrees with Charlie's R40/R7F/W5A counts when summed over his
   loop.
3. **EXROM and DOCK.** Test 4, empty dock and PicoCart.
4. **Ports and interrupts.** Tests 5 and 7.
5. **The write-up.** The tables as CSV and a short report for Charlie, the
   probes' sources and the firmware in `tools/bus-timer/`. If the DOCK and
   EXROM result holds, a note for ts2068-p4's PLAN.md §3 and its machine
   module.

Each phase on two 2068s where possible. One of the bench machines is known
faulty (it crashed Sinistar on v2.2 and v3); a second known-good machine,
or Charlie's, should repeat phase 2 at least.

## What this doesn't cover

- **Machine 2's wrong EXROM bytes** (F3 B8 F6 for F3 18 46 at $4000, the
  same at $C000 read correctly). The timer can't see read data. It can
  confirm those reads were EXROM cycles and when they happened, which
  narrows it to the chip or its timing on that machine *(inferred)*.
- **Other 2068 revisions and PAL machines.** Only the US 2068s on hand.
- **The SCLD's internals.** The timer measures what the Z80 sees, not why.

## Risks and open questions

- **Stamp jitter.** Core 1's polling may be worse than expected; the
  PIO-counter fallback is described above. Phase 1 decides.
- **Partial-cycle stretching.** If the SCLD stretches the clock by less
  than a T-state, rounding hides it; the residues show it, and then the
  clock needs its own wire.
- **The buffers' delays.** The strobes come through a 74LVC32 and a
  74LVC245, a few nanoseconds each. They're the same for every edge, so
  they cancel in gaps *(inferred)*.
- **Going back to the normal firmware.** The timer is a UF2 that writes
  only its own sectors, so MicroPython's filesystem should survive
  *(unverified)*. Back up `/` first anyway, as for any firmware swap.
- **Loading the probes.** From a laptop into EAR, as Charlie did. The v3's
  TAPE_OUT reaches EAR too, so the timer could play a TAP sent over USB
  later; not in the first phases.

## What already exists

- `tsbus`'s `TSBUS_DIAG` build and `src/test/st254` measure the card's own
  IN path timing, not the 2068's; the PIO and core 1 patterns carry over.
- tspico-hardware's bring-up firmware (`firmware/bringup/`) is a pico-sdk
  C program for the same board, with `board_safe_init()`: the starting
  point for the timer's build.
- ts2068-p4's `test/basic/q10probe.tap` and `dockhome.asm`, and Charlie's
  paging probe (he offered its source).
