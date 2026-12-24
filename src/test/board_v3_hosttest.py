#!/usr/bin/env python3
"""TS/board.py picks board_v3 when the tsbus module is there, and board_v3
drives the v3 card as phase 4 of the v3 port plan says
(docs/v3-board-layer-proposal.md, step 4.3):

  - early_init starts tsbus; start_memory loads ROM_FILE's two halves into
    HOME and EXROM, serves EXROM and DOCK, and releases the 2068;
  - make_mq empties both queues (a new v2 state machine's FIFOs are empty);
    sd_take_bus keeps MQ (SD has its own pins);
  - the SD card is on SPI0 at 38/39/32 with CS 37, never GPIO 2-4;
  - the card-detect switch (XL9555 port 1 bit 7) gates every mount: an
    empty socket is never clocked, a new card settles first, and the lines
    are released (inputs, no pulls) after every unmount;
  - the LED is the XL9555's bit 5, dimmed (LED_BRIGHTNESS %) by a 10 ms
    timer and a one-shot, written only on a change;
  - background runs on core 0; SLOTS and HAS_CORE1 are off, and tspico's
    slot commands refuse.

Run:  python3 src/test/board_v3_hosttest.py
"""

import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, SRC)
sys.path.insert(0, HERE)

FAILS = []
CALLS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


class FakeMQ:
    def __init__(self):
        self.tx, self.rx = [], []

    def rx_fifo(self):
        return len(self.rx)

    def tx_fifo(self):
        return len(self.tx)

    def get(self):
        return self.rx.pop(0)

    def exec(self, instr):
        if instr.replace(" ", "") == "pull(noblock)" and self.tx:
            self.tx.pop(0)


THE_MQ = FakeMQ()
IMG = [bytearray(65536) for _ in range(3)]  # tsbus's HOME, EXROM and DOCK images


def fake_tsbus():
    t = types.ModuleType("tsbus")
    t.HOME, t.EXROM, t.DOCK = 0, 1, 2
    t.MQ = lambda: THE_MQ
    for name in ("start", "hold", "serve", "exrom", "dock"):
        setattr(t, name, (lambda n: lambda *a: CALLS.append((n,) + a))(name))

    def fill(slot, data):                       # load: repeated to fill 64K
        data = bytes(data)
        for i in range(0, 65536, len(data)):
            IMG[slot][i:i + len(data)] = data[:65536 - i]

    def load(slot, data):
        CALLS.append(("load", slot, bytes(data)))
        fill(slot, data)

    def load_at(slot, off, data):
        assert 0 <= off and off + len(data) <= 65536
        CALLS.append(("load_at", slot, off, len(data)))
        IMG[slot][off:off + len(data)] = bytes(data)

    def read(slot, buf, off=0):
        CALLS.append(("read", slot, off))
        buf[:] = IMG[slot][off:off + len(buf)]

    def switch(**k):
        CALLS.append(("switch",) + tuple(sorted((n, bytes(v)) for n, v in k.items())))
        for n, v in k.items():
            fill({"home": 0, "exrom": 1, "dock": 2}[n], v)
    t.load, t.load_at, t.read, t.switch = load, load_at, read, switch
    t.dock_writes = lambda on: CALLS.append(("dock_writes", bool(on)))
    # The modem (step 4): what board_v3's modem_* call, and what core 1 says.
    for name in ("modem", "modem_mode", "modem_pace", "modem_line", "modem_flow"):
        setattr(t, name, (lambda n: lambda *a: CALLS.append((n,) + a))(name))
    t.modem_poll = lambda: POLL[0]
    # Speech: what board_v3's speech_start and say call.
    for name in ("speech", "speech_volume", "speech_ports"):
        setattr(t, name, (lambda n: lambda *a: CALLS.append((n,) + a))(name))

    def say(al):
        CALLS.append(("say", None if al is None else bytes(al)))
        return 0 if al is None else min(len(al), SAY_ROOM[0])
    t.say = say
    t.stats = lambda: {"m_state": STATE[0], "m_dials": 3, "m_connects": 2, "m_flow": FLOW[0]}
    return t


POLL = [0]       # what tsbus.modem_poll() returns
SAY_ROOM = [1024]  # how many allophones tsbus.say() takes
STATE = [0]      # m_state in tsbus.stats()
FLOW = [0]       # m_flow in tsbus.stats()


class FakePin:
    OUT, IN, PULL_UP = "OUT", "IN", "PULL_UP"

    def __init__(self, n, *a, **k):
        self.n = n
        CALLS.append(("Pin", n) + a + tuple("%s=%r" % kv for kv in sorted(k.items())))

    def value(self, v=None):
        CALLS.append(("value", self.n, v))


class FakeTimer:
    PERIODIC, ONE_SHOT = 1, 0
    made = []

    def __init__(self, **k):
        self.live = False
        FakeTimer.made.append(self)
        if k:
            self.init(**k)

    def init(self, mode=None, period=None, tick_hz=1000, callback=None):
        self.mode, self.us, self.callback, self.live = mode, period * 1_000_000 // tick_hz, callback, True

    def deinit(self):
        self.live = False


IN1 = [0xFF]            # the expander's input port 1: bit 7 high = no card
OUT0 = [0xA0]           # its output register 0 as read back: board_init.c's IOX_OUT0_SAFE


class FakeI2C:
    def __init__(self, bus):
        CALLS.append(("I2C", bus))

    def writeto_mem(self, addr, reg, data):
        CALLS.append(("i2c", addr, reg, bytes(data)))
        if reg == 2:
            OUT0[0] = data[0]

    def readfrom_mem(self, addr, reg, n):
        CALLS.append(("i2c-read", addr, reg))
        if IN1[0] is None:
            raise OSError(5, "EIO")
        return bytes((OUT0[0] if reg == 2 else IN1[0],))


class Clock:
    def __init__(self):
        self.ms, self.slept = 1000, []

    def ticks_ms(self):
        return self.ms

    @staticmethod
    def ticks_diff(a, b):
        return a - b

    def sleep_ms(self, n):
        self.slept.append(n)
        self.ms += n


def take():
    out = list(CALLS)
    del CALLS[:]
    return out


