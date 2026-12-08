#!/usr/bin/env python3
"""A/B: the same ROM 2.5, ZEsarUX with the Megabank model on (MEGABANK=1) and
off (0). Each case is an immediate line bracketed by RANDOMIZE USR 60000 and
USR 60001 (two RETs); breakpoints there read the partial T-state counter.

    MEGABANK=0|1 ZESARUX=... python3 tools/emu/ab_speed.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["TSPICO_HOST"] = os.path.join(HERE, "megabank_host.py")
sys.path.insert(0, HERE)
import session as S  # noqa: E402

FOR, TO, NEXT, RAND, USR, PRINT, SAVE, LOAD, CODE, CLEAR, CAT = (
    0xEB, 0xCC, 0xF3, 0xF9, 0xC0, 0xF5, 0xF8, 0xEF, 0xAF, 0xFD, 0xCF)
OPENH, CLOSEH = 0xD3, 0xD4
A, B = 60000, 60001


def timed(s, *parts, timeout=60):
    s.cmd("enable-breakpoints")
    s.cmd("set-breakpoint 1 PC=%d" % A)
    s.cmd("set-breakpointaction 1 let var0=TSTATESP")
    s.cmd("set-breakpoint 2 PC=%d" % B)
    s.cmd("set-breakpointaction 2 let var1=TSTATESP")
    for i, pc in enumerate((0x6499, 0x651E, 0x654A, 0x13F8 + 0x5200)):
        s.cmd("set-breakpoint %d PC=%d" % (3 + i, pc))
        s.cmd("set-breakpointaction %d let var%d=var%d+1" % (3 + i, 3 + i, 3 + i))
        s.cmd("evaluate var%d" % (3 + i))
        s.cmd("set-breakpoint %d PC=%d" % (3 + i, pc))
    for i in range(4):
        s.cmd("let var%d=0" % (3 + i)) if False else None
    f0 = int.from_bytes(s.peek(23672, 3), "little")
    t = s.run(RAND, USR, "%d:" % A, *parts, ":", RAND, USR, "%d" % B, timeout=timeout)
    v0 = int(s.cmd("evaluate var0").split()[-1])
    v1 = int(s.cmd("evaluate var1").split()[-1])
    f1 = int.from_bytes(s.peek(23672, 3), "little")
    print("    frames counted %d, expected %.1f" % (f1 - f0, (v1 - v0) / 58800.0), flush=True)
    cnt = [s.cmd("evaluate var%d" % (3 + i)).split()[-1] for i in range(4)]
    print("    hits BANK_ENABLE, SAVE_STATUS, RESTORE_STATUS, CALL_BANK+: %s" % cnt, flush=True)
    s.cmd("disable-breakpoints")
    ok = "0 OK" in t
    return v1 - v0, ok, t.strip().splitlines()[-1] if t.strip() else ""


CASES = [
    ("FOR 1..500 (pure BASIC)", (FOR, "i=1", TO, "500:", NEXT, "i")),
    ("PRINT 100 chars to screen", (FOR, "i=1", TO, "100:", PRINT, '"x";:', NEXT, "i")),
    ("SAVE \"tpi:info\"", (SAVE, '"tpi:info"')),
    ("SAVE \"tpi:path\"", (SAVE, '"tpi:path"')),
    ("CAT (Pico SD)", (CAT,)),
    ("PRINT #5 to f:, 200 chars", (OPENH, '5,"f:p.txt","w":', FOR, "i=1", TO, "200:", PRINT, '#5;"x";:', NEXT, "i:", CLOSEH, "5")),
]


def main():
    mb = os.environ.get("MEGABANK", "0")
    with S.Session() as s:
        s.run(CLEAR, "59999")
        s.poke(A, bytes([0xC9, 0xC9]))
        print("MEGABANK=%s  PEEK MAXBNK=%d" % (mb, s.peek(0x5CBE, 1)[0]), flush=True)
        sel = [int(x) for x in os.environ.get("CASES", "0,1,2,3,4").split(",")]
        for name, parts in [CASES[i] for i in sel]:
            for rep in range(int(os.environ.get("REPS", "1"))):
                t, ok, last = timed(s, *parts)
                print("  %-30s %12d T  %8.1f ms  %s" % (name, t, t / 3.528e3, "" if ok else "!! " + last),
                      flush=True)


if __name__ == "__main__":
    main()
