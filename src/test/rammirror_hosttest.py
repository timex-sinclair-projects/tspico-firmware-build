#!/usr/bin/env python3
"""The merge behind the v3 card's mirror of the 2068's RAM
(src/tsbus/rammirror.c), on the host.

Compiles rammirror.c and plays the DMA channels: a random run of memory
writes and OUTs goes into the three rings while rm_next, or rm_next_mem as
core 1's inner loop calls it, takes them out at random moments. Everything
must come out once, in the Z80's order, however the two sides interleave,
including an OUT whose stamp lands after its word and rings that wrap many
times. Then rm_is_ram's decode, over every address and bank setting that
matters.

Needs a C compiler (cc). Run:  python3 src/test/rammirror_hosttest.py
"""

import ctypes
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TSBUS = os.path.normpath(os.path.join(HERE, "..", "tsbus"))
MEM_N, IO_N, EMPTY = 1024, 64, 0xFFFFFFFF
NONE, MEM, IO = 0, 1, 2
FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


class Rm(ctypes.Structure):
    _fields_ = [("mem", ctypes.c_void_p), ("io", ctypes.c_void_p), ("stamp", ctypes.c_void_p),
                ("mem_tail", ctypes.c_uint32), ("io_tail", ctypes.c_uint32)]


def build(d):
    lib = os.path.join(d, "rammirror.so")
    shim = os.path.join(d, "shim.c")
    with open(shim, "w") as f:
        f.write('#include "rammirror.h"\n'
                "int is_ram(uint32_t a, uint32_t h, uint32_t o) { return rm_is_ram(a, h, o); }\n")
    subprocess.run(["cc", "-shared", "-fPIC", "-O2", "-Wall", "-Werror", "-I", TSBUS,
                    os.path.join(TSBUS, "rammirror.c"), shim, "-o", lib], check=True)
    so = ctypes.CDLL(lib)
    for f in (so.rm_next, so.rm_next_mem):
        f.argtypes = [ctypes.POINTER(Rm), ctypes.POINTER(ctypes.c_uint32)]
    so.rm_init.argtypes = [ctypes.POINTER(Rm)] + [ctypes.c_void_p] * 3
    return so


class Dma:
    """The rings and the three channels, one step at a time."""

    def __init__(self, so):
        self.so = so
        self.raw = ctypes.create_string_buffer(MEM_N * 4 * 2)      # aligned, as the ring needs
        base = (ctypes.addressof(self.raw) + MEM_N * 4 - 1) & ~(MEM_N * 4 - 1)
        self.base = base
        self.mem = (ctypes.c_uint32 * MEM_N).from_address(base)
        self.io = (ctypes.c_uint32 * IO_N)()
        self.stamp = (ctypes.c_uint32 * IO_N)()
        self.rm = Rm()
        so.rm_init(ctypes.byref(self.rm), base, ctypes.addressof(self.io), ctypes.addressof(self.stamp))
        self.m = self.i = 0
        self.pending = None             # an OUT whose stamp hasn't been written

    def write(self, w):
        assert self.mem[self.m % MEM_N] == EMPTY, "the test lapped the ring"
        self.mem[self.m % MEM_N] = w
        self.m += 1

    def out(self, w):
        assert self.stamp[self.i % IO_N] == 0
        self.io[self.i % IO_N] = w
        self.pending = self.i % IO_N
        self.i += 1

    def do_stamp(self):
        self.stamp[self.pending] = (self.base + 4 * (self.m % MEM_N)) & 0xFFFFFFFF
        self.pending = None

    def take(self, mem_only=False):
        w = ctypes.c_uint32()
        k = (self.so.rm_next_mem if mem_only else self.so.rm_next)(ctypes.byref(self.rm), ctypes.byref(w))
        return (k, w.value) if k else None


def play(so, rnd, n, p_out, p_take):
    d, sent, got = Dma(so), [], []

    def drain(p):
        while rnd.random() < p:
            g = d.take(rnd.random() < 0.5)
            if g:
                got.append(g)

    while len(sent) < n:
        if rnd.random() < p_out and d.i - d.rm.io_tail < IO_N:
            w = rnd.randrange(0x10000)
            sent.append((IO, w))
            d.out(w)
            drain(p_take)               # core 1 looks before the stamp is there
            d.do_stamp()
        elif d.m - d.rm.mem_tail < MEM_N:
            w = rnd.choice((0, 0xFFFFFF, rnd.randrange(1 << 24)))
            sent.append((MEM, w))
            d.write(w)
        drain(p_take)
    for _ in range(2 * (MEM_N + IO_N)):
        g = d.take()
        if g:
            got.append(g)
    return sent == got


def main():
    tmp = tempfile.mkdtemp(prefix="rammirror.")
    try:
        so = build(tmp)
        rnd = random.Random(528)
        check(Dma(so).take() is None, "empty rings: nothing")
        for p_out, p_take, what in ((0.01, 0.6, "core 1 keeping up"), (0.3, 0.6, "many OUTs"),
                                    (0.05, 0.3, "core 1 behind, rings nearly full"),
                                    (0.0, 0.5, "writes only"), (1.0, 0.6, "OUTs only")):
            check(all(play(so, rnd, 6000, p_out, p_take) for _ in range(8)),
                  "in order, none lost: " + what)
        d = Dma(so)
        d.write(1)
        d.out(2)
        d.do_stamp()
        d.write(3)
        check([d.take(True), d.take(True), d.take(), d.take(True)] == [(MEM, 1), None, (IO, 2), (MEM, 3)],
              "rm_next_mem stops at an OUT, not past it")
        ok = all(bool(so.is_ram(a, h, o)) == (a >= 0x4000 and not ((h | o) >> (a >> 13)) & 1)
                 for a in range(0, 0x10000, 0x7FF) for h in range(256) for o in (0, 1, 0x10, 0x84, 0xFF))
        check(ok, "rm_is_ram: 4000h up, not banked by HSR or a Megabank")
    finally:
        shutil.rmtree(tmp)
    print("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
