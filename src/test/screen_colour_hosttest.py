"""Host-side test: colour on the CAT listing and the tpi:info screen, and the
SD sizes in units that fit the card (2026-10-02).

  * catalog.space_pair: kB / MB / GB chosen from the total, so the 256 MB
    cards the boards ship with read "240 MB", not "0.2346GB".
  * SEND_MSG2(colour=True) passes INK, PAPER, FLASH, BRIGHT, INVERSE and
    OVER (10h-15h) with a value RST 10h takes, 0 and 3 included (ROM 2.3's
    string reader passes values through, #228), at zero width: a
    32-character row with codes in it still ends in exactly one CR. A value
    RST 10h would refuse is dropped with its code. Without colour=True every
    attribute code is dropped, as before.
  * CAT_COLOUR: blue bar over the path and card line, cyan column titles,
    the dashed line gone, folders as "folder", index numbers on
    cyan chips; any other text goes through unchanged.
  * #370: coloured ink always comes with its own paper (blue and red text
    on white), so a blue or red screen doesn't hide it. The rest of the
    text, folders included, is INK 9 (black or white to suit the screen's
    paper), never the user's own ink, and each listing ends back in the
    screen's own colours.
  * GETINFO: the cyan badge on a blue strip; with no SD card the strip
    and the card's "none" turn red. Nothing mounted is not a warning.
    The Board line comes from the board module (board.LABEL): the v2
    board's line is unchanged, the v3 card no longer says V2.2.

Run:  python3 src/test/screen_colour_hosttest.py
"""

import os
import re
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import process_cmd_hosttest as P                                # noqa: E402

results = []


def check(cond, msg):
    results.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + msg)


def plain(m):
    """The text without its colour codes."""
    return re.sub("[\x10\x11].", "", m)


def codes(m):
    """[(code, value), ...] in order."""
    return [(ord(a), ord(b)) for a, b in re.findall("([\x10\x11])(.)", m)]


def readable(m):
    """#370: no coloured ink on the user's own paper. A code sequence that
    sets INK 0-7 while PAPER is 8 (the screen's paper, which may be the same
    colour) fails, as does ink the same as its paper. INK 8 and 9 are fine:
    the user's ink, or the contrast one."""
    paper = 8
    for code, v in codes(m):
        if code == 0x11:
            paper = v
        elif v < 8 and (paper == 8 or paper == v):
            return False
    return True


def own_ink(m):
    """#370: the characters a listing prints in the user's own ink (INK 8),
    stripped of spaces. Black on a blue screen is hard to read, so the
    listings print their plain text with INK 9 and leave INK 8 for after."""
    ink, out = 8, []
    for part in re.split("([\x10\x11].)", m):
        if len(part) == 2 and part[0] in "\x10\x11":
            if part[0] == "\x10":
                ink = ord(part[1])
        elif ink == 8:
            out.append(part)
    return "".join(out).replace(" ", "").replace("\r", "")


def screen(m):
    """What the 2068 shows: lines of at most 32 characters (codes take no
    room; a CR ends a line; a 33rd character starts a new one)."""
    lines, cur = [], ""
    for ch in plain(m):
        if ch == "\r":
            lines.append(cur)
            cur = ""
            continue
        if len(cur) == 32:
            lines.append(cur)
            cur = ""
        cur += ch
    if cur:
        lines.append(cur)
    return lines


def test_space(c):
    print("catalog.space_pair: units from the total")
    for total, free, want in ((251_658_240, 247_463_936, ("240 MB", "236 MB")),
                              (15_931_539_456, 13_207_225_344, ("14.8 GB", "12.3 GB")),
                              (1_441_792, 745_472, ("1.4 MB", "0.7 MB")),
                              (512_000, 10_240, ("500 kB", "10 kB"))):
        got = c.space_pair(total, free)
        check(got == want, "%d / %d bytes -> %s" % (total, free, got))
    line = "SD: %s; free: %s" % c.space_pair(15_931_539_456, 13_207_225_344)
    check(len(line) <= 32, "the largest card's CAT line fits the 32 columns (%r)" % line)