def main():
    import sync_io_hosttest as S
    S.install_fakes()
    m = sys.modules["machine"]
    m.Pin = FakePin
    m.I2C = FakeI2C
    m.Timer = FakeTimer
    m.SPI = lambda bus, **k: CALLS.append(("SPI", bus) + tuple(sorted((key, v.n) for key, v in k.items()))) or "spi"
    sys.modules["tsbus"] = fake_tsbus()

    from TS import board
    import TS.board_v3 as b3

    print("board.py picks the implementation")
    check(board.NAME == "v3" and board.make_mq is b3.make_mq, "tsbus present: v3")
    check(board.PIO_MQ is False and board.SLOTS is False and board.HAS_CORE1 is False,
          "no PIO MQ, no slots, core 1 not free")

    print("early_init and start_memory")
    take()
    board.early_init()
    check(take() == [("start",)], "early_init starts tsbus")
    rom = bytes(range(256)) * 128                           # 32K: HOME then EXROM
    d = tempfile.mkdtemp(prefix="board_v3.")
    b3.ROM_FILE = os.path.join(d, "TSPICO-23.ROM")
    with open(b3.ROM_FILE, "wb") as f:
        f.write(rom)
    board.start_memory(0x0A, 0x01)
    got = take()
    check(got[0] == ("hold", True) and got[-1] == ("hold", False), "held while loading, then released")
    check(("load", 0, rom[:16384]) in got and ("load", 1, rom[16384:]) in got,
          "HOME the first 16K, EXROM the second")
    check(("exrom", True) in got and ("dock", True) in got and ("serve", True) in got,
          "EXROM and DOCK chunks served, /BE live")
    check(got.index(("serve", True)) < got.index(("hold", False)), "serving before the release")

    print("the slot files")
    b3.SLOTS_DIR = os.path.join(d, "slots")
    os.makedirs(b3.SLOTS_DIR)

    def put_slot(name, fill, n=32768):
        with open(os.path.join(b3.SLOTS_DIR, name), "wb") as f:
            f.write(bytes((fill + i) & 0xFF for i in range(n)))

    def loads(got):
        return {c[1]: c[2] for c in got if c[0] == "load"}

    put_slot("F01.bin", 0x10)                               # ROM 2.3's slot
    put_slot("F04.bin", 0x40)
    put_slot("F03.bin", 0x30, 1000)                         # not 32K: not a slot
    put_slot("F08.bin", 0x80)                               # a cartridge: both halves
    put_slot("F09.bin", 0x90)
    put_slot("F11.bin", 0xB0)                               # AROS-style: only the upper half
    put_slot("S02.bin", 0x22)
    put_slot("S05.bin", 0x55)
    take()
    note = board.start_memory(0x0A, 0x84)                   # flash/flash, dock 8, ROM 4
    got = loads(take())
    f04 = open(os.path.join(b3.SLOTS_DIR, "F04.bin"), "rb").read()
    check(note is None and got[0] == f04[:16384] and got[1] == f04[16384:],
          "ROM_SM 0Ah, bank_sm 84h: HOME and EXROM from F04.bin, no note")
    f08 = open(os.path.join(b3.SLOTS_DIR, "F08.bin"), "rb").read()
    f09 = open(os.path.join(b3.SLOTS_DIR, "F09.bin"), "rb").read()
    check(IMG[2] == f08 + f09, "dock 8: F08 then F09, 64K")
    check(not [n for n in os.listdir(b3.SLOTS_DIR) if n.startswith("S")],
          "the SRAM slots are deleted at boot")
    note = board.start_memory(0x0A, 0xA1)                   # dock 10, ROM 1
    take()
    f11 = open(os.path.join(b3.SLOTS_DIR, "F11.bin"), "rb").read()
    check(IMG[2] == bytes(32768) + f11, "dock 10, no F10: zeros below, F11 above, not mirrored")
    board.start_memory(0x0A, 0x91)                          # dock 9: odd
    take()
    check(IMG[2] == f09 + bytes(32768), "an odd dock slot: that slot below, zeros above")
    board.start_memory(0x0A, 0xE1)                          # dock 14: no files
    take()
    check(IMG[2] == bytes(65536), "an empty dock: zeros")

    print("the boot ROM's fallbacks")
    f01 = open(os.path.join(b3.SLOTS_DIR, "F01.bin"), "rb").read()
    note = board.start_memory(0x0A, 0x07)                   # flash slot 7: no file
    got = loads(take())
    check(got[0] == f01[:16384] and note == "no ROM in flash slot 7: booted flash slot 1",
          "an empty slot: flash slot 1, and a note (%r)" % note)
    note = board.start_memory(0x0A, 0x03)
    take()
    check(note and "flash slot 3" in note, "a file that isn't 32K counts as empty (%r)" % note)
    note = board.start_memory(0x09, 0x02)                   # SRAM slot 2: deleted at boot
    take()
    check(note == "no ROM in SRAM slot 2: booted flash slot 1", "SRAM boot slots are empty at boot (%r)" % note)
    os.remove(os.path.join(b3.SLOTS_DIR, "F01.bin"))
    note = board.start_memory(0x0A, 0x07)
    got = loads(take())
    check(got[0] == rom[:16384] and note == "no ROM in flash slot 7 or flash slot 1: booted %s" % b3.ROM_FILE,
          "no slot 1 either: ROM_FILE, and the note says so (%r)" % note)
    note = board.start_memory(0x0A, 0x01)
    take()
    check(note == "no ROM in flash slot 1: booted %s" % b3.ROM_FILE,
          "slot 1 asked for and missing: straight to ROM_FILE (%r)" % note)

    print("MQ")
    THE_MQ.tx, THE_MQ.rx = [1, 2, 3], [0x41, 0x103]
    mq = board.make_mq()
    check(mq is THE_MQ and THE_MQ.tx == [] and THE_MQ.rx == [], "make_mq: tsbus.MQ(), both queues emptied")
    THE_MQ.tx = [9]
    check(board.sd_take_bus() is THE_MQ and THE_MQ.tx == [9], "sd_take_bus keeps MQ and its queue")
    board.restart_mq(mq)
    check(take() == [], "restart_mq: nothing to do")

    print("the SD card's own pins")
    board.sd_cs()
    check(take() == [("Pin", 37, "OUT", "value=1")], "CS on GPIO 37, driven high (deselected)")
    board.sd_spi()
    got = take()
    check(("SPI", 0, ("miso", 32), ("mosi", 39), ("sck", 38)) in got, "SPI0: SCK 38, MOSI 39, MISO 32")
    check(not [c for c in got if c[0] == "Pin" and c[1] in (2, 3, 4)], "never GPIO 2-4 (MD2-MD4 on this card)")
    board.sd_release_bus()
    check(take() == [("Pin", p, "IN", "pull=None") for p in (37, 38, 39, 32)],
          "release: CS, SCK, MOSI and MISO back to inputs, no pulls (nothing drives the socket)")

    print("the card-detect switch")
    clock = Clock()
    b3.time = clock
    IN1[0] = 0xFF
    check(board.card_present() is False, "bit 7 high: no card")
    take()
    check(board.sd_card_ready() is False and not clock.slept, "sd_card_ready: False, no wait")
    IN1[0] = 0x7F
    check(board.card_present() is True, "bit 7 low: a card")
    IN1[0] = 0x7F
    ok = board.sd_card_ready()
    check(ok is True and clock.slept == [b3.SD_SETTLE_MS, b3.SD_ON_MS],
          "a card just seen: it settles %d ms, then the socket is powered and VDD gets %d ms (%r)"
          % (b3.SD_SETTLE_MS, b3.SD_ON_MS, clock.slept))
    clock.slept = []
    check(board.sd_card_ready() is True and not clock.slept, "and not again while it stays in")
    IN1[0] = 0xFF
    board.sd_card_ready()
    IN1[0] = 0x7F
    clock.ms += 100
    board.sd_card_ready()
    check(clock.slept == [b3.SD_SETTLE_MS, b3.SD_ON_MS], "out and in again: it settles again (%r)" % clock.slept)
    IN1[0] = None
    check(board.card_present() is None and board.sd_card_ready() is True,
          "expander not answering: unknown, and the mount decides")
    IN1[0] = 0xFF
    board.sd_release_bus()
    take()

    print("the socket's power switch (#262)")
    check(b3._out0 & 0x40 == 0 and OUT0[0] & 0x40 == 0, "off at rest: bit 6 low in the shadow and the expander")
    board.sd_card_ready()                                # the socket seen empty: the next card is new
    take()
    IN1[0] = 0x7F
    clock.ms += 1000
    clock.slept = []
    board.sd_card_ready()
    got = take()
    writes = [c for c in got if c[0] == "i2c"]
    check(writes == [("i2c", 0x20, 2, b"\xe0")], "a card: bit 6 set, nothing else changed (%r)" % writes)
    check(not [c for c in got if c[0] == "Pin"], "  no SD line touched before the power")
    check(clock.slept == [b3.SD_SETTLE_MS, b3.SD_ON_MS], "  settled, then VDD's %d ms (%r)" % (b3.SD_ON_MS, clock.slept))
    clock.slept = []
    board.sd_card_ready()
    check(take() == [("i2c-read", 0x20, 1)] and not clock.slept, "  asked again: already on, no write, no wait")
    board.sd_release_bus()
    got = take()
    check(got == [("Pin", p, "IN", "pull=None") for p in (37, 38, 39, 32)] + [("i2c", 0x20, 2, b"\xa0")],
          "sd_release_bus: the four lines released FIRST, then the socket off (%r)" % got)
    board.sd_release_bus()
    check(take() == [("Pin", p, "IN", "pull=None") for p in (37, 38, 39, 32)], "  again: lines only, no write")
    clock.ms += 3
    clock.slept = []
    board.sd_card_ready()
    check(clock.slept == [b3.SD_OFF_MS - 3, b3.SD_ON_MS],
          "on again 3 ms after off: waits out SD_OFF_MS (%r)" % clock.slept)
    IN1[0] = 0xFF
    take()
    check(board.sd_card_ready() is False, "card pulled while powered: not ready")
    got = take()
    check(got[1:] == [("Pin", p, "IN", "pull=None") for p in (37, 38, 39, 32)] + [("i2c", 0x20, 2, b"\xa0")],
          "  lines released, then the socket off (%r)" % got)
    check(board.sd_card_ready() is False and take() == [("i2c-read", 0x20, 1)],
          "  and while it stays out: only the switch read")
    led0 = b3._out0
    b3._out0 = 0xA0
    OUT0[0] = 0xE8
    clock.ms += 50
    b3._sd_power_off_at_import()
    got = take()
    check(got == [("i2c-read", 0x20, 2)] + [("Pin", p, "IN", "pull=None") for p in (37, 38, 39, 32)]
          + [("i2c", 0x20, 2, b"\xa8")] and b3._sd_off_at == clock.ms,
          "soft reset with the socket on: lines released, then only bit 6 cleared (%r)" % got)
    b3._sd_power_off_at_import()
    check(take() == [("i2c-read", 0x20, 2)], "  socket already off: read, nothing written")
    b3._out0 = led0
    OUT0[0] = led0

    print("the LED on the expander, dimmed")
    led = board.make_led()
    take()
    del FakeTimer.made[:]
    led.value(1)
    led.value(1)
    check(take() == [("i2c", 0x20, 2, b"\x80")], "on: lit at once (bit 5 low), once")
    live = [t for t in FakeTimer.made if t.live]
    per = [t for t in live if t.mode == FakeTimer.PERIODIC]
    off = [t for t in live if t.mode == FakeTimer.ONE_SHOT]
    check(len(per) == 1 and per[0].us == 10_000 and len(off) == 1 and off[0].us == 500,
          "the default 5 %%: lit every 10 ms, dark after 500 us (%r)" % [(t.mode, t.us) for t in live])
    per, off = per[0], off[0]
    for _ in range(3):
        off.callback(off)
        per.callback(per)
    writes = [c[3] for c in take() if c[0] == "i2c"]
    check(writes == [b"\xa0", b"\x80"] * 3, "two writes a period (%r)" % writes)
    check(off.live and off.us == 500, "the one-shot re-armed each period")
    led.brightness(30)
    check([t.us for t in FakeTimer.made if t.live and t.mode == FakeTimer.ONE_SHOT] == [3000],
          "brightness(30) while on: 3 ms of 10")
    led.off()
    check(not [t for t in FakeTimer.made if t.live] and led.value() == 0, "off: both timers stop")
    check(take()[-1:] == [("i2c", 0x20, 2, b"\xa0")], "and the LED is left dark")
    board.led_brightness(led, 100)
    del FakeTimer.made[:]
    led.toggle()
    check(led.value() == 1 and not FakeTimer.made and take() == [("i2c", 0x20, 2, b"\x80")],
          "100 %: simply lit, no timers")
    led.off()
    take()

    print("port 0 shared: the ESP32's EN and IO9 next to the LED")
    board.led_brightness(led, 5)
    take()
    check(board.modem_power(True) is True and take() == [("i2c", 0x20, 2, b"\xa8")],
          "modem_power(True): EN (bit 3) set, the rest safe (A8h)")
    check(board.modem_power(True) and take() == [], "  again: no write")
    led.on()
    per = [t for t in FakeTimer.made if t.live and t.mode == FakeTimer.PERIODIC][-1]
    off = [t for t in FakeTimer.made if t.live and t.mode == FakeTimer.ONE_SHOT][-1]
    off.callback(off)
    per.callback(per)
    writes = [c[3] for c in take() if c[0] == "i2c"]
    check(writes == [b"\x88", b"\xa8", b"\x88"], "the LED's edges keep EN set (%r)" % writes)
    board.modem_download(True)
    check(take() == [("i2c", 0x20, 2, b"\x98")], "modem_download(True): bit 4 too, the LED lit kept (98h)")
    off.callback(off)                                    # the LED goes dark between
    board.modem_power(False)                             # a main-thread change
    writes = [c[3] for c in take() if c[0] == "i2c"]
    check(writes == [b"\xb8", b"\xb0"], "  a change after an LED edge starts from it (%r)" % writes)
    board.modem_download(False)
    led.off()
    take()
    check(b3._out0 == 0xA0, "everything off: back to A0h, the power-up value")

    print("background and the slot commands")
    ran = []
    board.background(lambda *a: ran.append(a), (1, 2))
    check(ran == [(1, 2)], "background runs fn on core 0, at once")

    mp = types.ModuleType("micropython")                # what tspico needs on top
    mp.const = lambda x: x
    sys.modules["micropython"] = mp
    import TS.tspico as t
    sent = []
    t.SEND_MSG = lambda msg, msg2, st, force=False: sent.append((msg, st))
    t.TLM = lambda *a, **k: None
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, f_name="")
    t.MQ = types.SimpleNamespace(put=lambda b: None)
    t.LOG = lambda *a: None
    del sent[:]
    t.BLKRCV(bytes(10), "")
    check(sent == [("No ROM image mounted", t._3_F_Invalid_file)], "BLKRCV with nothing mounted: Report F, as v2")

    print("tpi:boot and tpi:dock switch slots")
    os.chdir(d)
    with open("config.ini", "w") as f:
        f.write('{"ROM_SLOT": 1, "ROM_SM": 10}')
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, ROM_SM=10, bank_sm=0x01, dck_prev_mem=2, dck_prev_slot=0, f_name="")
    t.LOG = lambda *a: None
    t.utime = types.SimpleNamespace(sleep=lambda s: None)
    put_slot("F01.bin", 0x10)
    board.start_memory(0x0A, 0x01)                          # served: boot F01, dock F00/F01
    take()

    def pre(m, s):
        return bytes((0, 0, 0, m & 0xFF, m >> 8, s & 0xFF, s >> 8, 0, 0, 0))

    def switches():
        return [c for c in take() if c[0] == "switch"]

    del sent[:]
    t.MEMBOOT(pre(2, 7), "")                                 # F07: no file
    check(sent and sent[-1][1] == t._3_F_Invalid_file and "No ROM in Flash slot 7" in sent[-1][0],
          "tpi:boot CODE 2,7 with no F07.bin: Report F (%r)" % sent[-1:])
    check(t.TSP.bank_sm == 0x01 and not switches(), "  and nothing changed, nothing switched")
    with open("config.ini") as f:
        check('"ROM_SLOT": 1' in f.read(), "  config.ini untouched")
    del sent[:]
    t.MEMBOOT(pre(2, 4), "")
    sw = switches()
    f04 = open(os.path.join(b3.SLOTS_DIR, "F04.bin"), "rb").read()
    check(sent and sent[-1][1] == t._1_OK and len(sw) == 1 and sw[0][1:] == (("exrom", f04[16384:]), ("home", f04[:16384])),
          "tpi:boot CODE 2,4: one switch, HOME and EXROM from F04 (a 200 ms reset), the dock untouched")
    with open("config.ini") as f:
        check('"ROM_SLOT": 4' in f.read(), "  config.ini: ROM_SLOT 4 (LOAD_CONFIG uses it once)")
    del sent[:]
    t.MEMDOCK(pre(2, 8), "")
    got = take()
    names = [c[0] for c in got]
    check(IMG[2] == f08 + f09 and "switch" not in names and "hold" not in names,
          "tpi:dock CODE 2,8: the dock alone, live (no reset): F08 then F09")
    check(got.index(("dock", False)) < names.index("load_at") and names.index("load_at") < got.index(("dock", True)),
          "  DOCK serving off for the copy, on again after")
    check(all(c[3] <= 32768 for c in got if c[0] == "load_at"), "  in halves of 32K at most: no 64K buffer")
    t.MEMBOOT(pre(2, 4), "")
    check(not switches(), "tpi:boot to the slot already booted: no switch, no reset")

    print("writes into the dock")
    board.start_memory(0x0A, 0x01)
    check(("dock_writes", False) in take(), "a flash dock at boot: read-only")
    t.MEMDOCK(pre(1, 4), "")                                 # RAM slots 4 and 5: empty, 64K of RAM
    got = take()
    check(("dock_writes", True) in got and not [c for c in got if c[0] == "read"],
          "tpi:dock CODE 1,4: writes stored; nothing saved on leaving a flash dock")
    data = bytes(range(256)) * 256
    IMG[2][:] = data                                         # the program's data, written by the Z80
    t.MEMDOCK(pre(2, 10), "")
    got = take()
    s4 = open(os.path.join(b3.SLOTS_DIR, "S04.bin"), "rb").read()
    s5 = open(os.path.join(b3.SLOTS_DIR, "S05.bin"), "rb").read()
    check(s4 + s5 == data, "leaving the RAM dock: its 64K saved to S04 and S05")
    names = [c[0] for c in got]
    check(names.index("read") < names.index("load_at") and ("dock_writes", False) in got,
          "  before the new dock is loaded; the flash dock that follows is read-only")
    t.MEMDOCK(pre(1, 4), "")
    take()
    check(IMG[2] == data, "back to RAM slot 4: the data is there again")
    board.start_memory(0x0A, 0x01)
    take()
    check(not os.path.exists(os.path.join(b3.SLOTS_DIR, "S04.bin")), "and a boot clears it, as v2's power-off")

    print("cartridge dock mode (tpi:dock CODE 0,3): DOCK left to the 2068's dock slot")
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, ROM_SM=10, bank_sm=0x01,
                                  dck_prev_mem=2, dck_prev_slot=0, f_name="", zx48=False, ZX_TAPE_COMPAT=False)
    t.MEMDOCK(pre(1, 4), "")                                 # a RAM dock with the Z80's data in it
    take()
    IMG[2][:] = data
    del sent[:]
    t.MEMDOCK(pre(0, 3), "")
    got = take()
    check(sent[-1] == ("DOCK is the cartridge slot", t._1_OK) and t.TSP.dock_cart,
          "CODE 0,3: OK, \"DOCK is the cartridge slot\" (%r)" % sent[-1:])
    check(("dock", False) in got and ("dock", True) not in got
          and not [c for c in got if c[0] == "load_at" and c[1] == 2],
          "  DOCK serving off, and stays off: nothing loaded into the dock")
    s4 = open(os.path.join(b3.SLOTS_DIR, "S04.bin"), "rb").read()
    s5 = open(os.path.join(b3.SLOTS_DIR, "S05.bin"), "rb").read()
    check(s4 + s5 == data, "  the RAM dock left behind is saved first")
    check(t.getDock() == (1, 4), "  the TS-Pico slot is kept: getDock still says 1,4")
    with open("config.ini") as f:
        check('"DOCK_CART": true' in f.read(), "  config.ini: DOCK_CART true, for the next switch-on")
    del sent[:]
    t.MEMDOCK(pre(0, 0), "")
    check(sent[-1] == ("DOCK is the cartridge slot", t._1_OK), "CODE 0,0 reports it (%r)" % sent[-1:])
    t.MEMBOOT(pre(2, 1), "")
    check(("dock", True) not in take(), "tpi:boot in cartridge dock mode leaves the DOCK unserved")
    cimg = os.path.join(d, "cart.bin")
    with open(cimg, "wb") as f:
        f.write(bytes(65536))
    board.write_slot(1, 4, cimg)                             # the kept dock slot rewritten under it: no reload
    check(("dock", True) not in take(), "a slot write in cartridge dock mode doesn't serve the DOCK")
    del sent[:]
    t.ZX48(pre(0, 0), "")
    check(sent[-1] == ("The dock is the cartridge slot.", t._4_Q_Parameter) and not t.TSP.zx48,
          "tpi:zx48 refused: Report Q, ZX48 mode not entered (%r)" % sent[-1:])
    board.start_memory(0x06, 0x41)                           # a boot in cartridge dock mode
    got = take()
    check(("dock", False) in got and ("dock", True) not in got
          and not [c for c in got if c[0] == "load_at" and c[1] == 2],
          "a boot with dock_cart on: DOCK not served, not loaded")
    t.TSP.ROM_SM, t.TSP.bank_sm = 0x06, 0x41
    t.TSP.f_name = "/sd/TAP/romupdate.rom"                   # an updater picking its slot
    del sent[:]
    t.MEMDOCK(pre(2, 8), "")
    check(sent[-1] == ("The dock is the cartridge slot.", t._4_Q_Parameter) and t.TSP.dock_cart
          and ("dock", True) not in take(), "leaving it with a .ROM mounted: Report Q, nothing moved (%r)" % sent[-1:])
    t.TSP.f_name = ""
    del sent[:]
    t.MEMDOCK(pre(2, 8), "")
    got = take()
    check(sent[-1] == ("Change DOCK to MEM=2, PAGE=8", t._1_OK) and not t.TSP.dock_cart,
          "CODE 2,8 ends it: OK (%r)" % sent[-1:])
    check(IMG[2] == f08 + f09 and ("dock", True) in got, "  the dock is loaded and served again: F08 then F09")
    with open("config.ini") as f:
        check('"DOCK_CART": false' in f.read(), "  config.ini: DOCK_CART false")
    t.MEMDOCK(pre(0, 2), "")
    got = take()
    check(t.TSP.dock_cart and ("dock", False) in got and ("dock", True) not in got,
          "CODE 0,2 swaps back into cartridge dock mode")
    t.MEMDOCK(pre(0, 2), "")
    got = take()
    check(not t.TSP.dock_cart and t.getDock() == (2, 8) and ("dock", True) in got,
          "  and out again, to flash 8")
    board.dock_cart(False)
    board.start_memory(0x0A, 0x01)
    take()

    print("writing slots (tpi:blkrcv on v3)")
    img = os.path.join(d, "temp.bin")

    def image(n, fill=0x5A):
        with open(img, "wb") as f:
            f.write(bytes((fill + i) & 0xFF for i in range(n)))
        return open(img, "rb").read()

    rom16 = image(16384)
    take()
    check(board.write_slot(2, 6, img) == "Flash slot 6", "a 16K .ROM into flash slot 6")
    f06 = open(os.path.join(b3.SLOTS_DIR, "F06.bin"), "rb").read()
    check(f06 == rom16 + bytes(16384), "  F06.bin: the image, zero-padded to 32K")
    dck = image(65536, 0x33)
    check(board.write_slot(1, 12, img) == "SRAM slots 12-13", "a 64K .DCK into SRAM slots 12-13")
    s12 = open(os.path.join(b3.SLOTS_DIR, "S12.bin"), "rb").read()
    s13 = open(os.path.join(b3.SLOTS_DIR, "S13.bin"), "rb").read()
    check(s12 + s13 == dck, "  S12 and S13: the two halves")
    for bad, why in ((7, "an odd slot"), (14 + 2, "past slot 15")):
        try:
            board.write_slot(2, bad, img)
            ok = False
        except ValueError:
            ok = True
        check(ok, "a 64K image into %s: ValueError" % why)
    image(65537)
    try:
        board.write_slot(2, 4, img)
        ok = False
    except ValueError:
        ok = True
    check(ok, "an image over 64K: ValueError")
    board.start_memory(0x0A, 0xA1)                          # dock flash 10-11 served
    take()
    cart = image(65536, 0x77)
    board.write_slot(2, 10, img)
    got = take()
    check(IMG[2] == cart and ("dock", False) in got and ("dock", True) in got,
          "writing the slots in the DOCK: reloaded there, live")
    new_rom = image(32768, 0x11)
    board.write_slot(2, 1, img)
    check(not [c for c in take() if c[0] in ("switch", "load", "hold")],
          "writing the booted slot: the running ROM isn't touched (next boot)")
    board.map_slots(0x0A, 0x31)                              # tpi:dock CODE 2,3, boot still 2,1
    check(not [c for c in take() if c[0] == "switch"],
          "  a tpi:dock after it: no switch, no reset into the new ROM")
    board.map_slots(0x0A, 0x31, reboot=True)                 # tpi:boot CODE 2,1, the slot booted now
    sw = [c for c in take() if c[0] == "switch"]
    check(len(sw) == 1 and sw[0][1:] == (("exrom", new_rom[16384:]), ("home", new_rom[:16384])),
          "  then tpi:boot to the same slot: the new ROM, one switch (romupd3's \"Boot ... NOW\")")
    board.map_slots(0x0A, 0x31, reboot=True)
    check(not [c for c in take() if c[0] == "switch"], "  and once loaded, a second tpi:boot there: no switch")
    board.write_slot(2, 6, img)                              # not the booted slot
    board.map_slots(0x0A, 0x31, reboot=True)
    check(not [c for c in take() if c[0] == "switch"], "writing another slot: tpi:boot to the booted one still no switch")
    board.start_memory(0x0A, 0x01)
    board.write_slot(2, 1, img)
    board.start_memory(0x0A, 0x01)                           # a power cycle loads it anyway
    take()
    board.map_slots(0x0A, 0x01, reboot=True)
    check(not [c for c in take() if c[0] == "switch"], "a boot after the write clears it: tpi:boot then no switch")
    board.start_memory(0x0B, 0x01)                           # boot SD slot 1: no SD file, flash F01 stands in
    take()
    newer = image(32768, 0x44)
    board.write_slot(2, 1, img)
    board.map_slots(0x0B, 0x01, reboot=True)
    sw = [c for c in take() if c[0] == "switch"]
    check(len(sw) == 1 and sw[0][1:] == (("exrom", newer[16384:]), ("home", newer[:16384])),
          "booted from SD slot 1 standing in for flash 1: writing flash 1 reloads it too")

    sent_w = []
    t.SEND_MSG = lambda msg, msg2, st, force=False: sent_w.append((msg, msg2, st))
    t.LOG = lambda *a: None
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, f_name="/sd/TAP/game.dck")
    calls_w = []
    real_ws = t.board.write_slot
    t.board.write_slot = lambda m, s_, p: calls_w.append((m, s_, p)) or "Flash slots 4-5"
    t.BLKRCV(pre(2, 5), "")
    check(not calls_w and sent_w[-1][2] == t._8_A_Invalid_arg, "BLKRCV, a .DCK into odd slot 5: Report A, nothing written")
    t.BLKRCV(pre(3, 4), "")
    check(not calls_w and sent_w[-1][2] == t._8_A_Invalid_arg, "MEM 3: Report A")
    t.BLKRCV(pre(2, 4), "")
    check(calls_w == [(2, 4, "/TMP/temp.bin")] and sent_w[-1][:1] == ("Wrote Flash slots 4-5",) and sent_w[-1][2] == t._1_OK,
          "CODE 2,4: /TMP/temp.bin into flash 4, 0 OK (%r)" % sent_w[-1:])
    del calls_w[:]
    t.TSP.f_name = "/sd/TAP/test.rom"
    t.BLKRCV(pre(2, 0), "")
    check(not calls_w and sent_w[-1][2] == t._4_Q_Parameter and "Flash slot 0" in sent_w[-1][0],
          "CODE 2,0 (the Spectrum ROM): Report Q, nothing written (%r)" % (sent_w[-1:],))
    t.BLKRCV(pre(2, 1), "")
    t.BLKRCV(pre(1, 0), "")
    check(calls_w == [(2, 1, "/TMP/temp.bin"), (1, 0, "/TMP/temp.bin")],
          "CODE 2,1 (the 2068 ROM, the manual's A.5) and CODE 1,0 (SRAM): written")
    t.TSP.f_name = "/sd/TAP/game.dck"
    t.board.write_slot = lambda m, s_, p: (_ for _ in ()).throw(OSError(28, "ENOSPC"))
    t.BLKRCV(pre(2, 4), "")
    check(sent_w[-1][0] == "Writing the slot failed" and sent_w[-1][2] == t._3_F_Invalid_file,
          "a write that fails: Report F, said so")
    t.board.write_slot = real_ws

    print("SD slots (MEM 3, phase 6)")
    sd_dir = os.path.join(d, "sd", "slots")
    os.makedirs(sd_dir)
    b3.SD_SLOTS_DIR = sd_dir
    check(board.SD_SLOTS is True and t.MEM_MAX() == 3, "the v3 card takes MEM 3")

    def put_sd(name, fill):
        with open(os.path.join(sd_dir, name), "wb") as f:
            f.write(bytes((fill + i) & 0xFF for i in range(32768)))
        return open(os.path.join(sd_dir, name), "rb").read()

    sd08, sd09, sd04 = put_sd("F08.bin", 0xC8), put_sd("F09.bin", 0xC9), put_sd("F04.bin", 0xC4)
    mounts = []
    no_card = [False]
    real_sd = (t.ACTIVATE_SD, t.DEACTIVATE_SD, t.ACTIVATE_MQ)

    def act_sd(tries=None):
        mounts.append("mount")
        if no_card[0]:
            raise OSError(19, "no card")
    t.ACTIVATE_SD = act_sd
    t.DEACTIVATE_SD = lambda: mounts.append("umount")
    t.ACTIVATE_MQ = lambda: mounts.append("mq")
    sent_d = []
    t.SEND_MSG = lambda msg, msg2, st, force=False: sent_d.append((msg, msg2, st))
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, ROM_SM=10, bank_sm=0x01, dck_prev_mem=2, dck_prev_slot=0, f_name="")
    board.start_memory(0x0A, 0x01)
    take()
    t.MEMDOCK(pre(3, 8), "")
    got = take()
    check(IMG[2] == sd08 + sd09 and ("dock_writes", False) in got,
          "tpi:dock CODE 3,8: SD's F08 then F09, read-only")
    check(mounts == ["mount", "umount", "mq"], "  the SD card mounted around it, then the MQ back (%r)" % mounts)
    check(sent_d[-1] == ("Change DOCK to MEM=3, PAGE=8", "", t._1_OK), "  0 OK, nothing stood in (%r)" % sent_d[-1:])
    del mounts[:]
    t.MEMDOCK(pre(3, 10), "")                                # no SD F10/F11: flash's 10-11
    take()
    check(IMG[2] == cart, "tpi:dock CODE 3,10 with no SD file: flash slots 10-11 stand in")
    check(sent_d[-1][1] == "No SD slot: used flash", "  and the answer says so (%r)" % sent_d[-1:])
    del mounts[:]
    no_card[0] = True
    os.rename(sd_dir, sd_dir + ".out")                       # the card is out: /sd/slots isn't there
    t.MEMDOCK(pre(3, 8), "")
    take()
    check(IMG[2] == f08 + f09 and mounts == ["mount", "umount", "mq"],
          "no card: flash slots 8-9, no error, and the MQ still comes back")
    os.rename(sd_dir + ".out", sd_dir)
    no_card[0] = False
    del mounts[:]
    t.MEMDOCK(pre(2, 8), "")
    take()
    check(not mounts and IMG[2] == f08 + f09, "tpi:dock CODE 2,8: flash, as always, no SD mount")
    t.MEMDOCK(pre(4, 0), "")
    check(sent_d[-1][2] == t._8_A_Invalid_arg and sent_d[-1][1] == "OK values: MEM=1..3, PAGE=0..15",
          "MEM 4: Report A, and MEM 1..3 offered (%r)" % sent_d[-1:])
    del mounts[:]
    t.MEMBOOT(pre(3, 4), "")
    sw = switches()
    check(len(sw) == 1 and sw[0][1:] == (("exrom", sd04[16384:]), ("home", sd04[:16384])),
          "tpi:boot CODE 3,4: the ROM from the SD card's F04")
    check(mounts == ["mount", "umount", "mq"] * 2, "  mounted for the check and for the switch (%r)" % mounts)
    with open("config.ini") as f:
        cfg = json.load(f)
    check(cfg["ROM_SLOT"] == 4 and cfg["ROM_SM"] & 3 == 3, "  config.ini: boot MEM 3, slot 4 (once) (%r)" % cfg)
    t.MEMBOOT(pre(3, 7), "")
    check(sent_d[-1][0] == "No ROM in SD slot 7" and sent_d[-1][2] == t._3_F_Invalid_file,
          "tpi:boot CODE 3,7, neither on SD nor in flash: Report F (%r)" % sent_d[-1:])
    note = board.start_memory(0x0B, 0x07)                   # power-on: boot MEM 3 slot 7, empty
    take()
    check(note == "no ROM in SD slot 7: booted flash slot 1", "booting an empty SD slot: flash slot 1 (%r)" % note)
    note = board.start_memory(0x0B, 0x02)                   # SD slot 2: no file there, nor in flash
    take()
    check(note and note.startswith("no ROM in SD slot 2"), "  the same for slot 2 (%r)" % note)
    put_slot("F02.bin", 0x20)
    note = board.start_memory(0x0B, 0x02)
    take()
    check(note == "no SD slot 2: used flash slot 2", "SD slot 2 missing, flash slot 2 there: it boots, with a note (%r)" % note)
    board.start_memory(0x0A, 0x01)
    take()
    t.ACTIVATE_SD, t.DEACTIVATE_SD, t.ACTIVATE_MQ = real_sd
    t.SAVE_LOG = lambda: None
    for rom_sm, ok in ((15, True), (7, True), (13, True), (16, False), (3, False), (12, False)):
        with open("config.ini", "w") as f:
            json.dump({"ROM_SLOT": 4, "ROM_SM": rom_sm}, f)
        got = t.LOAD_CONFIG()["ROM_SM"]
        check((got == rom_sm) if ok else (got == 10),
              "LOAD_CONFIG, ROM_SM %d: %s (%r)" % (rom_sm, "used" if ok else "the default", got))
    with open("config.ini", "w") as f:
        json.dump({"ROM_SLOT": 4, "ROM_SM": 15}, f)             # boot SD 4, dock SD
    t.LOAD_CONFIG()
    with open("config.ini") as f:
        cfg = json.load(f)
    check(cfg["ROM_SM"] == 14 and cfg["ROM_SLOT"] == 1,
          "  an SD boot is one-shot: next time flash slot 1, the SD dock kept (%r)" % cfg)

    print("the modem: start, power on demand, idle off (step 4)")
    check(board.HAS_MODEM is True and t.MEM_MAX() == 3, "the v3 card has the modem")
    take()
    board.modem_start("2050", 300, 10)
    check(take() == [("modem_pace", 300), ("modem_mode", 1), ("modem", True)],
          "modem_start 2050: pace, mode 1, the 8251 answered")

    def esp_on():
        return bool(b3._out0 & 0x08)

    check(not esp_on(), "the ESP32 is off at start")
    POLL[0] = 4                                          # a program polls status only
    board.modem_service()
    check(not esp_on() and take() == [], "status polls alone don't power it")
    POLL[0] = 5                                          # an OUT to the 8251
    board.modem_service()
    check(esp_on(), "an OUT to the 8251: the ESP32 on")
    clock.ms += 1500
    POLL[0] = 4
    board.modem_service()
    check(("modem_line", True) not in take() and board.modem_status()[1] == "starting",
          "  Zimodem not heard from yet: not up, ESP32 starting")
    POLL[0] = 4 | 8                                      # core 1 saw READY.
    board.modem_service()
    check(take() == [] and board.modem_status()[1] == "on",
          "  core 1 saw READY. (bit 3) and brought the line up: on, nothing to tell tsbus")
    POLL[0] = 4
    for _ in range(20):                                  # a terminal polling, 20 minutes
        clock.ms += 60_000
        board.modem_service()
    check(esp_on(), "a program still polling: kept on past the idle time")
    POLL[0] = 2                                          # off-hook, nothing touched
    for _ in range(20):
        clock.ms += 60_000
        board.modem_service()
    check(esp_on(), "off-hook (a call): kept on")
    POLL[0] = 0
    clock.ms += 9 * 60_000
    board.modem_service()
    check(esp_on(), "on-hook and unused 9 minutes: still on")
    clock.ms += 61_000
    board.modem_service()
    check(not esp_on() and ("modem_line", False) in take(), "after 10 minutes: line down, the ESP32 off")
    POLL[0] = 1
    board.modem_service()
    check(esp_on(), "used again: on again")
    take()
    POLL[0] = 4
    clock.ms += 7999
    board.modem_service()
    check(("modem_line", True) not in take(), "  no READY.: not up for MODEM_BOOT_MS (8 s)")
    clock.ms += 1
    board.modem_service()
    check(take() == [("modem_line", True)], "  then up anyway (the fallback)")
    board.modem_start("off")
    check(not esp_on() and take()[:2] == [("modem_pace", 300), ("modem", False)],
          "modem_start off: ports unanswered, ESP32 off")
    POLL[0] = 1
    board.modem_service()
    check(not esp_on(), "  and an OUT doesn't wake it")
    POLL[0] = 0

    print("tpi:modem")
    sent_m = []
    t.SEND_MSG = lambda msg, msg1, st, force=False: sent_m.append((msg, msg1, st))
    t.LOG = lambda *a: None
    with open("config.ini", "w") as f:
        json.dump({"ROM_SLOT": 1, "ROM_SM": 10}, f)
    t.MODEM(bytes(10), "tpi:modem hayes")
    with open("config.ini") as f:
        cfg = json.load(f)
    check(sent_m[-1] == ("Modem: hayes mode", "", t._1_OK) and cfg["MODEM_MODE"] == "hayes",
          "tpi:modem hayes: 0 OK, saved in config.ini (%r)" % (sent_m[-1:],))
    check(("modem_mode", 0) in take(), "  and the modem set up in Hayes mode")
    STATE[0] = 3
    t.MODEM(bytes(10), "tpi:modem")
    check(sent_m[-1] == ("Modem: hayes mode, ESP32 off", "Flow off; 3 calls, 2 made", t._1_OK),
          "tpi:modem: the state, shown; Hayes mode says flow (%r)" % (sent_m[-1:],))
    take()
    t.MODEM(bytes(10), "tpi:modem flow on")
    check(sent_m[-1] == ("Modem: flow on", "", t._1_OK) and take() == [("modem_flow", True)],
          "tpi:modem flow on: 0 OK, tsbus.modem_flow(True) (%r)" % (sent_m[-1:],))
    with open("config.ini") as f:
        check("MODEM_FLOW" not in json.load(f), "  and nothing saved in config.ini")
    FLOW[0] = 1
    t.MODEM(bytes(10), "tpi:modem")
    check(sent_m[-1][1] == "Flow on; 3 calls, 2 made", "  shown as on (%r)" % (sent_m[-1:],))
    FLOW[0] = 0
    t.MODEM(bytes(10), "tpi:modem FLOW OFF")
    check(sent_m[-1] == ("Modem: flow off", "", t._1_OK) and take() == [("modem_flow", False)],
          "tpi:modem flow off (any case): tsbus.modem_flow(False)")
    board.modem_start("2050")
    t.MODEM(bytes(10), "tpi:modem")
    check(sent_m[-1][1] == "Line connected; 3 calls, 2 made", "  2050 mode: the line state (%r)" % (sent_m[-1:],))
    STATE[0] = 0
    t.MODEM(bytes(10), "tpi:modem fast")
    check(sent_m[-1][2] == t._8_A_Invalid_arg and sent_m[-1][1] == "2050, hayes, off or flow on/off",
          "tpi:modem fast: Report A (%r)" % (sent_m[-1:],))
    t.board.HAS_MODEM = False
    t.MODEM(bytes(10), "tpi:modem")
    check(sent_m[-1] == ("No modem on this board", "", t._3_F_Invalid_file), "no modem (v2): Report F")
    t.board.HAS_MODEM = True
    for key, bad, good in (("MODEM_MODE", "fax", "2050"), ("MODEM_BAUD", -1, 300), ("MODEM_IDLE_MIN", 0, 10)):
        with open("config.ini", "w") as f:
            json.dump({"ROM_SLOT": 1, "ROM_SM": 10, key: bad}, f)
        got = t.LOAD_CONFIG()[key]
        check(got == good, "LOAD_CONFIG: %s %r replaced by %r (%r)" % (key, bad, good, got))
    board.modem_start("off")
    take()

    print("ACTIVATE_SD with the socket empty")
    logs = []
    t.LOG = lambda msg, lvl=0: logs.append(msg)
    t.SAVE_LOG = lambda: None
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, sd_present=True, sd_cid=None)
    t.SDCard = lambda *a: CALLS.append(("SDCard",)) or (_ for _ in ()).throw(AssertionError("SPI on an empty socket"))
    IN1[0] = 0xFF
    take()
    try:
        t.ACTIVATE_SD()
        raised = None
    except OSError as e:
        raised = e
    got = take()
    check(raised is not None and raised.args[0] == 19, "OSError(19), as a failed mount (%r)" % (raised,))
    check(not [c for c in got if c[0] in ("Pin", "SPI", "SDCard")],
          "no SD line touched, no SPI: only the switch read (%r)" % got)
    check(t.TSP.sd_present is False and logs and "detect switch" in logs[-1],
          "sd_present False; logged as a card that went (%r)" % logs[-1:])

    # The joystick: port 1's bits 0-5 (up, down, left, right, fire 1, fire 2),
    # low while pressed, as the Kempston byte 000FUDLR. Bits 6-7 (nBUSAK_L,
    # SD_CD) never reach it; fire 2 is fire.
    k = b3.kempston_byte
    check([k(0xFF & ~(1 << b)) for b in range(6)] == [8, 4, 2, 1, 16, 16],
          "kempston_byte: up 8, down 4, left 2, right 1, fire 16, fire 2 16")
    check(k(0xFF) == 0 and k(0x3F) == 0 and k(0xC0) == 0x1F,
          "kempston_byte: nothing pressed 0 whatever bits 6-7 say; all pressed 1Fh")
    # Speech: speech_start turns the chip on at a rate and volume and reads
    # /speech.txt; say converts text and queues it, or stops.
    print("speech")
    sys.path.insert(0, os.path.join(HERE, ".."))
    from TS import speech
    take()
    n = b3.speech_start(40, 90)
    got = take()
    check(got == [("speech", True, 90), ("speech_volume", 40), ("speech_ports", True)] and n == 0,
          "speech_start: tsbus.speech(True, rate), the volume, ports 17/37 on; no /speech.txt (%r)" % got)
    q, n = b3.say("Hello.")
    got = take()
    check(got == [("say", bytes(speech.allophones("Hello.")))] and q == n == len(speech.allophones("Hello.")),
          "say: the text's allophones, queued (%d)" % n)
    check(b3.say("  ") == (0, 0) and take() == [("say", None)], "say with nothing: stop now")
    SAY_ROOM[0] = 3
    q, n = b3.say("Press any key to continue.")
    take()
    check(q == 3 and n > 3, "a full queue: (queued, in the text) tells the caller (%d of %d)" % (q, n))
    SAY_ROOM[0] = 1024
    try:
        b3.say("[HH1 NOPE]")
        raised = False
    except ValueError:
        raised = True
    check(raised and take() == [], "an unknown allophone name: ValueError, nothing queued")

    # The greeting and the auto-mount (config.ini's SPEECH_GREETING and
    # AUTOMOUNT, set by tpi:greet and tpi:automount; TS2068_IO uses both).
    print("tpi:greet")
    sent_g = []
    t.SEND_MSG = lambda msg, msg1, st, force=False: sent_g.append((msg, msg1, st))
    t.board = board

    def cfg():
        with open("config.ini") as f:
            return json.load(f)

    with open("config.ini", "w") as f:
        json.dump({"ROM_SLOT": 1, "ROM_SM": 10}, f)
    t.GREET(bytes(10), "tpi:greet")
    check(sent_g[-1] == ("Greeting: off", "", t._1_OK), "no greeting: shown as off (%r)" % sent_g[-1:])
    take()
    t.GREET(bytes(10), "tpi:greet Hello David")
    check(cfg()["SPEECH_GREETING"] == "Hello David" and sent_g[-1] == ("Greeting: Hello David", "", t._1_OK),
          "tpi:greet TEXT: saved, 0 OK (%r)" % sent_g[-1:])
    check(take() == [("say", bytes(speech.allophones("Hello David")))], "  and said now")
    t.GREET(bytes(10), "tpi:greet")
    check(sent_g[-1][0] == "Greeting: Hello David", "tpi:greet: shown")
    t.GREET(bytes(10), "tpi:greet [HH1 NOPE]")
    check(sent_g[-1][2] == t._8_A_Invalid_arg and cfg()["SPEECH_GREETING"] == "Hello David",
          "an unknown allophone: Report A, the greeting kept")
    t.GREET(bytes(10), "tpi:greet OFF")
    check(cfg()["SPEECH_GREETING"] == "" and sent_g[-1][0] == "Greeting: off", "tpi:greet off: none")
    take()
    for key, bad, good in (("SPEECH_GREETING", 5, ""), ("AUTOMOUNT", None, ""),
                           ("PRINTER_AUTOLF", "yes", False), ("PRINTER_AUTOPG", 1, False),
                           ("PRINTER_SIZE", [80], [80, 72]), ("PRINTER_SIZE", [80, 300], [80, 72]),
                           ("PRINTER_SIZE", "80,72", [80, 72]), ("PRINTER_SIZE", [80.0, 72], [80, 72]),
                           ("PRINTER_SIZE", [0, 66], [0, 66]),
                           ("PRINTER_STYLE", "fancy", "zmakebas"), ("PRINTER_STYLE", [1], "zmakebas"),
                           ("PRINTER_STYLE", "plain", "plain"),
                           ("PRINTER_BMP", [500, 384], [512, 384]), ("PRINTER_BMP", [1024], [512, 384]),
                           ("PRINTER_BMP", [1024, 768], [1024, 768])):
        with open("config.ini", "w") as f:
            json.dump({"ROM_SLOT": 1, "ROM_SM": 10, key: bad}, f)
        got = t.LOAD_CONFIG()[key]
        check(got == good, "LOAD_CONFIG: %s %r replaced by %r" % (key, bad, got))
    with open("config.ini", "w") as f:
        json.dump({"ROM_SLOT": 1, "ROM_SM": 10}, f)
    got = t.LOAD_CONFIG()
    check(got["PRINTER_SIZE"] == [80, 72] and got["PRINTER_BMP"] == [512, 384],
          "LOAD_CONFIG: PRINTER_SIZE / PRINTER_BMP missing: the defaults (%r %r)"
          % (got["PRINTER_SIZE"], got["PRINTER_BMP"]))

    print("tpi:automount")
    tap_root = os.path.join(d, "TAP")
    os.makedirs(os.path.join(tap_root, "GAMES"))
    menu = bytes([19, 0, 0]) + bytes(20)
    with open(os.path.join(tap_root, "GAMES", "menu.tap"), "wb") as f:
        f.write(menu)
    with open(os.path.join(tap_root, "x.tap"), "wb") as f:
        f.write(b"ZXTape!\x1a")
    t.catalog.ROOT = tap_root
    t.TSP = types.SimpleNamespace(dock_cart=False, dck_prev_cart=False, cur_path=os.path.join(tap_root, "GAMES"), sd_present=True, f_name="",
                                  offset_tbl=[], offset=0, tap_idx=0, append=True, totlen=0)
    saved_sd = (t.ACTIVATE_SD, t.DEACTIVATE_SD, t.ACTIVATE_MQ)
    t.ACTIVATE_SD = act_sd
    t.DEACTIVATE_SD = lambda: mounts.append("umount")
    t.ACTIVATE_MQ = lambda: mounts.append("mq")
    mounts[:] = []
    t.AUTOMOUNT(bytes(10), "tpi:automount")
    check(sent_g[-1] == ("Auto-mount: off", "", t._1_OK), "none: shown as off")
    t.AUTOMOUNT(bytes(10), "tpi:automount menu")
    check(cfg()["AUTOMOUNT"] == "/GAMES/menu.tap" and sent_g[-1] == ("Auto-mount: /GAMES/menu.tap", "", t._1_OK),
          "tpi:automount menu: .tap added, saved from the top folder (%r)" % sent_g[-1:])
    check(mounts == ["mount", "umount", "mq"], "  the card looked at, then the bus back to the MQ (%r)" % mounts)
    t.AUTOMOUNT(bytes(10), "tpi:automount nope.tap")
    check(sent_g[-1] == ("Not found: ", "nope.tap", t._3_F_Invalid_file) and cfg()["AUTOMOUNT"] == "/GAMES/menu.tap",
          "a file that isn't there: Report F, the setting kept")
    t.AUTOMOUNT(bytes(10), "tpi:automount ../../../x.tap")
    check(sent_g[-1][2] == t._3_F_Invalid_file, "  nor a path out of the card's top folder")
    no_card[0] = True
    t.TSP.sd_present = False                                # as ACTIVATE_SD leaves it
    t.AUTOMOUNT(bytes(10), "tpi:automount menu.tap")
    check(sent_g[-1][2] == t._10_J_Invalid_IO, "no card: Report J (%r)" % sent_g[-1:])
    no_card[0] = False
    t.TSP.sd_present = True
    t.AUTOMOUNT(bytes(10), "tpi:automount off")
    check(cfg()["AUTOMOUNT"] == "" and sent_g[-1][0] == "Auto-mount: off", "tpi:automount off: none")

    print("AUTO_MOUNT at boot")
    copies = []
    real_copy, real_off = t.COPY_FILE, t.OFF_TABLE
    t.COPY_FILE = lambda a, b: copies.append((a, b)) or True
    t.OFF_TABLE = lambda: setattr(t.TSP, "offset_tbl", ["tbl"])
    del sent_g[:]
    puts = []
    t.MQ = types.SimpleNamespace(put=puts.append)
    ok = t.AUTO_MOUNT("/GAMES/menu.tap")
    check(ok and copies == [(os.path.join(tap_root, "GAMES", "menu.tap"), "/TMP/temp.tap")],
          "the file copied to /TMP/temp.tap (%r)" % copies)
    check(t.TSP.f_name.endswith("/GAMES/menu.tap") and t.TSP.totlen == len(menu) and t.TSP.append is False
          and t.TSP.offset_tbl == ["tbl"], "mounted: f_name, totlen, append off, the offset table")
    check(t.TSP.cur_path == os.path.join(tap_root, "GAMES"), "  the current folder unchanged")
    for name, why in (("/nope.tap", "a missing file"), ("/x.tap", "a TZX"), ("/GAMES", "not a .tap"),
                      ("/../x.tap", "a path out of the top")):
        t.TSP.f_name = "old"
        check(not t.AUTO_MOUNT(name) and t.TSP.f_name == "", "%s: nothing mounted" % why)
    t.COPY_FILE = lambda a, b: False
    check(not t.AUTO_MOUNT("/GAMES/menu.tap") and t.TSP.f_name == "", "a failed copy: nothing mounted")
    check(sent_g == [] and puts == [], "nothing sent to the 2068, ever: no orphan bytes")
    t.COPY_FILE, t.OFF_TABLE = real_copy, real_off
    t.ACTIVATE_SD, t.DEACTIVATE_SD, t.ACTIVATE_MQ = saved_sd

    print()
    if FAILS:
        print("%d FAILED" % len(FAILS))
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
