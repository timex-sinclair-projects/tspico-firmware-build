<!-- v2 -->
# TS-Pico Quick Start Guide
<!-- /v2 -->
<!-- v3 -->
# TS-Pico v3 Quick Start Guide
<!-- /v3 -->

<!-- The first steps with the TS-Pico, from fitting it to loading a program: a subset of the
     User Manual (user-manual.md), printed as an eight-page booklet by tools/manual-pdf/make.sh.
     Each "##" section is one page of the booklet, and quick.py fails the build if one runs over,
     so keep each about the length it is. Each board has its own edition, six pages each, which
     describes that board only (the marker lines: tools/manual-variants.py). When the manual changes what a section says, change it
     here too. -->

<!-- v2 -->
## Welcome to the TS-Pico

The TS-Pico retires the cassette. It plugs into the Timex Sinclair 2068's expansion connector
and keeps your programs on a micro SD card, in the same **TAP** files that emulators use. A
`LOAD ""` that took minutes now takes a moment.

This guide takes you from the box to a running program: fitting the TS-Pico, switching on,
giving it commands, finding your way around the card, and loading. The **TS-Pico User Manual**
covers everything else: saving single files, streams, the virtual printer, ROM slots,
cartridges, ZX Spectrum mode and every command.

**You'll need:**

- your Timex Sinclair 2068 and its power supply;
- the TS-Pico board;
- an expansion bus board;
- a micro SD card. Your TS-Pico came with one, already set up.

![The Timex Sinclair 2068, seen from the front left](images/ts2068.svg)

> **Warning.** Switch the 2068 off before you connect or disconnect anything, and take out any
> cartridge in the 2068's cartridge slot.

## Fitting the TS-Pico

The TS-Pico goes into an expansion bus board: the bus board plugs into the expansion
connector at the back right of the 2068, and the TS-Pico into any of its slots.

![The 2068 with an expansion bus board behind it and the TS-Pico standing in the slot nearest the 2068](images/ts2068-bus-tspico.svg)

> **Warning.** Set the BUSISO bypass for the TS-Pico's slot, or the TS-Pico won't work. With jumpers, remove the jumper for the TS-Pico's slot; with switches, slide its
> BUSISO switch towards the 2068.

Both connectors are keyed, so they only go in one way. Expect a fair amount of resistance when
you press the board home. If you find yourself forcing it, stop and check that the key lines up
with the notch.

**The buttons.**

- **TS Reset** restarts the 2068. The TS-Pico keeps its state: the mounted file, the current
  folder and so on.
- **Pico Reset** restarts the Pico. Use it only as a last resort, and never while a file is
  being written.

**The P10 jumper** enables writing to the Flash chip. Keep it fitted.
<!-- /v2 -->
<!-- v3 -->
## Welcome to the TS-Pico v3

The TS-Pico v3 keeps your 2068's programs on a micro SD card, in the same **TAP** files that
emulators use. It also has WiFi, a voice and a joystick port.

**You'll need** your 2068 and its power supply, the TS-Pico v3 card and its micro SD card, which
came already set up, and an expansion bus board.

> **Warning.** Switch the 2068 off before you connect or disconnect anything, and take out any
> cartridge in the 2068's cartridge slot.

**Fitting it.** The bus board plugs into the expansion connector at the back right of the 2068,
and the TS-Pico into any of its slots.

![An expansion bus board: the long connector at the front goes into the 2068, and cards go into its four slots](images/bus-expansion.svg)

Both connectors are keyed, so they only go in one way. Expect a fair amount of resistance. If you
find yourself forcing it, stop and check that the key lines up with the notch. There are no
jumpers to set on the card.

**The buttons.** **TS Reset** restarts the 2068; the TS-Pico keeps the mounted file and the
current folder. **RUN** restarts the card itself: use it only as a last resort, and never while a
file is being written.
<!-- /v3 -->

## The SD card and switching on

Your card came ready to use. To set up a new one, format it **FAT32** on your computer (cards
up to 16GB work), and copy your `.tap` files into a folder called **`TAP`** at the top of the
card, or into folders inside it. `TAP` is the TS-Pico's top folder; it makes one on a card that
doesn't have it. Keep each folder to about 100 files: `CAT` shows them about 20 at a time.

