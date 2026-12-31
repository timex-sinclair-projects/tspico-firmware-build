# TS-Pico User Manual

<!-- v2 -->
### For the TS-Pico Interface for the Timex Sinclair 2068 — version 2.5
<!-- /v2 -->
<!-- v3 -->
### For the TS-Pico v3 card for the Timex Sinclair 2068 — version 2.5
<!-- /v3 -->

## Contents

1. Meet the TS-Pico
2. Installing Your TS-Pico
3. Getting Around: Files, Folders and Tapes
4. Loading and Saving
5. Native Files with `f:`
6. Streams and Channels: `OPEN #`
7. The Virtual Printer
<!-- v2 -->
8. ROM Slots, Cartridges and the Flash Chip
<!-- /v2 -->
<!-- v3 -->
8. ROM Slots and Cartridges
<!-- /v3 -->
9. ZX Spectrum Mode
10. Command Reference
11. When Things Don't Go As Expected

Appendices

- A. Upgrading Your TS-Pico
- B. Reports at a Glance
- C. Command Quick Reference
- D. Settings, `config.ini` and TPMODE
- E. The TS-Pico Team
<!-- v3 -->
- F. The Modem
- G. Speech
<!-- /v3 -->

---

# Chapter 1: Meet the TS-Pico

<!-- keywords: tpi: · VERBOSE · reports -->

> **Chapter Preview.** Know what the TS-Pico does, give it a command, and read the reports it
> gives back.

## 1.1 What is the TS-Pico?

Remember loading programs from cassette? You'd press PLAY, wait while the tape warbled, and
hope nothing went wrong at minute four. The TS-Pico retires the cassette. It plugs into the
2068's expansion connector and keeps your programs on a micro SD card, in the same **TAP**
files that emulators use. A `LOAD ""` that took minutes now takes a moment.

<!-- v2 -->
Inside is a Raspberry Pi **Pico** running MicroPython. It talks to the 2068 through two I/O
ports and looks after the SD card. Next to it on the board are:

- **512K of Flash memory**, holding sixteen 32K "slots": the TS-Pico 2068 ROM, a ZX Spectrum
  ROM, a few utility ROMs and cartridges, and room for your own;
- **512K of static RAM**, sixteen more slots that are lost when the power goes off.
<!-- /v2 -->
<!-- v3 -->
The v3 card is built around a Raspberry Pi **RP2350** chip running MicroPython. It talks to
the 2068 through two I/O ports, looks after the SD card, and has no memory chips: it serves the
2068's ROM and cartridges from its own memory. It keeps:

- sixteen 32K **Flash slots** in its own memory: the TS-Pico 2068 ROM, a ZX Spectrum ROM, a
  few utility ROMs and cartridges, and room for your own;
- sixteen **RAM slots**, lost when the power goes off.

It also has a **WiFi modem**, which programs written for the Timex TS2050 modem use to reach
hosts on the internet, and which downloads programs from the Timex/Sinclair archive straight
onto the SD card (Appendix F).
<!-- /v3 -->

The TS-Pico replaces part of the 2068's own ROM with its own version, so the ordinary
commands **LOAD**, **SAVE**, **VERIFY** and **MERGE** go to the SD card, and a family of new commands
lets you look after files and folders.

**What you can do with it:**

- Load and save programs, screens, code and data to TAP files on the SD card
- Browse, create, copy, rename and delete files and folders, and show a file on the screen
- Save a program as a plain file (`foo.bas`, `foo.scr`), not only inside a TAP
- Read and write text and data files from BASIC with `OPEN #`, `PRINT #` and `INPUT #`
- Capture `LPRINT`, `LLIST` and `COPY` to text and picture files
- Run cartridges (DCK files) and alternative ROMs from the Flash slots
<!-- v3 -->
- Run ROMs and cartridges straight from the SD card
- Dial bulletin boards over WiFi with TS2050 terminal programs such as MTERM
<!-- /v3 -->
- Switch the 2068 into a ZX Spectrum and load Spectrum tapes

## 1.2 How TS-Pico commands work

Most of the time you use the 2068's own BASIC. LOAD, SAVE, VERIFY and MERGE work as they
always have, with the SD card in place of the tape. The disk keywords that Timex printed on
the keyboard but never made work, such as CAT, ERASE, FORMAT and MOVE, now work on the card,
and COPY and LIST also take a file name:

```basic
CAT
MOVE TO "games"
COPY "frogger.tap" TO "old"
LIST "notes.txt"
```

Those list the files, go into the folder `games`, copy `frogger.tap` into the folder `old`, and
show a text file.

**Where there's a keyword, use it.** This manual does. A keyword takes any string expression,
such as `CAT a$` or `ERASE "old"+n$`, and a name of up to 64 characters.

For everything else there's a special file name: one that starts with `tpi:`. When the 2068
sees `SAVE "tpi:..."`, it doesn't save anything; it sends the rest of the name to the TS-Pico
as a command.

```basic
SAVE "tpi:info"
```

That shows the TS-Pico's status. The rules are simple:

- **Commands use SAVE.** `SAVE "tpi:info"`, `SAVE "tpi:verbose"`, `SAVE "tpi:close"`.
- **LOAD "tpi:..." mounts a file.** `LOAD "tpi:frogger.tap"` makes `frogger.tap` the "tape" that
  `LOAD ""` reads from. There's no keyword for mounting by name, and it's the `tpi:` name you'll use most.
  There are no other LOAD commands.

  > **Coming from version 1.1?** Version 1.1 used `LOAD "tpi:dir"`, `LOAD "tpi:path"` and so on.
  > In this version they are all `SAVE` commands, and most have a keyword: `CAT` for `tpi:dir`.
  > `LOAD "tpi:dir"` now tries to mount a file called `dir`, and gives Report F.

- **Upper or lower case doesn't matter** in the command word: `tpi:INFO`, `tpi:info` and
  `TPI:Info` all work.
- **Anything after a space is the argument:** `SAVE "tpi:automount menu.tap"`.
- **The whole name, `tpi:` included, must fit in 31 characters.** The 2068 accepts a longer one
  when you type the line, but stops with **C Nonsense in BASIC** when it runs. Watch for this
  when a program builds the name from a string: `SAVE "tpi:automount "+m$` works only while
  `m$` is at most 17 characters. A keyword's name can be up to 64.
