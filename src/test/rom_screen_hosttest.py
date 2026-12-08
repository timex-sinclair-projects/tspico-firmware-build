"""HOME's screen block from source (src/rom/home/screen.asm), in the Z80 interpreter.

screen.asm is HOME 0500h-09E6h, everything that puts characters on the
screen, as assembler source. The standard ROMs must not change by it, and it
is there to be varied for other screen shapes (docs/64-column-proposal.md),
so this checks three things:

    the bytes     the assembly is 0500h-09E6h of ROM 2.0, 2.4 and 2.5
    the entries   every CALL or JP in HOME outside the block that lands in
                  it, every HOME address the EXROM loads for its thunks,
                  every word of Timex's function table that points into it
                  and the data words that do (the channel records, the
                  command table) is one of the addresses screen.asm asserts
    the screen    the ROM with the assembled block in place prints what a
                  model of the 32-column screen says it should: characters,
                  wrap, ENTER, AT, TAB, comma, keywords, a UDG, a block
                  graphic, INVERSE and OVER, the scroll, CLS and the lower
                  screen. The whole display file, the attributes and the
                  print position are compared after each step.

The model (class Screen) is the part a variant's test replaces.

Needs sjasmplus. Run:
    python3 src/test/rom_screen_hosttest.py
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from z80core import Z80                                          # noqa: E402

SRC = os.path.join(ROOT, "src", "rom", "home", "screen.asm")
ROMS = ("TSPICO-SYNC.ROM", "TSPICO-24.ROM", "TSPICO-25.ROM")
LO, HI = 0x0500, 0x09E7
CHAN_OPEN, CLS, RST10 = 0x1230, 0x08A6, 0x0010
FN_TABLE = (0x1EDC, 0x1FC6)               # EXROM: Timex's function table, HOME's part
SENT = 0xFFF0                             # where a call returns to
results = []


def check(cond, msg):
    results.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + msg)


def assemble():
    if shutil.which("sjasmplus") is None:
        sys.exit("sjasmplus not found. Install with: brew install sjasmplus")
    d = tempfile.mkdtemp(prefix="screen.")
    try:
        r = subprocess.run(["sjasmplus", "--nologo", SRC], cwd=d, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit("sjasmplus failed:\n" + r.stdout + r.stderr)
        with open(os.path.join(d, "screen.bin"), "rb") as f:
            return f.read()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def asserted_entries():
    """The addresses screen.asm's closing ASSERTs pin."""
    text = open(SRC).read()
    return {int(m.group(1), 16) for m in re.finditer(r"ASSERT\s+\w+ == \$([0-9A-F]{4})", text)}


# ---- the entries ----------------------------------------------------------
JUMPS = {0xCD, 0xC3, 0xC2, 0xCA, 0xD2, 0xDA, 0xC4, 0xCC, 0xD4, 0xDC}   # CALL, JP and their NZ Z NC C
NOT_CODE = {            # HOME bytes that look like a CALL or JP into the block and are not
    0x1994,             # the command table, FOR: CCh is the keyword TO, 06h 05h classes
    0x1C79,             # CP CDh / JR NZ: the CDh is CP's operand
    0x2E33,             # CP CCh / JR Z: the same
    0x37C4,             # F2h is a JR's displacement
}


# What a scan for instructions cannot find, from the listings.
DATA_WORDS = (0x11AA, 0x11AF, 0x11B9,     # HOME: the initial channel records of K, S and P
              0x19C0)                     # HOME: the command table's entry for CLS
LD_HL = (0x0518, 0x0872, 0x08C1)          # EXROM: LD HL,nn some instructions before the jump


def entries_used(rom):
    home, exrom = rom[:0x4000], rom[0x4000:]
    used = {}
    for i in range(0x4000 - 2):
        if LO <= i < HI or i in NOT_CODE or home[i] not in JUMPS:
            continue
        t = home[i + 1] | home[i + 2] << 8
        if LO <= t < HI:
            used.setdefault(t, []).append("HOME %04Xh" % i)
    for i in range(0x4000 - 5):           # LD HL,nn / JP 03DDh-style thunks: LD HL,nn then a JP or CALL
        if exrom[i] == 0x21 and exrom[i + 3] in (0xC3, 0xCD):
            t = exrom[i + 1] | exrom[i + 2] << 8
            if LO <= t < HI:
                used.setdefault(t, []).append("EXROM %04Xh" % i)
    for i in LD_HL:                       # the EXROM's other loads of a HOME address to call
        if exrom[i] == 0x21:
            used.setdefault(exrom[i + 1] | exrom[i + 2] << 8, []).append("EXROM %04Xh" % i)
    for i in DATA_WORDS:
        used.setdefault(home[i] | home[i + 1] << 8, []).append("HOME %04Xh, a word" % i)
    for i in range(FN_TABLE[0], FN_TABLE[1], 2):
        t = exrom[i] | exrom[i + 1] << 8
        if LO <= t < HI:
            used.setdefault(t, []).append("table %04Xh" % i)
    return used