<!-- v2 -->
The card goes into the slot at the upper right corner of the board, contacts first, and
clicks into place.
<!-- /v2 -->
<!-- v3 -->
The card goes into the socket on the card's left edge, contacts first, and clicks into place.
<!-- /v3 -->

1. Switch the 2068 on.

   You should see the usual copyright lines and the TS-Pico's own line, for example
   `2026 TS-Pico ROM v2.5`.
2. Press **ENTER**, type `CAT` and press **ENTER**.

   You should see a listing of your `TAP` folder, even if it's empty:

   ```
   Path:/TAP
   SD: 7.4 GB; free: 7.2 GB
   File Name                   Size
   --------------------------------
   <GAMES>                      0 B
   000 frogger.tap            12 kB
   ```

Your TS-Pico is working. **The LED** tells you what it's doing:

| What you see | What it means |
|---|---|
| A short flash every couple of seconds | Idle, waiting for a command |
| Steady on | Busy with a command, a SAVE or a listing |
| Flickering | Copying a file you've just mounted |
| Two short flashes every couple of seconds | No SD card |

**No SD card?** Push the card back in and type the command again. If it still isn't found,
<!-- v2 -->
switch the 2068 off, unplug the Pico's USB cable if it's connected, and switch on again.
<!-- /v2 -->
<!-- v3 -->
switch the 2068 off, unplug the card's USB cable if it's connected, and switch on again.
<!-- /v3 -->

## Giving commands

**Use the 2068's own keywords** where there is one: LOAD and SAVE, and `CAT`, `MOVE TO`,
COPY, MOVE, ERASE and FORMAT for files and folders. Everything else is a `tpi:`
name:

- **Commands use SAVE.** `SAVE "tpi:info"` shows the TS-Pico's status; nothing is saved.
- **LOAD "tpi:..." mounts a file**: `LOAD "tpi:frogger.tap"` makes it the "tape" that
  `LOAD ""` reads from. There's no keyword for mounting by name.
<!-- v2 -->
- **Anything after a space is the argument.** Upper or lower case doesn't matter.
<!-- /v2 -->
<!-- v3 -->
- **Anything after a space is the argument.** Upper or lower case matters only for WiFi.
<!-- /v3 -->
- **The whole name, `tpi:` included, must fit in 31 characters.**
- **Some commands take two numbers**, written like a block of code: `SAVE "tpi:log" CODE 0,500`.

**Quiet or chatty.** Out of the box, commands work quietly: you see only the report. While
you're learning, turn on the messages, which tell you what a command did and why one failed:

```basic
SAVE "tpi:verbose on"
```

`SAVE "tpi:verbose off"` turns them off again.

**The reports you'll see** at the bottom of the screen:

| Report | What it usually means |
|---|---|
| **0 OK** | Done |
| **F Invalid file name** | The file or folder isn't there, or the name isn't allowed |
| **Q Parameter error** | Can't be done right now (file in use, wrong type…) |
| **A Invalid argument** | A `CODE a,b` the command doesn't accept |
| **C Nonsense in BASIC** | An unknown `tpi:` command, or a name over 31 characters |
| **R Tape loading error** | A LOAD found nothing matching, or a damaged TAP |
<!-- v2 -->
| **J Invalid I/O device** | The TS-Pico didn't answer |
<!-- /v2 -->
<!-- v3 -->
| **J Invalid I/O device** | The TS-Pico didn't answer, or a WiFi problem |
<!-- /v3 -->
| **T TS-Pico reset, try again** | The TS-Pico gave up on a transfer. Try again |

## Finding your way around

**Seeing what's there.** `CAT` lists the *current folder*: folders first, in angle brackets,
then files. Each file you can mount gets a three-digit **index number**. If the listing is
longer than the screen, you'll see `Scroll? (Y/n)`: press **Y** or **ENTER** for more, or
**N** to stop.

```basic
CAT            : REM this folder
CAT "games"    : REM another
CAT "*.tap"    : REM TAP files
CAT "games/b*" : REM games, b...
```

