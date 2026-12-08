"""The direct crossing (xcross.asm) in the Z80 interpreter.

src/rom/TSPICO-25.ROM's EXROM reaches HOME through its bank-call dispatcher
(0F99h), which build-rom.py points at X_CALL instead of Timex's CALL_BANK,
and takes the frame interrupt at 0038h, which it points at X_INT. Both are
run here through the EXROM's own entry points, from RAM 6200h as the boot
leaves it and from the 64-column copy at F7C0h, on rom_bankapi_hosttest's
machine (the 2068's map, FFh bit 7, the board and its HSR rule).

    X_CALL  the same result as CALL_BANK for the same call, register for
            register and byte for byte: the test runs each call twice, the
            second time with the dispatcher's JPs put back to CALL_BANK
            the fast path when it should be taken (no CALL_BANK, no board
            register touched, nothing on the bank stack), and not otherwise
            FFh bit 7 clear in HOME only when no chunk is left off HOME
            the interrupt state: the caller's on the way in, the routine's
            on the way out, off across each switch
            the TS-Pico's late switch: with the card following F4h late, a
            chunk at a time, the routine starts in HOME, the return lands in
            the EXROM, and interrupts are off until the card has caught up
            a ceiling on the T-states of one crossing
    X_INT   the same RAM and registers as HOME's own interrupt routine
            (0038h), with and without a key down; the map as it was after
            the fast path with the EXROM in chunks 0-1 and chunk 2 HOME,
            Timex's way otherwise

Run:
    python3 src/test/rom_xcross_hosttest.py
"""

import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import rom_bankapi_hosttest as B                                 # noqa: E402
from rom_bankapi_hosttest import Machine, DONE, RELOC, w         # noqa: E402

CALL_BANK, SAVE_STATUS, BANK_SP = 0x65D0, 0x651E, 0x65CE
DISPATCH, INT38 = 0x0F99, 0x0038          # the EXROM's entries
CALL_HOME = 0x03DD                        # the module's thunk (JP MB_CALL_HOME)
SITE, TARGET = 0x2D00, 0x3FE0             # spare EXROM for a call site; a HOME routine
XP = ((0x128E, 0xFC, 0x04), (0x2C8C, 0xE9, 0xC3))   # address, HOME's byte, the EXROM's
T_CEILING = 1000                          # one crossing of a RET, T-states
TOP = 0x5F80                              # the machine stack (chunk 2)
results = []


def check(cond, msg):
    results.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + msg)


def jp_target(exrom, addr):
    return exrom[addr + 1] | exrom[addr + 2] << 8 if exrom[addr] == 0xC3 else None


# The call sites, as the EXROM has them. Both leave IX as it was.
def site_ffxx(chunks, target=TARGET, results_=0, params=0):
    """PUSH IX / EXX / LD HL,target / PUSH HL / LD HL,FFxx / PUSH HL /
    LD HL,params / PUSH HL / LD HL,results / PUSH HL / EXX / CALL 0F99 /
    POP IX / RET"""
    return bytes([0xDD, 0xE5, 0xD9, 0x21, target & 255, target >> 8, 0xE5,
                  0x21, chunks, 0xFF, 0xE5, 0x21, params, 0, 0xE5,
                  0x21, results_, 0, 0xE5, 0xD9, 0xCD, DISPATCH & 255, DISPATCH >> 8,
                  0xDD, 0xE1, 0xC9])


def site_call_home(target=TARGET):
    """PUSH IX / EXX / LD HL,target / JP CALL_HOME (FFFCh, no counts)"""
    return bytes([0xDD, 0xE5, 0xD9, 0x21, target & 255, target >> 8,
                  0xC3, CALL_HOME & 255, CALL_HOME >> 8])


# HOME routines to call. Each changes every register it can reach, writes RAM
# and reads chunk 5, so a wrong map or a lost register shows.
SCRAMBLE = bytes([0x80,                   # ADD A,B
                  0xEB,                   # EX DE,HL
                  0x03,                   # INC BC
                  0xD9, 0x23, 0x0B, 0xD9,  # EXX / INC HL / DEC BC / EXX
                  0x32, 0x00, 0x5B,       # LD (5B00h),A
                  0x3A, 0x00, 0xA0,       # LD A,(A000h)   chunk 5
                  0x1F])                  # RRA
