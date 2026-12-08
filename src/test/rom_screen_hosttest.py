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
                  model of the screen says it should: characters, wrap,
                  ENTER, cursor left, AT, TAB, comma, keywords, a UDG, a
                  block graphic, INVERSE and OVER, the scroll, CLS and the
                  lower screen. The whole display file, the attributes and
                  the print position are compared after each step.
    the printer   the same block printing to the ZX Printer's buffer, which
                  is 32 columns whatever the screen is

The screen and the printer are then checked again for the block built with
-DCOL64, the TS-Pico 64 image's (docs/64-column-proposal.md): 64 columns in
two display files, against the same model told to be 64 wide. That block is
1,255 bytes too and keeps the same entries, or screen.asm does not assemble.

The 64-column block moves the screen up SCROLL_BY lines at a time, 1 as
committed, so it is checked twice: as it is built for the image, against the
model scrolling a line at a time as the standard block does, and built with
-DSCROLL_BY=2, against the model told to scroll by two. Built with
-DSCROLL_BY=3 it gets the scroll checks only: three does not divide the 22
lines, and the question must then come a line early, not two late.

Then the scroll itself, for each block: "scroll?" is asked at the first
scroll after a CLS and once for every screenful after it (22 lines, or 21
at three a scroll);
a SCR_CT of 0 or 255 is never asked; an upper screen of one line keeps the
print position on it; and the time a scroll takes, in T-states, with a
ceiling on the 64-column block's.

Last, the lower screen is made to grow until it meets the print line, when
HOME asks the scroller for all 24 lines; the blocks must show the same
text. Every step also fails on a write outside the display, the variables
and the stack: the standard scroller's stray move then lands in the ROM, and
a variant's must not land in RAM.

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
WAIT_KEY, CL_SC_ALL = 0x11CF, 0x0939
FN_TABLE = (0x1EDC, 0x1FC6)               # EXROM: Timex's function table, HOME's part
SENT = 0xFFF0                             # where a call returns to
results = []


def check(cond, msg):
    results.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + msg)


def assemble(*defines):
    if shutil.which("sjasmplus") is None:
        sys.exit("sjasmplus not found. Install with: brew install sjasmplus")
    d = tempfile.mkdtemp(prefix="screen.")
    try:
        r = subprocess.run(["sjasmplus", "--nologo", *defines, SRC], cwd=d, capture_output=True, text=True)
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
CHAN_RECORDS = bytes.fromhex("00050e0c4b 0005bf1153 e70abf1152 0005bf1150 80")
STREAMS = bytes.fromhex("0100 0600 0b00 0100 0100 0600 1000")
UDG_AT = 0xF718
COPY_BUFF, CLEAR_PRB = 0x0A23, 0x0A35


