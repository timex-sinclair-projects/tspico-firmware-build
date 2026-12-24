# channels.py -- the Pico side of OPEN #n,"f:name" channels (DISK_COMMANDS_SPEC.md §4).
#
# The fdd ROM's channel driver sends what BASIC prints to the stream (raw 2068
# bytes: tokens, control codes, CR) and asks for bytes when BASIC reads it
# (INPUT #, INKEY$ #). This module keeps one entry per stream and does the text
# translation both ways.
#
# Stage 1: sequential text and binary files (modes r, w, a).
# Stage 2 (spec §4b): TAB is the position. PRINT #4;TAB n reaches the channel as
# 23, n low, n high, and so does INPUT #4;TAB n;a$ (INPUT prints its prompt items
# to the stream) just before it reads. Mode u reads and writes. A channel opened
# with a record length is a record file: TAB n is record n (1-based), a PRINT
# fills one record (a CR closes it and pads the rest), a read returns exactly one
# record and a CR, and TAB 0 asks for the record count. Without one it is a
# stream: TAB n is byte n. The exception is a TAB stored inside a program line that
# LIST #4 sends to a w or a stream: that one belongs to the listing (#529).
# Stage 3 (spec §4): OPEN #n,"d:pattern" is a directory listing, held in memory:
# one name per line (a directory's ends in '/'), TAB 0 the number of names.
# The v3 card's speech (#375): OPEN #n,"v:" is write-only, with no file: each
# line printed to it (up to a CR) is spoken. It never needs the card.
# The command channel (#404): OPEN #n,"x:" runs each line printed to it as a
# command (path, dir, mount, info) and INPUT # reads the answer: plain lines a
# program can use, not text laid out for the screen. Held in memory, like d:.
#
# The card is unmounted between commands (its pins are shared with the 2068
# link), so no file stays open: every operation opens the file, seeks to the
# saved position, reads or writes, and closes it. File access is passed in
# (`fs`), so all of this is tested on the host (src/test/channels_hosttest.py).

# The TS-2068 keywords: $A5-$FF as the Spectrum's, and six more at low codes.
TOKENS = (
    "RND", "INKEY$", "PI", "FN", "POINT", "SCREEN$", "ATTR", "AT", "TAB",
    "VAL$", "CODE", "VAL", "LEN", "SIN", "COS", "TAN", "ASN", "ACS", "ATN",
    "LN", "EXP", "INT", "SQR", "SGN", "ABS", "PEEK", "IN", "USR", "STR$",
    "CHR$", "NOT", "BIN", "OR", "AND", "<=", ">=", "<>", "LINE", "THEN", "TO",
    "STEP", "DEF FN", "CAT", "FORMAT", "MOVE", "ERASE", "OPEN #", "CLOSE #",
    "MERGE", "VERIFY", "BEEP", "CIRCLE", "INK", "PAPER", "FLASH", "BRIGHT",
    "INVERSE", "OVER", "OUT", "LPRINT", "LLIST", "STOP", "READ", "DATA",
    "RESTORE", "NEW", "BORDER", "CONTINUE", "DIM", "REM", "FOR", "GO TO",
    "GO SUB", "INPUT", "LOAD", "LIST", "LET", "PAUSE", "NEXT", "POKE", "PRINT",
    "PLOT", "RUN", "SAVE", "RANDOMIZE", "IF", "CLS", "DRAW", "CLEAR", "RETURN",
    "COPY")
EXTRA = {12: "DELETE", 123: "ON ERR", 124: "STICK", 125: "SOUND", 126: "FREE",
         127: "RESET"}
POUND = 96                                          # the 2068's pound sign


def keyword(code):
    if code >= 0xA5:
        return TOKENS[code - 0xA5]
    return EXTRA.get(code)


