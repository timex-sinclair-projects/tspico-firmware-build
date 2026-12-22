# Which regulator feeds the RP2350's core on this v3 card? Read-only.
#
# Proto4 feeds the core from U33 (ME6211C12, 1.2 V) and ties the chip's own
# regulator's feedback pin (VREG_FB) to ground, so that regulator should never
# report "in regulation". On proto1 to proto3.1 it is the core's only supply.
# tsbus.c's core_regulator_off() relies on that difference, so run this on one
# of each BEFORE flashing a firmware that has it. The registers only are read.
#   python3 tools/pico-serial.py break
#   python3 tools/pico-serial.py run --file src/test/v3_core_regulator.py
#
# Expected: proto1 to proto3.1  VOUT_OK on in 1000 of 1000
#           proto4              VOUT_OK on in 0 of 1000
# Anything between the two means the test in tsbus.c isn't safe: don't flash.

import machine
import time

POWMAN = 0x40100000
VREG_STS = POWMAN + 0x08   # bit 4 VOUT_OK, bit 0 STARTUP
VREG = POWMAN + 0x0C       # bits 8:4 VSEL, bit 1 HIZ

vreg = machine.mem32[VREG]
ok = starting = 0
for _ in range(1000):
    sts = machine.mem32[VREG_STS]
    ok += (sts >> 4) & 1
    starting += sts & 1
    time.sleep_ms(1)
print("clock", machine.freq() // 1000000, "MHz")
print("VREG %08x: VSEL %d, HIZ %d" % (vreg, (vreg >> 4) & 0x1F, (vreg >> 1) & 1))
print("VOUT_OK on in", ok, "of 1000; STARTUP on in", starting)
if vreg & 2:
    print("The chip's regulator is already off (HIZ): the core has its own supply.")
elif ok == 1000:
    print("The chip's regulator feeds the core: proto1 to proto3.1.")
elif ok == 0:
    print("The chip's regulator is unused: proto4.")
else:
    print("UNCLEAR: don't flash a firmware with core_regulator_off().")
