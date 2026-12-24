"""Host-side test for the two listing styles (#525): TS/printer.LineText, as
LIST # to a file (TS/channels.py) and LLIST / LPRINT (TextCapture) use it.

  * plain and zmakebas text for every row of the table in the issue;
  * what LIST # "wz" writes compiles, with the vendored zmakebas, to the
    program it came from: a sample program, then random ones, with every
    character, graphic, control code and keyword in strings, REMs and code;
  * LLIST (keywords already spelled out) writes the same text as LIST #,
    whole or flushed in pieces;
  * zmakebas reads zmakebas-plus's names for the control codes, and refuses
    a name it doesn't know instead of writing a zero byte.

Run:  python3 src/test/listing_style_hosttest.py [seed]
"""

import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
ROOT = os.path.dirname(SRC)
sys.path.insert(0, SRC)
from TS import channels as C                                    # noqa: E402
from TS import printer as P                                     # noqa: E402

results = []


def check(cond, msg):
    results.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + msg)


class MemFS:
    def __init__(self):
        self.files = {}

    def exists(self, p):
        return p in self.files

    def size(self, p):
        return len(self.files[p])

    def read(self, p, pos, n):
        return bytes(self.files[p][pos:pos + n])

    def write(self, p, pos, data, truncate):
        f = bytearray() if truncate else self.files.setdefault(p, bytearray())
        f[pos:pos + len(data)] = data
        self.files[p] = f


def to_file(data, mode, chunk=0, reclen=0):
    fs = MemFS()
    ch = C.Channels(fs)
    ch.open(4, "l", mode, reclen)
    for i in range(0, len(data), chunk or len(data)):
        ch.write(4, data[i:i + (chunk or len(data))])
    ch.close(4)
    return bytes(fs.files["l"]).decode()


def spelled(data):
    """LIST #'s bytes as LLIST sends them: A5h-FFh as words. (The ROM leaves
    out a word's leading space after a space, and after LIST's >.)"""
    out = bytearray()
    skip = 0
    for b in data:
        if skip:
            skip -= 1
            out.append(b)
        elif b >= 0xA5:
            if out[-1:] not in (b" ", b">"):
                out.append(32)
            out += C.keyword(b).encode() + b" "
        else:
            skip = C.Listing.PARAMS.get(b, 0)
            out.append(b)
    return bytes(out)


def to_printer(data, z, flush=0, **kw):
    t = P.TextCapture()
    t.text.z = z
    for k, v in kw.items():
        setattr(t, k, v)
    out = b""
    for b in data:
        t.feed(b)
        if flush and len(t.buf) >= flush and not t.text.waiting():
            out += t.buf
            t.buf = bytearray()
    return (out + t.buf).decode()


def both(body, z, n=10):
    """One program line, as LIST # "w"/"wz" and as LLIST write it."""
    raw = b"%4d" % n + body + b"\r"
    return to_file(raw, "wz" if z else "w"), to_printer(spelled(raw), z)


def compile_(zmk, text, d):
    src = os.path.join(d, "l.bas")
    with open(src, "w", encoding="utf-8") as f:
        f.write(text)
    r = subprocess.run([zmk, "-n", "l", "-o", "-", src], capture_output=True, timeout=20)
    if r.returncode or r.stderr:
        return None, r.stderr.decode()
    prog = r.stdout[21 + 3:-1]                       # past the header block; its flag and check bytes
    lines = {}
    while prog:
        n, k = prog[0] << 8 | prog[1], prog[2] | prog[3] << 8
        lines[n] = visible(prog[4:4 + k - 1])
        prog = prog[4 + k:]
    return lines, ""


def visible(b):
    """A line without the hidden value after each number."""
    out = bytearray()
    i = 0
    while i < len(b):
        if b[i] == 14:
            i += 6
            continue
        k = 1 + C.Listing.PARAMS.get(b[i], 0)
        out += b[i:i + k]
        i += k
    return bytes(out)


