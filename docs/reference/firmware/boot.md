# Boot, configuration and the build

Source: [`src/main.py`](../../../src/main.py) (all of it),
[`src/config.ini`](../../../src/config.ini),
[`src/manifest.py`](../../../src/manifest.py),
[`tools/gen-buildinfo.py`](../../../tools/gen-buildinfo.py),
[`tools/check-core1-ram.py`](../../../tools/check-core1-ram.py),
[`src/build-dev-mpy.sh`](../../../src/build-dev-mpy.sh),
[`.github/workflows/build.yml`](../../../.github/workflows/build.yml),
[`.github/workflows/manual.yml`](../../../.github/workflows/manual.yml),
[`.github/workflows/release.yml`](../../../.github/workflows/release.yml),
[`flash/manifest.json`](../../../flash/manifest.json),
[`tools/build-flash.py`](../../../tools/build-flash.py).

How the firmware gets onto a Pico and starts: the one file that is not
frozen (`main.py`, which picks the firmware and has the board set its pins), the
configuration file it and `LOAD_CONFIG` read, how the UF2 is built and
stamped, how a developer runs a changed `tspico.py` without rebuilding,
what CI checks on every push and what a release publishes, and the 512K
flash image of ROMs the 2068 runs from. What happens once `TS2068_IO`
starts is [tspico-dispatch.md](tspico-dispatch.md) and
[the boot flow](../flows/boot.md); the separate upgrade UF2 is
[upgrade.md](upgrade.md); the pins themselves are
[hardware.md](../hardware.md).

## Map

