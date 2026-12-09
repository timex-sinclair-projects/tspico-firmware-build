# Upgrading your TS-Pico: the how-to video (Mac and Windows)

A short how-to for TS-Pico 2.x owners updating their board to the latest release
(2.5.5 at release, 2026-12-09): from 1.1, or from any 2.x. It is not the release video
([`video-script.md`](video-script.md)), which shows what's new. This one only shows the
update, step by step, slowly enough to follow along.

**One shoot, two videos.** Most of the update happens on the 2068 and is the same on both
computers. Shoot the shared parts once, and the computer parts once on a Mac and once on a
Windows PC. Then edit two videos:

| Video | Segments | Length |
|---|---|---|
| Upgrading your TS-Pico on a Mac | 1, 2, **3M**, 4, **5M**, 6, 7, 8 | about 7 minutes |
| Upgrading your TS-Pico on Windows | 1, 2, **3W**, 4, **5W**, 6, 7, 8 | about 7 minutes |

Segment 1's and 8's narration names the computer; record both wordings. Everything else is
shared.

The v3 card has its own updater page and no ROM step: leave it for a v3 video.

## Sources and shots

| Code | What | How |
|---|---|---|
| **TV** | The 2068's screen | VGA → USB capture, recorded on the Mac. |
| **CAM** | The desk: the 2068, the TS-Pico, the cable, the P10 jumper | A camera or phone on a stand. Close-ups of the board need a macro lens or a phone close in. |
| **MAC** | Chrome on the Mac | Screen recording of the browser window only, at 125 % zoom so the text reads on a phone. |
| **WIN** | Chrome or Edge on Windows 11 | Screen recording of the browser window at 125 % zoom, as on the Mac. |
| **GFX** | Titles and lower thirds | The release video's look: the warm gray, the red/yellow/green/blue bars, Poppins. |

## Before you shoot

- [ ] A v2 board on an older release, so the updater has something to do. 1.1 is best: it
      shows what most owners will see. Putting 1.1 back on a board means flashing an older
      MicroPython, which wipes the Pico's files: back them up first.
