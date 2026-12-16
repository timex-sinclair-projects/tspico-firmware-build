"""End-to-end host test of the upgrade UF2 -- CPython, no hardware.

Two halves of the real code, joined:

  * the Pico: src/upgrade/upgrade.py's serve() (the upgrade UF2's loop),
    with tspico_io's streaming, on load_ts_hosttest's fake time;
  * the 2068: first a Z80 that follows the ORIGINAL Spectrum ROM's LD-BYTES
    (to load the tape), then the real src/upgrade/updater.bin running in
    z80core, on updater_hosttest's model of the 2068's banking and the
    SST39SF040 flash chip.

The PIO between them has 4-deep FIFOs and auto-busy. The Z80 is patient: an
IN from an empty TX, or an OUT into a full RX, waits for the Pico instead of
going wrong -- updater_hosttest checks the Z80's own cadence, and the
hardware harness proved the Pico keeps up.

The payload is built fresh by tools/build-upgrade.py.

What it pins:
  * the tape reaches the Spectrum ROM whole, blocks in order, as the loader
    and the updater's CODE block (at 6000h);
  * the updater's 'I' stops the tape; its 'R's get the manifest's ROMs; the
    flash ends up with the TS-2068 ROM in slot 1 and ZX v4 in slot 0;
  * the web page's lines: waiting, tape, updater, status P/E/W/V... D;
  * a failure (P10 not fitted): X 2, the tape re-armed, LOAD "" works again;
  * the upgrade UF2 is self-contained: every TS / upgrade module that its
    frozen modules import is frozen too (src/upgrade/manifest.py) and staged
    by both workflows. The rest of this test imports the modules from the
    full source tree, so it can't see a module that is missing from the
    UF2 -- which is how #82's `from TS import native` in tspico_io shipped
    an upgrade UF2 that died with ImportError at boot.

Run:  python3 src/test/upgrade_hosttest.py
"""

import ast
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
REPO = os.path.dirname(SRC)
sys.path.insert(0, HERE)
from sync_io_hosttest import install_fakes, FakeTime            # noqa: E402
import load_ts_hosttest as L                                    # noqa: E402
import updater_hosttest as U                                    # noqa: E402
from z80core import Z80, Halted                                # noqa: E402

results = []


def check(cond, msg):
    results.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + msg)


class Done(Exception):
    pass


class Bus:
    """TS_IO_DUAL between the Pico code and a Z80 -- a script first, then
    z80core. Each FIFO call from the Pico side lets the Z80 run a little."""

    def __init__(self):
        self.tx, self.rx = [], []
        self.y = 0xFFFFFFFF
        self.script = None
        self.pending = None
        self.result = None
        self.cpu = None
        self.late = 0           # reads the Z80 makes as 00h after its first 'L'
        self.dry = 0
        self.hold = False       # an 'L' the Pico has not answered yet

    # ---- the Pico's side (the StateMachine API tspico_io uses) -----------
    def tx_fifo(self):
        self.pump()
        return len(self.tx)

    def rx_fifo(self):
        self.pump()
        return min(len(self.rx), 4)

    def get(self):
        for _ in range(1000000):
            if self.rx:
                return self.rx.pop(0)
            self.pump()
        raise AssertionError("get() on an RX FIFO that never filled")

    def put(self, b):
        if len(self.tx) >= 4:
            raise L.PutWouldBlock("put() into a full TX FIFO")
        self.tx.append(b & 0xFF)
        self.pump()

    def exec(self, s):
        t = s.replace(" ", "")
        if t == "mov(y,invert(null))":
            self.y = 0xFFFFFFFF
            self.hold = False
        elif t == "pull(noblock)":
            if self.tx:
                self.tx.pop(0)
        elif t != "mov(osr,null)":
            raise AssertionError("exec %r" % s)

    # ---- the Z80's side -----------------------------------------------------
    def z80_out(self, port, v):
        self.rx.append(v | (0x100 if port == 0x0F else 0))
        self.y = 0
        if port == 0x0E and v == 0x4C:
            self.hold = True
            if self.late:
                self.dry, self.late = self.late, 0  # the Pico is busy: see pump()

    def pump(self):
        while self.script is not None and self.dry and self.pending and self.pending[0] == "in":
            # The original ROM doesn't wait: while the Pico is away after the
            # 'L' it reads what is queued, then 00h from the empty FIFO.
            if self.tx:
                self._advance(self.tx.pop(0))
            else:
                self.dry -= 1
                self._advance(0)
        if self.script is not None:
            op = self.pending
            if op[0] == "out":
                if len(self.rx) < 4:
                    self.z80_out(op[1], op[2])
                    self._advance(None)
            elif op[0] == "in":
                # Not until the Pico has answered its 'L' (READY, the last
                # thing serve does for one): the ROM reads 0.94 ms after the
                # 'L' and the Pico is done in microseconds. When it is
                # slower, that is `late`, above.
                if self.tx and not self.hold:
                    self._advance(self.tx.pop(0))
            elif op[0] == "ready":             # ZX v3's WAIT_RDY: ~3.8 s, then Report R
                if self.y & 0x40:
                    self._advance(None)
                elif len(op) > 1 and op[1] <= 0:
                    raise Done("v3 timed out waiting for READY")
                else:
                    self.pending = ("ready", (op[1] if len(op) > 1 else 20000) - 1)
            elif op[0] == "idle":
                self.pending = ("idle", op[1] - 1) if op[1] > 1 else None
                if self.pending is None:
                    self._advance(None)
            return
        if self.cpu is None:
            return
        cpu = self.cpu
        for _ in range(40):
            if cpu.pc == U.BASIC_RET:
                raise Done("basic")
            op = cpu.read(cpu.pc)
            if op == 0xDB and cpu.read(cpu.pc + 1) == 0x0E and not self.tx:
                return                          # IN (0Eh) waits for the Pico
            if op == 0xD3 and cpu.read(cpu.pc + 1) in (0x0E, 0x0F) and len(self.rx) >= 4:
                return                          # OUT waits for room
            try:
                cpu.step()
            except Halted:
                raise Done("halt")

    def run(self, gen):
        self.script = gen
        self._advance(None)

    def _advance(self, v):
        try:
            self.pending = self.script.send(v)
        except StopIteration as e:
            self.result, self.script, self.pending = e.value, None, None


