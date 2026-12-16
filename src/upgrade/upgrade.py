"""TS-Pico upgrade firmware: the Pico side of the ROM update.

This is not the TS-Pico firmware. It is a separate UF2 (see src/upgrade/
main.py and tools/build-upgrade.py) that the web updater writes before the
real firmware, for a board coming from 1.1 / 1.5 whose TS-2068 ROM can't
talk to the current firmware. It does two things:

1. Serve the updater tape to the ORIGINAL slot-0 Spectrum ROM, which every
   shipped flash image has. The user types OUT 244,3 on the 2068 (the
   Spectrum ROM, whatever the 2068 ROM is) and LOAD "". That ROM has no
   handshake -- 'L', a fixed ~0.94 ms, then it reads -- so TX always holds
   the tape as one stream (tspico_io's TAPE_STREAM_OF / ZX_ARM /
   ZX_STREAM, proven on a v15w board). Nothing in a block tells that ROM
   where it is, so each 'L' must find the tape at a block's first byte:
   warm() keeps the first answer on time and wind_on() puts a read that
   went astray back in step. READY goes up at each 'L' too, so a
   board that already has ZX v3 or v4 in slot 0 (which wait for it) can run the
   upgrade again. (ZX v2 can't: its WAIT_RDY bug breaks every LOAD.)

2. Answer the updater (src/upgrade/updater.asm) once it runs. Its requests
   are a port-0Fh write (the tape never has one) plus arguments on 0Eh; the
   reply is queued and then READY is raised:

       'I'              -> 'T','P', version, 0        (the tape stops)
       'R' image,block  -> 256 bytes + their XOR      image 1: slot 1, 0: slot 0
       'S' code,arg     -> 0                          progress

Everything it learns goes to the USB serial port as one line per event,
"UPG {json}", for the web page: waiting, tape, updater, each status (P
phase, E erased, W block written, V verified, D done, X failed) and
anything it ignored.

`data` is the generated upgrade_data module: TAPE (the updater .tap), IMG1
(the TS-2068 ROM for slot 1, 32K) and IMG0 (the ZX ROM for slot 0, 16K).

This UF2 has only the modules src/upgrade/manifest.py freezes. It imports
TS.tspico_io, which is shared with the TS-Pico firmware, so whatever
tspico_io imports when it loads has to be frozen here too. #82's
`from TS import native` wasn't, and until 2026-10-01 this UF2 died at boot
with ImportError. src/test/upgrade_hosttest.py now checks this, and
docs/DEVELOPER_GUIDE.md ("The upgrade UF2 is a second build of
tspico_io.py") has the rules.
"""
import gc
import json
import time

from TS.tspico_io import (MQX, TAPE_STREAM_OF, ZX_ARM, ZX_STREAM, ZX_FLUSH_TX,
                          ZX_ROOM, RX_WORD, TX_DEPTH, PORT_0F, STREAM_DMA)

VERSION = 1
REWIND_MS = 5000        # a LOAD stopped part-way: rewind the tape after this
REPLY_STALL_MS = 1000   # a reply the Z80 stopped reading
SD_BUSY_BYTES = 2000    # sd_free: the longest wait for a busy card, in bytes clocked
STATUS_NAMES = {"P": "phase", "E": "erased", "W": "written", "V": "verified",
                "D": "done", "X": "failed"}


def report(event, **kw):
    """One line for the web page."""
    kw["event"] = event
    print("UPG " + json.dumps(kw))


def _clocks(sck, n):
    for _ in range(n):
        sck(1)
        sck(0)


def _sd_byte(sck, mosi, v):
    for i in range(7, -1, -1):
        mosi((v >> i) & 1)
        sck(1)
        sck(0)
    mosi(1)


def _sd_ready(sck, miso, tries):
    """Clock until the card lets MISO go; False if it never does."""
    for _ in range(tries):
        if miso():
            return True
        _clocks(sck, 8)
    return bool(miso())