ROUTINES = {"ret": bytes([0xC9]),
            "scramble": SCRAMBLE + bytes([0xC9]),
            "scramble, EI": SCRAMBLE + bytes([0xFB, 0xC9]),
            "scramble, DI": SCRAMBLE + bytes([0xF3, 0xC9])}


class Late(Machine):
    """The TS-Pico follows a write to F4h late: chunk 0 `d0` T-states after
    it and chunk 1 `d1` after, serving the ROM it had until then."""

    def __init__(self, rom, d0, d1, **kw):
        self.card, self.due = 0, []
        self.d = (d0, d1)
        super().__init__(rom, **kw)

    def settle(self):
        t = self.cpu.t
        for due, c, bit in list(self.due):
            if t >= due:
                self.card = self.card & ~(1 << c) | bit << c
                self.due.remove((due, c, bit))

    def port_out(self, port, v):
        if port & 0xFF == 0xF4:
            self.settle()
            for c in (0, 1):
                self.due.append((self.cpu.t + self.d[c], c, v >> c & 1))
        super().port_out(port, v)

    def behind(self):
        self.settle()
        return (self.card ^ self.hsr) & 3

    def read(self, a):
        c = a >> 13
        if c < 2 and self.owner(c) is None:
            self.settle()
            if self.card >> c & 1:
                return self.exrom[a & 0x3FFF] if self.dec & 0x80 else 0xFF
            return self.home[a]
        return super().read(a)


def machine(rom, board=True, wide=False, hsr=0x03, owners=(), late=None):
    m = Late(rom, *late, board=board, wide=wide) if late else Machine(rom, board=board, wide=wide)
    Machine.every.remove(m)               # it fetches the EXROM and HOME, by design
    m.dec, m.hsr = 0x80, hsr
    if late:
        m.card = hsr & 3
    for c, bank in owners:
        m.own[c] = bank
    m.ram[0x5CC2] = 1 if wide else 0      # VIDMOD: the dispatcher picks the copy by it
    m.ram[0xA000] = 0x5A
    if m.board is not None:
        for c, bank in owners:
            m.board[m.page(c) * 8192] = 0xC3
    return m


def cross(rom, site, routine, timex=False, seed=0, iff=True, **kw):
    """Run one call site to its RET. timex: put the dispatcher's JPs back to
    CALL_BANK first, so the same call goes Timex's way."""
    r = random.Random(seed)
    m = machine(rom, **kw)
    if timex:
        for addr, to in ((0x0FA1, CALL_BANK + RELOC), (0x0FA5, CALL_BANK)):
            m.exrom[addr:addr + 3] = bytes((0xC3, to & 255, to >> 8))
    m.exrom[SITE:SITE + len(site)] = site
    m.home[TARGET:TARGET + len(routine)] = routine
    cpu = m.cpu
    cpu.a, cpu.f, cpu.b, cpu.c, cpu.d, cpu.e, cpu.h, cpu.l = (r.randrange(256) for _ in range(8))
    cpu.alt = [r.randrange(65536) for _ in range(4)]
    ix = cpu.ix = r.randrange(65536)
    cpu.iff = iff
    cpu.sp = TOP
    cpu.push(DONE)
    cpu.pc = SITE
    before = bytes(m.ram)
    seen = dict(bank=0, save=0, routine=[], unsafe=0, late=0, t=cpu.t, fc=0)
    cb, ss = m.at(CALL_BANK), m.at(SAVE_STATUS)

    def hook(pc):
        if pc == cb:
            seen["bank"] += 1
        elif pc == ss:
            seen["save"] += 1
        elif pc == TARGET:
            seen["routine"].append(dict(hsr=m.hsr, dec=m.dec, iff=cpu.iff, own=list(m.own),
                                        bank_sp=m.ram[m.at(BANK_SP)] | m.ram[m.at(BANK_SP) + 1] << 8,
                                        byte=m.read(pc)))
        if kw.get("late") and m.behind():
            seen["late"] += 1
            seen["unsafe"] += cpu.iff     # an interrupt here would fetch 0038h from the wrong ROM
    cpu.fetch_hook = hook
    m.port_log = []
    n = 0
    while cpu.pc != DONE and n < 400000:
        cpu.step()
        n += 1
    seen["t"] = cpu.t - seen["t"]
    seen["fc"] = sum(1 for p, _ in m.port_log if p in (0xFC, 0xFD))
    lo, hi = m.at(0x658E), m.at(0x65D0)   # the bank stack: Timex's way leaves its frame there
    ram = bytes(m.ram)
    state = dict(pc=cpu.pc, a=cpu.a, f=cpu.f, bc=cpu.b << 8 | cpu.c, de=cpu.d << 8 | cpu.e,
                 hl=cpu.h << 8 | cpu.l, alt=list(cpu.alt), ix=cpu.ix, iy=cpu.iy, sp=cpu.sp,
                 iff=cpu.iff, hsr=m.hsr, dec=m.dec, own=list(m.own), sub=list(m.sub),
                 sel=m.sel if m.board is not None else None,
                 ram={a: ram[a] for a in range(0x4000, 0x10000)
                      if ram[a] != before[a] and not TOP - 0x300 <= a < TOP and not lo <= a < hi},
                 faults=sorted(set(f for f in m.faults if not f.startswith("fetch"))))
    return state, seen, ix