def ld_bytes(n, v3=False):
    """The original ROM's LD-BYTES: 'L', then flag + n + CRC, no handshake.
    ZX v3's waits for READY after the 'L'."""
    yield ("idle", 20)
    yield ("out", 0x0E, 0x4C)
    if v3:
        yield ("ready",)
    flag = yield ("in",)
    h, data = flag, bytearray()
    for _ in range(n):
        b = yield ("in",)
        h ^= b
        data.append(b)
    crc = yield ("in",)
    return flag, bytes(data), crc == h


def z80_load_updater(tape, v3=False):
    """LOAD "" of the updater tape: the loader (header + program), then its
    LOAD ""CODE (header + code). Lengths as the ROM would ask."""
    yield ("idle", 200)
    got = []
    o = 0
    while o < len(tape):
        n = tape[o] | tape[o + 1] << 8
        got.append((yield from ld_bytes(n - 2, v3)))
        o += n + 2
    return got


def rom_header(want, seen, limit):
    """The 1.1 ROM's LD-LOOK-H: LD-BYTES for 17 bytes, whatever the block is
    (its LD-BYTES never checks the flag, only the XOR), until a header with
    the right type. Any good header's name is printed (seen)."""
    while True:
        if seen[0] >= limit:
            return None
        seen[0] += 1
        _flag, hdr, ok = yield from ld_bytes(17)
        if not ok or hdr[0] > 3:            # CP 4 / JR NC: no such type, not printed
            continue
        seen.append(("Program: ", "Number array: ", "Character array: ", "Bytes: ")[hdr[0]]
                    + hdr[1:11].decode("latin-1").rstrip())
        if hdr[0] == want:
            return hdr


def z80_rom_load(limit=2000):
    """LOAD "" on the 1.1 ROM: a Program header, its block, then the loader's
    LOAD ""CODE: a Bytes header, its block. Returns (what it printed,
    [program ok, code]) -- or what it printed and None after limit header
    reads, the endless "Bytes: updater" seen on a 1.1 board (2026-12-08).
    What it printed starts with the number of header reads it made."""
    seen = [0]
    yield ("idle", 200)
    hdr = yield from rom_header(0, seen, limit)
    if hdr is None:
        return seen, None
    _f, prog, ok1 = yield from ld_bytes(hdr[11] | hdr[12] << 8)
    hdr = yield from rom_header(3, seen, limit)
    if hdr is None:
        return seen, None
    _f, code, ok2 = yield from ld_bytes(hdr[11] | hdr[12] << 8)
    return seen, [ok1, code if ok2 else None]