class Machine:
    """HOME with the block in place, and RAM as it is after a CLS. With 64
    columns the second display file is at 6000h, so the channels are above it
    (7B00h, where Timex's mode switch puts them) and not at 6840h."""

    def __init__(self, rom, block, cols):
        self.mem = bytearray(0x10000)
        self.mem[:0x4000] = rom[:0x4000]
        self.mem[LO:HI] = block
        m = self.mem
        chans = 0x6840 if cols == 32 else 0x7B00
        # Where nothing here may write: Timex's variables and the stack's page
        # (the bank code's, on a 2068) up to the second display file or the
        # channels, and everything above the channel records up to the stack.
        low = 0x6000 if cols == 64 else chans
        self.wild = set()

        def wr(a, v):
            if a >= 0x4000:
                m[a] = v
                if (0x5CC0 <= a < low or 0x7800 <= a < 0xFE00) and not chans <= a < chans + 0x20:
                    self.wild.add(a)
        self.cpu = Z80(lambda a: m[a], wr, lambda p: 0xFF, lambda p, v: None)
        self.w(0x5C36, 0x3C00)                      # CHARS
        self.w(0x5C4F, chans)
        m[chans:chans + len(CHAN_RECORDS)] = CHAN_RECORDS
        m[0x5C10:0x5C10 + len(STREAMS)] = STREAMS
        m[0x5C6B] = 2                               # DF_SZ
        self.w(0x5C8D, 0x0038)                      # ATTR_P, its mask
        m[0x5C48] = 0x38                            # BORDCR
        self.w(0x5C7B, UDG_AT)
        for k in range(8):
            m[UDG_AT + k] = 0x81 >> k | 0x81 << k & 0xFF      # UDG "A": a cross
        self.buffers = []                           # what COPY_BUFF was given
        self.asked = 0                              # times a key was waited for: "scroll?"
        m[0x5C3B] = 0x02                            # FLAGS: the printer, as the ROM's start has it
        self.call(CLEAR_PRB)                        # for this call: the buffer's position
        m[0x5C3B] = 0x00
        self.call(CLS)
        self.upper()

    def w(self, a, v):
        self.mem[a], self.mem[a + 1] = v & 255, v >> 8

    def call(self, addr, a=0):
        c = self.cpu
        c.iy, c.sp, c.a, c.pc, c.t = 0x5C3A, 0xFF00, a, addr, 0
        c.sp -= 2
        self.w(c.sp, SENT)
        while c.pc != SENT:
            if c.t > 6_000_000:
                raise RuntimeError("no return from %04Xh (PC %04Xh)" % (addr, c.pc))
            if c.pc == WAIT_KEY:                    # "scroll?": Y is down. The ROM's key
                self.asked += 1                     # routine then clears the lower screen.
                self.mem[0x5C08] = ord("y")         # LAST_K
                self.mem[0x5C3B] |= 0x20            # FLAGS: a new key
            if c.pc == COPY_BUFF:                   # in the ROM: the EXROM prints the buffer.
                self.buffers.append(bytes(self.mem[0x5B00:0x5C00]))
                c.pc = CLEAR_PRB                    # Here: keep it, and clear it as the ROM goes on to
            c.step()

    def upper(self):
        self.call(CHAN_OPEN, 0xFE)
        self.mem[0x5C8C] = 0xFF                     # SCR_CT: never ask "scroll?"

    def lower(self):
        self.call(CHAN_OPEN, 0xFD)

    def printer(self):
        self.call(CHAN_OPEN, 0x03)

    def out(self, *codes):
        for c in codes:
            for b in (c.encode("latin-1") if isinstance(c, str) else bytes([c])):
                self.call(RST10, b)