class TextOut:
    """2068 output bytes -> text-file bytes (UTF-8, LF line ends).

    Keywords are spelt out with spaces around them as LIST shows them; the
    comma control (6) becomes spaces to the next 16-column stop; TAB (23, low,
    high), which only a program line's own TAB brings here (Listing), becomes
    the spaces the ROM prints for it: on to column n of the 2068's 32; INK..OVER
    (one parameter) and AT (two) are dropped with their parameters; other
    control codes and graphics are dropped (graphics become '?').
    Stateful: a control code's parameters can arrive in the next chunk."""

    PARAMS = {16: 1, 17: 1, 18: 1, 19: 1, 20: 1, 21: 1, 22: 2, 23: 2}

    def __init__(self):
        self.skip = 0
        self.tab = False                             # the next byte is TAB's column
        self.col = 0
        self.last = "\n"

    def _put(self, out, s):
        for ch in s:
            if ch == "\n":
                self.col = 0
            else:
                self.col += 1
            self.last = ch
        out.extend(s.encode())

    def feed(self, data):
        out = bytearray()
        for b in data:
            if self.skip:
                self.skip -= 1
                if self.tab:
                    self.tab = False
                    self._put(out, " " * ((b - self.col) % 32))
                continue
            if b == 13:
                self._put(out, "\n")
            elif b in self.PARAMS:
                self.skip = self.PARAMS[b]
                self.tab = b == 23
            elif b == 6:
                self._put(out, " " * (16 - self.col % 16))
            elif b == POUND:
                self._put(out, "£")
            elif b == 12 or b >= 123 and b <= 127 or b >= 0xA5:
                lead = "" if self.last in (" ", "\n") else " "
                self._put(out, lead + keyword(b) + " ")
            elif 32 <= b < 123:
                self._put(out, chr(b))
            elif b >= 128:
                self._put(out, "?")                  # block graphics, UDGs
            # anything else (<32): dropped
        return bytes(out)


class Listing:
    """Spots the program lines LIST # sends in what is printed to a stream, so
    that a TAB code stored in one isn't taken as PRINT #4;TAB n (#529).

    LIST starts a line with its number, right-aligned in four columns, and '>'
    if it is the current line; the statement starts with a keyword's code.
    PRINT sends digits for a number too, but not a keyword's code after them,
    so PRINT #4;2026;TAB 100 is still a position. Only spaces, colons and
    colour codes (with their parameter) may come between the two."""

    PARAMS = TextOut.PARAMS

    def __init__(self):
        self.reset()

    def reset(self):
        self.n = 0                                   # columns of the number seen; 4: all; -1: no listing
        self.digits = False                          # ... its first digit is in
        self.inside = False                          # past the first keyword: a program line
        self.skip = 0                                # a control code's parameters still to come

    def owns(self, b):
        """Take the next byte printed. Is it part of a program line (so a 23
        is the line's own TAB, or another code's parameter)?"""

        if self.skip:
            self.skip -= 1
            return True
        if b == 13:
            self.reset()
            return False
        if self.inside:
            self.skip = self.PARAMS.get(b, 0)
            return True
        if self.n < 0:
            return False
        if self.n < 4:
            if 48 <= b <= 57:
                self.n += 1
                self.digits = True
            elif b == 32 and self.n < 3 and not self.digits:
                self.n += 1
            else:
                self.n = -1
            return False
        if keyword(b):
            self.inside = True
        elif 16 <= b <= 21:
            self.skip = 1
        elif b not in (32, 58, 62):                  # space, ':', '>'
            self.n = -1
        return False


# Text from a Mac or a PC is UTF-8 or (older files) Latin-1. One byte >= 80h
# that isn't the start of a valid UTF-8 sequence is read as Latin-1.
LATIN1 = {0xA3: POUND, 0xA9: 127}                    # pound; (c) -> 127, the 2068's (c)
UTF8 = {"£".encode(): POUND, "©".encode(): 127}