| Piece | What it is |
|---|---|
| `src/main.py` | `/main.py` on the Pico's flash: telemetry switch, the dev override, the board's pins and clock, the fatal-error wrapper |
| `src/config.ini` | `/config.ini`: nine settings, JSON |
| `src/manifest.py` | the freeze manifest: which modules go into the UF2 |
| `tools/gen-buildinfo.py` | writes `src/TS/buildinfo.py`, the build stamp |
| `src/dev_tspico.py`, `src/dev_extcmd.py`, `src/build-dev-mpy.sh` | the dev overrides |
| `tools/check-core1-ram.py` | `build-v3`'s check that the v3 card's core 1 never touches flash, from the linked ELF |
| `.github/workflows/build.yml` | every push that touches the firmware's inputs, and weekly on `main`: tests, ROM checks, the two v2 UF2s, the v3 UF2, artifacts |
| `.github/workflows/manual.yml` | every push that touches the user manual: the manual and quick guide PDFs (and the v3 card's) |
| `.github/workflows/release.yml` | a `v*` tag: the release assets |
| `flash/manifest.json`, `tools/build-flash.py` | the 512K flash image |
| `tools/pico-serial.py` | the USB console from a shell |

Symbols of `src/main.py`, in source order:

| Symbol | Line |
|---|---|
| `_telemetry()` | 27 |
| `log_msg` | 70 |

## `src/main.py`

MicroPython runs `/main.py` from the flash filesystem after `_boot.py`
has mounted it. It is deliberately **not** frozen into the UF2 (the
comment in `build.yml`'s staging step): a file on flash can be renamed or
deleted, or interrupted with Ctrl-C in Thonny, to stop the firmware
starting, which is how a developer gets a REPL on a board whose firmware
misbehaves. Everything else is frozen.

What it does, in order:

1. `import TS.tspico` — the whole frozen module is imported, which runs its
   top level: the constants and globals, the PIO programs' assembly, the
   build-stamp print ([tspico-state.md](tspico-state.md)). Nothing touches
   the bus yet.
2. `TS.tspico.TLM_ENABLED = _telemetry()`: the telemetry switch from
   `/config.ini`, set before any `TLM()` call so the first events of boot
   already follow it. Telemetry is the `TLM` event trace on the USB serial
   console ([DEVELOPER_GUIDE.md §8](../../DEVELOPER_GUIDE.md#8-the-tlm-telemetry-switch)).
   Before the 2026-09-30 audit (§4) `main.py` forced it on for every
   board; releases now ship it off.
3. **The dev override**: `from dev_tspico import TS2068_IO` — a
   `/dev_tspico.py` or `/dev_tspico.mpy` at the flash root, if there is
   one. If that works, `dev_tspico.TLM_ENABLED` is set to the same value
   (the flag was set on `TS.tspico`, which is not the module running; the
   comment records that this was missed once, in stage-9 testing, and the
   diagnostics silently vanished) and `[DEV] Using /dev_tspico override` is
   printed. `ImportError` (no file): `from TS.tspico import TS2068_IO`, the
   frozen firmware. `ValueError` — "incompatible .mpy file", a
   `/dev_tspico.mpy` compiled for another MicroPython (every MicroPython
   upgrade changes the bytecode version) — also falls back to the frozen
   module, with a message; before this a leftover override stopped
   `main.py` before the TS-Pico started.
4. `board.early_init()` (66–67, [board.md](board.md#early_init)): on v2
   the seven bus-control pins to their idle levels, the core to 1.20 V,
   then `machine.freq(270_000_000)`, the RP2040 at 270 MHz, which `main.py`
   prints. The PIO clock dividers are computed from it when `TS2068_IO`
   builds its state machines. (Until the board layer, step 4.1, the pins
   and the clock were set here; the pin table is now in
   [board.md](board.md#early_init).)
5. `print(freq())`.
6. `log_msg = ""`.
7. The run loop: `collect()`, then `TS2068_IO()`.

`TS2068_IO` does not return in normal operation; its own restart loop
recovers a dropped bus link up to three times a minute
([tspico-dispatch.md](tspico-dispatch.md#ts2068_io)). If it raises an
`Exception`, `main.py` appends `"[ticks_us] FATAL ERROR in TS2068_IO:"` and
the traceback to `/activity.log` (any failure to write is ignored), prints
the same to the console, and **breaks out of the loop**: `main.py` ends and
MicroPython drops to the REPL. The Pico is then quiescent — the LED stops,
the 2068 gets Report J on its next command — but the post-mortem is on
flash, readable with `tpi:log` after a restart or with Thonny. Before the
wrapper an exception (an `OSError` from starting core 1, say)
left nothing on flash at all. The `break` is there so the same exception
is not retried for ever. A `BaseException` that is not an `Exception`
(Ctrl-C from the host, a `CmdAbort` that escaped) is not caught: it ends
`main.py` at once with nothing logged.

### `_telemetry()`

`True` if `/config.ini` is JSON with `"TELEMETRY": true` (the JSON value
`true`, tested with `is True`, so `1` or `"yes"` do not count); `False` for
anything else, including a missing or broken file. Imports `json` inside
the function. Read once, at step 2. `LOAD_CONFIG` adds the key with
`False` when it is missing but never reads it.

### `log_msg`

`str`, `""`, then the header line of a fatal-error entry. Module-level only
because the `with` block assigns it; nothing reads it. Harmless.

## `config.ini`

`/config.ini` on the Pico's flash, JSON despite the extension — one
object, twenty-two keys. The shipped file is
[`src/config.ini`](../../../src/config.ini); the web updater writes it to
the flash with the other Pico files (`web-updater/build-payload.sh`), as
the release bundle's instructions do — replacing whatever settings the
board had. It is read at boot by `_telemetry`
(above) and `LOAD_CONFIG` ([tspico-dispatch.md](tspico-dispatch.md#load_config)),
which fills in any missing key, refuses a bad `ROM_SM`, and writes the
file back when it changed anything; `PICO_STATUS` is built from what
`LOAD_CONFIG` returns ([tspico-state.md](tspico-state.md#pico_status__init__self-init_values)).

| Key | Type | Shipped | Meaning | Read by | Written by |
|---|---|---|---|---|---|
| LOG_LEVEL | int 0–4 | 2 | lowest level `LOG` keeps (0 INFO … 3 CRITICAL, 4 SPECIAL) | `LOAD_CONFIG` → `TSP.LOG_LEVEL` | `LOAD_CONFIG` (default) |
| FW_VERSION | str | `"2.5.8"` | the firmware's version, for tools: `PICO_STATUS` ignores it and takes the module's own `FW_VERSION` | the web updater, to tell what a board runs (`web-updater/app.js` `readInstalled`, ~343–379; 1.1's file has none) | `LOAD_CONFIG` (default); the release |
| DCK_SLOT | int 0–15 | 0 | DOCK slot at power-on | `LOAD_CONFIG` → `TSP.DCK_SLOT`, `bank_sm` | `LOAD_CONFIG` (default) |
| DOCK_CART | bool | `false` | cartridge dock mode: the dock is a cartridge in the 2068's own dock slot, and the TS-Pico leaves dock reads alone | `LOAD_CONFIG` → `TSP.dock_cart` → `board.dock_cart` in `TS2068_IO` | `LOAD_CONFIG` (default, or a bad value replaced), `SET_DOCK_CART` (`tpi:dock CODE 0,3` and the codes that end it) |
| ZX_TAPE_COMPAT | bool | `false` | ZX48 mode loads with `LOAD_ZX_C` (the whole tape in RAM) | → `TSP.ZX_TAPE_COMPAT` | `LOAD_CONFIG` (default) |
| ROM_SM | int 5, 6, 9, 10 | 10 | `set_ctrl`'s word: DOCK memory × 4 + BOOT memory, 1 SRAM, 2 flash | → `TSP.ROM_SM` | `LOAD_CONFIG` (default; the one-shot), `MEMBOOT` (low bits) |
| ROM_VERSION | str | `"2.5"` | the release ROM, for the updaters (their `rom_version`); `tpi:info` shows it only for a ROM that doesn't send its version; nothing switches on it | → `TSP.ROM_VERSION` | `LOAD_CONFIG` (default) |
| ROM_SLOT | int 0–15 | 1 | BOOT slot at power-on | → `TSP.ROM_SLOT`, `bank_sm` | `LOAD_CONFIG` (the one-shot back to 1), `MEMBOOT` |
| VERBOSE | bool | `false` | `SEND_MSG` prints messages | → `TSP.VERBOSE` | `LOAD_CONFIG` (default) |
| TELEMETRY | bool | `false` | the `TLM` trace on USB serial | `_telemetry()` only | `LOAD_CONFIG` (default) |
| LED_BRIGHTNESS | int 1–100 | 5 | the LED's brightness, % | `LOAD_CONFIG` → `board.led_brightness` in `TS2068_IO` | `LOAD_CONFIG` (default, or a bad value replaced) |
| MODEM_MODE | `"2050"`, `"hayes"`, `"off"` | `"2050"` | the v3 card's TS2050 modem (v2 ignores it) | `LOAD_CONFIG` → `board.modem_start` in `TS2068_IO` | `LOAD_CONFIG` (default, or a bad value replaced), `MODEM` (`tpi:modem`) |
| MODEM_BAUD | int 0–115200 | 300 | the modem's received characters paced to this; 0, none | as `MODEM_MODE` | `LOAD_CONFIG` (default, or a bad value replaced) |
| MODEM_IDLE_MIN | int 1–1440 | 10 | the ESP32 off after this many minutes unused and on-hook | as `MODEM_MODE` | `LOAD_CONFIG` (default, or a bad value replaced) |
| SPEECH_VOLUME | int 0–100 | 35 | the v3 card's speech volume, % (v2 ignores the speech keys) | `LOAD_CONFIG` → `board.speech_start` in `TS2068_IO` | `LOAD_CONFIG` (default, or a bad value replaced) |
| SPEECH_RATE | int 50–150 | 100 | the speech chip's speed, %; its pitch moves with it | as `SPEECH_VOLUME` | as `SPEECH_VOLUME` |
| SPEECH_PORTS | bool | `true` | OUT 17 / IN 37 answered, as David's speech board | as `SPEECH_VOLUME` | as `SPEECH_VOLUME` |
| SPEECH_GREETING | str | `""` | said at power-on when the 2068 starts its own ROM (flash slot 1, default DOCK, no one-shot); `""`, none | `TS2068_IO`, after `board.speech_start` | `LOAD_CONFIG` (default, or a non-string replaced), `GREET` (`tpi:greet`) |
| AUTOMOUNT | str | `""` | a `.tap` mounted at power-on, its path from the card's top folder (`/GAMES/menu.tap`), so `LOAD ""` loads it instead of the menu; `""`, none. Both boards | `TS2068_IO` → `AUTO_MOUNT` | `LOAD_CONFIG` (default, or a non-string replaced), `AUTOMOUNT` (`tpi:automount`) |
| KEMPSTON | bool | `true` | the v3 card's DE-9 joystick answered at 1Fh (v2 ignores it) | `LOAD_CONFIG` → `board.joystick` in `TS2068_IO` | `LOAD_CONFIG` (default, or a bad value replaced) |
| PRINTER_AUTOLF | bool | `false` | the virtual printer ends lines with CR+LF from power-on. Both boards | `TS2068_IO` → `PRT.autolf` | `LOAD_CONFIG` (default, or a bad value replaced); `tpi:autolf` changes `PRT` only, not the file |
| PRINTER_AUTOPG | bool | `false` | the virtual printer adds a form feed every page length from power-on. Both boards | `TS2068_IO` → `PRT.autopg` | as `PRINTER_AUTOLF` (`tpi:autopg`) |
| PRINTER_SIZE | list of two ints, 0–255 each | `[80, 72]` | the virtual printer's columns (0: never wrap) and lines per page (0: no form feeds) from power-on. Both boards | `TS2068_IO` → `PRT.cols`, `PRT.lines` | as `PRINTER_AUTOLF` (`tpi:prnsz`) |
| PRINTER_STYLE | str | `"zmakebas"` | the form of LPRINT and LLIST text: `"zmakebas"` or `"plain"`. Both boards | `TS2068_IO` → `PRT.text.z` | `LOAD_CONFIG` (default, or a bad value replaced), `PRN_STYLE` (`tpi:prnstyle`) |
| PRINTER_BMP | list of two ints | `[512, 384]` | the size of COPY pictures from power-on: a width in `BMP_WIDTHS`, a height in `BMP_HEIGHTS`. Both boards | `TS2068_IO` → `bmp_size` | as `PRINTER_AUTOLF` (`tpi:bmp`) |

**The one-shot boot.** `tpi:boot CODE m,s` writes `ROM_SLOT = s` and
`ROM_SM`'s low bits `= m` ([tspico-commands.md](tspico-commands.md#membootpre-cmd)).
At the next power-on `LOAD_CONFIG` boots from that pair once and writes
flash slot 1 back to the file, so a ROM under test that hangs the 2068
is gone after one more power cycle. Hand-editing `ROM_SLOT` gives the same
one-shot. A permanent change of ROM means writing flash slot 1 itself
([flash/README.md](../../../flash/README.md#deploying)).

Nothing else writes the file at run time: `tpi:verbose`, `tpi:loglevel`,
`tpi:dock` and the printer settings last until power-off. The file is
opened by the relative name `"config.ini"` in `LOAD_CONFIG` and `MEMBOOT`,
which relies on the current directory being the flash root (it is at boot;
see `MEMBOOT`'s entry).

## The UF2: what is frozen, and the build stamp

[`src/manifest.py`](../../../src/manifest.py) replaces MicroPython
v1.29.0's `ports/rp2/boards/manifest.py`. The stock manifest freezes
`_boot.py`, `_boot_fat.py`, `rp2.py` and drivers for peripherals a stock
Pico might have (onewire, ds18x20, dht, neopixel, uasyncio); the TS-Pico
has none of those, and dropping them saves about 6 KB of flash and 20 KB
of RAM (the comment). It freezes:

- `_boot.py`, which mounts the LittleFS filesystem on the Pico's flash at
  start-up, and `rp2.py`, which provides `asm_pio` and `StateMachine`;
- the `TS` package: `__init__.py`, `tspico.py`, `buildinfo.py`,
  `tspico_io.py`, `sdcard.py`, `extcmd.py`, `printer.py`, `catalog.py`,
  `native.py`, `channels.py`, and the board layer, `board.py` and
  `board_v2.py` ([board.md](board.md)). `board_v3.py` is for the v3 card's
  build only, which freezes from `src/` with its own manifest
  ([board-v3.md](board-v3.md#manifestpy)).

`_boot_fat.py` was frozen once "for the SD card"; it is not SD support —
it mounts the Pico's own flash as FAT, formatting it if it is not, and
MicroPython runs it only in a build with USB mass storage, which this is
not (2026-09-30 audit, §3). **A new file under `src/TS/` needs a
`freeze()` line here and a `cp` line in both workflows' staging steps**,
or it is not in the UF2 and its import fails on the Pico (but not in the
host tests, which import from `src/`).

The upgrade UF2 has its own manifest, `src/upgrade/manifest.py`
([upgrade.md](upgrade.md)).

### `TS/buildinfo.py` and `tools/gen-buildinfo.py`

`gen-buildinfo.py` writes `src/TS/buildinfo.py`:

```python
COMMIT = "<git rev-parse --short HEAD>"
BRANCH = "<GITHUB_REF_NAME, or git rev-parse --abbrev-ref HEAD>"
DIRTY = True|False      # git status --porcelain -uno is non-empty
```

`tspico.py` imports it in a `try` and builds `BUILD_VERSION` =
`"<commit>[+dirty] (<branch>)"` from it, or `"unknown (no buildinfo)"`
when the module is missing (a hand build that skipped the step still
runs; [tspico-state.md](tspico-state.md#build_version)). It is printed at
import, logged by `LOAD_CONFIG`, and shown by `tpi:info`.

- In CI the checkout is a detached HEAD, so git says `HEAD` for the
  branch; the runner's `GITHUB_REF_NAME` is preferred, and a plain `HEAD`
  becomes `detached`.
- `-uno`: only tracked modifications make a build "+dirty". A plain
  `--porcelain` counted untracked files too, and CI clones MicroPython into
  the workspace, so every CI build said "+dirty" because of
  `?? micropython/`. Untracked files cannot reach the UF2 anyway.
- No timestamp, on purpose: two builds of the same commit make the same
  UF2, which matters in a repo that crc-checks its images. The build date
  is in MicroPython's own banner.
- A failing `git` gives `"unknown"`.

The file is generated and gitignored; the stamp replaced a hand-written
literal that had rotted.

## The dev overrides

A developer can run a changed `tspico.py` or `extcmd.py` without building
a UF2 ([DEVELOPER_GUIDE.md §5–6](../../DEVELOPER_GUIDE.md#6-the-dev-override-pattern)):

- **`/dev_tspico.py` or `/dev_tspico.mpy`** at the flash root replaces the
  frozen `TS.tspico`: `main.py` imports `TS2068_IO` from it (above).
  Inside it, `from TS.tspico_io import …` and the other `TS` imports still
  resolve to the frozen modules.
- **`/dev_extcmd.py`** replaces the frozen `TS.extcmd`: `TS2068_IO` tries
  `from dev_extcmd import EXT_SA_FUNCT` first (7248;
  [extcmd.md](extcmd.md)).
- To go back: delete the file and restart.

[`src/dev_tspico.py`](../../../src/dev_tspico.py) and
[`src/dev_extcmd.py`](../../../src/dev_extcmd.py) are kept **identical**
to `src/TS/tspico.py` and `src/TS/extcmd.py` (line endings aside):
[`dev_sync_hosttest.py`](../../../src/test/dev_sync_hosttest.py) fails CI
when they drift, and `build.yml`'s stamp step checks `tspico.py` again
with `cmp`. Before the check, `dev_tspico.py` was 1063 diff lines behind
and had none of the catalog, native or channel commands, so deploying it
silently took commands away. **Any change to `tspico.py` is copied to
`dev_tspico.py` in the same commit.**

**The `.mpy`.** MicroPython's parser needs a lot of RAM: once the file
grew past about 4 000–4 500 lines, parsing it at boot ran out of memory.
Bytecode compiled on the host skips the parser and is about 80 % smaller.
[`src/build-dev-mpy.sh`](../../../src/build-dev-mpy.sh) runs `mpy-cross`
(installed with `pip install mpy-cross==1.29.*`, matching the UF2's
MicroPython: bytecode v6.3) on `src/dev_tspico.py`, or a file given as its
argument, and writes the `.mpy` beside it. CI builds the same file with the
`mpy-cross` it built for the UF2 and uploads it as the `dev_tspico-mpy`
artifact. A `.mpy` built for another MicroPython is rejected at import
with `ValueError`, which `main.py` turns into "use the frozen module".

With both `/dev_tspico.py` and `/dev_tspico.mpy` on the flash, the `.py` is
loaded: MicroPython's importer looks for `name.py` before `name.mpy` in each
directory. Checked on a TS-Pico (MicroPython 1.29, #175): with only a
`probe.mpy` on flash, `import probe` loaded it; with a `probe.py` beside it, a
fresh import loaded the `.py`. So a stale `.py` shadows a fresh `.mpy`, and
DEVELOPER_GUIDE §5's rule is the one to follow: never have both. (Until #175
`main.py`'s and `build-dev-mpy.sh`'s comments said the `.mpy` was preferred.)

**The `/TS/` trap.** A folder `/TS/` on the flash makes MicroPython
resolve the whole `TS` package from it and stop looking at the frozen
modules; a partial copy there means `ImportError` and a Pico that does not
boot. That is why the overrides and the assets live at the root and in
`/assets/`, never under `/TS/` ([DEVELOPER_GUIDE.md §6](../../DEVELOPER_GUIDE.md#6-the-dev-override-pattern)).

## CI: `build.yml`

Runs on pushes to any branch and pull requests to `main` that touch
something the build reads, every Monday on `main`, and by hand; Ubuntu
24.04 (22.04 until 2026-11: GitHub began retiring that image on
2026-09-17). "Something the build reads" is every path except the ones the
`paths` filter negates: `site/`, `promo/`, `archive/`, `esp32/` and
`windows-updater/` (which have workflows of their own), the root and
`docs/` Markdown, `.claude/`, the release notes, and the user manual and
its tools, which `manual.yml` builds. `docs/manual/examples/` (tested in
step 5), `docs/reference/` (step 3) and `docs/rom-analysis/` (step 6) are
read by the build and stay in. Until 2026-10 it ran on every push, and the
Actions storage and runner time that cost are why it doesn't. The weekly run
exists for Pages: the `main/` channel takes the newest green `main` build
whose `tspico-firmware-uf2` hasn't expired, and without it a month of
docs-only commits would leave none. A branch whose head commit was
docs-only has no run for that commit; `pico-serial.py flash --branch`
says so (below). The steps, in order:

1. **The ARM toolchain**: `.github/actions/arm-toolchain`, a composite
   action. Arm's GNU toolchain 10.3-2021.10 (`arm-none-eabi` GCC 10.3,
   newlib included), unpacked in `~/arm-gnu-toolchain` and kept in the
   Actions cache under a key naming that version; on a miss it is
   downloaded from Arm, checked against a pinned SHA-256 (Arm publishes the
   MD5) and saved, its 61 MB of manuals left out. Then its `bin/` goes on
   `PATH`. It replaced apt's `gcc-arm-none-eabi` (10.3-2021.07 on 22.04),
   because the ~440 MB download from the runner's Ubuntu mirror stalled and
   failed the job (four times on 2026-09-30, three on 2026-11-05, with
   apt's retries and three 4-minute attempts each), and because 24.04's
   package is GCC 13: the version is pinned so the firmware's code doesn't
   change with the runner image. Everything else the build uses (`gcc`,
   `make`, `cmake`, `git`, `python3`, `zip`) comes with the runner image, so
   there is no apt step; **Tool versions** prints `cmake`'s, `gcc`'s and
   Python's. One catch: the toolchain's binutils is 2.37 (Ubuntu's apt
   package was 2.38), whose `ld --defsym` takes only numbers, `+` and `-`,
   and MicroPython passes the board's `PICO_FLASH_SIZE_BYTES` that way, which
   the Pico SDK gives RPI_PICO as `(2 * 1024 * 1024)`. So the v2 builds (the
   firmware in step 10 and the upgrade UF2 in step 11, here and in
   `release.yml`) run `make` with `CMAKE_ARGS=-DPICO_FLASH_SIZE_BYTES=2097152`
   in the environment, which the port's Makefile appends its own arguments
   to. The v3 board sets its 16 MB as a number in `mpconfigboard.cmake`.
2. **BASIC → TAP**: `tools/build-basic.sh` tokenizes every `basic/**/*.bas`
   with the vendored `zmakebas` (catches a `.bas` that will not tokenize).
   The outputs — `src/assets/*.tap` for the Pico's flash, `SD card/…` for
   the card — are gitignored. The paths the script reports are staged
   (not a glob: `SD card/` also holds committed `.tap` files) and uploaded
   as the `basic-taps` artifact, so a branch's programs can be tested
   without a local toolchain.
3. **Host tests**: 63 `src/test/*_hosttest.py` scripts on CPython, each
   running the real firmware modules with `machine`/`rp2` faked — including
   `reference_hosttest.py`, the test that keeps this reference current
   ([README](../README.md#keeping-it-current)), and `help_hosttest.py`,
   which keeps the `tpi:help` files (`SD card/help/`) in step with the
   dispatch table and `config.ini`'s keys; the manual's
   `manual_variants_hosttest.py` runs in `manual.yml` instead. They pin invariants that
   used to be checked only by flashing a UF2; they do not observe the Z80
   bus. One more runs after them: `web-updater/test/selfinstall_hosttest.py`,
   the web updater's serial self-install (`web-updater/selfinstall.py`) on a
   fake RP2040 — staging, the copier's parameter block, the refusals.
4. **The flash manifest**: `tools/build-flash.py check flash/manifest.json`
   (below).
5. **sjasmplus** v1.22.0, built from source (no Ubuntu package), then the
   **programmer's manual examples**: `docs/manual/examples/test_examples.py`
   (the Z80 routines against a simulated Pico) and `test_extcmd_host.py`
   (the example commands through the real `PROCESS_CMD`).
6. **ROM 2.4**, the previous release: `tools/build-rom.py --verify` assembles the fdd module and
   splices it onto the SYNC/BREAK layer's image (`src/rom/TSPICO-SYNC.ROM`), failing if any patch's "before" bytes or any
   anchor no longer match ([../rom/overview.md](../rom/overview.md)); then
   `cmp` of `build/TSPICO-fdd.ROM` against `src/rom/TSPICO-24.ROM`: the
   committed image must be exactly what the sources build. Then, on the
   committed slot-1 image, `src/rom/TSPICO-25.ROM`,
   `rom_cend_hosttest.py` runs the ROM's BIOS `C_END`, and
   `rom_tpmode_hosttest.py` its switch words (`tpi:tape` and the rest),
   `rom_preload_hosttest.py` the module's pre-load check, and
   `rom_fn86_hosttest.py` the string reader and function 86h's loop, in a
   Z80 interpreter. Then **ROM 2.5**, the release ROM: `build-rom.py --megabank
   --verify`, `cmp` of `build/TSPICO-25.ROM` against `src/rom/TSPICO-25.ROM`
   (the slot-1 image must be exactly what the sources build),
   `rom_megabank_hosttest.py` (the boot reset, the mover and the `r:`
   gates against a board model with the HSR rule),
   `rom_screen_hosttest.py` (HOME's screen block from source, which both
   builds compare with their image: the same bytes in three ROMs, its entry
   points, and what it prints against a model of the screen, at 32 columns
   and at 64 for the block assembled with `-DCOL64`, with its scroll and
   "scroll?" at one, two and three lines a time;
   [../rom/home-screen.md](../rom/home-screen.md)),
   `build-rom.py --col64 --verify` (the TS-Pico 64 image, built to keep its
   patches fitting and compared with nothing, since it is not committed;
   it is uploaded with the ROMs below, and a release builds it again,
   [below](#releases-releaseyml);
   [../rom/overview.md](../rom/overview.md#ts-pico-64---col64)) and
   `rom_bankapi_hosttest.py` (the Timex bank API, from RAM 6200h and from
   the 64-column copy), `rom_xcross_hosttest.py` (the direct crossing and
   the frame interrupt, against CALL_BANK and HOME's own interrupt routine,
   with the card's late switch modelled), `rom_psfast_hosttest.py` (ROM 2.5's string reader, `PS_FAST`: the characters, exits and pacing, a piece a crossing), `xcross_hw_hosttest.py` (the
   crossing's hardware test, `basic/SD/TAP/test/xcross.bas`: its DATA lines
   against its assembly, and its routines) and `rom_rchan_hosttest.py` (the
   `r:` channels, against the firmware's own `ramdisk.Disk`).
   ROM 2.4 and its two halves, ROM 2.5 and the TS-Pico 64 image
   (`TSPICO-64.ROM`) are uploaded as `tspico-fdd-rom`.
7. **MicroPython v1.29.0**, cloned shallow.
8. **The build stamp**: `cmp` of `src/TS/tspico.py` with
   `src/dev_tspico.py` (fails with the first 40 lines of `diff`), then
   `gen-buildinfo.py`.
9. **Staging**: `src/TS/*.py` (the twelve files the manifest names) copied to
   `ports/rp2/modules/TS/`, and `src/manifest.py` over
   `ports/rp2/boards/manifest.py`.
10. `mpy-cross`, `make submodules`, `make clean`, `make` for the default
    board, `RPI_PICO`: `build-RPI_PICO/firmware.uf2`, uploaded as
    `tspico-firmware-uf2`.
11. **The upgrade UF2** ([upgrade.md](upgrade.md)): `tools/build-upgrade.py`
    makes the updater tape and ROM images; `tspico_io.py`, `sdcard.py`,
    `native.py`, `__init__.py`, `upgrade.py`, `main.py` and the generated
    `upgrade_data.py` are staged in `modules-upgrade/`; `make
    BUILD=build-UPGRADE FROZEN_MANIFEST=…/manifest_upgrade.py`. Uploaded as
    `tspico-upgrade-uf2`, with `updater.tap`.
12. **The web updater's flasher** (`node web-updater/test/flasher.test.mjs`)
    against a fake PICOBOOT device with both UF2s: every block lands where
    the UF2 says, and the read-back verify catches a write that did not
    take.
13. **The web updater's ESP32 flasher** (`node
    web-updater/test/espflash.test.mjs`): the modem stage's ROM-loader
    client against a fake ESP32-C3 loader that checks every command (SLIP,
    checksums, block order, the BEGIN words), inflates the blocks and
    answers MD5; a refused block and a wrong MD5 must fail the write.
14. **`dev_tspico.mpy`** with the `mpy-cross` from step 10, uploaded as
    `dev_tspico-mpy`.
15. On failure, the CMake logs.

A second job, `build-v3`, runs alongside: the v3 board's UF2
([board-v3.md](board-v3.md)). It takes the same cached toolchain (step 1), clones MicroPython v1.29.0 itself, builds `mpy-cross`, and runs
`make submodules`, generates the build stamp (`tools/gen-buildinfo.py`:
the board's manifest freezes `src/TS/` directly, `buildinfo.py` among them),
and runs `make` with
`BOARD_DIR=$GITHUB_WORKSPACE/src/boards/TSPICO_V3`, so nothing is copied
into the MicroPython tree. It needs its own clone because step 9 replaces
the port's `boards/manifest.py`. Then `tools/check-core1-ram.py -v` reads
`build-TSPICO_V3/firmware.elf` and fails the job if anything core 1 reaches
is in flash (below). The UF2, `build-TSPICO_V3/firmware.uf2`,
is uploaded as `tspico-v3-firmware-uf2`. The board brings in the `tsbus`
module itself (`USER_C_MODULES`), so the job needs no extra arguments. The
UF2 is the whole firmware, `TS.tspico` on `board_v3` (step 4.3 of the v3
port plan); `pico-serial.py flash --v3 --branch B` fetches it.

The user manual is built by its own workflow, `manual.yml`, on pushes and
pull requests that touch `docs/manual/`, `tools/manual-pdf/`,
`tools/manual-variants.py`, `tools/manual-links.py`, `tools/build-site-docs.py`,
`src/config.ini` (the cover's version), `site/assets/img/` or its tests. Its one job,
`manual-pdf`, first runs `manual_variants_hosttest.py`,
`manual_links_hosttest.py` and `help_hosttest.py` (which reads Appendix
D.1, so a manual change runs it too), then `tools/manual-pdf/ci-setup.sh`
installs a pinned pandoc (3.5: 22.04's 2.9 had no `--embed-resources`, and
pinned, the PDFs don't change with the runner image), the Linux fonts the
stylesheets fall back to (Charis SIL, Nimbus Sans, DejaVu Sans Mono) from
apt, and `pypdf` with `pip --user --break-system-packages` (24.04's Python
refuses a system-wide install, PEP 668); the heading and cover fonts (Arvo, Inter,
Poppins) and the code-block font (Timex TS2068, CC BY 3.0, credited in the
colophon) are in `tools/manual-pdf/fonts/`. `tools/manual-pdf/make.sh` takes
one board's manual from `docs/manual/user-manual.md`
(`tools/manual-variants.py`: passages for one board sit between
`<!-- v2 -->` or `<!-- v3 -->` marker lines; `BOARD=v2` is the default and
the published manual), makes its section references links
(`tools/manual-links.py`: each numbered heading gets an id such as
`{#s7-1}` or `{#ch-7}`, and "(7.1)", "Chapter 7" and "Appendix D" become
links to them; versions such as "ROM 2.5" are left alone, #335), turns it
into HTML with pandoc (`-f gfm+attributes`, for those ids) and
`tools/manual-pdf/manual.lua` (program listings laid out as the 2068 lists
them: line numbers in four columns, every line cut at 32; and a lead-in
paragraph kept on one page with the code, picture or short list after it;
and the board drawing printed at the full text width, not the usual 3.3 in,
so its jumper labels can be read), and
`tools/manual-pdf/book.py` adds the title page, contents and chapter
openers, prints the manual and the two covers with the runner's Chrome, and
assembles the half-letter one-up (cover + manual) and the saddle-stitch
booklet (covers, blank inside covers, padding to a multiple of 4, imposed
two up on letter, without links: imposing leaves a link's box where it was
and its target on no page, and the booklet is for printing). Chrome ignores `break-before: right`, so the manual is
printed twice: the first print says where each chapter starts, and a blank
page goes in before each one that would open on a left-hand page. The
cover's version comes from `config.ini` and its date from the last commit.
The script checks the page size and count and that every chapter opens on
an odd page. Then `tools/manual-pdf/quick.py` makes the two quick guides
from `docs/manual/quick-start.md` and `quick-reference.md` (the same board
variants; each edition describes its own board only, and the v3 covers say
"TS-Pico v3", make.sh's `CARD`): the Quick Start Guide, the manual's cover with "QUICK START" on
it, six pages (one per `##` section, styled by `quick.css` over the
manual's `print.css`) and a back cover (`quick-back.html`), as a half-letter
one-up and a booklet on two letter sheets; and the Quick Reference Guide, a
card after the 2068's (`card.css`), one landscape letter sheet printed on
both sides and folded in half, so it opens like a four-page booklet of
half-letter pages (outside: back and cover; inside: two pages), each page's
text in two columns. Its pages are started by `<!-- panel: NAME -->`
comments in the Markdown and its cover is drawn by the script. The script
fails if a guide's section or a card page runs over (for the card, a script
in the page looks, in Chrome's `--dump-dom`, for text past a page's foot or
in a third column right of its text). The five
PDFs are uploaded as `tspico-manual-pdf`. Then `BOARD=v3` makes the v3 card's manual
(`user-manual-v3-*.pdf`, with "V3 CARD USER MANUAL" on the cover, and
`quick-start-v3-*.pdf` and `quick-reference-card-v3-letter.pdf`), uploaded
with its Markdown as `tspico-manual-v3`; it isn't published (website,
releases) while the card is unreleased. Then `PRINT=1` makes the files for
printing on demand, uploaded as `tspico-manual-print` and taken from there
by hand to Amazon KDP (paperback) and Lulu (coil bound, which lies flat;
run locally with no output folder, `make.sh` puts them on the Desktop):
`user-manual-print-interior.pdf`, the one-up without its cover padded to an
even page count, the interior for both, printed with a wider inside margin
than the reading PDF (`GUTTER`, 0.8 in by default against 0.62 in, and 0.45
in outside against 0.5: the KDP proof's perfect binding swallowed too much
of 0.62 in, which is Lulu's minimum for a 61 to 150 page paperback; KDP's
is 0.375 in; for Lulu's coil binding, whose holes sit near the inside edge,
`GUTTER=1.0`; the title page and colophon, `@page front`, take the same
gutter through their `front:left` and `front:right` rules); `user-manual-kdp-cover.pdf`, back, spine and front
on one sheet with 0.125 in of bleed all round, the spine the page count
times KDP's paper thickness (`PAPER=white`, the default, or `cream`), and
the back cover's links raised out of the corner where KDP prints the
barcode; and `user-manual-lulu-coil-cover.pdf`, back and front with bleed
and no spine (11.25 x 8.75 in). The cover art (`cover.css`) runs into the
bleed. Spine text goes on only where it fits with 0.125 in clear each side
(Lulu's figure; KDP asks for 1/16 in), about 0.35 in of spine or 155 pages
on white paper; the manual is far short of that. `book.py` checks each
cover's size. Building them on every push that touches the manual means a
change that breaks them fails here, not at release time.

`build.yml`'s artifacts are kept 30 days (its failure logs 7); `manual.yml`'s
three are kept 7 days, since they preview a change: releases build their
own PDFs, and the print-on-demand files are taken by hand soon after the
build. `tools/pico-serial.py flash --branch B`
downloads the `tspico-firmware-uf2` of B's current head and flashes it
(below). The list of host tests in step 3 is the authority on what CI
runs; a new test needs a line there.

A second workflow, `emu-host.yml`, builds the standalone emulator host
(`tools/emu`) for each platform on pushes that touch `src/`, `basic/` or
the emulator, and attaches the binaries to a release
([docs/EMULATOR_BRIDGE.md](../../EMULATOR_BRIDGE.md)). The Linux one is
built in a `python:3.12-bullseye` container rather than on the 24.04
runner: PyInstaller packs the Python it runs on, and that Python's glibc is
the oldest the binary starts on. Built on 24.04 it would need glibc 2.39
and leave out Debian 12, Ubuntu 22.04 and Raspberry Pi OS bookworm;
bullseye's 2.31 covers more than the 2.35 it needed when it was built on
22.04. (The full image, not `-slim`: PyInstaller needs binutils.) The
macOS one is built on `macos-15`: GitHub retired the `macos-14` runners,
and a job asking for them is cancelled before it starts.

Every workflow uses the first major of each GitHub action that runs on
Node 24 (`checkout@v5`, `upload-artifact@v6`, `download-artifact@v7`,
`setup-python@v6`, `cache@v5`, `deploy-pages@v5`,
`upload-pages-artifact@v5`): GitHub has deprecated Node 20, and the v4s
were being forced onto Node 24 with a warning on every run.

`prune-artifacts.yml` keeps the artifacts down to the newest two of each
name. It runs `tools/prune-artifacts.py --delete` after every run of the
workflows that upload artifacts (`build.yml`, `manual.yml`, `emu-host.yml`,
`zimodem.yml`, `windows-updater.yml`, `pages.yml`), on any branch. For each
artifact name it keeps the two newest and the newest from a green push run on
`main`. That second rule is for `pages.yml`: the `main/` channel downloads the
newest green `main` build's UF2s, and the Zimodem fallback downloads the newest
green `main` `zimodem.yml` run's `tspico-zimodem`, which can be months old
because Zimodem builds only when its inputs change. The reason is storage:
artifacts in this private repo count against the organization's Actions
storage, and by 2026-11-05 the 30- to 90-day retentions had piled up 4,400
artifacts and 16 GB, 13.9 GB of it emulator builds. The catch:
`pico-serial.py flash --branch` takes the branch head's own build, so a
branch whose last build has had two newer ones since, on any branch, has no
`tspico-firmware-uf2` left to flash. Re-run its build first.

## `tools/check-core1-ram.py`

`python3 tools/check-core1-ram.py [-v] [--tools PREFIX] firmware.elf`, from
`build-v3` after the build. The v3 card's core 1 serves the 2068's bus, the
modem and speech, and must never fetch an instruction or read data from
flash: flash reads stall while core 0 erases or programs it (#254), and an
IN gives core 1 about 600 ns ([tsbus.md](tsbus.md#how-it-fits-under-micropython)). The source
marks its code `__not_in_flash_func` and its data non-`const` or
`SP0256_DATA`, but what lands where is gcc's decision: in #305 a
`static char s_ready[]` that nothing wrote went to `.rodata` anyway, and
`core1_main`'s set-up called `irq_set_priority` and `irq_set_enabled`,
which are in flash, until this check found them. So it reads the linked
ELF with binutils (`objdump -t` for the symbols, `objdump -d` for the code;
`.data` is marked as code, so its `.time_critical` functions are
disassembled with it).

From `ROOTS` it follows every direct branch out of a function into the
function it lands in, and every literal-pool word or `movw`/`movt` pair that
is a function's start with the Thumb bit set (a function pointer, or a
linker veneer's target). Every function reached must be at `RAM_LO` or
above, and none may use an address from `FLASH_LO` to `FLASH_HI`: a call to
flash (an SDK helper left out of line, `memcpy`, `__aeabi_*`, through a
veneer or not) or a read of flash data (`.rodata`, `.flashdata`, a PIO
program's instructions). Each one is a `FLASH:` line naming the function,
the address and what is there, and the exit status is 1. `-v` lists the
functions reached and the RAM data they address, with each object's
section.

What it can't see: a flash address that only exists at run time (a pointer
core 0 stores in a struct core 1 reads; today every such pointer, the
rings and `sp0256_al2`, is to RAM), indirect calls (`blx`/`bx` to a
register: listed as `note:` and not followed; there are none), and the
`TSBUS_DIAG` build, which CI doesn't make. Core 1's exception vectors other
than `PIO2_IRQ_0` are core 0's, in flash; a fault on core 1 is already the
end. A value that only looks like a flash address (a constant `0x10000000`
loaded from a pool) would be reported too; there is none, and the answer
would be to load it differently, not to allow it.

Checked against the v1.29.0 build (gcc 13.3, 2026-10-15): before the
`core1_main` change it reported the two `irq_set_*` veneers; with
`s_ready`'s `volatile` taken out it reported `m2050_wait_ready` reading
`s_ready` in `.rodata`; as committed, 22 functions and no flash address.

| Symbol | What it is |
|---|---|
| `ROOTS` | core 1's entry points: `core1_main` (`multicore_launch_core1`) and `iord_isr` (core 1's own vector table) |
| `FLASH_LO`, `FLASH_HI` | 10000000h–1FFFFFFFh: every XIP alias of the flash (cached, uncached, maintenance, cache-as-SRAM) |
| `RAM_LO` | 20000000h: SRAM's start; a function below it is in flash |
| `FUNC_RE`, `INSN_RE` | a function's label line and an instruction line in `objdump -d` |
| `BRANCH_RE`, `TARGET_RE` | a direct branch's mnemonic (`b`, `bl`, `blx`, `b<cond>`, `cbz`…) and its `<addr> <symbol>` target |
| `MOVW_RE` | a `movw`/`movt` operand: the register and the 16-bit value |
| `run(cmd)` | a command's standard output; fails on a non-zero exit |
| `is_flash(a)` | `a` is in `FLASH_LO`..`FLASH_HI` |
| `Elf` | the ELF as binutils shows it |
| `Elf.__init__(path, prefix)` | reads `objdump -t` (every defined symbol's address, size and section; which are functions, `F`) and `objdump -d`, cut into functions at function symbols only, since `.data`'s variables get labels too |
| `Elf.sym(a)` | the symbol `a` is in, as name+offset and section |
| `Elf.name(a)` | the same name, or `?` |
| `Elf.refs(fname)` | every address a function uses: branch targets, pool words, `movw`/`movt` constants, and its indirect branches |
| `Elf.func_of(a)` | the function `a` is in |
| `main()` | the walk, the report and the exit status |

## Releases: `release.yml`

Fires on a pushed tag `v*` (or by hand with a tag). Version numbers: the
major.minor are the ROM's, the patch digit is firmware-only (2.2.1 is
firmware 2.2.1 on ROM 2.2). The job, at the tag:

1. Builds as `build.yml` does, with the same cached ARM toolchain (its
   steps inline rather than the composite action: a manual release checks
   out an older tag, which may not have `.github/actions/`) — the stamp check, staging, the firmware
   UF2, `dev_tspico.mpy`, the upgrade UF2, the v3 card's firmware, the
   BASIC TAPs. **It runs no tests**: the commit is expected to have passed
   `build.yml` already. The v3 card's firmware is built in its own
   MicroPython clone (`$RUNNER_TEMP/mp-v3`), as `build.yml`'s `build-v3`
   job does, because the steps before it replaced the port's
   `boards/manifest.py` with the v2 one. **The TS-Pico 64 image** is built
   here too, since it is committed nowhere: sjasmplus v1.22.0 from source
   as in `build.yml`, `build-rom.py --col64 --verify`, a check that the
   file is 32,768 bytes, and its crc32 in the log. The file is `TS64.ROM`
   from here on, the name the ROM Loader is given (`LOAD "tpi:TS64.ROM"`).
   A manual release of a tag whose `build-rom.py` has no `--col64` skips
   the step with a notice, and that release has no `TS64.ROM`.
2. **The bundle** `ts-pico-<tag>.zip`: `firmware.uf2`, a generated
   `DEPLOY.md`, `src/` (`main.py`, `config.ini`, `words.txt`,
   `assets/*.tap`, `rom/TSPICO-25.ROM`) for the Pico's flash, and
   `SD card/` (`TAP/` recursively, `help/`, the loose `*.tap` of the card's
   root), with `SD card/TAP/TS64.ROM` and a section on it in `DEPLOY.md`
   when the image was built. The two folders are copied by their contents
   (`cp -R "SD card/TAP/."`): the bundles up to v2.5.5 were made with
   `cp -R "SD card/TAP/"`, which GNU `cp` reads as the folder itself, so
   they hold `SD card/TAP/TAP/` and `SD card/help/help/`.
3. **The 512K flash image** `Pico-<tag>.rom`, if a base image can be
   found (below): `build-flash.py check`, `build --base --slots v3-slots`,
   `verify`. **The v3 card's slot files**, zipped as `v3-slots.zip`: that
   image cut slot for slot, or without a base image our own slots 0 and 1
   alone (`build` exits 2, "INCOMPLETE", after writing them).
4. **Zimodem for the v3 card's modem**, `zimodem-v3.bin`
   (`esp32/zimodem/build.sh`, PlatformIO 6.1.19: Zimodem 4.0.3 with the
   card's patches, which make it 4.0.3.2 (IO5/IO7 pulled up; a phonebook
   dial keeps the dial's own modifiers, #302; 115200 baud by default, the
   card's rate, so a blank module answers), merged into one image for
   flash address 0), PlatformIO installed in a venv (24.04's Python
   refuses a system-wide pip install). The step may
   fail without failing the release, which then has no `zimodem-v3.bin`.
   The same build runs in `zimodem.yml` when `esp32/zimodem/` changes, or
   by hand, as the `tspico-zimodem` artifact.
5. **The user manual and quick guide PDFs**, as `manual.yml`'s `manual-pdf`
   job makes them, from the docs at the tag.
6. **The release**: assets the zip, `firmware.uf2` (raw, for an in-place
   reflash), `upgrade.uf2`, `firmware-v3.uf2` and `v3-slots.zip` (the v3
   card's firmware and slots), `zimodem-v3.bin` when it was built,
   `TS64.ROM` when it was built,
   `user-manual-half-letter.pdf`,
   `user-manual-saddle-stitch-letter.pdf`, `quick-start-half-letter.pdf`,
   `quick-start-saddle-stitch-letter.pdf`,
   `quick-reference-card-letter.pdf`, and the flash image when there
   is one. If the
   release already exists, the assets are uploaded to it (`--clobber`) and
   its notes left alone; otherwise it is created with the notes in
   `.github/release-notes/<tag>.md` if that file exists at the tag, else
   GitHub's generated notes. Prefer the file: creating the release is what
   starts the Pages deploy, so a release made by hand first would publish
   the updater before these assets were attached.

**Pages** (`pages.yml`) runs when the release workflow completes (a
`workflow_run`: GitHub does not fire `release` events for releases made
by a workflow's token), on a green build of `main`, and on pushes to
`main` that touch `site/`, `web-updater/`, `SD card/`, the manuals or the
reference. It copies the manuals, the quick guides and this reference into the site
(`tools/build-site-docs.py`, links rewritten for the site, and the user
manual's section references made links by `tools/manual-links.py`, which
kramdown reads with its heading ids as they are), builds the user
manual's and the quick guides' PDFs into `site/manual/` (`tools/manual-pdf/make.sh`, linked
from the Docs page), builds the Jekyll site and mounts the web updater at `/updater/`, with the latest
release's payload under `/updater/release/` and the latest green `main`
build under `/updater/main/`. Each channel carries the v3 card's firmware
and slot files too: the release's `firmware-v3.uf2` and `v3-slots.zip`, or
for `main/` the `tspico-v3-firmware-uf2` artifact, the latest release's
third-party slots, and slots 0 and 1 rebuilt from `main`; and Zimodem, the
release's `zimodem-v3.bin`, or when it has none the newest `zimodem.yml`
artifact, for both channels
(`web-updater/README.md`, "The v3 card") — served from the site itself because
GitHub's release CDN sends no CORS header, so a browser cannot fetch
release assets from another origin.

## The 512K flash image

The flash chip the 2068's ROMs run from is 512K: **16 slots of 32K**,
`00h` where unused. A ROM fills one slot; a DCK cartridge two consecutive
slots (64K), so cartridges sit at even slots. The firmware picks the BOOT
and DOCK slots by the `bank_sm` word, a nibble each
([pio.md](pio.md#sel_bank), [hardware.md](../hardware.md)).

[`flash/manifest.json`](../../../flash/manifest.json) lists what ships:

| Slot | Size | Contents | Source | crc32 |
|---|---|---|---|---|
| 0 | 32K | TS-Pico ZX Spectrum ROM v4 | `src/rom/TSPICO-ZX48-V4.BIN` | `083655BF` |
| 1 | 32K | TS-Pico TS-2068 ROM 2.5 | `src/rom/TSPICO-25.ROM` | `43AB2ACC` |
| 2 | 32K | ZX Diagnostics v0.37 | base image | `FA54FB1D` |
| 3 | 32K | Rodolfo Guerra's TK90/95 ROM | base image | `9554B434` |
| 4–9 | — | spare | — | — |
| 10 | 64K | Flight Simulator (AROS) | base image | `377A9681` |
| 12 | 64K | Crazy Bugs (AROS) | base image | `4F5ABB9C` |
| 14 | 64K | Casino (AROS) | base image | `0E25CD27` |

`ROM_SLOT` 1 and `DCK_SLOT` 0 are the defaults: a stock board boots the
2068 ROM with the Spectrum ROM in the dock. Five of the seven are other
people's work, which the repository does not vendor; they come from a
**base image**, a known-good 512K dump (`Pico-flash-base-2026-12.rom` since
v2.5.2, when Crazy Bugs and Casino changed; `Pico-v15w.rom` before) kept as
the one
asset of a *draft* release tagged `flash-base` (a draft's assets are not
public, but the release job's token can read them), or from the
`FLASH_BASE_URL` repository variable if set
([flash/README.md](../../../flash/README.md)). With neither, the release
has no flash image; it never publishes a partial one. The released image
may contain the third-party slots (decided 2026-09-28).

[`tools/build-flash.py`](../../../tools/build-flash.py), four commands (and `--slots`):

- **`build manifest --out F [--base B] [--slot N=FILE …]`**: a fill-`00h`
  image; every `from_base` slot copied from `B` (which must be exactly
  512K), every `file` slot from the repo, padded with `00h` if short.
  `--slot` replaces a slot for one build without touching the manifest,
  including a spare slot (4–9: one 32K image), which is how a test ROM goes
  on a board beside the shipping ones. Refused, writing nothing: a file
  bigger than its slot, a slot outside 0–15, a slot given twice, the second
  half of a 64K cartridge (9, 11, 13, 15), an unreadable file. Prints each
  slot's crc32, marking overrides and any slot that differs from the
  manifest ("CHANGED"). Without `--base` the missing slots are listed,
  "INCOMPLETE … not shippable", exit 2.
- **`verify manifest image`**: each listed slot's crc32 against the
  manifest (a `null` crc is skipped; no slot has one since v2.5.2).
  Spare slots are not looked at.
- **`check manifest`**: each `file` slot in the repo, padded, against the
  manifest's crc32. CI runs it on every push, so a ROM that changes without
  its manifest entry fails the build instead of shipping an unchecked image.
- **`extract image --out DIR`**: takes a production image apart into slot
  files (used once, to seed the manifest).
- **`build … --slots DIR`** also cuts the built image into the v3 card's
  slot files, `DIR/F00.bin` … `F15.bin`, 32K each (`write_slots`). A slot
  that is all `00h` gets no file, and a stale one is removed: on the card a
  missing file is an empty slot ([board.md](board.md#board_v3py)). From the
  v15w base this writes F00–F03 and F11, F13, F15, because the AROS
  cartridges keep their content in their upper half. They go into the
  card's `/slots` over USB for now
  ([docs/v3-slots-proposal.md](../../v3-slots-proposal.md)).

The module docstring names `src/rom/TSPICO-25.ROM` for slot 1 and points at
the manifest and this chapter (until #181 it named `TSPICO.ROM` and a
`FLASH_LAYOUT.md` that does not exist). [`build_flash_hosttest.py`](../../../src/test/build_flash_hosttest.py)
pins the build's refusals.

Deploying: a new board's flash is programmed with the whole image on a
chip programmer. In the field a slot is rewritten from the 2068 itself:
mount a `.ROM` or `.DCK` and `LOAD ""` runs `romupdate.tap` or
`dckupdate.tap`, which pick a slot with `tpi:dock` and stream the image
with `tpi:blkrcv` ([tspico-commands.md](tspico-commands.md#blkrcvpre-cmd)).
Never the slot the 2068 booted from: the firmware refuses it. On the v3
card the slots are files, and `romupd3.tap` and `dckupd3.tap` ask the same
questions and end in `tpi:blkrcv CODE m,s`, which writes the file
(`SLOT_WRITE`). Writing the booted slot is safe there, and slot 0 (the
Spectrum ROM) asks again first.

## `tools/pico-serial.py`

The Pico's USB console from a shell, standard library only, for people and
AI agents who would otherwise ask someone to copy text out of Thonny:
`watch` (read-only, timestamped, reattaches after an unplug), `break`
(Ctrl-C to the REPL — this stops the firmware), `run` (a statement or a
file in paste mode), `softreset` (Ctrl-D: `main.py` again), `put` and
`get` (files over the REPL, base64), and `flash` (a UF2 file, or the
`tspico-firmware-uf2` / `tspico-upgrade-uf2` / `tspico-v3-firmware-uf2`
(`--v3`) artifact of a branch's current head or of a given successful run,
via `gh`; it reboots the board into BOOTSEL with `machine.bootloader()`, so
no buttons, and finds either chip's drive, `RPI-RP2` or `RP2350`). Before
copying, `flash` compares the UF2's family IDs with the drive's
`INFO_UF2.TXT` Board-ID and refuses a UF2 built for the other chip, leaving
the board in BOOTSEL. `--branch` finds the run by the branch's head
commit, so when that commit touched nothing `build.yml` reads (a docs-only
commit) there is no run and `flash` stops, saying so; pass `--run` with the
branch's last firmware build. `--sd` on `put`, `get` and `run` mounts the SD card
at `/sd` first, as `ACTIVATE_SD` does (`board.sd_take_bus`, `sd_spi`,
`sd_cs`, then `TS.sdcard.SDCard`; so on either board), and unmounts it and
calls `board.sd_release_bus` after; a `put`/`get` path gets `/sd` in front.
That is how test tapes go onto the card without a card reader
(`src/test/sd_roundtrip.py`). Like `put`, it needs the firmware stopped
(`break`), and `softreset` after. Every command refuses
to start if another process holds the port. Never `break` while the Pico
may be in the middle of an SD access: a card left mid-transfer needed a
power cycle before the driver learned to recover it
([sdcard.md](sdcard.md)).

## The Pico's flash filesystem at run time

| Path | What | Made by | Used by |
|---|---|---|---|
| `/main.py` | the start-up script | the web updater, the release bundle, Thonny | MicroPython at boot |
| `/config.ini` | the settings | the same; rewritten by `LOAD_CONFIG` and `MEMBOOT` | `_telemetry`, `LOAD_CONFIG`, the web updater |
| `/words.txt` | a word list | the same | the example external command `tpi:.rndw` |
| `/assets/nofile.tap` | the tape `LOAD ""` serves with nothing mounted | `build-basic.sh` → the same | `TS2068_IO` opens it at boot ([tspico_io.md](tspico_io.md#open_nofile_tap)) |
| `/assets/romupdate.tap`, `/assets/dckupdate.tap` | the slot updaters | `build-basic.sh` → the same |
| `/assets/romupd3.tap`, `/assets/dckupd3.tap` | the v3 card's slot updaters (`basic/assets/romupd3.bas`, `dckupd3.bas`) | `build-basic.sh` → the same | `MOUNT_FILE` for a `.ROM`/`.BIN`/`.DCK` |
| `/activity.log` | the log | `SAVE_LOG`; `main.py` on a fatal error | `tpi:log`; trimmed to 64 KB at boot |
| `/TMP/` | scratch: removed and re-made at every boot (`TS2068_IO`, 7167–7168) | `TS2068_IO` | below |
| `/TMP/temp.tap` | the mounted TAP, copied from the card (or the updater tape) | `MOUNT_FILE` | `LOAD_TS`, `FWD`/`REW` via the table; removed by `FORGET_MOUNT` |
| `/TMP/temp.bin` | the mounted ROM or DCK image (a DCK rebuilt to a full 64K by `DCK_IMAGE`) | `MOUNT_FILE`, `DCK_IMAGE` | `BLKRCV`; removed by `FORGET_MOUNT` |
| `/TMP/native.tap` | the one-shot tape for `LOAD "f:…"` | `NATIVE_LOAD_PREP` | `LOAD_TS` |
| `/dev_tspico.py`/`.mpy`, `/dev_extcmd.py` | the dev overrides | a developer | `main.py`, `TS2068_IO` |

The tapes are on the flash, not the card, because `LOAD_TS` streams from a
file while the card cannot have the bus ([tspico-files.md](tspico-files.md)).
A flash write stops both cores, which is why nothing may be written there
while a transfer runs ([PROTOCOL.md §13](../../PROTOCOL.md#13-pitfalls),
"Wait for core1"). A MicroPython **downgrade** (a v1.20 UF2 over v1.29)
reformats the flash and loses every file here (seen on hardware); back
them up first.

## Where comments and the code disagree

- The `WAIT` name for GPIO 14 (above); the line's comment now says
  `TS_IO_DUAL` uses it as /PICOSEL, and that the name is unverified.