def x_call(rom):
    print("X_CALL")
    ex = rom[0x4000:0x8000]
    xc, xcw = jp_target(ex, 0x0FA5), jp_target(ex, 0x0FA1)
    check(xc is not None and 0x6200 <= xc < 0x6307 and xcw == xc + RELOC,
          "the EXROM's dispatcher (0F99h) ends in JP %04Xh and, for the 64-column copy, JP %04Xh"
          % (xc or 0, xcw or 0))
    check(all(rom[a] == h and ex[a] == e for a, h, e in XP),
          "the bytes that tell the ROMs apart: 128Eh FCh/04h, 2C8Ch E9h/C3h (HOME/EXROM)")
    check(all(b == 0xFF for b in ex[SITE:SITE + 32]), "EXROM %04Xh is free for the test's call site" % SITE)

    # --- the same result as CALL_BANK, and the fast path exactly when it should be
    maps = (("no board, F4h 03h", dict(board=False), True, True),
            ("board, F4h 03h", dict(), True, True),
            ("a board page in chunk 5 (F4h 23h)", dict(hsr=0x23, owners=((5, 4),)), True, False),
            ("board pages in chunks 4 and 7 (F4h 93h)", dict(hsr=0x93, owners=((4, 7), (7, 2))), True, False),
            ("no board, the EXROM in chunk 6 too (F4h 43h)", dict(board=False, hsr=0x43), True, False))
    sites = (("CALL_HOME (FFFCh)", site_call_home(), 0),
             ("CALL 0F99h, FFFCh", site_ffxx(0xFC), 0),
             ("CALL 0F99h, FF00h", site_ffxx(0x00), 1))
    for wide in (False, True):
        tag = "64 col: " if wide else ""
        for mname, mkw, fast_fc, fast_00 in maps:
            if wide and 7 in [c for c, _ in mkw.get("owners", ())]:
                continue                  # the copy at F7C0h is in chunk 7
            for sname, site, which in sites:
                want_fast = (fast_fc, fast_00)[which]
                diff = bad = 0
                took = set()
                for rname, routine in ROUTINES.items():
                    for seed in range(6):
                        iff = bool(seed & 1)
                        a, sa, ix = cross(rom, site, routine, seed=seed, iff=iff, wide=wide, **mkw)
                        t, st, _ = cross(rom, site, routine, timex=True, seed=seed, iff=iff, wide=wide, **mkw)
                        diff += a != t
                        bad += a["pc"] != DONE or a["sp"] != TOP or a["ix"] != ix or bool(a["faults"])
                        took.add(sa["bank"] == 0)
                        if a != t and diff == 1:
                            print("        first difference (%s, seed %d):" % (rname, seed),
                                  {k: (a[k], t[k]) for k in a if a[k] != t[k]})
                check(not diff and not bad and took == {want_fast},
                      tag + "%s, %s: as CALL_BANK leaves it, %s" %
                      (sname, mname, "the fast path" if want_fast else "through CALL_BANK"))

    # --- what the fast path does and doesn't touch
    for wide in (False, True):
        tag = "64 col: " if wide else ""
        a, s, _ = cross(rom, site_call_home(), ROUTINES["ret"], wide=wide)
        r = s["routine"][0]
        check(len(s["routine"]) == 1 and r["hsr"] == 0 and not r["dec"] & 0x80 and r["byte"] == 0xC9,
              tag + "F4h 03h: the routine runs with F4h 00h and FFh bit 7 clear, HOME's bytes at its address")
        check(s["bank"] == 0 and s["save"] == 0 and s["fc"] == 0 and r["bank_sp"] == BANK_SP + (RELOC if wide else 0),
              tag + "no CALL_BANK, no SAVE_STATUS, no board register read or written, the bank stack empty")
        check(a["hsr"] == 0x03 and a["dec"] & 0x80 and not a["faults"],
              tag + "back with F4h 03h and FFh bit 7 set; no F4h write with interrupts on (%s)" % a["faults"][:1])
        check(s["t"] <= T_CEILING, tag + "one crossing of a RET through CALL_HOME: %d T-states (ceiling %d)"
              % (s["t"], T_CEILING))
        a, s, _ = cross(rom, site_call_home(), ROUTINES["scramble"], wide=wide, hsr=0x23, owners=((5, 4),))
        r = s["routine"][0]
        check(r["hsr"] == 0x20 and r["dec"] & 0x80 and r["own"][5] == 4 and a["a"] & 0x7F == 0xC3 >> 1,
              tag + "a board page in chunk 5: it stays mapped for the routine, which reads it "
              "(F4h 20h, FFh bit 7 kept, OWN5 kept)")
        check(a["hsr"] == 0x23 and a["own"][5] == 4 and s["fc"] == 0,
              tag + "and comes back with F4h 23h, the board untouched")
        ok = True
        for rname, want in (("scramble, EI", True), ("scramble, DI", False), ("scramble", None)):
            for iff in (False, True):
                a, s, _ = cross(rom, site_call_home(), ROUTINES[rname], wide=wide, iff=iff)
                ok &= s["routine"][0]["iff"] == iff and a["iff"] == (iff if want is None else want)
        check(ok, tag + "interrupts: the caller's state in the routine, the routine's back in the EXROM")

    # --- fallbacks: X_CALL hands CALL_BANK the call exactly as it came
    def deferred(site, hsr=0x03, wide=False):
        m = machine(rom, hsr=hsr, wide=wide)
        m.exrom[SITE:SITE + len(site)] = site
        cpu = m.cpu
        cpu.a, cpu.f, cpu.b, cpu.c, cpu.d, cpu.e, cpu.h, cpu.l = 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88
        cpu.alt = [0x99AA, 0xBBCC, 0xDDEE, 0x1357]
        cpu.sp = TOP
        cpu.push(DONE)
        cpu.pc = SITE
        snap = lambda: (cpu.a, cpu.f, cpu.b, cpu.c, cpu.d, cpu.e, cpu.h, cpu.l, tuple(cpu.alt), cpu.sp,
                        bytes(m.ram[cpu.sp:cpu.sp + 10]), cpu.iff)
        at_x = None
        m.port_log = []
        for _ in range(2000):
            if cpu.pc == m.at(xc) and at_x is None:
                at_x = snap()
            if cpu.pc in (m.at(CALL_BANK), TARGET):
                break
            cpu.step()
        return cpu.pc == m.at(CALL_BANK) and at_x == snap() and not m.port_log

    for wide in (False, True):
        tag = "64 col: " if wide else ""
        for sname, site, hsr in (("a parameter count of 2", site_ffxx(0xFC, params=2), 0x03),
                                 ("a result count of 1", site_ffxx(0xFC, results_=1), 0x03),
                                 ("a count's high byte set", site_ffxx(0xFC)[:13] + b"\x01" + site_ffxx(0xFC)[14:], 0x03),
                                 ("the EXROM asked for (FEFCh)", site_ffxx(0xFC)[:9] + b"\xFE" + site_ffxx(0xFC)[10:], 0x03),
                                 ("chunk 2 asked for with chunk 6 off HOME (FF00h, F4h 43h)", site_ffxx(0x00), 0x43),
                                 ("chunks 1-7 asked for, not chunk 0 (FF01h)", site_ffxx(0x01), 0x03)):
            check(deferred(site, hsr, wide), tag + "%s: CALL_BANK gets the call as it came, registers, "
                  "stack and ports untouched" % sname)
        check(not deferred(site_ffxx(0xFC), wide=wide) and not deferred(site_ffxx(0x00), wide=wide),
              tag + "and FFFCh and FF00h with F4h 03h don't go there")

    # --- the TS-Pico's late switch
    for d0, d1 in ((0, 0), (3, 3), (40, 200), (300, 30), (1500, 2500), (5, 4000)):
        ok = True
        for wide in (False, True):
            for sname, site, _ in sites:
                for iff in (False, True):
                    a, s, ix = cross(rom, site, ROUTINES["scramble"], iff=iff, wide=wide, late=(d0, d1))
                    r = s["routine"]
                    ok &= (a["pc"] == DONE and a["sp"] == TOP and a["ix"] == ix and a["hsr"] == 0x03
                           and len(r) == 1 and r[0]["byte"] == SCRAMBLE[0] and r[0]["iff"] == iff
                           and a["iff"] == iff and s["unsafe"] == 0 and (s["late"] > 0 or d0 + d1 == 0))
        check(ok, "the card %d T late on chunk 0 and %d on chunk 1: the routine starts in HOME, the "
              "return lands in the EXROM, interrupts off until the card has caught up" % (d0, d1))


