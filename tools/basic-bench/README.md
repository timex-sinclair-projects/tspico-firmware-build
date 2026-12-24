# basic-bench: where 2068 BASIC spends its time

A profiler for the TS2068's BASIC, and the prototype behind
[docs/basic-acceleration-proposal.md](../../docs/basic-acceleration-proposal.md):
ROM stubs that hand work to the Pico, with a C model of the Pico answering.
It is an emulator only. It doesn't run the firmware, and nothing in it ships.

```bash
tools/basic-bench/build.sh           # needs a checkout of esp32-2068 ($ESP32_2068)
python3 tools/basic-bench/matrix.py  # every program, every variant
```

One program, with the calls and time of each ROM routine:

```bash
cd tools/basic-bench/build && : > none
V=3 FE=63 ./prof ../../../src/rom/TSPICO-25.ROM b/mandel.bin ../traps.txt none 90000
```

| Setting | Meaning |
|---|---|
| `V` | 0 stock (default); 2 math over ports 0Eh/0Fh; 3 the v3's RAM mirror and code window |
| `FE` | with `V=3`, add: 1 line search, 2 calculator operations, 4 variables, 8 expressions, 16 NEXT, 32 printed numbers. 64, with any `V`: the better Z80 loops |
| `LAT` | the Pico's delays in T-states: simple arithmetic, functions, expressions and NEXT, searches (`15,40,60,20`) |
| `DUMP`, `SHOT`, `LOG` | print the variables and a screen checksum; the screen as text; every calculator operation |

| File | What |
|---|---|
| `prof.c` | boots the ROM, puts a program in, types RUN, counts T-states between `OUT 123,1` and `OUT 123,2` |
| `pico.c` | the stubs and the Pico's side: calculator, expressions, variables, lines, NEXT |
| `traps.txt` | the HOME routines timed |
| `programs.py` | the benchmark programs, and `check`, many kinds of expression to compare results with |
| `census.c`, `census.py`, `census_report.py`, `contract.py` | the compatibility checks below |
| `fastrom.asm`, `fast.py` | faster Z80 versions of nine groups of ROM routines, and the script that times each one alone and all together |

```bash
python3 tools/basic-bench/fast.py            # every program, about 15 seconds
python3 tools/basic-bench/fast.py check bm3  # some
```

**Does it break anything?** `contract.py` calls each changed entry point on
both ROMs with random registers and memory and lists what is left different.
`census.py` loads and runs every tape of the archive (made by
`tools/sd-archive`), presses keys, and records where the tape's code enters
HOME, which ROM bytes it reads, and the reports it stops with.

```bash
R=../../ROMs   # wherever the stock 2068's ROM images are ($TS2068_ROMS)
python3 contract.py $R/GENUINE-2068-home.bin build/stockfast-126.bin   # half a minute
python3 census.py stock.json 1 3600                             # 70 seconds
python3 census.py fast.json 1 3600 $PWD/build/stockfast-126.bin
python3 census_report.py stock.json                             # who uses the changed bytes
python3 census_report.py stock.json fast.json                   # who ended differently
```

`fast.py` needs `sjasmplus`. It prints the variables of any program that
ends with different ones; only `power`, `sqr` and `ALL` should be listed. `safe` is
the set that broke nothing in the archive.

A file of lines like `name LINEADDR=250` in place of `none` asks "what if this
routine took that many T-states?".

The code of `fastrom.asm`, the `FE=64` loops, and the window when `FE` has no
2, sit in the character set, so some letters print wrong and `matrix.py`
reports those screens as different.