`*` matches any run of characters and `?` exactly one.

**Moving between folders.** `MOVE TO "games"` goes into a folder, and the first line of `CAT`
tells you where you are. A few special names help:

| Name | Takes you to |
|---|---|
| `..` | The folder above |
| `/` | The top, the card's `TAP` folder |
| `-` | The folder you were in before |
| `games/arcade` | A folder inside a folder |

`MOVE TO "-"` takes you back to where you were.

**Picking from a list.** `MOVE TO ""` shows the folders here as a numbered menu. Press a digit **0**-**9**, or **Q W E R T Y** for items 10 to 15, to go into one;
**N** quits.

**Files and folders.** `FORMAT "tools/"` makes a folder. `COPY "a" TO "b"` copies a file,
`MOVE "a" TO "b"` renames it, and `ERASE "a"` deletes it, without asking.

## Loading programs

A TAP file is a recording of a cassette. To use one, you **mount** it, as you'd put a
cassette in the player. Mounting looks in the current folder, so go there first.

1. Type `LOAD "tpi:frogger.tap"` and press **ENTER**. (Use the name of one of yours.)

   You should see **0 OK**, after the LED flickers. `LOAD "tpi:00"` mounts by index number
   instead: type at least two digits.
2. Type `LOAD ""` and press **ENTER**.

   You should see the first program load, as from a tape. A program saved with `LINE`
   starts by itself.

Now every `LOAD` reads the mounted file, as it would a tape: `LOAD "name"`, `LOAD "" CODE`,
`LOAD "" SCREEN$`, `VERIFY ""` and `MERGE ""`. When a LOAD finds nothing matching, you get
**R Tape loading error** instead of an endless wait. `CAT ">"` shows the programs in the
mounted file, and `SAVE "tpi:close"` ejects it.

**With nothing mounted**, `LOAD ""` loads the TS-Pico's menu: **P** picks a file from any folder
and loads it, **F** starts the TS-Pico Commander file manager, **Z** switches to ZX Spectrum
mode, and **H** shows the help.

**Saving.** `SAVE "mygame"` writes `mygame.tap` in the current folder. Press **ENTER** at
`Start tape, then press any key.`; it replaces a file of the same name without asking.

<!-- v2 -->
**Where next?** The **TS-Pico User Manual** has the rest: `SAVE "tpi:help"` and
`SAVE "tpi:info"` on the 2068, and the manual and the Quick Reference Guide on the website.
<!-- /v2 -->
<!-- v3 -->
## WiFi, speech and a joystick

**Joining your WiFi.** You do this once. Capitals matter in both the name and the password:

```basic
SAVE "tpi:wifi name,password"
```

`SAVE "tpi:wifi"` then shows `WiFi: on` and an address. The card uses 2.4 GHz WiFi. If the name
and password come to more than 22 characters, see the User Manual, F.2.

**Downloading a program.** The Timex/Sinclair archive has over two thousand for the 2068.

1. Type `SAVE "tpi:net find chess"` and press **ENTER**.

   You should see a numbered list, with each program's file name and title.
2. Type `SAVE "tpi:net 2"` and press **ENTER**, with the number you want.

   You should see **0 OK** after 5 to 15 seconds. The program is in the `NET` folder.
3. Type `MOVE TO "/net"`, then mount and load it as on the page before, with `.tap` after its
   file name.

`SAVE "tpi:net"` on its own lists the archive's categories.

**Making it talk.** Plug headphones or an amplified speaker into the audio jack:

```basic
SAVE "tpi:say HELLO"
```

It says up to 23 characters at a time. Longer text goes to a stream: `OPEN #4,"v:"`, then
`PRINT #4;"..."`, then `CLOSE #4`.

**A joystick.** The socket takes an Atari-style joystick. Choose **Kempston** in a Spectrum
game's controls menu.

**A modem.** Terminal programs for the Timex TS2050, such as MTERM, can call bulletin boards over
WiFi: User Manual, Appendix F.

**Where next?** `SAVE "tpi:help"` on the 2068, and the **TS-Pico User Manual** and the Quick
Reference card.
<!-- /v3 -->