def send2(t, msg, colour):
    out = []
    t.CMD_PUT = lambda b: out.append(b)
    t.MQ_READY = lambda: None
    t.CMD_DRAIN = lambda: None
    t.MQ = types.SimpleNamespace(rx_fifo=lambda: 0, tx_fifo=lambda: 0, get=lambda: 0)
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, ROM_VERSION="2.1")
    t.SEND_MSG2(msg, 1, False, colour)
    return bytes(out[4:])                                         # past 86h, st, CR, CR


def test_send_msg2(t):
    print("SEND_MSG2: colour codes")
    row = "\x11\x01" + "A" * 32 + "\x11\x08" + "B" * 32
    got = send2(t, row, True)
    # Codes right after column 32 go out before the row's CR (they belong to
    # the row that just filled, so a Scroll? prompt there is not printed in
    # its colors); the screen shows the same either way.
    check(got == b"\x11\x01" + b"A" * 32 + b"\x11\x08\r" + b"B" * 32 + b"\r\x03",
          "kept, zero width: each 32-character row still ends in one CR (%r)" % got)
    got = send2(t, row, False)
    check(got == b"A" * 32 + b"\r" + b"B" * 32 + b"\r\x03",
          "without colour=True: dropped with their value, as before (%r)" % got)
    got = send2(t, "\x10\x00a\x11\x03b\x10\x09c\x12\x01d", True)
    check(got == b"\x10\x00a\x11\x03b\x10\x09c\x12\x01d\x03",
          "INK 0, PAPER 3, INK 9 and FLASH 1 kept: ROM 2.3's reader takes any value (#228) (%r)" % got)
    got = send2(t, "\x10\x0aa\x12\x02b\x14\x08c", True)
    check(got == b"abc\x03",
          "INK 10, FLASH 2, INVERSE 8 dropped: RST 10h would give Report K (%r)" % got)
    got = send2(t, "abc\x10\x01def\r", True)
    check(got == b"abc\x10\x01def\r\x03", "a short line with a code: one CR, no extra (%r)" % got)


def test_cat_colour(t):
    print("CAT_COLOUR")
    rows = ["<GAMES>               " + "%10s" % "0 B",
            "000 manic.tap         " + "%10s" % "47.00 kB",
            "    readme.txt        " + "%10s" % "3.00 kB"]
    lista = t.DIR_HEADER("SD: 240 MB; free: 236 MB", "/GAMES") + "".join(rows)
    out = t.CAT_COLOUR(lista)
    lines = screen(out)
    check(lines[:3] == ["Path:/GAMES".ljust(32), "SD: 240 MB; free: 236 MB".ljust(32),
                        "File Name                   Size"],
          "the header's three lines; the dashed line gone (%r)" % lines[:4])
    check(lines[3] == "<GAMES>                   folder", "a folder's size reads 'folder' (%r)" % lines[3])
    check(lines[4:] == [rows[1], rows[2]], "file rows unchanged as text (%r)" % lines[4:])
    cs = codes(out)
    check(cs[:4] == [(0x11, 1), (0x10, 7), (0x11, 5), (0x10, 9)],
          "blue bar with white text, then cyan titles with contrast ink (%r)" % cs[:4])
    check(t.PLAIN_ + "<GAMES>" in out and t.BLUE_ not in out, "the folder in contrast ink, like the files (#370)")
    check(readable(out), "no coloured ink on the screen's paper (#370)")
    i = out.index("000")
    check(out[i - 4:i] == "\x11\x05\x10\x09" and out[i + 3:i + 7] == t.PLAIN_,
          "the index on a cyan chip, then the screen's paper with contrast ink")
    check(own_ink(out) == "" and out.endswith(t.NORMAL_),
          "no text in the user's own ink; back to it at the end (#370, %r)" % own_ink(out))
    check(all(v not in (0, 3) for _, v in cs), "no value the ROM can't take (%r)" % cs)
    for text in ("CACHED", "File:/advent.tap" + " " * 16 + "x"):
        check(t.CAT_COLOUR(text) == text, "not a folder listing (%r...): unchanged" % text[:12])
    out = t.CAT_COLOUR(t.DIR_HEADER("x", "/") + "Directory is empty\r")
    check(screen(out)[3] == "Directory is empty", "an empty folder still says so (%r)" % screen(out)[3:4])


