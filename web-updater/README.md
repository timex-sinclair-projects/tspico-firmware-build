# TS-Pico Web Updater

A single static page that takes a TS-Pico from whatever it has — 1.1, 1.5,
2.x, or a blank or wiped Pico — to the current firmware, from the browser,
with no files to drag. Started as the prototype for
[issue #26](https://github.com/timex-sinclair-projects/tspico-firmware-build/issues/26).

## What a run does

The user picks their computer (Step 1), connects, and presses **Start**.
There are no options on a v2 board: every run erases the Pico and updates the
TS-2068 ROM, because the firmware needs its matching ROM and the ROM can't be
read over USB. The v3 card gets neither (below); its one option is the modem.

1. **Connect** — Web Serial → Ctrl-C the firmware → raw REPL. Reads
   the running firmware's `FW_VERSION` (else `/config.ini`'s; 1.1 has none),
   shown as the installed version, and which board it is.
2. **BOOTSEL** — `machine.bootloader()` over the REPL, then a handle on the
   boot ROM: **WebUSB/PICOBOOT** if the browser can open it, else the
   **RPI-RP2 drive** through the File System Access API (see below). A Pico
   that won't connect can be put in BOOTSEL by hand; Start then skips step 1.
3. **Wipe** — erase all 2 MB (WebUSB), or write `flash_nuke.uf2` onto the
   drive and wait for it to come back. Clears old files such as a `/TS/`
   folder that would shadow the frozen modules.
4. **ROM update** (every v2 board) — write `upgrade.uf2`
   ([src/upgrade/](../src/upgrade/)), reboot, reopen the serial port, and
   follow its `UPG {json}` lines while the user types `OUT 244,3` and
   `LOAD ""` on the 2068: tape loading, each block written, verify, DONE, or a
   failure (e.g. the P10 jumper). Then `machine.bootloader()` again.
5. **Firmware** — write `firmware.uf2` (WebUSB also reads it back to verify)
   and reboot.
6. **Files** — reopen the serial port (Chrome remembers the permission, so no
   picker), write `main.py`, `config.ini`, `words.txt`, `assets/*.tap`,
   verify names and sizes, `machine.reset()`.

Every step can be rerun; a Pico left in BOOTSEL is always recoverable.

### The v3 card

The v3 card has its own page, [v3/index.html](v3/index.html), served at
`/updater/v3/` and not linked from the site until the card ships. The two
pages share `app.js` and `updater.css`; each says which board it installs
(`<body data-board="v2">` or `"v3"`) and carries only that board's stages,
options and by-hand downloads. A board that isn't the page's is refused,
whether found at Connect or in BOOTSEL, and `#other-board` links the right
page. The v3 page is one level down, so it fetches the channel from
`../release/`.

The pages tell the boards apart: the REPL's machine name ("… with RP2350"), or in
BOOTSEL the boot ROM's USB product ID (WebUSB) or its `INFO_UF2.TXT` (the
**RP2350** drive). The v3 card (RP2350B) has no ROM chip: its ROMs and
cartridges are files on the same flash as the firmware, in `/slots`
([docs/v3-slots-proposal.md](../docs/v3-slots-proposal.md)). So for it:

- **No wipe.** It would erase the user's ROM slots. A stray `/TS` folder,
  which the wipe clears on v2, is removed in the files step instead.
- **No ROM update.** The ROMs are slot files.
- **Firmware:** `firmware-v3.uf2`. `flasher.js` checks the UF2 is built for
  the chip it is writing (RP2040 family `E48BFF56`, RP2350 `E48BFF59`), so
  neither board can get the other's image.
- **Files:** the same Pico files, then the slot files into `/slots`. Slots 0
  and 1 (our Spectrum and TS-Pico ROMs) every time; the others only where the
  card has no such file, so a ROM or cartridge the user put in a slot is
  never overwritten. All are verified by size.
