"""Host-side test for LOAD "tpi:name" in ZX48 mode -- CPython, no Pico.

Runs the PRODUCTION TS.tspico.ZX_TPI (and LOAD_TPI, which it shares with
TS-2068 mode) against a Z80 that follows the ZX v3 ROM
(src/rom/patches/tspico-zx48-v3.asm; its Z80 code is checked in
rom_zx48_hosttest.py): after 'T' it waits for READY, sends op, length and
the name, waits for READY again, and reads status, length and message.
The PIO is load_ts_hosttest's (4-deep FIFOs, auto-busy, put() into a full
TX fails the test). MOUNT_FILE is stubbed; the folder listing is faked.

What it pins:
  * a name, any case, or a listing number mounts the file: status FFh
    (0 OK) and the message;
  * the reply's first bytes are in TX before READY (the ROM reads the
    instant it sees it), and the rest follows without an empty read;
  * a missing file -> F (0Eh), a .ROM -> Q (19h), SAVE "tpi:..." -> Q, a
    failed mount -> Q, each with its message;
  * SAVE "tpi:close" (v3 and v4 ROMs): 0 OK, nothing mounted, and a file a
    ZX SAVE left to be mounted (#488) is not mounted after it;
  * a name that stops half-way: no reply, nothing mounted, no hang;
  * every reply starts on a new line (#486): TAB 0 in front of a message,
    TAB 0, a space and a CR in front of the listing, as a piece of its own;
  * a TAP a ZX SAVE replaced is mounted again before the next 2068 command
    (#488), and a mount that fails answers the Z80 nothing by itself;
  * ZX48_IO dispatches 'T' to ZX_TPI in both copies of the firmware.

Run:  python3 src/test/zx48_tpi_hosttest.py
"""

import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import process_cmd_hosttest as P                                # noqa: E402
import load_ts_hosttest as L                                    # noqa: E402

READY = L.READY
results = []
pieces_seen = []                     # v4: each piece as the ROM read it, the lead left out
LINE = b"\x17\x00\x00"               # TAB 0: to the start of a line, if not at one (#486)
GAP = LINE + b" \r"                  # ... and one blank line, for the listing
lead_seen = [b""]                    # what the last reply started with


def check(cond, msg):
    results.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + msg)


def z80_tpi(name, op=1, stop_at=None):
    """The v3 ROM after its 'T' (ZX48_IO has taken it). op with bit 7 set
    is the v4 ROM, which reads the reply in pieces (length, bytes ... 0)."""
    st = yield ("wait", READY, 20000)
    if st is None:
        return ("J", None)
    wire = [op, len(name)] + list(name.encode())
    for i, b in enumerate(wire):
        if stop_at is not None and i == stop_at:
            yield ("stop",)
        yield L.out(0x0E, b)
    st = yield ("wait", READY, 200000)
    if st is None:
        return ("J", None)
    status = yield ("in",)
    n = yield ("in",)
    msg = bytearray()
    del pieces_seen[:]
    while True:
        piece = bytearray()
        for _ in range(n):
            piece.append((yield ("in",)))
        msg += piece
        if piece:
            pieces_seen.append(bytes(piece))
        if not op & 0x80 or not n:
            break
        n = yield ("in",)                   # v4: the next piece's length, 0 = the end
    return (status, bytes(msg))