def attach_cpu(bus, code, flash_image, we=True):
    """The updater, loaded and started, on updater_hosttest's machine model."""
    flash = U.Flash(flash_image, we=we)
    ram = bytearray(0x10000)
    ram[0x6000:0x6000 + len(code)] = code
    st = {"hsr": 0x03}

    def chip(a):
        if st["hsr"] >> (a >> 13) & 1:
            return a
        return 0x8000 + a if a < 0x4000 else None

    def read(a):
        c = chip(a)
        return ram[a] if c is None else flash.read(c, cpu.t)

    def write(a, v):
        c = chip(a)
        if c is None:
            ram[a] = v
        else:
            flash.write(c, v, cpu.t)

    def port_in(port):
        p = port & 0xFF
        if p == 0x0F:
            return bus.y & 0xFF
        if p == 0x0E:
            return bus.tx.pop(0) if bus.tx else 0
        return 0xFF

    def port_out(port, v):
        p = port & 0xFF
        if p == 0xF4:
            st["hsr"] = v
        elif p in (0x0E, 0x0F):
            bus.z80_out(p, v)

    cpu = Z80(read, write, port_in, port_out)
    cpu.sp = 0xFF40
    cpu.push(U.BASIC_RET)
    cpu.pc = 0x6000
    bus.cpu = cpu
    return flash, st


def check_frozen_closure():
    """The upgrade UF2 has only what src/upgrade/manifest.py freezes. Every
    import of a TS.* / upgrade* module in those files must resolve to another
    frozen file, and CI must stage each frozen TS file (build.yml and
    release.yml copy them into ports/rp2/modules-upgrade/TS/)."""

    print("the upgrade UF2's frozen modules import only each other")
    import re
    man = open(os.path.join(SRC, "upgrade", "manifest.py")).read()
    files = re.findall(r'freeze\("\$\(PORT_DIR\)/modules-upgrade", "([^"]+)"\)', man)
    mods = {f[:-3].replace("/", ".").replace(".__init__", "") for f in files}
    ours = lambda m: m == "TS" or m.startswith("TS.") or m.startswith("upgrade")
    for f in files:
        if f == "upgrade_data.py":
            continue                                    # generated: data only
        path = os.path.join(SRC, f) if f.startswith("TS/") else os.path.join(SRC, "upgrade", f)
        tree = ast.parse(open(path).read())
        need = set()
        # Only imports that run when the module is imported: walk everything
        # except function bodies. A lazy import inside a function (tspico_io's
        # SAVE_TS does `from TS.tspico import TLM`) only runs if the upgrade
        # code calls that function, which it doesn't; the import that killed
        # the boot was a module-level one.
        todo = list(tree.body)
        nodes = []
        while todo:
            node = todo.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            nodes.append(node)
            todo.extend(ast.iter_child_nodes(node))
        for node in nodes:
            if isinstance(node, ast.Import):
                need |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                need.add(node.module)
                if node.module == "TS":                 # from TS import native
                    need |= {"TS." + a.name for a in node.names}
        missing = sorted(m for m in need if ours(m) and m not in mods)
        check(not missing, "%s: everything it imports is frozen (missing: %s)" % (f, missing or "none"))
    for wf in ("build.yml", "release.yml"):
        y = open(os.path.join(REPO, ".github", "workflows", wf)).read()
        line = [l for l in y.splitlines() if "modules-upgrade/TS/" in l and l.strip().startswith("cp ")]
        staged = set(re.findall(r"src/(TS/\w+\.py)", line[0])) if len(line) == 1 else set()
        want = {f for f in files if f.startswith("TS/")}
        check(staged == want, "%s stages exactly the frozen TS files (%s)" % (wf, sorted(staged ^ want) or "ok"))