def test_info(t):
    print("GETINFO")
    sent = []
    t.SEND_MSG2 = lambda msg, st, exp=True, colour=False: sent.append((msg, colour))
    t.SD_PROBE = lambda *a: True
    t.os = types.SimpleNamespace(statvfs=lambda p: (4096, 4096, 352, 182))
    t.gc = types.SimpleNamespace(mem_free=lambda: 108_544, collect=lambda: None)
    t.files = ["a.tap"] * 9
    t.sd_space = (251_658_240, 247_463_936)
    t.public_fname = lambda n=0: "manic.tap"
    t.public_path = lambda n=0: "/GAMES"
    t.isTapMounted = lambda: False
    t.getBoot = lambda: (2, 1)
    t.getDock = lambda: (2, 4)
    t.BUILD_VERSION = "b7a2e91 (main)"

    def run(sd, mounted):
        t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, FW_VERSION="2.1", ROM_VERSION="2.1", LOG_LEVEL=2,
                                      sd_present=sd, append=False, VERBOSE=True,
                                      f_name="/sd/TAP/GAMES/manic.tap" if mounted else "",
                                      tap_idx=0, offset_tbl=[])
        del sent[:]
        t.GETINFO(bytearray(10), "D..tpi:info")
        return sent[-1]

    msg, colour = run(True, True)
    lines = screen(msg)
    check(colour, "sent with colour=True")
    check(lines[0] == " TS-Pico  interface status      ", "the title line (%r)" % lines[0])
    check(codes(msg)[:4] == [(0x11, 5), (0x10, 9), (0x11, 1), (0x10, 7)],
          "cyan badge, then the blue strip (%r)" % codes(msg)[:4])
    want = {"Flash     1.4 MB, 0.7 MB free", "SD card   240 MB, 236 MB free",
            "Mounted   manic.tap", "Path      /GAMES", "Files     9",
            "Append    off   Verbose on", "Boot      2,1   Dock 2,4", "Build     b7a2e91 (main)",
            "Free RAM  106 kB"}
    missing = want - set(lines)
    check(not missing, "the values, in the new units (missing: %r)" % sorted(missing))
    check(all(len(l) <= 32 for l in lines) and len(lines) <= 22,
          "every line fits, %d lines (the 22-line page)" % len(lines))
    check(all(v not in (0, 3) for _, v in codes(msg)), "no value the ROM can't take")
    check(not re.search("\x10\x02", msg), "nothing missing: no red")
    check(readable(msg), "labels in blue on white paper, never on the screen's (#370)")

    t.isTapMounted = lambda: True
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, FW_VERSION="2.1", ROM_VERSION="2.1", LOG_LEVEL=2, sd_present=True,
                                  append=False, VERBOSE=True, f_name="/sd/TAP/Manic.tap", tap_idx=2,
                                  offset_tbl=[[0, 19, " Y", "manic     "], [21, 20, " N", "Program"],
                                              [43, 19, " Y", "manicscr  "], [64, 6914, " N", "Code block"]])
    del sent[:]
    t.GETINFO(bytearray(10), "D..tpi:info")
    lines = screen(sent[-1][0])
    t.isTapMounted = lambda: False
    check("Block     02:manicscr:Code block" in lines and all(len(l) <= 32 for l in lines),
          "a header before a Code block: one Block line, not 34 characters wrapped (emulator, 2026-10-04)")

    msg, _ = run(False, False)
    lines = screen(msg)
    check(codes(msg)[2] == (0x11, 2), "no SD card: the strip is red (%r)" % (codes(msg)[2],))
    check("SD card   none" in lines and "Mounted   none" in lines, "both say none")
    check(readable(msg), "the red none on white paper (#370)")
    check(own_ink(msg) == "" and msg.endswith(t.NORMAL_),
          "values in contrast ink, never the user's own; back to it at the end (#370, %r)" % own_ink(msg))
    check(msg.count(t.RED_ + "none") == 1 and t.RED_ + "none" + t.PLAIN_ + "\r" in msg.split("SD card")[1][:40],
          "only the card's none is red: nothing mounted is not a warning")
    msg, _ = run(True, False)
    check(codes(msg)[2] == (0x11, 1) and "\x10\x02" not in msg,
          "card in, nothing mounted: blue strip, no red")