# ---- the machine ----------------------------------------------------------
CHANS = 0x6840
CHAN_RECORDS = bytes.fromhex("00050e0c4b 0005bf1153 e70abf1152 0005bf1150 80")
STREAMS = bytes.fromhex("0100 0600 0b00 0100 0100 0600 1000")
UDG_AT = 0xFF58


class Machine:
    def __init__(self, rom, block):
        self.mem = bytearray(0x10000)
        self.mem[:0x4000] = rom[:0x4000]
        self.mem[LO:HI] = block
        m = self.mem
        self.cpu = Z80(lambda a: m[a], lambda a, v: m.__setitem__(a, v) if a >= 0x4000 else None,
                       lambda p: 0xFF, lambda p, v: None)
        self.w(0x5C36, 0x3C00)                      # CHARS
        self.w(0x5C4F, CHANS)
        m[CHANS:CHANS + len(CHAN_RECORDS)] = CHAN_RECORDS
        m[0x5C10:0x5C10 + len(STREAMS)] = STREAMS
        m[0x5C6B] = 2                               # DF_SZ
        self.w(0x5C8D, 0x0038)                      # ATTR_P, its mask
        m[0x5C48] = 0x38                            # BORDCR
        self.w(0x5C7B, UDG_AT)
        for k in range(8):
            m[UDG_AT + k] = 0x81 >> k | 0x81 << k & 0xFF      # UDG "A": a cross
        self.call(CLS)
        self.upper()

    def w(self, a, v):
        self.mem[a], self.mem[a + 1] = v & 255, v >> 8

    def call(self, addr, a=0):
        c = self.cpu
        c.iy, c.sp, c.a, c.pc, c.t = 0x5C3A, 0x6100, a, addr, 0
        c.sp -= 2
        self.w(c.sp, SENT)
        while c.pc != SENT:
            if c.t > 3_000_000:
                raise RuntimeError("no return from %04Xh (PC %04Xh)" % (addr, c.pc))
            c.step()

    def upper(self):
        self.call(CHAN_OPEN, 0xFE)
        self.mem[0x5C8C] = 0xFF                     # SCR_CT: never ask "scroll?"

    def lower(self):
        self.call(CHAN_OPEN, 0xFD)

    def out(self, *codes):
        for c in codes:
            for b in (c.encode("latin-1") if isinstance(c, str) else bytes([c])):
                self.call(RST10, b)


# ---- the model: what a 32-column 2068 shows --------------------------------
class Screen:
    COLS, ROWS = 32, 24

    def __init__(self, rom):
        self.font = lambda code: rom[0x3C00 + 8 * code:0x3C08 + 8 * code]
        self.udg = bytes(0x81 >> k | 0x81 << k & 0xFF for k in range(8))
        self.pix = bytearray(0x1800)
        self.att = bytearray([0x38]) * 0x300
        self.row = self.col = 0
        self.inverse = self.over = False

    def cell(self, row, col):
        return (row & 0x18) << 8 | (row & 7) << 5 | col

    def scroll(self):                     # 23 rows up one; the bottom row cleared
        for r in range(1, 24):
            for k in range(8):
                s, d = self.cell(r, 0) + 256 * k, self.cell(r - 1, 0) + 256 * k
                self.pix[d:d + 32] = self.pix[s:s + 32]
            self.att[32 * (r - 1):32 * r] = self.att[32 * r:32 * r + 32]
        for k in range(8):
            a = self.cell(23, 0) + 256 * k
            self.pix[a:a + 32] = bytes(32)
        self.att[32 * 23:] = bytes([0x38]) * 32

    def glyph(self, g):
        if self.col == self.COLS:         # the row was full: wrap now
            self.row, self.col = self.row + 1, 0
        if self.col == 0 and self.row == 22:
            self.scroll()
            self.row = 21
        a = self.cell(self.row, self.col)
        for k in range(8):
            v = g[k] ^ (0xFF if self.inverse else 0)
            self.pix[a + 256 * k] = (self.pix[a + 256 * k] ^ v) if self.over else v
        self.att[32 * self.row + self.col] = 0x38
        self.col += 1

    def text(self, s):
        for ch in s:
            self.glyph(self.font(ord(ch)))

    def enter(self):
        if self.row == 22:
            self.scroll()
            self.row = 21
        self.row, self.col = self.row + 1, 0

    def at(self, row, col):
        self.row, self.col = row, col

    def tab(self, n):
        self.text(" " * ((n - self.col) & 31))

    def comma(self):
        self.tab(16 if (31 - self.col) & 16 else 0)

    def block(self, code):
        half = lambda b: (0x0F if b & 1 else 0) | (0xF0 if b & 2 else 0)
        self.glyph(bytes([half(code)] * 4 + [half(code >> 2)] * 4))


