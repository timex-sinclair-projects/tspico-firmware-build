"""TS-Pico virtual printer: LPRINT / LLIST to text, COPY to BMP.

Gustavo's manual v16, sections 2.26-2.27: printer output goes to a .TXT file
in /VLPRINT, COPY writes the screen to a .BMP in /VSCREEN. The 2068 sends
them to the Pico only while TPMODE (5DDBh) bit 0 is set -- SAVE "tpi:picopt"
(the ROM parses that command itself); SAVE "tpi:ts2040" sends them to a
TS 2040 printer instead.

Wire format (captured on hardware, 1.8b ROM, 2026-09-27):
  LPRINT / LLIST: one transaction per character, 10-byte pre-header
      42 05 FF <char> 01|02 <flags> <ATTR_P> LL HH <xor>
  with an 8-byte body (the character's pattern) for chars >= 80h.
  LLIST arrives already detokenised; ENTER is 0Dh.
  COPY: 42 04 FF <hires colour> <mode> 20 18|40 18 LL HH <xor>, then a body
  of the display memory from 4000h: 6912 bytes (mode 0) or 15104 (4000h-
  7AFFh, both screens) for the other modes.

This module is pure: text conversion, file naming, BMP encoding. The bus
side (capturing, statuses, when SD may be touched) is in TS/tspico.py.
"""

import os

VLPRINT = "/sd/VLPRINT"
VSCREEN = "/sd/VSCREEN"

# The two styles a listing or a printout can be written in (#525): zmakebas,
# whose backslash escapes zmakebas and zmakebas-plus compile back to the same
# program, and plain, for people to read.
STYLES = ("zmakebas", "plain")
BLOCKS = ("  ", " '", "' ", "''", " .", " :", "'.", "':",
          ". ", ".'", ": ", ":'", "..", ".:", ":.", "::")
QUADRANTS = " \u259d\u2598\u2580\u2597\u2590\u259a\u259c\u2596\u259e\u258c\u259b\u2584\u259f\u2599\u2588"   # plain
CONTROLS = {0x10: ("INK", 9), 0x11: ("PAPER", 9), 0x12: ("FLASH", 1), 0x13: ("BRIGHT", 1),
            0x14: ("INVERSE", 1), 0x15: ("OVER", 1)}         # the name, the largest parameter
PARAMS = {0x16: 2, 0x17: 2}                          # AT row,col; TAB n low, high; the rest one

# The 2068's own keywords sit on character codes, so they reach the printer as
# one byte: LLIST spells out only A5h-FFh.
EXTRA = {12: "DELETE", 123: "ON ERR", 124: "STICK", 125: "SOUND", 126: "FREE",
         127: "RESET"}

# The words a statement starts with (their first word), as LLIST spells them.
STATEMENTS = ("CAT FORMAT MOVE ERASE OPEN CLOSE MERGE VERIFY BEEP CIRCLE INK PAPER FLASH "
              "BRIGHT INVERSE OVER OUT LPRINT LLIST STOP READ DATA RESTORE NEW BORDER "
              "CONTINUE DIM REM FOR GO INPUT LOAD LIST LET PAUSE NEXT POKE PRINT PLOT RUN "
              "SAVE RANDOMIZE IF CLS DRAW CLEAR RETURN COPY DEF").split()


def char_text(c):
    """zmakebas text for one printable byte (not ENTER, not a control)."""
    if c == 0x5C:
        return "\\\\"
    if c == 0x7F:
        return "\\*"                                # copyright
    if 0x20 <= c < 0x7F:
        return chr(c)                               # 60h (pound) stays `
    if 0x80 <= c <= 0x8F:
        return "\\" + BLOCKS[c - 0x80]              # block graphics
    if 0x90 <= c <= 0xA4:
        return "\\" + chr(0x41 + c - 0x90)          # UDGs A-U
    return "\\{0x%02X}" % c                         # anything else, raw


def plain_char(c):
    """Plain text for one printable byte: a UDG, whose shape isn't known, is ?."""
    if c == 0x60:
        return "\u00a3"                             # pound
    if c == 0x7F:
        return "\u00a9"                             # copyright
    if 0x20 <= c < 0x7F:
        return chr(c)
    if 0x80 <= c <= 0x8F:
        return QUADRANTS[c - 0x80]
    return "?" if c >= 0x80 else ""


