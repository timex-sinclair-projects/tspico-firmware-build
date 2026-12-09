"""ZX update serve harness -- the upgrade UF2's real serve(), logged. Run on a
Pico that has the upgrade UF2 (its frozen upgrade / upgrade_data modules).

zx_update_stream_harness.py showed the tape code alone loads the updater on a
1.1 board (2026-12-09: four 'L's, each at a block start, then 'I'). This runs
upgrade.serve itself -- its "ignored" path for the old TS-2068 ROM's traffic,
its json report at the first 'L' -- with ZX_STREAM and ZX_ARM wrapped to log
every word and every rewind, and stops at the updater's 'I' WITHOUT answering
(the updater gives up; the ROM chip is not rewritten), or after LOGN words.

Use: with the upgrade UF2 running, tools/pico-serial.py break, then
    tools/pico-serial.py run --timeout 900 --file src/test/zx_update_serve_harness.py
Then do what the web page says: 2068 on, OUT 244,3, LOAD "".
"""
import gc
import time
from array import array
from machine import Pin
from rp2 import StateMachine
from TS.tspico_io import TS_IO_DUAL, MQX, ZX_FLUSH_TX
import upgrade
import upgrade_data

LOGN = 600
FRESH = False           # True when this file is the Pico's /main.py: see below
LOGFILE = "/upglog.txt"
# The fix under test (2026-12-09). The cold-boot log: the first 'L' was
# answered ~1 ms late -- MQX's first use of an instruction imports rp2 and
# assembles it -- so the ROM read 4 bytes and 15 00s, and every read after
# started mid-block (1, 7, 13 bytes in, round and round).
# Both are in upgrade.serve since then (warm, wind_on): leave them off here
# unless the Pico has an older upgrade UF2.
WARM = False            # assemble MQX's instructions before the tape is armed
ALIGN = False           # an 'L' that finds the tape mid-block: wind on to the next block

if FRESH:
    # As src/upgrade/main.py, which a /main.py on the filesystem shadows: so a
    # copy of this file as /main.py (FRESH = True) is the upgrade UF2 from a
    # real power-up, on any host, with nothing reading the port. The log is
    # also written to LOGFILE, to read back later (pico-serial.py get).
    # 2026-12-09: on this build the FROZEN main.py wins over /main.py, so the
    # way in is /boot.py:   import os
    #                       if "upglog.txt" not in os.listdir("/"): import harness
    # with this file (FRESH = True) as /harness.py. USB is not up until
    # boot.py returns: the log file is the only output.
    from machine import freq, mem32
    import utime
    from TS.tspico_io import set_ctrl, sel_bank
    for n, pull in ((12, Pin.PULL_UP), (14, Pin.PULL_DOWN), (19, Pin.PULL_UP), (20, Pin.PULL_UP),
                    (21, Pin.PULL_UP), (27, Pin.PULL_UP), (28, Pin.PULL_UP)):
        Pin(n, Pin.OUT, pull).value(1)
    Pin(26, Pin.IN, Pin.PULL_DOWN)
    mem32[0x40064000] = (mem32[0x40064000] & ~0xF0) | (13 << 4)
    utime.sleep_ms(1)
    freq(270_000_000)
    ROM = StateMachine(4, set_ctrl, freq=150_000_000, in_base=Pin(0, Pin.IN), jmp_pin=Pin(26),
                       set_base=Pin(21, Pin.OUT), out_base=Pin(19, Pin.OUT))
    ROM.active(1)
    BANK = StateMachine(5, sel_bank, freq=150_000_000, jmp_pin=Pin(26), out_base=Pin(15, Pin.OUT))
    BANK.active(1)
    ROM.put(10)
    BANK.put(1)

MQ = StateMachine(0, TS_IO_DUAL, freq=30_000_000, out_base=Pin(2, Pin.OUT),
                  in_base=Pin(2, Pin.IN), jmp_pin=Pin(11), sideset_base=Pin(12, Pin.OUT))