def main():
    P.install_fakes()
    import TS.tspico as t
    import TS.tspico_io as tio
    t.TLM_ENABLED = False
    ft = L.FakeTime()
    t.time = ft
    tio.time = ft

    pio = L.FakePIO()
    mounted = []
    ok_mount = [True]

    def mount(path, remounting=False):
        mounted.append(path)
        return ok_mount[0]
    t.MOUNT_FILE = mount
    checked = []
    t.LISTING_CHECK = lambda: checked.append(1)      # the card's folder unchanged

    def run(name, stale=False, **kw):
        P.fresh(t, pio)
        t.files = ["Manic.tap", "Jetpac.TAP", "zx.rom"]
        t.TSP.listing_stale = stale
        pio.tx, pio.rx, pio.y = [], [], 0            # the 'T' dropped READY
        pio.tx_at_ready = []
        del mounted[:]
        pio.run(z80_tpi(name, **kw))
        nxt = t.ZX_TPI()
        pio.finish()
        return unlead(pio.result), nxt

    def unlead(r):
        """The reply without what it starts with (kept in lead_seen), so the
        checks below read as the message. v4: the lead is the first piece."""
        lead_seen[0] = b""
        if not r or r[1] is None:
            return r
        for lead in (GAP, LINE):
            if r[1].startswith(lead):
                lead_seen[0] = lead
                if pieces_seen and pieces_seen[0] == lead:
                    del pieces_seen[0]
                return (r[0], r[1][len(lead):])
        return r

    try:
        print('LOAD "tpi:MANIC.TAP"')
        r, nxt = run("MANIC.TAP")
        check(r == (0xFF, b"File mounted OK MANIC.TAP") and nxt == -1,
              "0 OK and the message (%r)" % (r,))
        check(mounted == ["/sd/TAP/Manic.tap"], "mounted the file as listed (%s)" % mounted)
        at = pio.tx_at_ready[-1] if pio.tx_at_ready else []
        check(at == [0xFF, 3 + 25, 0x17, 0x00],
              "status, length and the first bytes were in TX before READY (%s)" % at)
        check(lead_seen[0] == LINE,
              "the message starts with TAB 0: a new line unless already at the start of one (#486)")
        check(not pio.tx and pio.dropped == 0, "TX empty afterwards, nothing dropped")

        print("the reply loop calls ZX_ROOM only when TX is full")
        # On MicroPython v1.29 a ZX_ROOM call for every byte cost ~49 us, more
        # than the ROM's ~45 us a byte, and the message came out garbled.
        # (The fake Z80 reads a byte on every FIFO query, so asking the FIFO
        # again from in here would change what we measure: count calls.)
        calls = []
        real_room = t.ZX_ROOM

        def counting_room(mq, ms):
            calls.append(1)
            return real_room(mq, ms)
        t.ZX_ROOM = counting_room
        try:
            r, nxt = run("MANIC.TAP")
        finally:
            t.ZX_ROOM = real_room
        n = 2 + len(r[1])
        check(r[0] == 0xFF and len(calls) * 4 < n,
              "ZX_ROOM only when TX is full, not per byte (%d calls for a %d-byte reply)" % (len(calls), n))

        print('LOAD "tpi:1" -- a number from the listing')
        r, _ = run("1")
        check(r[0] == 0xFF and mounted == ["/sd/TAP/Jetpac.TAP"], "mounted Jetpac.TAP (%r)" % (r,))

        print("names the 2068 can't type: '?' and '*' as wildcards")
        real_files = ["Manic.tap", "Jetpac.TAP", "zx.rom"]
        t_files_orig = list(real_files)

        def run_files(files, name):
            P.fresh(t, pio)
            t.files = files
            t.TSP.listing_stale = False
            pio.tx, pio.rx, pio.y = [], [], 0
            pio.tx_at_ready = []
            del mounted[:]
            pio.run(z80_tpi(name))
            nxt = t.ZX_TPI()
            pio.finish()
            return unlead(pio.result)

        fs = ["{game}.tap", "(game).tap", "jet~1.tap", "Manic.tap"]
        r = run_files(fs, "?game?.tap")
        check(r[0] == 0xFF and mounted == ["/sd/TAP/{game}.tap"],
              "?game?.tap (as CAT shows {game}.tap) mounts it, not (game).tap (%r %s)" % (r, mounted))
        r = run_files(fs, "jet?1.tap")
        check(r[0] == 0xFF and mounted == ["/sd/TAP/jet~1.tap"], "jet?1.tap mounts jet~1.tap (%s)" % mounted)
        r = run_files(fs, "*.tap")
        check(r[0] == 0x0E and r[1].startswith(b"4 files match: *.tap") and not mounted,
              "*.tap matches four: F, use the number, nothing mounted (%r)" % (r,))
        r = run_files(fs, "?nothing?")
        check(r[0] == 0x0E and r[1].startswith(b"File does not exist") and not mounted, "no match: F")

        print("errors")
        del checked[:]
        r, _ = run("nothere.tap")
        check(r == (0x0E, b"File does not exist: nothere.tap") and not mounted and checked == [1],
              "missing: the card's folder looked at once, then F (%r)" % (r,))
        real_check = t.LISTING_CHECK

        def added_on_a_mac():
            t.files.append("new.tap")
        t.LISTING_CHECK = added_on_a_mac
        r, _ = run("new.tap")
        t.LISTING_CHECK = real_check
        check(r[0] == 0xFF and mounted == ["/sd/TAP/new.tap"],
              "a file put on the card since the last listing: found on that look, mounted (%r)" % (r,))
        r, _ = run("zx.rom")
        check(r == (0x19, b"Only .tap files in ZX48 mode: zx.rom") and not mounted,
              "a .ROM: Q, not mounted (%r)" % (r,))
        r, _ = run("dir", op=0)
        check(r[0] == 0x19 and r[1] == b'SAVE "tpi:dir" needs ZX ROM v4' and not mounted,
              'SAVE "tpi:dir" from a v3 ROM: Q, and why (%r)' % (r,))
        r, _ = run("x", op=2)
        check(r[0] == 0x19 and r[1].startswith(b"Only LOAD"), "VERIFY: Q (%r)" % (r,))
        r, _ = run("MANIC.TAP", op=0x81)
        check(r == (0xFF, b"File mounted OK MANIC.TAP") and mounted == ["/sd/TAP/Manic.tap"],
              "a v4 LOAD (op 81h): the same mount, its message as one piece (%r)" % (r,))
        check(lead_seen[0] == LINE and pieces_seen == [b"File mounted OK MANIC.TAP"],
              "v4: TAB 0 is a piece of its own in front of it (%s)" % pieces_seen)
        check(bytes(t.ZX_PIECES(b"")) == b"\x00\x00" and bytes(t.ZX_PIECES(b"", LINE)) == b"\x00\x00",
              "no text: no pieces, and no lead either (the ROM then prints nothing)")

        print('SAVE "tpi:dir" from the v4 ROM: the listing in pieces')
        real = {n: getattr(t, n) for n in ("ACTIVATE_SD", "DEACTIVATE_SD", "ACTIVATE_MQ", "CATALOG_TEXT")}
        steps = []
        big = t.DIR_HEADER("40 files, 0 dirs", "/TAP") + "".join(
            "%03d %-18s%10s" % (i, "GAME%02d.TAP" % i, "47 kB") for i in range(40))
        t.ACTIVATE_SD = lambda *a: steps.append("ACTIVATE_SD")
        t.DEACTIVATE_SD = lambda: steps.append("DEACTIVATE_SD")
        t.ACTIVATE_MQ = lambda *a: (steps.append("ACTIVATE_MQ"), setattr(t, "MQ", pio))
        t.CATALOG_TEXT = lambda arg: (steps.append("CATALOG %r" % arg), (big, t._1_OK))[1]
        try:
            r, nxt = run("dir", op=0x80)
            want = t.CAT_COLOUR(big).encode()
            check(r[0] == 0xFF and r[1] == want and len(want) > 1300 and nxt == -1,
                  "0 OK and all %d bytes of CAT's coloured listing, over the 255 one piece holds" % len(want))
            check(lead_seen[0] == GAP,
                  "the listing starts with TAB 0, a space and a CR: a new line and one blank line (#486)")
            check(steps == ["ACTIVATE_SD", "CATALOG ''", "DEACTIVATE_SD", "ACTIVATE_MQ"],
                  "the card is read and the bus handed back (%s)" % steps)
            check(not pio.tx and pio.dropped == 0, "TX empty afterwards, nothing dropped")
            check(all(0 < len(p) <= 255 for p in pieces_seen)
                  and all(p[0] == 0x11 for p in pieces_seen[1:]),
                  "%d pieces of at most 255, each after the first starting with PAPER (%s)"
                  % (len(pieces_seen), [len(p) for p in pieces_seen]))

            def on_cyan(pieces):
                # The Spectrum's view (#373): the ROM's CHAN_OPEN before each
                # piece runs TEMPS, so every piece starts in the user's colours.
                shown, paper, code = [], None, None
                for p in pieces:
                    paper, code = None, None
                    for b in p:
                        if code is not None:
                            paper = b if code == 0x11 else paper
                            code = None
                        elif 0x10 <= b <= 0x15:
                            code = b
                        elif paper == 5:
                            shown.append(chr(b))
                return "".join(shown)
            bad = []
            for rows in range(30, 46):           # the cuts land on every column of a row somewhere
                lst = t.DIR_HEADER("%d files, 0 dirs" % rows, "/TAP") + "".join(
                    "%03d %-18s%10s" % (i, "G%02d.TAP" % i, "1 kB") for i in range(rows))
                t.CATALOG_TEXT = lambda arg, lst=lst: (lst, t._1_OK)
                run("dir", op=0x80)
                if on_cyan(pieces_seen) != lst[64:96] + "".join("%03d" % i for i in range(rows)):
                    bad.append(rows)
            check(not bad, "every index number and the titles on cyan, wherever 255 falls (bad: %s)" % bad)
            t.CATALOG_TEXT = lambda arg: (steps.append("CATALOG %r" % arg), (big, t._1_OK))[1]
            del steps[:]
            run("DIR games", op=0x80)
            check(steps[1] == "CATALOG 'games'", "SAVE \"tpi:dir games\": the argument goes to CATALOG (%s)" % steps)
            t.CATALOG_TEXT = lambda arg: ("Not found: x", t._3_F_Invalid_file)
            r, _ = run("dir x", op=0x80)
            check(r == (0x0E, b"Not found: x"), "a CATALOG error: its report and message (%r)" % (r,))
        finally:
            for n, v in real.items():
                setattr(t, n, v)
        ok_mount[0] = False
        r, _ = run("manic.tap")
        ok_mount[0] = True
        check(r == (0x19, b"Error mounting file: manic.tap"), "a failed mount: Q (%r)" % (r,))

        print("a file a ZX SAVE has just written (the listing is stale)")
        # SAVE_ZX sets TSP.listing_stale instead of re-reading the folder
        # while the Spectrum may already be sending; ZX_TPI re-reads it
        # before matching the name. Found on hardware 2026-10-02.
        real = {n: getattr(t, n) for n in ("ACTIVATE_SD", "DEACTIVATE_SD", "ACTIVATE_MQ", "DIR_FILES", "os")}
        steps = []

        def dir_files():
            steps.append("DIR_FILES")
            t.files = ["Manic.tap", "Jetpac.TAP", "zx.rom", "q.tap"]
            return True
        t.ACTIVATE_SD = lambda *a: steps.append("ACTIVATE_SD")
        t.DEACTIVATE_SD = lambda: steps.append("DEACTIVATE_SD")
        t.ACTIVATE_MQ = lambda *a: (steps.append("ACTIVATE_MQ"), setattr(t, "MQ", pio))
        t.DIR_FILES = dir_files
        t.os = types.SimpleNamespace(chdir=lambda p: steps.append("chdir " + p))
        try:
            r, nxt = run("q.tap", stale=True)
            check(r[0] == 0xFF and mounted == ["/sd/TAP/q.tap"],
                  "the just-saved file is found and mounted (%r, %s)" % (r, mounted))
            check(steps == ["ACTIVATE_SD", "chdir /sd/TAP", "DIR_FILES", "DEACTIVATE_SD", "ACTIVATE_MQ"]
                  and not t.TSP.listing_stale,
                  "re-read once, bus handed back, flag cleared (%s)" % steps)
            del steps[:]
            r, nxt = run("q.tap")
            check(not steps and r[0] == 0x0E, "not stale: no re-read (and q.tap isn't listed) (%r)" % (r,))

            def no_card(*a):
                raise OSError(19, "no SD card")
            t.ACTIVATE_SD = no_card
            del steps[:]
            r, nxt = run("manic.tap", stale=True)
            check(r[0] == 0xFF and steps == ["DEACTIVATE_SD", "ACTIVATE_MQ"],
                  "no card for the re-read: carries on with the old listing, bus handed back (%s)" % steps)
        finally:
            for n, v in real.items():
                setattr(t, n, v)

        print("the next 2068 command re-reads a stale listing first")
        seen = []
        real = {n: getattr(t, n) for n in ("REFRESH_LISTING",)}
        t.REFRESH_LISTING = lambda: (seen.append("refresh"), setattr(t.TSP, "listing_stale", False))
        try:
            for stale in (True, False):
                del seen[:]
                text = b"tpi:dir"
                mq = P.FakeMQ(P.make_body(text))
                P.fresh(t, mq)
                t.TSP.listing_stale = stale
                t.PROCESS_CMD(P.make_pre(text), {"TPI:DIR": lambda pre, cmd: seen.append("DIR")}, {})
                want = ["refresh", "DIR"] if stale else ["DIR"]
                check(seen == want, "stale=%s: %s (%s)" % (stale, " then ".join(want), seen))
        finally:
            for n, v in real.items():
                setattr(t, n, v)

        print("a TAP a ZX SAVE replaced is mounted again where the Z80 waits (#488)")
        # The mount is a copy in /TMP, so after SAVE "x" over the mounted
        # x.tap LOAD "" went on loading the old program, in ZX48 mode and
        # back in TS-2068 mode. SAVE_ZX names the file (TSP.mount_stale;
        # zx48_io_hosttest); these are the three places that mount it.
        seen = []
        real = {n: getattr(t, n) for n in ("REFRESH_LISTING", "REMOUNT_STALE")}
        t.REFRESH_LISTING = lambda: (seen.append("refresh"), setattr(t.TSP, "listing_stale", False))
        t.REMOUNT_STALE = lambda: (seen.append("remount"), setattr(t.TSP, "mount_stale", ""))
        try:
            for stale in ("/sd/TAP/q.tap", ""):
                del seen[:]
                text = b"tpi:tapdir"
                mq = P.FakeMQ(P.make_body(text))
                P.fresh(t, mq)
                t.TSP.listing_stale = bool(stale)
                t.TSP.mount_stale = stale
                t.PROCESS_CMD(P.make_pre(text), {"TPI:TAPDIR": lambda pre, cmd: seen.append("TAPDIR")}, {})
                want = ["refresh", "remount", "TAPDIR"] if stale else ["TAPDIR"]
                check(seen == want, "a 2068 command, stale=%r: %s (%s)" % (stale, " then ".join(want), seen))
        finally:
            for n, v in real.items():
                setattr(t, n, v)

        real = {n: getattr(t, n) for n in ("ACTIVATE_SD", "DEACTIVATE_SD", "ACTIVATE_MQ", "FORGET_MOUNT")}
        steps = []
        remount_arg = []

        def mount_as(path, remounting=False):
            remount_arg.append(remounting)
            return mount(path, remounting)
        t.MOUNT_FILE = mount_as
        t.DEACTIVATE_SD = lambda: steps.append("DEACTIVATE_SD")
        t.ACTIVATE_MQ = lambda *a: steps.append("ACTIVATE_MQ")
        t.FORGET_MOUNT = lambda: steps.append("FORGET_MOUNT")
        t.led = types.SimpleNamespace(value=lambda *a: None)
        try:
            P.fresh(t, P.FakeMQ())
            t.TSP.mount_stale = "/sd/TAP/q.tap"
            del mounted[:]
            ok = t.REMOUNT_STALE()
            check(ok is True and mounted == ["/sd/TAP/q.tap"] and remount_arg == [True]
                  and t.TSP.mount_stale == "" and not steps and not t.MQ.tx_log,
                  "REMOUNT_STALE mounts it as a remount (a failure unmounts), clears the name, "
                  "sends nothing (%s)" % mounted)

            def gone(path, remounting=False):
                raise OSError(19, "no SD card")
            t.MOUNT_FILE = gone
            t.TSP.mount_stale = "/sd/TAP/q.tap"
            ok = t.REMOUNT_STALE()
            check(ok is False and steps == ["FORGET_MOUNT", "DEACTIVATE_SD", "ACTIVATE_MQ"]
                  and t.TSP.mount_stale == "" and not t.MQ.tx_log,
                  "no card: nothing left mounted, the bus handed back, not tried again (%s)" % steps)
            t.MOUNT_FILE = mount_as

            # At a 2068 LOAD's pre-header the ROM reads the pre-load status
            # with no wait; the mount rebuilds the SM and empties TX.
            for unread, want in ((False, []), (True, [1])):
                mq = P.StuckMQ(tx_pending=(1,)) if unread else P.FakeMQ()
                P.fresh(t, mq)
                t.TSP.mount_stale = "/sd/TAP/q.tap"
                puts = []
                mq.put = puts.append
                t.REMOUNT_FOR_LOAD()
                check(puts == want and t.TSP.mount_stale == "",
                      "at a 2068 LOAD: the pre-load status %s (%s)"
                      % ("was not read, so it is put back" if unread else "was read: nothing put", puts))
        finally:
            for n, v in real.items():
                setattr(t, n, v)
            t.MOUNT_FILE = mount

        # ZX48_IO itself: 'L' with a stale mount, then a plain 'L', then the
        # exit byte. The loaders and the bus are stubbed; the order is the test.
        real = {n: getattr(t, n) for n in ("REMOUNT_STALE", "LOAD_ZX", "MQX")}
        real_board = (t.board.make_mq, t.board.restart_mq)
        real_gc = t.gc
        t.gc = types.SimpleNamespace(collect=lambda: None, mem_free=lambda: 0)   # CPython's has no mem_free
        t.busy = False
        t.MQX = lambda *a: None
        t.board.restart_mq = lambda mq: None
        t.LOAD_ZX = lambda mq, tsp: (seen.append("LOAD_ZX"), (mq, tsp, "", -1))[1]
        try:
            for slow_ms, want in ((0, ["remount", "LOAD_ZX", "LOAD_ZX"]),
                                  (4000, ["remount", "LOAD_ZX"])):
                mq = P.FakeMQ([76, 76, 14])
                t.board.make_mq = lambda mq=mq: mq
                P.fresh(t, mq)
                t.TSP.ZX_TAPE_COMPAT = False
                t.TSP.zx48 = True
                t.TSP.mount_stale = "/sd/TAP/q.tap"
                del seen[:]

                def remount(slow_ms=slow_ms):
                    seen.append("remount")
                    t.TSP.mount_stale = ""
                    ft.ms += slow_ms
                t.REMOUNT_STALE = remount
                t.ZX48_IO(bytearray(10))
                check(seen == want and t.TSP.zx48 is False,
                      "ZX48_IO, a re-mount of %d ms at the 'L': %s (%s)" % (
                          slow_ms, "mounted, then the block; the next 'L' just loads" if not slow_ms
                          else "past the ROM's READY wait: no block sent to nobody; its next 'L' is served",
                          seen))
        finally:
            for n, v in real.items():
                setattr(t, n, v)
            t.board.make_mq, t.board.restart_mq = real_board
            t.gc = real_gc

        print('SAVE "tpi:close"')
        real_forget = t.FORGET_MOUNT
        real_remove = t.os.remove
        removed = []

        def forget():
            t.TSP.f_name = "/sd/TAP/Manic.tap"       # run() starts from a fresh TSP: mount one here
            t.TSP.offset, t.TSP.tap_idx, t.TSP.append = 321, 4, True
            t.os.remove = removed.append
            try:
                real_forget()
            finally:
                t.os.remove = real_remove
        t.FORGET_MOUNT = forget
        real_fresh = P.fresh

        def fresh_stale(*a, **kw):
            r = real_fresh(*a, **kw)
            t.TSP.mount_stale = "/sd/TAP/q.tap"
            return r
        P.fresh = fresh_stale
        try:
            for rom, op, name in (("v4", 0x80, "close"), ("v3", 0, "close"), ("v4", 0x80, "CLOSE ")):
                del removed[:]
                r, nxt = run(name, op=op)
                check(r == (0xFF, b"Unmounting file.") and nxt == -1 and lead_seen[0] == LINE,
                      "%s ROM, %r: 0 OK and the message on its own line (%r)" % (rom, name, r))
                check(t.TSP.f_name == "" and (t.TSP.offset, t.TSP.tap_idx, t.TSP.append) == (0, 0, False)
                      and "/TMP/temp.tap" in removed and not mounted,
                      "nothing mounted, the pointer at the start, the flash copy gone")
                check(t.TSP.mount_stale == "", "a file a ZX SAVE left to be mounted is dropped")
            del removed[:]
            for name, op in (("close", 0x81), ("closed", 0x80), ("close", 0x82)):
                r, _ = run(name, op=op)
                check(r[0] != 0xFF and not removed and t.TSP.mount_stale,
                      "op %d %r is not a close (%r)" % (op & 0x7F, name, r))
        finally:
            P.fresh = real_fresh
            t.FORGET_MOUNT = real_forget

        print("the name stops half-way")
        r, nxt = run("manic.tap", stop_at=5)
        check(not mounted and nxt == -1 and not pio.tx, "no reply, nothing mounted, no hang")

        print("  PASS  no put() into a full TX FIFO (FakePIO raises if one happens)")
    except L.PutWouldBlock as e:
        check(False, str(e))

    print("ZX48_IO dispatches 'T'")
    for name in ("TS/tspico.py", "dev_tspico.py"):
        src = open(os.path.join(SRC, name), encoding="utf-8").read().replace("\r", "")
        body = src[src.index("def ZX48_IO("):]
        check("elif a == 84:" in body and "nxt = ZX_TPI()" in body, "%s: 'T' -> ZX_TPI" % name)

    print("the mount and the dispatcher (#488), in both copies")
    for name in ("TS/tspico.py", "dev_tspico.py"):
        src = open(os.path.join(SRC, name), encoding="utf-8").read().replace("\r", "")
        body = src[src.index("def MOUNT_FILE("):src.index("def NEW_HDR(")]
        code = "\n".join(ln.split("#")[0] for ln in body.splitlines())
        check("UNMOUNT(" not in code and code.count("FORGET_MOUNT()") == 2,
              "%s: a failed mount forgets the mount without answering the Z80 (UNMOUNT is tpi:close)" % name)
        check('TSP.mount_stale = ""' in code, "%s: a mount clears the stale name" % name)
        loop = src[src.index("def TS2068_IO("):src.index("def ZX48_IO(")]
        k = [i for i in range(len(loop)) if loop.startswith("LOAD_SERVE(pre, MQ, TSP)", i)]
        check(len(k) == 2 and all("REMOUNT_FOR_LOAD()" in loop[i - 260:i] for i in k),
              "%s: both 2068 LOAD branches re-mount a stale mount before LOAD_SERVE" % name)

    ok = all(results)
    print("\n%s (%d checks)" % ("ALL PASS" if ok else "FAILURES", len(results)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