- **Modem** (a step of its own, last): the card's ESP32-C3 modules come
  blank, so the page checks for Zimodem (the modem off, the ESP32 restarted,
  `ATI` read over UART0) and writes the channel's `zimodem-v3.bin` when it is
  missing or older. The card runs `tsbus.esp_relay`, which joins its USB
  port to the ESP32's UART with the ESP32 in its ROM loader; the page then
  closes its text transport, opens the port raw and talks to the loader
  itself with [espflash.js](espflash.js): SYNC, SPI_ATTACH, the image
  deflated into 1 KB blocks, and the loader's MD5 of what it wrote compared
  with the image's. The relay ends 4 s after the page's last byte, the
  ESP32 restarts into Zimodem, and the page checks `ATI` again, then leaves
  the raw REPL (Ctrl-B) and soft-resets from the friendly one (Ctrl-D) so
  `main.py` runs: a soft reset inside the raw REPL comes back to the raw
  REPL, and the firmware wouldn't start. Only the
  application area is written, so Zimodem's settings (WiFi, phonebook)
  stay. The checkbox *Modem firmware* skips the step;
  [tools/zimodem-install.py](../tools/zimodem-install.py) is the same thing
  with esptool. A host test runs espflash.js against a fake loader:
  `node test/espflash.test.mjs [zimodem-v3.bin]`.