MQ.active(1)

log_w = array("H", bytes(2 * LOGN))     # the word; FFFFh = a ZX_ARM (rewind)
log_p = array("I", bytes(4 * LOGN))
log_k = array("B", bytes(LOGN))
log_t = array("I", bytes(4 * LOGN))
st = array("I", [0, time.ticks_ms(), 0])   # nlog, time of the last entry, time of the first 'L'


class Stop(Exception):
    pass


def note(w, pos, k):
    n = st[0]
    if n >= LOGN:
        raise Stop()
    t = time.ticks_ms()
    log_w[n] = w
    log_p[n] = pos
    log_k[n] = k
    log_t[n] = time.ticks_diff(t, st[1])
    st[1] = t
    st[0] = n + 1
    if w == 0x4C and not st[2]:
        st[2] = t | 1


real_stream = upgrade.ZX_STREAM
real_arm = upgrade.ZX_ARM


def stream_logged(MQ, stream, pos, rewind_ms):
    w, pos = real_stream(MQ, stream, pos, rewind_ms)
    k = MQ.tx_fifo()
    if ALIGN and w == 0x4C and pos - k not in starts:
        read = pos - k
        at = 0
        for s in starts:
            if s >= read:
                at = s
                break
        ZX_FLUSH_TX(MQ)
        pos = at
        while pos < at + 4:
            MQ.put(stream[pos])
            pos += 1
        note(0xFFFE, read, k)           # logged after the bytes are in
        k = 4
    note(w, pos, k)
    return w, pos


def arm_logged(MQ, stream):
    note(0xFFFF, 0, MQ.tx_fifo())
    return real_arm(MQ, stream)


def reply_stop(MQ, data):
    raise Stop()


def lines():
    yield "%d entries" % st[0]
    for i in range(st[0]):
        w = log_w[i]
        if w == 0xFFFF:
            yield "%7d ms  REWIND (tx had %d)" % (log_t[i], log_k[i])
            continue
        if w == 0xFFFE:
            yield "%7d ms  ALIGNED: the Z80 had read %d (tx %d)" % (log_t[i], log_p[i], log_k[i])
            continue
        read = log_p[i] - log_k[i]
        b = sum(1 for s in starts if s <= read) - 1
        yield "%7d ms  %s %02X  pos %5d  tx %d  read %5d = block %d + %d%s" % (
            log_t[i], "0F" if w & 0x100 else "0E", w & 0xFF, log_p[i], log_k[i], read,
            b, read - starts[b], "  <- block start" if read in starts else "")


def dump():
    with open(LOGFILE, "a") as f:
        f.write("---- run\n")
        for l in lines():
            f.write(l + "\n")


def tick(_t):
    # A LOAD that neither finishes nor fills the log (it loops slowly, or
    # stalls): 20 s after the first 'L', save what there is and reset. With
    # LOGFILE there, /boot.py skips this file and the port comes up.
    if st[2] and time.ticks_diff(time.ticks_ms(), st[2]) > 20000:
        dump()
        import machine
        machine.reset()


if FRESH:
    from machine import Timer
    timer = Timer(period=5000, mode=Timer.PERIODIC, callback=tick)

upgrade.ZX_STREAM = stream_logged
upgrade.ZX_ARM = arm_logged
upgrade.reply = reply_stop
stream, starts = upgrade.TAPE_STREAM_OF(upgrade_data.TAPE)
if WARM:
    MQ.put(0)                               # so the flush has something to assemble for
    ZX_FLUSH_TX(MQ)
    MQX(MQ, "mov(y, invert(null))")
gc.collect()
print("serve harness ready: 2068 on, OUT 244,3, LOAD \"\"")
try:
    upgrade.serve(MQ, upgrade_data)
except Stop:
    pass
finally:
    upgrade.ZX_STREAM = real_stream
    upgrade.ZX_ARM = real_arm

if FRESH:
    timer.deinit()
    dump()
for l in lines():
    print(l)
