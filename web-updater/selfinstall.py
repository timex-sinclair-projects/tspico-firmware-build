# TS-Pico serial self-install: a new firmware image over the USB serial port,
# with no BOOTSEL. PROTOTYPE (RP2040 only).
#
# Why: on Windows the browser can't reach the RP2040's boot ROM (WebUSB needs
# WinUSB, which Windows never binds to it) or write the RPI-RP2 drive (Chrome
# won't hand a page a drive root). The Pico's MicroPython serial port is a
# plain CDC device Windows drives itself, and Web Serial reaches it. So the
# running MicroPython installs the new image itself.
#
# The host (web-updater/serialinstall.js, tools/serial-install.py) sends this
# file into the raw REPL, then:
#
#   si_info()            -> "SI <fs_base> <fs_size> <machine>"
#   si_recv(n)           receive n bytes (a multiple of 4096), 4096 at a
#                        time, into the staging area at the top of flash.
#                        Prints "R" when ready, "K" after each block is
#                        written and read back, then "S <sha256 hex>" of what
#                        it read back.
#   si_go(n)             no reply: copy the staged image to flash offset 0,
#                        erase the filesystem, reset.
#   si_sum(n)            after the reboot, with this file sent again:
#                        "S <sha256 hex>" of flash 0..n, to check the copy.
#
# Staging overwrites the top of the LittleFS region, so the filesystem is
# unmounted first; si_go then erases the whole region, and the new
# MicroPython's _boot.py formats a fresh one (the same end state as the BOOTSEL
# path's wipe). The files step writes main.py and the rest afterwards.
#
# The copy itself can't run from flash (it rewrites it), so it's a few
# instructions of inline Thumb in the MicroPython heap (RAM) calling the boot
# ROM's flash routines (in mask ROM), with interrupts off and core 1 held in
# reset. If it's cut short (power, unplug), the Pico still has its boot ROM:
# BOOTSEL by hand and the drive or the Windows updater recovers it.

import machine, rp2, sys, hashlib, binascii, micropython, uctypes, os
from array import array

_SECTOR = 4096
_XIP = 0x10000000


def _fs():
    f = rp2.Flash()
    size = f.ioctl(4, 0) * f.ioctl(5, 0)
    return f, size


def _flash_size():
    # MicroPython puts the filesystem at the top of flash on the Pico
    # (MICROPY_HW_FLASH_STORAGE_BASE = flash size - storage bytes).
    return 2 * 1024 * 1024


def _fs_base():
    return _flash_size() - _fs()[1]


def _stage_off(n):
    # The staging area: the top of flash, 64K-aligned so si_go can use
    # 64K erases. It must not reach below where the image goes.
    off = (_flash_size() - n) & ~0xFFFF
    if off < n or off < _fs_base():
        raise ValueError('image too big to stage: %d' % n)
    return off


def si_info():
    print('SI', _fs_base(), _fs()[1], os.uname().machine)


def _umount():
    for m in (getattr(os, 'umount', None),):
        if m:
            try:
                m('/')
            except OSError:
                pass
    try:
        import vfs
        vfs.umount('/')
    except (ImportError, OSError, AttributeError):
        pass


