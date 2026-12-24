# Making 2068 BASIC faster with the Pico (#528)

Status: study and prototype, 2026-12-24. Step 1, the RAM mirror, is written
(`tsbus.mirror`, off by default) and rehearsed on a Z80 model. The rest is a
prototype that runs in an emulator only. Nothing here has run on a card or a
2068.

## The short answer

- **The v3 card can make most BASIC programs 2 to 7 times faster**, and
  programs heavy in SIN, LN, SQR or `^` 10 to 50 times. The way to do it is
  to evaluate whole expressions on the Pico, not single calculator operations.
- **Jeff's RAM mirror is the key, and it is nearly free.** The v3's bus code
  already captures every memory write the 2068 makes and drops the ones that
  aren't for the dock. The image memory has 48K standing unused at exactly
  the right addresses.
- **The v2 board can speed up math functions, multiply and divide**, through
  ports 0Eh/0Fh, with no access to RAM. SIN goes from 45 ms to 0.1 ms.
  Programs without those functions gain about 0 to 30 %.
- **Two searches need no Pico at all.** GO TO, GO SUB and NEXT search the
  program from its first line, and every variable is looked up from the start
  of the variables. Better Z80 loops for these make a 345-line program 1.8
  times faster on either board.
- **Tighter ROM routines give 8 to 30 % more speed on their own**, in 310
  bytes, with the same results. All 2,541 archive tapes were run on them, and
  none broke. Another 80 bytes make SQR 8
  times and x^2 50 times faster. HOME has no free space for them today.

