<!-- For David's monthly Timex/Sinclair newsletter. About 400 words; the last paragraph can
     be cut for space. Fill in the video links. -->

## TS-Pico 2.5.8: the disk commands Timex never finished

The TS-Pico, the SD card interface for the TS-2068 created by Ricardo Calcagno with Gustavo
Pane, has a free upgrade. Version 2.5.8 is out, and if your TS-Pico still runs 1.1, the
software it shipped with, there's a lot new.

**Disk keywords that work.** Timex built `CAT`, `COPY`, `MOVE`, `ERASE` and `FORMAT` into the
2068 for a disk drive that never shipped. On the TS-Pico they now work on the SD card. `CAT`
lists a folder in color, `COPY "*.tap" TO "backup"` copies with wildcards, `MOVE` renames and
moves, and `FORMAT "games/"` makes a folder.

**Files, not just tapes.** `SAVE "f:title.scr" SCREEN$` saves a single file your computer's
picture tools can open. `OPEN #`, `PRINT #` and `INPUT #` let a BASIC program read and write
files on the card: high scores, notes, logs.

**A printer on the card.** `LPRINT` and `LLIST` write text files, and `COPY` saves the
screen as a picture.

**Help on the 2068.** `SAVE "tpi:help"` is a one-screen quick guide, and
`SAVE "tpi:help cat"` explains any TS-Pico command or BASIC keyword. Ryan Gray rewrote the
help pages for 2.x. `LOAD ""` with nothing mounted brings up a menu with help, a file picker
and the TS-Pico Commander file manager.

The recent releases also speed up the screen: the ROM now prints the TS-Pico's listings, help pages and
messages a piece at a time, as the Spectrum ROM does.

**Installing it.** The web updater does it in about fifteen minutes, from Chrome or Edge on
Windows, a Mac or Linux. You'll need a USB cable and the 2068 nearby
for the ROM step. Afterwards, copy the new `help` folder to your SD card from the updater
page's **SD card files** section.

- Web updater: https://timex-sinclair-projects.github.io/tspico-firmware-build/updater/
- What's new since 1.1: https://timex-sinclair-projects.github.io/tspico-firmware-build/updates/whats-new-since-1-1/
- How-to videos: Mac [VIDEO LINK], Windows [VIDEO LINK]

**Rather not do it yourself?** I'll upgrade your board for $15, including return postage
within the US. Email me first and I'll send the details; outside the US, get in touch and
we'll work something out.

**Something to load.** A ready-made SD card of 1,327 TS-2068 programs, every one
test-loaded on the TS-Pico, is a free download from archive.org:
https://archive.org/details/timex-sinclair-software-archive