def control_text(ctl, arg):
    """zmakebas text for a control code and its parameter bytes. Named only
    where zmakebas-plus takes the name; its TAB is the code and one byte, so
    the 2068's third byte follows as a number."""
    if ctl in CONTROLS:
        name, top = CONTROLS[ctl]
        if arg[0] <= top:
            return "\\{%s %d}" % (name, arg[0])
    elif ctl == 0x16 and arg[0] <= 23 and arg[1] <= 31:
        return "\\{AT %d,%d}" % (arg[0], arg[1])
    elif ctl == 0x17 and arg[0] <= 31:
        return "\\{TAB %d}\\{0x%02X}" % (arg[0], arg[1])
    return "".join(["\\{0x%02X}" % b for b in [ctl] + arg])


class LineText:
    """2068 characters to text, one at a time, in either style (#525).

    A program line needs its context: 7Bh-7Fh are { | } ~ and (c) in a string
    or a REM, and ON ERR, STICK, SOUND, FREE and RESET in the code. So the
    start of each line is watched: a number right-aligned in four columns,
    then a keyword. LIST # sends the keyword as its code; LLIST spells it out
    (`spelled`), and a statement's first word is looked for instead. Until
    then, and in anything else that is printed, characters are only
    themselves.

    feed() returns the text; `back` is how many characters of the text already
    returned it replaces: LIST's '>' at the current line, once the line proves
    to be one, and a backslash or a block with a space in its escape that turns
    out to end a line (zmakebas joins the next line to a backslash, and an
    editor drops a space there). What is replaced is always ASCII."""

    def __init__(self, z=True, spelled=False):
        self.z = z                                   # zmakebas style; False: plain
        self.spelled = spelled
        self.newline()

    def newline(self):
        self.program = False                         # in a program line
        self.quote = self.rem = False
        self.head = ""                               # the line so far, until that is known; None: known
        self.mark = None                             # the text from the '>' on, while it may have to go
        self.col = 0                                 # characters since the line's start
        self.tail = " "                              # the last characters returned
        self.tricky = None                           # (length, hex) of an escape that can't end a line
        self.eat = False                             # LLIST: a keyword was just spelled out here
        self.ctl = None                              # a control code waiting for its parameters
        self.arg = []
        self.back = 0

    def literal(self):
        return self.quote or self.rem or not self.program

    def _look(self, c, word):
        """The next character of a line not known yet: is it a program's?"""
        h = self.head
        if len(h) < 4:
            if 48 <= c <= 57 or (c == 32 and len(h) < 3 and not h.strip()):
                self.head = h + chr(c)
            else:
                self.head = None
            return
        if word and h[4:].strip(" :>") == "":
            self.program = True                      # a keyword's code
        elif c in (32, 58, 62) or 65 <= c <= 90:
            w = h[4:].strip(" :>")
            if self.spelled and c == 32 and w:
                self.program = w in STATEMENTS
            elif w == "" or (self.spelled and c > 62):
                if c == 62 and len(h) == 4:
                    self.mark = ""
                if self.spelled or c <= 62:
                    self.head = h + chr(c)
                    return
        self.head = None

    def _done(self, s):
        self.col += len(s)
        self.tail = (self.tail + s)[-5:]
        if self.mark is not None:
            self.mark += s
        if self.program and not self.quote and self.tail[-4:] == "REM ":
            p = self.tail[:-4]
            if not (p.isalpha() or p.isdigit()):
                self.rem = True
        return s

    def feed(self, c, word=None):
        """One character (not ENTER: end()), and the keyword it is, if it is
        one."""
        self.back = 0
        self.tricky = None
        if self.ctl is not None:                     # a control code's parameter
            self.arg.append(c)
            if len(self.arg) < PARAMS.get(self.ctl, 1):
                return ""
            ctl, arg = self.ctl, self.arg
            self.ctl = None
            self.arg = []
            if self.z:
                s = control_text(ctl, arg)
            elif ctl == 0x17:
                s = " " * ((arg[0] - self.col) % 32)
            elif ctl == 0x16:
                s = " " * ((arg[1] - self.col) % 32)
            else:
                s = ""
            return self._done(s)
        if 0x10 <= c <= 0x17:
            self.ctl = c
            return ""
        if self.eat:
            self.eat = False
            if c == 32:                              # the ROM's space before its next keyword:
                return ""                            # it can't know there is one already
        pre = ""
        if self.head is not None:
            self._look(c, word)
            if self.head is None:
                if self.program and self.mark:       # LIST's '>': a space, as on any other line
                    self.back = len(self.mark)
                    pre = self.mark[1:]
                    if pre[:1] != " ":
                        pre = " " + pre
                    self.tail = pre[-5:]
                    self.col += len(pre) - self.back
                self.mark = None
        if c == 0x06:
            s = "\\{COMMA}" if self.z else " " * (16 - self.col % 16)
        elif word and (not self.literal() or not (self.z or 0x7B <= c <= 0x7F)):
            self.eat = self.spelled                  # plain: a keyword's code in a string too
            s = ("" if self.tail[-1:] == " " else " ") + word + " "
        elif not self.z:
            s = plain_char(c)
        else:
            s = char_text(c)
            if c == 0x5C or (0x80 <= c <= 0x8F and s[-1] == " "):
                self.tricky = (len(s), "\\{0x%02X}" % c)
        if c == 0x22 and self.program and not self.rem:
            self.quote = not self.quote
        return pre + self._done(s)

    def end(self):
        """The line is over (ENTER): text to put before the line end."""
        back, s = self.tricky if self.tricky and self.program else (0, "")
        self.newline()
        self.back = back
        return s

    def waiting(self):
        """Might the text returned so far still be replaced?"""
        return bool(self.mark or self.tricky)


