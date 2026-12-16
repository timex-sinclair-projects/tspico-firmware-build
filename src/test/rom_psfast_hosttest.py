"""ROM 2.5's string reader (PS_FAST, fddcmd.asm) in the Z80 interpreter.

EXROM 045Fh (PRINT_STRING_FROM_PICO, functions 81h, 82h, 86h and 88h) jumps
to PS_READ, which in ROM 2.5 jumps to PS_FAST: it reads the Pico's text into
a 32-byte buffer on the stack and prints each piece with HOME's PR-STRING
(21DBh) through one crossing (X_CALL, xcross.asm), instead of one crossing a
character through PRINT_A. This runs src/rom/TSPICO-25.ROM's own bytes, from
045Fh, on rom_bankapi_hosttest's 2068 (and rom_xcross_hosttest's late-switch
card), against a scripted Pico on port 0Eh; HOME's RST 10h (0010h) is a RET
that records A. It checks, for texts that put control codes, their value
bytes, 00h and 03h on every side of a piece's edge:

    the characters RST 10h gets: the bytes before the terminator, in order,
        the same as PS_READ's rules give (a code's value bytes pass whatever
        they are; only 00h and 03h end the text; 80h-FFh print)
    no byte read past the terminator
    the exit: the caller's A back, carry clear on 00h, set on 03h
    SP back where it was; SCR_CT FFh at every character and the program's
        count back at the end (#455)
    HOME in chunks 0-1 for every character, the EXROM back after
    the pacing: never two INs closer than the ZX ROM's 217 T-states
    the cost: T-states a character with RST 10h a RET, printed for the record

Run:
    python3 src/test/rom_psfast_hosttest.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import rom_bankapi_hosttest as B                                 # noqa: E402
from rom_bankapi_hosttest import Machine, DONE                   # noqa: E402
import rom_xcross_hosttest as X                                  # noqa: E402

PRINT_STRING_FROM_PICO = 0x045F
SCR_CT = 0x5C8C
TOP = 0x5F80                    # the machine stack (chunk 2)
ZX_IN_T = 217                   # the ZX ROM's TPI_CMD: T-states from one IN to the next
PIECE = 32
results = []


def check(cond, msg):
    results.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + msg)


def model(text):
    """PS_READ's rules: (the bytes RST 10h gets, how many are read, carry)."""
    out, i, due = [], 0, 0
    while True:
        b = text[i]
        i += 1
        if due:
            due -= 1
        elif b == 0x00:
            return out, i, False
        elif b == 0x03:
            return out, i, True
        elif 0x10 <= b <= 0x15:
            due = 1
        elif b in (0x16, 0x17):
            due = 2
        out.append(b)


def run(rom, text, wide=False, late=None, board=True, a=0x5A, scr_ct=7):
    m = X.machine(rom, board=board, wide=wide, late=late)
    cpu = m.cpu
    reads, printed, bad = [], [], []
    stream = list(text) + [0xEE] * 8            # past the end: must not be read

    def port_in(port):
        if port & 0xFF == 0x0E:
            reads.append(cpu.t)
            return stream[len(reads) - 1]
        return m.port_in(port)

    def hook(pc):
        if pc == 0x0010:
            home = (m.behind() == 0 if late else True) and m.hsr & 3 == 0
            if not home or m.ram[SCR_CT] != 0xFF:
                bad.append((cpu.a, m.hsr, m.ram[SCR_CT]))
            printed.append(cpu.a)

    cpu.port_in = port_in
    cpu.fetch_hook = hook
    m.home[0x0010] = 0xC9                      # RST 10h: a RET (the print is HOME's own)
    m.ram[SCR_CT] = scr_ct
    cpu.a, cpu.f = a, 0x00
    cpu.iff = False
    cpu.sp = TOP
    cpu.push(DONE)
    cpu.pc = PRINT_STRING_FROM_PICO
    t0, n = cpu.t, 0
    while cpu.pc != DONE:
        cpu.step()
        n += 1
        if n > 2_000_000:
            raise RuntimeError("runaway at %04X" % cpu.pc)
    gaps = [y - x for x, y in zip(reads, reads[1:])]
    return dict(printed=printed, read=len(reads), carry=bool(cpu.f & 1), a=cpu.a,
                sp=cpu.sp, scr_ct=m.ram[SCR_CT], bad=bad, gap=min(gaps) if gaps else None,
                t=cpu.t - t0, back=m.hsr & 3 == 3 and m.dec & 0x80)