The payload's `manifest.json` has a `v3` entry (`uf2`, `mp_version`, `slots`
with each slot's file, size and `always`, and `zimodem` with its file, size
and version, or `null`), or `null` when the channel has
nothing for the v3 card. Releases carry `firmware-v3.uf2` and `v3-slots.zip`
(release.yml); the `main/` channel takes the `tspico-v3-firmware-uf2`
artifact, the third-party slots from the latest release's `v3-slots.zip`,
and slots 0 and 1 rebuilt from main (pages.yml: the flash-base draft the full
image needs isn't readable there).

## Writing a UF2 without dragging

| Path | How | Works on |
|---|---|---|
| **WebUSB (PICOBOOT)** | [Pico⚡Flash](https://github.com/piersfinlayson/picoflash)'s protocol code talks to the boot ROM's vendor interface: erase, write, read back, reboot. | Chrome/Edge on macOS, ChromeOS, Android. Linux needs picotool's udev rule. **An RP2040 on Windows needs WinUSB bound to “RP2 Boot” (Zadig)** — its boot ROM has no Microsoft OS descriptors. |
| **RPI-RP2 drive** | `showDirectoryPicker()` on the drive (checked by its `INFO_UF2.TXT`), then the UF2 is written onto it, as a drag would. The Pico reboots on the last block, so a failing close/rename afterwards is expected; the drive disappearing is the success signal. The handle is by path, so it works again when the drive comes back. | Desktop Chrome/Edge on macOS and Linux. **Not Windows** in practice: the write fails there. |

The page offers WebUSB first and falls back to the drive when the device
can't be opened. `?via=drive` forces the drive route (for testing it, or when
WebUSB misbehaves on a machine). Chrome titles the drive picker "select where this site
can save changes", so the page tells users to pick the RPI-RP2 drive itself
there; a wrong folder is caught by the `INFO_UF2.TXT` check and the button is
offered again. The logic is in [flasher.js](flasher.js); a host test runs it
against a fake PICOBOOT device with real UF2s:

```sh
node test/flasher.test.mjs [firmware.uf2 ...]
```

CI runs it on every build with the two UF2s it just built.

### Over USB serial, with no BOOTSEL (the Windows route)

A third route, for the TS-Pico 2.x (RP2040) only, and what the page uses on
Windows: the page
never talks to the boot ROM. The running MicroPython's serial port is a plain
CDC device that Windows drives itself, the way a USB MIDI instrument works with
Web MIDI, so the page sends the image to MicroPython and MicroPython installs
it ([serialinstall.js](serialinstall.js), [selfinstall.py](selfinstall.py)):

1. `selfinstall.py` goes into the raw REPL. `si_recv(n)` unmounts the
   filesystem and takes the UF2's flat image 4K at a time, an ack per block,
   into the top of flash (`rp2.Flash`, so the firmware's own flash routines),
   reads each block back and reports the SHA-256 of what it read. The page
   stops unless that matches its own hash; nothing at offset 0 has changed.
2. `si_go(n)` drops to 125 MHz, holds core 1 in reset, aborts DMA, and calls
   a copier written in inline Thumb (`@micropython.asm_thumb`, so it runs from
   RAM) that, with interrupts off, calls the boot ROM's flash routines: per
   4K, read the staged sector through XIP into RAM, leave XIP, erase and
   program the target, re-enter XIP. Then it erases the whole filesystem
   region and resets through the watchdog.
3. After the reboot (`_boot.py` formats a fresh filesystem) the page sends
   `selfinstall.py` again and `si_sum(n)` hashes flash 0..n against the image.
   It waits for the port to go away first: while the copier runs with
   interrupts off, the RP2040's USB hardware keeps NAKing the host, so the
   port stays listed, and even opens, for the whole copy (about 14 s for
   firmware 2.5.4), until the watchdog reset.

On a Windows computer (as `detectOS` reads it) the 2.x page takes this route
by itself. Step 1's Windows card says "Update in the browser" and opens the
browser path on every computer (so the page reads the same from a Mac), and
the updater program stays a link in Step 1's text, for a Pico with no
MicroPython to talk to. `?via=serial` asks for the route on any computer;
`?via=exe` gives Windows the updater program's card back. The route a Mac or
Linux takes is unchanged.

So a run does ROM updater → ROM update on the 2068 → firmware, each over
serial, then the files step as usual; the wipe is part of each install.
Nothing new has to be on the Pico first: it uses only what stock MicroPython
has (`rp2.Flash`, inline Thumb, `machine.mem*`), so it works from 1.1's
MicroPython too. If the copy is cut short the boot ROM is still
there: BOOTSEL by hand and any other route recovers the Pico. The same
protocol from a shell, for testing:

```sh
python3 tools/serial-install.py firmware.uf2     # needs pyserial
python3 test/selfinstall_hosttest.py             # on a fake RP2040; CI runs it
```

Tested on a v2 board on a Mac (2026-12-07): `serial-install.py` installed
2.5.4, 2.5.3 and 2.5.4 again, each checked by hash after the reboot, and the
page ran the whole flow from Chrome (ROM updater, firmware, files; the ROM
step's "The 2068 says DONE" button, with no 2068 attached). About 25 s per
image. On Windows in Chrome (2026-12-08) the page ran the whole flow on a v2
board in a 2068, the ROM update on the 2068 included, files and all, with no
driver, Zadig or exe. A board still on 1.1 ran the whole flow on Windows the
same way (2026-12-09, release 2.5.5, with `?via=serial`): the ROM updater
loaded at the first `LOAD ""` and reached DONE. The Windows default (the page
choosing the route from the computer it detects) then ran the whole update on
Windows the same day. Not done: the v3 card (an RP2350 has a
different boot ROM API). It doesn't need it: its boot ROM binds WinUSB on
Windows by itself, so plain WebUSB works there (below).

## Channels

The page installs from `release/` and offers no choice. `?channel=main` loads
`main/` instead, for testing a build on hardware before it is released:

- **`release/`** — the latest GitHub Release: its `firmware.uf2` and
  `upgrade.uf2` assets, and the Pico files from its tag.
- **`main/`** — the latest green `build.yml` run on `main`: its
  `tspico-firmware-uf2` and `tspico-upgrade-uf2` artifacts, and the Pico files
  from its commit.

The Pico files are the channel's `src/` from `git archive`, plus the TAPs
`tools/build-basic.sh` generates from that same commit (`nofile`, `romupdate`
and `dckupdate` are gitignored, so the archive alone doesn't have them).
`build-payload.sh` refuses to build a channel without those three.

Each channel is a directory with `manifest.json`, `pico/`, `firmware.uf2`,
`firmware-uf2.zip`, `upgrade.uf2` and `sdcard.zip`. A release from before
`upgrade.uf2` existed has no ROM updater, and the page won't start on a v2
board.

## What's here

```
web-updater/
├── index.html          the page for the TS-Pico 2.x (/updater/)
├── v3/index.html       the page for the v3 card (/updater/v3/)
├── updater.css         both pages' styling (the site's look)
├── app.js              the guided run (serial, stages, ROM-update monitor)
├── flasher.js          BOOTSEL writing: UsbBootsel (WebUSB) + DriveBootsel (drive)
├── serialinstall.js    no-BOOTSEL install over Web Serial (?via=serial, prototype)
├── selfinstall.py      its Pico side: staging, the RAM copier, the hash checks
├── espflash.js         the v3 card's modem: ESP32-C3 ROM-loader client (Zimodem)
├── flash_nuke.uf2      Raspberry Pi flash-erase image (drive path + manual download)
├── build-payload.sh    assembles one channel directory
├── test/               host tests for flasher.js, espflash.js and selfinstall.py
├── vendor/
│   ├── transports.js     ViperIDE WebSerial transport (trimmed)
│   ├── rawmode.js        ViperIDE MpRawMode: raw REPL, writeFile, walkFs… (changed here: begin() starts from / with os imported off the current directory, which may be on the SD card; writeFile renames over the old file rather than deleting it first)
│   ├── utils.js          ViperIDE helpers (trimmed)
│   └── picoflash/        Pico⚡Flash PICOBOOT library (see its README)
├── release/            generated channel (gitignored)
└── main/               generated channel (gitignored)
```

## Windows

On Windows neither boot ROM route works on the 2.x board without help: WebUSB
needs Zadig, and the drive route fails. Each page opens with **Step 1: which computer** —
Windows or Mac (Linux and ChromeOS take the Mac path). It marks the computer
it detects but shows nothing below until the user picks. On the 2.x page a
Windows computer updates in the page over USB serial (above), with
**TS-Pico-Updater.exe** a link away. On the v3 page Windows takes the same
WebUSB route as a Mac: the RP2350's boot ROM makes Windows bind WinUSB by
itself, so Chrome opens "RP2350 Boot" with no Zadig (a v3 card on Windows,
2026-12-16: BOOTSEL and the firmware step; the first try stopped at the
firmware download with "Failed to fetch" because Windows had dropped the
computer's network connection, and the second ran).
`?via=exe` gives Windows the program's card on either page: a native program
that does the same run ([windows-updater/](../windows-updater/)); each release
carries it. From that card, "Use the browser updater anyway" goes back to the
browser path. The by-hand downloads and the SD card files show on both paths.

The pages wear the site's look (palette, header, footer, in `updater.css`) by copying it from
`site/assets/css/style.css` and `site/_includes/`: they are copied into the
built site at `/updater/`, not rendered by Jekyll, so a change to the site's
header or colors has to be made here too (`updater.css`, and the header in
both pages).

## Browser support

Web Serial is **Chromium-only**: Chrome, Edge, Opera on desktop/ChromeOS. No
Safari, Firefox or iOS; the page says so. Only one program can hold the serial
port — close Thonny or other tabs first.

## Run it locally

Web Serial and WebUSB need a secure context, which includes
`http://localhost`. From the repo root:

```sh
# a channel from local sources (no UF2 -> the page offers only the file copy)
web-updater/build-payload.sh
# or the main channel from a CI run's artifacts
gh run download <run-id> -n tspico-firmware-uf2 -D /tmp/fw
gh run download <run-id> -n tspico-upgrade-uf2 -D /tmp/upg
CHANNEL=main OUT_DIR=web-updater/main \
  UPGRADE_UF2="$(find /tmp/upg -path '*build-UPGRADE/firmware.uf2')" \
  web-updater/build-payload.sh src main@local /tmp/fw/firmware.uf2
# ...and the v3 card's part: its firmware and slot files
#   V3_UF2=/tmp/v3/firmware.uf2 V3_SLOTS=<dir of F*.bin from build-flash.py --slots>
python3 -m http.server 8000 --directory web-updater
```

## Deployment

[pages.yml](../.github/workflows/pages.yml) builds the Jekyll site and mounts
this page at **`/updater/`** with both channels next to it. It runs on pushes to
`main` touching the site or updater, when a Release is published, when the
Release workflow finishes, and when a `build.yml` run on `main` goes green (so
`main/` follows main).

Everything the page loads is **same-origin**: a `github.io` page can't fetch
release assets (their CDN sends no `Access-Control-Allow-Origin`) or CI
artifacts (they need a token), so the workflow downloads them server-side and
publishes them with the page.

One-time repo setup: **Settings → Pages → Source → “GitHub Actions”**.

## Still to do

- [ ] Hardware pass on a 1.1 board and a 1.5 board end to end, on macOS
      (WebUSB). Windows goes through windows-updater/ instead.
- [ ] Per-file byte-level progress for the file copy.
- [ ] The v3 card in the Windows updater (windows-updater/).

## License

`vendor/transports.js`, `rawmode.js`, `utils.js`: MIT, © Volodymyr Shymanskyy
(ViperIDE). `vendor/picoflash/`: MIT, © Piers Finlayson (Pico⚡Flash). The rest
is part of this repository.
