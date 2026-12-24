#!/usr/bin/env python3
"""The RAM mirror's hardware test (src/test/mirror/), rehearsed on the host.

Runs mirror.py, as it runs on the card, against a Z80 (z80core.py) in the two
test ROMs: storm.bin, and ROM 2.5 patched with hook.bin, whose BASIC program
mirror.py types in. The card is a model of tsbus.c's core 1 with the mirror
on, around the real rammirror.c. So this checks that the test itself works:
that its programs run, that a true mirror passes, and that the two failures it
is there to find don't: one lost write, and OUTs handled before the memory
writes that came first (core 1's order without the mirror).

What it can't show is what the test is for: whether the real card keeps up.

Needs a C compiler (cc). Run:  python3 src/test/mirror_hosttest.py [storm|basic]
"""

import contextlib
import ctypes
import io
import os
import shutil
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rammirror_hosttest as rmt                                    # noqa: E402
from z80core import Z80                                             # noqa: E402

MIRROR = os.path.join(HERE, "mirror")
ROM25 = os.path.normpath(os.path.join(HERE, "..", "rom", "TSPICO-25.ROM"))
FRAME = 58688                                                       # T-states
FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


class Card:
    """The 2068 and the card: tsbus, as mirror.py sees it."""
    HOME, EXROM, DOCK, RAM = 0, 1, 2, 3

    def __init__(self, so, lose=0, outs_first=False):
        self.so, self.lose, self.outs_first = so, lose, outs_first
        rom = open(ROM25, "rb").read()
        self.image = [bytearray(rom[:0x4000] * 4), bytearray(rom[0x4000:] * 4),
                      bytearray(b"\xFF" * 0x10000), bytearray(0x10000)]
        self.ram = bytearray(os.urandom(0x10000))
        self.on, self.held, self.stored = False, True, 0
        self.rx, self.tx, self.st = [], [], 0xFF
        self.frame = 0

    # ---- the 2068
    def bank(self, a):
        """None: HOME; else the slot the chunk is mapped to."""
        if not (self.hsr >> (a >> 13)) & 1:
            return None
        return self.EXROM if self.ff & 0x80 else self.DOCK

    def read_mem(self, a):
        s = self.bank(a)
        if s is not None:
            return self.image[s][a]
        return self.image[0][a] if a < 0x4000 else self.ram[a]

    def write_mem(self, a, v):
        v &= 0xFF
        if a >= 0x4000 and self.bank(a) is None:
            self.ram[a] = v
        self.writes += 1
        if self.on and self.writes != self.lose:
            self.dma.write(a << 8 | v)
            if self.dma.m - self.dma.rm.mem_tail > 900:
                self.core1()

    def out(self, port, v):
        port &= 0xFF
        if port == 0xF4:
            self.hsr = v
        elif port == 0xFF:
            self.ff = v
        elif port & 0xFE == 0x0E:
            self.st = 0
        if self.on:
            self.dma.out(port << 8 | v)
            if self.outs_first:             # the stamp says "now": before every write waiting
                self.dma.stamp[self.dma.pending] = \
                    (self.dma.base + 4 * (self.dma.rm.mem_tail % rmt.MEM_N)) & 0xFFFFFFFF
                self.dma.pending = None
            else:
                self.dma.do_stamp()
            if self.dma.i - self.dma.rm.io_tail > 40 or port & 0xFE == 0x0E:
                self.core1()
        elif port & 0xFE == 0x0E:
            self.rx.append((port & 1) << 8 | v)

    def inp(self, port):
        port &= 0xFF
        if port == 0x0F:
            return self.st
        if port == 0x0E:
            return self.tx.pop(0) if self.tx else 0
        if port in (0xF4, 0xFF):            # the SCLD's registers read back
            return self.hsr if port == 0xF4 else self.ff
        return 0xFF                         # no key pressed

    def core1(self):
        while True:
            g = self.dma.take()
            if g is None:
                return
            what, w = g
            if what == rmt.MEM:
                a = w >> 8
                if self.so.is_ram(a, self.sh_hsr, 0):
                    self.image[3][a] = w & 0xFF
                    self.stored += 1
            else:
                port, v = w >> 8, w & 0xFF
                if port == 0xF4:
                    self.sh_hsr = v
                elif port & 0xFE == 0x0E:
                    self.rx.append((port & 1) << 8 | v)

    def run(self, instructions):
        if self.held:
            return
        cpu, step = self.cpu, self.cpu.step
        for _ in range(instructions):
            if cpu.t >= self.frame:         # the frame interrupt, IM 1
                if cpu.iff:
                    self.frame = cpu.t + FRAME
                    cpu.iff = cpu.halted = False
                    cpu.push(cpu.pc)
                    cpu.pc = 0x38
                elif cpu.t > self.frame + 60:
                    self.frame += FRAME     # missed: interrupts were off
            if cpu.halted:
                cpu.t = max(cpu.t, self.frame)
                continue
            step() if self.image[0][cpu.pc & 0x3FFF] != 0x76 or cpu.pc > 0x3FFF else self.halt()

    def halt(self):
        self.cpu.halted = True
        self.cpu.pc += 1

    # ---- tsbus
    def hold(self, on):
        self.held = on
        if not on:
            self.hsr = self.ff = self.sh_hsr = self.writes = 0
            self.cpu = Z80(self.read_mem, self.write_mem, self.inp, self.out)
            self.frame = FRAME

    def load(self, slot, data):
        self.image[slot][:] = (bytes(data) * (0x10000 // len(data)))

    def read(self, slot, buf, off=0):
        buf[:] = self.image[slot][off:off + len(buf)]

    def mirror(self, *on):
        if on:
            assert self.held
            self.on = on[0]
            if self.on:
                self.dma, self.stored = rmt.Dma(self.so), 0
        return (self.on, self.stored, 0, False, 0)

    def MQ(self):
        return self

    # ---- MQ
    def rx_fifo(self):
        if not self.rx:
            self.run(3000)
        return len(self.rx)

    def get(self):
        while not self.rx:
            self.run(3000)
        return self.rx.pop(0)

    def put(self, v):
        self.tx.append(v)

    def tx_fifo(self):
        return len(self.tx)

    def exec(self, _):
        self.tx.pop(0)

    def status(self, v):
        self.st = v


def rehearse(so, parts, **kw):
    """Run mirror.py on a Card; (its verdict, what it printed)."""
    card = Card(so, **kw)
    # The clock mirror.py sees is the Z80's: sleeping runs it.
    clock = types.SimpleNamespace(
        ticks_ms=lambda: 0 if card.held else int(card.cpu.t / 3528),
        ticks_diff=lambda a, b: a - b, sleep_ms=lambda ms: card.run(ms * 3528 // 9))
    saved = {n: sys.modules.get(n) for n in ("tsbus", "time")}
    sys.modules["tsbus"], sys.modules["time"] = card, clock
    try:
        g = {"__name__": "mirror"}
        with open(os.path.join(MIRROR, "mirror.py")) as f:
            exec(compile(f.read(), "mirror.py", "exec"), g)
    finally:
        for n, m in saved.items():
            if m is None:
                del sys.modules[n]
            else:
                sys.modules[n] = m
    g["ROUNDS"] = g["RUNS"] = 1
    storm = open(os.path.join(MIRROR, "storm.bin"), "rb").read()
    hook = open(os.path.join(MIRROR, "hook.bin"), "rb").read()
    if "storm" not in parts:
        g["storm"] = lambda *a: None
    if "basic" not in parts:
        g["basic"] = lambda *a: False
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        ok = g["run"](storm + bytes(0x4000 - len(storm)), hook, (("rehearsal", lambda: card.run(3000)),))
    return ok, said.getvalue(), card


def main():
    parts = sys.argv[1:] or ["storm", "basic"]
    d = tempfile.mkdtemp(prefix="mirror.")
    try:
        so = rmt.build(d)
        if "storm" in parts:
            t = time.time()
            ok, said, card = rehearse(so, ("storm",))
            print(said, end="")
            check(ok and card.stored > 100000, "the storm: a true mirror passes (%.0f s)" % (time.time() - t))
            ok, said, _ = rehearse(so, ("storm",), lose=110000)
            check(not ok and "1 pages DIFFER" in said and "1 bytes differ" in said,
                  "the storm: one lost write is found and shown")
            ok, said, _ = rehearse(so, ("storm",), outs_first=True)
            check(not ok and "DIFFER" in said, "the storm: OUTs taken before earlier writes are found")
        if "basic" in parts:
            t = time.time()
            ok, said, card = rehearse(so, ("basic",))
            print(said, end="")
            check(ok and "skipped" not in said and card.stored > 50000,
                  "BASIC: the program is typed in, runs, and the mirror matches (%.0f s)" % (time.time() - t))
    finally:
        shutil.rmtree(d)
    print("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