def texts():
    """(name, bytes): each ends in 00h or 03h."""
    t = [("empty", b"\x00"), ("empty, 03h", b"\x03"),
         ("one letter", b"A\x00"),
         ("a whole piece", bytes(range(0x41, 0x41 + PIECE)) + b"\x00"),
         ("a piece and one", b"x" * (PIECE + 1) + b"\x03"),
         ("three pieces", bytes(0x20 + i % 90 for i in range(3 * PIECE)) + b"\x00"),
         ("INK 0, PAPER 3", b"\x10\x00\x11\x03ok\x00"),
         ("AT 0,3 and TAB 3,0", b"\x16\x00\x03\x17\x03\x00!\x03"),
         ("graphics and tokens", bytes([0x80, 0x8F, 0x90, 0xA5, 0xFF]) + b"\x00"),
         ("CRs", b"\r\r line\r\x00")]
    # a code and its values across the piece's edge, at every offset
    for code, vals in ((0x11, b"\x03"), (0x16, b"\x00\x03"), (0x17, b"\x03\x00")):
        for k in range(PIECE - 3, PIECE + 1):
            t.append(("%02Xh at %d" % (code, k), b"y" * k + bytes([code]) + vals + b"z\x00"))
    # a terminator exactly at a piece's edge
    t.append(("00h at the edge", b"e" * PIECE + b"\x00"))
    t.append(("03h at the edge", b"e" * (2 * PIECE) + b"\x03"))
    # a CAT row as CAT_COLOUR builds it
    row = b"\x11\x05\x10\x09001\x11\x07\x10\x00 MANIC.TAP          41234"
    t.append(("CAT rows", row * 5 + b"\r\x00"))
    return t


def main():
    rom = open(B.ROM, "rb").read()
    ex = rom[0x4000:]
    check(ex[0x377F] == 0xC3, "PS_READ (377Fh) is a JP (to PS_FAST): ROM 2.5's reader")
    check(rom[0x21DB:0x21E4] == bytes.fromhex("78b10bc81a13d718f7"),
          "HOME 21DBh is PR-STRING")

    for wide, late, board in ((False, None, True), (False, None, False), (True, None, True),
                              (False, (40, 300), True)):
        tag = ("64 col, " if wide else "") + ("no board, " if not board else "") + \
              ("late switch, " if late else "")
        ok = {"out": [], "read": [], "exit": [], "sp": [], "scr": [], "map": [], "gap": []}
        for name, text in texts():
            want, nread, carry = model(text)
            r = run(rom, text, wide=wide, late=late, board=board)
            if r["printed"] != want:
                ok["out"].append(name)
            if r["read"] != nread:
                ok["read"].append(name)
            if r["carry"] != carry or r["a"] != 0x5A:
                ok["exit"].append(name)
            if r["sp"] != TOP:
                ok["sp"].append(name)
            if r["scr_ct"] != 7:
                ok["scr"].append(name)
            if r["bad"] or not r["back"]:
                ok["map"].append(name)
            if r["gap"] is not None and r["gap"] < ZX_IN_T:
                ok["gap"].append("%s (%d T)" % (name, r["gap"]))
        n = len(texts())
        check(not ok["out"], tag + "the characters RST 10h gets are PS_READ's, %d texts %s" % (n, ok["out"]))
        check(not ok["read"], tag + "nothing read past the terminator %s" % ok["read"])
        check(not ok["exit"], tag + "A back, carry clear on 00h, set on 03h %s" % ok["exit"])
        check(not ok["sp"], tag + "SP back as it was %s" % ok["sp"])
        check(not ok["scr"], tag + "SCR_CT: the program's count back at the end %s" % ok["scr"])
        check(not ok["map"], tag + "every character with HOME in chunks 0-1 and SCR_CT FFh; "
              "the EXROM back at the end %s" % ok["map"])
        check(not ok["gap"], tag + "no two reads closer than the ZX ROM's %d T %s" % (ZX_IN_T, ok["gap"]))

    text = b"A" * 640 + b"\x00"
    r = run(rom, text)
    per = r["t"] / 640
    print("\n  cost: %.0f T a character beyond RST 10h's own (%d characters, no board); "
          "PS_READ's was 1,063" % (per, 640))
    check(per < 400, "under 400 T a character beyond RST 10h (%.0f)" % per)

    print("\n%d/%d passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