def test_info_board(t):
    print("GETINFO: the Board line from board.LABEL")
    import ast
    sent = []
    t.SEND_MSG2 = lambda msg, st, exp=True, colour=False: sent.append(msg)
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, FW_VERSION="2.3.1", ROM_VERSION="2.3", LOG_LEVEL=2, sd_present=True,
                                  append=False, VERBOSE=False, f_name="", tap_idx=0, offset_tbl=[])

    def board_line(board):
        saved, t.board = t.board, board
        try:
            del sent[:]
            t.GETINFO(bytearray(10), "D..tpi:info")
        finally:
            t.board = saved
        lines = [l for l in screen(sent[-1]) if l.startswith("Board")]
        return lines[0] if len(lines) == 1 else lines

    check(t.board.NAME == "v2", "on the host tspico gets board_v2 (%r)" % t.board.NAME)
    got = board_line(t.board)
    check(got == "Board     V2.2  Log level 2", "v2: the line as it always was (%r)" % got)

    # board_v3 imports tsbus, so its LABEL is read from the source.
    src = open(os.path.join(HERE, "..", "TS", "board_v3.py")).read()
    v3 = [n.value.value for n in ast.parse(src).body if isinstance(n, ast.Assign)
          and [getattr(x, "id", None) for x in n.targets] == ["LABEL"]]
    check(v3 == ["V3"], "board_v3.LABEL is V3 (%r)" % v3)
    got = board_line(types.SimpleNamespace(LABEL=v3[0] if v3 else "?"))
    check(got == "Board     V3    Log level 2", "v3: its own name, Log level in the same column (%r)" % got)
    got = board_line(types.SimpleNamespace(LABEL="V12.345"))
    check(got == "Board     V12.34Log level 2" and len(got) <= 32,
          "a label longer than 6 is cut: the line still fits 32 columns (%r)" % got)


def test_tapdir(t):
    print("CAT \">\" (TAPDIR_COLOUR)")
    head = ("File:%-27s" % "/GAMES/manic.tap") + "Pointer at block: 02, Append:off"
    blocks = [[0, 19, " Y", "manic     "], [21, 1236, " N", "Program"],
              [1259, 19, " Y", "manicscr  "], [1280, 6914, " N", "Code block"]]
    rows = [(">" if i == 2 else " ") + "%02d %6s  %5s %s  %-10s" % (i, e[0], e[1], e[2], e[3])
            for i, e in enumerate(blocks)]
    text = head + "Blk  Start   Len  Hdr?  Desc.   " + "-" * 32 + "".join(rows)
    out = t.TAPDIR_COLOUR(text, False)
    lines = screen(out)
    check(lines[:3] == [head[:32], head[32:], "Blk  Start   Len  Hdr?  Desc.   "] and len(lines) == 3 + 4,
          "header on two bar lines and the titles; the dashed line gone (%r)" % lines[:4])
    check(lines[3:] == rows, "block rows unchanged as text")
    cs = codes(out)
    check(cs[:4] == [(0x11, 1), (0x10, 7), (0x11, 5), (0x10, 9)], "blue bar, cyan titles (%r)" % cs[:4])
    i = out.index(rows[2])
    check(out[i - 4:i] == "\x11\x06\x10\x09", "the block LOAD reads next is on a yellow row")
    i0 = out.index(rows[0][3:])
    check(out[i0 - 2:i0] == "\x10\x01" and out[out.index(rows[1][3:]) - 2:out.index(rows[1][3:])] == "\x10\x09",
          "headers in blue, data in contrast ink")
    check(own_ink(out) == "" and out.endswith(t.NORMAL_), "no text in the user's own ink (#370, %r)" % own_ink(out))
    check(t.BLUE_ + rows[0][3:] in out and readable(out), "headers on white paper (#370)")
    check(all(v not in (0, 3) for _, v in cs), "no value the ROM can't take")
    hrows = [" 00 Program       1236 manic     ", ">02 Code block    6914 manicscr  "]
    hrows = [r[:32] for r in hrows]
    out = t.TAPDIR_COLOUR(head + "Blk Type         Len  Name      " + "-" * 32 + "".join(hrows), True)
    check(screen(out)[3:] == hrows and "\x11\x06\x10\x09" + hrows[1] in out, "the CODE 1 view: same rules")
    empty = head + "Blk  Start   Len  Hdr?  Desc.   " + "-" * 32 + "<empty file>\r"
    check(screen(t.TAPDIR_COLOUR(empty, False))[3] == "<empty file>", "an empty file still says so")
    check(t.TAPDIR_COLOUR(" --  No .TAP file mounted!  --  ", False) == " --  No .TAP file mounted!  --  ",
          "nothing mounted: plain")