REM, PRINT, LET = b"\xea", b"\xf5", b"\xf1"


def table():
    print("the table in #525")

    def row(name, body, plain, z, llist=True):
        p, q = both(body, False), both(body, True)
        good = p[0] == plain + "\n" and q[0] == z + "\n"
        if llist:
            good = good and p[0] == p[1] and q[0] == q[1]
        check(good, "%s%s" % (name, "" if good else " (%r %r)" % (p, q)))
    row("keywords, AT and TAB included", PRINT + b"\xac1,2;\xad5;a",
        "  10 PRINT AT 1,2; TAB 5;a", "  10 PRINT AT 1,2; TAB 5;a")
    row("{ | } ~ and (c) in a string", PRINT + b'"{|}~\x7f"', '  10 PRINT "{|}~\u00a9"', '  10 PRINT "{|}~\\*"')
    row("... and in a REM", REM + b"{|}~\x7f", "  10 REM {|}~\u00a9", "  10 REM {|}~\\*")
    row("... and as code: ON ERR, STICK, SOUND, FREE, RESET, DELETE",
        b"{\x7f:}1,2:\xf5~:\xf5|(1,1):\x0c1,2",
        "  10 ON ERR RESET : SOUND 1,2: PRINT FREE : PRINT STICK (1,1): DELETE 1,2",
        "  10 ON ERR RESET : SOUND 1,2: PRINT FREE : PRINT STICK (1,1): DELETE 1,2")
    row("a string's end puts them back", PRINT + b'"{";~', '  10 PRINT "{"; FREE ', '  10 PRINT "{"; FREE ')
    row("pound", PRINT + b'"`"', '  10 PRINT "\u00a3"', '  10 PRINT "`"')
    row("colors: dropped, or names", REM + b"\x14\x01a\x10\x04b\x11\x02\x12\x01\x13\x00\x15\x01", "  10 REM ab",
        "  10 REM \\{INVERSE 1}a\\{INK 4}b\\{PAPER 2}\\{FLASH 1}\\{BRIGHT 0}\\{OVER 1}")
    row("a color no name covers", REM + b"\x12\x08a", "  10 REM a", "  10 REM \\{0x12}\\{0x08}a")
    row("TAB code: spaces, or its name", REM + b"a\x17\x0d\x00b", "  10 REM a   b", "  10 REM a\\{TAB 13}\\{0x00}b")
    row("AT code: spaces to its column", REM + b"a\x16\x05\x0db", "  10 REM a   b", "  10 REM a\\{AT 5,13}b")
    row("comma code", REM + b"a\x06b", "  10 REM a" + " " * 6 + "b", "  10 REM a\\{COMMA}b")
    row("block graphics", REM + b"\x82\x8f\x86.", "  10 REM \u2598\u2588\u259a.", "  10 REM \\' \\::\\'..")
    row("UDGs", REM + b"\x90\xa4", "  10 REM ??", "  10 REM \\A\\U")
    row("backslash", REM + b"a\\b", "  10 REM a\\b", "  10 REM a\\\\b")
    row("a backslash or a spaced block ends the line", REM + b"a\\", "  10 REM a\\", "  10 REM a\\{0x5C}")
    row("  (the block)", REM + b"a\x82", "  10 REM a\u2598", "  10 REM a\\{0x82}")
    row("a keyword's code in a string", PRINT + b'"a\xf5"', '  10 PRINT "a PRINT "', '  10 PRINT "a\\{0xF5}"', llist=False)
    row("LIST's > at the current line", b">" + LET + b"a=~", "  10 LET a= FREE ", "  10 LET a= FREE ")
    row("> with colons and a color first", b">:\x10\x02" + LET + b"a=~", "  10 : LET a= FREE ", "  10 :\\{INK 2} LET a= FREE ")

    print("what isn't a listing")
    check(to_file(b"{x}~\r", "w") == "{x}~\n" and to_printer(b"{x}~\r", False) == "{x}~\n",
          "printed text: { } ~ are themselves")
    check(to_file(b"  50>x\r2026 REMARK {\r", "w") == "  50>x\n2026 REMARK {\n"
          and to_printer(b"  50>x\r2026 REMARK {\r", False) == "  50>x\n2026 REMARK {\n",
          "numbers at the start of a line are not a program line")
    check(to_printer(b"a\x17\x08\x00b\x16\x05\x0ac\r", False) == "a       b c\n", "plain LPRINT TAB and AT: spaces to the column")
    check(to_printer(b"a\\\r", True) == "a\\\\\n", "zmakebas: a printed backslash at a line's end stays \\\\")
    long = b"  10" + PRINT + b'"' + b"x" * 200 + b'"\r'
    check(to_printer(spelled(long), True).count("\n") == 1, "zmakebas: PRNSZ doesn't wrap a program line")
    p = to_printer(spelled(long), False)
    check([len(x) for x in p.split("\n")] == [80, 80, 53, 0], "plain: it does (%r)" % [len(x) for x in p.split("\n")])
    check(to_printer(b"x" * 100, True, cols=80).count("\n") == 1, "zmakebas: and it wraps anything else")

    print("the file modes")

    def q(mode, reclen=0):
        try:
            to_file(b"a\r", mode, 0, reclen)
        except C.ChannelError as e:
            return e.args[1]
    check(q("wz") is None and q("AZ") is None and q("zw") is None, "wz and az, either case")
    check([q(m) for m in ("rz", "uz", "wbz", "z")] == ["Q"] * 4 and q("wz", 32) == "Q",
          "Q: z with r, u, b, a record length")
    fs = MemFS()
    ch = C.Channels(fs)
    ch.open(4, "l", "w")
    ch.write(4, b"  10>")
    ch.write(4, bytes([23, 1, 0]))
    ch.write(4, REM + b"x\r")
    check(bytes(fs.files["l"]) == b"REM x\n", "a position in the middle: the > before it isn't looked for (%r)"
          % bytes(fs.files["l"]))