def si_recv(n):
    if n <= 0 or n % _SECTOR:
        raise ValueError('size must be a positive multiple of 4096')
    if 'RP2040' not in os.uname().machine:
        raise ValueError('serial self-install is RP2040 only')
    off = _stage_off(n)
    f, _ = _fs()
    blk0 = (off - _fs_base()) // _SECTOR
    _umount()
    buf = bytearray(_SECTOR)
    back = bytearray(_SECTOR)
    mv = memoryview(buf)
    h = hashlib.sha256()
    rd = sys.stdin.buffer
    micropython.kbd_intr(-1)            # a 03h in the image is data, not Ctrl-C
    try:
        sys.stdout.write('R')
        for i in range(n // _SECTOR):
            got = 0
            while got < _SECTOR:
                k = rd.readinto(mv[got:])
                if k:
                    got += k
            f.writeblocks(blk0 + i, buf)        # erases, then programs
            f.readblocks(blk0 + i, back)
            h.update(back)
            sys.stdout.write('K')
    finally:
        micropython.kbd_intr(3)
    print('\nS', binascii.hexlify(h.digest()).decode())


def si_sum(n):
    h = hashlib.sha256()
    for o in range(0, n, _SECTOR):
        h.update(uctypes.bytearray_at(_XIP + o, _SECTOR))
    print('S', binascii.hexlify(h.digest()).decode())


def _rom_fn(code):
    m = machine.mem16
    tab = m[0x14]                       # the boot ROM's function table
    want = ord(code[0]) | (ord(code[1]) << 8)
    while True:
        c = m[tab]
        if c == 0:
            raise OSError('no ROM function ' + code)
        if c == want:
            return m[tab + 2]
        tab += 4


# Parameter block for _copy (word offsets in brackets):
#  [0] connect_internal_flash   [1] flash_exit_xip     [2] flash_range_erase
#  [3] flash_range_program      [4] flash_flush_cache  [5] flash_enter_cmd_xip
#  [6] source, an XIP address   [7] target offset      [8] bytes left
#  [9] RAM buffer (4096)        [10] erase start       [11] erase length
#  [12] watchdog CTRL address   [13] its TRIGGER bit
@micropython.asm_thumb
def _copy(r0):
    cpsid(i)
    mov(r7, r0)
    label(LOOP)
    # 4K from the staged image (read through XIP) into RAM
    ldr(r1, [r7, 24])
    ldr(r2, [r7, 36])
    mov(r3, 1)
    lsl(r3, r3, 10)
    label(CP)
    ldr(r0, [r1, 0])
    str(r0, [r2, 0])
    add(r1, 4)
    add(r2, 4)
    sub(r3, 1)
    bne(CP)
    # XIP off; erase the target sector; program it from RAM; XIP back on
    ldr(r6, [r7, 0])
    bl(CALL)
    ldr(r6, [r7, 4])
    bl(CALL)
    ldr(r0, [r7, 28])
    mov(r1, 1)
    lsl(r1, r1, 12)
    mov(r2, r1)
    mov(r3, 0x20)
    ldr(r6, [r7, 8])
    bl(CALL)
    ldr(r0, [r7, 28])
    ldr(r1, [r7, 36])
    mov(r2, 1)
    lsl(r2, r2, 12)
    ldr(r6, [r7, 12])
    bl(CALL)
    ldr(r6, [r7, 16])
    bl(CALL)
    ldr(r6, [r7, 20])
    bl(CALL)
    # next sector
    mov(r1, 1)
    lsl(r1, r1, 12)
    ldr(r0, [r7, 24])
    add(r0, r0, r1)
    str(r0, [r7, 24])
    ldr(r0, [r7, 28])
    add(r0, r0, r1)
    str(r0, [r7, 28])
    ldr(r0, [r7, 32])
    sub(r0, r0, r1)
    str(r0, [r7, 32])
    bne(LOOP)
    # erase the filesystem region (staging included), 64K at a time
    ldr(r6, [r7, 0])
    bl(CALL)
    ldr(r6, [r7, 4])
    bl(CALL)
    ldr(r0, [r7, 40])
    ldr(r1, [r7, 44])
    mov(r2, 1)
    lsl(r2, r2, 16)
    mov(r3, 0xD8)
    ldr(r6, [r7, 8])
    bl(CALL)
    ldr(r6, [r7, 16])
    bl(CALL)
    ldr(r6, [r7, 20])
    bl(CALL)
    # reset the chip through the watchdog
    ldr(r0, [r7, 48])
    ldr(r1, [r7, 52])
    str(r1, [r0, 0])
    label(HANG)
    b(HANG)
    label(CALL)
    bx(r6)


def _params(n, buf_addr):
    if n <= 0 or n % _SECTOR:
        raise ValueError('size must be a positive multiple of 4096')
    off = _stage_off(n)
    erase = max((n + 0xFFFF) & ~0xFFFF, _fs_base())
    return array('I', [
        _rom_fn('IF'), _rom_fn('EX'), _rom_fn('RE'),
        _rom_fn('RP'), _rom_fn('FC'), _rom_fn('CX'),
        _XIP + off, 0, n,
        buf_addr, erase, _flash_size() - erase,
        0x40058000, 0x80000000,
    ])


def si_go(n):
    buf = bytearray(_SECTOR)
    p = _params(n, uctypes.addressof(buf))
    # The boot ROM's flash routines at the boot clock, not the firmware's
    # 270 MHz (v2.6 boards hang writing flash there at the default VREG).
    machine.freq(125_000_000)
    m = machine.mem32
    m[0x40058000 + 0x1C] = 0            # watchdog SCRATCH4: no "jump to PC" boot
    m[0x40010000 + 0x08] = 0x1FFFC      # PSM WDSEL: reset all but the oscillators
    m[0x50000444] = 0xFFF               # DMA CHAN_ABORT: every channel
    m[0x40010000 + 0x04] |= 1 << 16     # PSM FRCE_OFF proc1: core 1 off, out of flash
    _copy(uctypes.addressof(p))
