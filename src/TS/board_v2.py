# The v2 TS-Pico (RP2040): the hardware behind TS/board.py.
#
# The code here was in main.py and TS/tspico.py until phase 4 of the v3 port
# plan (docs/v3-board-layer-proposal.md) moved it behind the board layer,
# unchanged. The 2068's memory is a parallel flash and an SRAM, steered by two
# PIO state machines (set_ctrl, sel_bank); ports 0Eh/0Fh are TS_IO_DUAL on
# PIO0 SM0; the SD card's SPI lines are the Z80 data lines D0-D2, so SD and the
# bus take turns.

import utime
import _thread

from machine import Pin, SPI, freq
from rp2 import StateMachine, asm_pio

from TS.tspico_io import TS_IO_DUAL, set_ctrl, sel_bank

NAME = "v2"
LABEL = "V2.2"      # tpi:info's Board line (6 columns at most)
PIO_MQ = True       # MQ is a PIO state machine: tspico_io may use its registers and DMA
SLOTS = True        # the 16 flash/SRAM slots: tpi:boot, tpi:dock, tpi:blkrcv
SD_SLOTS = False    # no MEM 3: slots come from the flash and SRAM chips only
HAS_MODEM = False   # no TS2050 modem: 73h/77h are not answered
HAS_JOYSTICK = False  # no joystick socket: 1Fh is not answered
HAS_SPEECH = False  # no audio output: tpi:say answers "No speech on this board"
HAS_CORE1 = True    # core 1 is free for background(): BLINK_LED, SAVE_LOG
BLOCK_BUF = None    # no shared block buffer: LOAD and SAVE allocate (v2 has the heap)
PSRAM_HEAP = False  # no PSRAM: nothing over BLOCK_SIZE is made on demand (board_v3)

# Holds SM0 while the SD card has GPIO 2-4 (sd_take_bus).
@asm_pio(
    autopull=True,
    pull_thresh=8,
)
def NULL_SM():
    nop()


_rom = None         # set_ctrl on SM4: /BE, A14_L and the flash/SRAM chip enables
_bank = None        # sel_bank on SM5: the A15-A18 slot lines
_cart = False       # dock_cart: the dock is the 2068's own dock slot, not a slot here
_VREG = 0x40064000  # VREG_AND_CHIP_RESET: the core regulator, VSEL in bits 7:4
_VSEL_1V20 = 13     # 1.20 V (11, the power-up value, is 1.10 V; RP2040 datasheet, VREG)


def early_init():
    """The bus-control pins at their idle levels, and the clock. main.py calls
    this first thing, before TS2068_IO."""
    U6_EN = Pin(12, Pin.OUT, Pin.PULL_UP)
    WAIT = Pin(14, Pin.OUT, Pin.PULL_DOWN)     # TS_IO_DUAL waits on GPIO 14 as /PICOSEL (the name is unverified: hardware.md)
    U10_ENA = Pin(19, Pin.OUT, Pin.PULL_UP)
    U13_ENA = Pin(20, Pin.OUT, Pin.PULL_UP)
    BE = Pin(21, Pin.OUT, Pin.PULL_UP)
    Pin(26, Pin.IN, Pin.PULL_DOWN)             # ROSCS
    U10_WE = Pin(27, Pin.OUT, Pin.PULL_UP)

    U6_EN.value(1)
    WAIT.value(1)
    U10_ENA.value(1)
    U13_ENA.value(1)
    BE.value(1)
    U10_WE.value(1)

    # The core up from 1.10 V to 1.20 V before the clock goes to 270 MHz, twice
    # the RP2040's rated 133. At 1.10 V a v2.6 board ran at 270 MHz but hung on
    # its first flash write (LOAD_CONFIG's SAVE_LOG), with USB dead, at every
    # power-up; writes passed there up to 260 MHz, and at 270 MHz once the core
    # had 1.20 V (2026-12-03). VREG is reset by a power-up only, not by a soft
    # reset, so a board that boots after Ctrl-D can still fail from cold.
    from machine import mem32                  # here: the host tests' machine stub has none
    mem32[_VREG] = (mem32[_VREG] & ~0xF0) | (_VSEL_1V20 << 4)
    utime.sleep_ms(1)                          # let the regulator settle
    freq(270_000_000)


def start_memory(rom_sm, bank_sm):
    """Start the two slot state machines and map the boot and dock slots."""
    global _rom, _bank
    # For DCK access and no ROM mapping, set_dck instead:
    #     StateMachine(4, set_dck, freq=150_000_000, jmp_pin=Pin(26), out_base=Pin(19, Pin.OUT))
    _rom = StateMachine(4, set_ctrl, freq=150_000_000, in_base=Pin(0, Pin.IN), jmp_pin=Pin(26), set_base=Pin(21, Pin.OUT), out_base=Pin(19, Pin.OUT))
    _rom.active(1)
    _bank = StateMachine(5, sel_bank, freq=150_000_000, jmp_pin=Pin(26), out_base=Pin(15, Pin.OUT))
    _bank.active(1)
    map_slots(rom_sm, bank_sm)


