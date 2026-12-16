<!-- To every TS-Pico owner. All are on 1.1. Send from David's own address; owners reply to it.
     Fill in the two video links before sending. BCC the list. -->

**Subject:** Your TS-Pico has a free upgrade: CAT, COPY, MOVE, ERASE and FORMAT now work

Hi,

You're getting this because you have a TS-Pico. Yours runs version 1.1, the software it
shipped with. Version 2.5.8 is out now, and it's a free upgrade. You can install it yourself in
about fifteen minutes, or send the board to me and I'll do it.

## What's new since 1.1

- **The 2068's disk keywords work.** Timex built `CAT`, `COPY`, `MOVE`, `ERASE` and `FORMAT`
  into the 2068 and never finished them. Now they work on your SD card. `CAT` lists the card in
  color, with wildcards and folders: `CAT "games/b*"`, `COPY "*.tap" TO "backup"`.
- **Single files, not just tapes.** Put `f:` in front of a name and `LOAD` and `SAVE` use a
  file of its own: `SAVE "f:title.scr" SCREEN$` saves a picture your computer can open.
- **Files your programs can read and write.** `OPEN #`, `PRINT #` and `INPUT #` work with files
  on the card: high-score tables, notes, logs.
- **A printer on the card.** After `SAVE "tpi:picopt"`, `LPRINT` and `LLIST` write text files,
  and `COPY` saves the screen as a picture.
- **Help on the 2068.** `SAVE "tpi:help"` gives a quick guide, and `SAVE "tpi:help cat"`
  explains any command or BASIC keyword. Ryan Gray wrote the pages.
- **A menu when nothing is mounted.** `LOAD ""` brings up a file picker, help, and the
  TS-Pico Commander file manager.
- **Reports, not hangs.** A mistake gives a report at once, and BREAK stops any TS-Pico
  command safely.
- **Cartridges and Spectrum mode** work better, and a real cartridge can now go in the 2068's
  own dock slot.

**One habit to change.** TS-Pico commands are now `SAVE` commands: `SAVE "tpi:dir"`, not
`LOAD "tpi:dir"`. `LOAD "tpi:..."` only mounts a file. `CAT` does most of what `tpi:dir` did.

The whole list is on the website:
https://timex-sinclair-projects.github.io/tspico-firmware-build/updates/whats-new-since-1-1/

## Option 1: Upgrade it yourself (free, about 15 minutes)

There's a short video of the whole thing, on a Mac and on Windows:

- Mac: [VIDEO LINK]
- Windows: [VIDEO LINK]

**You'll need:**

- your 2068 with the TS-Pico plugged in, as it is now;
- a Windows PC, Mac, Linux or ChromeOS computer, with **Chrome** or **Edge**;
- a Micro-USB cable that carries data. Some phone-charging cables don't, and the computer
  never sees the Pico.

**Before you start:**

- **Switch the 2068 off.** Leave the TS-Pico plugged into it. The USB cable powers the Pico by
  itself, and you'll only switch the 2068 on when you're told to.
- Check that the **P10 jumper** on the TS-Pico is fitted, and leave it fitted afterwards.
  Writing the new ROM needs it.
- If you've used Thonny with the Pico, close it.

**The steps:**

1. Plug the USB cable into the Pico and into your computer.
2. Open the web updater:
   https://timex-sinclair-projects.github.io/tspico-firmware-build/updater/
3. At **Step 1**, choose your computer: **Windows** or **Mac** (on Linux and ChromeOS,
   choose Mac). The update runs in the page; there's nothing to download or install.
4. Click **Connect to TS-Pico**. The browser lists what's plugged in: choose the Pico and
   click **Connect**. The page shows what's installed now: 1.1.
5. Click **Start**, and click **OK** when it says it will erase the Pico. Your SD card isn't
   touched. On a Mac, if Chrome asks you to pick a drive, choose **RPI-RP2**. On Windows the
   Pico disconnects for up to half a minute at a time while it installs each part: leave it
   plugged in.
6. When the updater asks for the ROM step, go to the 2068:
   1. Switch the 2068 **on**.
   2. Type `OUT 244,3` and press **ENTER**.
   3. Type `LOAD ""` and press **ENTER**.
   4. Wait for **DONE** on the TV, about a minute. The updater follows along.
   5. Switch the 2068 **off**.
7. Back at the computer, click **The 2068 is off — continue**. The updater installs the
   firmware and copies its files to the Pico.
8. When it says **Done**, unplug the USB cable first, then switch the 2068 on. The start-up
   line reads `2026 TS-Pico ROM v2.5`, and `SAVE "tpi:info"` shows firmware 2.5.8.

**Then add the help pages to your SD card.** The help lives on the card, and the updater
doesn't touch the card. On the updater page, under **SD card files**, click **Download SD
card files**. Put the SD card in your computer, unzip the download, and copy the `help` and
`TAP` folders to the top of the card. Your own files in `TAP` are kept. Put the card back,
and try `SAVE "tpi:help"`.

**If the updater asks you to take the SD card out,** take it out of the TS-Pico. The update
carries on by itself; put the card back when it's finished. And if `LOAD ""` ever shows a
garbled name where it should say `Program: tsupdate`, do the same: take the card out and type
`LOAD ""` again.

**If the updater can't connect,** put the Pico into update mode by hand. With the 2068 off,
hold the Pico's little white **BOOTSEL** button, unplug and replug the USB cable, then let go.
A drive called **RPI-RP2** appears; leave it alone. Then click **Start** without connecting.

Appendix A of the user manual has all of this too:
https://timex-sinclair-projects.github.io/tspico-firmware-build/docs/

## Option 2: Send it to me ($15, return postage included)

If you'd rather not do it yourself, I'll upgrade it for you. It's **$15**, including postage
back to you within the US. Outside the US, get in touch and we'll work out the options.

1. **Reply to this email first.** I'll send you my address and how to pay.
2. **In the box:** the TS-Pico board and its SD card (I'll put the new help pages on it), and
   a note with your name, return address and email. No cables or power supply needed.
3. Pack the board in an anti-static bag if you have one, with padding around it.

I'll upgrade it, test it on a 2068, and mail it back as soon as it's done.

## Something more to load

There's a ready-made SD card of 2,334 TS-2068 programs, every one test-loaded on the
TS-Pico, free from archive.org:
https://archive.org/details/timex-sinclair-software-archive

Questions? Just reply.

Thanks for being a TS-Pico owner,

David