- **Some commands take numbers** after the name, written the way you'd save a block of code:

  ```basic
  SAVE "tpi:log" CODE 0,500
  ```

  Nothing is saved: this shows the last 500 characters of the TS-Pico's log. The two numbers
  (we'll call them *a* and *b*) are passed to the command, and each command says what they mean. Leaving `CODE` off is the same as `CODE 0,0`.

Every keyword has a `tpi:` command behind it: CAT is `tpi:dir`, MOVE TO is `tpi:cd`. You'll
meet those in older programs and listings, and Chapter 10 gives both. A few of them can do
something the keyword can't, such as showing a long file name in full; where that's so, the
chapters say what and how, in a box headed **What only the command does**.

**Help on the 2068 itself.** `SAVE "tpi:help"` shows a quick guide to the everyday commands,
and `SAVE "tpi:help cat"` explains one, keyword or command. `SAVE "tpi:help ?"` lists everything
it knows about, including topics such as `mounting`, `printing`, `streams` and `basic`. The pages are on the SD card, so the help needs the card in place.

## 1.3 Quiet or chatty: VERBOSE

Out of the box, most TS-Pico commands work quietly: a successful command gives you **0 OK**, and a failed one gives you a report such as **F Invalid file name**. That keeps
programs tidy. While you're learning, you'll probably want to see what's going on:

```basic
SAVE "tpi:verbose on"
```

Now commands tell you what they did ("Changed dir to: games") and why they failed ("File does
not exist: frogr.tap"). Turn it off again with `SAVE "tpi:verbose off"`. Some commands, such as **CAT**,
**INFO** and the other listings, always show their output whatever the setting, and so do a few
messages, such as `No SD card`. Every other message in this manual appears only in verbose
mode: with it off, you see only the report.

## 1.4 The reports you'll see

When something goes wrong, the TS-Pico hands the 2068 a status, and the 2068 turns it into one
of its familiar reports at the bottom of the screen:

| Report | What it usually means with the TS-Pico |
|---|---|
| **0 OK** | Done |
| **F Invalid file name** | The file or folder isn't there, or the name isn't allowed |
| **Q Parameter error** | The command understood you but can't do it (file in use, not empty, wrong mode…) |
| **A Invalid argument** | A `CODE a,b` or an argument the command doesn't accept |
| **C Nonsense in BASIC** | An unknown `tpi:` command, or extra words the command doesn't expect |
| **R Tape loading error** | Data was damaged on the way, a TAP file is damaged, or a LOAD found nothing matching |
| **8 End of file** | You read past the end of a file |
| **6 Number too big** | A number out of range, such as a file index |
| **D BREAK - CONT repeats** | You pressed **BREAK**, or answered N to a "Replace?" question |
| **J Invalid I/O device** | The TS-Pico didn't answer. See Chapter 11 |
| **T TS-Pico reset, try again** | The TS-Pico gave up on a transfer and reset itself. Try again |

Appendix B has the full list.

## 1.5 Summary

1. The TS-Pico keeps your programs on a micro SD card and makes LOAD and SAVE fast.
2. BASIC keywords such as CAT, MOVE TO, COPY and ERASE work on the card. Use them where they exist.
3. `SAVE "tpi:command"` sends any other command, and `CODE a,b` after it passes two numbers.
   `LOAD "tpi:file"` mounts a file.
4. Turn on `SAVE "tpi:verbose on"` to see messages while you learn.
5. Errors come back as ordinary 2068 reports.

---

# Chapter 2: Installing Your TS-Pico

<!-- keywords: SD card · jumpers · CAT -->

> **Chapter Preview.** Fit the TS-Pico, read its light and buttons, prepare an SD card, and run
> your first command.

## 2.1 Before you begin

You'll need:

- your Timex Sinclair 2068 and its power supply;
- the TS-Pico board;
- an expansion bus board;
- a micro SD card. Your TS-Pico came with one, already set up.

![The Timex Sinclair 2068, seen from the front left](images/ts2068.svg)

> **Warning.** Switch the 2068 off before you connect or disconnect anything, and take out any
> cartridge in the 2068's cartridge slot.

## 2.2 Fitting the board

The TS-Pico goes into an expansion bus board, and the bus board plugs into the expansion
connector at the back right of the 2068.

![The back of the 2068: the expansion connector is the wide slot at the lower left](images/ts2068-rear.svg)

*The back of the 2068. Seen from behind, the expansion connector is the wide slot on the left.*

The TS-Pico plugs into one of the bus board's slots. Any slot works; many people use the one
nearest the 2068.

![An expansion bus board: the long connector at the front goes into the 2068, and cards go into its four slots](images/bus-expansion.svg)

*An expansion bus board. The connector at the front goes into the 2068; the TS-Pico goes into
one of the four slots.*
<!-- v2 -->

![The 2068 with an expansion bus board behind it and the TS-Pico standing in the slot nearest the 2068](images/ts2068-bus-tspico.svg)

*The TS-Pico on a 3-slot expansion bus, in the slot nearest the 2068.*
<!-- /v2 -->

<!-- v2 -->
> **Warning.** Set the BUSISO bypass for the TS-Pico's slot, or the TS-Pico won't work. The bus has "BUSISO bypass" jumpers or switches on its right-hand side, between
> the card-edge connectors.
>
> - With jumpers: remove the jumper for the TS-Pico's slot. Park it on a single pin so it
>   doesn't get lost.
> - With switches: slide the BUSISO switch towards the 2068. The other switches stay towards the
>   back of the board, away from the 2068.
<!-- /v2 -->

Both connectors are keyed, so they only go in one way. Expect a fair amount of resistance when
you press the board home. That's normal. If you find yourself forcing it, stop and check that
the key lines up with the notch.

<!-- v2 -->
## 2.3 A tour of the board

![The TS-Pico board: the Pico at the upper left, the SD card slot at the upper right, the three buttons below it with JP5, JP3 and JP2, P10 near the top and JP4 and JP1 at the lower right](images/tspico-board.svg)

*The TS-Pico board, component side. The labels match the jumpers described below.*

**The Pico** is the small green board with a white **BOOTSEL** button and a Micro-USB socket.
You only need the USB socket for updating the firmware (Appendix A). In normal use the TS-Pico
takes its power from the 2068.

**The buttons.** The TS-Pico has three pushbuttons:

- **TS Reset** restarts the 2068, as its own reset does. The TS-Pico keeps its state: the
  mounted file, the current folder and so on.
- **Pico Reset** restarts the Pico. Use it only as a last resort, and never while a file is
  being written.
- **NMI** isn't used by the standard ROM.

**The LED.** The Pico's green LED (dimmed, set by `LED_BRIGHTNESS`, Appendix D) tells you what it's doing:

| What you see | What it means |
|---|---|
| A short flash every couple of seconds | Idle, waiting for a command |
| Steady on | Busy with a command, a SAVE or a listing |
| Flickering | Copying a file you've just mounted |
| A burst of fast blinks | Something went wrong, for example a file that wouldn't mount |
| Two short flashes every couple of seconds | Running without an SD card (see 2.6) |

**The jumpers.**

- **P10** enables writing to the Flash chip. Keep it fitted: you need it to update the ROM and
  to put cartridges and ROMs into the Flash slots.
- **JP4** chooses the TS-Pico's I/O port range. Leave it on the default `$00..$0F` setting (the
  TS-Pico uses ports 14 and 15).
- **JP1** lets the TS-Pico cooperate with a device plugged in "behind" it on an expansion bus.
- **JP2, JP3 and JP5** are for wiring remote copies of the buttons, for example in a case.

**The SD card slot** is at the upper right corner of the TS-Pico board. The card goes in
contacts first and clicks into place.
<!-- /v2 -->
<!-- v3 -->
## 2.3 A tour of the card

**The edges.** Along the left edge, from the top: the WiFi aerial (part of the modem module),
a **USB-C** socket, and the **micro SD card** socket. You only need the USB socket to update
the firmware (Appendix A). In normal use the card takes its power from the 2068; with a USB
cable connected it can also be powered from the computer.

**The buttons.** Along the top edge, left to right:

- **TS Reset** restarts the 2068, as its own reset does. The TS-Pico keeps its state: the
  mounted file, the current folder and so on.
- **NMI** isn't used by the standard ROM.
- **RUN** restarts the card itself. Use it only as a last resort, and never while a file is
  being written.
- **BOOTSEL** is for installing firmware by hand (Appendix A).

There are no jumpers to set on the card.

**The LED.** The card's LED (dimmed, set by `LED_BRIGHTNESS`, Appendix D) tells you what it's
doing:

| What you see | What it means |
|---|---|
| A short flash every couple of seconds | Idle, waiting for a command |
| Steady on | Busy with a command, a SAVE or a listing |
| Flickering | Copying a file you've just mounted |
| A burst of fast blinks | Something went wrong, for example a file that wouldn't mount |
| Two short flashes every couple of seconds | Running without an SD card (see 2.6) |

**The audio jack** gives the card's speech (Appendix G), mixed with the 2068's own sound.
**The joystick socket** takes an Atari-style joystick, which programs read as a Kempston
joystick (9.4). **The other connector**, a display header, is for features coming in later
firmware.
<!-- /v3 -->

## 2.4 The micro SD card

Your card came ready to use. If you set up a new one:

1. Format it **FAT32** on your computer. Cards up to 16GB work.
2. Create a folder called **`TAP`** at the top level of the card. The TS-Pico treats `TAP` as
   its root folder. (It makes the folder on a card that doesn't have one.)
3. Copy your `.tap` files into `TAP`, or into folders inside it. Keep each folder to about
   100 files (see 3.1).
4. If you like, copy the `help` folder from the TS-Pico release to the top level of the card,
   next to `TAP`. That's where `SAVE "tpi:help word"` finds its help pages.

<!-- v3 -->
The card goes into the socket on the card's left edge, contacts first, and clicks into place.
A switch in the socket tells the TS-Pico whether a card is in, so you can take it out and put it
back between commands.
<!-- /v3 -->

**Swapping cards.** You can change cards while the 2068 is on. The next command that reads the
card (a `CAT` will do) notices it's a different card and reads it
afresh. You stay in the same folder if the new card has it, and the mounted TAP stays mounted
if the new card has that file too; otherwise you're back at the top, with nothing mounted.
Append is switched off, so a SAVE can't land in a file on the other card, and any files open
with `OPEN #` are closed.

**Naming files.** Stick to letters, digits, `-` and `_` for anything you'll SAVE from the 2068. The TS-Pico accepts longer names and spaces when *loading*, but a plain `SAVE "name"` only allows letters, digits, `-` and `_`.

## 2.5 Switching on

You'll need the TS-Pico fitted (2.2) and an SD card in its socket (2.4).

1. Switch the 2068 on.
<!-- v2 -->

   You should see the screen look frozen or garbled for a couple of seconds while the Pico
   starts, and the Pico's LED blinking while it opens the SD card and reads your `TAP` folder.
   Then the 2068 starts, with the usual copyright lines and the TS-Pico's own line, which
   includes the ROM version, for example `2026 TS-Pico ROM v2.5`.
<!-- /v2 -->
<!-- v3 -->

   You should see the screen stay dark for a moment while the card loads the ROM into its
   memory and opens the SD card. Then the 2068 starts, with the usual copyright lines and the
   TS-Pico's own line, which includes the ROM version, for example `2026 TS-Pico ROM v2.5`.
<!-- /v3 -->
2. Press **ENTER**.

   You should see the flashing **K** cursor.
3. Type `CAT` and press **ENTER**.

   You should see a listing of your `TAP` folder, even if it's empty:

   ```
   Path:/TAP
   SD: 7.4 GB; free: 7.2 GB
   File Name                   Size
   --------------------------------
   <GAMES>                      0 B
   000 frogger.tap            12 kB
       notes.txt              300 B
   ```

Your TS-Pico is working. Plain `CAT` gives the same listing.

Folders come first, in angle brackets. Each TAP, TZX, DCK, ROM or BIN file gets a three-digit
**index number**. Other files, such as `notes.txt`, are listed without one.

## 2.6 If the SD card isn't found

**Symptom.** The LED gives **two** short flashes every couple of seconds instead of one, and any
command that needs the card says so:

```
No SD card. Insert one and
try again.
J Invalid I/O device, 0:1
```

The TS-Pico keeps running without a card. Commands that don't need it, such as
`SAVE "tpi:info"`, keep working, and so does `LOAD ""` from a TAP you mounted earlier. A `SAVE`
is refused before anything is sent, so your program is still in memory.

**Fix.**

1. Put the card in, or take it out and push it back in.
2. Type the command again.

   You should see your directory listing. The TS-Pico looks for the card every time, so there's
   nothing else to do. A freshly formatted card works too: the TS-Pico makes its `TAP` folder.

**Fallback.** If the card still isn't found, give the whole system a fresh start:

1. Switch the 2068 off.
<!-- v2 -->
2. Unplug the Pico's USB cable, if it's connected to a computer.
<!-- /v2 -->
<!-- v3 -->
2. Unplug the card's USB cable, if it's connected to a computer.
<!-- /v3 -->
3. Wait a few seconds, then switch the 2068 back on.

If the card still isn't found after that, try it in a computer: it may need formatting (FAT32),
or it may be write-protected, in which case the TS-Pico can't make its `TAP` folder.

**Likely cause.** It's most common after a *warm boot*: the TS-Pico restarted while it stayed
powered, for example after a firmware update with the USB cable connected. The SD card stays
powered through the restart and can be left waiting for something that never arrives. It only
recovers once it loses power, which taking the card out, or switching everything off, does.

## 2.7 Summary

<!-- v2 -->
1. Switch the 2068 off before connecting anything, and set the BUSISO bypass for the TS-Pico's
   slot on the expansion bus.
<!-- /v2 -->
<!-- v3 -->
1. Switch the 2068 off before connecting anything.
<!-- /v3 -->
<!-- v2 -->
2. Keep the P10 jumper fitted.
<!-- /v2 -->
<!-- v3 -->
2. The card has no jumpers of its own.
<!-- /v3 -->
3. Your files live in the SD card's `TAP` folder; the TS-Pico makes it on a blank card.
4. A short LED flash every couple of seconds means all is well.
5. Two LED flashes mean there's no SD card. Put one in, or reseat it, and type the command
   again; if that doesn't do it, switch off with the USB unplugged.

---

# Chapter 3: Getting Around: Files, Folders and Tapes

<!-- keywords: CAT · MOVE TO · COPY · MOVE · ERASE · LIST · FFW · REW -->

> **Chapter Preview.** List what's on the card, move between folders, copy, rename and delete
> files, and mount a TAP file so that `LOAD ""` reads from it.

While you explore, `SAVE "tpi:help"` is never far away: `SAVE "tpi:help cat"`,
`SAVE "tpi:help copy"` and so on explain each keyword in this chapter on the 2068's screen
(1.2).

## 3.1 What's on the card? CAT

```basic
CAT
```

The listing shows the folder you're in (the *current folder*), the card's name, how big the
card is and how much space is free, then folders, then files. The card's name is its label,
the name a PC or Mac shows for it, or `SD` if it has none (`FORMAT ":GAMES"` names it; see
10.1). If the listing is longer than the screen, you'll see `Scroll? (Y/n)` with a percentage
showing how far through you are. Press **Y** or **ENTER** for more, a number **1** to **9** to
scroll that many lines, or **N** to stop.

`CAT` can do more than list the current folder:

| Type | What it does |
|---|---|
| `CAT "games"` | A different folder, without going there |
| `CAT "*.tap"` | Only the TAP files |
| `CAT "games/b*"` | Files in games starting with b |
| `CAT "frogger.tap"` | The blocks inside a TAP file |
| `CAT ">"` | The blocks inside the mounted TAP |
| `CAT ""` | A menu: pick a file to mount (3.4) |
| `CAT #4` | The listing into the file open on stream 4 (6.5) |

`*` matches any run of characters and `?` matches exactly one. They work in the last part of a
path.

To see what's inside a file, **LIST** it: `LIST "notes.txt"` shows a text file on the screen,
and any other file as a hex dump (10.1).

> **Note:** keep each folder to about 100 files. `CAT` shows about 20 at a time, so a folder of
> 100 is five screens to page through; a few folders, say by type or by letter, are easier to
> find your way around. Folders of up to 300 files have been tested and work.

![CAT: the path and card on a blue bar, then the folders, and each file's number on a cyan chip](images/cat.png)

*`CAT` on a card with four folders and eight files. `{game}.tap` and `jet~1.tap` appear as
`?game?.tap` and `jet?1.tap`; see below.*

> **By the way:** `CAT` checks the card before it lists the folder. After you swap cards you
> see the new card, and if you take the card out, add files from a computer and put it back,
> the new files are there too. No restart needed.

**Long names.** A name too long for the line is shortened in the middle with `>`. CAT can't
show it in full, but the command behind it can: `SAVE "tpi:dir" CODE 2,0` lists every file's
full name with its number, and `SAVE "tpi:dir" CODE 1,5` shows file 5's.

**Names with characters the 2068 can't show.** A file named on a computer can contain characters
the 2068 doesn't have on its keyboard or prints as something else: `|` and `~` come out as the
keywords STICK and FREE, `{` and `}` can come out as ON ERR and SOUND, and accented letters
don't exist at all. The listing shows each of them as `?`, for example `?game?.tap` for
`{game}.tap`. You can type the name just as it's shown; see 3.4.

## 3.2 Folders: MOVE TO

To go into a folder:

```basic
MOVE TO "games"
```

The first line of `CAT` shows where you are now. A few special names help you get around:

| Name | Takes you to |
|---|---|
| `..` | The folder above. You can't go above the root. |
| `/` | The root, the card's `TAP` folder |
| `-` | The folder you were in before the last change |
| `games/arcade` | A folder inside a folder |
| `/games` | A path from the root |

So `MOVE TO ".."` goes up a level and `MOVE TO "-"` takes you back to where you were.

**Picking a folder from a list.** `MOVE TO ""` shows the folders here as a numbered menu. Press
a digit **0**-**9**, or **Q W E R T Y** for items 10 to 15, to go into one; **B** goes back a
page, any other key goes forward, and **N** quits.

![The folder menu: each folder with a digit to press, and the prompt at the bottom](images/cd-menu.png)

*The `MOVE TO ""` menu, waiting for a key.*

**Making a folder:**

```basic
FORMAT "tools/"
```

The slash at the end is what makes it a folder.

> **What only the commands do.** `MOVE TO` and FORMAT cover everyday use. Their `tpi:`
> commands (10.3) go a step further:
>
> - `SAVE "tpi:cd" CODE 0,1` picks from **every** folder on the card, not just the ones here;
> - `SAVE "tpi:cd games" CODE 1,0` goes into `games` and lists it, and `CODE 1,1` goes in and
>   lets you pick a file to mount;
> - `SAVE "tpi:md tools" CODE 1,0` makes the folder and goes into it;
> - `SAVE "tpi:path"` shows the current folder on its own, without a listing.

## 3.3 Copying, renaming and deleting

```basic
COPY "game.tap" TO "copy.tap"
COPY "game.tap" TO "games"
COPY "*.tap" TO "games"
```

The first makes a second copy, `copy.tap`. The second puts a copy in the folder `games`, and
the third copies every TAP file here into `games`.

```basic
MOVE "old.tap" TO "new.tap"
MOVE "game.tap" TO "games"
ERASE "old.tap"
ERASE "*.bak"
```

MOVE renames a file, or moves it into a folder. ERASE deletes a file, or every file that
matches a pattern.

- **COPY** leaves the original where it is; **MOVE** doesn't. MOVE renames folders too.
- Neither ever overwrites: if the new name is taken, you get **F Invalid file name**.
- **ERASE** deletes a single file **without asking**. With a pattern it asks `Erase NAME (Y/N)?`
  for each file.
- ERASE removes a folder only if it's empty, and only with a slash: `ERASE "tools/"`.
- The mounted file can't be renamed, moved or erased: you'll get **Q Parameter error**. Eject
  it first (3.7).

Section 10.1 has every message these give.

> **What only the command does.** To delete a file but be asked first, or to pick it by its
> number in the listing, use `SAVE "tpi:rm old.tap"` or `SAVE "tpi:rm 03"`: it asks
> `Remove "old.tap" (y/N)?` before it does anything.

## 3.4 Mounting a TAP file

A TAP file is a recording of a cassette: a series of blocks, as they'd appear on tape.
To use one, you **mount** it. Think of it as putting the cassette in the player:

```basic
LOAD "tpi:frogger.tap"
```

This is the one `tpi:` name everyone needs: there's no keyword for mounting by name. Now `LOAD ""`
loads from that file, one program after another, as a tape would. The TS-Pico copies the TAP
into its own memory while it mounts it. The LED flickers for a moment, and big files take a
second or two.

You can also mount a file by the **index number** shown in the listing:

| Type | What it does |
|---|---|
| `LOAD "tpi:00"` | The file listed as 000 |
| `LOAD "tpi:12"` | The file listed as 012 |

Use at least two digits. `LOAD "tpi:3"` is too short for the 2068 to take it as a TS-Pico
command: it's an ordinary LOAD of a program called `tpi:3`. Type `LOAD "tpi:03"`.

**Remember:**

- Mounting only looks in the **current folder**. Use `MOVE TO` first.
- Only TAP, DCK, ROM and BIN files can be mounted. DCK, ROM and BIN files are cartridges and
  ROM images; they're covered in Chapter 8. TZX files are listed with an index number, but the
  TS-Pico can't mount them: you'll get **Q Parameter error**.
- If the name isn't found, you'll get **F Invalid file name**. A file you've just copied onto
  the card from a computer is found without a restart.
- **Type a `?` where the listing shows one.** `LOAD "tpi:?game?.tap"` mounts `{game}.tap`. A
  `?` stands only for a character the 2068 can't show, so it won't pick `(game).tap` by
  mistake. A `*` stands for any run of characters: `LOAD "tpi:fro*"` mounts `frogger.tap` if
  it's the only match. When several files match, the TS-Pico says how many and asks you to use
  the file's number instead:

  ![LOAD "tpi:*.tap" with several matches: the count, and Report F](images/load-several-match.png)

**Picking a file from a list.** `CAT ""` shows the indexed files as a menu, using the same
keys as the folder menu, and mounts the one you pick. In both `CAT ""` and `MOVE TO ""`, the
empty name means "let me pick".

## 3.5 Looking inside a TAP

To see what's in the mounted TAP, use `>`, the mark the listing puts on the tape pointer
(SYMBOL SHIFT and T):

```basic
CAT ">"
```

![CAT ">": the file and tape pointer on a blue bar; headers in blue; the next block on a yellow row](images/tapdir.png)

*`CAT ">"` with `Manic.tap` mounted and the tape pointer at block 02.*

Each program on a tape is two blocks: a short **header** (`Y` in the Hdr? column) carrying its
name, and the data itself, described by its type. The `>` marks the **tape pointer**, the block
the next `LOAD` will start from. `CAT "other.tap"` shows the contents of any TAP, mounted or not.

> **What only the command does.** `CAT ">"` shows every block. For a long tape,
> `SAVE "tpi:tapdir" CODE 1,0` shows one line per program or file instead, and
> `SAVE "tpi:tapdir" CODE 0,3` just the three blocks either side of the pointer.

## 3.6 Winding the tape: FFW and REW

Like a cassette, the tape winds forward and back. There are no keywords for this; the
commands are:

| Type | What it does |
|---|---|
| `SAVE "tpi:ffw"` | Forward one block |
| `SAVE "tpi:rew" CODE 0,3` | Back three blocks |
| `SAVE "tpi:ffw" CODE 2,1` | Forward to the next program or file |
| `SAVE "tpi:rew" CODE 3,2` | Back two files, then show the tape |

You often don't need them: `LOAD "name"` finds a program by its name wherever it is on the
tape (4.1). The tape stops at either end rather than wrapping round. With verbose on you'll see
`Moved ahead to block # 4`, `Can't FWD. Already at end.`, `Can't REW. Already at start.`, or
`Can't FWD. No later file.` when you skip by files from the last program. With verbose off
each of these is **0 OK**.

## 3.7 Ejecting the tape

```basic
SAVE "tpi:close"
```

This unmounts the file. It's always safe, even with nothing mounted. There's no keyword for
it: `CLOSE #` closes streams (Chapter 6), not the tape.

## 3.8 LOAD "" with nothing mounted

If nothing is mounted and you type `LOAD ""`, the TS-Pico loads a little menu program instead:

- **H** shows the TS-Pico's built-in help;
- **C** gives help on a single command;
- **P** lets you pick a file from any folder and load it;
- **F** starts the **TS-Pico Commander**, a full-screen file manager;
- **I** shows TS-Pico information, including your ROM version;
- **T** opens a one-line menu at the bottom of the screen for everyday `tpi:` commands such as
  `cd`, `dir`, `help` and `info`;
- **V** has settings for the Pico Video board, including ULA Plus;
- **Q** quits.

To get the menu back at any time: `SAVE "tpi:close"` then `LOAD ""`.

The Commander lets you browse with the cursor keys, press **ENTER** to go into a folder or
mount a file, and use single keys for most TS-Pico commands. Press **?** in the Commander to
see them all.

**Your own menu.** To have `LOAD ""` load a program of your own at switch-on instead, perhaps
a menu you've written, save it in a TAP on the card and make that TAP the *auto-mount* file:

```basic
SAVE "tpi:automount mymenu.tap"
```

From then on the TS-Pico mounts `mymenu.tap` each time it starts, so the first `LOAD ""` loads
your program. The name is looked for in the current folder, and the TS-Pico remembers where it
is, so it doesn't matter which folder you're in later. At switch-on you're still in the top
folder. If the file has gone from the card, you get the built-in menu. `SAVE "tpi:automount"`
shows the file, and `SAVE "tpi:automount off"` goes back to the built-in menu.

## 3.9 Try it: from the listing to a running program

You'll need a TAP file on the card. These steps use `frogger.tap`; use the name of one of yours.

1. Type `CAT` and press **ENTER**.

   You should see the current folder, with an index number beside each file you can mount.
2. Type `LOAD "tpi:frogger.tap"` and press **ENTER**.

   You should see **0 OK**, after the LED flickers while the TS-Pico copies the file.
3. Type `CAT ">"` and press **ENTER**.

   You should see the blocks inside `frogger.tap`, with the tape pointer `>` on the first one.
4. Type `LOAD ""` and press **ENTER**.

   You should see the first program load, as from a tape. A program saved with `LINE` starts by
   itself.
5. Type `SAVE "tpi:close"` and press **ENTER**.

   You should see **0 OK**. With nothing mounted, the next `LOAD ""` loads the menu (3.8).

## 3.10 Summary

1. `CAT` lists files; patterns such as `"*.tap"` narrow it down. `LIST "name"` shows a file.
2. `MOVE TO "folder"` changes folder; `..`, `/` and `-` help you move; `MOVE TO ""` is a menu.
3. `COPY`, `MOVE` and `ERASE` copy, rename and delete files; `FORMAT "dir/"` makes a folder.
4. `LOAD "tpi:name.tap"` mounts a file, by name or by index number. `CAT ""` is a menu to
   pick one from.
5. `CAT ">"` shows what's inside the mounted TAP.
6. `SAVE "tpi:ffw"` and `SAVE "tpi:rew"` move the tape pointer; `SAVE "tpi:close"` ejects.
7. `SAVE "tpi:automount name.tap"` makes `LOAD ""` load your own program at switch-on.

---

# Chapter 4: Loading and Saving

<!-- keywords: LOAD · SAVE · VERIFY · MERGE · APPEND -->

> **Chapter Preview.** Load from and save to the SD card with the 2068's own commands, and keep
> several programs in one TAP.

## 4.1 LOAD, VERIFY and MERGE

Once a TAP is mounted, all the loading commands work exactly as they would with tape:

| Type | What it does |
|---|---|
| `LOAD ""` | The next program on the tape |
| `LOAD "frogger"` | The program called frogger |
| `LOAD "" CODE` | The next block of code |
| `LOAD "" SCREEN$` | A picture |
| `LOAD "" DATA a$()` | An array |
| `VERIFY ""` | Check the program just saved against the next one on the tape |
| `MERGE ""` | Merge the next program into the one in memory |

The TS-Pico starts at the tape pointer and skips blocks that don't match what you asked for.
When it reaches the end, it goes back to the start, like rewinding. If it goes all the way
round without finding a match, you get **R Tape loading error**, instead of the endless wait
you'd get with a real tape. On the way, the 2068 shows the name of each block it passes, as it
does with a cassette.

## 4.2 SAVE

When the TS-Pico is your storage device (it is when you switch on), a plain SAVE writes a
**new TAP file** in the current folder, named after your program:

| Type | What it does |
|---|---|
| `SAVE "mygame"` | Makes `mygame.tap` |
| `SAVE "mygame" LINE 10` | The same, starting at line 10 when loaded |
| `SAVE "pic" SCREEN$` | Makes pic.tap, holding the screen |
| `SAVE "code" CODE 32768,1000` | Makes code.tap, holding 1000 bytes from 32768 |

As with tape, SAVE prints `Start tape, then press any key.` and waits: press **ENTER**, and the
program goes to the card. Don't use SPACE here. It's the tape routines' BREAK key, and the
TS-Pico starts at once, so a SPACE still held down stops the save with **D BREAK - CONT
repeats**.

**Remember:**

- A plain SAVE that creates a new file may only use **letters, digits, `-` and `_`** in its name.
  Spaces or other symbols give **F Invalid file name**. The F comes after the `Start tape` key,
  but nothing is written. A plain SAVE in append mode can use any characters in the name up to
  the usual 10 character limit with the exception of using "tpi:" or "f:" as a prefix.
- Saving over an existing name **replaces that file without asking**.
- If nothing was mounted, the new file becomes the mounted file.
- If you save over the mounted file (with append off), the new file is mounted in its place, so
  `CAT ">"` shows what is on the card now.
- An empty program gives **A Invalid argument**.

> **Note:** the TS-Pico answers once your data is on the card. If the card fails while it's
> writing (for example because it was pulled out), you get **J Invalid I/O device** instead of
> **0 OK**, and nothing is saved.

## 4.3 Adding to a TAP: APPEND and FORMAT

Sometimes you want several programs in one TAP, like a real cassette. That's what **append**
mode is for. The quickest way in is to start a fresh, empty TAP:

```basic
FORMAT "collection.tap"
SAVE "one"
SAVE "two"
SAVE "tpi:append off"
```

FORMAT makes a new, empty TAP, mounts it and turns append on.

With append on, every SAVE is added to the end of the mounted TAP; the name you give is kept
in the tape header but doesn't name a file. FORMAT never touches a file that's already there:
it answers **F**, and shows `Already exists:` when VERBOSE is on.

To add to a TAP you already have, mount it and turn append on yourself. There's no keyword
for append:

```basic
LOAD "tpi:collection.tap"
SAVE "tpi:append on"
SAVE "three"
SAVE "tpi:append off"
```

`SAVE "tpi:append" CODE 1,1` turns it on too, and `SAVE "tpi:append"` on its own tells you
whether it's on. Mounting any file turns it off.

## 4.4 Using a real cassette recorder

The TS-Pico can step aside and let the 2068 use its cassette port again:

| Type | What it does |
|---|---|
| `SAVE "tpi:tape"` | LOAD and SAVE use the cassette recorder |
| `SAVE "tpi:sdcard"` | Back to the TS-Pico (the setting at switch-on) |

There are no keywords for these. `tpi:` commands keep working in tape mode; only plain LOAD,
SAVE, VERIFY and MERGE go to tape. Printing stays where it was (Chapter 7). You can check the setting with `PRINT PEEK 24027`; see Appendix D.

## 4.5 A program that keeps its pictures on a tape

This program draws three pictures and saves each one into a new TAP, then loads them back by
name and shows them in turn:

```basic
10 FORMAT "pics.tap"
20 FOR i=1 TO 3
30 CLS: CIRCLE 128,88,20*i
40 SAVE "pic"+STR$ i SCREEN$
50 NEXT i
60 SAVE "tpi:append off"
70 FOR i=1 TO 3
80 LOAD "pic"+STR$ i SCREEN$
90 PAUSE 50
100 NEXT i
```

Line 10 makes `pics.tap`, mounts it and turns append on, so lines 30 to 50 add `pic1`, `pic2` and
`pic3` to it instead of making three files. Each SAVE in line 40 waits for you to press a key, as
any SAVE does. Line 80 finds each picture by its tape name. Run it once: on a second RUN, line 10 stops with **F**, because FORMAT never replaces a file.

## 4.6 Summary

1. LOAD, VERIFY and MERGE read the mounted TAP from the tape pointer, wrapping once.
2. SAVE writes `name.tap` in the current folder; names are letters, digits, `-` and `_`.
3. Append mode adds SAVEs to the mounted TAP; `FORMAT "x.tap"` starts a new one.
4. `SAVE "tpi:tape"` and `SAVE "tpi:sdcard"` switch between cassette and TS-Pico.

---

# Chapter 5: Native Files with `f:`

<!-- keywords: f: · LOAD · SAVE -->

> **Chapter Preview.** Save and load single files, such as a program, a picture or an array, that
> you can copy to and from a computer.

## 5.1 Why native files?

A TAP file is a whole cassette. Sometimes you want one file: `advent.bas`, `title.scr`,
`sprites.bin`. You can copy it to and from your computer, and it doesn't disturb the mounted
TAP or its tape pointer. That's what the `f:` prefix is for. Put it in front of a name, and
SAVE and LOAD talk straight to a file on the card:

```basic
SAVE "f:advent.bas" LINE 10
LOAD "f:advent.bas"
```

SAVE prints `Start tape, then press any key.` and waits for a key, as it does for tape. Press
**ENTER** (see 4.2).
Everything you can save to tape, you can save this way:

```basic
SAVE "f:title.scr" SCREEN$
SAVE "f:sprites.bin" CODE 50000,768
SAVE "f:scores.dat" DATA s()
LOAD "f:title.scr" SCREEN$
LOAD "f:sprites.bin" CODE
LOAD "f:scores.dat" DATA s()
VERIFY "f:advent.bas"
MERGE "f:subs.bas"
```

The name can include a folder: `SAVE "f:games/advent.bas"`. The extension is up to you;
the TS-Pico knows the file's type from the file itself. The name after `f:` can be up to 64
characters long, counting any folders, slashes and the extension. The 10-character limit
of a tape name doesn't apply here.

## 5.2 Replacing a file

If the file already exists, SAVE asks first, at the bottom of the screen so it doesn't spoil a
picture you're saving:

```
Replace advent.bas? (Y/N)
```

Press **Y** to replace it. Any other key cancels the SAVE with **D BREAK - CONT repeats**, and
the old file is left alone.

## 5.3 What's in the file

Programs, code and arrays are stored with a 128-byte **+3DOS header**, the same format the
Spectrum +3 and most modern Spectrum tools use, followed by the data. A SCREEN$ is stored as
the plain 6912 bytes of the screen, so you can open it in picture tools that understand
Spectrum screens.

A plain file of bytes with no header, such as something from your computer, can still be
loaded as CODE: `LOAD "f:font.bin" CODE 60000` puts the whole file at 60000.

## 5.4 If something goes wrong

| What you see | Why |
|---|---|
| **F Invalid file name** | The file or its folder isn't there (a folder's name, for a LOAD); the name isn't allowed, or is longer than 64 characters; or a file with no header, loaded without `CODE` |
| **Q Parameter error** | A SAVE to a folder's name, or over the mounted TAP; or you asked for the wrong type (for example, `LOAD "f:title.scr"` without `SCREEN$`) |
| **D BREAK - CONT repeats** | You answered anything but Y to "Replace?" |

With verbose on, the TS-Pico says which, for example `advent.bas holds a program`.

## 5.5 A high-score table in a file

```basic
10 DIM s(5)
20 FOR i=1 TO 5: LET s(i)=600-i*100: NEXT i
30 SAVE "f:scores.dat" DATA s()
40 DIM s(5)
50 LOAD "f:scores.dat" DATA s()
60 FOR i=1 TO 5: PRINT i;". ";s(i): NEXT i
```

Line 30 saves the array (press a key when it asks), line 40 empties it, and line 50 brings the
scores back. A game would
save at line 30 when it ends and load at line 50 when it starts. The second time you RUN this,
line 30 asks `Replace scores.dat? (Y/N)`: press **Y**.

## 5.6 Summary

1. `SAVE "f:name"` and `LOAD "f:name"` work with a single file, not a TAP.
2. Every kind of SAVE and LOAD works: programs, CODE, SCREEN$, DATA, VERIFY and MERGE.
3. The mounted TAP and its tape pointer are untouched.
4. Replacing a file asks first.

---

# Chapter 6: Streams and Channels: `OPEN #`

<!-- keywords: OPEN # · PRINT # · INPUT # · LIST # · RESTORE # · CLOSE # -->

> **Chapter Preview.** Write and read text files with the 2068's own `PRINT #` and `INPUT #`,
> keep records you can jump to by number, read a folder listing into a program, and ask the
> TS-Pico where you are.

## 6.1 Streams in a nutshell

You already use streams without knowing it. `PRINT` goes to stream 2, the screen, and `INPUT`
comes from the keyboard. The 2068 has sixteen streams, numbered 0 to 15, and **OPEN #** connects
one to a device. The TS-Pico adds new kinds of device:

- `"f:name"`, a file on the SD card;
- `"d:pattern"`, a list of file names;
- `"x:"`, questions for the TS-Pico: the folder you're in, what's mounted, and more.
<!-- v3 -->
- `"v:"`, the card's voice: what you `PRINT` to it is spoken (Appendix G).
<!-- /v3 -->

```basic
OPEN #4,"f:notes.txt","w"
```

This connects stream 4 to `notes.txt` for **writing**. Now everything you `PRINT #4` goes into
the file, and `CLOSE #4` finishes it off. Streams 4 to 15 are free for your use. Each open
file borrows 512 bytes of the 2068's memory until you close it.

**The modes:**

| Mode | Meaning |
|---|---|
| `"r"` | **Read** (the default if you leave the mode off). The file must exist. |
| `"w"` | **Write**. Creates the file, or empties it if it's already there. |
| `"a"` | **Append**. Adds to the end, creating the file if needed. |
| `"u"` | **Update**. Read and write. Creates the file if needed. |

Add `b` for **binary** (`"rb"`, `"wb"`, `"ab"`, `"ub"`). Without it, files are **text**: the
TS-Pico turns the 2068's line ends and keywords into ordinary text that you can read on any
computer. Reading a text file back turns its line ends back into the 2068's; a keyword spelled
out in the file comes back as its letters.

Add `z` to `"w"` or `"a"` (`"wz"`, `"az"`) for a text file in the form the `zmakebas` tool reads,
for program listings (6.5).

## 6.2 Writing a text file

Let's try it. Type this program and RUN it:

```basic
10 OPEN #4,"f:shopping.txt","w"
20 PRINT #4;"Eggs"
30 PRINT #4;"Milk"
40 PRINT #4;"Bread, 2 loaves"
50 CLOSE #4
60 PRINT "Saved."
```

Nothing appears on the screen until line 60, because lines 20 to 40 went to the file. Put the
card in your computer and open `shopping.txt`: three lines of plain text.

> **Remember:** always **CLOSE** a file you've written to. The 2068 collects what you print
> and sends it in batches; `CLOSE #4` sends the last batch.

## 6.3 Reading it back

```basic
10 OPEN #4,"f:shopping.txt"
20 FOR i=1 TO 3
30 INPUT #4;a$
40 PRINT i;". ";a$
50 NEXT i
60 CLOSE #4
```

```
1. Eggs
2. Milk
3. Bread, 2 loaves
```

Each `INPUT #4` reads one line. What if you don't know how many lines there are? Try changing
line 20 to `FOR i=1 TO 10`. After the third line, the program stops with
**8 End of file**: you've read past the end. The file is still open, so type `CLOSE #4` to
tidy up.

Reaching the end of a file isn't really a mistake, and it doesn't have to stop the program.
The 2068's **ON ERR GO TO** catches the report instead, and the program carries on at the line
you name. This version reads a file of any length:

```basic
10 ON ERR GO TO 100
20 LET n=0
30 OPEN #4,"f:shopping.txt"
40 INPUT #4;a$
50 LET n=n+1: PRINT n;". ";a$
60 GO TO 40
100 LET e=PEEK 23739
110 ON ERR RESET
120 CLOSE #4
130 IF e=8 THEN PRINT n;" lines"
140 IF e<>8 THEN PRINT "Can't read the file: report ";CHR$ (e+48+7*(e>9))
```

```
1. Eggs
2. Milk
3. Bread, 2 loaves
3 lines
```

Lines 40 to 60 loop until the `INPUT #4` after the last line gives **8 End of file**. Instead of
stopping, the program goes to line 100:

- **Line 100** finds out which report it was. `PEEK 23739` gives its number: 8 for End of file,
  and 10 to 27 for the letter reports A to R. Read it first, before anything else can change it.
- **Line 110** turns the trap off with `ON ERR RESET`, so a mistake later in the program stops it
  with a report as usual.
- **Line 120** closes the file. A `CLOSE #4` on a stream that didn't open does no harm.
- **Lines 130 and 140** tell the end of the file from a real problem. Delete `shopping.txt`
  from the card and run the program again: you get `Can't read the file: report F`, and the
  program still finishes cleanly. Line 140 turns the number back into the report's digit or
  letter.

Numbers work too: `INPUT #4;n` reads a line and turns it into a number, as if you'd typed it.

**Reading it again.** `RESTORE #4` goes back to the start of the file, so the next `INPUT #4`
reads the first line again. There's no need to CLOSE and OPEN it:

```basic
10 OPEN #4,"f:shopping.txt"
20 INPUT #4;a$
30 RESTORE #4
40 INPUT #4;b$
50 CLOSE #4
60 PRINT a$;"/";b$
```

This prints `Eggs/Eggs`. On a file you're writing, the next `PRINT #4` after `RESTORE #4` writes
from the start, over what's there. Anything you printed before it is sent first. `RESTORE #`
works on a stream opened with `"f:"`; any other stream gives **O Invalid stream**. `RESTORE` and
`RESTORE 100` still set the DATA pointer, as always.

## 6.4 One character at a time: INKEY$ #

`INKEY$ #4` reads a single character from the file:

```basic
10 OPEN #4,"f:shopping.txt"
20 LET a$=INKEY$ #4+INKEY$ #4+INKEY$ #4
30 CLOSE #4
40 PRINT a$
```

This prints `Egg`, the first three letters.

## 6.5 Saving a listing as text: LIST #

`LIST #` sends a program listing down a stream, with every keyword spelled out:

```basic
OPEN #4,"f:listing.txt","w": LIST #4: CLOSE #4
```

Now `listing.txt` holds your program as readable text, handy for sharing it or printing it on
a modern printer. Block graphics become the matching Unicode characters, `£` and `©` are
themselves, a user-defined graphic is a `?`, and color codes are left out.

To edit the program on a computer and turn it back into a tape file, use `"wz"`:

```basic
OPEN #4,"f:prog.bas","wz": LIST #4: CLOSE #4
```

This writes what the plain text leaves out as backslash codes: `\::` for a solid block, `\A` for
user-defined graphic A, `\{INK 2}` for a color code. The `zmakebas` tool on a computer compiles
the file to the same program. One thing can't be listed: a number whose hidden value differs from
its digits, an old trick for hiding a line's real number, comes back as its digits.

`"wz"` is for files on the card: an `r:` file gives **Q Parameter error**.

`CAT #` does the same for a folder listing. It takes anything `CAT` takes:

```basic
OPEN #4,"f:files.txt","w": CAT #4: CAT #4;"test/*.tap": CLOSE #4
```

The file gets the listing as plain text, one line a row, with no colors and no `Scroll?`.
`CAT #4;">"` lists the mounted TAP. `CAT #4;""` gives **Q Parameter error**, as a menu
can't go into a file. The stream must be a file open for writing: one open with
`"r"`, or a `d:` or `x:` stream, gives **Q Parameter error**.

## 6.6 Capturing the screen: OPEN #2

Stream 2 is the screen. Point it at a file, and everything your program PRINTs goes to the file
instead:

```basic
10 OPEN #2,"f:report.txt","w"
20 PRINT "Report for today"
30 FOR i=1 TO 5: PRINT i,i*i: NEXT i
40 CLOSE #2
50 PRINT "Back on the screen"
```

`CLOSE #2` gives the screen back. The comma in line 30 becomes spaces to the next column, as
on the screen.

## 6.7 Records: jumping straight to what you want

A text file is read from the beginning, line by line. For a list of people, scores or parts,
it's handier to jump straight to entry 7. That's what **record files** are for. Give OPEN #
a record length after the mode:

```basic
OPEN #4,"f:people.dat","u",20
```

Now the file is a row of 20-character **records**, numbered from 1, and **TAB** picks the
record: `PRINT #4;TAB 7;"Maria"` writes record 7, and `INPUT #4;TAB 7;a$` reads it back. (On
the screen, `TAB` moves to a column. On a record file, it moves to a record.)

Let's build a little address book:

```basic
10 OPEN #4,"f:people.dat","u",20
20 PRINT #4;TAB 3;"Carol"
30 PRINT #4;TAB 1;"Alice"
40 PRINT #4;TAB 2;"Bob"
50 INPUT #4;TAB 0;n
60 PRINT "Records: ";n
70 FOR i=n TO 1 STEP -1
80 INPUT #4;TAB i;a$
90 PRINT i;": ";a$
100 NEXT i
110 CLOSE #4
```

```
Records: 3
3: Carol
2: Bob
1: Alice
```

A few things to notice:

- Records can be written in any order. Record 3 came first here.
- `INPUT #4;TAB 0;n` asks for the **number of records** in the file.
- Each record is padded with spaces to its full length, so `a$` above is `"Carol"` followed by
  15 spaces. `LEN a$` is 20.
- Writing past the end makes the file longer. Any records you skip are filled with spaces.
- `PRINT` without `TAB` writes the *next* record, and `INPUT` without `TAB` reads the next one.

**To change a record**, write it again:

```basic
10 OPEN #4,"f:people.dat","u",20
20 PRINT #4;TAB 2;"Robert"
30 INPUT #4;TAB 2;a$
40 PRINT a$
50 CLOSE #4
```

**Two things to watch:**

- A record can't be longer than its length. `PRINT #4;TAB 1;"A name that is far too long"`
  stops with **Q Parameter error**, and nothing is written.
- Keep each record to one `TAB` in a PRINT. A second `TAB` doesn't skip to the next field; it
  jumps to another *record*. Put several fields side by side in one record instead, and slice
  them out when you read:

  ```basic
  PRINT #4;TAB 5;n$( TO 10);p$( TO 10)
  INPUT #4;TAB 5;r$: LET n$=r$( TO 10): LET p$=r$(11 TO 20)
  ```

A PRINT that ends in `;` leaves the record open, so the next `PRINT #4` adds to the same record.

Records can be from 1 to 254 characters long. Add `b` to the mode (`"ub"`) for binary records,
which are padded with `CHR$ 0` instead of spaces.

**Plain files can use TAB too.** Without a record length, `TAB n` means "byte n": `INPUT #4;TAB
101;a$` reads from the 101st character of a text file. In mode `"u"`, a `PRINT #4` straight
after an `INPUT #4` replaces the next line.

**How far TAB reaches.** TAB takes 0 to 65535, like any 2068 TAB; a bigger number stops with
**B Integer out of range**. In a record file that's record 65535. In a file with no record
length, TAB counts bytes, so it reaches the first 65,535. Beyond that, read or write in order:
a `PRINT #4` or `INPUT #4` without `TAB` carries on from where the last one stopped.

## 6.8 Listing files into a program: `d:`

`OPEN #` with `"d:"` gives you a folder listing, one name at a time, for a menu of games for
example:

```basic
10 OPEN #4,"d:*.tap"
20 INPUT #4;TAB 0;n
30 PRINT n;" tapes:"
40 FOR i=1 TO n
50 INPUT #4;f$
60 PRINT i;" ";f$
70 NEXT i
80 CLOSE #4
90 INPUT "Which one? ";k
100 IF k<1 OR k>n THEN GO TO 90
110 OPEN #4,"d:*.tap"
120 FOR i=1 TO k: INPUT #4;f$: NEXT i
130 CLOSE #4
140 LOAD "tpi:"+f$
150 LOAD ""
```

Line 140 builds the command from the name you picked, mounts it, and line 150 loads it.

- `"d:"` on its own lists everything in the current folder; `"d:games/*.bas"` looks in another.
- Folders come first, each ending in `/`, then files, in the same order as `CAT`.
- After the last name, another `INPUT #` gives **8 End of file**.
- A pattern that matches nothing still opens. The first `INPUT #` gives 8 End of file, and
  `TAB 0` gives 0.
- A `d:` stream is read-only.

## 6.9 Asking the TS-Pico: `x:`

A program sometimes needs to know what the TS-Pico knows: which folder it's in, what's
mounted, what's in the folder. `OPEN #` with `"x:"` gives you a stream you can ask. `PRINT #` a
question to it, and `INPUT #` reads the answer:

```basic
10 OPEN #4,"x:"
20 PRINT #4;"path"
30 INPUT #4;p$
40 PRINT "You are in ";p$
50 CLOSE #4
```

```
You are in /TAP/games
```

There are four questions:

| Question | The answer, one line each |
|---|---|
| `"path"` | The folder you're in |
| `"mount"` | The file that's mounted, or an empty line if none is |
| `"dir"` | The number of folders, the number of files, then a line for each folder and each file |
| `"info"` | The card's name, its free space and its total size in bytes, the firmware's version, the ROM's |

`"dir"` gives the same rows as `dirinfo.tap` (see 10.2), each one 32 characters. A folder's row is its name. A file's row has its number in columns 1 to 3, its name
in 5 to 22 and its size in 23 to 32, so `TO` picks out each part:

```basic
10 OPEN #4,"x:"
20 PRINT #4;"dir"
30 INPUT #4;d: INPUT #4;f
40 FOR i=1 TO d: INPUT #4;a$: PRINT "Folder ";a$( TO 20): NEXT i
50 FOR i=1 TO f: INPUT #4;a$: PRINT a$( TO 3);" ";a$(5 TO 22): NEXT i
60 CLOSE #4
```

The number in a file's row is the one `LOAD "tpi:nnn"` mounts it by.

- Each question replaces the last answer, whether you read all of it or not.
- Reading past the end of an answer gives **8 End of file**. That's why `"dir"` starts with its
  counts.
- Questions can be in capitals or lowercase. A question the TS-Pico doesn't know gives
  **Q Parameter error**.
- `"dir"` needs the SD card: without it you'll get **J Invalid I/O device**. The others work
  without one. `"info"` then gives no name and no space.
- Don't put a prompt in an `INPUT #` from an `x:` stream: the prompt goes to the stream, and
  the TS-Pico would take it for the start of a question.

## 6.10 Good to know

- `CLOSE #` on a stream that isn't open does nothing, as on a standard 2068.
- After `NEW` or a reset, open streams are forgotten; OPEN them again. `CLEAR` and `RUN`
  keep them open.
- An `INPUT #4;"prompt";a$` on a file stream doesn't show its prompt on the screen. On a
  `"u"` file the prompt text is written into the file, so leave prompts out when reading files.
- You can't OPEN a stream that's already open to a file. CLOSE it first, or you'll get
  **O Invalid stream**.
- `RESTORE #4` on a record file finishes the open record first, then goes back to the start.
- A file can be read and written by different streams, but they don't know about each other.
  CLOSE one before relying on what the other sees.
- One character can't be written into a file with `PRINT #`: `CHR$ 23`, because the 2068 uses
  it for `TAB`.

**If something goes wrong:**

| What you see | Why |
|---|---|
| **F Invalid file name** | Reading a file that isn't there, or a folder that isn't there |
| **Q Parameter error** | A bad mode; a record too long; reading a file opened for writing; `PRINT #4;TAB 0` |
| **8 End of file** | You read past the end |
| **O Invalid stream** | The stream is already open to a file; `RESTORE #` of a stream that isn't open to a file |
| **4 Out of memory** | No room for another open file (each takes 512 bytes) |

## 6.11 More ways to use files

These patterns come up in most programs that keep data. Each one was run on a 2068 with the
TS-Pico firmware.

**Several fields to an entry.** Write each field on its own line, with `'` between them, and
read them back with one `INPUT #`:

```basic
10 OPEN #4,"f:scores.txt","w"
20 FOR i=1 TO 3: READ n$,s
30 PRINT #4;n$'s
40 NEXT i
50 CLOSE #4
60 DATA "Alice",120,"Bob",95,"Carol",150
70 OPEN #4,"f:scores.txt"
80 FOR i=1 TO 3
90 INPUT #4;n$,s
100 PRINT n$,s
110 NEXT i
120 CLOSE #4
```

`INPUT #4;n$,s` reads two lines: a name into `n$` and a score into `s`.

**Numbers.** A number you `PRINT #` comes back as a number with `INPUT #`:

```basic
10 OPEN #4,"f:numbers.txt","w"
20 FOR i=1 TO 5: PRINT #4;i*1.5: NEXT i
30 CLOSE #4
40 LET t=0
50 OPEN #4,"f:numbers.txt"
60 FOR i=1 TO 5: INPUT #4;x: LET t=t+x: NEXT i
70 CLOSE #4
80 PRINT "Total: ";t
```

This prints `Total: 22.5`.

**Copying a file.** Two streams can be open at once, one reading and one writing:

```basic
10 ON ERR GO TO 60
20 OPEN #4,"f:shopping.txt": OPEN #5,"f:copy.txt","w"
30 INPUT #4;a$: PRINT #5;a$
40 GO TO 30
60 LET e=PEEK 23739: ON ERR RESET
70 CLOSE #4: CLOSE #5
80 IF e=8 THEN PRINT "Copied."
90 IF e<>8 THEN PRINT "Copy failed: report ";CHR$ (e+48+7*(e>9))
```

The loop ends the way the one in 6.3 does: **8 End of file** after the last line means the copy
is complete, and any other report means it isn't.

**A file for a spreadsheet.** A text file with commas between the values (a CSV file) opens in
any spreadsheet on your computer:

```basic
10 OPEN #4,"f:squares.csv","w"
20 PRINT #4;"n,square,cube"
30 FOR i=1 TO 5
40 PRINT #4;i;",";i*i;",";i*i*i
50 NEXT i
60 CLOSE #4
```

`squares.csv` holds `n,square,cube`, then `1,1,1`, `2,4,8` and so on. Put the commas in quotes,
as in line 40: a comma on its own between PRINT items moves to the next column, and goes into
the file as spaces.

## 6.12 Summary

1. `OPEN #n,"f:name","mode"` connects a stream to a file: r, w, a or u, plus b for binary.
2. `PRINT #`, `INPUT #`, `INKEY$ #` and `LIST #` work as they do with any stream.
3. Always CLOSE a file you've written to.
4. A record length (`OPEN #4,"f:x","u",20`) makes TAB jump to a record; `TAB 0` counts them.
5. `OPEN #n,"d:pattern"` reads a folder listing, one name per INPUT. `OPEN #n,"x:"` answers
   questions: `PRINT #n;"path"`, then `INPUT #n;p$`.
<!-- v3 -->
   `OPEN #n,"v:"` speaks what you print to it (Appendix G).
<!-- /v3 -->
6. `LIST #n` and `CAT #n` write a program listing or a folder listing into a file.
7. `RESTORE #n` goes back to the start of the file, to read it again or write over it.
8. `ON ERR GO TO` turns the **8 End of file** at the end of a file into the end of a loop;
   `PEEK 23739` says which report it caught.

---

# Chapter 7: The Virtual Printer

<!-- keywords: LPRINT · LLIST · COPY -->

> **Chapter Preview.** Send `LPRINT`, `LLIST` and `COPY` to text and picture files on the card.

## 7.1 Switching the printer

When you switch on, printing goes to a real TS 2040 printer, if you have one. To send it to
the TS-Pico instead (there's no keyword for this switch):

```basic
SAVE "tpi:picopt"
```

Now:

- **LPRINT** and **LLIST** go into a text file, `/VLPRINT/PRN0001.TXT` on the card. The number
  goes up by one for each new file.
- **COPY** saves a picture of the screen as `/VSCREEN/SCR0001.BMP`, a Windows bitmap you can
  open on any computer.

`SAVE "tpi:ts2040"` switches back to the real printer.

> **Note:** the `VLPRINT` and `VSCREEN` folders are at the top of the card, next to `TAP`, not
> inside it. You'll see them when you put the card in your computer, but not in `CAT`.

## 7.2 Printouts and files

Everything you print goes into the same text file, printout after printout, until you close
it:

| Type | What it does |
|---|---|
| `SAVE "tpi:clprint"` | Finish this file |
| `SAVE "tpi:opprint"` | Finish this file and start the next one now |

The next LPRINT after a `tpi:clprint` starts a new file automatically.

The text file is plain text, with a few conventions for things plain text can't show (or
without them: `tpi:prnstyle`, 7.3). The 2068's block graphics, user-defined graphics and color codes are written with backslashes, the
same way the popular `zmakebas` tool writes them: for example `\::` for a solid block, `\A`
for user-defined graphic A, and `\{INK 2}` for a color change. Print positions are written the
same way: `\{COMMA}` for a comma between items, `\{AT 5,10}` and `\{TAB 8}\{0x00}`. `©` is written
`\*`, and a backslash itself as `\\`.

## 7.3 Shaping the output

| Command | What it does |
|---|---|
| `SAVE "tpi:prnsz" CODE 80,72` | Wrap lines at 80 columns (0 = never) and set pages to 72 lines (0 to 255 each). `SAVE "tpi:prnsz"` alone shows the current size and whether `autolf` and `autopg` are on. |
| `SAVE "tpi:prnstyle plain"` / `"tpi:prnstyle zmakebas"` | Write text for people to read / in the form the `zmakebas` tool reads (the default). `SAVE "tpi:prnstyle"` alone shows which. |
| `SAVE "tpi:autolf"` / `"tpi:noautolf"` | End lines with CR+LF (for Windows) / with LF (the default) |
| `SAVE "tpi:autopg"` / `"tpi:noautopg"` | Start a new page (a form feed) every page length / don't (the default). A page length of 0 never starts one. |
| `SAVE "tpi:bmp" CODE 512,384` | The size of COPY pictures: widths 256, 512, 1024, 2048 or 4096 by heights 192, 384, 768 or 1536. The default is 512×384. `SAVE "tpi:bmp"` alone shows the current size. |

**Plain or zmakebas.** In the plain style, block graphics are the matching Unicode characters,
`£` and `©` are themselves, a user-defined graphic is a `?`, colors are left out, and AT and TAB
move to their column with spaces. In the zmakebas style, program lines aren't wrapped, so a
listing can be compiled on a computer; leave `autopg` off for that. A keyword entered as one
inside quotes or a REM reaches the printer as letters, so for a listing you want to compile,
`LIST #` to a `"wz"` file (6.5) is the better way.

The style is kept when you switch off. The other settings last until the TS-Pico is switched
off. To start with your own, set them in
`config.ini` (Appendix D.1): `PRINTER_AUTOLF` or `PRINTER_AUTOPG` to `true`, `PRINTER_SIZE` to
the columns and lines, for example `[80, 66]`, and `PRINTER_BMP` to the picture size, for
example `[1024, 768]`. Of these commands, only `tpi:prnstyle` changes `config.ini`.

COPY understands the 2068's other screen modes too: the second screen, hi-color, and the
512-column hi-res mode.

## 7.4 A printout and a picture from a program

```basic
10 SAVE "tpi:picopt"
20 LPRINT "Squares"
30 FOR i=1 TO 10: LPRINT i;" squared is ";i*i: NEXT i
40 SAVE "tpi:clprint"
50 CLS: CIRCLE 128,88,60
60 COPY
70 SAVE "tpi:ts2040"
```

Lines 20 and 30 go into a new text file in `/VLPRINT`, and line 40 finishes it. Line 60 saves
the circle as a picture in `/VSCREEN`. Line 70 sends printing back to the real printer. Put the
card in your computer to see both files.

## 7.5 Summary

1. `SAVE "tpi:picopt"` sends printing to the card; `SAVE "tpi:ts2040"` sends it back to the printer.
2. LPRINT and LLIST go to numbered `.TXT` files in `/VLPRINT`; COPY goes to `.BMP` files in `/VSCREEN`.
3. `tpi:clprint` finishes a file; `tpi:prnstyle`, `tpi:prnsz`, `tpi:autolf`, `tpi:autopg` and `tpi:bmp` shape the output.

---

<!-- v2 -->
# Chapter 8: ROM Slots, Cartridges and the Flash Chip

<!-- keywords: tpi:boot · tpi:dock · slots -->

> **Chapter Preview.** Choose the ROM the 2068 starts from and the cartridge in its dock, and put
> your own ROMs and cartridges into slots.

## 8.1 The slots

The TS-Pico's 512K Flash chip is divided into sixteen 32K **slots**, numbered 0 to 15. Its
512K of RAM has sixteen more. Flash keeps its contents when the power is off; RAM doesn't.

| Flash slot | What's there |
|---|---|
| 0 | The TS-Pico ZX Spectrum ROM (used by ZX Spectrum mode) |
| 1 | The TS-Pico TS 2068 ROM, the one your 2068 normally starts with |
| 2 | ZX Diagnostics |
| 3 | The TK90/95 ROM (Rodolfo Guerra) |
| 4 to 9 | Free for your own ROMs and cartridges |
| 10 and 11 | Flight Simulator |
| 12 and 13 | Crazy Bugs |
| 14 and 15 | Casino |

A cartridge (a DCK file) takes two slots side by side, starting at an even number.

The TS-Pico uses slots in two ways:

- the **BOOT** slot is the ROM the 2068 starts from;
- the **DOCK** slot is what appears when a program switches to the 2068's cartridge bank,
  which is how cartridges run.

## 8.2 BOOT and DOCK

| Type | What it does |
|---|---|
| `SAVE "tpi:boot"` | Show the boot setting, for example `BOOT is MEM=2, PAGE=1` |
| `SAVE "tpi:dock"` | Show the dock setting, for example `DOCK is MEM=2, PAGE=0` |

`MEM` is **1** for RAM and **2** for Flash; `PAGE` is the slot. To change them:

| Type | What it does |
|---|---|
| `SAVE "tpi:boot" CODE 2,4: NEW` | Start the 2068 from Flash slot 4 |
| `SAVE "tpi:dock" CODE 2,12` | Put Flash slot 12 (Crazy Bugs) in the dock |
| `SAVE "tpi:dock" CODE 0,1` | Show the previous dock setting |
| `SAVE "tpi:dock" CODE 0,2` | Swap back to it |

The change happens straight away. The `: NEW` (or pressing TS Reset) restarts the 2068 so it
boots the new ROM.

**BOOT lasts for one start.** Your choice sticks while the TS-Pico stays powered, and it's used
once more the next time you switch on. After that, the TS-Pico goes back to the standard ROM
in Flash slot 1. So a ROM you're trying out can never lock you out: switch off and on twice,
and you're back to normal.

**DOCK resets at switch-on** to its setting in `config.ini`, normally Flash slot 0, unless you've
given the dock to a cartridge in the 2068's own dock slot (8.3).

> **With the USB cable plugged in**, the TS-Pico stays powered when you switch the 2068 off, so
> switching off and on isn't a new start for it: the 2068 comes back with the same BOOT and DOCK.
> To give the TS-Pico a real start, switch the 2068 off, unplug the USB cable, then switch on.

## 8.3 Running a cartridge

Cartridges live in the dock. With a cartridge's slot in the dock, type `NEW` to start it, or press
**TS Reset**: the 2068 restarts, finds the cartridge and runs it.

Don't use `OUT 244,3` for a cartridge. It maps only the first 16K of the dock over the ROM, which is
how ZX Spectrum mode starts, and a cartridge started that way crashes.

**To start in BASIC instead**, hold down **D** while you switch on or press **TS Reset**, and keep
it down until the copyright message appears. The 2068 skips the cartridge. The cartridge stays in
the dock, so the next restart runs it unless you change the dock.

**The dock holds one cartridge at a time.** The Spectrum ROM in Flash slot 0 is what's in
the dock at switch-on, which is what ZX Spectrum mode uses. Put a cartridge in the dock, Pro/File
for example, and it takes the Spectrum ROM's place until you change the dock back
(`SAVE "tpi:dock" CODE 2,0`) or switch off and on. Nothing is erased: the Spectrum ROM is still in
slot 0.

### Leap

Charlie Day's Leap languages run from the dock: Leap-Forth as a full Forth system, Leap V2 and
Leap-C as a cartridge that runs one program. Their 32K ROM images don't work as a BOOT slot on
this board, because they use parts of the extension ROM that the TS-Pico can't supply. Use the
cartridges instead:

- **Leap-Forth:** `forth_cart.dck`, in the `roms` folder of the 2068-Forth release zip
  (github.com/nchiker/2068-Leap-Forth).
- **Leap V2 and Leap-C:** the Leap IDE's **DCK** export builds a cartridge with your program in it.

Put the cartridge in a slot (8.4), and when the loader offers to dock it and restart, answer **Y**.
To start Leap every time you switch on, put it in a Flash slot and set `DCK_SLOT` in `config.ini`
to that slot (Appendix D).

Leap saves and loads on cassette, not on the SD card.

### A cartridge in the 2068's own dock

The TS-Pico supplies the dock, so a cartridge plugged into the 2068's own dock slot would answer
the same memory reads as the TS-Pico. Before you plug one in, give the dock to it:

| Type | What it does |
|---|---|
| `SAVE "tpi:dock" CODE 0,3` | Leave the dock to the cartridge in the 2068's dock slot |
| `SAVE "tpi:dock" CODE 2,0` | Take the dock back, with the Spectrum ROM in it |

1. Type `SAVE "tpi:dock" CODE 0,3`. The TS-Pico answers `DOCK is the cartridge slot`.
2. Switch the 2068 off, plug the cartridge into its dock slot, and switch on. The 2068 runs the
   cartridge as it would without the TS-Pico. Hold **D** to skip it, as above. You may see
   black and white bars for a moment before the copyright message while the TS-Pico holds the
   2068 in reset. That's normal.
3. When you're finished, switch off, take the cartridge out, switch on and type
   `SAVE "tpi:dock" CODE 2,0`. The TS-Pico answers `Take the cartridge out first` as a reminder.

The setting stays when you switch off and on, until you change the dock. `SAVE "tpi:dock"` shows
`DOCK is the cartridge slot`, and `tpi:info` shows the dock as `cart`. Everything that doesn't use
the dock works as usual: the boot ROM, LOAD and SAVE with the SD card, and the disk commands.

While the cartridge has the dock:

- **ZX Spectrum mode isn't available.** The Spectrum ROM comes from the TS-Pico's dock, so
  `SAVE "tpi:zx48"` answers **Q**.
- **The loader in 8.4 can't write a slot.** It writes through the TS-Pico's dock, so it stops with
  **Q**. Switch off, take the cartridge out, switch on, and take the dock back first.

## 8.4 Putting a ROM or cartridge into a slot

You'll need the ROM image (`.rom` or `.bin`) or cartridge (`.dck`) in the current folder on the
SD card, and the P10 jumper fitted (2.3).

> **Warning.** The slot you choose is erased before it's written. You can't write the slot the
> 2068 is running from: erasing it would pull the ROM out from under the running 2068 and hang
> both machines. The loader warns you first (`Currently booted to that slot.`), and if you go on,
> the TS-Pico refuses with **Q Parameter error**:
>
> ```
> Can't write Flash slot 4:
> the 2068 is running from it.
> Boot another slot first.
> ```
>
> Start the 2068 from its normal ROM first (switch off and on, or
> `SAVE "tpi:boot" CODE 2,1: NEW`), then load the new image.

1. Type `LOAD "tpi:myrom.rom"` and press **ENTER**.

   You should see **0 OK**.
2. Type `LOAD ""` and press **ENTER**.

   You should see the ROM Loader, its warning that the slot will be erased, and
   `Press any key ...`.
3. Press any key.

   You should see `Use SRAM(1) or Flash(2)?`.
4. Type **2** for Flash, or **1** for RAM, and press **ENTER**.

   You should see `Select slot (4..14)?` for Flash, or `Select slot (0..14)?` for RAM.
5. Type the slot number, **4** for example, and press **ENTER**.

   You should see `Any changes (y/N)?`.
6. Press **ENTER**.

   You should see `>Erasing slot 4 of Flash` and `>Writing slot 4 of Flash`, each followed by
   `OK`, the commands that use the slot, `SAVE "tpi:boot"CODE 2,4:NEW` and
   `SAVE "tpi:dock"CODE 2,4`, and `Boot to ROM 2,4 NOW (y/N)?`.
7. Type **Y** and press **ENTER** to start the 2068 from the new ROM now, or press **ENTER** to
   stay in the ROM you're using.

RAM is quick and safe to experiment with, but forgets at switch-off; Flash keeps it. Slots 0 to
3 hold the system ROMs. Flash slot 0, the Spectrum ROM, is locked: the loader says so and asks for
another slot. For slots 1 to 3 it makes you confirm that you're ABSOLUTELY SURE before writing
them.

A cartridge loads the same way, into an even slot; the loader then offers to put it in the dock
and restart.

If the image isn't mounted any more when the loader asks for it (after `tpi:close`, say), the
loader stops with `No ROM image mounted` and **F** before it erases anything. Mount the file
and run `LOAD ""` again. Without the P10 jumper the Flash can't be written.

## 8.5 Summary

1. Flash has 16 slots of 32K that survive power-off; RAM has 16 that don't.
2. BOOT is the ROM the 2068 starts from; DOCK is the cartridge bank.
3. `SAVE "tpi:boot" CODE mem,slot` and `SAVE "tpi:dock" CODE mem,slot` choose them (mem 1 = RAM, 2 = Flash).
4. BOOT choices last one power cycle; DOCK resets at switch-on.
5. Mount a `.rom`, `.bin` or `.dck` and `LOAD ""` to put it in a slot, with P10 fitted and never over
   the running ROM.
6. Hold **D** while the 2068 starts to skip the cartridge in the dock.
7. `SAVE "tpi:dock" CODE 0,3` gives the dock to a cartridge in the 2068's own dock slot; plug it
   in only after that.
<!-- /v2 -->
<!-- v3 -->
# Chapter 8: ROM Slots and Cartridges

<!-- keywords: tpi:boot · tpi:dock · slots -->

> **Chapter Preview.** Choose the ROM the 2068 starts from and the cartridge in its dock, and put
> your own ROMs and cartridges into slots.

## 8.1 The slots

The card keeps sixteen 32K **Flash slots**, numbered 0 to 15, in its own memory, and sixteen
**RAM slots** more. Flash slots keep their contents when the power is off; RAM slots don't.

| Flash slot | What's there |
|---|---|
| 0 | The TS-Pico ZX Spectrum ROM (used by ZX Spectrum mode) |
| 1 | The TS-Pico TS 2068 ROM, the one your 2068 normally starts with |
| 2 | ZX Diagnostics |
| 3 | The TK90/95 ROM (Rodolfo Guerra) |
| 4 to 9 | Free for your own ROMs and cartridges |
| 10 and 11 | Flight Simulator |
| 12 and 13 | Crazy Bugs |
| 14 and 15 | Casino |

A cartridge (a DCK file) takes two slots side by side, starting at an even number.

The TS-Pico uses slots in two ways:

- the **BOOT** slot is the ROM the 2068 starts from;
- the **DOCK** slot is what appears when a program switches to the 2068's cartridge bank,
  which is how cartridges run.

## 8.2 BOOT and DOCK

| Type | What it does |
|---|---|
| `SAVE "tpi:boot"` | Show the boot setting, for example `BOOT is MEM=2, PAGE=1` |
| `SAVE "tpi:dock"` | Show the dock setting, for example `DOCK is MEM=2, PAGE=0` |

`MEM` is **1** for RAM, **2** for Flash and **3** for the SD card (8.5); `PAGE` is the slot.
To change them:

| Type | What it does |
|---|---|
| `SAVE "tpi:boot" CODE 2,4` | Start the 2068 from Flash slot 4 |
| `SAVE "tpi:dock" CODE 2,12` | Put Flash slot 12 (Crazy Bugs) in the dock |
| `SAVE "tpi:dock" CODE 0,1` | Show the previous dock setting |
| `SAVE "tpi:dock" CODE 0,2` | Swap back to it |

- **`tpi:boot` restarts the 2068** in the new ROM a moment after the message, when the setting
  changes or the loader has rewritten the slot (8.4). There's no need for `: NEW`.
- **A slot with no ROM in it is refused** (**F**, `No ROM in Flash slot 7`), so you can't start
  the 2068 from an empty slot by mistake. If the boot slot is somehow empty at switch-on, the
  card starts the standard ROM from Flash slot 1 instead and notes it in the log.
- **`tpi:dock` changes the dock straight away**, without restarting the 2068.

**BOOT lasts for one start.** Your choice sticks while the card stays powered, and it's used
once more the next time you switch on. After that, the card goes back to the standard ROM in
Flash slot 1. So a ROM you're trying out can never lock you out: switch off and on twice, and
you're back to normal.

**DOCK resets at switch-on** to its setting in `config.ini`, normally Flash slot 0, unless you've
given the dock to a cartridge in the 2068's own dock slot (8.3).

> **With the USB cable plugged in**, the card stays powered when you switch the 2068 off, so
> switching off and on isn't a new start for it: the 2068 comes back with the same BOOT and DOCK.
> To give the card a real start, switch the 2068 off, unplug the USB cable, then switch on.

**64K of RAM in the dock.** A pair of RAM slots in the dock gives a program 64K of extra RAM in
the cartridge bank:

| Type | What it does |
|---|---|
| `SAVE "tpi:dock" CODE 1,4` | RAM slots 4 and 5 in the dock: 64K of RAM |

What a program writes there stays put until you switch off, even if you change the dock and come
back later. Changing the dock away from a RAM slot takes about a second while the card saves it.
A **Flash** slot in the dock can't be written, so a program can't alter a cartridge by writing to
it.

## 8.3 Running a cartridge

Cartridges live in the dock. With a cartridge's slot in the dock, type `NEW` to start it, or press
**TS Reset**: the 2068 restarts, finds the cartridge and runs it.

Don't use `OUT 244,3` for a cartridge. It maps only the first 16K of the dock over the ROM, which is
how ZX Spectrum mode starts, and a cartridge started that way crashes.

**To start in BASIC instead**, hold down **D** while you switch on or press **TS Reset**, and keep
it down until the copyright message appears. The 2068 skips the cartridge. The cartridge stays in
the dock, so the next restart runs it unless you change the dock.

**The dock holds one cartridge at a time.** The Spectrum ROM in Flash slot 0 is what's in
the dock at switch-on, which is what ZX Spectrum mode uses. Put a cartridge in the dock, Pro/File
for example, and it takes the Spectrum ROM's place until you change the dock back
(`SAVE "tpi:dock" CODE 2,0`) or switch off and on. Nothing is erased: the Spectrum ROM is still in
slot 0.

### A cartridge in the 2068's own dock

The TS-Pico supplies the dock, so a cartridge plugged into the 2068's own dock slot would answer
the same memory reads as the TS-Pico. Before you plug one in, give the dock to it:

| Type | What it does |
|---|---|
| `SAVE "tpi:dock" CODE 0,3` | Leave the dock to the cartridge in the 2068's dock slot |
| `SAVE "tpi:dock" CODE 2,0` | Take the dock back, with the Spectrum ROM in it |

1. Type `SAVE "tpi:dock" CODE 0,3`. The TS-Pico answers `DOCK is the cartridge slot`.
2. Switch the 2068 off, plug the cartridge into its dock slot, and switch on. The 2068 runs the
   cartridge as it would without the TS-Pico. Hold **D** to skip it, as above.
3. When you're finished, switch off, take the cartridge out, switch on and type
   `SAVE "tpi:dock" CODE 2,0`. The TS-Pico answers `Take the cartridge out first` as a reminder.

The setting stays when you switch off and on, until you change the dock. `SAVE "tpi:dock"` shows
`DOCK is the cartridge slot`, and `tpi:info` shows the dock as `cart`. Everything that doesn't use
the dock works as usual: the boot ROM, LOAD and SAVE with the SD card, and the disk commands.

While the cartridge has the dock:

- **ZX Spectrum mode isn't available.** The Spectrum ROM comes from the TS-Pico's dock, so
  `SAVE "tpi:zx48"` answers **Q**.
- **The loader in 8.4 still writes slots,** but answer **N** when it offers to put the new
  cartridge in the dock: that would take the dock back with the cartridge still plugged in.

## 8.4 Putting a ROM or cartridge into a slot

You'll need the ROM image (`.rom` or `.bin`) or cartridge (`.dck`) in the current folder on the
SD card.

1. Type `LOAD "tpi:myrom.rom"` and press **ENTER**.

   You should see **0 OK**.
2. Type `LOAD ""` and press **ENTER**.

   You should see the ROM Loader, its warning that the slot you choose is replaced, and
   `Press any key ...`.
3. Press any key.

   You should see `Use SRAM(1) or Flash(2)?`.
4. Type **2** for Flash, or **1** for RAM, and press **ENTER**.

   You should see `Select slot (4..15)?` for Flash, or `Select slot (0..15)?` for RAM.
5. Type the slot number, **4** for example, and press **ENTER**.

   You should see `Any changes (y/N)?`.
6. Press **ENTER**.

   You should see `>Writing slot 4 of Flash`, then `OK` a fraction of a second later, the command
   that uses it, `SAVE "tpi:boot"CODE 2,4`, and `Boot to ROM 2,4 NOW (y/N)?`.
7. Type **Y** and press **ENTER** to start the 2068 from the new ROM now, or press **ENTER** to
   stay in the ROM you're using.

RAM is quick and safe to experiment with, but forgets at switch-off; Flash keeps it. Flash slots
4 to 9 are free for you. A cartridge loads the same way, into an even slot (the DCK Loader asks
`Select slot (even 4..14)?`), and offers to put it in the dock.

- **You can write the slot the 2068 is running from.** The 2068 carries on with the ROM it
  started with, and the new one runs from the next switch-on, or straight away after
  `SAVE "tpi:boot"`, even a `tpi:boot` to the slot it's running from. Typing **Y** in step 7
  does that. The loader asks you to confirm before it writes.
- **Flash slot 0 is locked.** It holds the Spectrum ROM that ZX Spectrum mode needs. The loader
  says `Flash slot 0 is locked` and asks for another slot, and the card refuses it anyway (**Q**).
  The web updater puts a fresh copy there. Slots 1 to 3 hold the other system ROMs, and the
  loader makes you confirm that you're ABSOLUTELY SURE before writing them.

If the image isn't mounted any more when the loader asks for it (after `tpi:close`, say), the
loader stops with `No ROM image mounted` and **F**. Mount the file and run `LOAD ""` again.

## 8.5 Slots on the SD card

The card can also boot or dock a ROM or cartridge straight from the SD card, without loading it
into a slot first, so a collection can live on the card. Put the slot files in a folder called
`slots` at the top of the SD card, named as in the card's own memory: `F04.bin` for slot 4, and
for a cartridge two files, `F08.bin` and `F09.bin` for slots 8 and 9. The release's
`v3-slots.zip` holds files in that form. Then use memory **3**:

| Type | What it does |
|---|---|
| `SAVE "tpi:dock" CODE 3,8` | The cartridge in F08.bin and F09.bin on the SD card |
| `SAVE "tpi:boot" CODE 3,4` | Start the 2068 from F04.bin on the SD card |

- **The SD card is read once,** when you give the command. The ROM or cartridge is then in the
  card's memory, so you can take the SD card out afterwards.
- **If the file or the SD card isn't there,** the card uses the Flash slot of the same number
  instead, and `tpi:dock` says `No SD slot: used flash`. A slot that is empty on both refuses to
  boot (**F**).
- **A cartridge from the SD card can't be written by the 2068,** as with a Flash slot.
- **BOOT from the SD card lasts for one start,** as any BOOT does.
- To put a ROM onto the SD card, copy its file there on a computer. The loader in 8.4 writes only
  RAM and Flash slots.

## 8.6 Summary

1. The card has 16 Flash slots of 32K that survive power-off, and 16 RAM slots that don't.
2. BOOT is the ROM the 2068 starts from; DOCK is the cartridge bank.
3. `SAVE "tpi:boot" CODE mem,slot` and `SAVE "tpi:dock" CODE mem,slot` choose them (mem 1 = RAM,
   2 = Flash, 3 = SD card). `tpi:boot` restarts the 2068 by itself and won't boot an empty slot.
4. BOOT choices last one start; DOCK resets at switch-on.
5. Mount a `.rom`, `.bin` or `.dck` and `LOAD ""` to put it in a slot.
6. A pair of RAM slots in the dock gives a program 64K of RAM.
7. Hold **D** while the 2068 starts to skip the cartridge in the dock.
8. `SAVE "tpi:dock" CODE 0,3` gives the dock to a cartridge in the 2068's own dock slot; plug it
   in only after that.
<!-- /v3 -->

---

# Chapter 9: ZX Spectrum Mode

<!-- keywords: tpi:zx48 -->

> **Chapter Preview.** Turn the 2068 into a ZX Spectrum, load Spectrum tapes from the SD card,
> and come back.

## 9.1 Entering Spectrum mode

The 2068 can run Spectrum software with a Spectrum ROM. The TS-Pico keeps one in Flash slot 0,
modified so that its LOAD and SAVE use the SD card.

You'll need a TAP of Spectrum programs on the card. These steps use `spectrum.tap`.

1. Type `LOAD "tpi:spectrum.tap"` and press **ENTER**.

   You should see **0 OK**.
2. Type `SAVE "tpi:zx48"` and press **ENTER**.

   You should see this message:

   ![The message SAVE "tpi:zx48" prints](images/zx48-switch.png)
3. Type `OUT 244,3` and press **ENTER**.

   You should see the Spectrum's © 1982 Sinclair Research screen. If it doesn't appear, press
   **TS Reset**.

## 9.2 What works in Spectrum mode

- `LOAD ""` and `LOAD "name"` load from the mounted TAP.
- `SAVE "name"` saves a new `name.tap` in the current folder, replacing any file of that name.
  If that's the mounted TAP, or no TAP is mounted, the new file is mounted for the next `LOAD`:
  `LOAD ""` loads what you just saved, here and back on the 2068.
- `LOAD "tpi:name.tap"` and `LOAD "tpi:nnn"` mount another TAP from the current folder, by name or
  index number.
- `SAVE "tpi:dir"` lists the current folder, as `CAT` does on the 2068, with `scroll?` for a
  long one. `SAVE "tpi:dir games"` and `SAVE "tpi:dir *.tap"` work too.

  ![SAVE "tpi:dir" on the Spectrum: the same listing as CAT on the 2068](images/zx48-dir.png)
- Other `tpi:` commands aren't available: `SAVE "tpi:..."` gives **Q Parameter error**.
  `LOAD "tpi:..."` mounts only `.tap` files: another kind gives **Q**, and a name that isn't
  there gives **F**.

**If a game won't load.** Some Spectrum programs use tricky loading routines. Try the
*compatible* loader, which reads the whole tape into the TS-Pico first:

```basic
SAVE "tpi:zx48" CODE 0,2
```

`CODE 0,1` chooses the normal loader again. A second number of 16384 or more also sets the
compatible loader's buffer size, for example `CODE 0,49152`. A first number of 1 skips the
message (`CODE 1,0`).

## 9.3 Back to the 2068

1. Type `OUT 244,0` and press **ENTER**. This switches back to the 2068 ROM.

   You should see the 2068's three copyright lines. If they don't appear, press **TS Reset**.
2. Type `OUT 14,14` and press **ENTER**. This tells the TS-Pico to leave Spectrum mode.

   You should see **0 OK**.

> **Note:** older instructions say `OUT 10,100`. That no longer works: use `OUT 14,14`.

<!-- v2 -->
## 9.4 Summary
<!-- /v2 -->
<!-- v3 -->
## 9.4 A joystick

The card's joystick socket takes an Atari-style joystick, the 9-pin kind made for the Atari 2600,
the Commodore 64 and the Spectrum's Kempston interfaces. Programs read it as a **Kempston
joystick**, on port 31, so a Spectrum game that offers "Kempston" in its controls menu works with
it: choose Kempston when it asks.

To check the joystick, run this in either mode and move the stick:

```basic
10 PRINT AT 0,0; IN 31;"   ": GO TO 10
```

Nothing pressed reads 0. Right is 1, left 2, down 4, up 8 and fire 16, and they add up: up with
fire reads 24. A second fire button, if the stick has one, works as fire.

The 2068's own joystick ports, read by `STICK`, are a different thing: programs written for them
don't see this socket. If another device on the 2068 also answers port 31, switch the card's off
with `KEMPSTON` in `config.ini` (Appendix D).

## 9.5 Summary
<!-- /v3 -->

1. Mount a TAP, `SAVE "tpi:zx48"`, then `OUT 244,3`.
2. LOAD, SAVE, `LOAD "tpi:..."` and `SAVE "tpi:dir"` work in Spectrum mode.
3. `SAVE "tpi:zx48" CODE 0,2` picks the compatible loader for stubborn games.
4. `OUT 244,0` then `OUT 14,14` brings you home.
<!-- v3 -->
5. Spectrum games read the card's joystick as a Kempston joystick, on port 31.
<!-- /v3 -->

---

# Chapter 10: Command Reference

<!-- keywords: CAT · COPY · ERASE · FORMAT · LIST · MOVE · RESTORE # · tpi: -->

**How to read an entry.** Messages appear only after `SAVE "tpi:verbose on"`, unless
they're marked *(shown)*: with verbose off you see only the report. Listings and the forms
that show a setting always appear. *(verbose)* marks a message given on success. `CODE a,b` values not listed give
**A Invalid argument**. Every command can also give **J Invalid I/O device** if the TS-Pico
doesn't answer, **D** if you press **BREAK**, and **T** if the TS-Pico resets a transfer.

## 10.1 BASIC keywords

These are the 2068's own keywords, which Timex's ROM never implemented. The TS-Pico ROM
makes them work on the SD card. COPY, LIST and RESTORE are ones Timex did implement, and
their usual forms work as they always have: COPY on its own prints the screen (Chapter 7),
LIST and `LIST 100` list the program, and RESTORE sets the DATA pointer. With a file name,
COPY copies a file and LIST shows one; `RESTORE #n` goes back to the start of a file. Every
argument is a string expression, so `CAT a$` and `ERASE "old"+n$` are fine, up to 64
characters. A name over 64 characters, or an empty name where one is required, gives **F**.

### CAT: list files

| Type | What it does |
|---|---|
| `CAT` | The current folder |
| `CAT ""` | A menu: pick a file to mount |
| `CAT ">"` | The blocks in the mounted TAP |
| `CAT "games"` | Another folder |
| `CAT "*.tap"` | Files matching a pattern |
| `CAT "games/b*"` | Files in games starting with b |
| `CAT "frogger.tap"` | The blocks in a TAP file |

- Folders come first in `<angle brackets>`, then files. Mountable files in the current folder
  have index numbers.
- With a pattern, the second line of the header shows the pattern and the counts, for example
  `*.tap: 12 files, 0 dirs`.
- Files whose names start with a dot are hidden, unless the pattern starts with a dot.
- The header's second line is the card: its label, or `SD` if it has none, then its size and
  the space free, for example `GAMES: 240 MB; free: 236 MB`. A long label gets a shorter line.
- **F**: `Not found:`, `Not a directory:`, `No match for` a pattern, or `Directory is empty` for
  another folder that's empty *(verbose)*.

In a program, `CAT a$` with an empty `a$` is the menu too, and waits for a key.

As a command: `SAVE "tpi:dir <arg>"`, with `SAVE "tpi:idir"` for `CAT ""` and
`SAVE "tpi:tapdir"` for `CAT ">"`.

### COPY: copy files

| Type | What it does |
|---|---|
| `COPY "a.tap" TO "b.tap"` | Copy a.tap to b.tap |
| `COPY "a.tap" TO "backup"` | Copy into a folder, keeping the name |
| `COPY "*.tap" TO "backup"` | Copy all matching files into a folder |
| `COPY` | Print the screen (Chapter 7) |

- The original stays where it is. To rename or move a file, use MOVE.
- It never overwrites. **F**: `/b.tap: exists`. With a pattern, each file gets its own line:
  `copied`, `exists`, `same file`, `no such dir` or `copy failed`.
- **F**: `Not found:`, `No match for`. **Q**: `Can't copy a directory`,
  `Copy them to a directory` (a pattern needs a folder to copy into).
- *(verbose)* `Copied a.tap` (the source's name).
- `COPY "a"` with no `TO`, or `TO` with a name missing, is refused as you enter the line, like
  any other mistyped statement.

As a command: `SAVE "tpi:copy a.tap b.tap"`.

### ERASE: delete files

| Type | What it does |
|---|---|
| `ERASE "old.tap"` | Delete one file, no questions asked |
| `ERASE "*.bak"` | Asks about each matching file |
| `ERASE "empty/"` | Remove an empty folder (note the slash) |

- With a pattern, you're asked `Erase NAME (Y/N)?` for each file. **Y** erases it; **N**, or
  any other key, skips that file and goes on to the next.
- Only an empty folder can be erased.
- **F**: `Not found:`, `No match for`. **Q**: `File is mounted` (close it first),
  `Directory not empty`, `Can't erase the current directory`, `A directory: ERASE "x/"` (you left
  off the slash).
- *(verbose)* `Erased /old.tap`.

As a command: `SAVE "tpi:erase old.tap"`.

### FORMAT: make a new TAP or folder, or name the card

FORMAT **never formats your SD card.** It makes something new and empty, or names the card:

| Type | What it does |
|---|---|
| `FORMAT "songs.tap"` | A new, empty TAP, mounted with append on |
| `FORMAT "songs"` | The same (`.tap` is added) |
| `FORMAT "tools/"` | A new folder |
| `FORMAT ":GAMES"` | Label the card GAMES |
| `FORMAT ":"` | Take the label off |

- **F**: `Already exists:` (FORMAT never overwrites), `Name not allowed:`, `Not found:` for the
  parent folder, `Name required` for `".tap"` on its own. **Q**: `FORMAT makes "x.tap" or
  "dir/"` for any other extension. A name with a dot in it needs `.tap` at the end:
  `FORMAT "v1.2.tap"`, not `FORMAT "v1.2"`.
- *(verbose)* `New .tap mounted: /songs.tap` or `Made /tools/`.
- A name starting with `:` is the card's label, as `SAVE "tpi:label"` sets it (10.3). A file
  name can't contain `:`, so this never clashes with making a file.

As a command: `SAVE "tpi:format songs.tap"`.

### LIST: show a file

| Type | What it does |
|---|---|
| `LIST "notes.txt"` | Show a file on the screen |
| `LIST "games/read.me"` | A path works too |
| `LIST z$` | Any string expression |
| `LIST` | The program, as always (also `LIST 100`, `LIST #3`) |

- A text file shows as text, up to its first 8192 bytes. Line ends are kept, a TAB shows as two
  spaces, and characters the 2068 can't show (`|`, `~`, `{`, `}`, accented letters) show as `?`.
- Any other file shows as a hex dump of its first 2048 bytes, 8 bytes to a row: the address,
  the bytes in hex, then the characters, with `.` for any that can't show.

  ```
  0000 4142434445464748 ABCDEFGH
  ```

- If that isn't the whole file, a last line says how much it was: `(the first 2048 of 6912
  bytes)`. A long listing stops at each screen with `Scroll? (Y/n)`.
- A file counts as text if its first 2048 bytes have no control codes except TAB, line feed and
  carriage return, and no DEL (127).
- LIST decides by how the expression starts. A quote, a string variable, `FN a$`, `STR$`,
  `CHR$`, `INKEY$`, `SCREEN$` or `VAL$` means a file name; anything else is a line number, so
  `LIST ("notes.txt")` is **C Nonsense in BASIC**: leave the brackets off.
- **F**: `Not found:`. **Q**: `A directory:`, `LIST takes one file` (a pattern).

As a command: `SAVE "tpi:list notes.txt"`.

### LOAD, SAVE, VERIFY, MERGE with `f:`

See Chapter 5.

### MOVE: rename files and change folder

| Type | What it does |
|---|---|
| `MOVE "old.tap" TO "new.tap"` | Rename a file |
| `MOVE "game.tap" TO "archive"` | Move into a folder, keeping the name |
| `MOVE "tools" TO "utils"` | Rename a folder |
| `MOVE TO "games"` | Change folder (also `..`, `/`, `a/b`, `/a/b`) |
| `MOVE TO "-"` | Back to the previous folder |
| `MOVE TO ""` | Pick a folder from a menu (3.2) |

- MOVE renames; it doesn't copy. To copy a file, use COPY.
- It never overwrites. **F**: `Not found:`, `Already exists:`.
- **Q**: `File is mounted`, `Can't rename the current directory` (also a folder above it),
  `Can't move a directory into itself`.
- *(verbose)* `Renamed to /new.tap`.

As commands: `SAVE "tpi:ren old.tap new.tap"` and `SAVE "tpi:cd games"`.

### OPEN # and CLOSE #

See Chapter 6.

### RESTORE #: back to the start of a file

| Type | What it does |
|---|---|
| `RESTORE #4` | Go back to the start of the file on stream 4 |
| `RESTORE` | Reset the DATA pointer, as always (also `RESTORE 100`) |

- The next `INPUT #4` reads from the first byte; the next `PRINT #4` writes from the start, over
  what's there.
- What was printed to the stream before is sent first, and anything read ahead is dropped. On a
  record file, the open record is finished first.
- **O**: stream 4 isn't open to an `"f:"` file (not open, a screen or printer stream, or a
  number over 15).

See 6.3.

## 10.2 Mounting: LOAD "tpi:..."

| Type | What it does |
|---|---|
| `LOAD "tpi:frogger.tap"` | Mount by name (current folder only) |
| `LOAD "tpi:03"` | Mount by index number (two digits or more) |
| `LOAD "tpi:myrom.rom"` | Mount a ROM image; then `LOAD ""` runs the ROM loader |
| `LOAD "tpi:game.dck"` | Mount a cartridge; then `LOAD ""` runs the cartridge loader |
| `LOAD "tpi:dirinfo.tap"` | Mount the folder listing as a tape (see below) |

- Names match regardless of case. TAP, DCK, ROM and BIN files can be mounted. VERIFY and MERGE
  with `"tpi:..."` mount too.
- `?` stands for a character the 2068 can't show (the listing shows it as `?`), and `*` for any
  run of characters. One match mounts it. With several, you'll get **F** with
  `n files match:` and a reminder to use the number *(shown)*.
- *(verbose)* `File mounted OK`. **F**: `File does not exist:`. **Q**: `Error mounting file:`,
  for example a TZX file, a damaged cartridge, or a failed copy.
- **For programmers:** `dirinfo.tap` holds one character array, `a$`. Row 1 is the number of
  folders, row 2 the number of files, then the folder names, then rows of
  `nnn name        size`. `LOAD "" DATA a$()` reads it into your program. `OPEN #n,"x:"`
  gives the same rows without mounting anything (see 6.9).

## 10.3 The `tpi:` commands

Where a command has a keyword in 10.1, the entry says so: use the keyword, and the command
only for what the keyword can't do. The rest have no keyword.

### append

| Type | What it does |
|---|---|
| `SAVE "tpi:append"` | Show it: `Append is ON`, `Append is OFF` or `No .tap mounted` |
| `SAVE "tpi:append on"` | Turn it on (or `SAVE "tpi:append" CODE 1,1`) |
| `SAVE "tpi:append off"` | Turn it off (or `SAVE "tpi:append" CODE 1,0`) |

With append on, SAVEs are added to the end of the mounted TAP. **Q**: `No .tap mounted. Append
failed.` Mounting a file turns append off. See 4.3.

### automount: your own LOAD "" at switch-on

| Type | What it does |
|---|---|
| `SAVE "tpi:automount mymenu.tap"` | Mount this file at switch-on |
| `SAVE "tpi:automount"` | Show it |
| `SAVE "tpi:automount off"` | Back to the built-in menu |

The file is found from the current folder (`.tap` is added if you leave it out) and kept with
its whole path; the current folder at switch-on is still the top one. Nothing is mounted now.
See 3.8. **F**: `Not found:`. **J**: no SD card. The name can be up to 17 characters (1.2).

### autolf, noautolf, autopg, noautopg, bmp, clprint, opprint, prnstyle, prnsz

The virtual printer's settings. See Chapter 7.

### boot  (also memboot)

| Type | What it does |
|---|---|
| `SAVE "tpi:boot"` | Show it, for example `BOOT is MEM=2, PAGE=1` |
| `SAVE "tpi:boot" CODE m,s` | m is 1 for RAM or 2 for Flash; s is the slot, 0-15 |

<!-- v3 -->
`m` can also be 3, a slot on the SD card (8.5).
<!-- /v3 -->

<!-- v2 -->
Changes the ROM the 2068 starts from. Takes effect at once, so follow it with `NEW` or TS Reset.
<!-- /v2 -->
<!-- v3 -->
Changes the ROM the 2068 starts from, and restarts the 2068 in it a moment later. An empty slot
is refused: **F**, `No ROM in Flash slot s` *(shown)*.
<!-- /v3 -->
The choice (RAM or Flash, and the slot) is also used once more the next time the TS-Pico
starts, then returns to Flash slot 1. RAM loses its contents when the power is off, so only
boot a RAM slot you've loaded since switching on.
*(verbose)* `Change ROM to MEM=2, PAGE=4`. **A**: `Wrong values, MEM=…, PAGE=…` (MEM must be
1 or 2, so `CODE 0,s` is refused too, except `CODE 0,0`, which shows). See Chapter 8.

### cd: change folder

**Keyword:** `MOVE TO "games"`, `MOVE TO "-"`, and `MOVE TO ""` for the menu. Only the command
picks from every folder on the card (`CODE 0,1`) or does more once it gets there (`CODE 1,n`, `CODE 2,0`).

| Type | What it does |
|---|---|
| `SAVE "tpi:cd games"` | Go to games (also `..`, `/`, `-`, `a/b`, `/a/b`) |
| `SAVE "tpi:cd"` | Pick from a menu of folders |
| `SAVE "tpi:cd" CODE 0,1` | Pick from every folder on the card |
| `SAVE "tpi:cd games" CODE 1,0` | Go to games, then list it |
| `SAVE "tpi:cd games" CODE 1,1` | Go to games, then pick a file to mount (like idir) |
| `SAVE "tpi:cd games" CODE 1,2` | Go to games, then list the full names |
| `SAVE "tpi:cd games" CODE 2,0` | Go to games, then show the new path |

*(verbose)* `Changed dir to: games` and `Current: /TAP/GAMES`. **F**: `OS error changing to:` a
folder that isn't there, or `-` with no previous folder. **Q**: the same message for a full path
whose folder isn't there, such as `/tap/x`.

### close: unmount

`SAVE "tpi:close"`. Always **0 OK**. *(verbose)* `Unmounting file.`

### copy, erase, format, list

The command forms of COPY, ERASE, FORMAT and LIST: `SAVE "tpi:copy a.tap b.tap"` (the two names
separated by a space), `SAVE "tpi:erase x"`, `SAVE "tpi:format x.tap"` and
`SAVE "tpi:list x"`. They behave like the keywords, with two differences: the whole name,
`tpi:` included, must fit in 31 characters, and a missing name gives **Q** (`Name required`,
or for `tpi:copy` `Copy needs a source and a destination`) where the keyword gives **F**.

### dir: list the current folder

**Keyword:** `CAT`, `CAT "games"`, `CAT "*.tap"`. Only the command shows long names in full
(`CODE 1,n`, `CODE 2,n`).

| Type | What it does |
|---|---|
| `SAVE "tpi:dir"` | The listing |
| `SAVE "tpi:dir *.tap"` | The same as `CAT "*.tap"` |
| `SAVE "tpi:dir" CODE 1,5` | The full name of file number 5 |
| `SAVE "tpi:dir" CODE 2,0` | Full names of all files, with their numbers |
| `SAVE "tpi:dir" CODE 2,20` | The same, starting at file 20 |

Long names are shortened in the middle with `>` in the normal listing; `CODE 1,n` and `CODE 2,n`
show them in full. **6** for a number past the last file, with *(verbose)* `File index 12 out of
range 0-11` (twelve files), or `No files in this folder`.

### dock  (also memdock)

| Type | What it does |
|---|---|
| `SAVE "tpi:dock"` | Show it, for example `DOCK is MEM=2, PAGE=0` |
| `SAVE "tpi:dock" CODE m,s` | m is 1 for RAM or 2 for Flash; s is the slot, 0-15 |
| `SAVE "tpi:dock" CODE 0,1` | Show the previous setting |
| `SAVE "tpi:dock" CODE 0,2` | Swap with the previous setting |

<!-- v3 -->
`m` can also be 3, a slot on the SD card (8.5).
<!-- /v3 -->

*(verbose)* `Change DOCK to MEM=2, PAGE=0`, and after a swap `Swapped with previous setting`.

Chooses what appears in the cartridge bank. It lasts until the TS-Pico is switched off. While a
ROM or cartridge is mounted for loading, choosing the slot the 2068 is running from gives
**Q** (`Can't write Flash slot N:`, *(shown)*). See Chapter 8.

### ffw, rew: wind the tape

| Type | What it does |
|---|---|
| `SAVE "tpi:ffw"` | One block |
| `SAVE "tpi:ffw" CODE 0,n` | n blocks |
| `SAVE "tpi:ffw" CODE 1,n` | n blocks, then show the tape |
| `SAVE "tpi:ffw" CODE 2,n` | n files (programs, code…) |
| `SAVE "tpi:ffw" CODE 3,n` | n files, then show the tape |

`tpi:rew` works the same way, backwards. *(verbose)* `Moved ahead to block # 4`,
`Can't FWD. Already at end.`, `Can't FWD. No later file.`, `No .tap file mounted`. All of these
are **0 OK**, even with nothing mounted: with verbose off, nothing tells you the tape didn't move.

<!-- v3 -->
### greet: a greeting at switch-on

| Type | What it does |
|---|---|
| `SAVE "tpi:greet HELLO DAVID"` | Say this at switch-on (and now) |
| `SAVE "tpi:greet"` | Show it |
| `SAVE "tpi:greet off"` | No greeting |

Speech, G.9. **A**: a name in `[...]` that isn't an allophone.
<!-- /v3 -->

### help

| Type | What it does |
|---|---|
| `SAVE "tpi:help"` | A quick guide to the everyday commands, and the topics to read next |
| `SAVE "tpi:help ?"` | The topics you can ask about |
| `SAVE "tpi:help cd"` | Help on one topic |
| `SAVE "tpi:help cd" CODE 0,1` | The same, but a missing topic gives its message and **0 OK** |
| `SAVE "tpi:help cd" CODE 0,2` | The same, but a missing topic gives **0 OK** and no message |

Topics come from the `help` folder on the SD card, one file per topic (`cd.txt`). They cover
the TS-Pico commands, most BASIC keywords, and topics such as `mounting`, `printing`,
`streams`, `native-files` and `basic`. The `CODE` forms let a program offer help that may not
be on the card. **A**: `HELP: Bad CODE 5,1` *(shown)*, for any `CODE` but `0,0` to `0,2`.
**F**: `Help for "x" not found` *(shown)*. **Q**: `SD card help folder not found.` *(shown)*

### idir: pick a file to mount

**Keyword:** `CAT ""`.

`SAVE "tpi:idir"` shows the mountable files, 16 to a page. Press **0**-**9** or **Q W E R T Y**
to mount one, **B** for the previous page, **N** to quit, or any other key for the next page.

### info

`SAVE "tpi:info"` shows the TS-Pico's status: the firmware version and the version of the ROM
your 2068 is running, free memory, Flash and
SD card space (or `SD card: none`), the BOOT and DOCK slots, append and verbose, the mounted file and tape position,
the current folder and how many files are in it.

<!-- v2 -->
![tpi:info: a cyan TS-Pico badge on a blue strip, then the status lines](images/info.png)
<!-- /v2 -->
<!-- v3 -->
![tpi:info: a cyan TS-Pico badge on a blue strip, then the status lines](images/info-v3.png)
<!-- /v3 -->

With no SD card, the strip and the card's `none` turn red.

### label: the card's name

**Keyword:** `FORMAT ":GAMES"` and `FORMAT ":"`. Only the command shows the label on its own:
CAT shows it too, on the card's line.

| Type | What it does |
|---|---|
| `SAVE "tpi:label"` | Show it: `Label: GAMES`, or `No label` |
| `SAVE "tpi:label GAMES"` | Set it |
| `SAVE "tpi:label -"` | Take it off |

The label is the card's name, the one a PC or Mac shows for it. CAT shows it in place of `SD`
on the card's line. `SAVE "tpi:label"` on its own always shows the label *(shown)*.

- Up to 11 characters, kept in upper case. **Q**: `Not a label:` for a name that is too long,
  starts with a space, or has a character the 2068 can't show or one of
  `. " * + , / : ; < = > ? [ \ ] |`. **Q**: `Root folder full` on a card whose top folder has
  no room for it.
- *(verbose)* `Label: GAMES` or `Label taken off`.
- Once the label is taken off, a PC or Mac may show the name the card had when it was
  formatted: the card keeps a copy of that name, which the TS-Pico leaves alone. To change it,
  set a new label instead.
- The TS-Pico reads the label when the card goes in or at switch-on, so a label you change on a
  computer shows once the card is back.
- `FORMAT ":GAMES"` and `FORMAT ":"` do the same from BASIC.

### log

| Type | What it does |
|---|---|
| `SAVE "tpi:log"` | The TS-Pico's activity log |
| `SAVE "tpi:log" CODE 0,500` | Just the last 500 characters |
| `SAVE "tpi:log clear"` | Empty it (asks first) |
| `SAVE "tpi:log clear" CODE 255,0` | Empty it without asking |

The log records problems the TS-Pico couldn't show on the screen. It's worth a look when
something's gone wrong. *(verbose)* `The log is empty` when nothing has been logged yet.
**Q**: `Log file too large` (use `CODE 0,n`).

### loglevel

| Type | What it does |
|---|---|
| `SAVE "tpi:loglevel"` | Show it, for example `LOG level is 2 ERROR` |
| `SAVE "tpi:loglevel 1"` | Set it to 1 (or `CODE 1,1`) |

What goes into the log: 0 INFO, 1 WARNING, 2 ERROR (the default), 3 CRITICAL, 4 SPECIAL. Lower
numbers log more. The setting lasts until the TS-Pico is switched off.

### md: make a folder

**Keyword:** `FORMAT "name/"`. Only the command goes into the new folder too (`CODE 1,0`).

`SAVE "tpi:md name"`, or `CODE 1,0` to go into it too. *(verbose)* `Created dir: name`.

- **8**: `MD: directory "x" exists`. 
- **F**: `MD: file "x" exists`, or `MD: name not allowed:` for a
  path (use `FORMAT "a/b/"`) or a character the card can't hold. 
- **A**: no name.

<!-- v3 -->
### modem

| Type | What it does |
|---|---|
| `SAVE "tpi:modem"` | Show the modem's state |
| `SAVE "tpi:modem 2050"` | Programs dial and see the carrier, as with a TS2050 |
| `SAVE "tpi:modem hayes"` | Talk to the modem directly, with AT commands |
| `SAVE "tpi:modem off"` | Ports 115 and 119 not answered |
| `SAVE "tpi:modem flow on"` | Hayes mode: the card pauses the modem when it falls behind |
| `SAVE "tpi:modem flow off"` | Hayes mode: no pausing (the setting at switch-on) |

The modem, Appendix F. The show form gives the mode, whether the WiFi part is on, the line
(on-hook, connected …) and the calls made, for example `Modem: 2050 mode, ESP32 on` and
`Line on-hook; 3 calls, 2 made`; in Hayes mode the second line starts `Flow on` or `Flow off`
instead. A mode is saved for the next start (`MODEM_MODE` in `config.ini`); flow isn't, and a
mode change turns it off (F.6). **A**: any other word.

### net: programs from the archive

| Type | What it does |
|---|---|
| `SAVE "tpi:net"` | List the archive's categories, numbered |
| `SAVE "tpi:net 5"` | Open number 5: a folder is listed, a program is downloaded to `/TAP/NET` |
| `SAVE "tpi:net 5" CODE 255,0` | The same, replacing a file of that name without asking |
| `SAVE "tpi:net more"` | The rest of a big folder's list |
| `SAVE "tpi:net .."` | The folder above |
| `SAVE "tpi:net find word"` | Programs whose name or title has the word (or every word) |
| `SAVE "tpi:net update"` | Download the archive's index again |

Appendix F.7. *(verbose)* `Saved /TAP/NET/name.tap` and how to load it. **J**: `Not on WiFi`
(see `wifi`), `Download failed`, or another WiFi problem. **6**: a number not in the list, or
`Too big for the card:` a program over 48K. **Q**: `No list yet` or `No more in this folder`.
**A**: any other word.
<!-- /v3 -->

### nop

`SAVE "tpi:nop"` does nothing and answers **0 OK**. It's a handy "are you there?" test.

### path

**Keyword:** none, but `CAT` shows the current folder in its first line. Only the command
shows the mounted file's path (`CODE 1,0`).

| Type | What it does |
|---|---|
| `SAVE "tpi:path"` | The current folder |
| `SAVE "tpi:path" CODE 1,0` | The mounted file |

### picopt, ts2040, sdcard, tape

The two switches, handled by the 2068's ROM itself. `tpi:sdcard` and `tpi:tape` choose where
plain LOAD and SAVE go; `tpi:picopt` and `tpi:ts2040` choose where printing goes. See 4.4 and
Chapter 7.

### ren: rename or move a file

**Keyword:** `MOVE "old.tap" TO "new.tap"`, which does the same.

| Type | What it does |
|---|---|
| `SAVE "tpi:ren old.tap new.tap"` | Rename |
| `SAVE "tpi:ren game.tap archive"` | Move into a folder, keeping the name |

The command form of MOVE "a" TO "b". This works for folders too.

- **F**: `Not found:`, `Already exists:`. 
- **Q**: `File is mounted`,
  `Can't rename the current directory`, `Can't move a directory into itself`.

### rm: remove a file or empty folder

**Keyword:** `ERASE "old.tap"`, which doesn't ask for one file and takes `"name/"` for a
folder. Only the command asks first, and takes an index number.

| Type | What it does |
|---|---|
| `SAVE "tpi:rm old.tap"` | Asks first: `Remove "old.tap" (y/N)?` |
| `SAVE "tpi:rm notes.txt"` | Any kind of file |
| `SAVE "tpi:rm GAMES/old.tap"` | A path works too |
| `SAVE "tpi:rm 3"` | By index number |
| `SAVE "tpi:rm old.tap" CODE 255,0` | Without asking |

Press **Y** to remove it. A folder must be empty: one that isn't is refused with the **Q**
below before you're asked, the same with or without `CODE 255,0`.

- **F**: `RM: Not found:`. 
- **Q**: `RM: File is
  mounted; tpi:close it first`, `RM: Directory not empty`, `RM: Can't remove the current directory`.
- **A**: no name, or a CODE other than 255,0.

<!-- v3 -->
### say: speak

| Type | What it does |
|---|---|
| `SAVE "tpi:say HELLO, I AM YOUR TIMEX"` | Speak English |
| `SAVE "tpi:say [HH1 EH LL OW]"` | Speak allophones by name |
| `SAVE "tpi:say"` | Stop speaking |

Speech, Appendix G. The card speaks while the 2068 carries on; another `tpi:say` waits its
turn. At most 23 characters of text (the whole name fits in 31): say longer text in pieces.
**A**: a name in `[...]` that isn't an allophone. **C**: a longer name.
<!-- /v3 -->

### tapdir: look inside the mounted TAP

**Keyword:** `CAT ">"`, and `CAT "other.tap"` for a TAP that isn't mounted. Only the command
shows part of the tape (`CODE 0,n`) or one line per file (`CODE 1,0`).

| Type | What it does |
|---|---|
| `SAVE "tpi:tapdir"` | Every block |
| `SAVE "tpi:tapdir" CODE 0,3` | Three blocks either side of the pointer |
| `SAVE "tpi:tapdir" CODE 0,255` | A screenful around the pointer |
| `SAVE "tpi:tapdir" CODE 1,0` | One line per file |

` --  No .TAP file mounted!  -- ` if there's nothing to show.

### verbose

| Type | What it does |
|---|---|
| `SAVE "tpi:verbose"` | Show it: `Verbose is enabled` or `Verbose is disabled` |
| `SAVE "tpi:verbose on"` | Turn it on (or `SAVE "tpi:verbose" CODE 1,1`) |
| `SAVE "tpi:verbose off"` | Turn it off (or `SAVE "tpi:verbose" CODE 1,0`) |

At switch-on, the setting comes from `config.ini` (off unless you change it; see Appendix D).

<!-- v3 -->
### wifi

| Type | What it does |
|---|---|
| `SAVE "tpi:wifi"` | Show whether the modem is on WiFi, and its address |
| `SAVE "tpi:wifi name,password"` | Join that network and keep it for next time |

`WiFi: on, address 192.168.1.20`, or `WiFi: not on a network`. A name and password together
can be 22 characters at most; for a longer one, use `ATW` in Hayes mode (F.2). **J**:
`Can't join` the network. **A**: no comma.
<!-- /v3 -->

### zx48

Switches to ZX Spectrum mode. See Chapter 9. In Spectrum mode, `LOAD "tpi:..."` mounts a TAP and
`SAVE "tpi:dir"` lists the folder.

## 10.4 Commands you may see mentioned elsewhere

- **blkrcv**, **fopen**, **chopen**, **chwr**, **chrd** and **chclose** are used internally by
  the ROM loaders and the disk keywords. You won't need to type them.
- **upgrade**, **rompatch** and **sys** belonged to the old 1.1 update process and have been
  removed. Use the web updater (Appendix A).
- **config**, **delete**, **freset**, **getconfig** and **stop** are reserved for the future.
  They give **C** with `CMD OK, but not yet implemented`.
- **meminfo** is for developers: `SAVE "tpi:meminfo"` shows the Pico's free memory and the
  largest single piece of it, and writes the numbers to its USB console and log.
- **.fact** and **.rndw** are examples for programmers (see the Programmer's Manual).

- Version 1.1 names such as `LOAD "tpi:dir"`, `getinfo`, `gethelp` and `getlog` have been replaced
  by the `SAVE` commands above.

---

# Chapter 11: When Things Don't Go As Expected

<!-- keywords: VERBOSE · tpi:log -->

> **Chapter Preview.** Find out why a command failed, and fix the problems people meet most often.

## 11.1 First, turn on the messages

A bare report such as **F** or **Q** doesn't say much. Turn on verbose mode and try again:

```basic
SAVE "tpi:verbose on"
```

Now the TS-Pico tells you what went wrong, for example `File does not exist: frogr.tap`. For
things it couldn't show on the screen, look in its log: `SAVE "tpi:log" CODE 0,1000`.

## 11.2 Common problems

### The SD card isn't found

**Fix.** Take the card out and push it back in, then type the command again.
**Fallback.** Switch the 2068 off, unplug the USB cable, and switch on again.
**Likely cause.** The card was left waiting after a restart with the power on. See 2.6.

### J Invalid I/O device on every command

**Fix.** Look at the LED. A short flash every couple of seconds means the TS-Pico is running;
two flashes mean it's running without an SD card (2.6), and commands that need the card show
"No SD card" first. If a computer is connected by USB, close Thonny or any other program
<!-- v2 -->
using the Pico's serial port.
<!-- /v2 -->
<!-- v3 -->
using the card's serial port.
<!-- /v3 -->
**Fallback.** Press **TS Reset**. If that doesn't help, switch off, unplug the USB cable, and
switch on again.
**Likely cause.** A program on the computer interrupted the TS-Pico, or the firmware and the ROM
come from different releases: an older firmware doesn't understand the new ROM, and every
command times out after a long pause (Appendix A).

### T TS-Pico reset, try again

**Fix.** Type the command again.
**Likely cause.** The TS-Pico noticed a transfer had gone wrong and reset itself to be ready for
the next one.

### D BREAK - CONT repeats after a SAVE "f:..."

**Fix.** SAVE again and press **Y** at `Replace? (Y/N)`, and **ENTER** at `Start tape`.
**Likely cause.** You answered something other than **Y**, or SPACE was still down when the save
started (SPACE is BREAK to the tape routines). The file is untouched.

### L BREAK into program just after a program caught BREAK

**Fix.** Make the program wait until the keys are let go. At the line your `ON ERR GO TO`
jumps to (here 100), set the trap again and wait for the keyboard to go quiet:

```basic
100 ON ERR GO TO 100
110 IF INKEY$<>"" THEN GO TO 110
120 PAUSE 25: ON ERR RESET
```

**Likely cause.** The program caught the **D** from **BREAK** and carried on while CAPS SHIFT
and SPACE were still down. The 2068 checks for BREAK between statements, so the next one stops
with **L BREAK into program**, or the next TS-Pico command gives **D** again.

### F on a SAVE

**Fix.** Use only letters, digits, `-` and `_` in a plain SAVE name.
**Fallback.** Save it as a single file, which allows other names: `SAVE "f:any name.bas"`.
**Likely cause.** The name has a space or another character a plain SAVE doesn't allow.

### LOAD "tpi:dir" gives F

**Fix.** Use `CAT`, or `SAVE "tpi:dir"`.
**Likely cause.** `LOAD "tpi:dir"` is version 1.1's command; it now tries to mount a file
called `dir`.

### R Tape loading error after a LOAD shows other names

**Fix.** Check the name with `CAT ">"`.
**Fallback.** Mount the TAP that holds the program.
**Likely cause.** Nothing on the mounted tape matches what you asked for. LOAD has already gone
all the way round the tape (4.1), showing the name of each block it passed.

### A mounted file can't be erased or renamed

**Fix.** Unmount it first with `SAVE "tpi:close"`.
**Likely cause.** The TS-Pico refuses to change the file it's reading from (**Q**, `File is
mounted`).

### A new file doesn't show in the listing

**Fix.** Type `CAT` again: the TS-Pico re-reads a folder that has changed on the card.
**Fallback.** Go into another folder and back.
**Likely cause.** The file was copied onto the card from a computer after the last listing.

### The screen is garbled with colored stripes at switch-on, and TS Reset doesn't help

**Fix.** If you'd been trying out a ROM with `tpi:boot`, switch off and on twice to get back to
the standard ROM.
**Fallback.** If the standard ROM (slot 1) itself is damaged, boot another slot and write it back
from the SD card (Appendix A).
**Likely cause.** The 2068 isn't getting a good ROM from the BOOT slot.

### A cartridge starts every time the 2068 does

**Fix.** Hold down **D** while you switch on or press **TS Reset**, until the copyright message
appears. The 2068 starts in BASIC.
**Fallback.** Put the Spectrum ROM back in the dock: `SAVE "tpi:dock" CODE 2,0`. If the cartridge
is back after every switch-on, check `DCK_SLOT` in `config.ini` (Appendix D).
**Likely cause.** The cartridge's slot is in the dock, from `tpi:dock`, from the DCK Loader or
from `DCK_SLOT`.

<!-- v2 -->
### The Pico doesn't show up on your computer's USB

**Fix.** Hold the white **BOOTSEL** button on the Pico while you plug in the USB cable. If an
`RPI-RP2` drive appears, the cable and computer are fine and you can reinstall the firmware
(Appendix A).
**Fallback.** Try another cable.
**Likely cause.** Some cables only carry power.
<!-- /v2 -->
<!-- v3 -->
### The card doesn't show up on your computer's USB

**Fix.** Hold the card's **BOOTSEL** button, press and release **RUN**, then let go. If an
`RP2350` drive appears, the cable and computer are fine and you can reinstall the firmware
(Appendix A).
**Fallback.** Try another cable.
**Likely cause.** Some cables only carry power.
<!-- /v3 -->

## 11.3 Asking for help

If you're still stuck, the people on the TS2068 list at groups.io are happy to help. It helps to
have:

- the output of `SAVE "tpi:info"`;
- the end of the log, from `SAVE "tpi:log" CODE 0,1000`;
- the exact command you typed and the report you got;
- what you've already tried.

---

<!-- v2 -->
# Appendix A: Upgrading Your TS-Pico

<!-- keywords: web updater · ROM · SD card -->

The TS-Pico's software comes in two parts that go together:

- the **firmware**, the program the Pico runs;
- the **ROM**, the 2068 ROM in Flash slot 1.

Install the firmware and the ROM from the same release: they are made to work together.

## A.1 Before you start

- A computer with **Google Chrome** or **Microsoft Edge**. The updater uses features only they
  have. It runs on Windows, a Mac, Linux and ChromeOS.
- A **Micro-USB cable** that carries data, not just power.
- About fifteen minutes.

> **Warning.** Keep the 2068 switched off while the Pico is being updated. The USB cable powers
> the Pico by itself. The only step that needs the 2068 on is the ROM update, and the updater
> tells you when to switch it on and off again.

## A.2 The web updater

1. Leave the TS-Pico plugged into the 2068, and **switch the 2068 off**. **Take the SD card
   out**, and leave it out until the update is done.
2. Connect the Pico's Micro-USB socket to your computer. Close Thonny or anything else that
   might be using the Pico.
3. Open the TS-Pico web updater, <https://ts-pico.com/updater/>, and choose your
   computer at Step 1: **Windows** or **Mac** (on Linux and ChromeOS, choose Mac). It installs
   the latest release.
4. Press **Connect to TS-Pico** and choose the Pico in the list. The page reads what's installed.
5. Every update erases the Pico and updates the TS-2068 ROM: the firmware needs its matching
   ROM. There's nothing to choose.
6. Press **Start**, and follow the page. On a Mac it puts the Pico into its update mode by
   itself; if your browser asks you to pick a drive, choose **RPI-RP2**. On Windows it sends
   each part down the USB cable instead, and the Pico disconnects for up to half a minute
   while it copies each one into place: leave it plugged in.
7. For the ROM update, the page asks you to go to the 2068:
   1. Fit the **P10 jumper** if your board has one, and leave it on.
   2. Switch the 2068 **on**.
   3. Type `OUT 244,3` and press **ENTER**. This switches to the Spectrum ROM.
   4. Type `LOAD ""` and press **ENTER**.
   5. Wait for **DONE** on the TV. The page follows along.
   6. Switch the 2068 **off** again, and press **The 2068 is off — continue** on the page.
8. The page installs the firmware and copies its files to the Pico.
9. When it says **Done**, unplug the USB cable and put the SD card back in, then switch the
   2068 on. The start-up line reads `2026 TS-Pico ROM v2.5`. Try `CAT`. `PRINT PEEK 101` gives **37** (ROM 2.5), and
   `SAVE "tpi:info"` shows firmware 2.5.8 and ROM 2.5.

> **Why take the SD card out?** The card shares wires with the 2068's data bus, and a card left
> in through a firmware update can be stuck until it loses power (see 2.6), or can upset the
> ROM update. **Why unplug the USB cable at the end?** It gives the TS-Pico a real power-off.

**If the page can't connect,** put the Pico into update mode by hand: with the 2068 off, hold
the Pico's white **BOOTSEL** button, press and release the TS-Pico's **Pico Reset** button (or
unplug and replug the USB cable), then let go. A drive called **RPI-RP2** appears on your
computer. Leave it alone and press **Start** without connecting.

**On Windows**, the browser can't use the RPI-RP2 drive, so that doesn't work there. If the
page can't connect, use the TS-Pico Updater program instead: download **TS-Pico-Updater.exe**
from the link in Step 1 on the updater page, or get it from the
[latest release](https://github.com/timex-sinclair-projects/tspico-firmware-build/releases/latest),
and run it. There's nothing to install. Windows may warn that it doesn't know the program:
click **More info**, then **Run anyway**. The program works like the web page: press **Connect to
TS-Pico**, then **Start**, and follow the same steps as above. You don't have to pick a port or a drive. It finds the Pico by itself.

**Doing it by hand.** The updater's "Do it by hand instead" section offers each file for
download. Put the Pico in BOOTSEL mode before each `.uf2` file and drag the file onto the
RPI-RP2 drive: first `flash_nuke.uf2` (it erases the Pico), then `upgrade.uf2` and the ROM
steps above, then `firmware.uf2`. The firmware and the ROM go together: firmware 2.5 needs ROM
2.5. Only the guided update copies the firmware's files to the Pico, so finish by connecting
with the web page and pressing **Start**.

## A.3 Updating the SD card

New releases can also bring new help pages and programs for the SD card. The web updater page
has them in its **SD card files** section, as a `.zip`. Unzip it and copy the `TAP` and `help`
folders to the top level of your card, replacing the old ones. Your own files in `TAP` are
safe as long as you don't delete the folder first.

## A.4 Installing a new ROM into a spare slot

To try a new ROM without touching slot 1 (a test release, for example), put it in a
spare Flash slot and boot it from there:

1. Copy the ROM file (say `NEWROM.ROM`) to the `TAP` folder on the SD card.
2. Start the 2068 normally, from its standard ROM in slot 1.
3. `LOAD "tpi:NEWROM.ROM"` then `LOAD ""`. Choose **Flash(2)** and slot **4**.
4. `SAVE "tpi:boot" CODE 2,4: NEW` starts the 2068 from slot 4.

To go back, switch off and on twice, or `SAVE "tpi:boot" CODE 2,1: NEW`. You can't rewrite slot
4 while the 2068 is running from it, so boot slot 1 before loading the next version.

## A.5 If slot 1 gets damaged

If the 2068 starts with colored stripes and TS Reset doesn't help, but another slot boots, you
can put the standard ROM back from the SD card:

1. Copy the ROM file, `TSPICO-25.ROM`, to the card's `TAP` folder. It's in the release
   `.zip` (in `src/rom`), from <https://github.com/timex-sinclair-projects/tspico-firmware-build/releases/latest>.
2. Boot a working ROM from another slot, for example a test ROM in slot 4
   (`SAVE "tpi:boot" CODE 2,4: NEW`).
3. `LOAD "tpi:TSPICO-25.ROM"` then `LOAD ""`. Choose **Flash(2)** and slot **1**, and confirm
   that you're sure.
4. Switch off, unplug the USB cable, and switch on again.

## A.6 Summary

1. Take the SD card out first, and put it back at the end.
2. Use the web updater in Chrome or Edge, with the 2068 switched off.
3. Switch the 2068 on only for the ROM step, when the page asks.
4. Unplug the USB cable before switching the 2068 on at the end.
5. Keep the P10 jumper fitted.
6. Never write the slot the 2068 is running from.
<!-- /v2 -->
<!-- v3 -->
# Appendix A: Upgrading Your TS-Pico

<!-- keywords: web updater · ROM · SD card -->

The card's software comes in two parts that go together:

- the **firmware**, the program the card runs;
- the **ROM**, the 2068 ROM in Flash slot 1, and the Spectrum ROM in slot 0.

Both come in the same release, and the updater installs them together: the ROMs are files in
the card's memory, written like any other file.

## A.1 Before you start

- A computer with **Google Chrome** or **Microsoft Edge**. The updater uses features only they
  have. It runs on Windows, a Mac, Linux and ChromeOS.
- A **USB-C cable** that carries data, not just power.
- About five minutes, or seven with the modem's software.

> **Warning.** Keep the 2068 switched off while the card is being updated. The USB cable powers
> the card by itself.

## A.2 The web updater

1. Leave the card plugged into the 2068, and **switch the 2068 off**. **Take the SD card out**,
   and leave it out until the update is done.
2. Connect the card's USB-C socket to your computer. Close Thonny or anything else that might be
   using it.
3. Open the v3 card's updater, <https://ts-pico.com/updater/v3/>, and choose
   your computer at Step 1: **Windows** or **Mac** (on Linux and ChromeOS, choose Mac). It
   installs the latest release. (The main
   updater is for the TS-Pico 2.x boards; it sends a v3 card here.)
4. Press **Connect to TS-Pico** and choose the card in the list.
5. Leave **Modem firmware** ticked: it checks the modem's own software and installs
   the release's if it's missing or older, in about a minute and a half. Your WiFi settings and
   phonebook are kept. Then press **Start**, and follow the page. It puts the card into its
   update mode by itself. If the page asks for USB access, press **Allow USB access** and choose
   **RP2350 Boot** in the list. If your browser asks you to pick a drive instead, choose
   **RP2350**.
6. The page installs the firmware, then copies its files and the ROM slots. Slots 0 and 1, the
   Spectrum and TS-Pico ROMs, are always replaced; your own ROMs and cartridges in the other
   slots are kept. Nothing is erased.
7. When it says **Done**, unplug the USB cable and put the SD card back in, then switch the
   2068 on. The start-up line reads `2026 TS-Pico ROM v2.5`. Try `CAT`. `SAVE "tpi:info"`
   shows the firmware and ROM versions.

**If the page can't connect,** put the card into update mode by hand: hold its **BOOTSEL**
button, press and release **RUN**, then let go. A drive called **RP2350** appears on your
computer. Leave it alone and press **Start** without connecting.

**On Windows**, if the page still can't reach the card, use the TS-Pico Updater program
instead: download **TS-Pico-Updater.exe** from the link in Step 1 on the updater page, or get
it from the
[latest release](https://github.com/timex-sinclair-projects/tspico-firmware-build/releases/latest),
and run it. There's nothing to install. Windows may warn that it doesn't know the program:
click **More info**, then **Run anyway**. The program works like the web page: press **Connect to
TS-Pico**, then **Start**, and follow the same steps as above.
You don't have to pick a port or a drive. It finds the card by itself.

**Doing it by hand.** Put the card in update mode (BOOTSEL and RUN) and drag `firmware-v3.uf2`
from the release onto the RP2350 drive. A card being set up for the first time also needs its
ROM slots: `v3-slots.zip` holds them, for copying into `/slots` on the card with Thonny or
`mpremote` (the card's memory isn't a USB drive). The web updater does both for you.

## A.3 Updating the SD card

New releases can also bring new help pages and programs for the SD card. The web updater page
has them in its **SD card files** section, as a `.zip`. Unzip it and copy the `TAP` and `help`
folders to the top level of your card, replacing the old ones. Your own files in `TAP` are
safe as long as you don't delete the folder first.

## A.4 Installing a new ROM into a spare slot

To try a new ROM without touching slot 1 (a test release, for example), put it in a
spare Flash slot and boot it from there:

1. Copy the ROM file (say `NEWROM.ROM`) to the `TAP` folder on the SD card.
2. `LOAD "tpi:NEWROM.ROM"` then `LOAD ""`. Choose **Flash(2)** and slot **4**.
3. `SAVE "tpi:boot" CODE 2,4` starts the 2068 from slot 4.

To go back, switch off and on twice, or `SAVE "tpi:boot" CODE 2,1`. You can rewrite slot 4 while
the 2068 is running from it: the new version runs from the next start.

You can also try a ROM without loading it at all: copy it to the SD card's `slots` folder and
boot it from there (8.5).

## A.5 If slot 1 gets damaged

If the 2068 starts with colored stripes and TS Reset doesn't help, the ROM in slot 1 may be
damaged. Run the web updater (A.2): it always rewrites slots 0 and 1. Or, if another slot
boots, load the ROM file, `TSPICO-25.ROM` (in the release `.zip`, in `src/rom`), into
**Flash(2)** slot **1** as in A.4, and confirm that you're sure.

## A.6 Summary

1. Take the SD card out first, and put it back at the end.
2. Use the web updater in Chrome or Edge, with the 2068 switched off.
3. It installs the firmware and the ROM slots together, and keeps your own slots.
4. Unplug the USB cable before switching the 2068 on at the end.
<!-- /v3 -->

---

# Appendix B: Reports at a Glance

<!-- keywords: reports -->

| Report | From the TS-Pico, it means |
|---|---|
| **0 OK** | Done |
| **2 Variable not found** | A string variable in a keyword's argument doesn't exist |
| **4 Out of memory** | No room to build a command, or for another open file |
| **6 Number too big** | A file index out of range |
| **8 End of file** | Read past the end; the folder already exists (`tpi:md`) |
| **A Invalid argument** | A `CODE a,b` or argument the command doesn't accept; an empty program SAVE |
| **C Nonsense in BASIC** | An unknown `tpi:` word; a command not yet implemented; extra words after an argument; a `tpi:` name longer than 31 characters (1.2) |
| **D BREAK - CONT repeats** | You pressed **BREAK**, or declined "Replace?" |
| **F Invalid file name** | Not found; not allowed; already exists (FORMAT, COPY, MOVE, ren) |
| **J Invalid I/O device** | The TS-Pico didn't answer, or an SD card that won't mount |
| **O Invalid stream** | OPEN # of a stream that's already open to a file; RESTORE # of a stream that isn't |
| **Q Parameter error** | Can't be done right now: mounted, not empty, wrong mode, wrong type, too long, booted slot |
| **R Tape loading error** | Data damaged in transit; a damaged TAP or file; nothing on the tape matched a LOAD |
| **T TS-Pico reset, try again** | The TS-Pico reset a transfer that went wrong. Try again. |

---

# Appendix C: Command Quick Reference

<!-- keywords: commands -->

| Task | Keyword | Command |
|---|---|---|
| List the current folder | `CAT` | `SAVE "tpi:dir"` |
| List matching files | `CAT "*.tap"` | `SAVE "tpi:dir *.tap"` |
| Look inside the mounted TAP | `CAT ">"` | `SAVE "tpi:tapdir"` |
| Show a file | `LIST "notes.txt"` | `SAVE "tpi:list notes.txt"` |
| Change folder | `MOVE TO "games"` | `SAVE "tpi:cd games"` |
| Back to the previous folder | `MOVE TO "-"` | `SAVE "tpi:cd -"` |
| Pick a folder from a menu | `MOVE TO ""` | `SAVE "tpi:cd"` |
| Where am I? | `CAT` (its first line) | `SAVE "tpi:path"` |
| Make a folder | `FORMAT "dir/"` | `SAVE "tpi:md dir"` |
| Copy a file | `COPY "a" TO "b"` | `SAVE "tpi:copy a b"` |
| Rename or move a file | `MOVE "a" TO "b"` | `SAVE "tpi:ren a b"` |
| Delete a file | `ERASE "a"` | `SAVE "tpi:erase a"` |
| Delete matching files | `ERASE "*.bak"` | `SAVE "tpi:erase *.bak"` |
| New empty TAP | `FORMAT "x.tap"` | `SAVE "tpi:format x.tap"` |
| Name the card | `FORMAT ":GAMES"` | `SAVE "tpi:label GAMES"` |
| Take the card's name off | `FORMAT ":"` | `SAVE "tpi:label -"` |
| Mount a file |  | `LOAD "tpi:name.tap"` or `LOAD "tpi:03"` |
| Pick a file to mount | `CAT ""` | `SAVE "tpi:idir"` |
| Unmount |  | `SAVE "tpi:close"` |
| Your own `LOAD ""` at switch-on |  | `SAVE "tpi:automount menu.tap"` |
| Wind the tape |  | `SAVE "tpi:ffw"` / `SAVE "tpi:rew"` |
| Add SAVEs to the mounted TAP |  | `SAVE "tpi:append on"` |
| Save a single file | `SAVE "f:x.bas"` |  |
| Open a file stream | `OPEN #4,"f:x.txt","w"` |  |
| Go back to the start of a file | `RESTORE #4` |  |
| Read a folder listing | `OPEN #4,"d:*.tap"` |  |
| Messages on/off |  | `SAVE "tpi:verbose on"` / `SAVE "tpi:verbose off"` |
| Status |  | `SAVE "tpi:info"` |
| Help |  | `SAVE "tpi:help"`, `SAVE "tpi:help word"`, `SAVE "tpi:help ?"` |
| The log |  | `SAVE "tpi:log"` |
| Cassette / SD card |  | `SAVE "tpi:tape"` / `SAVE "tpi:sdcard"` |
| Printer to card / printer |  | `SAVE "tpi:picopt"` / `SAVE "tpi:ts2040"` |
<!-- v2 -->
| Boot a ROM slot |  | `SAVE "tpi:boot" CODE 2,s: NEW` |
<!-- /v2 -->
<!-- v3 -->
| Boot a ROM slot |  | `SAVE "tpi:boot" CODE 2,s` |
<!-- /v3 -->
| Dock a slot |  | `SAVE "tpi:dock" CODE 2,s` |
| Start without the docked cartridge |  | hold **D** at switch-on or **TS Reset** |
| Spectrum mode |  | `SAVE "tpi:zx48"`, then `OUT 244,3` |
<!-- v3 -->
| Modem state and mode |  | `SAVE "tpi:modem"`, `SAVE "tpi:modem 2050"` |
| Speak |  | `SAVE "tpi:say HELLO"`, `SAVE "tpi:say"` to stop |
| A greeting at switch-on |  | `SAVE "tpi:greet HELLO"`, `SAVE "tpi:greet off"` |
<!-- /v3 -->

---

# Appendix D: Settings, `config.ini` and TPMODE

<!-- keywords: config.ini · TPMODE -->

## D.1 config.ini

<!-- v2 -->
The TS-Pico keeps a few settings in a file called `config.ini` in the Pico's own memory (not on
<!-- /v2 -->
<!-- v3 -->
The TS-Pico keeps a few settings in a file called `config.ini` in the card's own memory (not on
<!-- /v3 -->
the SD card). It's a single line of text:

<!-- v2 -->
```text
{"LOG_LEVEL": 2, "FW_VERSION": "2.5.8", "DCK_SLOT": 0, "DOCK_CART": false, "ZX_TAPE_COMPAT": false, "ROM_SM": 10, "ROM_VERSION": "2.5", "ROM_SLOT": 1, "VERBOSE": false, "TELEMETRY": false, "LED_BRIGHTNESS": 5, "AUTOMOUNT": "", "PRINTER_AUTOLF": false, "PRINTER_AUTOPG": false, "PRINTER_SIZE": [80, 72], "PRINTER_STYLE": "zmakebas", "PRINTER_BMP": [512, 384]}
```

The file can hold more settings than these; the TS-Pico 2.x doesn't use them.
<!-- /v2 -->
<!-- v3 -->
```text
{"LOG_LEVEL": 2, "FW_VERSION": "2.5.8", "DCK_SLOT": 0, "DOCK_CART": false, "ZX_TAPE_COMPAT": false, "ROM_SM": 10, "ROM_VERSION": "2.5", "ROM_SLOT": 1, "VERBOSE": false, "TELEMETRY": false, "LED_BRIGHTNESS": 5, "MODEM_MODE": "2050", "MODEM_BAUD": 300, "MODEM_IDLE_MIN": 10, "SPEECH_VOLUME": 35, "SPEECH_RATE": 100, "SPEECH_PORTS": true, "SPEECH_GREETING": "", "AUTOMOUNT": "", "KEMPSTON": true, "PRINTER_AUTOLF": false, "PRINTER_AUTOPG": false, "PRINTER_SIZE": [80, 72], "PRINTER_STYLE": "zmakebas", "PRINTER_BMP": [512, 384]}
```
<!-- /v3 -->

| Setting | Meaning | Normally |
|---|---|---|
| `VERBOSE` | Messages on at switch-on | `false` |
| `LOG_LEVEL` | How much goes in the log, 0-4 | `2` |
| `DCK_SLOT` | The DOCK slot at switch-on | `0` |
| `DOCK_CART` | The dock is a cartridge in the 2068's own dock slot (8.3); `tpi:dock CODE 0,3` sets it | `false` |
| `ROM_SLOT` | The BOOT slot. Anything but 1 is used for one start, then set back to 1 | `1` |
<!-- v2 -->
| `ROM_SM` | Whether BOOT and DOCK use Flash or RAM | `10` (both Flash) |
<!-- /v2 -->
<!-- v3 -->
| `ROM_SM` | Whether BOOT and DOCK use Flash, RAM or the SD card | `10` (both Flash) |
<!-- /v3 -->
| `ZX_TAPE_COMPAT` | Spectrum mode uses the compatible loader | `false` |
| `ROM_VERSION`, `FW_VERSION` | Version information read by the updater; `tpi:info` shows `FW_VERSION`, and the ROM's own version | `"2.5"`, `"2.5.8"` |
| `TELEMETRY` | Detailed trace messages over the USB cable, for developers | `false` |
| `AUTOMOUNT` | The TAP mounted at switch-on, so `LOAD ""` loads it (3.8); `""` is none | `""` |
| `PRINTER_AUTOLF` | The virtual printer ends lines with CR+LF from switch-on, as `tpi:autolf` (7.3) | `false` |
| `PRINTER_AUTOPG` | The virtual printer starts a new page every page length from switch-on, as `tpi:autopg` (7.3) | `false` |
| `PRINTER_SIZE` | The virtual printer's columns and lines per page at switch-on, as `tpi:prnsz` (7.3) | `[80, 72]` |
| `PRINTER_STYLE` | How the virtual printer writes text: `"zmakebas"` or `"plain"`; `tpi:prnstyle` sets it (7.3) | `"zmakebas"` |
| `PRINTER_BMP` | The size of COPY pictures at switch-on, as `tpi:bmp` (7.3) | `[512, 384]` |
| `LED_BRIGHTNESS` | How bright the LED is, 1-100 (%) | `5` |
<!-- v3 -->
| `MODEM_MODE` | The modem: `"2050"`, `"hayes"` or `"off"` (Appendix F) | `"2050"` |
| `MODEM_BAUD` | How fast the modem passes received text to programs; 0 is as fast as they read | `300` |
| `MODEM_IDLE_MIN` | Minutes unused before the modem's WiFi part switches off | `10` |
| `SPEECH_VOLUME` | How loud the speech is, 0-100 (%) | `35` |
| `SPEECH_RATE` | The speech's speed, 50-150 (%); its pitch moves with it | `100` |
| `SPEECH_PORTS` | Programs can speak through ports 17 and 37 (Appendix G) | `true` |
| `SPEECH_GREETING` | What the card says at switch-on (G.9); `""` is nothing | `""` |
| `KEMPSTON` | The joystick socket answers port 31 as a Kempston joystick (9.4) | `true` |
<!-- /v3 -->

**Which commands change this file.** A command that chooses what happens at switch-on saves
its choice here: `tpi:boot` (for one start), `tpi:dock CODE 0,3`, `tpi:automount` and `tpi:prnstyle`.
<!-- v3 -->
So do `tpi:modem` (the mode) and `tpi:greet`.
<!-- /v3 -->
Everyday settings don't: `tpi:verbose`, `tpi:loglevel`, the DOCK slot from `tpi:dock`, and the
printer's `tpi:prnsz`, `tpi:bmp`, `tpi:autolf` and `tpi:autopg` last until the TS-Pico is
switched off. This file decides what they start as.

<!-- v2 -->
You'd normally leave this file alone. To change it, connect the Pico to a computer and use a
<!-- /v2 -->
<!-- v3 -->
You'd normally leave this file alone. To change it, connect the card to a computer and use a
<!-- /v3 -->
program such as Thonny. If the file is missing or unreadable, the TS-Pico uses the values above.

## D.2 TPMODE

The 2068's ROM keeps the TS-Pico's two switches in one byte of memory, `PEEK 24027`:

| Bit | Value | Meaning when set |
|---|---|---|
| 1 | 2 | LOAD and SAVE use the TS-Pico (`tpi:sdcard`); clear means cassette (`tpi:tape`) |
| 0 | 1 | Printing goes to the TS-Pico (`tpi:picopt`); clear means the TS 2040 (`tpi:ts2040`) |

So `PRINT PEEK 24027` gives 2 at switch-on, 3 after `tpi:picopt`, and 1 if you then use
`tpi:tape`: each command changes only its own switch. (ROM 1.1 gives 0 there: its `tpi:tape`
turned the printer switch off as well.)

---

# Appendix E: The TS-Pico Team

The TS-Pico began in 2021, when **Ricardo Calcagno** of Argentina, stuck at home during COVID,
decided to learn MicroPython on the new Raspberry Pi Pico. His friend **Gustavo Pane** had
developed the "tpi" system back in 1985, and adapted it for the TS-Pico. Ricardo
contacted **David Anderson**, who hosted international Zoom meetings for Timex Sinclair fans
and introduced Ricardo to **Tim H** of New Zealand and **Jeff Burrell** of the United States,
who designed the hardware. **Ryan Gray** joined the team to work on the firmware: he added the
TS-Pico Commander, the help files and the test programs, and contributes to the MicroPython source.
**Joe Vandezande** designed the 3D-printed enclosures for the TS-Pico, the PicoVideo and the
expansion bus board, and helps with testing and troubleshooting.

Thanks to **Paul Anderson**, **David Green**, **François Lanciault** and **Adam Trionfo** for beta testing.

Special thanks to the people of Timex Computer Corporation; to Johan "Dr Beep" Koelman, whose
PC-ZX interface inspired the TS-Pico; to the members of the TS2068 list at groups.io and the
Zoom meetings; and to our families.

- Source code and releases: <https://github.com/timex-sinclair-projects/tspico-firmware-build>
- Board design: https://github.com/jburrell7/TSPICO
- Expansion bus: https://github.com/jburrell7/TS2068_Extender

<!-- v3 -->
---

<!-- keywords: modem · WiFi · MTERM · tpi:modem · tpi:net · tpi:wifi · archive -->

# Appendix F: The Modem

The v3 card has a WiFi modem. To the 2068 it looks like the **Timex TS2050**, the modem Timex
sold for the 2068 in 1984, so terminal programs written for the 2050, such as **MTERM**, work
unchanged. Instead of a telephone line it reaches hosts on the internet: the bulletin boards
that are still running, reached by telnet, or your own.

## F.1 How it works

The 2050 was a 300-baud modem. Programs drove it through ports 115 and 119, dialed by pulsing
the line, and watched for the carrier. The card answers those ports the same way. When a
program dials, the card looks the number up in the modem's **phonebook**, where you have
written the host it stands for, and connects. When the host hangs up, the program sees the
carrier drop, as it would have on the phone line.

The modem part is switched off until a program uses it. Starting a program like MTERM
switches it on, and it takes a few seconds to be ready, a little longer while it joins your
WiFi. What a program sends in the meantime waits on the card and goes as soon as the modem is
ready. It switches itself off again after ten minutes unused.

## F.2 Setting up WiFi and the phonebook

You do this once. The modem has a second mode, **Hayes mode**, in which a program talks to it
directly with "AT" commands, as with any modem of the 1990s. The SD card has a small program
for this, MODEMTST. Switch the modem to Hayes mode, then load it:

```basic
SAVE "tpi:modem hayes"
MOVE TO "test"
LOAD "tpi:modemtst.tap"
LOAD ""
RUN
```

It shows `Status 133`. Turn on **CAPS LOCK**; type each command and press **ENTER**:

1. `ATW"yournetwork,yourpassword"` joins your WiFi. The modem answers `OK` after a few seconds.
2. `AT&W` saves it. (The first time, the modem may print a line starting `[E]` before `OK`. That
   is harmless.)
3. `ATP"1234=bbs.example.com:23,MY BBS"` writes a phonebook entry: dialing **1234** reaches
   that host and port. Add as many as you like, each with its own number. `ATP` on its own lists
   them.
4. `ATI` shows the modem's state, including the WiFi network.

Then switch back:

```basic
SAVE "tpi:modem 2050"
```

You can also try a host in Hayes mode before giving it a number: `ATDT"bbs.example.com:23"`
connects, and the host's text appears.

## F.3 Dialing with MTERM

1. Load MTERM from the SD card and start it.
2. Use its dial command and enter a phonebook number, for example **1234**. MTERM dials it
   (you'll hear nothing: the card listens to the dialing), waits for the carrier and connects.
3. Many hosts wait for you before they say anything: press **ENTER**, or **ENTER** twice, as
   MTERM's own manual suggests.
4. To finish, hang up with MTERM's own command. If the host hangs up first, MTERM notices that
   the carrier has gone.

Received text arrives at the 2050's speed, about 30 characters a second, so MTERM keeps up.
`MODEM_BAUD` in `config.ini` changes that for programs that can take more (Appendix D).

## F.4 The `tpi:modem` command

| Type | What it does |
|---|---|
| `SAVE "tpi:modem"` | The modem's state |
| `SAVE "tpi:modem 2050"` | As a TS2050 (the normal mode) |
| `SAVE "tpi:modem hayes"` | AT commands, straight to the modem |
| `SAVE "tpi:modem off"` | Ports 115 and 119 not answered |
| `SAVE "tpi:modem flow on"` | Hayes mode: pause the modem when the card falls behind |
| `SAVE "tpi:modem flow off"` | Hayes mode: no pausing (the setting at switch-on) |

The state shows the mode, whether the WiFi part is on, the line and the calls made:

```
Modem: 2050 mode, ESP32 on
Line connected; 3 calls, 2 made
```

In Hayes mode the second line shows the flow control instead of the line: `Flow off; 3 calls,
2 made`. The mode is kept for the next start (`MODEM_MODE` in `config.ini`). Flow control is
for programs (F.6): it isn't kept, and any mode change turns it off.

## F.5 If it doesn't connect

- **Nothing happens when you dial.** Check the number is in the phonebook (`ATP` in Hayes mode).
  A number the phonebook doesn't know never connects.
- **It dials but doesn't connect.** Check the WiFi (`ATI` in Hayes mode), and that the host is
  up: try it with `ATDT"host:port"` in Hayes mode.
- **It connects but the screen stays empty.** Press **ENTER** once or twice.
- **A program that worked with a real 2050 doesn't see the modem.** Check `SAVE "tpi:modem"`
  says 2050 mode, not off.

## F.6 Writing your own programs

The modem is an Intel 8251 serial chip at port 115 (data) and 119 (status, mode and command),
as on the 2050. Status bit 0 means a character can be sent, bit 1 that one has arrived, and bit
7 is the carrier. In Hayes mode the carrier bit is always set and a program sends the modem AT
commands itself. The details, and what MTERM does, are in the developer notes,
`docs/ts2050-software-notes.md`, on the project's GitHub.

MODEMTST, the program in F.2, is a complete terminal in ten lines:

```basic
10 REM TS2050 8251 test terminal
20 FOR i=1 TO 3: OUT 119,0: NEXT i: OUT 119,64: OUT 119,79: OUT 119,55
30 PRINT "Status ";IN 119;" (133 = ready)"
40 LET k$=INKEY$: IF k$="" THEN GO TO 70
50 OUT 115,CODE k$
60 IF INKEY$<>"" THEN GO TO 60
70 LET s=IN 119: IF INT (s/2)-2*INT (s/4)=0 THEN GO TO 40
80 LET c=IN 115: IF c=13 THEN PRINT
90 IF c>31 AND c<128 THEN PRINT CHR$ c;
100 GO TO 40
```

Line 20 resets the 8251 and sets it up as MTERM does: three zeros and 64 reset it, mode 79 is
8 bits, no parity and one stop bit, and command 55 turns sending and receiving on. Lines 40 to
60 send a key you press. Line 70 tests status bit 1, and lines 80 and 90 print a character that
has arrived.

A program in Hayes mode that reads faster text than BASIC, such as a terminal at 64 columns,
can fall behind the modem. The card holds 16 KB; past that, characters are lost. Send the
modem `ATF1` (XON/XOFF flow control), then `SAVE "tpi:modem flow on"`, and dial with an X
after the D or DT, for example `ATDTX"bbs.example.com:23"`. The card then sends the modem XOFF
(character 19) when its store is half full, and XON (17) once the program has read it down.
The modem obeys them only on a call dialed with the X; on any other call it passes them on
to the host as data. On an X call the modem also takes any 19 or 17 the program sends as
XOFF or XON, so don't send binary data that contains them. `SAVE "tpi:modem flow off"` turns
it off again.

## F.7 Programs from the archive

The modem can also fetch programs. The Timex/Sinclair software archive keeps over two thousand
2068 programs on archive.org, every one tested to load, and `tpi:net` downloads them onto the
SD card. The modem has to be on your WiFi first (F.2, or `SAVE "tpi:wifi name,password"` if
the two fit in 22 characters).

Start with the list of categories:

```basic
SAVE "tpi:net"
```

```
Net: /TAP
001 ARCADE/ Arcade games (53)
002 COLLECT/ Collections and mag
003 DEMOS/ Demos (93)
...
```

Each line has a number. Open one with its number: a folder shows its own list, with the
programs in it.

```basic
SAVE "tpi:net 1"
```

```
Net: /TAP/ARCADE
001 alienbla L Alien Blaster
002 ambush   L Ambush
003 androids L Androids
...
```

A program's line shows its file name, a letter, and its title. Its number downloads it:

```basic
SAVE "tpi:net 2"
```

The letter says how it loads: **L** with `LOAD ""`, **R** with `LOAD ""` then `RUN`, **C** with
`LOAD "" CODE`. A big folder's list comes in two parts; the first ends with `tpi:net more`,
which shows the rest. `SAVE "tpi:net .."` goes back up.

Or search the whole archive by name or title:

```basic
SAVE "tpi:net find chess"
```

The first search downloads the archive's index to the card, which takes a few seconds more. If the download takes too long to search as well, the TS-Pico says `Archive index downloaded`: give the same command again, and it searches the copy on the card.

A downloaded program goes into the `NET` folder. Load it the usual way:

```basic
MOVE TO "/net"
LOAD "tpi:ambush.tap"
LOAD ""
```

If a file of that name is already there, the card asks before replacing it. Each download takes
5 to 15 seconds. A few programs, those over 48K, are too big to download this way: the card
says so before it starts.

## F.8 PicoTerm

PicoTerm is a terminal program written for this card's modem. It is on the SD card, in `TAP`:

```basic
LOAD "tpi:picoterm.tap"
LOAD ""
```

It starts by itself and switches the modem to Hayes mode. When it shows `Modem ready.`, what you
type goes to the modem. **BREAK** (**CAPS SHIFT** and **SPACE**) opens its menu, with the
phonebook, WiFi, settings and downloads; **Q** in the menu goes back to BASIC.

The modem stays in Hayes mode afterwards. Before you use MTERM again, type
`SAVE "tpi:modem 2050"`.

PicoTerm keeps its own phonebook, separate from the modem's (F.2). Its manual is at
<https://github.com/timex-sinclair-projects/PicoTerm>.

## F.9 Summary

1. The modem looks like a TS2050 to the 2068: MTERM and other 2050 programs work as they are.
2. Set up WiFi and the phonebook once, in Hayes mode, with `ATW`, `AT&W` and `ATP`.
3. Dial a phonebook number from the program; press **ENTER** if the host is quiet.
4. `SAVE "tpi:modem"` shows the state and sets the mode.
5. `SAVE "tpi:net"` lists the archive's programs; a number downloads one to `/TAP/NET`.
6. PicoTerm, on the SD card, is a terminal program for Hayes mode; **BREAK** opens its menu.

---

<!-- keywords: speech · tpi:say · SP0256 · allophones -->

# Appendix G: Speech

The v3 card talks. It has the voice of the **General Instrument SP0256-AL2**, the speech chip
in the Currah µSpeech and many 1980s speech kits, recreated from the chip's own ROM. Plug
headphones or an amplified speaker into the card's audio jack; the 2068's own sound comes out
there too.

## G.1 Saying something

```basic
SAVE "tpi:say HELLO, I AM YOUR TIMEX"
```

The card speaks while the 2068 carries on, so a program doesn't wait. A second `tpi:say`
waits its turn; `SAVE "tpi:say"` on its own stops at once.

Like any `tpi:` command (1.2), the whole name must fit in 31 characters, which leaves **23
characters** for what to say. Say longer text in pieces, one after another:

```basic
10 SAVE "tpi:say HELLO, I AM YOUR"
20 SAVE "tpi:say TIMEX SINCLAIR 2068."
```

A program can say a string the same way, keeping each piece to 23 characters:

```basic
10 LET A$="GAME OVER"
20 SAVE "tpi:say "+A$
```

A countdown, spoken as it's shown:

```basic
10 FOR i=10 TO 1 STEP -1
20 PRINT AT 10,15;i;" "
30 SAVE "tpi:say "+STR$ i
40 PAUSE 50
50 NEXT i
60 SAVE "tpi:say LIFT OFF!"
```

Numbers are spoken as words (`2068` is "two thousand and sixty eight"). A full stop, `!`, `?`
or `;` makes a long pause, a comma a shorter one. Text that ends in a word, with no punctuation,
runs straight on into the next `tpi:say`, so a sentence said in pieces sounds as it would in
one.

## G.2 Longer text: a stream, `v:`

A stream has no 23-character limit. Open one to the card's voice, and everything you `PRINT`
to it is spoken (Chapter 6):

```basic
10 OPEN #4,"v:"
20 PRINT #4;"HELLO, I AM YOUR TIMEX SINCLAIR 2068."
30 PRINT #4;"WHAT SHALL WE DO TODAY?"
40 CLOSE #4
```

Each line is said as soon as it's printed, and the 2068 carries on as it does after
`tpi:say`; a line waits its turn behind the one before. Anything `PRINT` can print goes:
`PRINT #4;"SCORE ";s` says the number, keywords are said by name, and allophones in square
brackets work as in `tpi:say`. A line that ends in `;` waits for the rest of it, or for
`CLOSE #4`. `TAB` and `AT` are left out.

The stream needs no SD card. Like any open stream it borrows 512 bytes until you close it, and
it can't be read: `INPUT #4` is **Q Parameter error**. `"v:"` takes nothing after the colon.

## G.3 When a word comes out wrong

The card turns spelling into sounds with a set of rules, which get about one word in ten
wrong. Two ways round it:

- **Spell it as it sounds**: `SAVE "tpi:say ZEEBRA"`.
- **Give the sounds themselves**, the chip's *allophones*, in square brackets (G.5):
  `SAVE "tpi:say [ZZ IY BB1 RR2 AX]"`. Brackets and words mix: `SAVE "tpi:say HELLO [PA4] THERE"`.

To fix a word for good, put it in a file called `speech.txt` in the card's own memory (with
Thonny), one word a line, with its sounds in the rules' codes (G.6):

```text
# my words
SPECTRUM = spEHktrAXm
ZEBRA = zIYbrAX
```

The card reads it when it starts.

## G.4 Speed, pitch and volume

`SPEECH_VOLUME` (0-100, normally 35) and `SPEECH_RATE` (50-150, normally 100) in `config.ini`
(Appendix D). The chip's speed and pitch go together, as they did when its clock was changed:
80 gives a slower, deeper voice.

## G.5 The allophones

| | | | | | |
|---|---|---|---|---|---|
| `PA1` pause 10 ms | `PA2` pause 30 ms | `PA3` pause 50 ms | `PA4` pause 100 ms | `PA5` pause 200 ms | `OY` b**oy** |
| `AY` sk**y** | `EH` **e**nd | `KK3` **c**omb | `PP` **p**ow | `JH` do**dg**e | `NN1` thi**n** |
| `IH` s**i**t | `TT2` **t**o | `RR1` **r**ural | `AX` s**u**cceed | `MM` **m**ilk | `TT1` par**t** |
| `DH1` **th**ey | `IY` s**ee** | `EY` b**ei**ge | `DD1` coul**d** | `UW1` t**o** | `AO` **au**ght |
| `AA` h**o**t | `YY2` **y**es | `AE` h**a**t | `HH1` **h**e | `BB1` **b**usiness | `TH` **th**in |
| `UH` b**oo**k | `UW2` f**oo**d | `AW` **ou**t | `DD2` **d**o | `GG3` wi**g** | `VV` **v**est |
| `GG1` **g**ot | `SH` **sh**ip | `ZH` a**z**ure | `RR2` b**r**ain | `FF` **f**ood | `KK2` s**k**y |
| `KK1` **c**an't | `ZZ` **z**oo | `NG` a**n**chor | `LL` **l**ake | `WW` **w**ool | `XR` rep**air** |
| `WH` **wh**ig | `YY1` **y**es | `CH` **ch**urch | `ER1` f**ir** | `ER2` f**ir** (longer) | `OW` b**eau** |
| `DH2` **th**ey | `SS` ve**s**t | `NN2` **n**o | `HH2` **h**oe | `OR` st**or**e | `AR` al**ar**m |
| `YR` cl**ear** | `GG2` **g**uest | `EL` sadd**le** | `BB2` **b**usiness | | |

Some sounds come in two or three versions for different places in a word: `TT2` at the start
of a word, `TT1` at the end or after S; `KK1` before E, I and A as in "cat", `KK3` before O and
U, `KK2` at the end; `DD2` at the start, `DD1` at the end. End a phrase with a pause (`PA4` or
`PA5`).

## G.6 The rules' sound codes, for `speech.txt`

Two letters in capitals: `IY` b**ee**t, `IH` b**i**t, `EY` g**a**te, `EH` g**e**t, `AE` f**a**t,
`AA` f**a**ther, `AO` l**aw**n, `OW` l**o**ne, `UH` f**u**ll, `UW` f**oo**l, `ER` m**ur**d**er**,
`AX` **a**bout, `AH` b**u**t, `AY` h**i**de, `AW` h**ow**, `OY` t**oy**, `TH` e**th**er, `DH`
ei**th**er, `SH` lea**sh**, `ZH` lei**s**ure, `HH` **h**ow, `NG` su**ng**, `CH` **ch**ar, `WH`
**wh**ere. One letter in small letters: `p` `t` `k` `b` `d` `g` `f` `v` `s` `z` `m` `n` `l` `w`
`y` `r` and `j` (**j**ar).

## G.7 Programs written for a speech board

The card answers the ports the Pico Speech Synth 2068 board uses (a Pico version of Wilf
Rigter's ZX Voice), so programs written for it speak through the card: `OUT 17,n` speaks allophone `n` (the numbers in G.5's
order, `PA1` = 0 to `BB2` = 63), and `IN 37` is 128 or more while the card is still busy. They
work in Spectrum mode too. Set `SPEECH_PORTS` to `false` if something else on your 2068 uses
those ports.

```basic
10 FOR I=1 TO 5: READ A
20 IF IN 37>=128 THEN GO TO 20
30 OUT 17,A: NEXT I
40 DATA 27,7,45,53,4: REM HH1 EH LL OW PA5
```

## G.8 Where the voice comes from

The SP0256-AL2's ROM is copyright Microchip Technology Inc., which retains the rights to the
algorithms and data it contains, and allows its distribution with this acknowledgment. The
chip is recreated by MAME's SP0256 emulation (Joseph Zbiciak and Tim Lindner, BSD-3-Clause
license). The spelling-to-sound rules are the US Naval Research Laboratory's (NRL Report
7948, 1976), as John A. Wasser coded them in 1985; both are public domain. The details are in
the `NOTICE` file on the project's GitHub.

## G.9 A greeting at switch-on

The card can say something each time the 2068 starts:

```basic
SAVE "tpi:greet HELLO DAVID"
```

You hear it at once, and from then on at every switch-on. It's said only when the 2068 starts
its own ROM: not after `tpi:boot` has picked another ROM for one start, and not with a
cartridge in the DOCK slot (Chapter 8). `SAVE "tpi:greet"` shows it, and
`SAVE "tpi:greet off"` stops it; there's no greeting until you set one. From BASIC it can be
21 characters (1.2); for a longer one, set `SPEECH_GREETING` in `config.ini`
(Appendix D).

## G.10 Summary

1. `SAVE "tpi:say TEXT"` speaks, while the 2068 carries on; `SAVE "tpi:say"` stops.
2. `OPEN #4,"v:"` then `PRINT #4` speaks text of any length, a line at a time.
3. Allophones in `[...]` say exactly what you want; `speech.txt` fixes words for good.
4. `SPEECH_VOLUME` and `SPEECH_RATE` in `config.ini` set the loudness and the speed.
5. Programs for the Pico Speech Synth 2068 board speak through ports 17 and 37.
6. `SAVE "tpi:greet TEXT"` makes the card say hello at switch-on.
<!-- /v3 -->
