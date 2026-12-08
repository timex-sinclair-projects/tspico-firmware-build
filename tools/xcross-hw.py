#!/usr/bin/env python3
"""The direct crossing on hardware: the computer's side of
basic/SD/TAP/test/xcross.bas (docs/reference/rom/exrom-fdd.md, "The direct
crossing").

    python3 tools/xcross-hw.py data                    # xcross.asm -> the .bas's DATA lines
    python3 tools/xcross-hw.py check                   # do they agree? (exit 1 if not)
    python3 tools/xcross-hw.py report xcres.tap [watch.log]

A run, with the 2068 on and the card's USB cable in (each step is
tools/pico-serial.py's; the firmware is stopped while files move):

    ./tools/build-basic.sh
    python3 tools/pico-serial.py break
    python3 tools/pico-serial.py run "import json; c = json.load(open('/config.ini')); c['TELEMETRY'] = True; json.dump(c, open('/config.ini', 'w'))"
    python3 tools/pico-serial.py run --sd "import os; os.remove('/sd/TAP/xcres.tap')"    # if a run left one
    python3 tools/pico-serial.py put --sd "SD card/TAP/test/xcross.tap" /TAP/xcross.tap
    python3 tools/pico-serial.py softreset
    python3 tools/pico-serial.py watch --seconds 600 > watch.log &

    on the 2068:  LOAD "xcross"      and wait for XCROSS DONE; then stop the watch

    python3 tools/pico-serial.py break
    python3 tools/pico-serial.py get --sd /TAP/xcres.tap xcres.tap
    python3 tools/pico-serial.py softreset
    python3 tools/xcross-hw.py report xcres.tap watch.log

Telemetry gives the report the Pico's clock (each command's PROCESS_CMD
lines); without watch.log it reports the switch and the screens only. Put
TELEMETRY back to false afterwards if it was. To compare two ROMs, run it
again on the other one: on the v3 card write that ROM to /slots/F01.bin and
power-cycle the 2068; on the v2 board put it on the card as a .ROM, mount it,
LOAD "" for the ROM loader, write it to an SRAM slot and boot that slot (a
power cycle goes back to flash slot 1).

`data` and `check` need sjasmplus.
"""

import argparse
import collections
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASM = os.path.join(ROOT, "basic", "SD", "TAP", "test", "xcross.asm")
BAS = os.path.join(ROOT, "basic", "SD", "TAP", "test", "xcross.bas")

ORG = 60000
RES, RES_LEN = 61000, 1500          # what the program saves
RAW = 61200 - RES                   # LAT's 1,024 bytes
SNAPS = 62300 - RES                 # SNAP's FRAMES, 3 bytes each
CLOCK = 3528000                     # the 2068's Z80, Hz