The recommended order is at [the end](#what-to-build-in-order).

## How it was measured

[`tools/basic-bench/`](../tools/basic-bench/README.md) runs ROM 2.5 in a
T-state-counting TS2068 (Fuse's Z80 core and the SCLD machine from
esp32-2068) and times BASIC programs. The stock times agree with the
published Spectrum results for the PCW benchmarks (BM1 4.6 s against 4.8,
BM3 21.4 against 21.1, BM7 82.9 against 80.7), so the profile can be trusted.

The accelerated versions aren't estimates from a formula. Real Z80 stubs are
patched into the ROM image, and a C model of the Pico answers them after a set
delay. Every program ended with the same variables as on the stock ROM, apart
from last digits where the Pico is the more accurate one: the stock ROM gives
100^2 as 10000.00001.

What the emulator can't show: whether the card keeps up on a real bus, and
the SCLD's exact memory contention.

## Where BASIC's time goes

Share of each program's run time in the stock ROM. The columns overlap: an
expression includes its variable lookups and arithmetic.

| Program | Expressions | Variable lookup | Line search | NEXT | Other |
|---|---|---|---|---|---|
| BM7: loops, GO SUB, an array | 36 % | 14 % | 5 % | 17 % | |
| BM7 after 300 REM lines and 41 variables | 23 % | 33 % | 50 % | 4 % | |
| Sieve of Eratosthenes | 35 % | 14 % | 7 % | 23 % | |
| Mandelbrot | 79 % | 28 % | | | |
| Plot a sine curve | 87 % | | | 4 % | SIN 67 % |
| Character game: PRINT AT, INKEY$ | 55 % | 14 % | | 6 % | |
| Print 150 lines of text | 8 % | | | 3 % | scrolling 53 %, printing numbers 20 % |
| CIRCLE and DRAW | 3 % | | | | CIRCLE 81 % |

What stands out:

- **Position matters more than arithmetic.** The same BM7 takes 83 s at the
  top of a program and 376 s after 300 lines and 41 variables. Each line
  passed costs 273 T-states, on every GO TO, GO SUB and NEXT.
- **The calculator's overhead rivals its math.** Reading and dispatching the
  calculator's codes (371Ah) takes 7 to 25 % of most programs.
- **SQR is SQR x = x^.5**, done as EXP (.5 × LN x): 120 ms each.
- **One scrolled line costs 57 ms.**

## What each operation costs

T-states, as measured; the 2068 runs 3,528 in a millisecond. The v2 and v3
figures include the stub, the wait and the result's trip back.

| Operation | Stock ROM | v2, over the ports | v3, with the mirror |
|---|---|---|---|
| Add, small whole numbers | 255 | not worth it | not worth it alone |
| Multiply | 5,000 | 406 | 157 |
| Divide | 7,600 | 417 | 156 |
| SIN | 157,000 | 328 | 181 |
| LN | 252,000 | 325 | 182 |
| `^` | 417,000 | 405 | 180 |
| SQR | 420,000 | 316 | 181 |
| A whole expression (BM7's average) | 6,200 | – | 280 |
| Find a line | 273 for each line passed | – | 100, any program |
| Look up a variable (Mandelbrot's average) | 2,600 | – | 165 |
| NEXT, before the line search | 10,100 | – | 252 |

## The results

Speed against the stock ROM. "v2" sends multiply, divide and the ten
functions over the ports. "v3 math only" sends those, plus floating-point add
and INT, through the mirror. "v3 full" evaluates numeric expressions, looks up
variables, finds lines, does NEXT and formats printed numbers.

| Program | Stock | Better Z80 loops | v2 | v2 + loops | v3 math only | v3 full |
|---|---|---|---|---|---|---|
| BM1: empty FOR loop | 4.6 s | 1.01× | 1.00× | 1.01× | 1.00× | **3.2×** |
| BM3: arithmetic | 21.4 s | 1.01× | 1.21× | 1.22× | 1.30× | **4.9×** |
| BM7 | 82.9 s | 1.04× | 1.05× | 1.10× | 1.07× | **2.5×** |
| BM7 in a big program | 376 s | 1.82× | 1.01× | 1.85× | 1.01× | **6.9×** |
| BM8, 100 loops: `^`, LN, SIN | 25.3 s | 1.00× | 13× | 13× | 13× | **37×** |
| Sieve | 14.4 s | 1.05× | 1.01× | 1.06× | 1.01× | **3.1×** |
| Mandelbrot | 45.6 s | 1.04× | 1.18× | 1.24× | 1.26× | **6.8×** |
| Sine curve | 17.0 s | 1.00× | 3.8× | 3.8× | 4.3× | **14.5×** |
| CIRCLE and DRAW | 5.7 s | 1.00× | 1.5× | 1.5× | 2.1× | **2.4×** |
| RND | 7.9 s | 1.00× | 1.3× | 1.3× | 1.7× | **10.9×** |
| SQR | 25.3 s | 1.00× | 17× | 17× | 17× | **52×** |
| Character game | 13.7 s | 1.02× | 1.00× | 1.03× | 1.01× | **2.3×** |
| Strings | 9.3 s | 1.01× | 1.06× | 1.06× | 1.08× | **1.8×** |
| Printed text | 13.9 s | 1.00× | 1.00× | 1.01× | 1.01× | **1.3×** |

**Replacing only the calculator is the smaller prize**, even with the mirror:
Mandelbrot gets 1.3×, against 6.8× when the whole expression goes to the Pico.

**The Pico's own speed hardly matters.** The model assumes 4 µs for simple
arithmetic, 11 µs for a function and 17 µs for an expression. With all delays
ten times longer, the Mandelbrot still runs 5.8× faster and BM8 31×.

## The v3 card

### Reading RAM: the mirror

- `mem_write` (PIO1) already pushes the address and data of every memory write
  to core 1. `core1_main` stores it if the chunk is mapped to the dock and
  drops it otherwise. The mirror is one more store.
- It needs no new memory. The image region holds four bytes for each address:
  HOME, EXROM, DOCK and one unused. HOME's own bytes from 4000h up are never
  served either, because the 2068's RAM answers there.
- It covers the stack, the system variables, the program and the calculator
  stack. The 16K the SCLD controls is no obstacle: the mirror copies RAM, it
  doesn't replace it.

What has to be right:

1. **No write may be lost.** Today a lost write outside the dock does no
   harm. The FIFO holds 8, and a run of PUSHes writes a byte every 1.6 µs. If
   core 1 is evaluating an expression when the frame interrupt arrives, the
   FIFO can fill. A DMA channel draining it into a ring would fix that.
2. **Only writes to HOME RAM count.** Writes to a banked chunk (HSR, or a
   Megabank page) go elsewhere. The bank shadow already says which is which.
3. **The mirror must know when it is stale.** If the Pico restarts while the
   2068 runs, it is empty. Keep the stock ROM code in force until the next
   2068 reset, whose memory test rewrites all of RAM.

### Asking, waiting and answering

One mechanism serves every routine:

```text
stub:    LD (3E00h+n),HL   ; a write to ROM: changes nothing, but the card sees it
         JP window
window:  JR window         ; the card changes this to JR +0 when the answer is in
         ...               ; Z80 code the card has just written, for example:
         LD HL,result / LD (address),HL
         RET
```

- **The question** is a write to an address in ROM. It carries the routine's
  number and HL, in 16 T-states, and arrives in order behind every RAM write
  before it.
- **The answer is code.** The card serves the ROM from its own memory, so it
  can write the instructions that store the result. That costs 13 T-states a
  byte, with no loop and no port.
- **"No" is easy.** If the Pico can't handle a case (a string, an FN, an
  error), the code it writes jumps into the stock routine. So the first
  version can be small, and the ROM still raises every error report itself.

### On watching for addresses

Jeff's idea of a watchlist of vectors works, with one difference: the card
can't decide during a read. The byte is on the bus about 124 ns after the
strobe, by DMA, with no CPU involved. So the watchlist becomes a patch table.
When the firmware loads a ROM it recognizes, it writes the stubs into its
image. **The ROM file stays the same**, v2 and v3 still share it, and one
`config.ini` setting can turn the feature off.

### Moving the 2068's RAM to the Pico isn't worth it

The card could serve 8000h–FFFFh as dock RAM and write results there itself.
But a result costs only about 70 T-states to store, and the system variables
are in the low 16K anyway.

## The v2 board

The v2's Pico can't see the 2068's memory writes, so there is no mirror.
What works is sending the operands. On the calculator stack they are ten
bytes in a row, with HL at the first:

```text
         LD A,op / OUT (0Eh),A
         OUTI × 10 (or × 5)
wait:    IN A,(0Fh) / AND A / JR Z,wait
         INI × 5
```

One shared routine of about 60 bytes, plus five at each entry, serves all
twelve operations. So for
your question about one routine or several: **one**, on both boards.

To settle first:

1. **It needs C in the v2 firmware.** The MicroPython dispatcher waits for a
   10-byte pre-header and takes milliseconds. The request needs a handler in
   C that looks at each word before the dispatcher. The v2 build has no C
   module yet; v3's is the model. This is the largest piece of work.
2. **The link must stay in step.** The idle link has a `01` staged in the TX
   FIFO, so the handler has to take it out and put it back.
3. **Old firmware with a new ROM would hang** at the first multiply, because
   the ROM and the firmware are updated separately. The stub needs a time
   limit and a report.
4. **HOME has no free space.** The functions' own code is the space:
   3ADFh–3C88h, 426 bytes. Using it means no fallback without the Pico. That
   is reasonable, since the 2068 only has this ROM when the Pico serves it.

**Sending the program to the Pico at RUN** isn't worth it. A Pico that finds
lines instantly makes the big BM7 2.0× faster. Better Z80 loops give 1.85×
with nothing to keep in step.

## Better Z80 loops, for both boards

- **FIND_L (16D6h)** calls two subroutines for each line. Written inline it
  takes about 110 T-states a line instead of 273.
- **The variable search (2CE8h)** calls RECLEN to step over each variable.
  Stepping over plain numbers directly halves the time.

These take about 75 bytes, which HOME doesn't have today. They fit in the
space the v2 math work frees. Without that, something else has to move to the
EXROM.

## Tighter ROM routines, for both boards

The entry points of the ROM's routines are well known, so the code behind
them can change as long as the address, the registers and the result stay.
[`fastrom.asm`](../tools/basic-bench/fastrom.asm) rewrites nine groups of
them, and `fast.py` times each one alone:

| Routine | What changes | New bytes | Gain |
|---|---|---|---|
| Next character (RST 18h, RST 20h). **Left out**, see below | no nested calls for an ordinary character | 24 | 0–4 % |
| Expression tables (at 285Ch, 2AE7h) | a letter, digit or end of expression skips the search | 30 | up to 17 % |
| Room on the calculator stack (3768h, 377Fh) | a quick test instead of the full sum, and LDI for LDIR | 66 | 1–7 % |
| Floating-point multiply (34C6h) | a byte of the multiplier at a time | 53 | up to 7 % |
| Whole-number multiply (3468h) | 8 passes, not 16, for a number under 256 | 23 | up to 1 % |
| Line and variable searches (16D6h, 2CE8h) | the loops above | 68 | up to 25 % |
| Scrolling (0962h) | LDI for LDIR | 70 | 12 % on text |
| `^` (its entry in the calculator's table) | x^2 to x^8 by multiplying | 40 | 86 % on BM8 |
| SQR (3C65h) | Newton's method, four rounds | 39 | 5.9× |

Together, against the stock ROM:

| Program | Safe set (310 bytes) | All nine (413 bytes) |
|---|---|---|
| BM1 | 1.08× | 1.09× |
| BM2, BM3, BM4, BM5, BM7 | 1.19–1.22× | 1.24–1.28× |
| BM7 in a big program | 1.30× | 1.30× |
| BM8 | 1.15× | 2.17× |
| Sieve | 1.20× | 1.24× |
| Mandelbrot | 1.22× | 1.27× |
| Sine curve | 1.16× | 1.17× |
| CIRCLE and DRAW | 1.10× | 1.24× |
| Character game | 1.17× | 1.23× |
| Printed text | 1.17× | 1.17× |
| Strings | 1.10× | 1.14× |
| SQR | 1.15× | 6.3× |

The safe set is all but the next-character change, `^` and SQR.

- **Without `^` and SQR, every program ended with the same variables**,
  digit for digit, the `check` program's mixed expressions included.
- **`^` and SQR come out more accurate.** SQR of a square is exact in every
  case tried, where the ROM is off by up to 1.3 parts in 10⁹. 100^2 is 10000,
  not 10000.00001.
- **One operation**: SQR goes from 120 ms to 15 ms, x^2 from 119 ms to 2.3 ms.
- **One behavior changes**: (-3)^2 gives 9. The ROM reports A, Invalid
  argument. No archive tape was seen to depend on it.
- **Space is the problem.** The new code sits in the character set for the
  test, so letters print wrong. EXROM has room (643 bytes at 2D7Ch, 333 at
  1D8Eh, 307 at 3ECDh), but crossing to it costs far more than these routines save,
  except perhaps for SQR. HOME needs about 310 bytes found or freed.
- **On a v3 with whole expressions on the Pico, most of this is moot.** It
  helps v2, and whatever the Pico hands back.

### What the archive says

`census.py` loads each of the 2,541 archive tapes in the emulator, runs it for
a minute of 2068 time with random keys, and records every place its machine
code enters HOME and every ROM byte it reads. Each tape ran on the stock ROM
and on the faster ones, and `contract.py` compared each routine's registers,
flags and memory on random inputs. A search of the tapes' bytes covered code
that didn't run.

- **Nothing jumps into the middle of a changed routine.** The byte matches
  are font data, and two Spectrum ROM images that run their own copy.
- **Some programs do call the entry points**: the line search (TSTK, the T/S 2068
  BASIC Toolkit, Supertools, REMIZE, ZEBU and others), the whole-number multiply
  (eight tapes) and SQR (GYPSY, Pix-FX, The Worx). The first two leave exactly
  what the ROM's do. SQR leaves other values in A, F, BC and the calculator's
  memory, as well as a better root.
- **It found a bug in the prototype.** With RAMTOP within 512 bytes of the
  calculator stack, the stack-room routine jumped into bytes it had itself
  overwritten. About 30 tapes stopped with 4 Out of memory. The benchmarks
  never got there. It is fixed, and those tapes run.
- **One change is out: the next-character one.** XMAS and XLIST, two copies of
  a Christmas card, decode their greeting by PEEKing the ROM from address 1 up,
  through RST 18h and RST 20h. The change is worth 5 % at most.
- **Other programs that read the changed bytes don't care**: disassemblers,
  and games that use the ROM as noise (Penetrator, Q*bert, Horace).
- Three tapes ended differently for another reason: the clock. The stock ROM
  does the same with a few T-states added to one routine.

What this can't show: menus the random keys never reached, 493 tapes that are
only code or data and were started at their load address, dock cartridges, and
anything that depends on where the new code ends up. Run it again on the final
ROM.

### Keeping the entry points honest

[OpenII](https://github.com/cshepherd/openii) is a clean-room ROM for the
Apple IIe. It isn't a speed project: it set out to be compatible and freely
licensed, and it mostly saves space. What is worth borrowing is how it guards
compatibility:

1. **A list of fixed addresses** (about 100, in one file) that the build
   enforces. Ours would name FIND_L, the calculator, the arithmetic and the
   system calls.
2. **A contract for each**: registers, flags and result, compared with the
   original ROM over many inputs. `contract.py` does this for the changed ones.
3. **A corpus of real programs**, which found jumps into the middle of
   routines that nobody had documented. Our archive tapes are that corpus, and
   `census.py` runs them.

Sinclair ROMs have been sped up before. The ["Shoulders of
Giants"](https://k1.spdns.de/Vintage/Sinclair/80/Sinclair%20ZX81/ROMs/zx81%20'shoulders%20of%20giants'%20rom%20source.html)
ZX81 ROM uses Newton's method for SQR and calls it three times faster, and
[OpenSE BASIC](https://community.linuxmint.com/software/view/opense-basic)
claims a faster floating-point library without giving figures.

## What else the Pico could take over

What is left in "v3 full", with rough potential. These are estimates, not
measurements.

| Next | Why | Potential |
|---|---|---|
| Array elements in LET, string expressions, INKEY$ and FN | the prototype hands these back to the ROM | BM7, games and string programs |
| CIRCLE and DRAW | 6 circles take 4.6 s. The Pico can compute every pixel, and the Z80 only stores bytes | large |
| Scrolling | a POP/PUSH copy needs no Pico and takes about half the time. With the mirror, the v3 can write only the bytes that change | 2× or more on text |
| Printing characters | the v3 can write the eight bytes of a character ready to store | up to about 3× |
| LOAD and SAVE (your comment on #528) | a byte takes 44–50 µs, a pace the Z80 keeps so that MicroPython loops could follow *(inferred)*. INIR takes 6 µs. DMA already feeds LOAD, so the bus part of a 48K LOAD could go from about 2.3 s to 0.3 s, on both boards. Reading the SD card is extra | separate from BASIC, and worth its own issue |

## Things that would bite

- **A number has two forms.** The ROM keeps whole numbers up to 65535 in a
  short form, and some code depends on which it gets. RND divides by 65536 by
  lowering the exponent; when the prototype answered in the short form, RND
  returned numbers in the tens of thousands. A single operation must return the form
  the ROM would have.
- **Results differ in the last digit.** SIN 100 is −0.5063656411. The stock
  ROM says −0.5063656482 and the Pico is right, but a program that compares
  the result exactly could notice.
- **Core 1 can't use flash.** The math library has to be in RAM, and
  `check-core1-ram.py` has to pass.
- **Games that count on BASIC's speed** will run faster. There should be an
  off switch.
- **Machine code that calls the ROM's math** gets the faster version too, as
  long as it goes through `RST 28h`. Direct calls that don't put the second
  number right after the first need a check.
- **ZX48 mode** uses another ROM. Leave it alone.

## What to build, in order

1. **v3: prove the mirror.** No ROM change. **Written; the hardware run is
   left.** `tsbus.mirror` keeps the copy, through DMA rings, and
   [`src/test/mirror/`](../src/test/mirror/mirror.py) compares it with RAM
   after a storm of PUSH, LDIR and BASIC, during speech, SD and flash work.
   If this fails, the rest of v3 does too.
2. **v3: one stub, FIND_L.** The smallest real use: it proves the question,
   the wait and the code window on hardware. It makes big programs 2× faster.
3. **v3: expressions, variables and NEXT.** This is most of the gain. The
   evaluator in `tools/basic-bench/pico.c` is a start.
4. **Both: the Z80 loops and the tighter routines**, once there is space in
   HOME. The archive tapes run on them; repeat that on the final ROM. The
   searches, the expression tables and the stack-room test give the most for
   their bytes.
5. **v2: the math functions.** The gain is real but narrow, and it needs a C
   module in the v2 firmware. Decide after 1–3.
6. **v3: strings, arrays, CIRCLE and DRAW, scrolling.**

Faster LOAD and SAVE doesn't depend on any of this.