class TextIn:
    """Text-file bytes -> 2068 input bytes: CR, LF or CRLF -> CR (13); TAB ->
    space; ASCII 32-127 as-is (123-127 are the 2068's ON ERR, STICK, SOUND,
    FREE and (c) when printed, but the bytes reach the program unchanged, so
    it can look for CHR$ 124); pound and (c) -> 96 and 127, from UTF-8 or
    Latin-1; anything else >= 80h -> '?'; other control bytes dropped.

    Stateful across chunks for a CRLF split between them and for a UTF-8
    sequence cut at the end of one. A byte >= 80h that doesn't start a valid
    UTF-8 sequence is one Latin-1 character: it used to be taken as the lead
    of a sequence and swallowed the characters after it (b'x\xa3yz' read as
    "x?z"), and 123-127 were dropped. (2026-09-30 audit, §2 #20.)"""

    def __init__(self):
        self.cr = False
        self.pend = b""

    def feed(self, data):
        data = self.pend + bytes(data)
        self.pend = b""
        out = bytearray()
        i = 0
        n = len(data)
        while i < n:
            b = data[i]
            if b == 10:
                if not self.cr:
                    out.append(13)
                self.cr = False
                i += 1
                continue
            self.cr = False
            if b == 13:
                out.append(13)
                self.cr = True
            elif 32 <= b < 128:
                out.append(b)
            elif b >= 0x80:
                k = utf8_len(data, i)
                if k < 0:                            # a sequence cut off at the end: keep it
                    self.pend = data[i:]
                    break
                if k:
                    out.append(UTF8.get(data[i:i + k], 63))
                    i += k
                    continue
                out.append(LATIN1.get(b, 63))        # not UTF-8: one Latin-1 byte
            elif b == 9:
                out.append(32)
            # other control bytes: dropped
            i += 1
        return bytes(out)


def utf8_len(data, i):
    """The length of the UTF-8 sequence starting at data[i] (a byte >= 80h):
    2-4 if it is one, -1 if it is valid so far but cut off by the end of
    data, 0 if it isn't UTF-8."""

    b = data[i]
    if 0xC2 <= b < 0xE0:
        k = 2
    elif 0xE0 <= b < 0xF0:
        k = 3
    elif 0xF0 <= b < 0xF5:
        k = 4
    else:
        return 0                                     # a continuation byte, or never a lead
    for j in range(1, k):
        if i + j >= len(data):
            return -1
        if data[i + j] & 0xC0 != 0x80:
            return 0
    return k


class Channel:
    def __init__(self, path, mode, binary, pos, reclen):
        self.path = path
        self.mode = mode                             # 'r', 'w', 'a' or 'u'
        self.binary = binary
        self.pos = pos                               # the next byte of the file
        self.reclen = reclen                         # 0: a stream; else record length
        self.text_out = TextOut()
        self.text_in = TextIn()
        self.eof_cr = False                          # a last line without a newline got its CR
        self.last_raw = 10
        self.listing = None                          # Listing: a w or a stream file, not records
        if path is not None and mode in ("w", "a") and not reclen:
            self.listing = Listing()
        self.tab = None                              # TAB bytes still to come: a list
        self.fill = None                             # bytes in the open record, None: none open
        self.query = False                           # TAB 0: the next read is the count
        self.mem = None                              # a listing (d:): the bytes, not a file
        self.count = None                            # ... and how many names
        self.say = None                              # speech (v:): a function given each line
        self.line = bytearray()                      # ... and the line so far
        self.run = None                              # commands (x:): line -> the answer

    def in_memory(self):
        """No file behind it (d:, v:, x:): it never needs the card."""
        return self.path is None

    def pad(self):
        return b"\0" if self.binary else b" "


class ChannelError(Exception):
    """(message, status) -- status is the firmware's report code name."""


MAX_RECLEN = 254                                     # a record and its CR in one 255-byte read


def parse_mode(m):
    """"r", "w", "a" or "u" with an optional "b" (binary): (mode, binary)."""

    m = (m or "r").lower()
    binary = "b" in m
    m = m.replace("b", "")
    if m not in ("r", "w", "a", "u"):
        raise ChannelError("Mode must be r, w, a or u (+b)", "Q")
    return m, binary