def assemble():
    """xcross.asm's bytes."""
    if shutil.which("sjasmplus") is None:
        sys.exit("sjasmplus not found. Install with: brew install sjasmplus")
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run(["sjasmplus", "--nologo", ASM], cwd=d, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit("sjasmplus failed on xcross.asm:\n" + r.stdout + r.stderr)
        with open(os.path.join(d, "xcross.bin"), "rb") as f:
            return f.read()


def data_lines(code):
    out = [" 9000 DATA %d" % len(code)]
    for i in range(0, len(code), 16):
        out.append(" %d DATA %s" % (9010 + i // 16 * 10, ",".join(str(b) for b in code[i:i + 16])))
    return out


def split_bas():
    """The .bas up to its DATA, and the DATA lines it has."""
    lines = open(BAS).read().split("\n")
    k = next(i for i, l in enumerate(lines) if l.startswith(" 9000 DATA"))
    return lines[:k], [l for l in lines[k:] if l]


def bas_code():
    """The bytes the .bas's DATA lines hold."""
    _, data = split_bas()
    nums = [int(x) for l in data for x in l.split("DATA", 1)[1].split(",")]
    if nums[0] != len(nums) - 1:
        sys.exit("xcross.bas: DATA says %d bytes and holds %d" % (nums[0], len(nums) - 1))
    return bytes(nums[1:])


def cmd_data(args):
    head, _ = split_bas()
    code = assemble()
    with open(BAS, "w") as f:
        f.write("\n".join(head + data_lines(code)) + "\n")
    print("xcross.bas: %d bytes of xcross.asm in its DATA lines" % len(code))


def cmd_check(args):
    if assemble() != bas_code():
        sys.exit("xcross.bas's DATA lines are not xcross.asm assembled. Run: python3 tools/xcross-hw.py data")
    print("xcross.bas's DATA lines are xcross.asm assembled")


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def tape_data(tap):
    """The CODE block's bytes in a .tap of one header and one data block."""
    t = open(tap, "rb").read()
    n = t[0] | t[1] << 8
    body = t[2 + n:]
    m = body[0] | body[1] << 8
    return body[3:1 + m]                                # between the flag and the checksum


def switch_t(i):
    """T-states from the OUT to the read that gave index i (about)."""
    return 7 + 7 * i if i < 5 else 170 + 37 * (i - 5)


def decode(d):
    """What xcres.tap's 1,500 bytes say."""
    if len(d) != RES_LEN:
        sys.exit("The results are %d bytes, not %d: not xcross.bas's xcres.tap" % (len(d), RES_LEN))
    np_, ni = d[7], d[8]
    snaps = d[SNAPS:SNAPS + 3 * (1 + np_ + ni)]
    return {
        "rom": d[0], "vidmod": d[10], "done": d[9] == 0xA5,
        "path": (np_, d[1], d[3] | d[4] << 8), "info": (ni, d[2], d[5] | d[6] << 8),
        "raw": d[RAW:RAW + 1024],
        "frames": [snaps[i] | snaps[i + 1] << 8 | snaps[i + 2] << 16 for i in range(0, len(snaps), 3)],
    }


def telemetry(log):
    """[(microseconds, text)] of the watch log's TLM lines."""
    ev = []
    for line in open(log, errors="replace"):
        m = re.search(r"\[TLM (\d+) [^\]]*\] (.*)", line)
        if m:
            ev.append((int(m.group(1)), m.group(2)))
    return ev


def phases(ev, cmd, n):
    """The last n `tpi:<cmd>` commands in the telemetry: each one's
    (enter, SEND_MSG2's start, exit) in microseconds; None where the log has
    no such line (tpi:path answers through SEND_MSG, whose one telemetry line
    is not at the same point on both boards). The send's start and not the
    last byte queued: the v3 card queues the whole answer at once and the v2
    board hands it over as the 2068 takes it, so only start to exit means the
    same on both."""
    starts = [i for i, e in enumerate(ev) if "PROCESS_CMD enter" in e[1] and "tpi:" + cmd in e[1]]
    out = []
    for a in starts[-n:]:
        end = next((i for i in range(a, len(ev)) if "PROCESS_CMD exit" in ev[i][1]), len(ev) - 1)
        seg = ev[a:end + 1]

        def at(key):
            return next((t for t, s in seg if key in s), None)
        out.append((seg[0][0], at("SEND_MSG2 enter"), at("PROCESS_CMD exit")))
    return out


def cmd_report(args):
    r = decode(tape_data(args.tap))
    print("ROM: PEEK 25088 = %d (%s), VIDMOD %d%s" % (
        r["rom"], {245: "the direct crossing", 221: "ROM 2.5 before it"}.get(r["rom"], "not a ROM this knows"),
        r["vidmod"], "" if r["done"] else "  -- the run did not finish"))

    print("\nThe bank switch: which read after the OUT to F4h first gave the new ROM")
    for k, name in enumerate(("to the EXROM, chunk 0", "to HOME, chunk 0", "to the EXROM, chunk 1", "to HOME, chunk 1")):
        c = collections.Counter(r["raw"][k::4])
        print("  %-22s %s" % (name, ", ".join("read %d: %d" % (i + 1, c[i]) for i in sorted(c))))
    worst = max(r["raw"])
    print("  worst of %d: read %d, about %d T-states (%.1f us) after the OUT%s" % (
        len(r["raw"]), worst + 1, switch_t(worst), switch_t(worst) * 1e6 / CLOCK, "  -- NEVER, in 9,400 T" if worst == 255 else ""))

    print("\nThe screens")
    for cmd in ("path", "info"):
        n, diff, first = r[cmd]
        note = "" if cmd == "path" else " (it shows the Pico's free RAM: they may)"
        print("  tpi:%s: %d of %d differ from the first%s" % (cmd, diff, n, note))

    if not args.log:
        return
    ev = telemetry(args.log)
    np_, ni = r["path"][0], r["info"][0]
    fr = r["frames"]
    print("\nThe time, by the Pico's clock (telemetry) and by FRAMES")
    for cmd, n, lo in (("path", np_, 0), ("info", ni, np_)):
        ph = phases(ev, cmd, n)
        if len(ph) < n:
            print("  tpi:%s: %d of %d commands in the telemetry -- not this run's log?" % (cmd, len(ph), n))
            continue
        # Snapshot k is taken after command k, so the frames between the
        # snapshots after the first and the last command are the time between
        # those two commands' starts, give or take a frame.
        us = ph[-1][0] - ph[0][0]
        f = fr[lo + n] - fr[lo + 1]
        want = us * 60 / 1e6
        each = us / 1e3 / (n - 1)
        whole = [(e - a) / 1e3 for a, _, e in ph if e]
        printing = [(e - q) / 1e3 for _, q, e in ph if q and e]
        print("  tpi:%s: %.0f ms a turn of the loop; the command on the Pico, arrival to end, %.0f ms%s (medians)" % (
            cmd, each, statistics.median(whole),
            ", of which the answer sent, taken and printed %.0f ms" % statistics.median(printing) if printing else ""))
        print("      %d turns: %.3f s on the Pico, FRAMES counted %d; %.0f at 60 a second, so %.1f%% behind" % (
            n - 1, us / 1e6, f, want, 100 * (want - f) / want))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("data", help="write xcross.bas's DATA lines from xcross.asm").set_defaults(fn=cmd_data)
    sub.add_parser("check", help="exit 1 if the DATA lines are not xcross.asm assembled").set_defaults(fn=cmd_check)
    p = sub.add_parser("report", help="what a run's xcres.tap says")
    p.add_argument("tap")
    p.add_argument("log", nargs="?", help="pico-serial.py watch's output during the run")
    p.set_defaults(fn=cmd_report)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
