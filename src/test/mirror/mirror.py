# Does the v3 card's mirror of the 2068's RAM (tsbus.mirror, issue #528) match
# the RAM? The Pico half; the 2068 halves are storm.asm and hook.asm.
#
# On a v3 card with the firmware stopped (pico-serial.py break), in the 2068:
#
#   python3 tools/pico-serial.py put src/test/mirror/storm.bin /TMP/storm.bin
#   python3 tools/pico-serial.py put src/test/mirror/hook.bin /TMP/hook.bin
#   python3 tools/pico-serial.py run --file src/test/mirror/mirror.py --timeout 400
#
# Nothing needs typing at the 2068, and what is in its RAM is lost: the card
# serves it the storm ROM, then a patched copy of ROM 2.5, then its own ROM
# back. An SD card is needed for the SD phases.
#
# 1. storm.asm writes all of RAM at full speed while the Pico works on
#    something that has held core 1 or the DMA up before: speech, the flash,
#    the SD card. After each run the 2068 stops and sends a sum of every page;
#    a page whose sum isn't the mirror's is sent whole, to show what differs.
# 2. ROM 2.5 with hook.asm in its frame interrupt runs a BASIC program typed in
#    by the Pico, and is checked the same way while it runs.
#
# PASS means every byte from 4000h to FFFFh matched every time, and the
# mirror's own counters show no write lost.

import gc, time, tsbus
try:
    import micropython
    native = micropython.native
except (ImportError, AttributeError):
    native = lambda f: f                    # CPython: the host test

RAM = 0x4000
ROUNDS = 4                                  # of storm.asm a run: about a second
RUNS = 3                                    # runs a phase
KEY, CHK, ANSWER = 1, 2, 0x80               # the status byte
STORMED, CHECKED = 0x155, 0x100             # OUTs to 0Fh

mq = tsbus.MQ()
page = bytearray(256)
block = bytearray(4096)
totals = {"checks": 0, "bad": 0}


def get(ms=5000):
    t0 = time.ticks_ms()
    while not mq.rx_fifo():
        if time.ticks_diff(time.ticks_ms(), t0) > ms:
            raise RuntimeError("the 2068 stopped answering: " + repr(tsbus.mirror()))
        time.sleep_ms(0)
    return mq.get()


def quiet(status):
    while mq.rx_fifo():
        mq.get()
    while mq.tx_fifo():
        mq.exec("pull (noblock)")
    mq.status(status)


def tell(status, value):
    """Queue value for IN 0Eh, then raise status."""
    mq.put(value)
    mq.status(status)


@native
def sum_page(b, at):
    s = 0
    for i in range(at, at + 256):
        s = (((s << 1) | (s >> 15)) + b[i]) & 0xFFFF
    return s