def sd_free(cs, sck, mosi, miso):
    """Get the SD card off Z80 data bit 2 before the bus state machine takes
    GPIO 2-4. Returns "clear" (the line was free), "freed" or "held".

    GPIO 4 is D2 and the card's data out. A card that holds it low wins over
    the Pico, so every byte the 2068 reads has bit 2 clear: the tape loaded as
    "Program: psqp£apa" and stopped with C Nonsense in BASIC (a board that
    had been using its card, 2026-12-16; with the card out it reached DONE).
    The tape's XOR can't see it: a bit that is 0 in every byte, the check byte
    too, still adds up. The card keeps its power through the reflash, and CS
    floats low while the Pico is in BOOTSEL, so it can be left selected, busy
    or inside a transfer.

    First clocks with CS high, which is all a card needs to let go of the
    line after being deselected. Then what sdcard._recover does, bit by bit
    (there is no SPI object here): 520 FFh with CS low to finish a half-sent
    block, STOP_TRAN, CMD12, each followed by a bounded wait for busy to end.
    The pins are plain GPIOs, called with a level or with nothing to read."""
    cs(1)
    mosi(1)
    sck(0)
    if miso():
        return "clear"
    _clocks(sck, 16)
    if miso():
        return "freed"
    cs(0)
    _clocks(sck, 520 * 8)
    _sd_ready(sck, miso, SD_BUSY_BYTES)
    _sd_byte(sck, mosi, 0xFD)               # STOP_TRAN
    _clocks(sck, 8)
    _sd_ready(sck, miso, SD_BUSY_BYTES)
    for v in b"\x4c\x00\x00\x00\x00\x61":    # CMD12
        _sd_byte(sck, mosi, v)
    _clocks(sck, 16 * 8)
    _sd_ready(sck, miso, SD_BUSY_BYTES)
    cs(1)
    _clocks(sck, 16)
    return "freed" if miso() else "held"


def sd_wait(cs, sck, mosi, miso, sleep_ms):
    """sd_free, and if the card still holds the line, ask the web page to
    have it taken out and wait here until it is: serving the tape with a bit
    stuck would only load nonsense. Returns sd_free's first answer."""
    first = state = sd_free(cs, sck, mosi, miso)
    while state == "held":
        report("sdcard", state="held", say="Take the SD card out of the TS-Pico")
        sleep_ms(1000)
        if miso():
            state = "out"
    if first != "clear":
        report("sdcard", state=state)
    return first


def reply(MQ, data):
    """Queue data for the Z80 and raise READY; it reads the reply blind, a
    byte every ~44 us, the instant it sees READY. Returns

        -1       all of data went into the FIFO
        -2       the Z80 stopped reading for REPLY_STALL_MS
        0..511   a word the Z80 wrote mid-reply (it gave up on this one and
                 asked again): serve() handles it as its next request

    A block (257 bytes) goes by DMA, as LOAD's blocks do (tspico_io's
    STREAM_DMA): on MicroPython v1.29 a Python loop putting a byte at a time
    lets the 4-deep FIFO run dry, the Z80 reads 00s, the block fails its XOR
    five times and the updater gives up with slot 1 already erased (hardware,
    2026-10-06). The channel is running, the FIFO full, before READY. A reply
    that fits the FIFO (the 'I' and 'S' answers) needs no DMA, and the hand
    loop stays as the fallback when no channel is free."""
    ZX_FLUSH_TX(MQ)
    n = len(data)
    if n > TX_DEPTH:
        r = STREAM_DMA(MQ, data, None, REPLY_STALL_MS, True)
        if r is not None:
            why, _sent, word = r
            if why == 0:
                return -1
            ZX_FLUSH_TX(MQ)
            return word if why == 4 else -2
    i = 0
    while i < n and MQ.tx_fifo() < TX_DEPTH:
        MQ.put(data[i])
        i += 1
    MQX(MQ, "mov(y, invert(null))")         # READY
    while i < n:
        w = ZX_ROOM(MQ, REPLY_STALL_MS)
        if w != -1:
            ZX_FLUSH_TX(MQ)
            return w
        MQ.put(data[i])
        i += 1
    return -1


def drained(MQ, ms):
    """Wait (bounded) for the Z80 to read what's left in TX."""
    t0 = time.ticks_ms()
    while MQ.tx_fifo() and time.ticks_diff(time.ticks_ms(), t0) < ms:
        pass
    return not MQ.tx_fifo()


def warm(MQ):
    """Do MQX's slow first calls now, before the tape is armed.

    The first MQX of an instruction imports rp2 and assembles it: about a
    millisecond from a cold start. The original Spectrum ROM reads 0.94 ms
    after its 'L' and never waits, so at the first 'L' it got 4 bytes of the
    header and then 15 00s, and every read after that began mid-block: 1, 7
    and 13 bytes in, round and round, "Bytes: updater" on every third pass
    and never "Program: tsupdate" (a 1.1 board, 2026-12-09,
    src/test/zx_update_serve_harness.py). The byte queued here is only there
    so ZX_FLUSH_TX has something to take out."""
    MQ.put(0)
    ZX_FLUSH_TX(MQ)
    MQX(MQ, "mov(y, invert(null))")