class Keys(Machine):
    """A key down: port FEh reads `bit` low on the half-rows `rows` selects."""
    rows, bit = 0, 0

    def port_in(self, port):
        if port & 0xFF == 0xFE:
            return 0xFF & ~self.bit if ~(port >> 8) & self.rows else 0xFF
        return super().port_in(port)


def tick(rom, entry, hsr, seed, wide=False, board=True, owners=(), key=None, sp=TOP, exrom=True):
    """One frame interrupt: PC at `entry` as the Z80 leaves it (interrupts off,
    the return pushed), to the handler's RET."""
    r = random.Random(seed)
    m = Keys(rom, board=board, wide=wide)
    Machine.every.remove(m)
    m.dec, m.hsr = 0x80 if exrom else 0x00, hsr
    if key:
        m.rows, m.bit = key
    for c, bank in owners:
        m.own[c] = bank
    m.ram[0x5CC2] = 1 if wide else 0
    for a in range(0x5C00, 0x5C0B):       # KSTATE, LAST_K, REPDEL, REPPER
        m.ram[a] = r.randrange(256)
    m.ram[0x5C04] = m.ram[0x5C00] = 0xFF  # both key sets free, as at rest
    m.ram[0x5C78:0x5C7B] = bytes((r.choice((0xFF, r.randrange(256))), r.choice((0xFF, r.randrange(256))),
                                  r.randrange(256)))
    m.ram[0x5C3B] = r.randrange(256) & 0xDF
    cpu = m.cpu
    cpu.a, cpu.f, cpu.b, cpu.c, cpu.d, cpu.e, cpu.h, cpu.l = (r.randrange(256) for _ in range(8))
    cpu.alt = [r.randrange(65536) for _ in range(4)]
    cpu.ix = r.randrange(65536)
    cpu.iff = False
    cpu.sp = sp
    cpu.push(DONE)
    cpu.pc = entry
    before = bytes(m.ram)
    seen = dict(save=0, t=cpu.t)
    ss = m.at(SAVE_STATUS)
    cpu.fetch_hook = lambda pc: seen.__setitem__("save", seen["save"] + (pc == ss))
    m.port_log = []
    n = 0
    while cpu.pc != DONE and n < 400000:
        cpu.step()
        n += 1
    seen["t"] = cpu.t - seen["t"]
    seen["fc"] = sum(1 for p, _ in m.port_log if p in (0xFC, 0xFD))
    lo = m.at(0x658E), m.at(0x65D0)
    ram = bytes(m.ram)
    state = dict(pc=cpu.pc, a=cpu.a, f=cpu.f, bc=cpu.b << 8 | cpu.c, de=cpu.d << 8 | cpu.e,
                 hl=cpu.h << 8 | cpu.l, alt=list(cpu.alt), ix=cpu.ix, iy=cpu.iy, sp=cpu.sp, iff=cpu.iff,
                 dec=m.dec & 0x7F, own=list(m.own), sub=list(m.sub),
                 ram={a: ram[a] for a in range(0x4000, 0x10000)
                      if ram[a] != before[a] and not sp - 0x200 <= a < sp and not lo[0] <= a < lo[1]},
                 faults=sorted(set(f for f in m.faults if not f.startswith("fetch"))))
    return state, seen, m