def compare(name):
    """The rest of a CHECK: its sums against the mirror's."""
    want = [get() | get() << 8 for _ in range(192)]
    bad = []
    for off in range(RAM, 0x10000, 4096):
        tsbus.read(tsbus.RAM, block, off)
        for p in range(16):
            if sum_page(block, p * 256) != want[(off - RAM) // 256 + p]:
                bad.append(off // 256 + p)
    for p in bad[:4]:
        tell(ANSWER, p)
        ram = bytes([get() & 0xFF for _ in range(256)])
        tsbus.read(tsbus.RAM, page, p * 256)
        diff = [i for i in range(256) if ram[i] != page[i]]
        print("    page %02Xh, %d bytes differ:" % (p, len(diff)),
              ", ".join("%04Xh RAM %02X mirror %02X" % (p * 256 + i, ram[i], page[i]) for i in diff[:6]))
    tell(ANSWER, 0)
    while get() != CHECKED:
        pass
    totals["checks"] += 1
    if bad:
        totals["bad"] += 1
    print("  %-22s %s" % (name, "%d pages DIFFER" % len(bad) if bad else "match"), tsbus.mirror())
    return not bad


def serve(home, status):
    """Restart the 2068 in home (16K), with a fresh mirror."""
    tsbus.hold(True)
    tsbus.load(tsbus.HOME, home)
    time.sleep_ms(200)
    quiet(status)
    tsbus.mirror(True)
    tsbus.hold(False)


def storm(rom, phases):
    print("storm: %d runs of %d rounds a phase" % (RUNS, ROUNDS))
    serve(rom, 0)
    time.sleep_ms(500)                      # it clears RAM first
    for name, work in phases:
        for _ in range(RUNS):
            tell(KEY, ROUNDS)
            work()
            while not mq.rx_fifo():
                work()
            while get() != STORMED:         # 100h first: the count taken
                pass
            compare(name)


# ---- BASIC --------------------------------------------------------------------

PROGRAM = (
    b"10\xE9a(60)\r"                                       # DIM a(60)
    b'20\xF4 23692,255:\xF1a$=""\r'                        # POKE 23692,255: LET a$=""
    b"30\xEBi=1\xCC60:\xF1a(i)=\xB2i*i\r"                  # FOR i=1 TO 60: LET a(i)=SIN i*i
    b"40\xF1a$=a$+\xC2(65+\xA5*20):\xED100:\xF3i\r"        # LET a$=a$+CHR$ (65+RND*20): GO SUB 100: NEXT i
    b"50\xEC20\r"                                          # GO TO 20
    b"100\xF5a$;a(i):\xFE\r"                               # PRINT a$;a(i): RETURN
    b"\xF7\r"                                              # RUN
)


def peek16(a):
    b = bytearray(2)
    tsbus.read(tsbus.RAM, b, a)
    return b[0] | b[1] << 8


def basic(rom, hook, phases):
    if rom[0x38:0x3B] != b"\xF5\xE5\x2A" or rom[0x2679:0x267D] != b"\xDF\xFE\x2C\xC2":
        print("BASIC: skipped, the 2068 wasn't running a HOME ROM hook.asm knows")
        return False
    rom = bytearray(rom)
    rom[0x38:0x3B] = b"\xC3\x79\x26"                       # JP 2679h
    rom[0x2679:0x2679 + len(hook)] = hook
    print("BASIC, with ROM 2.5")
    serve(rom, 0xFF)
    t0 = time.ticks_ms()
    while not 0x6000 < peek16(0x5C4B) < 0x8000:            # VARS: set once RAM is tested
        time.sleep_ms(20)
        if time.ticks_diff(time.ticks_ms(), t0) > 30000:
            raise RuntimeError("ROM 2.5 didn't start")
    time.sleep_ms(1500)
    quiet(0)
    for k in PROGRAM:
        tell(KEY, k)
        get()                                              # 100h: taken
        if k == 13:
            time.sleep_ms(400)                             # the ROM drops keys while it enters a line
    time.sleep_ms(500)
    if peek16(0x5C45) not in (20, 30, 40, 50, 100):        # PPC, read from the mirror
        print("    the program isn't running: PPC", peek16(0x5C45))
        totals["bad"] += 1
    for name, work in phases:
        for _ in range(RUNS):
            t0 = time.ticks_ms()
            while time.ticks_diff(time.ticks_ms(), t0) < 700:
                work()
            quiet(CHK)
            compare(name)
    return True


def run(storm_rom, hook, phases):
    home = bytearray(0x4000)
    tsbus.read(tsbus.HOME, home, 0)                        # what the 2068 runs now
    t = (0, 0, 0, False, 0)
    try:
        storm(storm_rom, phases)
        t = tsbus.mirror()
        done = basic(home, hook, phases)
    finally:
        now = tsbus.mirror()
        tsbus.hold(True)
        tsbus.mirror(False)
        tsbus.load(tsbus.HOME, home)
        quiet(0xFF)
        time.sleep_ms(200)
        tsbus.hold(False)
    lost = t[3] or t[4] or now[3] or now[4]
    ok = not totals["bad"] and not lost
    print("%d checks, %d with differences%s; most writes waiting: %d of 1024" % (
        totals["checks"], totals["bad"], ", WRITES LOST" if lost else "", max(t[2], now[2])))
    print(("PASS" if done else "PASS (the storm only)") if ok else "FAIL")
    return ok


# ---- on the card: the work that goes on meanwhile ---------------------------------

def card():
    import os
    from TS import board
    from TS.sdcard import SDCard
    buf = bytearray(4096)

    def idle():
        time.sleep_ms(20)

    def speech():
        if not tsbus.speaking():
            tsbus.say(bytes(range(5, 60)))
        time.sleep_ms(20)

    def garbage():
        junk = [bytearray(256) for _ in range(64)]
        del junk
        gc.collect()

    def flash_read():
        with open("/TMP/mirror.bin", "rb") as f:
            while f.readinto(buf):
                pass

    def flash_write():
        with open("/TMP/mirrorw.bin", "wb") as f:
            f.write(buf)
        os.remove("/TMP/mirrorw.bin")

    def sd_read():
        with open("/sd/mirror.tmp", "rb") as f:
            while f.readinto(buf):
                pass

    def sd_write():
        with open("/sd/mirrorw.tmp", "wb") as f:
            for _ in range(4):
                f.write(buf)

    def everything():
        speech()
        flash_write()
        garbage()
        sd_read()

    def files():
        for d in ("/TMP", "/sd"):
            for n in ("mirror.bin", "mirrorw.bin", "mirror.tmp", "mirrorw.tmp"):
                try:
                    os.remove(d + "/" + n)
                except OSError:
                    pass

    with open("/TMP/storm.bin", "rb") as f:
        rom = f.read()
    rom += bytes(0x4000 - len(rom))
    with open("/TMP/hook.bin", "rb") as f:
        hook = f.read()
    try:
        os.umount("/sd")                    # the firmware's, if it was stopped mid-command
    except OSError:
        pass
    board.sd_take_bus()
    try:
        os.mount(SDCard(board.sd_spi(), board.sd_cs()), "/sd")
        files()
        for name in ("/TMP/mirror.bin", "/sd/mirror.tmp"):
            with open(name, "wb") as f:
                for _ in range(8):
                    f.write(buf)
        tsbus.speech(True)
        run(rom, hook, (("idle", idle), ("speech", speech), ("gc", garbage),
                        ("SD read", sd_read), ("SD write", sd_write),
                        ("flash read", flash_read), ("flash write", flash_write),
                        ("all of them", everything)))
        files()
    finally:
        tsbus.speech(False)
        try:
            os.umount("/sd")
        except OSError:
            pass
        board.sd_release_bus()


if __name__ == "__main__":
    card()
