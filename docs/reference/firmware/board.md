# The board layer

Source: [`src/TS/board.py`](../../../src/TS/board.py),
[`src/TS/board_v2.py`](../../../src/TS/board_v2.py),
[`src/TS/board_v3.py`](../../../src/TS/board_v3.py).

Every place the firmware touches the board's hardware, behind one module.
This is phase 4 of the v3 port plan (tspico-hardware
`docs/v3-firmware-port-plan.md`; the design is
[docs/v3-board-layer-proposal.md](../../v3-board-layer-proposal.md)). One
source tree is to build for two boards: the v2 TS-Pico (RP2040, the bus in
PIO state machines) and the v3 card (RP2350B, the bus in the `tsbus` C
module, [tsbus.md](tsbus.md)). `board_v2.py` is the code that was in
`main.py` and `tspico.py`, moved here unchanged (step 4.1).
`src/test/board_hosttest.py` pins every state machine, pin, level and clock
it sets against what the old code set. `board_v3.py` (step 4.3) is the v3
card's, checked by `src/test/board_v3_hosttest.py`; only the v3 build
freezes it ([board-v3.md](board-v3.md#manifestpy)).

Who calls what:

| Call | From |
|---|---|
| `early_init()` | `main.py` (66–67), once, before `TS2068_IO` |
| `start_memory()` | `TS2068_IO` (7138), once; with a MEM 3 slot, the SD card mounted around it |
| `map_slots()` | `MEMBOOT` (5736, `reboot=True`), `MEMDOCK` (5874), each through `SD_SLOTS_CALL` for MEM 3 |
| `dock_cart()` | `TS2068_IO` (8218), at boot before `start_memory`; `SET_DOCK_CART` (6538), from `MEMDOCK` before its `map_slots` |
| `make_mq()` | `ACTIVATE_MQ` (775), `ZX48_IO` (8173) |
| `restart_mq()` | `ZX48_IO` (8174, 8279, 8321) |
| `sd_take_bus()`, `sd_cs()`, `sd_spi()` | `ACTIVATE_SD` (1120, 1123, 1141) |
| `sd_card_ready()` | `ACTIVATE_SD` (1113), before anything else |
| `sd_release_bus()` | `DEACTIVATE_SD` (728) |
| `make_led()` | `TS2068_IO` (7106) |
| `led_brightness()` | `TS2068_IO` (7110), after `LOAD_CONFIG` |
| `background()` | `TS2068_IO`: `BLINK_LED` at boot (7264, only if `HAS_CORE1`), `SAVE_LOG` from the idle loop (7935) |
| `SLOTS` | `BLKRCV` (v3: `SLOT_WRITE`), `MOUNT_FILE` (which updater tape) |
| `write_slot()` | `SLOT_WRITE` (5647, [tspico-commands.md](tspico-commands.md#slot_writepre)) |
| `rom_slot_empty()` | `MEMBOOT` (5704, through `SD_SLOTS_CALL` for MEM 3), before it changes anything |
| `SD_SLOTS` | `MEM_MAX` ([tspico-commands.md](tspico-commands.md#mem_max)): `MEMBOOT`, `MEMDOCK` and `LOAD_CONFIG` take MEM 3 where it is `True` |
| `HAS_CORE1` | `TS2068_IO`, the boot blink |
| `BLOCK_BUF` | `tspico.py` at import (1212), as `tspico_io.BLOCK_BUF`: the LOAD and SAVE data blocks ([tspico_io.md](tspico_io.md#blockn)); `tpi:net`'s downloads (`wifi_get`) |
| `PSRAM_HEAP` | `NET_GET` (6145, [tspico-commands.md](tspico-commands.md#net_getnet-e-par1)): a tape over `BLOCK_BUF` gets a `bytearray` of its own where it is `True` |
| `HAS_MODEM` | `TS2068_IO` (7141, at boot; 7862, the idle loop), `MODEM` (5898, [tspico-commands.md](tspico-commands.md#modempre-cmd)) |
| `modem_start()` | `TS2068_IO` (7142), at boot with `config.ini`'s modem keys; `MODEM` (5913), a new mode |
| `modem_service()` | `TS2068_IO`'s idle loop (7863), every pass with nothing arrived |
| `HAS_SPEECH` | `TS2068_IO` (7146, at boot), `SAY` (5937, `GREET` 5968, [tspico-commands.md](tspico-commands.md#saypre-cmd)) |
| `speech_start()` | `TS2068_IO` (7148), at boot with `config.ini`'s speech keys |
| `say()` | `SAY` (5942, `tpi:say`), `GREET` (5981, `tpi:greet`), `TS2068_IO` (7157, the greeting) |
| `modem_status()`, `MODEM_MODES` | `MODEM` (5903, 5907) |
| `LABEL` | `GETINFO` (5132, [tspico-commands.md](tspico-commands.md#getinfopre-cmd)), the Board line |
| `HAS_JOYSTICK` | `TS2068_IO` (7144, at boot; 7864, the idle loop) |
| `joystick()` | `TS2068_IO` (7145), at boot with `config.ini`'s `KEMPSTON` |
| `joystick_service()` | `TS2068_IO`'s idle loop (7865), every pass with nothing arrived |

`tspico_io.py` can't import the board layer: `board_v2` imports it for the
PIO programs. So it detects the v3 card itself (step 4.2;
[tspico_io.md](tspico_io.md#the-v3-card)). There it turns off its PIO
register writes and DMA, streams blocks through the tsbus queue, keeps `MQ`
in `ENA_MQ_DUAL`, and takes the LED `TS2068_IO` gives it. On v2 it still
builds its own state machine and SD pins in `ENA_MQ_DUAL` and `ENA_SD`, for
ZX48 SAVEs and the upgrade UF2. The upgrade UF2 (`src/upgrade/`) is
v2-only, keeps its own `main.py`, and doesn't use the board layer.

## `board.py`

### `_tsbus_mq`

`tsbus.MQ` if the `tsbus` C module is present, else `None`. The test that
picks the board. It's not plain `import tsbus`: on a host, `src/tsbus/` (the
module's C sources) imports as an empty namespace package, and the host
tests would then take the v3 path. Only the v3 build has the real module.

The module then does `from TS.board_v3 import *` or `from TS.board_v2
import *`, so `board.X` is the implementation's `X`. The functions run in the
implementation's own namespace, so a test that replaces a constructor
patches `TS.board_v2` (the host tests' `_hw()`), not `TS.board`.

## `board_v2.py`

Imports `machine.Pin`, `SPI`, `freq`, `rp2.StateMachine`, `asm_pio`,
`_thread`, and `TS_IO_DUAL`, `set_ctrl`, `sel_bank` from `tspico_io`.

### `NAME`, `PIO_MQ`

`"v2"`, and `True`: `MQ` is a PIO state machine, so `tspico_io` may write
its registers and pace DMA on its DREQs. Nothing reads `PIO_MQ`:
`tspico_io` makes the same test itself (above).

### `LABEL`

`"V2.2"`: the board's name on `tpi:info`'s Board line, which `GETINFO`
pads (and cuts) to six columns so "Log level" stays where it is. It is the
text the line always had: the v2 manual and site show this screen, and
it stays as they show it.

### `SLOTS`, `HAS_CORE1`

Both `True`. `SLOTS`: the Z80 writes the slots, so `tpi:blkrcv` streams the
image and `MOUNT_FILE` serves `romupdate.tap`/`dckupdate.tap`. `HAS_CORE1`:
core 1 is free for `background()`, so `TS2068_IO` starts the boot blink.

### `BLOCK_BUF`

`None`: v2 has no shared block buffer, so `tspico_io.BLOCK` makes a new
`bytearray` for every LOAD and SAVE data block, as it always did. The v2 heap
(about 190K free) still had a 66K block after round after round of big
listings and 64K DOCK mounts (#384, `memcheck --dck`, 2026-11-06), so 48K
held for good would cost it more than it saves. See board_v3's `BLOCK_BUF`.

### `PSRAM_HEAP`

`False`: v2 has no PSRAM, and no WiFi either, so `NET_GET` is never
reached on it. The name is here so both boards export the same ones.

### `SD_SLOTS`

`False`: the slots are the flash and SRAM chips, and `tpi:boot` and
`tpi:dock` refuse MEM 3 as before (`MEM_MAX` is 2).

### `HAS_MODEM`

`False`: no TS2050 modem. 73h/77h are not answered, `tpi:modem` says "No
modem on this board", and nothing calls the modem functions.

### `HAS_JOYSTICK`

`False`: no joystick socket. 1Fh is not answered, and `config.ini`'s
`KEMPSTON` is ignored.
### `HAS_SPEECH`

`False`: no audio output. `tpi:say` says "No speech on this board", and
ports 17/37 stay unanswered.

### `NULL_SM`

The PIO program that parks state machine 0 while the SD card has GPIO 2–4:
[pio.md](pio.md#null_sm). It moved here from `tspico.py` with
`sd_take_bus`, its only user.

### `_rom`, `_bank`

The two slot state machines, `None` until `start_memory`: `_rom` is
`set_ctrl` on state machine 4 (/BE, A14_L and the flash/SRAM chip enables),
`_bank` is `sel_bank` on state machine 5 (the A15–A18 slot lines). Created
once and never rebuilt; [pio.md](pio.md) has the programs. They were the
`ROM` and `BANK` globals in `tspico.py` until step 4.1.

### `_cart`

`False` until `dock_cart` sets it: cartridge dock mode, the dock is a
cartridge in the 2068's own dock slot. `map_slots` reads it.

### `_VREG`, `_VSEL_1V20`

`_VREG` is the RP2040's core-regulator register (VREG_AND_CHIP_RESET's
VREG, 0x40064000), whose bits 7:4 (VSEL) pick the core voltage in 0.05 V
steps; `_VSEL_1V20` is 13, 1.20 V, against the power-up value 11, 1.10 V
(RP2040 datasheet). `early_init` writes them; nothing else reads them.

### `early_init()`

What: the bus-control pins at their idle levels, then the core voltage and
the clock. `main.py`
calls it once, after the firmware is imported and before `TS2068_IO`.

| Pin | GPIO | Set to | Meaning |
|---|---|---|---|
| `U6_EN` | 12 | out, pull-up, 1 | U6, the data-bus buffer, off: the Pico is off the 2068's data bus until `TS_IO_DUAL` takes the pin as its side-set |
| `WAIT` | 14 | out, pull-down, 1 | named WAIT here; `TS_IO_DUAL` waits on GPIO 14 as `/PICOSEL`, the port 0Eh/0Fh select, an input to the PIO. See below |
| `U10_ENA` | 19 | out, pull-up, 1 | U10, the flash, disabled until `set_ctrl` takes the pin |
| `U13_ENA` | 20 | out, pull-up, 1 | U13, the SRAM, disabled until `set_ctrl` takes the pin |
| `BE` | 21 | out, pull-up, 1 | /BE inactive until `set_ctrl` drives it |
| ROSCS | 26 | in, pull-down | the ROM-area select, read by the slot state machines as their jump pin |
| `U10_WE` | 27 | out, pull-up, 1 | the flash's write enable, held inactive; never written again by the firmware (the Z80 programs the flash) |

Then the core voltage to 1.20 V (VSEL `_VSEL_1V20` into `_VREG`, the other
bits kept), 1 ms for the regulator to settle, and `freq(270_000_000)`.

Why the voltage: 270 MHz is about twice the RP2040's rated 133 MHz, and at
the default 1.10 V a v2.6 board (2026-12-03) ran there but hung on its first
flash write, `LOAD_CONFIG`'s `SAVE_LOG`, at every power-up: USB enumerated
and then went dead, no REPL, no log. Measured at the REPL on that board:
writes passed at 125, 200, 230, 250 and 260 MHz at 1.10 V, and at 270 MHz
once the core had 1.20 V, where the whole of `TS2068_IO`'s startup then ran.
Reads and frozen imports at 270 MHz were always fine, which is why only a
write showed it. The register is reset by a power-up and not by a soft
reset, so a board that runs after Ctrl-D can still fail from cold; a test
of this needs the USB cable out. Why a write fails and the voltage cures it
is not established *(the flash timing margin is the guess)*; the clock was
left at 270 MHz because every board's bus timing was measured there.

Why: between power-on and `TS2068_IO` building its state machines, the Pico
drives nothing onto the 2068's buses and enables no memory. The meanings of
U10, U13 and /BE are as [hardware.md](../hardware.md) gives them, partly
*(inferred)* there. The `Pin` objects are locals: a `Pin` is a handle, and
the pin keeps its state when the object goes. (In `main.py` they were module
globals that nothing read.) Each pin is later taken by a state machine
(`TS_IO_DUAL`, `set_ctrl`, `sel_bank`), or GPIO 12 by `sd_take_bus`, which
sets it to output 1 exactly as here.

GPIO 14's two names: this function (and `src/upgrade/main.py`) calls it
`WAIT` and makes it an output driven 1; `TS_IO_DUAL` uses it as an input it
waits on. Once the PIO program runs, the pin is the PIO's and whatever
drives it externally is what the program sees. Which name is right, and
whether driving it at boot matters, is discussed in
[hardware.md](../hardware.md#the-z80-bus-ports-0eh-and-0fh) and is
*(unverified)* on a scope.

### `start_memory(rom_sm, bank_sm)`

Builds `_rom` (`StateMachine(4, set_ctrl, freq=150_000_000,
in_base=Pin(0, IN), jmp_pin=Pin(26), set_base=Pin(21, OUT),
out_base=Pin(19, OUT))`) and `_bank` (`StateMachine(5, sel_bank,
freq=150_000_000, jmp_pin=Pin(26), out_base=Pin(15, OUT))`), starts both,
then `map_slots(rom_sm, bank_sm)`. `TS2068_IO` passes `TSP.ROM_SM` and
`TSP.bank_sm` ([tspico-state.md](tspico-state.md)). The `set_dck` alternative
for state machine 4 (DOCK only, no ROM mapping) is a comment.

The service-loop restart in `TS2068_IO` leaves these state machines alone on
purpose. Rebuilding them, or `machine.reset()`, would release the lines that
select the 2068's ROM bank under the running machine (the comment at
6492–6501). Host harnesses must never use state machines 4 or 5.

### `map_slots(rom_sm, bank_sm, reboot=False)`

`_rom.put(rom_sm)`, `_bank.put(bank_sm)`: one word each through the TX
FIFOs, which switch the boot and dock slots under the running 2068. With
`_cart` set, `_rom` gets `rom_sm | 12` instead: the dock bits are 11, so
on a dock read (ROSCS low) `set_ctrl` drives both chip enables high and
neither chip answers ([pio.md](pio.md#set_ctrl)). Nothing else on the
board drives D0–D7 on a memory read as far as the reference shows (U6
only buffers ports 0Eh/0Fh), so the cartridge in the 2068's dock answers
alone *(inferred; not yet seen on hardware)*. `sel_bank` still drives
A15–A18 from the dock slot, which is harmless with both chips off. The
11 pattern exists only here, not in `ROM_SM`, where 3 is the v3 card's
`MEM_SD`.
`MEMBOOT` sleeps 0.1 s before calling it (the Z80 is still finishing the
statement in the old ROM). `reboot`, which `MEMBOOT` passes, is unused
here: the 2068 reads the slot's chip directly, so a rewritten slot is
already what it reads. It is in the signature so `tspico.py` can call
either board the same way (v3's `map_slots` uses it).

### `dock_cart(on)`

Sets `_cart`. It takes effect at the next `map_slots`, which the caller
makes (`MEMDOCK`); at boot `TS2068_IO` calls it before `start_memory`,
whose `map_slots` puts the first word.

### `make_mq()`

`StateMachine(0, TS_IO_DUAL, freq=30_000_000, out_base=Pin(2, OUT),
in_base=Pin(2, IN), jmp_pin=Pin(11), sideset_base=Pin(12, OUT))`, returned
**not started**. A new object on the same hardware state machine keeps its
old Y, so `ACTIVATE_MQ` sets BUSY before it starts it (#171,
[tspico-bus.md](tspico-bus.md)). `ZX48_IO` starts it with `restart_mq` and
then sets READY.

### `restart_mq(MQ)`

`MQ.active(0)`, 10 ms, `MQ.active(1)`. `ZX48_IO` uses it on entry, after an
unrecognized byte, and on exit, each time after draining the FIFOs.

### `rom_slot_empty(mem, slot)`

Always `False`: this board can't tell an empty flash or SRAM slot, so
`tpi:boot` behaves as it always has (an empty slot hangs the 2068).

### `card_present()`, `sd_card_ready()`

This board's socket has no detect switch: `card_present()` is `None`
(unknown), and `sd_card_ready()` is always `True`, so `ACTIVATE_SD` finds a
missing card by its mount failing, as it always has.

### `sd_take_bus()`

Gives GPIO 2–4 to the SD card:
1. State machine 0 is rebuilt on `NULL_SM` at 15 MHz, started and stopped:
   parked, its program and FIFOs gone.
2. GPIO 12 is driven high, holding U6 off so the 2068 can't fight the card.

Returns the parked state machine, which `ACTIVATE_SD` keeps as `MQ`, and
`make_mq()` hands the pins back. GPIO 2–4 are SPI0 and also Z80 D0–D2
([hardware.md](../hardware.md)).

### `sd_cs()`, `sd_spi()`

The card's chip select, `Pin(28, OUT, PULL_UP)`; and
`SPI(0, sck=Pin(2, IN), mosi=Pin(3, IN), miso=Pin(4, IN))`. `ACTIVATE_SD`
makes a new SPI for each mount attempt, as before.

### `sd_release_bus()`

After the card is unmounted: CS high, and GPIO 2–4 driven low until the bus
state machine takes them back (`ACTIVATE_MQ`, straight after). Kept as
harmless. Whether the clamp is needed at all needs a scope (audit §4): U6
has kept the 2068 off these pins during SD use since #61.

### `LED_PWM_HZ`, `LED_BRIGHTNESS`

1000 Hz, the dimmer's PWM frequency (no visible flicker), and 5, the default
duty in percent, the v3 card's default. The Pico's LED lit at full current
was too bright (David, 2026-12-04, a new v2.6 board). `config.ini`'s
`LED_BRIGHTNESS` overrides it (`led_brightness`).

### `PwmLED`

GPIO 25 with `Pin`'s `value`, `on`, `off` and `toggle`, so the firmware's
callers don't change, dimmed by the RP2040's PWM: GPIO 25 is slice 4,
channel B. Only GPIO 25's pin function is switched to PWM, so channel A
(GPIO 8 and 24) is untouched; nothing else on v2 uses PWM. The hardware does
the dimming: lighting or darkening it is one write to the duty register, so
it costs nothing while lit and is safe from core 1 (`BLINK_LED`).

| Method | What |
|---|---|
| `PwmLED.__init__()` | `machine.PWM(Pin(25))` at `LED_PWM_HZ`, duty 0 (dark); the duty for lit from `LED_BRIGHTNESS`. `PWM` is imported here, not at the top: the host tests' `machine` stand-ins have none |
| `PwmLED.brightness(pct)` | the duty for lit, `pct` % of 65535; written at once if lit |
| `PwmLED.value(v=None)` | no argument: the logical state (0/1). Else that duty, or 0 |
| `PwmLED.on()`, `PwmLED.off()`, `PwmLED.toggle()` | `value(1)`, `value(0)`, `value(not v)` |

### `make_led()`

A `PwmLED`. `TS2068_IO` keeps it as the global `led`
([tspico-state.md](tspico-state.md#led)).

### `led_brightness(led, pct)`

`led.brightness(pct)`. `TS2068_IO` calls it with `config.ini`'s
`LED_BRIGHTNESS`, which `LOAD_CONFIG` has checked is 1–100
([tspico-dispatch.md](tspico-dispatch.md#load_config)).

### `background(fn, args)`

`_thread.start_new_thread(fn, args)`: `fn` runs on core 1. Callers keep
v2's rules about core 1: `busy`, `WAIT_CORE1`, and setting `busy` before
the call ([tspico-files.md](tspico-files.md), `SAVE_LOG`). An `OSError`
(core 1 still busy) reaches the caller.

## `board_v3.py`

The v3 card (RP2350B). It has no memory chips: `tsbus` serves the 2068's
ROM and DOCK from SRAM and answers ports 0Eh/0Fh from core 1
([tsbus.md](tsbus.md)). The SD card has its own pins, so SD never takes the
bus; the LED is on the XL9555 expander; core 1 belongs to `tsbus`. Imports
`tsbus` and `machine.Pin`, `SPI`, `I2C`, `Timer`. Same names as
`board_v2.py`, so `tspico.py` calls the same functions on either board.

### `NAME`, `PIO_MQ`, `SLOTS`, `HAS_CORE1`

`"v3"`, then all `False`. `PIO_MQ`: `MQ` is `tsbus.MQ()`, whose `exec`
takes only the strings `tspico_io` sends; there are no PIO registers or
DREQs to touch. `SLOTS`: the Pico writes the slots itself (`write_slot`), so
`tpi:blkrcv` is `SLOT_WRITE` and `MOUNT_FILE` serves `romupd3.tap` and
`dckupd3.tap`. `HAS_CORE1`: core 1 runs the `tsbus`
loop, so `background()` runs on core 0 and there is no boot blink.

### `LABEL`

`"V3"`: `tpi:info`'s Board line. Until it came from here the line was the
literal `V2.2` on both boards, so the v3 card said it was a v2.2 board.

### `SD_SLOTS`

`True`: `tpi:boot` and `tpi:dock` take MEM 3, a slot file on the SD card
(`MEM_SD`, phase 6 of the port plan), and `config.ini`'s `ROM_SM` may hold it.

### `HAS_MODEM`

`True`: the TS2050 modem (`modem_start` below; [docs/v3-modem-proposal.md](../../v3-modem-proposal.md)).

### `HAS_JOYSTICK`

`True`: the DE-9 socket, answered at 1Fh as a Kempston interface
(`joystick` below).
### `HAS_SPEECH`

`True`: speech, the SP0256-AL2 on core 1 out of the audio jack (`speech_start`
below; [speech.md](speech.md)).

### `SLOTS_DIR`, `SLOT_SIZE`, `MEM_SRAM`, `MEM_FLASH`, `MEM_SD`

`"/slots"` on the Pico's flash filesystem, 32768, and `ROM_SM`'s memory
codes: 1 and 2, and 3 for a slot on the SD card (below). v2's two chips of sixteen 32K slots become files (phase 5,
[docs/v3-slots-proposal.md](../../v3-slots-proposal.md)):
- `Fnn.bin` is flash slot nn, kept;
- `Snn.bin` is SRAM slot nn, deleted at every boot, as v2's SRAM loses its
  contents at power-off.

A missing file, or one that isn't 32K, is an empty slot. A ROM slot is HOME
(16K) then EXROM (16K). `build-flash.py --slots` makes the flash ones
([boot.md](boot.md)).

### `SD_SLOTS_DIR`

`"/sd/slots"`: the SD card's slots for `MEM_SD`, the same `Fnn.bin` files as
the flash slots, so the release's `v3-slots.zip` or `build-flash.py
--slots` output can go straight onto a card. If the card or the file isn't
there, flash slot nn stands in (`_slot_file`): the plan's rule that booting
never depends on the SD card. Nothing in the board layer mounts the card:
`tspico.py` has it on `/sd` while a MEM 3 slot is read (`SD_SLOTS_CALL`, and
`TS2068_IO` at boot). An SD dock is read-only, as a flash one: only
`MEM_SRAM` turns on `tsbus.dock_writes`. There are no SD SRAM slots, and
`tpi:blkrcv` doesn't write to the card (`SLOT_WRITE` takes MEM 1 or 2).

### `ROM_FILE`

`"/rom/TSPICO-23.ROM"` on the Pico's flash filesystem, the image
`src/rom/TSPICO-23.ROM`. Since phase 5 it is only the last fallback for the
boot ROM (`boot_rom`): the 2068 is never released into an empty ROM. Copied
there by hand on the cards that have one.

### `_SD_CS`, `_SD_SCK`, `_SD_MOSI`, `_SD_MISO`

The SD card's own pins: CS 37, SCK 38, MOSI 39, MISO 32, SPI0
([board-v3.md](board-v3.md#pinscsv)). GPIO 2–4 are MD2–MD4 on this card,
the Z80 data bus, and are never touched by SD.

### `_IOX_ADDR`, `_IOX_IN1`, `_IOX_OUT0`, `_IOX_OUT0_SAFE`, `_X_WIFI_EN`, `_X_WIFI_DL`, `_X_NLED`, `_X_SD_PWR`, `_X_SD_CD`

The XL9555 at I2C address 20h. Register 1 is input port 1 (the joystick,
nBUSAK_L and the SD card-detect switch); register 2 is output port 0. Its
safe value is A0h (no bus request, no NMI, OLED in reset, ESP32 off, LED
off, SD socket off), as `board_init.c` sets it at start-up. Bit 3 (08h) is the ESP32-C3's
EN, high to run it; bit 4 (10h), high, pulls its IO9 low through the
74LVC06, so it boots into its ROM's serial downloader. Bit 5 of port 0 (20h) is the
LED, active low: lit, port 0 is 80h. Bit 6 (40h) is `SD_PWR_EN`: on proto2,
high turns on U32, the load switch (SY6280, 0.45 A limit) that feeds the
socket's VDD; on proto1 it is not connected and the socket is always
powered (#262, `sd_power`). Bit 7 of port 1 (80h) is the detect
switch: the TF-01A's switch closes to GND with a card in, and R38 pulls it
up, so low means a card. Read on the card with the socket empty: port 1 FFh.

### `_IOX_INT`

35, nIOX_INT: the XL9555 pulls it low when any input of either port
changes, and lets go when the port that changed is read; R8 (10 k) pulls it
up. Only `joystick` uses it.

### `SD_SETTLE_MS`

250. How long a card the switch has only just seen is left before its first
SPI clock (`sd_card_ready`), so that it is fully seated and powered before
its lines are driven. A judgment, not a measured figure.

### `SD_ON_MS`, `SD_OFF_MS`

The socket's power switch (`sd_power`, #262). `SD_ON_MS`, 2: after it turns
on, before `sd_power` returns and the first clock can come. U32's turn-on is
about 120 µs; the SD spec asks for 1 ms after VDD is up. `SD_OFF_MS`, 10:
after it turns off, before it may turn on again. U32 discharges VDD through
about 150 Ω into C50/C51 (10.1 µF), a time constant of about 1.5 ms, so
10 ms takes it to nothing and the card powers up from cold. Both from the
datasheet and the schematic (#262), not measured.

### `_sd_off_at`

`ticks_ms` when the socket was last switched off, so `sd_power(True)` waits
out what is left of `SD_OFF_MS`. `None` until the first switch-off.

### `_i2c`, `_cd_since`

`_i2c`: `I2C(0)`, made on first use by `_iox()` and shared by the LED and
the switch read. `_cd_since`: `ticks_ms` when the switch was first seen
closed, `None` while the socket is empty.

### `_iox()`

`_i2c`, making it first if need be. I2C0 on the board's defaults: SCL 25,
SDA 24.

### `_out0`, `_out0_buf`

Port 0 is shared: the LED (bit 5), the ESP32's EN and IO9 (bits 3 and 4),
and on proto2 the SD socket's power (bit 6, `sd_power`). `_out0` is
the value last written, starting at A0h, what `board_init.c` writes at
power-up. A soft reset starts it there again while the expander keeps what
it had; `_sd_power_off_at_import` brings the socket's bit into line. `_out0_buf` is the one-byte buffer every write sends, so the byte
on the wire is always a whole value of `_out0`. Before this (until the
modem's step 1), the LED wrote C0h or E0h on every edge, which would have
switched the ESP32 off 100 times a second.

### `_port0(mask, bits)`

Sets the bits of port 0 in `mask` to those of `bits`, leaves the others,
and writes the register only if that changed it. Returns `False` if the
expander didn't answer; the shadow keeps the new value.

Who can interleave: the LED changes its bit from soft timer callbacks, which
run on core 0 between bytecodes, never inside the I2C write's C call and
never inside another callback. So a callback always starts from the newest
`_out0` and can't undo another bit. A change from the main thread can be
overtaken by an LED edge between reading `_out0` and storing it; then it
writes the LED's bit as it was one edge before, and the LED's next edge
(within 10 ms) puts it right. No other bit can be lost.
`board_v3_hosttest.py` pins the LED's edges keeping EN set, and a change
after an edge starting from it.

### `modem_power(on)`

The ESP32-C3 on (EN high: it boots, and Zimodem's banner comes about a
second later at 115200 baud on GPIO 44/45, checked on proto1 2026-10-12)
or off (EN low: held in reset, its WiFi silent). Off unless something
needs it: it draws up to about 350 mA in WiFi bursts from the 2068's 5 V
rail. `modem_service` and `_modem_off` call it.

### `MODEM_BOOT_MS`, `MODEM_MODES`

8000 ms: the fallback. The line normally comes up as soon as Zimodem prints
`READY.`, which core 1 watches for (`m2050_wait_ready` in
[tsbus.md](tsbus.md#m2050_wait_readym)); if it hasn't by then, `modem_service`
brings it up anyway. Why: it was a fixed 2000 ms until #300. On proto1
`READY.` came about a second after EN (2026-10-12), but on board 1 with a
WiFi join it took over 2 s (2026-10-14), and PicoTerm's first `AT` went out
before Zimodem listened and was lost. The modes `modem_start` and `tpi:modem` take: "2050", "hayes" and
"off".

### `_m_mode`, `_m_baud`, `_m_idle_ms`, `_m_powered`, `_m_up`, `_m_power_at`, `_m_last`

What `modem_start` set up (mode, the pace, the idle time in ms, default
"off", 300 and 10 minutes until the boot's call); whether the ESP32 is
powered (EN high) and whether the line is up (core 1 saw `READY.`, or
`MODEM_BOOT_MS` passed and `tsbus.modem_line` was told); `ticks_ms` when it was powered, and of the last use of the 8251 or
the last pass off-hook.

### `modem_start(mode, baud=None, idle_min=None)`

The modem in `mode`, with the pace and idle time if given (else as
before). Always `tsbus.modem_pace`. "off": `tsbus.modem(False)`, so 73h/77h
are unanswered, and `_modem_off`. Otherwise `tsbus.modem_mode` (0 Hayes, 1
2050) and `tsbus.modem(True)`: the 8251 as at power-up, on-hook. The ESP32
is left as it was: a mode change while it runs keeps it running, and
`tsbus`'s line state is kept across `tsbus.modem(True)`. `TS2068_IO` calls
it at boot with `config.ini`'s `MODEM_MODE`, `MODEM_BAUD` and
`MODEM_IDLE_MIN`; `MODEM` with a new mode.

### `_modem_off()`

`tsbus.modem_line(False)`, then `modem_power(False)`: core 1 stops sending
to the UART and drops what comes in before the ESP32 goes.

### `modem_service()`

The power-on-demand, from `TS2068_IO`'s idle loop on every pass with
nothing arrived (so not during a TS-Pico command, nor in ZX48 mode):
`tsbus.modem_poll()` (a small int, no allocation) and `ticks_ms`, nothing
else unless something changes.
- Bits 1 or 2 (off-hook, or any IN or OUT to the 8251): the last use is
  now. A terminal polling the status counts, so the ESP32 stays on under a
  running program.
- Off, and bit 0 (an OUT to the 8251: MTERM's reset, a dialer's
  off-hook): `modem_power(True)`.
- On, line not up: bit 3 (core 1 saw Zimodem's `READY.` and brought the
  line up itself) marks it up; failing that, `MODEM_BOOT_MS` after power-up
  `tsbus.modem_line(True)`. What the 8251 sent meanwhile (an off-hook's
  init, a terminal's `AT`) waited in `tsbus`'s ring and goes as the line
  comes up.
- On, not off-hook, and unused for the idle time: `_modem_off`.

Nothing for mode "off". On proto1 (2026-10-12) MTERM/T loaded from the SD
card, its reset powered the ESP32, and it dialed, connected and hung up
with no other step. `board_v3_hosttest.py` pins the timing: status polls
alone don't wake it, bit 3 brings the line up with nothing told to tsbus,
the 8 s fallback, polling or off-hook keep it, ten idle minutes stop it.

### `_M_STATES`, `modem_status()`

The 2050 states' names, and for `tpi:modem` `(mode, ESP32, line, calls,
connects, flow)`: the ESP32 "off", "starting" (powered, the line not yet
up) or "on"; the line state in 2050 mode, "-" in Hayes mode;
`m_dials` and `m_connects` from `tsbus.stats()`; flow is `m_flow` as a
bool, Hayes mode's flow control (`modem_flow`).

### `modem_flow(on)`

`tsbus.modem_flow(on)`, for `tpi:modem flow on`/`off`: in Hayes mode the
card pauses Zimodem with XOFF when its receive ring is half full and
resumes it with XON. For a program that has sent Zimodem `ATF1` and dials
with X (`ATDTX`; PicoTerm). Not saved, and off again after any `modem_start` (#301).

### `esp_boot(download)`

Restart the ESP32-C3: `tsbus.modem_line(False)`, EN low, IO9 set
(`modem_download`), 50 ms, EN high. With `download` the ESP32's ROM starts
its serial loader (IO9 low as it leaves reset), for installing Zimodem
through `tsbus.esp_relay`; without it Zimodem starts. The idle logic's state
is set to "powered, not up" (`_m_powered`, `_m_up`, the times), so
`modem_service` neither switches it off at once nor sends to it before
Zimodem's `READY.` (or `MODEM_BOOT_MS`). `tools/zimodem-install.py` and the web updater's modem step
call it.

### `modem_download(on)`

IO9 held low (`True`) or released. The ESP32 reads IO9 as it leaves reset,
so this takes effect at the next `modem_power(True)`: low boots its ROM's
serial downloader, for installing Zimodem, instead of the firmware.

### WiFi downloads: `ESP_BOOT_MS`, `ESP_JOIN_MS`, `ESP_FIRST_MS`, `ESP_IDLE_MS`

For `tpi:wifi` and `tpi:net` ([tspico-commands.md](tspico-commands.md#wifipre-cmd),
[docs/v3-wifi-archive-proposal.md](../../v3-wifi-archive-proposal.md)), core
0 borrows UART0 from tsbus for one command and talks to Zimodem itself.
`AT&G"url"` fetches a file. In stream mode (`ATS45=3`) Zimodem sends
`[ 0 size ]`, CR LF, then the bytes, with no checksum. It refuses a reply
with no Content-Length, which a plain file on archive.org has. There is no
flow control, so the bytes are collected into RAM and written to the card
after: writing flash while receiving lost 2.8 KB in the spike.
`src/test/wifi_get_harness.py` proved the path on board 1 (2026-11-08),
under the firmware's own heap, cold and warm, byte-exact.

- `ESP_BOOT_MS` 8000: EN high to Zimodem's `READY.`. On board 1 it came
  at 2.8–3 s, already joined.
- `ESP_JOIN_MS` 10000: from there to an address (`ATI2` not `0.0.0.0`).
- `ESP_FIRST_MS` 15000: `AT&G` to the header. 3–5 s were seen; Zimodem
  makes the TLS connection and follows archive.org's redirect first.
- `ESP_IDLE_MS` 4000: a stall in the data that ends a fetch as cut short.

### `WifiError`

The exception every WiFi function raises; `str()` is the message the
2068 is shown ("Not on WiFi", "Download failed", "Too big: *n* bytes",
"Modem in use", "No answer from the ESP32", "Can't join *name*"…).

### `_esp_wait(u, want, ms, buf)`

Reads UART0 into `buf` until `want` or `ERROR` is in what came, or `ms`
pass; returns the bytes. Only the last `len(buf)` bytes are kept (the
newer half moves down when it fills), because the ESP32's ROM prints
about 280 bytes at power-up before Zimodem's `READY.`. A 256-byte buffer
that stopped when full missed it (the harness's first cold run). Sleeps
5 ms between empty reads.

### `_esp_cmd(u, line, ms=1500)`

Drains UART0, sends one AT line with CR, and returns the reply through
`OK` or `ERROR`.

### `_esp_address(u, join_ms)`

`ATI2` every 500 ms until a reply line has three dots and isn't
`0.0.0.0`; that address, or `None` after `join_ms`.

### `_esp_open()`

UART0 for core 0, the ESP32 answering; returns the `machine.UART`.

1. 2068 mode with a call (`tsbus.stats()["m_state"]` not on-hook):
   `WifiError("Modem in use")`, with nothing touched. UART0 carries the
   call.
2. `tsbus.modem(False)`: core 1 leaves UART0 and its DMA alone.
3. `UART(0, 115200, tx=44, rx=45, timeout=0, rxbuf=4096)`: the 4 KB ring
   is the only allocation of any size.
4. ESP32 off (`_m_powered` False): `esp_boot(False)`, then wait for
   `READY.` (`ESP_BOOT_MS`); none, `WifiError`. Seen, the line is raised
   at once (`tsbus.modem_line(True)`, `_m_up`), since `modem_service`
   would otherwise wait `MODEM_BOOT_MS` for a `READY.` that this read
   took.
5. `ATE0`.

Any failure closes it again (`_esp_close`) before re-raising.

### `_esp_close(u)`

Zimodem back as a program expects it, `ATS45=0` and `ATE1` (its defaults:
a Hayes program shouldn't find stream mode on), after 200 ms for the tail
of a cut-short stream. Then `u.deinit()`, `_m_last` now (the idle
power-off counts from the fetch), and `modem_start(_m_mode)`: tsbus takes
UART0 back. In "off" mode that powers the ESP32 off again, so each fetch
boots it.

### `wifi_get(url, buf)`

Fetches `url` into `buf`; returns its length. `_esp_open`, an address
(`ESP_JOIN_MS`; none, "Not on WiFi"), `ATS45=3`, then `AT&G"url"` and the
header within `ESP_FIRST_MS`. An `ERROR` is tried up to 3 times, 1 s apart:
just after a cold boot the first `AT&G` once answered `ERROR`, and the
same fetch 3 s later worked (2026-11-08; why wasn't found). Bigger than
`buf`: "Too big", and nothing more is read. The data goes straight into
`buf`'s memoryview; a stall of `ESP_IDLE_MS` before `size` bytes is "Download
cut short". `_esp_close` always runs. On board 1, 339 bytes took 3–9 s
(cold), 8 KB 5–7 s, 46 KB 10–12 s.

### `wifi_status()`

Zimodem's address, or `None` (a 2 s wait for one).

### `wifi_join(ssid, password)`

`ATW"ssid,password"` (12 s for its `OK`), then an address within 3 s,
then `AT&W` to save it as Zimodem's default. Returns the
address. No `OK` or no address: "Can't join *ssid*", and nothing saved. A
`"` in either is refused before anything is sent, since it would end the
AT string. The waits are short so that a cold boot (3 s), the join and
the address fit the 2068's ~19.9 s wait.

### `_joy_pin`, `_joy_buf`

`_joy_pin`: `Pin(_IOX_INT)` with its IRQ set while the joystick is
answered, `None` otherwise. `_joy_buf`: the one-byte buffer every port 1
read goes into, so the handler allocates nothing.

### `kempston_byte(p1)`

Port 1 as the Kempston interface's byte. The DE-9's six switches are port
1's bits 0–5 (up, down, left, right, fire 1, fire 2; tspico-hardware
`gen_memory.py`), pulled up to 3.3 V and low while pressed. The Kempston
byte is 000FUDLR with 1 = pressed: right bit 0, left 1, down 2, up 3, fire
4. Fire 2 is a second fire button, also bit 4: bit 5 is left 0, because
games that look at the whole byte take bits 5–7 set for no interface.
Nothing pressed: 0.

### `_joy_read(_pin=None)`

`_joy_pin`'s IRQ handler (and the read `joystick` and `joystick_service`
make): port 1 into `_joy_buf` over I2C0, then
`tsbus.kempston(kempston_byte(...))`. The IRQ is MicroPython's soft kind,
so the handler is a scheduled callback that runs between bytecodes on core
0, never inside another I2C transfer (the reasoning at `_port0`). If the
expander doesn't answer, nothing changes and nIOX_INT stays low, which
`joystick_service` sees. The 2068 never waits for this: core 1 answers 1Fh
from the byte it was last given.

### `joystick(on)`

`True`: `_joy_pin` made, its IRQ on the falling edge, and the switches read
at once, since a change before now left nIOX_INT low with no edge to come.
`False`: the IRQ off and `tsbus.kempston(None)`, so 1Fh goes unanswered.
`TS2068_IO` calls it at boot with `config.ini`'s `KEMPSTON`.

Tested on the second v3 board (2026-10-12; the 2068 not connected): each
direction held alone gave its bit (up 8, down 4, left 2, right 1, fire 16),
and in a 30 s watch every movement reached `tsbus` through the IRQ within
one 10 ms sample. The first proto1's socket never changed port 1: its DE-9
footprint was found to need a redesign (the second board has the socket
mounted on the back). `IN 31` from the 2068 is not yet tested.

### `joystick_service()`

From `TS2068_IO`'s idle loop: if nIOX_INT is still low, `_joy_read`
again. That catches a read the IRQ handler couldn't finish. A change of
the SD card switch or nBUSAK_L (also port 1) that nothing else has read
does the same: harmless, the same byte is set again. One GPIO read per
pass otherwise.
### `speech_start(volume, rate, ports=True)`

Speech on, from `TS2068_IO` at boot with `config.ini`'s `SPEECH_VOLUME`,
`SPEECH_RATE` and `SPEECH_PORTS`:
1. `tsbus.speech(True, rate)`: the chip reset, the two `spk_pwm` state
   machines on PIO2 (the audio pins) and the two DMA channels set up, core 1 filling the ring ([tsbus.md](tsbus.md#speech)).
2. `tsbus.speech_volume(volume)`.
3. `tsbus.speech_ports(ports)`: OUT 17 / IN 37 as David's speech board.
4. `speech.load_exceptions()`: `/speech.txt`'s words.

Returns how many words step 4 read. `TS2068_IO` catches anything it raises
(logged at level 2), so speech can never stop the boot. `TS.speech` is
imported here, not at the top, so it only loads on a board with speech.

### `say(text)`

`tpi:say`'s speaker. Empty or blank text calls
`tsbus.say(None)`: silence at once, the queue dropped. Otherwise
`speech.allophones(text)` goes to `tsbus.say`. Returns `(queued, in the
text)`; fewer queued means the 1024-allophone queue was full. An unknown
`[NAME]` raises `ValueError` from `speech.allophones` before anything is
queued. `OSError` if speech isn't on (`tsbus`'s "speech off").

### `LED_PERIOD_US`, `LED_BRIGHTNESS`

10 000 µs, the dimmer's period (100 Hz, no visible flicker), and 5, the
default on-time in percent. D4 on a 100 Ω resistor is far too bright lit
continuously: the bring-up firmware dims it with a 2.5 % step PWM; 25 % was
still too bright on the card (2026-10-10), 5 % is David's choice.
`config.ini`'s `LED_BRIGHTNESS` overrides it (`led_brightness`).

### `early_init()`

`tsbus.start()`: the clock to 250 MHz, the bus programs, core 1's loop. The
2068 stays held in reset until `start_memory`. The safe pin state was set in
C at start-up ([board-v3.md](board-v3.md#board_initc)), so there are no pins
to set here.

### `_served`, `_boot_stale`, `_keys(rom_sm, bank_sm)`

`_served` is what the 2068 is served now, `((boot mem, slot), (dock mem,
slot))`, set by `start_memory` and `map_slots`; `None` before the boot.
In cartridge dock mode the dock pair is `None`: nothing is served there,
and a later dock compares unequal, so it's loaded.
`_cart` is set by `dock_cart`: cartridge dock mode, the dock is a
cartridge in the 2068's own dock slot and DOCK serving stays off.
`_boot_stale` is true once `write_slot` has rewritten the file of the slot
booted now, so the 2068 runs an older copy of it than the file holds;
`start_memory` and the ROM reload in `map_slots` clear it. It is a flag
apart from `_served`, not a `None` boot pair there, so that a `tpi:dock`
(which also calls `map_slots`) leaves the ROM alone.
`_keys` cuts v2's two words into those pairs: boot from `rom_sm` bits 0–1
and `bank_sm` bits 0–3, dock from bits 2–3 and 4–7.

### `BLOCK_SIZE`, `BLOCK_BUF`, `_buf`, `_zeros`

`BLOCK_BUF` is the card's one block buffer, a `bytearray(BLOCK_SIZE)` made
at import, while the heap is clean; `BLOCK_SIZE` is 49152 + 8. `_buf` is
`memoryview(BLOCK_BUF)[:SLOT_SIZE]`, its first 32K: every slot passes
through it (a ROM, each half of the dock, a RAM dock being saved).
`tspico.py` hands `BLOCK_BUF` to `tspico_io` (1203), where `BLOCK` lends its
front to the LOAD and SAVE data blocks ([tspico_io.md](tspico_io.md#blockn)).
`tpi:net` borrows all of it for a download (`wifi_get`). A tape over 49,160
bytes (10 of the 2,300 in the item) gets a buffer of its own on a card with
the PSRAM (`PSRAM_HEAP`) and is refused on one without (David chose that
over a 64K buffer held for good, 2026-11-08, before the PSRAM).

Why at import: once the firmware runs, the heap (172K, about 100K free) has
no 64K block, and a 32K one isn't certain either. On the card `tpi:dock`
failed with `MemoryError` building a 64K dock image (2026-10-10), and step
1's first version had already failed the same way at boot. After a
300-file folder had been listed, a 35000-byte LOAD found no block of its
size and streamed from the file instead, running dry 94 times (Report R),
and the SAVE of the same block gave Report 6 (2026-11-06, #384). Why 48K +
8: any block of the 2068's 48K of RAM fits, SAVE's (content + flag, two
session bytes and parity, `blen + 4`) and LOAD's (content + parity). Why one
buffer: its users never overlap. Each takes it and is done with it inside
one command, and the slot code and the transfers are never in the same one.
It costs 16K more than the 32K `_buf` it replaced. A bigger block still
allocates its own, as before. `_zeros` is 1K of zeros, loaded 32 times to
clear an empty half.

### `PSRAM_HEAP`

`True` when the GC heap is over 512K (`gc.mem_free() + gc.mem_alloc()`,
read once at import): a card with U22, the 8 MB PSRAM, fitted. Its heap is
1,188,480 bytes (about 1 MB of it in the PSRAM,
[board-v3.md](board-v3.md#tspico_v3_psram_reserve-tspico_v3_psram_reserve));
a card without has 172K. On CPython (the host tests), where `gc` has no
`mem_free`, it is `False`.

Why: on the big heap a buffer over `BLOCK_SIZE` can be made when it is
wanted instead of being held for good. A 64K `bytearray` takes 4.6 ms and a
256K one 18.6 ms (measured 2026-11-09, both placed in the PSRAM); a full
`gc.collect()` takes 3–20 ms. `NET_GET` uses it for a tape over 48K. A
`MemoryError` there is still answered as "too big", so a tape that won't
fit is refused, not half-fetched.

### `slot_path(mem, slot)`

`"/slots/Fnn.bin"`, `"/slots/Snn.bin"` for `MEM_SRAM`, or
`"/sd/slots/Fnn.bin"` for `MEM_SD` (the card's own file, not the flash slot
that may stand in for it).

### `_slot_file(mem, slot)`

The path of the 32K file that serves the slot, or `None`. For `MEM_SD` it
tries the SD card's file, then flash slot nn. A file that isn't 32K counts
as missing (`os.stat`).

### `read_slot_into(mem, slot, buf)`

Reads a slot's 32K into `buf` (a 32K `bytearray` or `memoryview`) in place,
and returns the path it read (`_slot_file`). Returns `None`, `buf`
untouched, if there is no 32K file. For `MEM_SD` the path tells the callers
whether flash stood in.

### `_stood_in(mem, slot, path)`

The note "no SD slot n: used flash slot n" when a `MEM_SD` slot was read
from flash (its path isn't under `SD_SLOTS_DIR`), else `None`. `boot_rom`
and `load_dock` return it.

### `rom_slot_empty(mem, slot)`

`True` if the slot has no 32K file; for `MEM_SD`, neither on the SD card
nor in flash. `MEMBOOT` asks it first, so that
`tpi:boot` to an empty slot is refused, rather than `boot_rom` quietly
falling back to another ROM ([tspico-commands.md](tspico-commands.md#membootpre-cmd)).

### `clear_sram_slots()`

Deletes every `S*.bin` in `SLOTS_DIR`, quietly if there is none: the SRAM
slots start empty at every boot.

### `boot_rom(rom_sm, bank_sm)`

Reads the ROM to boot into `_buf`, and returns a note if it isn't the one
asked for (else `None`). The memory is `rom_sm` bits 0–1, the slot
`bank_sm` bits 0–3.

1. That slot's file. For `MEM_SD`, flash slot nn if the card has none,
   with `_stood_in`'s note.
2. Missing: flash slot 1, with the note "no ROM in flash slot 7: booted
   flash slot 1" ("SD slot 7" for MEM 3).
3. Missing too: `ROM_FILE`, "no ROM in … or flash slot 1: booted
   /rom/TSPICO-23.ROM". If slot 1 itself was asked for, the note just says
   "no ROM in flash slot 1".

At boot, an SRAM boot slot always falls back, because the SRAM slots were
just cleared; on v2 that boots an empty chip and hangs the 2068. A missing
`ROM_FILE` at the last step raises.

### `load_dock(rom_sm, bank_sm)`

Loads the dock slots into the DOCK image, a 32K half at a time through
`_buf` and `tsbus.load_at`. The memory is `rom_sm` bits 2–3, the slot
`bank_sm` bits 4–7. The low half is the dock slot. For an even slot the
high half is the next slot, as v2's 64K cartridge spans two consecutive
slots numbered by the even one.

A half with no file is zeros, loaded from `_zeros`, as an empty v2 slot
reads. It is not a mirror of the other half: the AROS cartridges in the
base image keep everything in the upper half (8000h–FFFFh), and a mirror
would copy them to 0000h too. An odd dock slot fills the low half only.
Slot 0 is the 16K Spectrum ROM, zero-filled, so the default dock has it at
0000h–3FFFh for ZX48 mode. The caller turns DOCK serving off around it if
the 2068 is running. Returns `_stood_in`'s note if a `MEM_SD` half came
from flash, else `None`. Each half is looked up on its own, so a 64K
cartridge can have one half on the SD card and the other from flash.

### `save_ram_dock(dock)`

`dock` is a `(mem, slot)` pair. For a RAM dock (`MEM_SRAM`), it writes the
DOCK image, with the Z80's writes in it, back to `Snn`, and `Snn+1` for an
even slot. It goes a 32K half at a time, through `tsbus.read` into `_buf`,
and makes `/slots` if need be. A flash dock: nothing. `map_slots` calls it
before a dock switch, so switching back finds the data, as v2's SRAM keeps
it until power-off. About 64K of flash writes, roughly a second.

### `_reads(served_mem, mem)`

True if a slot served from `served_mem` may have come from a file of
`mem`: the same memory, or `MEM_SD`, whose flash slot of the same number
stands in when the SD card has none (`_slot_file`). `write_slot` asks it
of the dock and the boot slot. For `MEM_SD` it can be true when the SD
file was the one read; reloading then costs a copy and changes nothing.

### `write_slot(mem, slot, path)`

`tpi:blkrcv` on the v3 card, called by `SLOT_WRITE`. It writes the image at
`path` (`MOUNT_FILE`'s `/TMP/temp.bin`) into slot `slot` of `mem`, 32K at a
time through `_buf`:
- up to 32K fills one slot, zero-padded (from `_zeros`, without another
  buffer);
- up to 64K (a `.DCK` after `DCK_IMAGE`) fills an even slot and the next;
- an empty image, one over 64K, or a 64K one for an odd slot or slot 15:
  `ValueError`, nothing written.

If the slots written are in the dock now (`_served`, `_reads`), it reloads
them live: `tsbus.dock(False)`, `load_dock`, `tsbus.dock(True)`. In
cartridge dock mode no slot is in the dock, so nothing is reloaded and
DOCK serving stays off. A booted
slot is left running: the 2068 runs from the SRAM copy, and the new ROM
takes effect at the next boot or `tpi:boot`. For the `tpi:boot`,
`write_slot` sets `_boot_stale` when the booted slot (`_served[0]`, again
through `_reads`) is one it wrote: `MEMBOOT`'s `map_slots(…, reboot=True)`
then loads the slot even when it names the slot booted now, which is what
`romupd3`'s "Boot to ROM m,s NOW" and `dckupd3`'s warning promise. Until
2026-10-13 nothing did, and the old ROM ran until a power cycle. If the
fallback ROM is running instead (the booted slot was empty, `boot_rom`),
writing flash slot 1 doesn't set it *(an edge left alone)*. Returns what was written for the message
("Flash slot 5", "SRAM slots 12-13"). Writing a slot took 0.22 s on proto1.

### `start_memory(rom_sm, bank_sm)`

`clear_sram_slots()`, then `tsbus.hold(True)`:
1. `boot_rom` into `_buf`, then HOME from its first 16K and EXROM from the
   rest (`tsbus.load`);
2. `load_dock`;
3. `tsbus.dock_writes` on for a RAM dock, off for a flash one (v2's flash
   chip ignores the Z80's writes);
   in cartridge dock mode (`_cart`) steps 2 and 3 are skipped;
4. EXROM and DOCK chunks served (`exrom(True)`, `dock(True)`, or
   `dock(False)` in cartridge dock mode, which leaves dock reads to the
   cartridge), then
   `serve(True)` (/BE live) and `hold(False)`: the 2068 is released into the
   new ROM.

`_served` is set (its dock `None` in cartridge dock mode) and `_boot_stale` cleared. Serving is on before the
release, so the Z80's first fetch is answered. Returns `load_dock`'s note, else `boot_rom`'s (also
printed, `[board] …`), which `TS2068_IO` logs at level 2. A missing `ROM_FILE` with no slot to
boot raises, and `main.py` logs it: the 2068 stays in reset.

Checked on proto1 (2026-10-10), with `/slots` from `build-flash.py --slots`:
- ROM 2.3 boots from `F01.bin`, and `CAT` and a LOAD work;
- a one-shot boot of empty slot 7 comes up in ROM 2.3, and `config.ini`
  goes back to slot 1;
- a one-shot boot of slot 2 runs ZX Diagnostics.

No shadow boot: the 2068 is held from power-on until here, rather than
running a ROM while the firmware loads (a choice made 2026-10-10, step 4.3).
The cost: SCLD bank registers survive a Z80 reset, so a card swapped in
under a running 2068 can boot to a blank screen until the 2068's own reset
or a power cycle *(seen once on hardware)*.

### `map_slots(rom_sm, bank_sm, reboot=False)`

`tpi:boot` and `tpi:dock`: show the 2068 what the two words now say,
comparing them with `_served` so that only what changed is loaded, through
`_buf`.

1. **Cartridge dock mode** (`_cart`): `save_ram_dock` for the dock being
   left, if one was served, then `tsbus.dock(False)`, and nothing is
   loaded. The dock pair becomes `None`. `path_d` never pulls /BE, so with
   DOCK serving off the card is off the bus for dock chunks, and the
   Z80's dock writes aren't stored ([tsbus.md](tsbus.md)).
   **Otherwise, the dock changed** (or it was `None`): first `save_ram_dock` for the dock being left.
   Then `tsbus.dock(False)`, `load_dock`, `tsbus.dock_writes` for the new
   dock's memory, and `tsbus.dock(True)`. It's live, as v2's `tpi:dock`:
   the 2068 isn't reset. With DOCK serving off for the copy, a read sees
   an empty dock, never half the new one, as `tsbus.switch` does.
2. **The ROM changed**, or `reboot` (`MEMBOOT` passes it) with
   `_boot_stale` set (`write_slot` rewrote the slot booted now): `boot_rom`
   into `_buf`, then `tsbus.switch(home=, exrom=)`, and `_boot_stale` is
   cleared. The 2068 is held `RESET_MS` (200 ms) and starts cleanly in
   the new ROM, rather than running a mix of the two (v2 switches under the
   running Z80; [docs/v3-slots-proposal.md](../../v3-slots-proposal.md),
   decision 2). A `tpi:boot` to the slot booted now with nothing rewritten
   loads nothing and doesn't reset. `MEMDOCK` leaves `reboot` off, so a
   dock change after a write to the booted slot doesn't reset the 2068
   into the new ROM unasked.

`_served` is updated. Returns `boot_rom`'s note, else `load_dock`'s, or
`None`: `MEMDOCK` turns a note into its second line, "No SD slot: used
flash". `MEMBOOT` has already refused an empty slot.

Checked on proto1 (2026-10-10), from BASIC, reading the dock with
`OUT 244,16: PRINT PEEK 32770: OUT 244,0`:
- `tpi:dock CODE 2,10`, `2,12` and `2,0` gave 115, 40 and 17, with no reset;
- a POKE into the flash dock was ignored;
- a POKE into RAM dock `1,4` read back 99, and still did after
  `tpi:dock CODE 2,0` and back;
- `tpi:boot CODE 2,2` reset into ZX Diagnostics, and `CODE 2,7` was
  refused.

### `dock_cart(on)`

Sets `_cart`, as on v2. It takes effect at the next `map_slots` (or, at
boot, in `start_memory`), which turns DOCK serving off and leaves it off;
the first `map_slots` after it's cleared loads and serves the dock again,
because `_served`'s dock is `None`.

### `make_mq()`

`tsbus.MQ()`, with both queues emptied (`get` while `rx_fifo()`,
`exec("pull (noblock)")` while `tx_fifo()`), as a new v2 state machine's
FIFOs are empty. The status byte is left as it is: `ACTIVATE_MQ` sets BUSY
itself.

### `restart_mq(MQ)`

Nothing: core 1 is always serving.

### `card_present()`

The detect switch: `True` with a card in, `False` without, and `None` if the
expander doesn't answer (an `OSError`), when only a mount can tell. One
I2C read of input port 1, about 100 µs.

### `sd_card_ready()`

`ACTIVATE_SD` asks this before it touches an SD line.

- `card_present()` is `None`: the socket is powered (`sd_power(True)`) and
  `True`, and the mount finds out.
- `False`: `_cd_since` cleared and `False`, so `ACTIVATE_SD` fails at once
  and the socket is never clocked. If the socket was still powered (the
  card was pulled while mounted, or the last mount never got to
  `sd_release_bus`), `sd_power(False)` releases its lines and switches it
  off first. Otherwise nothing but the switch read: lines are only driven
  while the socket is on.
- `True`: `_cd_since` set if this is the first time the card is seen, then
  `sleep_ms` for whatever is left of `SD_SETTLE_MS`, then `sd_power(True)`
  (which waits `SD_ON_MS` if it had to switch the socket on), then `True`.
  A card in for longer goes straight through. One taken out and put back
  settles again.

Why (2026-10-10): two cards died on the card the moment they went into its
socket, each resetting the RP2350B (and so the 2068). The firmware used to
find out whether a card was there by trying to start one. It clocked an
empty socket for about 3.6 s every time it looked, with CS, SCK and MOSI
driven, and a card going in could meet live lines before its VDD contact
made, which can power it through its I/O pins. The board measured healthy
afterwards, and the dead cards read 190 Ω across their supply (a good one
about 6 kΩ). With this function and `sd_release_bus` in place, three hot
inserts were clean: USB only with the firmware stopped and with it running,
and in the 2068. No reset, and the cards stayed cool
(tspico-hardware [#21](https://github.com/factus10/tspico-hardware/issues/21)).
proto2 adds what #21 asked for, switched power for the socket (`sd_power`).
The switch is also a faster and surer "no card" than a mount's timeout.

### `sd_power(on)`

The socket's power switch, bit 6 of port 0 (`_X_SD_PWR`) through `_port0`.

- On: nothing if it is already on (bit 6 set in `_out0`). Otherwise it
  sleeps for whatever is left of `SD_OFF_MS` since `_sd_off_at`, sets the
  bit, and sleeps `SD_ON_MS` so VDD is up before the caller's first clock.
- Off: `_sd_lines_free()` first, always; then, if it was on, the bit
  cleared and `_sd_off_at` set.

The order is the point: a line driven into an unpowered card can power it
through its I/O pins, which is what killed the two cards of #21. Releasing
the lines before the power goes, and switching it on only after the lines
have been inputs since the last release, means no driven line ever meets a
card without VDD. On proto2 the card's pull-ups R34-R37 are on the switched
rail too, so with the socket off nothing at all holds the card's pins up.

Why (#262, 2026-11-08): proto2 added U32, enabled by `SD_PWR_EN` with R43
pulling it off. Until this, the firmware left bit 6 an input (`board_init.c`
set the direction to C0h), so on a proto2 board the socket never had power
and every mount failed with `OSError(19, 'no SD card')` while the switch saw
the card. Checked on a proto2 board at the REPL: with bit 6 an input, no
mount; with it an output and high, the card mounted and listed. A current
limit at 0.45 A also means a card that latches up no longer pulls +3V3 down
and resets the RP2350B. Not done: power-cycling a card that won't mount
(off, `SD_OFF_MS`, on, retry once), which the issue suggests; `ACTIVATE_SD`
retries without it.

### `_sd_power_off_at_import()`

Runs once, when the module is imported. A soft reset (Ctrl-D, or `main.py`
starting again) restarts `_out0` at A0h, but the expander keeps its output
register: if a card was mounted, the socket is still on, and the LED's next
write would switch it off from the shadow without releasing the SPI pins.
So it reads output port 0, and if bit 6 is set, frees the four lines, then
writes back the same byte with only bit 6 cleared, and sets `_sd_off_at`.
After a power-on or a UF2 flash `board_init.c` has already left it off, and
the read is all it does. No expander answering: nothing. This makes `_i2c`
at import rather than on first use.

### `sd_take_bus()`

Returns `tsbus.MQ()` and changes nothing: the SD card has its own pins, so
the bus, its queue and the 2068 carry on. `ACTIVATE_SD` keeps it as `MQ`.

### `sd_cs()`, `sd_spi()`

`Pin(37, OUT, value=1)`: driven high, so the card is deselected from the
first instant; `SDCard` drives it from there. And
`SPI(0, sck=Pin(38), mosi=Pin(39), miso=Pin(32))`.

### `sd_release_bus()`

After every unmount: `sd_power(False)`, so the lines are released, then the
socket is switched off. Every command powers the card for its own mount
(`sd_card_ready`) and leaves it off. `tools/pico-serial.py --sd` mounts the
same way, `sd_card_ready()` first.

### `_sd_lines_free()`

CS, SCK, MOSI and MISO become plain inputs with no
pulls (`Pin(p, IN, pull=None)`), the state `board_init.c` leaves them in at
power-on. Nothing drives the socket between commands. R34 holds CS high, so
a card that is in stays deselected, and R35 holds MISO; SCK and MOSI float
behind their 33 Ω resistors. On proto2 R34 and R35 are on the switched rail,
so with the socket off they hold nothing up either. No pull-downs: RP2350 erratum E9 can latch a
pad with input and pull-down both on. Making the pins inputs takes them
from SPI0, which until 2026-10-10 went on driving SCK and MOSI after every
unmount, while CS was driven high. Called by `sd_power(False)` and
`_sd_power_off_at_import`.

### `ExpanderLED`

D4 behind the expander, with `Pin`'s `value`, `on`, `off` and `toggle`, so
`led` is used the same way on both boards. Dimmed: while on, a periodic
`machine.Timer` lights it every `LED_PERIOD_US` and a one-shot timer turns
it off after the on-time. That is two I2C writes (about 100 µs each) a
period whatever the brightness, and none while it is off: both timers are
stopped. The callbacks are soft (run between bytecodes on core 0), so a long
C call there stretches a period; that is a flicker, not a fault.

| Method | What |
|---|---|
| `ExpanderLED.__init__()` | off; on-time from `LED_BRIGHTNESS`; the two callbacks bound once, so the timer callbacks allocate nothing |
| `ExpanderLED._write(lit)` | only when `lit` changes: bit 5 of port 0 through `_port0`, low for lit, the other bits as they are. A failed write (no expander) is ignored: the LED is cosmetic |
| `ExpanderLED._light(t)` | the period timer: lit, and the one-shot re-armed for the on-time |
| `ExpanderLED._dark(t)` | the one-shot: dark |
| `ExpanderLED._stop()` | both timers stopped and dropped |
| `ExpanderLED._start()` | lit now; below 100 %, the one-shot and the period timer started |
| `ExpanderLED.brightness(pct)` | the on-time, `pct` % of the period; restarts the timers if on |
| `ExpanderLED.value(v=None)` | no argument: the logical state (0/1). Else on (`_start`) or off (`_stop`, dark), only on a change |
| `ExpanderLED.on()`, `ExpanderLED.off()`, `ExpanderLED.toggle()` | `value(1)`, `value(0)`, `value(not v)` |

### `make_led()`

An `ExpanderLED`.

### `led_brightness(led, pct)`

`led.brightness(pct)`. `TS2068_IO` calls it with `config.ini`'s
`LED_BRIGHTNESS`, which `LOAD_CONFIG` has checked is 1–100
([tspico-dispatch.md](tspico-dispatch.md#load_config)).

### `background(fn, args)`

`fn(*args)`, at once, on core 0: core 1 is `tsbus`'s. The caller waits for
it. `SAVE_LOG` from the idle loop is the only caller on v3; `BLINK_LED`,
which would never return, is not started (`HAS_CORE1`).

## Where comments and the code disagree

None known.