class TextCapture:
    """Turns the 2068's printer stream into text in `buf` (bytes, UTF-8),
    tracking column / line for PRNSZ wrapping and AUTOPG. text.z is the
    style: zmakebas, or plain."""

    def __init__(self):
        self.cols = 80          # PRNSZ: wrap at this column (0 = never)
        self.lines = 72         # PRNSZ: lines per page for AUTOPG
        self.autolf = False     # AUTOLF: ENTER -> CR LF (else LF)
        self.autopg = False     # AUTOPG: form feed every `lines` lines
        self.text = LineText(True, True)
        self.reset()

    def reset(self):
        self.buf = bytearray()
        self.top()

    def top(self):
        """The top of a page, at the start of a line (a new capture file)."""
        self.col = 0
        self.line = 0
        self.text.newline()

    def _newline(self):
        self.buf.extend(b"\r\n" if self.autolf else b"\n")
        self.col = 0
        self.line += 1
        if self.autopg and self.lines and self.line >= self.lines:
            self.buf.extend(b"\f")
            self.line = 0

    def _replace(self, n):
        """Take the last n characters back, if they are still here (a flush
        in the middle of a line has written them)."""
        if n and n <= len(self.buf):
            self.buf = self.buf[:-n]
            return True
        return not n

    def feed(self, c):
        """One byte from the 2068."""
        t = self.text
        if c == 0x0D and t.ctl is None:
            s = t.end()
            if self._replace(t.back):
                self.buf.extend(s.encode())
            self._newline()
            return
        s = t.feed(c, EXTRA.get(c))
        if t.back:
            if self._replace(t.back):
                self.col -= t.back
            else:
                s = s[t.back:]                       # the '>' is written: leave it
        if t.z:
            # An escape is one character on the 2068. A program line isn't
            # wrapped: the rest of it wouldn't compile.
            if not s:
                return
            wide = t.program or t.head is not None
            n = 0 if s[:2] == "\\{" and c < 0x20 else 1 if c >= 0x20 and s[0] == "\\" else len(s)
            if n and self.cols and self.col >= self.cols and not wide:
                self._newline()
            self.buf.extend(s.encode())
            self.col += n
            return
        for ch in s:
            if self.cols and self.col >= self.cols:
                self._newline()
                t.col = 0
            self.buf.extend(ch.encode())
            self.col += 1


def next_name(folder, prefix, ext):
    """Next free <prefix>NNNN.<ext> in folder (created if missing)."""
    try:
        names = os.listdir(folder)
    except OSError:
        os.mkdir(folder)
        names = []
    top = 0
    p, e = prefix.upper(), "." + ext.upper()
    for n in names:
        u = n.upper()
        if u.startswith(p) and u.endswith(e):
            try:
                top = max(top, int(u[len(p):-len(e)]))
            except ValueError:
                pass
    return "%s/%s%04d.%s" % (folder, prefix, top + 1, ext)


# ---- COPY -> BMP --------------------------------------------------------

# 2068 / Spectrum palette, 0-7 normal and 8-15 bright, as BMP (B, G, R, 0)
_PALETTE = bytearray()
for _i in range(16):
    _v = 0xFF if _i >= 8 else 0xD7
    _c = _i & 7
    _PALETTE.extend(bytes((_v if _c & 1 else 0, _v if _c & 4 else 0,
                           _v if _c & 2 else 0, 0)))