def same(m, s, what):
    pix = bytes(m.mem[0x4000:0x5800]) == bytes(s.pix)
    att = bytes(m.mem[0x5800:0x5B00]) == bytes(s.att)
    pos = (m.mem[0x5C88], m.mem[0x5C89]) == (33 - s.col, 24 - s.row)
    where = ""
    if not pix:
        i = next(k for k in range(0x1800) if m.mem[0x4000 + k] != s.pix[k])
        where = " (first pixel byte at %04Xh)" % (0x4000 + i)
    elif not att:
        i = next(k for k in range(0x300) if m.mem[0x5800 + k] != s.att[k])
        where = " (first attribute at %04Xh: %02Xh)" % (0x5800 + i, m.mem[0x5800 + i])
    elif not pos:
        where = " (S_POSN %02Xh %02Xh, the model column %d row %d)" % (
            m.mem[0x5C88], m.mem[0x5C89], s.col, s.row)
    check(pix and att and pos, what + where)


def screen_tests(rom, block):
    m, s = Machine(rom, block), Screen(rom)
    same(m, s, "CLS: a clear screen, the position at the top left")

    m.out("Hello, world"); s.text("Hello, world")
    same(m, s, "twelve characters")

    m.out("0123456789" * 3, "ab"); s.text("0123456789" * 3 + "ab")
    same(m, s, "a row filled to the right edge, and two more on the next")

    m.out(13, "n"); s.enter(); s.text("n")
    same(m, s, "ENTER")
    m.out("x" * 31, 13, "one line down, not two")
    s.text("x" * 31); s.enter(); s.text("one line down, not two")
    same(m, s, "ENTER straight after a full row")

    m.out(0x16, 5, 10, "X", 0x16, 7, 31, "Z!"); s.at(5, 10); s.text("X"); s.at(7, 31); s.text("Z!")
    same(m, s, "AT 5,10 and AT 7,31 with a wrap after it")

    m.out(0x17, 20, 0, "t", 0x17, 4, 0, "back"); s.tab(20); s.text("t"); s.tab(4); s.text("back")
    same(m, s, "TAB 20, then TAB 4 from beyond it (the next row)")

    m.out(13, "a", 6, "b", 6, "c", 6, "d"); s.enter()
    for ch in "abcd":
        s.text(ch)
        if ch != "d":
            s.comma()
    same(m, s, "commas: columns 0 and 16")

    m.out(13, "A", 0xF5, 0xA5, 0xEC, "9"); s.enter(); s.text("A PRINT RND GO TO 9")
    same(m, s, "keywords, with their spaces")
    m.out(13, 0x7C, 0x0C, "x", 0x7D); s.enter(); s.text(" STICK DELETE x SOUND ")
    same(m, s, "Timex's keywords: 7Ch STICK, 0Ch DELETE, 7Dh SOUND")

    m.out(13, 0x90, 0x8A, 0x85); s.enter(); s.glyph(s.udg); s.block(0x8A); s.block(0x85)
    same(m, s, "a UDG and two block graphics")

    m.out(0x14, 1, "inv", 0x14, 0); s.inverse = True; s.text("inv"); s.inverse = False
    same(m, s, "INVERSE 1")
    m.out(0x16, 5, 10, 0x15, 1, "O", 0x15, 0)
    s.at(5, 10); s.over = True; s.text("O"); s.over = False
    same(m, s, "OVER 1 on top of a character")

    m.out(0x16, 21, 0, "the last row", 13); s.at(21, 0); s.text("the last row"); s.enter()
    same(m, s, "ENTER on row 21: nothing moves yet")
    m.out("s"); s.text("s")
    same(m, s, "the next character scrolls the screen first")
    m.out("x" * 31, "wrapped"); s.text("x" * 31 + "wrapped")
    same(m, s, "a wrap on row 21 scrolls too")

    m.call(CLS); m.upper(); s = Screen(rom)
    same(m, s, "CLS again")
    m.lower(); m.out("ab")
    lo = Screen(rom); lo.at(23, 0); lo.text("ab")
    check(bytes(m.mem[0x4000:0x5800]) == bytes(lo.pix) and (m.mem[0x5C8A], m.mem[0x5C8B]) == (31, 23),
          "the lower screen: two characters on the bottom row, S_POSN's lower twin moved")


def main():
    block = assemble()
    roms = {n: open(os.path.join(ROOT, "src", "rom", n), "rb").read() for n in ROMS}

    print("the bytes")
    check(len(block) == HI - LO, "screen.asm assembles to %d bytes" % (HI - LO))
    for n in ROMS:
        check(roms[n][LO:HI] == block, "it is HOME %04Xh-%04Xh of %s" % (LO, HI - 1, n))

    print("the entries")
    pinned = asserted_entries()
    used = entries_used(roms["TSPICO-25.ROM"])
    for t in sorted(used):
        check(t in pinned, "%04Xh is asserted (%s)" % (t, ", ".join(used[t][:4])
              + (" and %d more" % (len(used[t]) - 4) if len(used[t]) > 4 else "")))
    check(set(used) == pinned, "the %d addresses found are the %d asserted" % (len(used), len(pinned)))

    print("the screen")
    screen_tests(roms["TSPICO-25.ROM"], block)

    print("\n%d/%d passed" % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