def wind_on(MQ, stream, starts, pos):
    """An 'L' has arrived: if the Z80 stopped mid-block, wind the tape on to
    the next block (the first, past the last) and return the new position.

    What the Z80 has read is pos less what is still in TX. A cassette has a
    pilot tone before each block to find; this stream has nothing, so a read
    that got one 00 from an empty TX (a GC, a USB interrupt) would leave
    every later read out of step. A read that asked for less than the block
    holds lands here too. On time, this is one FIFO test."""
    read = pos - MQ.tx_fifo()
    if read in starts:
        return pos
    at = 0
    for s in starts:
        if s >= read:
            at = s
            break
    ZX_FLUSH_TX(MQ)
    pos = at
    while pos < at + TX_DEPTH:
        MQ.put(stream[pos])
        pos += 1
    return pos


def serve(MQ, data):
    """Run the update, forever: the Pico has nothing else to do until the web
    page writes the real firmware."""
    images = {0: data.IMG0, 1: data.IMG1}
    stream, starts = TAPE_STREAM_OF(data.TAPE)
    blk = bytearray(257)
    service = False                         # the updater is running
    report("waiting", say='On the 2068: OUT 244,3, then LOAD ""')
    warm(MQ)
    gc.collect()
    pos = ZX_ARM(MQ, stream)
    loading = False
    nxt = -1                                # a word a reply() already read
    while True:
        if nxt >= 0:
            w, nxt = nxt, -1
        elif service:
            while not MQ.rx_fifo():
                pass
            w = MQ.get()
        else:
            w, pos = ZX_STREAM(MQ, stream, pos, REWIND_MS)

        if not w & PORT_0F:
            if w == 0x4C:                   # the Spectrum ROM's LD-BYTES
                # Its bytes are already queued, at a block's first byte or
                # wind_on puts them there. The original ROM just reads; ZX
                # v3/v4 (a board upgraded before) polls READY first -- raise it.
                if service:                 # a reset, and LOAD "" again
                    pos = ZX_ARM(MQ, stream)
                else:
                    pos = wind_on(MQ, stream, starts, pos)
                MQX(MQ, "mov(y, invert(null))")
                if service:
                    service = False
                    report("tape", note="the updater stopped; tape rewound")
                elif not loading:
                    loading = True
                    report("tape")
                continue
            if service:
                continue                    # a stray byte: the updater only writes 0Fh first
            # An old TS-2068 ROM's command: swallow the burst, rewind the tape.
            t0 = time.ticks_ms()
            while time.ticks_diff(time.ticks_ms(), t0) < 50:
                if MQ.rx_fifo():
                    MQ.get()
                    t0 = time.ticks_ms()
            pos = ZX_ARM(MQ, stream)
            loading = False
            report("ignored", byte=w & 0xFF, say='That was the TS-2068 ROM: type OUT 244,3 first')
            continue

        c = w & 0xFF
        if c == 0x49:                                           # 'I'
            service = True
            loading = False
            nxt = reply(MQ, bytes((0x54, 0x50, VERSION, 0)))
            report("updater")
        elif c == 0x52:                                         # 'R'
            img = RX_WORD(MQ, 100)
            b = RX_WORD(MQ, 100)
            if img < 0 or b < 0:
                continue                    # it times out and asks again
            src = images.get(img & 0xFF)
            off = (b & 0xFF) * 256
            if src is None or off + 256 > len(src):
                report("bad-request", image=img & 0xFF, block=b & 0xFF)
                continue
            x = 0
            for i in range(256):
                v = src[off + i]
                blk[i] = v
                x ^= v
            blk[256] = x
            nxt = reply(MQ, blk)
        elif c == 0x53:                                         # 'S'
            code = RX_WORD(MQ, 100)
            arg = RX_WORD(MQ, 100)
            if code < 0 or arg < 0:
                continue
            code = chr(code & 0xFF)
            nxt = reply(MQ, b"\x00")
            report("status", code=code, what=STATUS_NAMES.get(code, "?"), arg=arg & 0xFF)
            if code == "X":                 # back to BASIC: LOAD "" tries again
                drained(MQ, 200)
                service = False
                pos = ZX_ARM(MQ, stream)
        elif not service:
            ZX_FLUSH_TX(MQ)                 # a 0Fh write that isn't ours (a 1.8b SYNC)
            pos = ZX_ARM(MQ, stream)