def _pix_addr(y):
    """Offset of pixel row y (0-191) in a display file."""
    return ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)


def screen_size(mode):
    """(width, height) of the picture for COPY's mode byte."""
    return (512, 192) if mode == 3 else (256, 192)


# The 2.1 ROM's COPY (EXROM 16F3h) reads port FFh and, in 64-column mode,
# sends the colour choice k (bits 3-5) not as k but as table[k], from
# EXROM 16EBh. On the screen, choice k is ink k on paper 7-k (the 2068
# makes the paper the complement): black on white, blue on yellow, red on
# cyan, ... white on black (hardware, 2026-10-03, the eight COPYs of
# basic/SD/TAP/test/hirescopy.bas against the TV). Its bytes hold two
# colours a nibble each, but with red and green swapped in the middle four,
# so they can't be read as colour numbers: look k up instead.
HIRES_K = {0x07: 0, 0x16: 1, 0x43: 2, 0x52: 3, 0x25: 4, 0x34: 5, 0x61: 6, 0x70: 7}


def hires_ink_paper(c):
    """(ink, paper) of a 64-column COPY from its pre-header colour byte."""
    k = HIRES_K.get(c)
    if k is None:                       # not the 2.1 ROM's table: a nibble each
        return (c >> 4) & 7, c & 7
    return k, 7 - k


def row_colours(scr, mode, y, hires_colour, out):
    """Colour indices (0-15) for pixel row y into out (a bytearray of the
    picture width). scr is the COPY body.
      mode 0  standard screen at 4000h, attributes 5800h
      mode 1  second screen at 6000h, attributes 7800h
      mode 2  hi-colour: bitmap 4000h, one attribute per pixel row at 6000h
      mode 3  hi-res 512x192: byte columns alternate 4000h / 6000h, two
              colours from the COPY pre-header's colour byte (hires_ink_paper)
    """
    pa = _pix_addr(y)
    if mode == 3:
        ink, paper = hires_ink_paper(hires_colour)
        x = 0
        for col in range(32):
            for base in (0, 0x2000):
                b = scr[base + pa + col]
                for bit in range(7, -1, -1):
                    out[x] = ink if (b >> bit) & 1 else paper
                    x += 1
        return
    if mode == 1:
        bmp, att = 0x2000 + pa, 0x3800 + (y >> 3) * 32
    elif mode == 2:
        bmp, att = pa, 0x2000 + pa
    else:
        bmp, att = pa, 0x1800 + (y >> 3) * 32
    x = 0
    for col in range(32):
        a = scr[att + col]
        bright = 8 if a & 0x40 else 0
        ink = (a & 7) | bright
        paper = ((a >> 3) & 7) | bright
        b = scr[bmp + col]
        for bit in range(7, -1, -1):
            out[x] = ink if (b >> bit) & 1 else paper
            x += 1


def write_bmp(f, scr, mode, hires_colour, sx, sy):
    """Write the COPY body as a 4-bit (16-colour) BMP, each screen pixel
    sx wide and sy tall, streaming one row at a time (no whole-picture
    buffer: 2048x1536 would not fit)."""
    w0, h0 = screen_size(mode)
    w, h = w0 * sx, h0 * sy
    stride = ((w * 4 + 31) // 32) * 4
    off = 14 + 40 + 64
    size = off + stride * h
    hdr = bytearray(off)
    hdr[0:2] = b"BM"
    for pos, val, n in ((2, size, 4), (10, off, 4), (14, 40, 4),
                        (18, w, 4), (22, h, 4), (26, 1, 2),
                        (28, 4, 2), (34, stride * h, 4),
                        (38, 2835, 4), (42, 2835, 4), (46, 16, 4)):
        for k in range(n):
            hdr[pos + k] = (val >> (8 * k)) & 0xFF
    hdr[54:54 + 64] = _PALETTE
    f.write(hdr)
    cols = bytearray(w0)
    row = bytearray(stride)
    for y in range(h0 - 1, -1, -1):             # BMP rows run bottom-up
        row_colours(scr, mode, y, hires_colour, cols)
        x = 0
        for c in cols:
            for _ in range(sx):
                i = x >> 1
                if x & 1:
                    row[i] = (row[i] & 0xF0) | c
                else:
                    row[i] = (c << 4) | (row[i] & 0x0F)
                x += 1
        for _ in range(sy):
            f.write(row)
    return w, h
