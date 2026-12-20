# TS/tspico.py (part 2) — who owns the bus

Source: [`src/TS/tspico.py`](../../../src/TS/tspico.py), lines 710–1497
(the handover, the command I/O helpers, the SD card's state, the LED),
3093–3161 (`SD_CALL` and the no-card gate) and 4487–4519 (the channel
replies).

GPIO 2, 3 and 4 are two things at once: bits D0–D2 of the 2068's data bus
(through the U6 buffer) and the SD card's SPI clock, MOSI and MISO. Only one
of them can have the pins at a time. This part of the file is the code that
hands them over, and everything that has to know which side has them: the
helpers that put command output into the bus state machine's TX FIFO
without ever blocking, the record of which SD card is in (if any), and what
a command answers when it needs a card and there is none. The state these
functions read and write — `MQ`, `sd_active`, `TSP.sd_present`, `TSP.sd_cid`
and the rest — is documented once, in [tspico-state.md](tspico-state.md);
this chapter says what the functions do with it. The PIO programs are in
[pio.md](pio.md) (`TS_IO_DUAL`, `NULL_SM`), the low-level FIFO primitives
(`MQX`, `MQ_STATUS`, `TX_ROOM`, `STREAM_DMA`, `RX_WORD`) in
[tspico_io.md](tspico_io.md), the SD driver in [sdcard.md](sdcard.md), and
the operation end to end in [the SD handover flow](../flows/sd-handover.md).

Three words used throughout. **MQ** is the bus state machine, PIO0 state
machine 0, and the module global that holds it. The **Y register** is what
the Z80 reads on port 0Fh: `0xFF` READY and IDLE, `0xF7` READY with a
transaction open ("mid"), `0xFB` READY + IDLE with RECOVERED low, `0` BUSY;
the PIO drops it to `0` by itself after every Z80 OUT
([PROTOCOL.md §3](../../PROTOCOL.md#3-the-status-byte)). The **pre-load**
is the one `0x01` that waits in TX between transactions for the ROM to read
with no wait straight after its pre-header
([PROTOCOL.md §4.2](../../PROTOCOL.md#42-the-pre-load-byte)).

## Map

| Symbol | Line | Role |
|---|---|---|
| `DEACTIVATE_SD()` | 725 | unmount `/sd`, CS high, clamp GPIO 2–4 low |
| `ACTIVATE_MQ()` | 786 | rebuild `TS_IO_DUAL` on state machine 0: TX empty, Y BUSY |
| `MQ_READY()` | 853 | Y = READY + IDLE |
| `CmdAbort` | 901 | the exception that ends a command whose Z80 has gone |
| `CMD_PUT(b)` | 918 | one byte into TX, waiting (bounded, listening) for room |
| `CMD_SEND(buf, ready)` | 928 | a page into TX: by DMA, or what fits in TX, READY, the rest |
| `CmdOut` | 956 | a page built in RAM, sent with `CMD_SEND` |
| `CmdOut.__init__(self)` | 966 | an empty page |
| `CmdOut.__call__(self, x)` | 969 | append a byte or a string |
| `CmdOut.send(self, ready=True)` | 975 | send what was built; READY |
| `CMD_KEY()` | 984 | the Z80's key at a prompt; BREAK raises |
| `KEY_UP(ch)` | 995 | a key in upper case |
| `CMD_DRAIN()` | 1001 | wait until the Z80 has read TX; BREAK raises |
| `PRELOAD_READ(ms=100)` | 1013 | wait for the Z80 to read the pre-load before a rebuild |
| `CMD_RX_FLUSH()` | 1025 | empty RX before a key wait; a 0Fh write raises |
| `CMD_FLUSH()` | 1040 | empty both FIFOs after a `CmdAbort` |
| `MQ_BUSY()` | 1055 | Y = BUSY |
| `ACTIVATE_SD(tries=None)` | 1105 | the detect switch (v3), park the MQ, U6 off, mount the card (retried), note the card |
| `SD_MOUNT_FAILED(attempt, err)` | 1188 | log the failure, `sd_present` False, raise `OSError(19)` |
| `SAVE_MOUNT()` | 1214 | `tspico_io.SD_MOUNT`: the SAVE writes' mount |
| `SD_NOTE_CARD(cid)` | 1234 | record the card; a returned or different card → `SD_REVALIDATE` |
| `SD_REVALIDATE(changed)` | 1266 | repair the state that belonged to the old card |
| `CARD_LABEL()` | 1313 | the card's label, `""` if it can't be read |
| `LISTING_SIG(entries)` | 1325 | a folder listing's fingerprint, in any order |
| `LISTING_FRESHEN()` | 1345 | re-read the folder if the card's copy changed |
| `LISTING_CHECK()` | 1365 | mount, `LISTING_FRESHEN`, hand back |
| `REFRESH_LISTING()` | 1382 | re-read the folder after a ZX48 SAVE |
| `REMOUNT_STALE()` | 1403 | mount again the TAP a ZX48 SAVE replaced |
| `REMOUNT_FOR_LOAD()` | 1433 | `REMOUNT_STALE` at a 2068 LOAD's pre-header, the pre-load kept |
| `SD_PROBE(tries=None)` | 1446 | is there a card? mount, unmount, hand back |
| `BLINK_ERROR()` | 1462 | ten 0.1 s LED toggles |
| `BLINK_LED(pause)` | 1477 | the boot blink on core1 |
| `SD_CALL(fn, *args)` | 3093 | run `fn` with the card, always hand back; errors → (message, status) |
| `SD_NEEDED(load_cmd, cmd_word, cmd_exec, SA_funct, stream=None)` | 3129 | does this command need the card? |
| `NO_CARD_REPLY(cmd_word)` | 3147 | the answer when it does and there is none |
| `REFRESH_IF(*dirs)` | 3156 | re-list the current folder if a disk command touched it |
| `CH_READY()` | 4487 | READY without IDLE, for the channel driver |
| `CH_REPLY(st)` | 4500 | a bare status, never a message |
| `CH_CALL(fn, *args)` | 4510 | a channel operation under `SD_CALL`; `ChannelError` → its report |

Between `MQ_BUSY` (1055) and `SD_TRY_MS` (1102) the file keeps a comment
block listing three single-port helpers that are gone (`WAIT_TX_RECEIVED`,
`EMPTY_TX_FIFO`, `EMPTY_RX_FIFO`) and where their call sites went; the
module variables of this range (`_CMD_ECHO`, `CMD_STALL_MS`, `KEY_WAIT_MS`,
`SD_TRY_MS`, `SD_FREE`, `SD_QUIET`, `CHANNELS`, `CH_STATUS`) have their
entries in [tspico-state.md](tspico-state.md).

## The bus and how it changes hands

The pins, as the code drives them ([hardware.md](../hardware.md) has the
full table):

- **GPIO 2–9** are the Z80's D0–D7 through U6; `TS_IO_DUAL` uses them as
  its `out`/`in` pins. GPIO 2–4 are also `SPI(0)`'s SCK, MOSI and MISO.
- **GPIO 12** enables U6, active low. `TS_IO_DUAL` drives it by side-set,
  low only for the length of a Z80 cycle on ports 0Eh/0Fh; outside a cycle,
  and whenever the card has the pins, it is high and the Pico is off the
  2068's bus.
- **GPIO 28** is the card's chip select (U3_CS), high when idle.

There are two states, and the global `sd_active` says which one the board
is in:

| | `MQ` is | GPIO 2–4 | GPIO 12 | Y | Made by |
|---|---|---|---|---|---|
| MQ (the normal state) | `TS_IO_DUAL`, 30 MHz, running | the PIO's | the PIO's side-set | as Python and the PIO set it | `ACTIVATE_MQ` |
| SD | `NULL_SM`, 15 MHz, stopped | `SPI(0)` | GPIO output, high | none: the program is gone, the Z80 reads whatever the parked bus gives *(inferred: U6 is off, so not the Pico)* | `ACTIVATE_SD` |

Every SD access goes MQ → SD → MQ with the same three calls:

```python
ACTIVATE_SD()      # park the MQ, U6 off, mount
...                # work on /sd
DEACTIVATE_SD()    # unmount, CS high, clamp GPIO 2-4 low
ACTIVATE_MQ()      # TS_IO_DUAL back on state machine 0; TX empty, Y BUSY
```

`SD_CALL`, `SD_PROBE`, `LISTING_CHECK` and `REFRESH_LISTING` wrap the
pattern with the last two in a `finally`; handlers that need the card for
longer write it out themselves, and `FAIL_CMD`
([tspico-dispatch.md](tspico-dispatch.md)) does the last two for any handler
that raised while `sd_active` was `True`.

What the Z80 sees meanwhile: it has sent a pre-header and is polling port
0Fh for READY, for up to ~19.9 s before it gives Report J
(`WAIT_PICO_READY`, [../rom/exrom-driver.md](../rom/exrom-driver.md)). An SD
access is a few hundred milliseconds (a mount ~0.1–0.3 s, the comments say),
so the Z80 is simply kept waiting. Three things follow, and each was a bug
before it was a rule:

1. **Rebuilding the state machine empties its FIFOs.** A pre-load still in
   TX is lost. Before a rebuild the caller waits for it to be read
   (`PRELOAD_READ`) and puts it back if it was not.
2. **Y must be BUSY when the program comes back, and stay BUSY until the
   reply is in TX.** Otherwise the Z80, which has been polling all along,
   reads an empty TX as `00` and reports J (`ACTIVATE_MQ`).
3. **Nothing may be put into a parked state machine.** It never reaches the
   Z80, and after four words `put()` blocks for good
   ([pio.md](pio.md#null_sm)).

## `DEACTIVATE_SD()`

Ends SD access and leaves the shared pins in a known state for
`ACTIVATE_MQ`, which must follow at once.

1. `os.umount("/sd")`; an exception (nothing mounted) is ignored with a
   `TLM` line, so it is safe to call whether or not a mount succeeded.
   Then `SD_DEV = None`: the driver goes with the mount. `ACTIVATE_SD`
   makes a new one for every mount, and the old one, kept between
   commands with its small buffers, sat wherever that mount had put it,
   splitting the free memory after a big listing (heap map, 2026-11-07,
   #384). Its readers (`CARD_LABEL`, `DISK_LABEL_WORK`) run only while
   mounted.
2. `board.sd_release_bus()` ([board.md](board.md)). On v2: GPIO 28 (U3_CS)
   to an output, pulled up, driven `1`, so the card is deselected; then
   GPIO 2, 3 and 4 to outputs driven `0`.

Why it exists: in the single-port firmware this teardown was inline at the
top of `ACTIVATE_MQ`, as a loop `while True: try: os.umount; except: break`
that cost about 10 ms on every call that had no mount to undo (the comment
at 710–724). The dual-port rewrite split it out so the boot path and the
SAVE branch can call `ACTIVATE_MQ` on its own, and so the order is fixed:
callers must call `DEACTIVATE_SD()` first, then `ACTIVATE_MQ()`.

The clamp. It is not the fix for the original Report D, a floating D6: D6
is GPIO 8, which this never touched, and since #61 U6 keeps the 2068 off
GPIO 2–4 during SD use anyway. The comments above the function, in its
body and at the boot call site all say so; until #181 the first and the
last called it the fix. It is kept as harmless; whether it is needed at
all is an open question for a scope (audit §4,
[AUDIT-2026-09-30.md](../../AUDIT-2026-09-30.md)).

Takes nothing, returns `None`. Touches the mount table and GPIO 2–4, 28.
Callers: every SD access (the call list in the map of
[tspico-dispatch.md](tspico-dispatch.md), the handlers in
[tspico-files.md](tspico-files.md), [tspico-commands.md](tspico-commands.md)
and [tspico-disk.md](tspico-disk.md)), the boot sequence in `TS2068_IO`, and
`FAIL_CMD`. ZX48 mode has its own pair in `tspico_io`, `ENA_SD` and
`ENA_MQ_DUAL` ([tspico_io.md](tspico_io.md)), which follow the same order.

Beware: it does not touch GPIO 12 or `sd_active`. U6 stays off (as
`ACTIVATE_SD` left it) until `ACTIVATE_MQ` gives the pin back to the PIO,
and `sd_active` stays `True` until then — which is how `FAIL_CMD` knows to
finish the handover if a handler raised in between.

## `ACTIVATE_MQ()`

Gives the bus back to the Z80: builds `TS_IO_DUAL` on state machine 0,
starts it, and sets Y BUSY. Leaves TX empty and does **not** say READY.

1. `sd_active = False`.
2. `MQ = board.make_mq()` ([board.md](board.md)). On v2:
   `StateMachine(0, TS_IO_DUAL, freq=30_000_000, out_base=Pin(2, Pin.OUT),
   in_base=Pin(2, Pin.IN), jmp_pin=Pin(11), sideset_base=Pin(12, Pin.OUT))`,
   not started. A new object on the same hardware state machine: the program is loaded, the FIFOs are cleared, and the pins
   named go back to the PIO — GPIO 2–9 as data, GPIO 11 (R/W, [hardware.md](../hardware.md)) as the jump pin, GPIO 12 (U6) as the
   side-set pin.
3. `MQ_BUSY()`: `set(y, 0)`, executed on the stopped state machine.
4. `MQ.active(1)`.

Why each choice (the comment at 751–785 lists five changes from the
single-port version; DUAL_PORT_DEVELOPMENT.md tells the story):

- **`TS_IO_DUAL`, not `TS_IO`**: port 0Fh is answered from Y, port 0Eh from
  TX, so status no longer competes with data in one FIFO.
- **30 MHz, not 15**: the dual-port decode adds about seven instructions to
  the read path. The comment calls 30 MHz conservative: a PIO state
  machine can run at the full system clock, and `ROM`/`BANK` run at
  150 MHz on the 270 MHz CPU ([pio.md](pio.md)). (Until #181 it said "up
  to half the CPU clock".)
- **Y BUSY, not READY.** The first dual-port version set Y READY here.
  Between that and the caller's first `put()`, the Z80 — which had been
  polling 0Fh through the whole SD access — saw READY, read 0Eh, found TX
  empty and got `00`: Report J. Handlers that answer at once never lost the
  race; handlers that did SD work first (`tpi:md`, `tpi:rm`, `MOUNT_FILE`,
  `NEW_TAP`, `GETHELP`) lost it reliably. The contract now is: `ACTIVATE_MQ`,
  then the reply into TX, then `MQ_READY` (the `SEND_MSG` family does the
  last two).
- **`MQ_BUSY()` explicitly, before the start.** A new `StateMachine` does
  not clear Y: it keeps whatever the last program on state machine 0 left
  there, so "Y is BUSY" was never guaranteed; a READY left over would let
  the Z80 read an empty TX as `00`. The explicit `set(y, 0)` was added by
  the 2026-09-30 audit (§4). Until #171 it came after `MQ.active(1)`, so for
  ~18 µs the old Y showed. An `exec` runs on a stopped state machine, so it
  now comes first and there is no window. Both facts were checked on a Pico
  (PIO0 SM 3, a free one): a fresh `StateMachine` kept a Y of 21, and both
  `exec` and a direct `INSTR` write (`MQX`'s way) on the stopped machine set
  it.
- **No pre-load.** `ACTIVATE_MQ` runs at boot and in the middle of
  commands. Mid-command, the next thing the caller does is put its own
  status into TX; a pre-load added here would leave two `0x01`s, the Z80
  would read one, and the other would sit in TX to be misread later — the
  orphan-byte family of bugs, "Bug 1" in
  [DUAL_PORT_DEVELOPMENT.md §8](../../DUAL_PORT_DEVELOPMENT.md#8-the-three-latent-bugs-we-discovered-post-migration).
  The boot pre-load is staged once, by `TS2068_IO`.

Takes nothing, returns `None`. Writes `MQ` and `sd_active`. Called after every SD access in this
file (two dozen sites), and at boot by `TS2068_IO` (8632) after the first
card check. `tspico_io` never calls it; its comments name it because the
dispatcher's call is what ends a SAVE or LOAD there, and ZX48 mode uses
`ENA_MQ_DUAL` instead.

Beware:

- Anything in TX before the call is gone. See `PRELOAD_READ`.
- The `MQ` object is new. Code holding the old one (a local, a tuple
  element) is talking to nothing; the functions in `tspico_io` take `MQ` as
  a parameter and hand it back in their return tuples for this reason
  ([tspico-state.md](tspico-state.md#mq)).

## `MQ_READY()`

Says READY: `MQX(MQ, "mov(y, invert(null))")`, Y = `0xFFFFFFFF`, which the
Z80 reads on 0Fh as `FFh` — READY (bit 6) and IDLE (bit 3) both set. Its
twin with IDLE clear is `CH_READY`; with RECOVERED low, `MQ_STATUS(MQ,
"recovered")` in [tspico_io.md](tspico_io.md#mq_statusmq-st).

The contract it implements (the docstring, and
[DEVELOPER_GUIDE.md §7](../../DEVELOPER_GUIDE.md#7-the-pio--micropython-ready-contract)):
the PIO drops Y to 0 after every Z80 write to 0Eh or 0Fh (issue #14), so
after any OUT the Z80 waits; Python calls `MQ_READY()` once the reply is in
TX, or once it expects no more input, and only then. Data in TX first, then
READY. In the single-port firmware "ready" was a `0x40` byte written into
TX, interleaved with the data; every `wrt(0x40)` of that code became a call
of this function.

Why `invert(null)` and not `~null`: the tilde form does not parse through
`sm.exec()` at run time on MicroPython 1.20, confirmed at the REPL, nor on
1.29, where `rp2`'s `null` is a plain number.

No logging and no `TLM`, deliberately: it runs on receive paths where a
`print()` (1–10 ms) is long enough for the 4-deep RX FIFO to overflow
(the comment at 849–851).

Callers: the docstring's list (the `PROCESS_CMD` tail, the SAVE path's
final status, `SEND_MSG`/`SEND_MSG2`/`SEND_MSG_PROMPT_YN`, `ListMenu`,
`ZX48_IO`'s echo, `extcmd` handlers that return data) is still right, plus
`CMD_SEND` and `CmdOut.send` (when no DMA channel says it for them),
`FAIL_CMD`, and `STREAM_DMA` as the callable `CMD_SEND` hands it.

## Command I/O that never blocks

Everything a command prints, and every key it waits for, goes through the
helpers in this section (issue #51, stage 4; the comment at 883–900).

Before them, command output used `MQ.put()`, which blocks for good once the
4-deep TX FIFO is full and the Z80 has stopped reading — and no watchdog
covers commands. The ROM's BREAK at a "Scroll? (Y/n)" prompt or a menu
key wait arrives as a port-0Fh write (word `0x103`); `MQ.get()` handed it
back as a key, `SEND_MSG2` took it for "next page" and wrote the erase and
the next page into a TX nobody read. The Pico hung until reset.

The contract now:

- **Bytes** go through `CMD_PUT` (one at a time) or `CMD_SEND`/`CmdOut`
  (a page). When TX is full they wait in `TX_ROOM`, bounded by
  `CMD_STALL_MS`, listening to RX.
- **Keys** come through `CMD_KEY`, bounded by `KEY_WAIT_MS`. Before a key
  wait, `CMD_RX_FLUSH` empties RX; after a page, `CMD_DRAIN` waits until
  the Z80 has read it.
- **A 0Fh write** (BREAK, or the next command's SYNC after a 2068 reset)
  or **a Z80 that stopped reading** raises `CmdAbort` from any of them.
- **`PROCESS_CMD` catches it** ([tspico-dispatch.md](tspico-dispatch.md),
  8309): `CMD_FLUSH` empties both FIFOs, the log says which of the two it
  was, and the tail stages the one pre-load and says READY + IDLE — or
  RECOVERED when the Z80 went silent. READY + IDLE is what the ROM's
  `BRK_ABORT` waits for before it gives Report D
  ([../rom/exrom-sync.md](../rom/exrom-sync.md)).

[`cmd_io_hosttest.py`](../../../src/test/cmd_io_hosttest.py) runs the
production `PROCESS_CMD`, `SEND_MSG` and `SEND_MSG2` against a simulated
Z80 and PIO with 4-deep FIFOs and fails on any `put()` into a full TX. It
pins a short command and a multi-page listing ending with TX = `[01]`, RX
empty, Y `FF`; BREAK at a "Scroll?" prompt stopping the handler at once;
a Z80 that stops reading mid-listing ending in RECOVERED; and BREAK or SYNC
during the command body going straight back to idle.

### `CmdAbort`

`class CmdAbort(BaseException)`, no body. `args[0]` is why, in `TX_ROOM`'s
codes: `1` a port-0Fh write (BREAK or SYNC), `3` the Z80 stopped reading
(TX stayed full, or no key came, for the limit).

Raised by `CMD_PUT`, `CMD_SEND`, `CMD_KEY`, `CMD_DRAIN` and
`CMD_RX_FLUSH` here, and directly by `CH_READ` (4806) and `BLKRCV` (5470)
when their own `STREAM_DMA`/`TX_ROOM` calls report a non-zero code. Caught
by `PROCESS_CMD` (8309), which records the code in `cmd_abort` for its tail.

Why a `BaseException`: so that a handler's `except Exception:` cannot
swallow it and carry on writing to a Z80 that has gone. Handlers are full
of `except Exception` (card errors, bad arguments); `GETLOG` relies on
this (its comment at 6267–6276: `SEND_MSG2` runs outside its `try`, so a
BREAK at the "Scroll?" prompt passes straight through), and so does
`TS2068_IO`'s outer loop (8737), which lets BaseExceptions — Ctrl-C from
the host, `CmdAbort` — pass. `extcmd.py`'s header (line 21) tells external
command writers never to catch it ([extcmd.md](extcmd.md)).

Beware: catching `BaseException` (or a bare `except:`) inside a handler
defeats it. A `CmdAbort` raised outside `PROCESS_CMD` (a command helper
called from somewhere else) is caught by nothing: `TS2068_IO`'s
restart loop lets BaseExceptions through, so it would reach `main.py` and
end the firmware *(inferred from the catch sites listed)*.

### `CMD_PUT(b)`

`MQ.put(b)` for command output, never blocking. If TX already holds
`TX_DEPTH` (4) words it zeroes `_CMD_ECHO[0]` and calls
`TX_ROOM(MQ, _CMD_ECHO, CMD_STALL_MS)`; a non-zero answer raises
`CmdAbort(why)`, else the byte goes in. `b` is an int (a byte); the FIFO
takes it as a word and `TS_IO_DUAL` outputs bits 0–7.

Stray writes from the Z80 while it waits (a key pressed while a listing is
still going out) land in `_CMD_ECHO` and are dropped. Callers: `SEND_MSG`'s
`wrt` (2502, 2521), `CH_REPLY`, `CH_READ`'s short answer (4784), `BLKRCV`,
and `extcmd`'s helpers, which hand it to
external commands as their way of writing (`extcmd.py` 20, 59–71).

### `CMD_SEND(buf, ready)`

Puts a page of command output into TX for a ROM that reads it blind, and
says READY at the right moment. `buf` is a `bytearray`; `ready` is `True`
to say READY here.

The ROM prints each character as it reads it, with no ready-wait between
characters ([PROTOCOL.md §5.4](../../PROTOCOL.md#54-the-answer-a-response-function-status--80)).
`RST 10` is slow, but on MicroPython 1.29 a GC or a flash write can outlast
the four characters in the FIFO, and the ROM then prints whatever it reads
from an empty one. So the page is built in RAM first, and:

- **With DMA**, or the v3 card's queue (`tspico_io.CAN_STREAM()`): zero `_CMD_ECHO[0]`, then
  `STREAM_DMA(MQ, buf, _CMD_ECHO, CMD_STALL_MS, MQ_READY if ready else
  False)`. The channel feeds the FIFO from `buf` in hardware whatever core0
  does, and `STREAM_DMA` calls `MQ_READY` once the channel is running. A
  result `(why, …)` with `why` non-zero raises `CmdAbort(why)`; `why == 0`
  returns. A result of `None` (no free channel) falls through to:
- **By hand**: `CMD_PUT` the first `min(TX_DEPTH - MQ.tx_fifo(), len(buf))`
  bytes, `MQ_READY()` if `ready`, then `CMD_PUT` the rest, each waiting for
  room as the Z80 reads. What fits is what the FIFO has room for, not 4:
  TX may already hold a byte the Z80 reads before its READY wait — the
  Megabank mover's op 0 (`RD_MOVER.end`, [tspico-disk.md](tspico-disk.md)),
  which the RAM disk commands leave there for the answer to follow. Four
  more would block in `CMD_PUT` before READY, and the Z80, waiting for
  READY, would never read them.

Either way the data is in TX before READY — the rule every handler keeps
([PROTOCOL.md §13](../../PROTOCOL.md#13-pitfalls)) — and the function
returns when the last byte is in the FIFO, not when the Z80 has read it;
`CMD_DRAIN` waits for that.

Callers: `SEND_MSG` (2562), `SEND_MSG2` (2806, 2855), `RD_MOVER._go`
(3638), and `CmdOut.send`;
all pass `ready=True`. `ready=False` is supported and unused.

### `CmdOut`

A page of command output collected in RAM and sent in one `CMD_SEND`:

```python
wrt = CmdOut()
wrt(0x86); wrt("text"); wrt(0x00)
wrt.send()          # into TX, READY, the rest as the Z80 reads it
key = CMD_KEY()
```

It exists so the prompts and menus — `PROMPT_EACH` (3180), `ListMenu`
(4920) and `SEND_MSG_PROMPT_YN` (7529), all printed by the ROM a character
at a time, blind — get the same treatment as `SEND_MSG2`'s pages: nothing
reaches TX before `send()`, and READY goes up only once the first bytes are
in (and, with DMA, the channel is running). Each `send()` sits where the
Pico would otherwise wait for the Z80: before a key read, and at the end.

#### `CmdOut.__init__(self)`

`self.b = bytearray()`: the page being built.

#### `CmdOut.__call__(self, x)`

Appends `x`: a `str` is UTF-8 encoded and extended (the callers pass the
2068's character set already mapped to single bytes by `xstr`, so in
practice one byte per character — see
[tspico-messages.md](tspico-messages.md)); anything else is appended as one
byte, so it must be an int 0–255. Called with the same arguments as
`CMD_PUT`, which is what lets the helpers write `wrt(...)` either way.

#### `CmdOut.send(self, ready=True)`

Takes the page and leaves `self.b` empty, so the object can build the next
page. A non-empty page goes to `CMD_SEND(b, ready)`; an empty one, with
`ready`, is just `MQ_READY()`. Raises `CmdAbort` as `CMD_SEND` does. Every
call in the file uses the default `ready=True`.

### `CMD_KEY()`

The Z80's key at a prompt: its `OUT (0Eh)` of the key code. Waits with
`RX_WORD(MQ, KEY_WAIT_MS)` (a day — the user may take as long as they
like). Returns `w & 0xFF`. A timeout (`-1`) raises `CmdAbort(3)`; a word
with `PORT_0F` (bit 8) set — the ROM's BREAK at the key
wait, or a SYNC — raises `CmdAbort(1)`.

When it returns, the PIO has already dropped Y to BUSY (auto-busy after the
Z80's OUT), so the caller needs no `MQ_BUSY`; it puts the next page into TX
and says READY (`SEND_MSG2`'s comment at 2808–2816). Callers: `SEND_MSG2`
(2820), `PROMPT_EACH` (3194), `ListMenu` (5039), `SEND_MSG_PROMPT_YN`
(7548).

The key is what the ROM sent, as typed (ROM 2.3, #227; ROM 2.2 upper-cased
letters). Each caller compares `KEY_UP(ch)` and echoes `ch`.

### `KEY_UP(ch)`

`ch - 32` for `a`–`z` (97–122), `ch` otherwise. ROM 2.3 sends a key as typed
(its `POLL_KEYPRESS` no longer upper-cases letters, [../rom/exrom-chunk1.md](../rom/exrom-chunk1.md#get_key_and_send-0471h));
the firmware's tests are written against upper-case codes (78 N, 89 Y, 66
B, `LISTMENU_CHOICES`), so every caller of `CMD_KEY` compares `KEY_UP(ch)`.
The echo the builders print is the raw `ch`, so the user sees what they
typed.

### `CMD_DRAIN()`

Waits until TX is empty — until the Z80 has read everything queued — but
bounded and listening: an RX word with `PORT_0F` set raises `CmdAbort(1)`,
and `CMD_STALL_MS` without TX emptying raises `CmdAbort(3)`. Any other RX
word (a stray key) is read and dropped. It replaces the
`while MQ.tx_fifo() != 0: pass` spins of the single-port code (the retired
`WAIT_TX_RECEIVED`). Callers: the tails of `SEND_MSG` (2572), `SEND_MSG2`
(2858), `PROMPT_EACH` (3200), `ListMenu` (4973, 5081) and
`SEND_MSG_PROMPT_YN` (7573).

Beware: it spins on `MQ.tx_fifo()` with no sleep; that is core0's whole
attention for as long as the Z80 takes to read four bytes, which on a
healthy bus is microseconds.

### `PRELOAD_READ(ms=100)`

Before anything that rebuilds the bus state machine (an SD access), waits —
at most `ms` milliseconds — for the Z80 to read the pre-load status it
reads with no wait straight after its pre-header. Returns `True` if TX is
empty by then. If it returns `False`, the rebuild will throw the byte away,
and the caller must `MQ.put(0x01)` again after the SD access.

Why: on hardware the Z80 reads the pre-load microseconds after the
pre-header, so the race was never seen there. In the emulator
([tools/emu](../../../tools/emu)), every port access is a round trip, and a
SAVE whose card check rebuilt the state machine first lost its pre-load and
gave up on its header (2026-10-04, the comment at 8913–8923). Callers:
`TS2068_IO` before `PRINT_FLUSH` writes buffered printer text (8867) and
before the SAVE branch's `SD_PROBE` (8924), both followed by the
`if _unread: MQ.put(0x01)`.

### `CMD_RX_FLUSH()`

Empties RX before a reply that will wait for keys, so an old byte is not
taken for a key — but a word with `PORT_0F` set found there raises
`CmdAbort(1)`, as `CMD_KEY` would. Bounded to `tspico_io.DRAIN_MAX` words
(64; 1117 on v3).

Why it raises instead of draining: a plain drain swallowed the Z80's BREAK
(or the next command's SYNC). The Z80, waiting in its abort for READY +
IDLE, then got the listing's READY + IDLE, raised Report D, and left the
Pico sending to nobody until the next command's SYNC ended it — whose
pre-header was then lost: Report T (audit §4, "RX flushes on entry").
Callers: `SEND_MSG2` (2648), `PROMPT_EACH` (3181), `ListMenu` (4942),
`SEND_MSG_PROMPT_YN` (7535).

### `CMD_FLUSH()`

After a `CmdAbort`, empties both FIFOs, each loop bounded to
`tspico_io.DRAIN_MAX` passes (64; 1117 for the v3 card's queues).
TX is emptied from the state machine's side, as the retired
`EMPTY_TX_FIFO` did: `pull(noblock)` then `mov(osr, null)` executed by
`MQX`, which takes a word out of TX into the OSR and then clears the OSR so
the program does not output it. RX is emptied with `MQ.get()`. It stages
no pre-load: `PROCESS_CMD`'s tail does that, once. One caller,
`PROCESS_CMD` (8314). `FAIL_CMD` has the same two loops inline.

### `MQ_BUSY()`

Says BUSY: `MQX(MQ, "set(y, 0)")`. The Z80 reads `00h` on 0Fh.

With the PIO's auto-busy it is rarely needed: `ACTIVATE_MQ` calls it
(799), before starting the state machine, because a new state machine keeps
the Y its predecessor left (checked on a Pico, #171) -- a path that must
assert BUSY without an inbound write. (Until #181 the docstring said
nothing called it.)

## The SD card's state

Since issue #43 the card is a state the firmware keeps, not a condition for
running: the TS-Pico boots and works without one, a command that needs one
says so, and putting a card in is all it takes to carry on. The state is
three `PICO_STATUS` fields ([tspico-state.md](tspico-state.md#pico_status__init__self-init_values)):

| Field | Meaning here |
|---|---|
| `sd_present` | a card answered the last mount. Decides how hard `ACTIVATE_SD` tries (5 attempts or 1) and whether a command must probe first |
| `sd_cid` | the card's identity, its CID register: `None` until a card has been seen, `0` when the driver could not read it |
| `sd_listing_ok`, `listing_stale`, `listing_sig` | whether the cached listing of the current folder is the card's (see `LISTING_FRESHEN`, `REFRESH_LISTING`) |

Every mount in the firmware goes through `ACTIVATE_SD` — the two SAVE
writes in `tspico_io` too, through `SAVE_MOUNT` — so it is the one place
that notices a card has gone, come back, or been swapped, and
`SD_NOTE_CARD` the one place that acts on it. ZX48 mode's own mount,
`ENA_SD`, also reaches `ACTIVATE_SD` through the same hook. The one other
`os.mount` is `DISK_LABEL_WORK`'s, which unmounts the card it already has
and mounts the same driver (`SD_DEV`) again inside one SD access, to write
the label: the same card, so there is nothing to notice
([tspico-disk.md](tspico-disk.md#disk_label_workname)).
[`sd_state_hosttest.py`](../../../src/test/sd_state_hosttest.py) pins the
attempts, the revalidation, the no-card gate, `SD_CALL`'s answer and
`tpi:info`; [`sd_mount_hosttest.py`](../../../src/test/sd_mount_hosttest.py)
the retry loop at boot (and, as its docstring says, that `TS2068_IO`
catches the `OSError` and boots without a card, 8602–8602); [`sd_recover_hosttest.py`](../../../src/test/sd_recover_hosttest.py)
the driver's recovery of a card left mid-transfer, which `ACTIVATE_SD`
reports ([sdcard.md](sdcard.md)).

### `ACTIVATE_SD(tries=None)`

Takes the pins from the Z80 and mounts the card on `/sd`. Returns the
`SPI` object; raises `OSError(19, …)` if no attempt succeeds.

0. **The read-ahead window goes first:** `CHANNELS.drop_ahead()` (1131,
   #524). Whatever the card is mounted for may change a file, and every SD
   access comes through here, so a binary channel's window is never older
   than the last mount ([channels.md](channels.md#channelsdrop_aheadself)).
   **Then the socket's detect switch:** `board.sd_card_ready()`. On the v3
   card it reads the switch on the XL9555 (about 100 µs). With the socket
   empty, `SD_MOUNT_FAILED(0, "no card in the socket (detect switch)")`
   raises at once: no SD line is touched, no SPI is set up, and nothing
   waits out the mount's timeouts (2 ms on the card, against about 3.6 s for
   a failed mount). A card the switch has only just seen is left
   `SD_SETTLE_MS` (250 ms) before the first clock ([board.md](board.md#sd_card_ready)).
   The v2 board's socket has no switch: `sd_card_ready()` is always true
   there, and the mount finds out, as before.
1. `tries` defaults to 5 while `TSP.sd_present` is true and 1 once the card
   is known to be missing. With no card each attempt fails in about 0.5 s
   (the driver's `CMD0` timeout), so five tries would make every command
   that looks for a card stall ~5 s; with a card that refused once, five
   are worth it, because a cold card can refuse at first and be fine a few
   seconds later (the boot call passes `tries=5` explicitly for this).
2. Parks the bus: `MQ = board.sd_take_bus()` ([board.md](board.md)). On
   v2 that rebuilds state machine 0 on `NULL_SM` at 15 MHz, started and
   stopped ([pio.md](pio.md#null_sm)), and drives **GPIO 12 to 1**: U6
   off, so the 2068's data bus cannot fight the card on GPIO 2–4.
   `board.early_init` sets GPIO 12 the same way at boot; `ACTIVATE_MQ`
   hands the pin back to the PIO. Then `sd_active = True`. `TS_IO_DUAL` is
   gone from state machine 0 from here until `ACTIVATE_MQ`; TX, RX and Y
   with it.
3. `U3_CS = board.sd_cs()`: on v2, GPIO 28 as an output, pulled up.
4. Up to `tries` attempts, 0.5 s apart. Before every attempt after the
   first, if `SD_TRY_MS` (6 s) has passed since the first began, it stops
   ("giving up: N ms on K attempt(s)", printed) and counts only the
   attempts made. Each attempt: `board.sd_spi()` (on v2 `SPI(0, sck=GPIO 2,
   mosi=GPIO 3, miso=GPIO 4)`), `SDCard(spi, U3_CS)`, then `os.mount(sd, "/sd")`
   and `SD_DEV = sd`, the driver kept for the card's label
   ([tspico-state.md](tspico-state.md#sd_dev)). If the
   driver's `recovered` attribute is set (the card had been left in the
   middle of a transfer by an interrupted session and the driver brought it
   back without a power cycle; [sdcard.md](sdcard.md)), that is printed and
   logged at level 1. A mount that succeeds on attempt 2 or later is logged
   at level 1 with the previous error. Every failure is **printed** with
   its reason (`print`, not only `LOG`: the log reaches `/activity.log`
   only if logging works, and the console used to show nothing but
   "FAILED").
5. On success: `SD_NOTE_CARD(sd.CID)` (`0` if the driver has no `CID`),
   which may repair state or raise (see `SD_REVALIDATE`); then return the
   `SPI`.
6. On failure: `SD_MOUNT_FAILED(attempt, err)`, below.

Why it raises: the single-port firmware looped in `BLINK_ERROR` when the
mount failed. This runs inside commands (`tpi:cd`, `tpi:md`, `tpi:rm`,
`tpi:format`, `tpi:help`, every `MOUNT_FILE`), and a card that wedged
mid-session — often right after a failed write — bricked the TS-Pico until
a power cycle. Raised, it is one command failing: the caller's `except`
(or `PROCESS_CMD`'s, then `FAIL_CMD`, which sees `sd_active` still `True`
and gives the bus back) answers, and the next command that needs a card
tries again.

Why `SD_TRY_MS`: a card that is in but holds MISO low makes the driver wait
out three 1 s busy timeouts before `CMD0`, about 4 s an attempt; five of
those (20 s, hardware, 2026-10-02, after a reflash) outlasted the 2068's
~19.9 s READY wait, so the 2068 reported J while the Pico went on to answer
nobody. With the 6 s budget the worst case is two such attempts, about
8.5 s ([tspico-state.md](tspico-state.md#sd_try_ms)).

State: writes `MQ`, `sd_active`, `SD_DEV`, `TSP.sd_present`, and through
`SD_NOTE_CARD` `TSP.sd_cid` and more; the mount table; GPIO 2–4, 12, 28
(v2), or GPIO 32 and 37–39 and a read of the XL9555 (v3).
Callers: `TS2068_IO` at boot (8603), `SD_CALL`, `SD_PROBE`,
`LISTING_CHECK`, `REFRESH_LISTING`, `SAVE_MOUNT`, and the functions that
manage the card themselves: `MOUNT_FILE` (2194), `CATALOG` (2997),
`ChangeDir` (5561), `GETHELP` (5835), `MDIR` (6525), `PRINT_FLUSH` (7865),
`COPY_BMP` (7897), `PRN_OPEN` (7971), `TS2068_IO`'s SAVE and LOAD branches
(8963–9064) and `ZX_TPI` (9435).

Beware:

- It does not unmount first. A `/sd` still mounted makes `os.mount` fail
  with `EPERM`, which counts as a failed attempt and, five times over, as a
  missing card. Every caller in the 2068 path reaches it with `/sd`
  unmounted (the previous access ended with `DEACTIVATE_SD`); `SAVE_MOUNT`
  unmounts first because its callers in `tspico_io` cannot promise that.
- It parks the MQ before the first attempt, even when the card turns out
  to be missing (but not when the detect switch says so: that refusal comes
  first, and on v3 there is nothing to park). Every failure path must still end with `DEACTIVATE_SD` +
  `ACTIVATE_MQ`; the wrappers do it in a `finally`.
- A successful return can still be followed by an `OSError` from
  `SD_NOTE_CARD` (a write-protected card with no `TAP` folder), with the
  card mounted.

### `SD_MOUNT_FAILED(attempt, err)`

`ACTIVATE_SD`'s failure, from either place. `attempt` 0 means the detect
switch said no card; otherwise it is the mount attempts made, and `err` the
last one's error.

- The switch, with `TSP.sd_present` true: the card was taken out. "SD card:
  taken out (…)" at level 1: a user's action, not an error.
- A mount failure with `TSP.sd_present` true: the card was there, so this
  is an error. Logged at level 2, and `SAVE_LOG()` called at once so the
  entry reaches `/activity.log` on the Pico's flash.
- No card seen since power-on (`sd_cid is None`): "SD card: not found" at
  level 1.
- Otherwise nothing new is logged.

Then `TSP.sd_present = False`, the telemetry line, and `OSError(19, "SD card
mount failed after N attempts: …")`. Errno 19 is `ENODEV`. Every caller
already handles that `OSError` as "no card".

### `SAVE_MOUNT()`

The mount `SAVE_TS` and `SAVE_ZX` use for their writes, installed at import
as `tspico_io.SD_MOUNT = SAVE_MOUNT` (1230) and reached through
`tspico_io.ENA_SD`. It unmounts `/sd` (ignoring `OSError`), then returns
`ACTIVATE_SD()`.

Why (the 2026-09-30 audit, §2 #21): `SAVE_TS` and `SAVE_ZX` were the last
callers of `ENA_SD`'s bare mount — one `os.mount`, no retries, none of the
card bookkeeping. Their final status has already gone to the 2068 when they
mount (#40), so a card that only came up on a second attempt meant "0 OK"
on the 2068 and a file never written. `tspico_io` cannot import `tspico`
(it is imported by it, and the upgrade UF2 freezes `tspico_io` without it),
hence the hook ([tspico_io.md](tspico_io.md#sd_mount)). The unmount first:
`ENA_SD`'s bare mount used to carry on over a `/sd` left mounted (EPERM,
and the write used the old mount), and `ACTIVATE_SD` would count that EPERM
as a missing card.

Beware: `ACTIVATE_SD` rebinds this module's `MQ` to the parked state
machine while `SAVE_TS` or `SAVE_ZX` still hold the object they were given.
Both refer to the same hardware state machine 0, which now runs `NULL_SM`;
neither uses the bus again before returning, and the dispatcher's (or
`ZX48_IO`'s) handover after the SAVE rebuilds it.

The line after the hook (1231) sets `tspico_io`'s other hook the same way,
for the same reason: `tspico_io.BLOCK_BUF = board.BLOCK_BUF`, the v3 card's
shared buffer for the LOAD and SAVE data blocks, `None` on v2
([tspico_io.md](tspico_io.md#blockn)).

### `SD_NOTE_CARD(cid)`

Records the card `ACTIVATE_SD` has just mounted and, when it is a card the
current state does not belong to, calls `SD_REVALIDATE`. `cid` is the
driver's `CID`, an int, `0` when `CMD10` failed.

```text
first   = sd_cid is None                 # no card seen since power-on
back    = not sd_present                 # it was missing
known   = cid != 0
changed = known and sd_cid not in (None, 0) and cid != sd_cid
sd_present = True
if known or first: sd_cid = cid
if back or changed: SD_REVALIDATE(changed)
```

Logging: "a different card is in" (level 1) when `changed`, "back in"
(level 0) when `back` and not `first`; nothing on the first card.

Why a CID of 0 never counts as a change: the driver's fallback to 0 is from
when the CID was informational. Since #101 the CID is the card's identity,
and a change drops append mode, the open channels and the printer capture.
One failed `CMD10` on the same card then looked like a swap, and two cards
that both failed looked the same (found by the 2026-09-30 audit; the
driver's own comment says the same, `sdcard.py` ~313). Now 0 is "unknown":
it never counts as a change and never replaces a CID that is known. A real
swap with an unreadable CID is still caught when the card was seen to be
out in between (`back`).

Beware: `back` is also true for the first card of the session (`sd_present`
starts `False`), so the first mount always revalidates — which is how the
boot sets up the folder and the caches. A swap done between two commands
without any command seeing the slot empty, between two cards whose CIDs
cannot be read, is invisible here; `LISTING_FRESHEN` catches the folder
part of that.

### `SD_REVALIDATE(changed)`

Brings everything that belongs to the card up to date. Runs with the card
mounted, the first time one is seen and whenever one comes back or is
different (`changed` true for a different card).

1. If the top folder (`catalog.ROOT`, `/sd/TAP`) is missing — a freshly
   formatted card — make it (logged at level 1). If it cannot be made (a
   write-protected card), `TSP.sd_present = False`, log at level 2, and
   raise `OSError(19, "SD card has no TAP folder")`: the card counts as
   missing.
2. `TSP.cur_path` is kept if the card has that folder, else set to the top.
3. `prev_path` (where `tpi:cd -` goes back to) is dropped if the card does
   not have it.
4. The mounted TAP (`TSP.f_name`, when it is a path on `/sd/`) is kept if
   the card has a file of that name, else unmounted with `FORGET_MOUNT`
   ([tspico-files.md](tspico-files.md)) and logged. A mount whose name is
   not under `/sd/` (an image served from the Pico's flash) is never
   touched.
5. A **different** card only: `TSP.append = False` (a SAVE must never land
   in the other card's file), `CHANNELS.close_all()` (their files were on
   the other card; [channels.md](channels.md)) and `prn_path = None` (the
   printer capture file).
6. `TSP.sd_label = CARD_LABEL()`: the label, for CAT's card line. Then
   `os.chdir(TSP.cur_path)`, `TSP.sd_listing_ok = DIR_FILES()` (which
   uses the label): the current folder's listing rebuilt
   ([tspico-files.md](tspico-files.md)). The card's folders are not
   walked here: nothing keeps a list of every folder since #384, and the
   one menu that shows them walks the card when it is asked for
   ([`CDIR`](tspico-commands.md#cdirpre-cmd)).

Writes `prev_path`, `prn_path`, `TSP.cur_path`, `TSP.append`,
`TSP.sd_present`, `TSP.sd_label`, `TSP.sd_listing_ok`, the mount, the channels, the current
directory. Called only by `SD_NOTE_CARD`; the comments in `GETINFO` (5581),
`TS2068_IO` (8597) and `tspico_io`'s SAVE paths (2754, 2897) describe its
effects. `SAVE_TS` checks one of them: after its mount, `append` gone off
means the card was swapped during the transfer, and it refuses to append to
a file of the same name on the new card.

Beware: a "same file name" on a different card is not the same file. Step
4 keeps the mount if the name exists; only step 5's `append = False`
protects a SAVE. A file kept this way is served from the copy in
`/TMP/temp.tap` that `MOUNT_FILE` made from the old card *(inferred from
`MOUNT_FILE`'s copy, [tspico-files.md](tspico-files.md))*.

### `CARD_LABEL()`

The mounted card's label, from `catalog.read_label(SD_DEV)`
([catalog.md](catalog.md#read_labeldev)); `""` when `SD_DEV` is `None` or
the read raises anything (logged at level 0, INFO): a card with no FAT
volume where it is expected still mounts and works, with `SD` in CAT's card
line. Called once per card, by `SD_REVALIDATE`, with the card mounted.
Reading the raw sectors under FatFs is safe there (the docstring): it reads
only, and FatFs has written nothing since the mount *(and `f_mkdir`,
when step 1 makes the TAP folder, syncs the volume before it returns;
inferred from FatFs, not tested)*.

### `LISTING_SIG(entries)`

A fingerprint of a folder listing: the pair `(n, s)`, where `n` is the
number of entries and `s` is the sum, kept to 30 bits, of `hash((name,
type, size))` for each `os.ilistdir` entry (size `0` for an entry with
fewer than four fields). Two listings with the same fingerprint name the
same files with the same sizes. `LIST_DIR_FILES` (1847) stores it in
`TSP.listing_sig` each time it lists; `LISTING_FRESHEN` and
`DIRINFO_WRITE` compare a fresh one against it. The order of `entries`
does not matter. It takes the iterator as it comes and holds one entry at
a time.

Why the sum (#384): it used to be `hash(tuple(…))` over the entries in
name order, so `LISTING_FRESHEN` sorted the whole folder and built a tuple
per entry on every CAT, only to compare one number. A sum gives the same
answer in any order, so `LISTING_FRESHEN` passes `os.ilistdir()` unsorted
and keeps nothing. *(Inferred: two different folders give the same sum
only by a 30-bit coincidence with the same entry count.)*

Beware: `hash` of a tuple is not stable across firmware builds or reboots
*(inferred: MicroPython hashes strings by content, so in practice it is,
but nothing relies on it — the value lives only in RAM)*. Dates are not in
it, so a file rewritten with the same size is not seen as a change.

### `LISTING_FRESHEN()`

With the card mounted, re-reads the current folder (`DIR_FILES`: `files`,
`lista`) if what is on the card no longer matches the last
listing. `os.chdir(TSP.cur_path)` and `LISTING_SIG(os.ilistdir())`, unsorted
(the sum doesn't depend on order);
`OSError` (the folder has gone) returns quietly. A different `LISTING_SIG`
is logged at level 0 and `TSP.sd_listing_ok = DIR_FILES()`.

Why: the Pico noticed a swapped card only when a command found it missing
or a different card. The same card, taken out, given a file on a Mac and
put back between two commands, kept the old listing: CAT did not show the
file and `LOAD "tpi:"` could not find it until a reboot (hardware,
2026-10-03). Reading the folder is cheap; rebuilding the listing (with
the free space) happens only when it changed. Callers:
`LISTING_CHECK`.

### `LISTING_CHECK()`

`ACTIVATE_SD()`, `LISTING_FRESHEN()`, then — always, in a `finally` —
`DEACTIVATE_SD()` and `ACTIVATE_MQ()` (Y BUSY). Returns `False` if the mount
raised (no card), else `True`. Callers: `DIR` (2936) before the regular
listing and `IDIR` (4868) before its
menu, which both answer `NO_CARD_REPLY` on `False`, so a card taken out
since the last command gets the no-card answer instead of its old files;
and `LOAD_TPI` (7491), which looks once more before saying a name is not
there. One mount costs about 0.2 s (the comment at 2931).

### `REFRESH_LISTING()`

Re-reads the current folder because a ZX48 `SAVE` wrote a file into it:
`SAVE_ZX` sets `TSP.listing_stale`, and nothing re-lists in ZX48 mode.
Clears the flag first, then `ACTIVATE_SD()`, `os.chdir(TSP.cur_path)`,
`TSP.sd_listing_ok = DIR_FILES()`; an `OSError` (no card) is ignored —
the command's own card check answers. The `finally` gives the bus back,
Y BUSY. Callers, both where the Z80 is waiting for READY: the start of
`PROCESS_CMD` (8240) and `ZX_TPI` before it matches a name (9433, 9452).

### `REMOUNT_STALE()`

Mounts the file `TSP.mount_stale` names, because a ZX48 `SAVE` wrote it:
over the mounted TAP, or with nothing mounted. The mount is a copy in
`/TMP/temp.tap`, so until then `LOAD ""`, tapdir and `tpi:ffw`/`tpi:rew`
go on serving the old content, in ZX48 mode and back in TS-2068 mode
(#488: a program saved in Spectrum mode was not what `LOAD ""` loaded
after the switch back). `SAVE_ZX` only sets the name, for the reason it
only sets `listing_stale`: the bus is off the PIO while the card is used,
and the Spectrum may already be sending its next `'L'` or `'S'`.

Takes the name and clears `TSP.mount_stale` first, so a mount that fails
is not tried again, then `MOUNT_FILE(name, True)`: as a "remount", a
failure leaves nothing mounted (`FORGET_MOUNT`) instead of the old copy.
An exception from it — `ACTIVATE_SD`'s with no card, `os.stat`'s when the
file has gone — is logged at level 2, then `FORGET_MOUNT()`,
`DEACTIVATE_SD()`, `ACTIVATE_MQ()`, LED off, and `False`. Otherwise a
`LOG` (level 0, or 2 for a mount that failed) and `MOUNT_FILE`'s result.
Sends nothing. The bus is left with the MQ, Y BUSY, TX empty.

Callers, each where the Z80 is waiting for READY: `ZX48_IO` at an `'L'`
(9585; the ZX ROM waits ~3.8 s there), the start of `PROCESS_CMD` (8242,
after `REFRESH_LISTING`), and `REMOUNT_FOR_LOAD`. Any other mount clears
the name too (`MOUNT_FILE`, step 9), so a `LOAD "tpi:..."` in between
needs no re-mount. State: `TSP.mount_stale`, and all `MOUNT_FILE` writes.
[`zx48_tpi_hosttest.py`](../../../src/test/zx48_tpi_hosttest.py) pins the
remount argument, the cleared name, the no-card path and that nothing is
put in TX. On a 2068 with a v2 board (2026-12-09): `SAVE "x"` over the
mounted `x.tap` in ZX48 mode, then `LOAD ""` and `VERIFY "x"` there, and
`LOAD ""` after the switch back, all got the new program; the re-mount took
0.19 s, and 0.71 s for a 35K block, against the ZX ROM's ~3.8 s wait
(`ZX_REMOUNT_MS`,
[tspico-state.md](tspico-state.md#zx_remount_ms)). The same day, on the
merged build: `SAVE "tpi:tapdir"` as the first thing typed after the switch
back listed the new program — the command hook mounted it in 0.19 s, after
`REFRESH_LISTING` and before the handler ran. And with the card taken out
after the SAVE, `LOAD ""` in ZX48 mode: `ACTIVATE_SD` gave up after its
five tries (5.3 s), nothing was left mounted, that `'L'` got no block, and
the ROM's next `'L'` 2.5 s later loaded the built-in menu (`nofile.tap`),
as any `LOAD ""` with nothing mounted does. With the card back in,
`SAVE "tpi:dir"` listed it. On the v3 card (2026-12-09, build a481d00,
telemetry): the re-mount at a ZX48 `'L'` took 0.17 s for a short program
and 0.54 s for a 35K block, and `LOAD ""`, `VERIFY "x"` and
`LOAD "" CODE` there got what was saved. The re-mount on the TS-2068 side
(`REMOUNT_FOR_LOAD`, the command hook) and the no-card path have not run
on the v3 card: in that run a `LOAD` in ZX48 mode had re-mounted the file
before each switch back.

### `REMOUNT_FOR_LOAD()`

`REMOUNT_STALE` for the two LOAD branches of `TS2068_IO` (9101, 9115),
which call it when `TSP.mount_stale` is set, after `WAIT_CORE1` and before
`LOAD_SERVE`. The mount rebuilds the bus state machine, which empties TX,
and the ROM reads its pre-load status with no wait straight after the
pre-header: `unread = not PRELOAD_READ()`, the re-mount, then
`MQ.put(0x01)` if it had not been read — what the SAVE branch does around
`SD_PROBE`. The Z80 is in its ~19.9 s READY wait meanwhile. The host test
runs both cases (read: nothing put; unread: one `0x01`).

### `SD_PROBE(tries=None)`

Is there a card? `ACTIVATE_SD(tries)`, and in a `finally`
`DEACTIVATE_SD()` + `ACTIVATE_MQ()`; `True` if the mount worked. A card
that has come back, or is a different one, is set up on the way
(`SD_NOTE_CARD`). The bus is left with the MQ and Y BUSY; TX is empty, so a
caller with a pre-load outstanding uses `PRELOAD_READ` first.

Callers: `PROCESS_CMD`'s card gate (8278: a command that needs the card,
with `sd_present` false, probes once before `NO_CARD_REPLY`, so inserting a
card is all it takes); the SAVE branch of `TS2068_IO` (8925, which sets
`TSP.save_no_card` so `SAVE_TS` refuses the header with Report J and the
program stays in the 2068's memory, instead of "0 OK" and a write that
fails after it); `GETINFO` (6030, so `tpi:info` reports the card as it is
now). With `tries` left `None`, a card believed missing gets one quick try.

## The LED

`led` is GPIO 25, the Pico's on-board LED
([tspico-state.md](tspico-state.md#led)).

### `BLINK_ERROR()`

`led.value(1)`, then ten passes of `utime.sleep(.1)` and `led.toggle()`,
then `led.value(0)`: five flashes in a fixed second. It blocks core0 for
that second. Callers: `MOUNT_FILE` when a mount fails at level 2 or above
(2308), `BLKRCV` when the block asked for runs past the file (5530). The
single-port firmware also called it in a loop when the boot mount failed
and after a failed transaction; both are gone (`ACTIVATE_SD` raises
instead, and the comment at 9163–9170 explains why the dispatcher's
recovery no longer blinks: the second it blocked was time the Z80 could
already be sending its next pre-header).

Beware: a second of core0 is long. Do not call it anywhere the Z80 might
be talking.

### `BLINK_LED(pause)`

The boot blink, on core1. Sets `busy = True`, sleeps 0.2 s, then blinks —
on `pause` seconds, off `pause` seconds — until the global `dead` is true;
then LED off and `busy = False`. `TS2068_IO` starts it with
`board.background(BLINK_LED, (0.9,))` (8589–8590; only when `board.HAS_CORE1`,
so v2 only) just before the
boot's card check and sets `dead = True` after it (8608), then waits
`while busy: pass` for it to finish before core1 is used for anything else
(the log writes). That wait is unbounded and safe: this function only
sleeps and toggles, cannot raise, and sees `dead` within one period.

`busy` doubles as "core1 is in use" for the log writer `SAVE_LOG`, which is
why this sets it ([tspico-state.md](tspico-state.md#busy)). `COPY_FILE`
once used it too; nothing else does now.

## Running a command with the card

Lines 3093–3161 sit at the head of the disk commands
([tspico-disk.md](tspico-disk.md)), which were the first handlers written
around them; every handler written since uses them too.

### `SD_CALL(fn, *args)`

Runs `fn(*args)` with the card mounted and always gives the pins back:

```python
try:
    ACTIVATE_SD()
    return fn(*args)
except OSError as e:
    if not TSP.sd_present:  return NO_CARD_MSG, _10_J_Invalid_IO
    LOG("SD card error: %s" % e, 2)
    return "SD card error", _3_F_Invalid_file
finally:
    DEACTIVATE_SD(); ACTIVATE_MQ()
```

So `fn` must return a `(message, status)` pair, the shape the error paths
return; the handler then answers with `SEND_MSG(msg, "", status)` or
`CH_REPLY(status)` on a bus that is the MQ's again, Y BUSY. An `OSError`
from the mount itself (no card: `ACTIVATE_SD` has cleared `sd_present`)
becomes the no-card answer, Report J, with the very `NO_CARD_MSG` object
that `SEND_MSG` recognizes and always shows
([tspico-state.md](tspico-state.md#no_card_msg)); an `OSError` from `fn`
with the card present (a read or write failure, a full card) becomes "SD
card error", Report F, logged at level 2. Anything else `fn` raises passes
through after the handover, to `PROCESS_CMD`'s handler and `FAIL_CMD`.

Callers: the disk commands (`DISK_COPY`, `DISK_ERASE`, `DISK_FORMAT`,
`DISK_REN`, `NATIVE_OPEN`; 3218–4361), `CH_CALL`, `RM`
(7614–7630), and external commands
(`extcmd.py` 22, [extcmd.md](extcmd.md)). `sd_state_hosttest.py`'s
`test_sd_call` pins the no-card answer.

Beware: a handler that asks the user something (a Y/N prompt, `ERASE`'s
`PROMPT_EACH`) must do it **between** two `SD_CALL`s, never inside one:
inside, the bus belongs to the card and no byte reaches the Z80. `ERASE`
with a pattern shows the pattern: one `SD_CALL` to find the files, the
prompt, a second to erase them.

### `SD_NEEDED(load_cmd, cmd_word, cmd_exec, SA_funct, stream=None)`

Does this command need the card? `True` for `LOAD "tpi:name"`
(`load_cmd`: a mount reads a file); `False` for `tpi:dir >` (`CAT ">"`,
#444: the tape, which is in the Pico and needs no card, as `tpi:tapdir`);
for `tpi:help`, `True` only with a
topic (`cmd_exec.strip() != cmd_word`), because the topics are files on
the card and the bare list is built in; `False` for a channel with no file:
`tpi:chopen` of a `v:` (speech, #375) or `x:` (commands, #404) spec
(`CH_NOCARD_PATH`), and `tpi:chwr` or `tpi:chrd` on a stream open with no
file (`stream`, PMR1's low byte, and `CHANNELS.in_memory`: `d:`, `v:`,
`x:`), so `OPEN #n,"v:"`, `OPEN #n,"x:"` and the `PRINT #n` and `INPUT #n`
on them, and the reads of a `d:` listing, work with no card in (an `x:`
command that needs the card, `dir` or `info`, mounts it itself); otherwise
`True` for a command in
`SA_funct` that is not in `SD_FREE`
([tspico-state.md](tspico-state.md#sd_free-sd_quiet)). An external
command (not in `SA_funct`) and an unknown word get `False`: external
commands decide for themselves, and an unknown word gets its own error.
`cmd_word` is upper case with the `TPI:` prefix. One caller,
`PROCESS_CMD`'s card gate (8277), which passes the stream:

```python
if SD_NEEDED(...) and not TSP.sd_present and not SD_PROBE():
    NO_CARD_REPLY(cmd_word)
```

so a card believed present is not probed (the handler's own mount will
find out), and a card believed missing is looked for once more — putting
one in is all it takes. `test_gate` pins it; `disk_cmds_hosttest.py`'s
`test_speech_channel` pins the speech cases, `dirinfo_hosttest.py` the
`x:` ones.

### `NO_CARD_REPLY(cmd_word)`

The answer to a command that needs the card when there is none. Logs
"`cmd_word`: no SD card" at level 1, then: for a command in `SD_QUIET`
(`tpi:chopen`, `tpi:chwr`, `tpi:chrd`, `tpi:fopen` — sent by the ROM in the
middle of a BASIC statement), `CH_REPLY(_10_J_Invalid_IO)`, a bare status,
because a printed message would move the ROM's current channel; for any
other, `SEND_MSG(NO_CARD_MSG, "", _10_J_Invalid_IO, True)`, the message
forced on whatever `VERBOSE` says. Report J either way. Callers: the card
gate (8279), and `DIR` (2937) and
`IDIR` (4869) when `LISTING_CHECK` finds no card.

### `REFRESH_IF(*dirs)`

After a disk command changed files, re-lists the current folder if it was
one of `dirs` (compared upper-cased, since the card's FAT names are
case-insensitive): `os.chdir(TSP.cur_path)` and `DIR_FILES()`. It must run
with the card mounted — its callers are the `fn`s inside `SD_CALL`
(`DISK_COPY_WORK`, the `DISK_ERASE_*` workers, `DISK_NEW_TAP`,
`DISK_MAKE_DIR`, `DISK_REN_WORK`; 3284–3589).
It does not update `TSP.sd_listing_ok`.

## The channel replies

The ROM's channel driver (`OPEN #`, `PRINT #`, `INPUT #`, `CLOSE #` on an
`f:` or `d:` stream; [../rom/exrom-fdd.md](../rom/exrom-fdd.md)) sends
`tpi:chopen`, `tpi:chwr`, `tpi:chrd` and `tpi:chclose` from inside a BASIC
statement. Two things differ from an ordinary command, and these three
functions carry them; the handlers are in [tspico-disk.md](tspico-disk.md).

### `CH_READY()`

READY without IDLE: `MQ_STATUS(MQ, "mid")`, Y = `0xF7`.

Why: the channel driver can send its next command the moment it has this
one's answer — `CLOSE #` flushes and closes back to back — and it waits for
IDLE before its SYNC. `MQ_READY` says IDLE too, so that SYNC could land
while `PROCESS_CMD`'s tail was still draining and logging; the tail's own
IDLE then let the pre-header go with nobody capturing it ("Partial
pre-header 4/10", Report T; hardware, 2026-09-29). With `CH_READY` the
answer is readable at once, and the IDLE that counts is the one the tail
says when it has staged the pre-load
([PROTOCOL.md §5.6](../../PROTOCOL.md#56-the-tail-and-ready-vs-idle)).

Callers: `CH_REPLY`, `CH_READ`'s answers (4787–4810), and `STREAM_DMA` as
the `ready` callable `CH_READ` passes it.

### `CH_REPLY(st)`

`CMD_PUT(st)` then `CH_READY()`: the status byte alone, never a message,
whatever `VERBOSE` says. A message printed now would move the ROM's
current channel to the screen in the middle of `PRINT #` or `INPUT #`. The
ROM's `C_END` reads it: 1 is OK, anything else a report. Raises
`CmdAbort` as `CMD_PUT` does. Callers: the channel handlers (4574–4855),
`NO_CARD_REPLY`, and the `r:` statements' bare statuses (`RD_NEEDS_ROM`,
`RD_NEEDS_V3`, `RD_RUN`, `RD_ROPEN`, `RD_RBLK`), whose next `tpi:rblk` follows at once.

### `CH_CALL(fn, *args)`

A channel operation on the card: `SD_CALL` of a wrapper that returns
`(fn(*args), _1_OK)`, or, when `fn` raises `channels.ChannelError(message,
letter)`, `(message, CH_STATUS[letter])` — `F` → Report F, `Q` → Q, `O` →
J, anything else Q ([tspico-state.md](tspico-state.md#ch_ahead-channels-ch_status),
[channels.md](channels.md)). An `OSError` becomes `SD_CALL`'s answer. So
the caller gets `(result, status)`, where `result` is `fn`'s value on
success and a message otherwise. Callers: `CH_OPEN` (4571, 4587),
`CH_CAT` (4668), `CH_WRITE` (4754), `CH_READ` (4773), `CH_CLOSE` (4844).

## Where comments and the code disagree

None known: #181 and #183 brought the last ones (the clamp, the PIO
clock, `MQ_BUSY`, `MQ_READY`, `sd_mount_hosttest.py`'s docstring) into
line.