def rom_slot_empty(mem, slot):
    """This board can't tell an empty flash or SRAM slot: always False."""
    return False


def map_slots(rom_sm, bank_sm, reboot=False):
    """Switch the boot and dock slots, under a running 2068. reboot (tpi:boot
    sets it) means nothing here: the 2068 reads the slot's chip directly.
    With dock_cart on, the dock bits of the word set_ctrl gets are 11: on a
    dock read it enables neither chip, so the cartridge answers alone."""
    _rom.put(rom_sm | 12 if _cart else rom_sm)
    _bank.put(bank_sm)


def dock_cart(on):
    """The dock is a cartridge in the 2068's own dock slot (on), or the
    dock slot here (off). Takes effect at the next map_slots, which the
    caller makes; at boot, call it before start_memory."""
    global _cart
    _cart = bool(on)


def make_mq():
    """A new MQ: TS_IO_DUAL on PIO0 SM0, not started. It keeps the old SM's Y."""
    return StateMachine(0, TS_IO_DUAL, freq=30_000_000, out_base=Pin(2, Pin.OUT),
                        in_base=Pin(2, Pin.IN), jmp_pin=Pin(11),
                        sideset_base=Pin(12, Pin.OUT))


def restart_mq(MQ):
    """Stop MQ for 10 ms and start it again."""
    MQ.active(0)
    utime.sleep(0.01)
    MQ.active(1)


def card_present():
    """No detect switch on this board: None, only a mount can tell."""
    return None


def sd_card_ready():
    """ACTIVATE_SD asks this first: always True here, the mount finds out."""
    return True


def sd_take_bus():
    """Give GPIO 2-4 to the SD card: SM0 parked on NULL_SM (returned, as the
    new MQ), and U6 held off (GPIO 12 high) so the 2068 can't fight the card.
    make_mq() hands the bus back."""
    sm = StateMachine(0, NULL_SM, freq=15_000_000)
    sm.active(1)
    sm.active(0)
    Pin(12, Pin.OUT, value=1)
    return sm


def sd_cs():
    """The SD card's chip select: GPIO 28."""
    return Pin(28, Pin.OUT, Pin.PULL_UP)


def sd_spi():
    """SPI0 on GPIO 2-4 (SCK, MOSI, MISO): Z80 D0-D2."""
    return SPI(0, sck=Pin(2, Pin.IN), mosi=Pin(3, Pin.IN), miso=Pin(4, Pin.IN))


def sd_release_bus():
    """After the card is unmounted: CS high, GPIO 2-4 driven low until the bus
    state machine takes them back. Whether the clamp is needed (U6 keeps the
    2068 off these pins during SD use since #61) needs a scope (audit §4)."""
    Pin(28, Pin.OUT, Pin.PULL_UP).value(1)
    for p in (2, 3, 4):
        Pin(p, Pin.OUT).value(0)


# The LED dimmer: the Pico's LED on GPIO 25 is bright at full current, so
# while it is on it is driven by the RP2040's own PWM (slice 4, channel B) at
# LED_BRIGHTNESS % duty. config.ini's LED_BRIGHTNESS sets it (led_brightness).
LED_PWM_HZ = 1000
LED_BRIGHTNESS = 5


class PwmLED:
    """GPIO 25 with Pin's value, on, off and toggle, dimmed to LED_BRIGHTNESS %.

    The PWM hardware does the dimming: value() only writes the duty register,
    so it costs nothing while the LED is lit and is safe from either core
    (BLINK_LED runs on core 1). At 100 % the duty is full, so it is simply lit.
    Slice 4's channel A (GPIO 8 and 24) is not touched: only GPIO 25's pin
    function is PWM."""

    def __init__(self):
        from machine import PWM                    # here: the host tests' machine stub has none
        self._v = 0
        self._duty = 65535 * LED_BRIGHTNESS // 100
        self._pwm = PWM(Pin(25), freq=LED_PWM_HZ, duty_u16=0)

    def brightness(self, pct):
        """The duty as a percentage, 1-100."""
        self._duty = 65535 * pct // 100
        if self._v:
            self._pwm.duty_u16(self._duty)

    def value(self, v=None):
        if v is None:
            return self._v
        self._v = 1 if v else 0
        self._pwm.duty_u16(self._duty if self._v else 0)
        return None

    def on(self):
        self.value(1)

    def off(self):
        self.value(0)

    def toggle(self):
        self.value(not self._v)


def make_led():
    """The LED: GPIO 25, dimmed by PWM."""
    return PwmLED()


def led_brightness(led, pct):
    """config.ini's LED_BRIGHTNESS (1-100, %) for the LED make_led gave."""
    led.brightness(pct)


def background(fn, args):
    """Run fn(*args) on core 1."""
    _thread.start_new_thread(fn, args)