def x_int(rom):
    print("X_INT")
    ex = rom[0x4000:0x8000]
    xi, xiw = jp_target(ex, 0x0046), jp_target(ex, 0x0042)
    check(xi is not None and 0x6200 <= xi < 0x6307 and xiw == xi + RELOC,
          "the EXROM's interrupt entry (0038h) ends in JP %04Xh and, for the 64-column copy, JP %04Xh"
          % (xi or 0, xiw or 0))
    keys = (None, (0x01, 0x02), (0x80, 0x01), (0x08, 0x10))      # none, Z, SPACE, 5
    for wide in (False, True):
        tag = "64 col: " if wide else ""
        for mname, hsr, owners, board, fast in (
                ("F4h 03h, no board", 0x03, (), False, True),
                ("F4h 03h, board", 0x03, (), True, True),
                ("a board page in chunk 5 (F4h 23h)", 0x23, ((5, 4),), True, True),
                ("the EXROM in chunk 6 too (F4h 43h)", 0x43, (), False, True),
                ("chunk 1 HOME (F4h 01h)", 0x01, (), True, False)):
            diff = bad = 0
            took = set()
            ts = []
            for key in keys:
                for seed in range(5):
                    a, sa, m = tick(rom, INT38, hsr, seed, wide=wide, board=board, owners=owners, key=key)
                    h, _, _ = tick(rom, INT38, 0x00, seed, wide=wide, board=board, key=key, exrom=False)
                    h["own"] = a["own"]                  # HOME's own routine: no map to compare
                    diff += a != h
                    bad += m.hsr != hsr or not m.dec & 0x80 or not a["iff"] or bool(a["faults"]) \
                        or (fast and sa["fc"] != 0)
                    took.add(sa["save"] == 0)
                    ts.append(sa["t"])
                    if a != h and diff == 1:
                        print("        first difference (key %s, seed %d):" % (key, seed),
                              {k: (a[k], h[k]) for k in a if a[k] != h[k]})
            check(not diff and not bad and took == {fast},
                  tag + "%s: FRAMES, the keyboard variables and every register as HOME's own routine "
                  "leaves them, the map back, %s (%d-%d T)"
                  % (mname, "the fast path" if fast else "Timex's way", min(ts), max(ts)))
    # chunk 2 off HOME: the system variables are not in the map, so Timex's way
    # (HOME in chunks 0-2 through BANK_ENABLE). Entered at X_INT itself, since
    # the EXROM's entry reads VIDMOD (5CC2h, chunk 2) to pick the copy; the
    # stack is in chunk 6.
    frames = lambda mm: mm.ram[0x5C78] | mm.ram[0x5C79] << 8 | mm.ram[0x5C7A] << 16
    a, sa, m = tick(rom, xi, 0x07, 1, board=False, sp=0xDF00)
    h, _, mh = tick(rom, INT38, 0x00, 1, board=False, sp=0xDF00, exrom=False)
    check(sa["save"] == 1 and m.hsr == 0x07 and a["pc"] == DONE and a["sp"] == 0xDF00
          and frames(m) == frames(mh) and a["iff"],
          "chunk 2 off HOME (F4h 07h): Timex's way, FRAMES counted in HOME's RAM, F4h 07h back")


def main():
    rom = open(B.ROM, "rb").read()
    x_call(rom)
    x_int(rom)
    print("\n%d/%d passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