CODE = [b for b in range(0xA5, 0x100) if C.keyword(b) not in ("REM", "BIN", "DEF FN")] + [12, 123, 124, 125, 126, 127]


def literal(rnd, n):
    """n random characters for a string or a REM."""
    out = bytearray()
    for _ in range(n):
        k = rnd.randrange(8)
        if k == 0:
            c = rnd.randrange(16, 24)
            out.append(c)
            for _ in range(C.Listing.PARAMS[c]):
                out.append(rnd.choice((0, 1, 2, 9, 31, rnd.randrange(256))))
        elif k == 1:
            out.append(rnd.randrange(0x80, 0xA5))
        elif k == 2:
            out.append(rnd.choice((0x5C, 0x5C, 0x7B, 0x7D, 0x7F, 0x40, 0x25, 0x60, 6, 0x23)))
        elif k == 3:
            out.append(rnd.randrange(0xA5, 0x100))
        else:
            c = rnd.randrange(32, 128)
            out.append(39 if c == 34 else c)
    return bytes(out)


def program(rnd, lines):
    """{number: bytes}: random statements, as the 2068 stores them."""
    prog = {}
    n = 0
    for _ in range(lines):
        n += rnd.randrange(1, 9999 // lines)
        out = bytearray()
        for i in range(rnd.randrange(1, 4)):
            if i:
                out += b":"
            out.append(rnd.choice(CODE))
            for _ in range(rnd.randrange(4)):
                out += rnd.choice((b"a", b"z$", b"12", b"1.5", b"(x)", b"\xceg(x)=x", bytes([rnd.choice(CODE)]),
                                   b'"' + literal(rnd, rnd.randrange(9)) + b'"', b"\x10\x02"))
                out += rnd.choice((b";", b",", b"+", b"*"))
        if rnd.randrange(3) == 0:
            out += b":\xea" + literal(rnd, rnd.randrange(1, 30))
        prog[n] = bytes(out)
    return prog


def list_bytes(prog, current=None):
    return b"".join(b"%4d" % n + (b">" if n == current else b"") + b + b"\r" for n, b in prog.items())


def round_trip(seed):
    print("LIST # \"wz\", compiled by zmakebas, is the program it came from (seed %d)" % seed)
    d = tempfile.mkdtemp()
    zmk = os.path.join(d, "zmakebas")
    subprocess.run(["cc", "-w", "-o", zmk, os.path.join(ROOT, "tools", "zmakebas", "zmakebas.c"), "-lm"], check=True)
    rnd = random.Random(seed)
    bad = None
    split = True
    for k in range(60):
        prog = program(rnd, 40)
        raw = list_bytes(prog, rnd.choice(list(prog)))
        text = to_file(raw, "wz", rnd.choice((0, 1, 7, 255)))
        split = split and text == to_file(raw, "wz")
        got, err = compile_(zmk, text, d)
        if got != prog:
            n = next((n for n in prog if not got or got.get(n) != prog[n]), None)
            bad = (err, n, prog.get(n), got and got.get(n), [x for x in text.split("\n") if x[:4] == "%4d" % (n or 0)])
            break
    check(bad is None, "60 random programs of 40 lines%s" % ("" if bad is None else ": %r" % (bad,)))
    check(split, "the same text however the bytes are split")

    same = pieces = True
    for k in range(30):
        prog = {n: b for n, b in program(rnd, 40).items()
                if not any(c >= 0xA5 for part in (b.split(b'"')[1::2] + [b.partition(b"\xea")[2]]) for c in part)
                and b[0] in range(0xA5, 256) and C.keyword(b[0]).split()[0] in P.STATEMENTS}
        raw = list_bytes(prog, rnd.choice(list(prog)))
        for z in (True, False):
            want = to_file(raw, "wz" if z else "w")
            got = to_printer(spelled(raw), z, cols=0)
            if got != want and same:
                same = False
                print([(a, b) for a, b in zip(want.split("\n"), got.split("\n")) if a != b][:1])
            pieces = pieces and got == to_printer(spelled(raw), z, 16, cols=0)
    check(same, "LLIST writes the same text")
    check(pieces, "  also when it is flushed in pieces")

    print("zmakebas: names for the control codes")

    def one(s):
        got, err = compile_(zmk, "10 " + s + "\n", d)
        return got[10] if got else err
    check(one("REM \\{INK 4}x\\{paper 9}\\{ FLASH 1 }\\{BRIGHT 0}\\{INVERSE 1}\\{OVER 1}")
          == b"\xea\x10\x04x\x11\x09\x12\x01\x13\x00\x14\x01\x15\x01", "INK .. OVER, any case")
    check(one("REM \\{COMMA}\\{AT 5, 10}\\{TAB 8}\\{0x00}x") == b"\xea\x06\x16\x05\x0a\x17\x08\x00x", "COMMA, AT, TAB")
    check(one("\\{INK 2}PRINT \"\\{INVERSE 1}a\"") == b'\x10\x02\xf5"\x14\x01a"', "before a keyword, and in a string")
    check(one("REM \\\\{INK 4}") == b"\xea\\{INK 4}", "after \\\\ it is text")
    check("unknown name" in one("REM \\{INKY 4}"), "an unknown name is an error")
    check(all("bad value" in one("REM \\{%s}" % s) for s in ("INK 10", "OVER 2", "AT 5", "AT 24,0", "TAB 32", "INK", "COMMA 1", "INK 2x")),
          "a value out of range too")


def main():
    table()
    round_trip(int(sys.argv[1]) if len(sys.argv) > 1 else 525)
    ok = all(results)
    print("\n%s (%d checks)" % ("ALL PASS" if ok else "FAILURES", len(results)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