def test_listmenu(t):
    print("The tpi:cd menu (ListMenu)")
    out = []
    t.CMD_PUT = lambda b: out.append(b if isinstance(b, int) else ord(b))
    t.MQ_READY = lambda: None
    t.CMD_DRAIN = lambda: None
    t.CMD_KEY = lambda: 78                                       # N: quit at the first prompt
    t.MQ = types.SimpleNamespace(rx_fifo=lambda: 0, tx_fifo=lambda: 0, get=lambda: 0)
    t.ListMenu(["GAMES", "UTILS"], "Path:/", "  Directory Name",
               "Change to dir", "Changing dir to: ")
    text = "".join(chr(b) for b in out[2:])                      # past 86h and the status
    lines = screen(text.split("\x00")[0])
    check(lines[2] == "Path:/".ljust(32) and lines[3].startswith("  Directory Name") and lines[3].endswith("1 of 1"),
          "the path on the bar line, the titles with the page (%r)" % lines[2:4])
    check(lines[4] == "0 GAMES" and "-" * 30 not in text, "rows follow the titles; no dashed line (%r)" % lines[4:6])
    check("\x11\x05\x10\x090" + t.PLAIN_ in text, "the choice letter on a cyan chip")
    check(own_ink(text) == "", "no text in the user's own ink (#370, %r)" % own_ink(text))
    check(t.PLAIN_ + " GAMES\r" in text and readable(text), "a folder in contrast ink, like any entry (#370)")
    check(all(v not in (0, 3) for _, v in codes(text)), "no value the ROM can't take")


def test_polish(t):
    print("Small polish (v1.29 hardware pass)")
    check(all(len(l) <= 32 for l in t.NO_CARD_MSG.split("\r")),
          "the no-card message breaks before 'try again', not mid-word (%r)" % t.NO_CARD_MSG)
    for stamp, want in (("b7a2e91 (main)", "b7a2e91 (main)"),
                        ("650565f (micropython-1-29)", "650565f (micropytho..)"),
                        ("unknown", "unknown")):
        check(t.BUILD_FIT(stamp, 22) == want, "Build line %r -> %r" % (stamp, t.BUILD_FIT(stamp, 22)))


def main():
    P.install_fakes()
    ext = types.ModuleType("dev_extcmd")
    ext.EXT_SA_FUNCT = {}
    sys.modules["dev_extcmd"] = ext
    import TS.tspico as t
    from TS import catalog
    t.TLM_ENABLED = False
    t.time = P.FakeTime()
    test_space(catalog)
    test_send_msg2(t)
    test_cat_colour(t)
    test_info(t)
    test_info_board(t)
    test_tapdir(t)
    test_listmenu(t)
    test_polish(t)
    ok = all(results)
    print("\n%s (%d checks)" % ("ALL PASS" if ok else "FAILURES", len(results)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