class Channels:
    """Open channels by stream number. fs gives the file access:
       fs.exists(path), fs.size(path), fs.read(path, pos, n) -> bytes,
       fs.write(path, pos, data, truncate) (truncate: start the file empty)."""

    def __init__(self, fs):
        self.fs = fs
        self.table = {}

    def open(self, stream, path, mode, reclen=0):
        m, binary = parse_mode(mode)
        if reclen < 0 or reclen > MAX_RECLEN:
            raise ChannelError("Record length 1-%d" % MAX_RECLEN, "Q")
        self.table.pop(stream, None)                 # a stale entry (NEW, reset) goes
        if m == "r":
            if not self.fs.exists(path):
                raise ChannelError("Not found", "F")
            pos = 0
        elif m == "w":
            self.fs.write(path, 0, b"", True)
            pos = 0
        else:
            exists = self.fs.exists(path)
            if not exists:
                self.fs.write(path, 0, b"", True)
            pos = self.fs.size(path) if m == "a" and exists else 0
        self.table[stream] = Channel(path, m, binary, pos, reclen)

    def open_list(self, stream, names):
        """OPEN #n,"d:...": a read-only channel over a directory listing."""

        self.table.pop(stream, None)
        ch = Channel(None, "r", False, 0, 0)
        ch.mem = "".join(n + "\n" for n in names).encode()
        ch.count = len(names)
        self.table[stream] = ch

    def open_speech(self, stream, say):
        """OPEN #n,"v:": a write-only channel with no file. say(text) is
        called with each line printed to it, when its CR arrives."""

        self.table.pop(stream, None)
        ch = Channel(None, "w", False, 0, 0)
        ch.say = say
        self.table[stream] = ch

    def open_command(self, stream, run):
        """OPEN #n,"x:": a channel with no file. Each line printed to it is
        a command: run(line) gives the answer, which INPUT # then reads from
        the start, one line at a time. A new command replaces the answer;
        run raises ChannelError for one it doesn't know.

        The answer is bytes, or anything with len() and chunk(pos, n) (the
        bytes from pos, up to n of them), so it can be made as it is read
        (the dir listing is), not held in one piece."""

        self.table.pop(stream, None)
        ch = Channel(None, "r", False, 0, 0)
        ch.mem = b""
        ch.run = run
        self.table[stream] = ch

    def in_memory(self, stream):
        """Is stream open with no file behind it (d:, v:, x:)? Then reading
        and writing it never needs the card."""

        ch = self.table.get(stream)
        return ch is not None and ch.in_memory()

    def _command(self, ch, data):
        """x:: gather the line; at its CR, run it and put its answer up."""

        ch.line.extend(ch.text_out.feed(data))       # words, CR -> newline
        while True:
            k = ch.line.find(b"\n")
            if k < 0:
                return
            text, ch.line = bytes(ch.line[:k]), ch.line[k + 1:]
            text = text.decode().strip()
            if not text:
                continue                             # PRINT #4 alone: nothing to run
            ch.mem = b""                             # the last answer goes, whatever happens
            ch.pos = 0
            ch.text_in = TextIn()
            ch.eof_cr = False
            ch.last_raw = 10
            ch.mem = ch.run(text)

    def write_text(self, stream, lines):
        """CAT #s (#404): write text lines (str, printable ASCII) into the
        file open on stream, at its position, as if each had been printed to
        it with a CR: a text file gets LF line ends, a binary one the CRs, a
        record file one record a line (Report Q if a line is too long). Only
        a file opened to be written takes it; anything else is Q. Written in
        pieces of about 512 bytes, so a long listing is never one block and
        the file isn't opened once a line."""

        ch = self._get(stream)
        if ch.path is None or ch.mode == "r":
            raise ChannelError("Not a file open for writing", "Q")
        buf = bytearray()
        for ln in lines:
            buf.extend(ln.encode())
            buf.append(13)
            if len(buf) >= 512:
                self._data(ch, buf)
                buf = bytearray()
        if buf:
            self._data(ch, buf)

    def speaking(self, stream):
        """Is stream a speech channel? (It needs no card.)"""

        ch = self.table.get(stream)
        return ch is not None and ch.say is not None

    def _speak(self, ch, final=False):
        """Say the complete lines in ch.line (and, at close, the rest)."""

        while True:
            k = ch.line.find(b"\n")
            if k < 0:
                break
            text, ch.line = bytes(ch.line[:k]), ch.line[k + 1:]
            self._say(ch, text)
        if final and ch.line.strip():
            text, ch.line = bytes(ch.line), bytearray()
            self._say(ch, text)

    def _say(self, ch, text):
        if not text.strip():
            return
        try:
            ch.say(text.decode())
        except ValueError:                           # [NAME] that isn't an allophone
            raise ChannelError("Not an allophone", "Q")

    def _size(self, ch):
        return len(ch.mem) if ch.mem is not None else self.fs.size(ch.path)

    def _raw(self, ch, pos, n):
        m = ch.mem
        if m is None:
            return self.fs.read(ch.path, pos, n)
        if isinstance(m, bytes):
            return m[pos:pos + n]
        return m.chunk(pos, n)                       # an answer made as it is read (x: dir)

    def _get(self, stream):
        ch = self.table.get(stream)
        if ch is None:
            raise ChannelError("Stream not open", "O")
        return ch

    def _put(self, ch, pos, data):
        """Write data at pos; a gap past the end is filled with padding."""

        size = self.fs.size(ch.path)
        if pos > size:
            data = ch.pad() * (pos - size) + data
            pos = size
        self.fs.write(ch.path, pos, data, False)

    def _end_record(self, ch):
        """Close an open record: pad it to its length, move to the next one."""

        if ch.fill is not None:
            if ch.fill < ch.reclen:
                self._put(ch, ch.pos + ch.fill, ch.pad() * (ch.reclen - ch.fill))
            ch.pos += ch.reclen
            ch.fill = None

    def _seek(self, ch, n):
        if ch.reclen:
            self._end_record(ch)
        if n == 0:
            ch.query = True                          # INPUT #4;TAB 0;n: the count
            return
        ch.query = False
        ch.pos = (n - 1) * (ch.reclen or 1)
        ch.text_in = TextIn()
        ch.eof_cr = False
        ch.last_raw = 10

    def _data(self, ch, data):
        """Bytes to store (no TAB in them) at the channel's position."""

        if ch.run is not None:
            self._command(ch, data)
            return
        if ch.mode == "r":
            return                                   # INPUT #'s prompt items: dropped
        if ch.say is not None:
            ch.line.extend(ch.text_out.feed(data))   # words, CR -> newline
            self._speak(ch)
            return
        if ch.query:
            raise ChannelError("TAB 0 is only for reading", "Q")
        if not ch.reclen:
            out = bytes(data) if ch.binary else ch.text_out.feed(data)
            if out:
                self._put(ch, ch.pos, out)
                ch.pos += len(out)
            return
        for part in _split_cr(data):
            if part == b"\r":
                if ch.fill is None:
                    ch.fill = 0                      # PRINT #4;TAB n with no items: blank
                self._end_record(ch)
                continue
            out = part if ch.binary else ch.text_out.feed(part)
            if not out:
                continue
            fill = ch.fill or 0
            if fill + len(out) > ch.reclen:
                raise ChannelError("Longer than the record", "Q")
            self._put(ch, ch.pos + fill, out)
            ch.fill = fill + len(out)

    def write(self, stream, data):
        """What BASIC printed to the stream: data, and TAB as 23, low, high.
        A 23 inside a program line that LIST # sent is data (Listing)."""

        ch = self._get(stream)
        lst = ch.listing
        run = bytearray()
        for b in data:
            if ch.tab is not None:
                ch.tab.append(b)
                if len(ch.tab) == 2:
                    n = ch.tab[0] | ch.tab[1] << 8
                    ch.tab = None
                    if ch.say is None and ch.run is None:
                        self._seek(ch, n)            # TAB means nothing to speech or x:
                    if lst:
                        lst.reset()
            elif lst and lst.owns(b):
                run.append(b)
            elif b == 23:
                if run:
                    self._data(ch, run)
                    run = bytearray()
                ch.tab = []
            else:
                run.append(b)
        if run:
            self._data(ch, run)

    def read(self, stream, n):
        """Up to n bytes for the 2068, or b"" at the end of the file."""

        ch = self._get(stream)
        if ch.mode not in ("r", "u"):
            raise ChannelError("Opened for writing", "Q")
        size = self._size(ch)
        if ch.query:
            ch.query = False
            if ch.count is not None:
                return b"%d\r" % ch.count           # a listing: how many names
            r = ch.reclen or 1
            return b"%d\r" % ((size + r - 1) // r)
        if ch.reclen:
            self._end_record(ch)
            if ch.pos >= size:
                return b""
            raw = self.fs.read(ch.path, ch.pos, ch.reclen)
            raw = raw + ch.pad() * (ch.reclen - len(raw))
            ch.pos += ch.reclen
            return (raw if ch.binary else TextIn().feed(raw)) + b"\r"
        if ch.binary:
            data = self._raw(ch, ch.pos, min(n, max(0, size - ch.pos)))
            ch.pos += len(data)
            return data
        while True:
            if ch.pos >= size:
                if not ch.eof_cr and ch.last_raw not in (10, 13):
                    ch.eof_cr = True
                    return b"\r"                     # finish a last line that has no newline
                return b""
            raw = self._raw(ch, ch.pos, min(n, size - ch.pos))
            if not raw:
                return b""
            if ch.mode == "u":
                raw = _one_line(raw)                 # so a write after INPUT lands right after it
            ch.pos += len(raw)
            ch.last_raw = raw[-1]
            out = ch.text_in.feed(raw)               # never longer than raw
            if out:
                return out

    def close(self, stream):
        """Close it; closing a stream that isn't open is not an error.

        The stream leaves the table only AFTER any padding is written. If the
        write raises (no card, an SD error) the stream stays open: the fdd
        ROM's CLOSE # stops with the error before it frees its own side of
        the channel (CH_CLOSE_HOOK -> CH_STATUS -> C_FAIL in fddcmd.asm), so
        BASIC still has the stream open too, and CLOSE # can simply be tried
        again once the card is back."""

        ch = self.table.get(stream)
        if ch is not None and ch.reclen:
            self._end_record(ch)                     # PRINT #4;...; left one open
        if ch is not None and ch.say is not None:
            try:
                self._speak(ch, final=True)          # PRINT #4;"bye"; then CLOSE #4
            except (ChannelError, OSError):
                pass                                 # closing still closes (speech off too)
        self.table.pop(stream, None)

    def close_writes(self, stream):
        """Will close(stream) write to the file?

        Only when the stream has a record length and a record is part-written
        (PRINT #4;TAB n;"ab"; -- the trailing ';' leaves it open): close()
        then pads that record to its full length on the card. Every other
        close is bookkeeping only. The firmware asks first because the card
        is unmounted between commands and mounting it costs ~0.1-0.3 s, or
        fails with no card in -- and CLOSE # of anything else must work
        without one."""

        ch = self.table.get(stream)
        return ch is not None and bool(ch.reclen) and ch.fill is not None

    def close_all(self):
        self.table.clear()


def _split_cr(data):
    """data split around its CRs: [b"ab", b"\r", b"c"]."""

    out = []
    start = 0
    for i in range(len(data)):
        if data[i] == 13:
            if i > start:
                out.append(bytes(data[start:i]))
            out.append(b"\r")
            start = i + 1
    if start < len(data):
        out.append(bytes(data[start:]))
    return out


def _one_line(raw):
    """raw up to and including its first line end (CR, LF or CRLF)."""

    for i in range(len(raw)):
        if raw[i] == 10:
            return raw[:i + 1]
        if raw[i] == 13:
            if i + 1 < len(raw) and raw[i + 1] == 10:
                return raw[:i + 2]
            return raw[:i + 1]
    return raw