def main():
    check_frozen_closure()
    install_fakes()
    sys.path.insert(0, SRC)
    sys.path.insert(0, os.path.join(SRC, "upgrade"))
    import TS.tspico_io as tio
    tio.time = FakeTime()
    import upgrade
    upgrade.time = tio.time

    tmp = tempfile.mkdtemp()
    subprocess.run([sys.executable, os.path.join(REPO, "tools", "build-upgrade.py"), tmp],
                   check=True, stdout=subprocess.DEVNULL)
    spec = importlib.util.spec_from_file_location("upgrade_data", os.path.join(tmp, "upgrade_data.py"))
    data = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(data)
    code = open(os.path.join(SRC, "upgrade", "updater.bin"), "rb").read()

    rom = lambda *p: open(os.path.join(REPO, *p), "rb").read()
    base = bytearray(bytes((i * 7 + 3) & 0xFF for i in range(0x80000)))
    base[0:0x8000] = rom("ROMs", "TSPICO-ZX48-V2.BIN") + bytes(0x4000)
    base[0x8000:0x10000] = rom("ROMs", "TSPICO-15w-home") + rom("ROMs", "TSPICO-15w-exrom")
    base = bytes(base)

    def session(we=True, v3=False):
        """LOAD "" the tape, then run the updater against serve()."""
        bus = Bus()
        box = {}

        def z80():
            got = yield from z80_load_updater(data.TAPE, v3)
            box["tape"] = got
            box["flash"], box["st"] = attach_cpu(bus, code, base, we=we)
            yield ("idle", 5)
            return got

        bus.run(z80())
        out = io.StringIO()
        end = None
        try:
            with contextlib.redirect_stdout(out):
                upgrade.serve(bus, data)
        except Done as e:
            end = str(e)
        lines = [json.loads(l[4:]) for l in out.getvalue().splitlines() if l.startswith("UPG ")]
        return end, box, lines, bus

    print("the SD card and data bit 2 (sd_free, sd_wait)")

    class Card:
        """A card on GPIO 2-4: MISO stays low until `need` clocks have come
        with CS at `level`; never, with need None, until it is taken out."""
        def __init__(self, need, level=1):
            self.need, self.level, self.csv, self.n, self.out = need, level, 1, 0, False
            self.clk = 0
        def cs(self, v=None):
            self.csv = v
        def sck(self, v=None):
            self.clk += v
            if v and self.csv == self.level:
                self.n += 1
        def mosi(self, v=None):
            pass
        def miso(self, v=None):
            return int(self.out or (self.need is not None and self.n >= self.need))
        def pins(self):
            return self.cs, self.sck, self.mosi, self.miso

    def sd(card, removed_after=None):
        naps = []
        def nap(ms):
            naps.append(ms)
            if removed_after is not None and len(naps) >= removed_after:
                card.out = True
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            got = upgrade.sd_wait(*card.pins(), nap)
        ev = [json.loads(l[4:]) for l in out.getvalue().splitlines() if l.startswith("UPG ")]
        return got, [e.get("state") for e in ev if e["event"] == "sdcard"], naps

    c = Card(0)
    got, ev, naps = sd(c)
    check(got == "clear" and ev == [] and c.clk == 0 and c.csv == 1,
          "a free line: no clocks, no report, CS left high (%s %s)" % (got, ev))
    c = Card(8)
    got, ev, naps = sd(c)
    check(got == "freed" and ev == ["freed"] and c.clk == 16,
          "a deselected card lets go after clocks with CS high (%s %s, %d clocks)" % (got, ev, c.clk))
    c = Card(520 * 8, level=0)
    got, ev, naps = sd(c)
    check(got == "freed" and ev == ["freed"] and c.csv == 1 and not naps,
          "a card inside a block lets go after the 520 FFh (%s %s)" % (got, ev))
    c = Card(None)
    got, ev, naps = sd(c, removed_after=3)
    check(got == "held" and ev == ["held"] * 3 + ["out"] and len(naps) == 3,
          "a card that won't let go: the page is asked each second until it is out (%s %s)" % (got, ev))

    print("a normal upgrade")
    end, box, lines, bus = session()
    tape = box.get("tape") or []
    check(len(tape) == 4 and all(ok for _, _, ok in tape) and tape[3][1] == code,
          "the Spectrum ROM got the tape: loader, then the updater's CODE block, CRCs right")
    fl = box["flash"]
    check(end == "halt" and bytes(fl.m[0x8000:0x10000]) == data.IMG1
          and bytes(fl.m[0:0x4000]) == data.IMG0,
          "slot 1 = the manifest's TS-2068 ROM, slot 0 = ZX v4 (%s)" % end)
    check(fl.m[0x4000:0x8000] == base[0x4000:0x8000] and fl.m[0x10000:] == base[0x10000:],
          "nothing else in the flash changed")
    ev = [l["event"] for l in lines]
    st = [(l["code"], l["arg"]) for l in lines if l["event"] == "status"]
    check(ev[:3] == ["waiting", "tape", "updater"] and st[0] == ("P", 1) and st[-1] == ("D", 0)
          and len([s for s in st if s[0] == "W"]) == 192,
          "web page lines: waiting, tape, updater, P 1 ... 192 W ... D (%s ...)" % ev[:4])

    print("a board that already has ZX v3/v4 in slot 0 (it waits for READY after 'L')")
    end, box, lines, bus = session(v3=True)
    tape = box.get("tape") or []
    check(len(tape) == 4 and all(ok for _, _, ok in tape) and end == "halt"
          and bytes(box["flash"].m[0x8000:0x10000]) == data.IMG1,
          "READY comes up after each 'L': the tape loads and the upgrade completes (%s)" % end)

    print("P10 not fitted")
    end, box, lines, bus = session(we=False)
    st = [(l["code"], l["arg"]) for l in lines if l["event"] == "status"]
    check(end == "basic" and st[-1] == ("X", 2) and bytes(box["flash"].m) == base,
          "X 2, back to BASIC, the flash unchanged (%s, %s)" % (end, st[-1:]))
    stream, starts = tio.TAPE_STREAM_OF(data.TAPE)
    check(bus.tx == list(stream[:4]), "the tape is re-armed for LOAD \"\" (TX %s)" % bus.tx)

    print("blocks by DMA, as on the Pico (v1.29: a byte loop ran the FIFO dry, 2026-10-06)")
    L.FakeDMA.made = []
    tio._DMA = L.FakeDMA
    try:
        end, box, lines, bus = session()
    finally:
        tio._DMA = None
    st = [(l["code"], l["arg"]) for l in lines if l["event"] == "status"]
    check(end == "halt" and bytes(box["flash"].m[0x8000:0x10000]) == data.IMG1
          and bytes(box["flash"].m[0:0x4000]) == data.IMG0 and st[-1] == ("D", 0),
          "the upgrade completes with every block sent by DMA (%s)" % end)
    check(len(L.FakeDMA.made) == 192,
          "one DMA channel per block, none for the short 'I'/'S' answers (%d)" % len(L.FakeDMA.made))

    print("the 1.1 ROM's own LOAD \"\" (header search reads 17 bytes from any block)")

    def rom_session(late, wrap_zeros=0):
        bus = Bus()
        bus.late = late
        box = {}
        real_arm = tio.ZX_ARM

        def arm_at_wrap(MQ, stream):
            # ZX_STREAM's own rewind, the whole tape read: on the board the
            # Z80 is mid-read and gets a few 00s before the tape is back.
            bus.dry = wrap_zeros
            bus.pump()
            bus.dry = 0
            return real_arm(MQ, stream)

        tio.ZX_ARM = arm_at_wrap

        def z80():
            box["load"] = yield from z80_rom_load()
            raise Done("loaded")
            yield

        bus.run(z80())
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                upgrade.serve(bus, data)
        except Done:
            pass
        except AssertionError:
            pass
        finally:
            tio.ZX_ARM = real_arm
        return box.get("load")

    seen, got = rom_session(0) or ([0], None)
    check(got is not None and got[0] and got[1] == code and seen == [2, "Program: tsupdate", "Bytes: updater"],
          "a Pico on time: two header reads, the loader, then the updater (%s)" % seen)
    # The board, 2026-12-09 (zx_update_serve_harness.py): the Pico was away
    # for the whole first header read (MQX encoding READY for the first time),
    # the Z80 read 4 bytes and 15 00s, and every read after it started
    # mid-block: 1, 7, 13 bytes in, round and round, "Bytes: updater" every
    # third pass and never "Program: tsupdate".
    # (Not 3 short: with this tape those 19 bytes happen to pass the ROM's
    # XOR, it prints a garbage "Program:" and the next block is Report R. No
    # ROM check can catch that; the LOAD "" after it is in step again.)
    for late, zeros in ((15, 3), (15, 0), (5, 3), (8, 2)):
        seen, got = rom_session(late, zeros) or ([0], None)
        check(got is not None and got[0] and got[1] == code and seen[0] <= 8,
              "the first read %d bytes short, %d 00s at each rewind: it loads within a pass (%d header reads: %s)"
              % (late, zeros, seen[0], ", ".join(seen[1:6]) or "nothing"))

    print("a word the Z80 sends mid-reply is handed back, not lost")

    def gives_up(n):
        for _ in range(n):
            yield ("in",)
        yield ("out", 0x0F, 0x52)           # 'R' again: it gave up on this block
        yield ("idle", 1000)

    for label, dma in (("by hand", None), ("by DMA", L.FakeDMA)):
        bus = Bus()
        bus.run(gives_up(6))
        tio._DMA = dma
        try:
            w = upgrade.reply(bus, bytes(257))
        finally:
            tio._DMA = None
        check(w == 0x152 and not bus.tx,
              "%s: reply() returns the 'R' (%r) and leaves TX empty (%d)" % (label, w, len(bus.tx)))

    ok = all(results)
    print("\n%s (%d checks)" % ("ALL PASS" if ok else "FAILURES", len(results)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
