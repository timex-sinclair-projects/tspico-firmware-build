"""ZX update stream harness -- where is the tape at each 'L'? Run on the Pico.

Why: on a board still on 1.1 (slot 0 = the original TS-Pico Spectrum ROM,
crc32 029861D1) the ROM updater's LOAD "" printed "Bytes: updater" over and
over and never "Program: tsupdate" (2026-12-08, web updater and exe alike).
That ROM's LD-BYTES has no handshake and never checks the flag: 'L', ~0.94 ms,
then it reads flag + length + CRC blind, whatever block the stream is in.

This runs the upgrade UF2's own tape code (tspico_io's ZX_ARM / ZX_STREAM, as
upgrade.serve calls them, with its READY and its first "UPG" print) and logs,
for every word the Z80 writes: the time since the last one, the stream
position, and what was still in TX. position - TX = what the Z80 has read, so
the log shows whether each 'L' met a block start. Two-phase: nothing but array
stores between ZX_STREAM calls; the report prints after.

Use: stop the firmware (tools/pico-serial.py break), copy the updater tape
(tools/build-upgrade.py OUT_DIR -> updater.tap) to /boottest.tap, then
    tools/pico-serial.py run --timeout 600 --file src/test/zx_update_stream_harness.py
On the 2068: OUT 244,3, then LOAD "". It ends after LOGN words, on a port-0Fh
write (the updater started), or on OUT 14,14.
"""
import gc
import time
from array import array
from machine import Pin
from rp2 import StateMachine
from TS.tspico_io import TS_IO_DUAL, MQX, TAPE_STREAM_OF, ZX_ARM, ZX_STREAM

TAPE = "/boottest.tap"
LOGN = 500
FIRST_PRINT = True          # serve()'s report("tape") at the first 'L'

stream, starts = TAPE_STREAM_OF(open(TAPE, "rb").read())
N = len(stream)
print("stream: %d bytes, blocks at %s" % (N, starts))

MQ = StateMachine(0, TS_IO_DUAL, freq=30_000_000, out_base=Pin(2, Pin.OUT),
                  in_base=Pin(2, Pin.IN), jmp_pin=Pin(11),
                  sideset_base=Pin(12, Pin.OUT))
MQ.active(1)
while MQ.rx_fifo():
    MQ.get()

log_w = array("H", bytes(2 * LOGN))
log_p = array("I", bytes(4 * LOGN))
log_k = array("B", bytes(LOGN))
log_t = array("I", bytes(4 * LOGN))
nlog = 0
loading = False
gc.collect()
pos = ZX_ARM(MQ, stream)
print("harness ready: OUT 244,3 then LOAD \"\"")
t_last = time.ticks_us()

while nlog < LOGN:
    w, pos = ZX_STREAM(MQ, stream, pos, 5000)
    k = MQ.tx_fifo()
    t = time.ticks_us()
    if w == 0x4C:
        MQX(MQ, "mov(y, invert(null))")
        if not loading:
            loading = True
            if FIRST_PRINT:
                print('UPG {"event": "tape"}')
    log_w[nlog] = w
    log_p[nlog] = pos
    log_k[nlog] = k
    log_t[nlog] = time.ticks_diff(t, t_last)
    t_last = t
    nlog += 1
    if w == 14 or w & 0x100:
        break

print("%d words" % nlog)
for i in range(nlog):
    w = log_w[i]
    read = log_p[i] - log_k[i]
    b = sum(1 for s in starts if s <= read) - 1
    print("%8d us  %s %02X  pos %5d  tx %d  read %5d = block %d + %d%s" % (
        log_t[i], "0F" if w & 0x100 else "0E", w & 0xFF, log_p[i], log_k[i], read,
        b, read - starts[b], "  <- block start" if read in starts else ""))