- [ ] The latest release is live: the updater's **Step 2** shows it.
- [ ] The Mac: Chrome, no TS-Pico tab already connected, Thonny closed.
- [ ] The Windows PC: Chrome or Edge, no TS-Pico tab already connected, Thonny closed. On
      Windows the update runs in the page too, over the USB cable; there is no program to
      download. (The page still links to `TS-Pico-Updater.exe`, for a Pico it can't connect
      to. The video doesn't show it.)
- [ ] An SD card with a `TAP` folder, in the TS-Pico.
- [ ] The P10 jumper fitted. Don't remove it at any point.
- [ ] A data USB cable (a charge-only cable shows nothing on the computer: worth a line in
      segment 2).
- [ ] Rehearse once on each computer. The whole update takes about fifteen minutes; most of
      it is waiting, which the edit speeds up.

## The script

Narration in the Andertone voice: "we" for the presenter and the viewer, one action per
line, the button names as they appear on screen, in bold in the lower thirds.

### 1. Open (0:00)

| Picture | Sound |
|---|---|
| **CAM**: the 2068 with the TS-Pico on the back. **TV**: the start-up line of the old release. | "This video shows how to update a TS-Pico to the latest release, on a Mac." / "…on a Windows PC." |
| **GFX**: "Upgrading your TS-Pico", "Mac" or "Windows", "About 15 minutes". | "It's free, it takes about fifteen minutes, and most of that is waiting. You'll need the TS-2068 with the TS-Pico plugged in, and a USB cable." |
| **CAM**: the TS-Pico close. | "The update replaces two things: the firmware on the Pico, and the TS-2068 ROM in the TS-Pico's flash chip. They're made to work together, so the updater always does both." |

### 2. Getting ready (0:40)

| Picture | Sound |
|---|---|
| **CAM**: the 2068's power switch going off. | "Start with the 2068 switched off. Leave the TS-Pico plugged into it." |
| **CAM**: the Micro-USB cable going into the Pico; the other end into the computer. | "Plug a USB cable into the Pico's socket and into the computer. The cable powers the Pico by itself. Use a cable that carries data: some phone-charging cables don't, and then the computer never sees the Pico." |
| **CAM**: the P10 jumper, close up. Lower third: "P10 jumper: leave it fitted". | "If your board has a P10 jumper, check that it's fitted. Writing the ROM needs it. Leave it on afterwards." |
| **MAC/WIN**: Thonny's icon in the dock or taskbar being closed (only if it was open). | "If you've used Thonny with the Pico, close it. Only one program can talk to the Pico at a time." |

### 3M. The updater, on a Mac (1:30)

| Picture | Sound |
|---|---|
| **MAC**: Chrome; the updater's address typed. Lower third: the address. | "Open Chrome, or Edge, and go to the TS-Pico web updater. The link is in the description." |
| **MAC**: Step 1, **Mac** clicked. Step 2 shows the release's firmware. | "Step 1 asks which computer we're using. Choose Mac. Step 2 shows the release we're about to install." |
| **MAC**: **Connect to TS-Pico**; Chrome's port picker; the Pico chosen; **Connect**. | "Click Connect to TS-Pico. Chrome lists what's plugged in; choose the Pico and click Connect." |
| **MAC**: Step 2's "Installed" line fills in. | "The page reads what's on the Pico now. Here it's version 1.1." |
| **MAC**: **Start**. The stages light up: BOOTSEL mode, Erase the Pico. | "Click Start. The page puts the Pico into its update mode, then erases it." |
| **MAC** (if it appears): Chrome asks for a folder; **RPI-RP2** chosen; **Allow**. | "If Chrome asks you to pick a drive, choose RPI-RP2 and allow it." |
| **MAC**: the **Update the TS-2068 ROM** stage, with its six steps. | "Now the page asks us to go to the 2068." |

### 3W. The updater, on Windows (1:30)

| Picture | Sound |
|---|---|
| **WIN**: Chrome; the updater's address typed. Lower third: the address. | "Open Chrome, or Edge, and go to the TS-Pico web updater. The link is in the description." |
| **WIN**: Step 1, **Windows** clicked. Step 2 shows the release's firmware. | "Step 1 asks which computer we're using. Choose Windows. The update runs right in this page; there's nothing to download or install. Step 2 shows the release we're about to install." |
| **WIN**: **Connect to TS-Pico**; the browser's port picker; the Pico chosen; **Connect**. | "Click Connect to TS-Pico. The browser lists what's plugged in; choose the Pico and click Connect." |
| **WIN**: Step 2's "Installed" line fills in. | "The page reads what's on the Pico now. Here it's version 1.1." |
| **WIN**: **Start**; the "This installs over the USB cable…" box, **OK**; the "This erases everything on the Pico…" box, **OK**. | "Click Start. The page reminds us to keep the 2068 switched off, and says it will erase the Pico and update the 2068's ROM. Click OK to both. Your SD card isn't touched." |
| **WIN**: the **Update the TS-2068 ROM** stage: "Sending the ROM updater…", the bar filling, then "Copying it into place…", sped up. | "The page sends the ROM updater down the USB cable. Then the Pico copies it into place, and it disconnects for up to half a minute while it does. Leave it plugged in; the page finds it again by itself." |
| **WIN**: the **Update the TS-2068 ROM** stage, with its six steps. | "Now the page asks us to go to the 2068." |

### 4. The ROM, on the 2068 (2:30)

Shared. **CAM** and **TV** only; the computer waits.

| Picture | Sound |
|---|---|
| **CAM**: the P10 jumper again, briefly. | "The P10 jumper is fitted." |
| **CAM**: the 2068 switched on. **TV**: the Spectrum-style or 2068 start-up screen. | "Switch the 2068 on." |
| **CAM** on the keys: `OUT 244,3`, **ENTER**. Lower third: `OUT 244,3`. | "Type OUT 244,3 and press ENTER. This switches to the Spectrum ROM, which loads the ROM updater." |
| **CAM** on the keys: `LOAD ""` (J, then SYMBOL SHIFT and P twice), **ENTER**. Lower third: `LOAD ""`. | "Type LOAD, J, then two quote marks, SYMBOL SHIFT and P twice, and press ENTER." |
| **TV**: the updater's progress, sped up, then **DONE**. Picture in picture: the computer's stage following along. | "The TS-Pico writes the new ROM. It takes about a minute. Wait for DONE." |
| **CAM**: the 2068 switched off. | "When it says DONE, switch the 2068 off." |

### 5M. Finishing, on a Mac (4:00)

| Picture | Sound |
|---|---|
| **MAC**: **The 2068 is off — continue** clicked. | "Back at the computer, click The 2068 is off, continue." |
| **MAC**: Install the firmware; Copy the files; sped up. **Done**. | "The page installs the firmware and copies its files to the Pico. When it says Done, the Pico is finished." |

### 5W. Finishing, on Windows (4:00)

| Picture | Sound |
|---|---|
| **WIN**: **The 2068 is off — continue** clicked. | "Back at the computer, click The 2068 is off, continue." |
| **WIN**: Install the firmware: sent, then "Copying it into place…"; Copy the files; sped up. **Done**. | "The page sends the firmware the same way, and the Pico disconnects once more while it copies it into place. Then the page copies the firmware's files to the Pico. When it says Done, the Pico is finished." |

### 6. Check it (5:00)

| Picture | Sound |
|---|---|
| **CAM**: the USB cable unplugged. | "Unplug the USB cable first. That gives the TS-Pico and its SD card a real power-off." |
| **CAM**: the 2068 switched on. **TV**: `2026 TS-Pico ROM v2.5`. | "Switch the 2068 on. The start-up line shows the new ROM, 2.5." |
| **TV**: `SAVE "tpi:info"` typed; firmware 2.5.5 and ROM 2.5. Lower third: `SAVE "tpi:info"`. | "SAVE "tpi:info" shows the firmware and the ROM. Here it's firmware 2.5.5 with ROM 2.5." |
| **TV**: `CAT`, the color listing. | "And CAT lists the SD card. The update is done." |

### 7. The SD card's help pages (5:40)

| Picture | Sound |
|---|---|
| **MAC/WIN**: the updater page's **SD card files** section; **Download SD card files (.zip)**. | "One more thing. Help on the 2068 comes from pages on the SD card, and the updater doesn't touch the card. Download the SD card files from the same updater page." |
| **CAM**: the SD card out of the TS-Pico, into the computer. **MAC/WIN**: the zip unzipped; the `help` folder dragged to the card, **Replace**. | "Put the SD card in the computer, unzip the download, and copy the help folder to the top of the card, replacing the old one. Copy TAP too if you like; your own files in it are kept." |
| **CAM**: the card back in the TS-Pico. **TV**: `SAVE "tpi:help"`. | "Put the card back, and SAVE "tpi:help" gives the quick guide." |

### 8. If something goes wrong, and close (6:20)

| Picture | Sound |
|---|---|
| **CAM**: the Pico's white BOOTSEL button, close. | "If the updater can't connect to the Pico, put it into update mode by hand. With the 2068 off, hold the Pico's little white BOOTSEL button, unplug and replug the USB cable, then let go. Then click Start without connecting." |
| **GFX**: the user manual's Appendix A; the address of the TS-Pico site. | "The steps are in Appendix A of the user manual, on the TS-Pico website." |
| **GFX** (optional, if David offers it): how to reach him. | *(If owners can send boards in for the update, say so here, in the words of the announcement email.)* |
| **CAM**: the 2068 with the TS-Pico. | "That's it. Your TS-Pico is up to date." |

## Editing notes

- **Speed up waits only**: erasing, the ROM write, the firmware copy. Keep clicks and typing
  at real speed, and hold each new screen long enough to read.
- **Lower thirds** for every button name and every command, in the words on the screen.
- **Zoom in** on the button about to be clicked; viewers watch on phones.
- **Picture in picture** for segment 4's wait: the TV large, the computer's progress small.
- **Don't show** the user's other browser tabs, Downloads folder contents or desktop icons.

## YouTube descriptions (draft)

Mac:

> How to update a TS-Pico (2.x board) to the latest release on a Mac, in about fifteen
> minutes. The web updater does it from Chrome or Edge.
>
> Web updater: https://timex-sinclair-projects.github.io/tspico-firmware-build/updater/
> User manual, Appendix A: https://timex-sinclair-projects.github.io/tspico-firmware-build/
>
> 0:00 What you'll need
> 0:40 Getting ready
> 1:30 The web updater
> 2:30 The ROM, on the 2068
> 4:00 Finishing up
> 5:00 Checking it worked
> 5:40 New help pages for the SD card
> 6:20 If it won't connect

Windows:

> How to update a TS-Pico (2.x board) to the latest release on Windows, in about fifteen
> minutes, with the TS-Pico Updater program.
>
> Web updater (choose Windows for the program): https://timex-sinclair-projects.github.io/tspico-firmware-build/updater/
> User manual, Appendix A: https://timex-sinclair-projects.github.io/tspico-firmware-build/
>
> 0:00 What you'll need
> 0:40 Getting ready
> 1:30 Downloading and running TS-Pico Updater
> 3:00 The ROM, on the 2068
> 4:30 Finishing up
> 5:00 Checking it worked
> 5:40 New help pages for the SD card
> 6:20 If it won't connect

Update the times from the finished edit.