# ---- the model: what the screen shows --------------------------------------
class Screen:
    """A screen of 32 columns (one display file, attributes) or 64 (two
    files, column c in file c mod 2 at byte c div 2, no attributes)."""
    ROWS = 24

    def __init__(self, rom, cols, step=1):
        self.cols, self.files, self.step = cols, cols // 32, step
        self.font = lambda code: rom[0x3C00 + 8 * code:0x3C08 + 8 * code]
        self.udg = bytes(0x81 >> k | 0x81 << k & 0xFF for k in range(8))
        self.pix = [bytearray(0x1800) for _ in range(self.files)]
        self.att = bytearray([0x38]) * 0x300
        self.row = self.col = 0
        self.inverse = self.over = False

    def cell(self, row, byte):
        return (row & 0x18) << 8 | (row & 7) << 5 | byte

    def scroll(self):                     # all rows up by the step; the bottom ones cleared,
        n = self.step                     # and printing goes on at the first that freed
        for f in self.pix:
            for r in range(n, 24):
                for k in range(8):
                    s, d = self.cell(r, 0) + 256 * k, self.cell(r - n, 0) + 256 * k
                    f[d:d + 32] = f[s:s + 32]
            for r in range(24 - n, 24):
                for k in range(8):
                    a = self.cell(r, 0) + 256 * k
                    f[a:a + 32] = bytes(32)
        self.att[:32 * (24 - n)] = self.att[32 * n:]
        self.att[32 * (24 - n):] = bytes([0x38]) * 32 * n
        self.row = 22 - n

    def glyph(self, g):
        if self.col == self.cols:         # the row was full: wrap now
            self.row, self.col = self.row + 1, 0
        if self.col == 0 and self.row == 22:
            self.scroll()
        f, byte = self.pix[self.col % self.files], self.col // self.files
        a = self.cell(self.row, byte)
        for k in range(8):
            v = g[k] ^ (0xFF if self.inverse else 0)
            f[a + 256 * k] = (f[a + 256 * k] ^ v) if self.over else v
        self.att[32 * self.row + byte] = 0x38
        self.col += 1

    def text(self, s):
        for ch in s:
            self.glyph(self.font(ord(ch)))

    def enter(self):
        if self.row == 22:
            self.scroll()
        self.row, self.col = self.row + 1, 0

    def at(self, row, col):
        self.row, self.col = row, col

    def left(self):
        if self.col:
            self.col -= 1
        elif self.row:
            self.row, self.col = self.row - 1, self.cols - 1

    def tab(self, n):
        self.text(" " * ((n - self.col) & (self.cols - 1)))

    def comma(self):                      # the next column that is a multiple of 16
        self.tab((self.col + 16) & (self.cols - 16))

    def block(self, code):
        half = lambda b: (0x0F if b & 1 else 0) | (0xF0 if b & 2 else 0)
        self.glyph(bytes([half(code)] * 4 + [half(code >> 2)] * 4))

    def address(self):
        return 0x4000 + 0x2000 * (self.col % self.files) + self.cell(self.row, self.col // self.files)


def same(m, s, what):
    where = ""
    for n, f in enumerate(s.pix):
        base = 0x4000 + 0x2000 * n
        if not where and bytes(m.mem[base:base + 0x1800]) != bytes(f):
            i = next(k for k in range(0x1800) if m.mem[base + k] != f[k])
            where = " (first pixel byte at %04Xh)" % (base + i)
    if not where and s.files == 1 and bytes(m.mem[0x5800:0x5B00]) != bytes(s.att):
        i = next(k for k in range(0x300) if m.mem[0x5800 + k] != s.att[k])
        where = " (first attribute at %04Xh: %02Xh)" % (0x5800 + i, m.mem[0x5800 + i])
    if not where and s.files == 2 and (any(m.mem[0x5800:0x5B00]) or any(m.mem[0x7800:0x7B00])):
        where = " (an attribute written: 64 columns has none)"
    if not where and (m.mem[0x5C88], m.mem[0x5C89]) != (s.cols + 1 - s.col, 24 - s.row):
        where = " (S_POSN %02Xh %02Xh, the model column %d row %d)" % (
            m.mem[0x5C88], m.mem[0x5C89], s.col, s.row)
    if not where and s.col < s.cols and m.mem[0x5C84] | m.mem[0x5C85] << 8 != s.address():
        where = " (DF_CC %04Xh, the model %04Xh)" % (m.mem[0x5C84] | m.mem[0x5C85] << 8, s.address())
    check(not where, what + where)


def screen_tests(rom, block, cols, step=1):
    m, s = Machine(rom, block, cols), Screen(rom, cols, step)
    same(m, s, "CLS: a clear screen, the position at the top left")

    m.out("Hello, world"); s.text("Hello, world")
    same(m, s, "twelve characters")

    row = "".join("0123456789"[i % 10] for i in range(cols - 12))
    m.out(row, "ab"); s.text(row + "ab")
    same(m, s, "a row filled to the right edge, and two more on the next")

    m.out(13, "n"); s.enter(); s.text("n")
    same(m, s, "ENTER")
    m.out("x" * (cols - 1), 13, "one line down, not two")
    s.text("x" * (cols - 1)); s.enter(); s.text("one line down, not two")
    same(m, s, "ENTER straight after a full row")

    m.out(8, 8, "T"); s.left(); s.left(); s.text("T")
    same(m, s, "cursor left twice, and a character over what was there")
    m.out(13, 8, "<"); s.enter(); s.left(); s.text("<")
    same(m, s, "cursor left at the left edge: the last column of the row above")
    m.out(0x16, 0, 0, 8, "^"); s.at(0, 0); s.text("^")
    same(m, s, "cursor left at the top left: stays")

    m.out(0x16, 5, 10, "X", 0x16, 7, cols - 1, "Z!"); s.at(5, 10); s.text("X"); s.at(7, cols - 1); s.text("Z!")
    same(m, s, "AT 5,10 and AT 7,%d with a wrap after it" % (cols - 1))

    m.out(0x17, 20, 0, "t", 0x17, 4, 0, "back"); s.tab(20); s.text("t"); s.tab(4); s.text("back")
    same(m, s, "TAB 20, then TAB 4 from beyond it (the next row)")
    m.out(0x17, cols + 9, 0, "m"); s.tab(9); s.text("m")
    same(m, s, "TAB %d is TAB 9" % (cols + 9))

    m.out(13, "a"); s.enter(); s.text("a")
    for ch in "bcdefg":
        m.out(6, ch); s.comma(); s.text(ch)
    same(m, s, "commas: every 16 columns, %d to a row" % (cols // 16))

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
    m.out(0x16, 5, 11, 9, 9, "r"); s.at(5, 13); s.text("r")
    same(m, s, "cursor right twice")

    m.out(0x16, 21, 0, "the last row", 13); s.at(21, 0); s.text("the last row"); s.enter()
    same(m, s, "ENTER on row 21: nothing moves yet")
    m.out("s"); s.text("s")
    same(m, s, "the next character scrolls the screen first")
    m.out("x" * (cols - 1), "wrapped"); s.text("x" * (cols - 1) + "wrapped")
    same(m, s, "a wrap on row %d scrolls too" % s.row)
    for i in range(30):
        m.out(13, "line %d" % i); s.enter(); s.text("line %d" % i)
    same(m, s, "thirty more lines: %d scrolls" % (30 // step))
    m.out(13, 13, 13, "after three ENTERs"); s.enter(); s.enter(); s.enter(); s.text("after three ENTERs")
    same(m, s, "empty lines scroll as full ones do")
    m.out("y" * (3 * cols)); s.text("y" * (3 * cols))
    same(m, s, "three rows of text without an ENTER")

    m.call(CLS); m.upper(); s = Screen(rom, cols, step)
    same(m, s, "CLS again")
    m.lower(); m.out("ab")
    lo = Screen(rom, cols); lo.at(23, 0); lo.text("ab")
    check(all(bytes(m.mem[0x4000 + 0x2000 * n:0x5800 + 0x2000 * n]) == bytes(f) for n, f in enumerate(lo.pix))
          and (m.mem[0x5C8A], m.mem[0x5C8B]) == (cols - 1, 23),
          "the lower screen: two characters on the bottom row, S_POSN's lower twin moved")
    check(not m.buffers, "nothing was sent to the printer")
    check(not m.wild, "no write outside the display, the variables and the stack"
          + (": %s" % ", ".join("%04Xh" % a for a in sorted(m.wild)[:6]) if m.wild else ""))


def scroll_tests(rom, block, cols, step=1):
    """The "scroll?" count, the odd cases and the time."""
    m, s = Machine(rom, block, cols), Screen(rom, cols, step)
    m.mem[0x5C8C] = 1                               # SCR_CT as CLS leaves it
    asked = []
    for i in range(100):
        before = m.asked
        m.out("line %d" % i, 13); s.text("line %d" % i); s.enter()
        if m.asked != before:
            asked.append(i)
    gaps = {b - a for a, b in zip(asked, asked[1:])}
    gap = 22 - 22 % step                            # a screenful, in whole scrolls
    check(asked[:1] == [22] and gaps == {gap} and len(asked) == 4,
          '"scroll?" at the first scroll and every %d lines after: before lines %s' % (gap, ", ".join(map(str, asked))))
    same(m, s, "and the screen after 100 lines is the model's: the question left nothing behind")

    for ct in (0, 255):
        m = Machine(rom, block, cols)
        m.mem[0x5C8C] = ct
        for i in range(60):
            m.out("line %d" % i, 13)
        check(m.asked == 0, "SCR_CT %d: 60 lines and no question" % ct)

    m = Machine(rom, block, cols)
    m.mem[0x5C6B] = 23                              # DF_SZ: the lower screen is 23 lines,
    m.cpu.b, m.cpu.c = 23, cols + 1                 # and the print position is its first
    m.call(0x0914)                                  # CL_SET
    m.out("T")
    check((m.mem[0x5C88], m.mem[0x5C89]) == (cols, 24) and not m.wild,
          "an upper screen of one line: the scroll leaves the print position on it"
          + (" (S_POSN %d %d)" % (m.mem[0x5C88], m.mem[0x5C89]))
          + (": wrote %s" % ", ".join("%04Xh" % a for a in sorted(m.wild)[:6]) if m.wild else ""))

    m = Machine(rom, block, cols)
    for i in range(24):
        m.out("row %d" % i, 13)                     # two scrolls or one: the screen is full
    m.call(CL_SC_ALL)
    t = m.cpu.t
    print("        CL_SC_ALL, the whole screen up a line: %d T-states, %.1f ms at 3.528 MHz" % (t, t / 3528))
    while m.mem[0x5C89] != m.mem[0x5C6B]:           # ENTER until the position is the foot
        m.out(13)
    m.call(RST10, ord("x"))                         # a character there: the scroll first
    t1 = m.cpu.t
    print("        a character that scrolls first, %d line%s: %d T-states, %.1f ms: %.1f ms a line"
          % (step, "s" if step > 1 else "", t1, t1 / 3528, t1 / 3528 / step))
    if cols == 64:
        check(t < 225_000 and t1 < 232_000, "both under the ceilings (225,000 and 232,000 T-states)")
    check(not m.wild, "no write outside the display, the variables and the stack"
          + (": %s" % ", ".join("%04Xh" % a for a in sorted(m.wild)[:6]) if m.wild else ""))


def grid(m, rom, cols):
    """The screen as text, 24 rows; '?' for a cell that is not a character."""
    glyphs = {bytes(rom[0x3D00 + 8 * c:0x3D08 + 8 * c]): chr(32 + c) for c in range(95, -1, -1)}
    rows = []
    for r in range(24):
        t = ""
        for c in range(cols):
            a = (0x4000 + (0x2000 * (c & 1) if cols == 64 else 0)
                 + ((r & 0x18) << 8 | (r & 7) << 5 | c // (cols // 32)))
            t += glyphs.get(bytes(m.mem[a + 256 * k] for k in range(8)), "?")
        rows.append(t.rstrip())
    return rows


def grow(rom, block, cols):
    """The lower screen growing until it meets the print line: PO_SCR_4A then
    asks CL_SCROLL for all 24 lines. The standard code moves the top line to
    an address in the ROM; a variant must not move it into RAM."""
    m = Machine(rom, block, cols)
    for i in range(22):
        m.out("upper %d" % i, 13)
    m.lower()
    m.out("first", 13, "second", 13, "third", 13, "fourth")
    return m


def grow_tests(rom, block, variants):
    a = grow(rom, block, 32)
    ga = grid(a, rom, 32)
    check(ga[-1] == "fourth" and "upper 21" in ga and "upper 0" not in ga and a.mem[0x5C6B] > 2,
          "the standard block: the lower screen is %d lines and the upper screen moved up" % a.mem[0x5C6B])
    check(not a.wild, "32 columns: no write outside the display, the variables and the stack")
    for name, b64 in variants:
        b = grow(rom, b64, 64)
        gb = grid(b, rom, 64)
        check(ga == gb, "the 64-column block, %s, shows the same 24 rows" % name
              + ("" if ga == gb else ": row %d %r, not %r" % next((i, y, x) for i, (x, y) in enumerate(zip(ga, gb)) if x != y)))
        check((a.mem[0x5C6B], a.mem[0x5C89], a.mem[0x5C8B]) == (b.mem[0x5C6B], b.mem[0x5C89], b.mem[0x5C8B]),
              "with the same DF_SZ and the same lines in S_POSN and SPOSNL")
        check(not b.wild, "and no write outside the display, the variables and the stack"
              + (": %s" % ", ".join("%04Xh" % x for x in sorted(b.wild)[:6]) if b.wild else ""))


def printer_tests(rom, block, cols):
    """The ZX Printer's buffer (5B00h, 8 lines of 32 bytes) through the same
    block: 32 columns for either screen."""
    m = Machine(rom, block, cols)
    font = lambda ch: rom[0x3C00 + 8 * ord(ch):0x3C08 + 8 * ord(ch)]

    def line(text):                       # a buffer holding text from column 0
        b = bytearray(256)
        for c, ch in enumerate(text):
            for k in range(8):
                b[c + 32 * k] = font(ch)[k]
        return bytes(b)

    def pos():
        return m.mem[0x5C7F], m.mem[0x5C80]          # P_POSN, PR_CC's low byte

    m.printer()
    m.out("ABC")
    check(bytes(m.mem[0x5B00:0x5C00]) == line("ABC") and pos() == (33 - 3, 3) and not m.buffers,
          "three characters in the buffer, the position three along")
    m.out(13)
    check(m.buffers == [line("ABC")] and pos() == (33, 0) and not any(m.mem[0x5B00:0x5C00]),
          "ENTER sends the buffer and clears it")
    long = "".join(chr(65 + i % 26) for i in range(34))
    m.out(long)
    check(m.buffers[1:] == [line(long[:32])] and bytes(m.mem[0x5B00:0x5C00]) == line(long[32:])
          and pos() == (33 - 2, 2), "34 characters: 32 sent as one line, two in the buffer")
    m.out(13, 0x17, 10, 0, "x", 6, "y", 0x17, 3, 0, "z", 13)
    check(m.buffers[3:] == [line(" " * 10 + "x" + " " * 5 + "y"), line("   z")],
          "TAB 10, a comma to column 16, TAB 3 on the next line")
    m.out("ab", 8, "c", 0x16, 0, 20, "d", 13)
    check(m.buffers[5:] == [line("ac" + " " * 18 + "d")], "cursor left, and AT's column")
    check(not any(m.mem[0x4000:0x5800]) and (cols == 32 or not any(m.mem[0x6000:0x7800])) and not any(m.mem[0x5C00:0x5C0E]),
          "nothing written to the screen, nor past the buffer")
    check(not m.wild, "no write outside the buffer, the variables and the stack")


def variant(rom, block, cols, step=1):
    how = "" if cols == 32 else ", scrolling %d line%s at a time" % (step, "s" if step > 1 else "")
    print("the screen, %d columns%s" % (cols, how))
    screen_tests(rom, block, cols, step)
    print("the scroll, %d columns%s" % (cols, how))
    scroll_tests(rom, block, cols, step)
    print("the printer, with the %d-column block%s" % (cols, how))
    printer_tests(rom, block, cols)


def main():
    block = assemble()
    roms = {n: open(os.path.join(ROOT, "src", "rom", n), "rb").read() for n in ROMS}
    rom = roms["TSPICO-25.ROM"]

    print("the bytes")
    check(len(block) == HI - LO, "screen.asm assembles to %d bytes" % (HI - LO))
    for n in ROMS:
        check(roms[n][LO:HI] == block, "it is HOME %04Xh-%04Xh of %s" % (LO, HI - 1, n))

    print("the entries")
    pinned = asserted_entries()
    used = entries_used(rom)
    for t in sorted(used):
        check(t in pinned, "%04Xh is asserted (%s)" % (t, ", ".join(used[t][:4])
              + (" and %d more" % (len(used[t]) - 4) if len(used[t]) > 4 else "")))
    check(set(used) == pinned, "the %d addresses found are the %d asserted" % (len(used), len(pinned)))

    variant(rom, block, 32)

    print("the 64-column block (-DCOL64)")
    b64 = assemble("-DCOL64")
    check(len(b64) == HI - LO, "it assembles to %d bytes too, with the entries where they were" % (HI - LO))
    check(b64[0x0619 - LO] == 0xC9 and b64[0x0710 - LO] == 0xC9,
          "0619h is still a RET, and PO_ATTR (0710h) is one: no attributes")
    check(b64[:0x053A - LO] == block[:0x053A - LO], "PRINT_OUT and its table are the standard ROM's")
    step = int(re.search(r"^SCROLL_BY\s+EQU\s+(\d+)", open(SRC, encoding="latin-1").read(), re.M).group(1))
    check(step == 1, "SCROLL_BY is %d in the source: the image scrolls a line at a time" % step)
    variant(rom, b64, 64, step)
    print("the 64-column block built to scroll two lines at a time (-DCOL64 -DSCROLL_BY=2)")
    b642 = assemble("-DCOL64", "-DSCROLL_BY=2")
    check(len(b642) == HI - LO, "it assembles to %d bytes" % (HI - LO))
    variant(rom, b642, 64, 2)
    print("the scroll, 64 columns, scrolling 3 lines at a time (-DCOL64 -DSCROLL_BY=3)")
    b643 = assemble("-DCOL64", "-DSCROLL_BY=3")
    scroll_tests(rom, b643, 64, 3)
    print("the lower screen grows to the print line, 32 and 64 columns")
    grow_tests(rom, block, (("as built", b64), ("two lines at a time", b642), ("three at a time", b643)))

    print("\n%d/%d passed" % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
