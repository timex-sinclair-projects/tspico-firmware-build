"""The direct crossing's hardware test (basic/SD/TAP/test/xcross.bas) in the
Z80 interpreter: the part of it that can be checked without a 2068.

    the DATA lines in xcross.bas are xcross.asm assembled (tools/xcross-hw.py
    check), so the program on the card is the source in the repo
    USR 60000 (LAT) on rom_xcross_hosttest's late card: each switch's byte
    says when the card followed, for a card that is not late and for five
    that are; the map, FFh, the interrupt state and IY come back as they were
    USR 60003 (SNAP) and USR 60006 (CHK)
    tools/xcross-hw.py reads the saved block back as the program wrote it

Run (needs sjasmplus):
    python3 src/test/xcross_hw_hosttest.py
"""

import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

import rom_bankapi_hosttest as B                                 # noqa: E402
from rom_bankapi_hosttest import Machine                         # noqa: E402
from rom_xcross_hosttest import Late                             # noqa: E402

spec = importlib.util.spec_from_file_location("xcross_hw", os.path.join(ROOT, "tools", "xcross-hw.py"))
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)

LAT, SNAP, CHK = 60000, 60003, 60006
FRAMES = 0x5C78
SLACK = 7                                 # the interpreter times a whole instruction
results = []


def check(cond, msg):
    results.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + msg)


def machine(rom, code, late):
    m = Late(rom, *late, board=False) if late else Machine(rom, board=False)
    Machine.every.remove(m)               # it runs code at 60000, by design
    m.hsr, m.dec = 0, 0x06                # HOME, and a video mode to keep
    m.ram[T.ORG:T.ORG + len(code)] = code
    return m


def main():
    rom = open(B.ROM, "rb").read()
    code = T.assemble()
    check(T.bas_code() == code, "xcross.bas's DATA lines are xcross.asm assembled (%d bytes)" % len(code))
    check(T.ORG + len(code) <= T.RES, "the code ends below the results (61000)")

    for late in (None, (0, 0), (3, 3), (10, 20), (40, 200), (300, 30), (1500, 2500)):
        m = machine(rom, code, late)
        m.call(LAT)
        raw = m.ram[T.RES + T.RAW:T.RES + T.RAW + 1024]
        ok = True
        for k in range(4):                # E0 H0 E1 H1: chunk 0's probe, then chunk 1's
            v = set(raw[k::4])
            d = late[k // 2] if late else 0
            i = min(v)
            ok = ok and len(v) == 1 and T.switch_t(i) >= d - SLACK and (i == 0 or T.switch_t(i - 1) < d + SLACK)
        back = m.hsr == 0 and m.dec == 0x06 and m.cpu.iff and m.cpu.iy == 0x5C3A and m.cpu.pc == B.DONE
        check(ok and back, "LAT, the card %s: the four bytes of each trial say so (%s); F4h, FFh, IY and EI as they were" % (
            "%d and %d T late" % late if late else "not late", " ".join(str(raw[k]) for k in range(4))))

    m = machine(rom, code, None)
    m.ram[FRAMES:FRAMES + 3] = bytes([0x11, 0x22, 0x33])
    m.call(SNAP)
    m.ram[FRAMES:FRAMES + 3] = bytes([0x44, 0x55, 0x66])
    m.call(SNAP)
    at = T.RES + T.SNAPS
    check(bytes(m.ram[at:at + 6]) == bytes([0x11, 0x22, 0x33, 0x44, 0x55, 0x66]) and m.cpu.b == 0 and m.cpu.c == 0 and m.cpu.iff,
          "SNAP: FRAMES' three bytes, one after another from 62300; BC 0, interrupts on")
    for i in range(0x4000, 0x5800):
        m.ram[i] = (i * 7) & 0xFF
    m.ram[0x5800] = 0xFF                  # the attributes are not in the sum
    m.call(CHK)
    check(m.cpu.b << 8 | m.cpu.c == sum((i * 7) & 0xFF for i in range(0x4000, 0x5800)) & 0xFFFF,
          "CHK: BC is the sum of the display file's 6144 bytes")

    # The block the program saves, as a tape, back through the tool.
    m = machine(rom, code, (40, 200))
    m.call(LAT)
    for f in ((1, 0, 0), (26, 0, 0), (0x00, 0x01, 0x00), (0xFF, 0xFF, 0x01)):
        m.ram[FRAMES:FRAMES + 3] = bytes(f)
        m.call(SNAP)
    h = T.RES
    m.ram[h:h + 11] = bytes([245, 0, 1, 0xBE, 0x19, 0x06, 0x2E, 2, 1, 0xA5, 0])
    data = bytes(m.ram[T.RES:T.RES + T.RES_LEN])
    blk = lambda flag, body: (len(body) + 2).to_bytes(2, "little") + bytes([flag]) + body + bytes([0])
    with tempfile.NamedTemporaryFile(suffix=".tap", delete=False) as f:
        f.write(blk(0, bytes(17)) + blk(0xFF, data))
    r = T.decode(T.tape_data(f.name))
    os.remove(f.name)
    check(r["rom"] == 245 and r["done"] and r["path"] == (2, 0, 0x19BE) and r["info"] == (1, 1, 0x2E06)
          and r["frames"] == [1, 26, 256, 0x1FFFF] and set(r["raw"][0::4]) == {5} and set(r["raw"][2::4]) == {6},
          "tools/xcross-hw.py reads the saved block: the header, the switches and FRAMES")

    print("\n%d/%d passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
