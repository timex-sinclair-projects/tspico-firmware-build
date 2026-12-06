<!-- To Thomas "TJ" Ferreira, about covering TS-Pico 2.5.3 on his YouTube channel.
     Fill in: his address, the video links, and whether you can lend him a board (the
     bracketed paragraph: keep it or cut it). -->

**Subject:** TS-Pico 2.5: the 2068's disk keywords finally work

Hi TJ,

I help maintain the TS-Pico, the SD card interface for the Timex Sinclair 2068 that Ricardo
Calcagno created with Gustavo Pane. We've just released version 2.5.3, a free upgrade, and I
think it would make a good episode for your channel.

The hook: Timex built `CAT`, `COPY`, `MOVE`, `ERASE` and `FORMAT` into the 2068's ROM for a
disk drive that never shipped, and they've done nothing for forty years. On the TS-Pico they
now work, on an SD card, from plain BASIC. Some other things that show well on camera:

- `CAT` listing the card in color, with folders and wildcards;
- `SAVE "f:title.scr" SCREEN$` saving a picture you can open on a modern computer;
- BASIC programs reading and writing files with `OPEN #`, `PRINT #` and `INPUT #`;
- `LPRINT` and `COPY` going to a virtual printer on the card;
- the 2068 switching into a ZX Spectrum and loading from the same card;
- a real cartridge in the 2068's own dock slot, alongside the TS-Pico;
- help for every command and BASIC keyword on the 2068's screen;
- a free SD card image of 1,327 TS-2068 programs, every one test-loaded on the TS-Pico.

Everything is open source, and the real firmware also runs beside ZEsarUX and Fuse, so
you can show it in an emulator too.

[If you'd like hardware to film, I can lend you a TS-Pico with a card ready to go.]

Some links:

- What's new since 1.1: https://timex-sinclair-projects.github.io/tspico-firmware-build/updates/whats-new-since-1-1/
- The user manual and Quick Start: https://timex-sinclair-projects.github.io/tspico-firmware-build/docs/
- The upgrade, step by step: Mac [VIDEO LINK], Windows [VIDEO LINK]
- Source: https://github.com/timex-sinclair-projects/tspico-firmware-build

I'm glad to answer questions, send screenshots, or get on a call if that helps.

Thanks,

David Anderson
