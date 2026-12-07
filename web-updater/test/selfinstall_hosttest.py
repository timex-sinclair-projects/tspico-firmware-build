#!/usr/bin/env python3
"""Host test for web-updater/selfinstall.py and tools/serial-install.py.

Runs selfinstall.py on CPython against a fake RP2040: a 2 MB flash with the
MicroPython filesystem at the top (rp2.Flash), the boot ROM's function table
(machine.mem16), stdin fed from bytes. Checks that si_recv stages the image at
the top of flash and reports the hash of what it read back, that si_go builds
the copier's parameter block right (ROM functions, source, erase range, the
registers it pokes), and that a too-big image is refused. The copier itself
is Thumb code: it only runs on a Pico (tools/serial-install.py).

    python3 web-updater/test/selfinstall_hosttest.py
"""

import hashlib, io, os, pathlib, struct, sys, types, importlib.util

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent / 'selfinstall.py'
TOOL = HERE.parent.parent / 'tools' / 'serial-install.py'

FLASH = 2 * 1024 * 1024
FS_BYTES = 1408 * 1024
FS_BASE = FLASH - FS_BYTES
fails = 0


def check(cond, what):
    global fails
    print(('ok   ' if cond else 'FAIL ') + what)
    if not cond:
        fails += 1


class Flash:
    def __init__(self, mem):
        self.mem = mem

    def ioctl(self, op, arg):
        return {4: FS_BYTES // 4096, 5: 4096}[op]

    def writeblocks(self, blk, buf, off=None):
        a = FS_BASE + blk * 4096
        assert off is None and len(buf) == 4096
        self.mem[a:a + 4096] = buf

    def readblocks(self, blk, buf):
        a = FS_BASE + blk * 4096
        buf[:] = self.mem[a:a + 4096]


class Mem:
    def __init__(self, width):
        self.w = width
        self.d = {}

    def __getitem__(self, a):
        return self.d.get(a, 0)

    def __setitem__(self, a, v):
        self.d[a] = v & ((1 << (8 * self.w)) - 1)


def load(stdin_bytes, machine_name='Raspberry Pi Pico with RP2040'):
    flash = bytearray(b'\xee' * FLASH)
    mem16 = Mem(2)
    # A boot ROM function table at 0x100: 'IF','EX','RE','RP','FC','CX', end.
    mem16[0x14] = 0x100
    for i, c in enumerate(['IF', 'EX', 'RE', 'RP', 'FC', 'CX']):
        mem16[0x100 + 4 * i] = ord(c[0]) | (ord(c[1]) << 8)
        mem16[0x102 + 4 * i] = 0x2001 + 0x10 * i
    mem32 = Mem(4)
    mem32[0x40010004] = 0x5
    freq = []
    machine = types.SimpleNamespace(mem16=mem16, mem32=mem32, freq=lambda f=None: freq.append(f))
    fl = Flash(flash)
    rp2 = types.SimpleNamespace(Flash=lambda: fl)
    kbd = []
    mp = types.SimpleNamespace(kbd_intr=kbd.append, asm_thumb=lambda f: f)
    copied = []
    uctypes = types.SimpleNamespace(addressof=lambda o: id(o) & 0x3FFFFFFF,
                                    bytearray_at=lambda a, n: flash[a - 0x10000000:a - 0x10000000 + n])
    umounts = []
    fake_os = types.SimpleNamespace(uname=lambda: types.SimpleNamespace(machine=machine_name),
                                    umount=umounts.append)
    out = io.StringIO()
    stdin = types.SimpleNamespace(buffer=io.BytesIO(stdin_bytes))
    fake_sys = types.SimpleNamespace(stdin=stdin, stdout=out)
    mods = dict(machine=machine, rp2=rp2, micropython=mp, uctypes=uctypes, os=fake_os, sys=fake_sys)
    saved = {k: sys.modules.get(k) for k in mods}
    sys.modules.update(mods)
    try:
        g = {'__name__': 'selfinstall'}
        src = SRC.read_text()
        exec(compile(src, str(SRC), 'exec'), g)
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    g['_copy'] = lambda addr: copied.append(addr)
    import builtins
    g['print'] = lambda *a, **k: out.write(' '.join(str(x) for x in a) + '\n')
    return types.SimpleNamespace(g=g, flash=flash, out=out, kbd=kbd, mem32=mem32, freq=freq,
                                 copied=copied, umounts=umounts)


def main():
    img = bytes((i * 7 + 3) & 0xFF for i in range(3 * 4096 + 0)) + b'\x03' * 4096
    n = len(img)
    f = load(img)
    f.g['si_info']()
    check(f.out.getvalue().startswith('SI %d %d' % (FS_BASE, FS_BYTES)), 'si_info reports the filesystem')
    f.out.seek(0); f.out.truncate()
    f.g['si_recv'](n)
    o = f.out.getvalue()
    stage = (FLASH - n) & ~0xFFFF
    check(o.startswith('R' + 'K' * (n // 4096)), 'si_recv: R, then one K per block')
    check(bytes(f.flash[stage:stage + n]) == img, 'staged at the top of flash, 64K aligned (%x)' % stage)
    check(o.strip().endswith(hashlib.sha256(img).hexdigest()), 'si_recv reports the read-back hash')
    check(f.kbd == [-1, 3], 'Ctrl-C off while receiving, back on after')
    check(f.umounts == ['/'], 'filesystem unmounted before staging')

    f.g['si_go'](n)
    p = f.g.get('p')
    check(len(f.copied) == 1, 'si_go calls the copier once')
    check(f.freq == [125_000_000], 'si_go drops to 125 MHz first')
    check(f.mem32[0x40010004] == 0x5 | (1 << 16), 'core 1 forced off, other bits kept')
    check(f.mem32[0x40010008] == 0x1FFFC, 'watchdog resets all but the oscillators')
    check(f.mem32[0x50000444] == 0xFFF, 'every DMA channel aborted')
    check(f.mem32[0x4005801C] == 0, 'no watchdog jump-to-PC')

    # The copier's parameter block (word order in selfinstall.py's comment).
    p = list(f.g['_params'](n, 0x20012340))
    check(p[:6] == [0x2001, 0x2011, 0x2021, 0x2031, 0x2041, 0x2051],
          'ROM functions in the copier\'s order: IF EX RE RP FC CX')
    check(p[6:9] == [0x10000000 + stage, 0, n], 'copies n bytes from the staged image (XIP) to offset 0')
    check(p[9] == 0x20012340, 'through the RAM buffer')
    check(p[10:12] == [FS_BASE, FLASH - FS_BASE], 'then erases the whole filesystem region')
    check(p[12:] == [0x40058000, 0x80000000], 'then triggers the watchdog')
    pb = list(f.g['_params'](FS_BASE + 4096 * 3, 0))   # bigger than the old program area
    check(pb[10] == (FS_BASE + 4096 * 3 + 0xFFFF) & ~0xFFFF and pb[10] + pb[11] == FLASH,
          'an image past the old filesystem start: erase starts after it')
    check(f.g['_rom_fn']('RP') == 0x2031 and f.g['_rom_fn']('CX') == 0x2051, 'ROM table lookup')
    try:
        f.g['_rom_fn']('ZZ'); check(False, 'unknown ROM function refused')
    except OSError:
        check(True, 'unknown ROM function refused')

    big = load(b'')
    try:
        big.g['si_recv'](1024 * 1024 + 65536); check(False, 'image over 1 MB refused')
    except ValueError:
        check(True, 'image over 1 MB refused')
    try:
        load(b'', 'TS-Pico v3 with RP2350').g['si_recv'](4096); check(False, 'RP2350 refused')
    except ValueError:
        check(True, 'RP2350 refused')
    try:
        big.g['si_recv'](100); check(False, 'size not a whole sector refused')
    except ValueError:
        check(True, 'size not a whole sector refused')

    # tools/serial-install.py's UF2 flattener
    spec = importlib.util.spec_from_file_location('serial_install', TOOL)
    sys.modules.setdefault('serial', types.SimpleNamespace(Serial=None, SerialException=OSError))
    sys.modules.setdefault('serial.tools', types.SimpleNamespace(list_ports=None))
    sys.modules.setdefault('serial.tools.list_ports', types.SimpleNamespace())
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    def block(addr, data, fam=0xE48BFF56):
        h = struct.pack('<8I', 0x0A324655, 0x9E5D5157, 0x2000, addr, len(data), 0, 2, fam)
        return h + data + b'\0' * (476 - len(data)) + struct.pack('<I', 0x0AB16F30)

    u = block(0x10000000, b'\x11' * 256) + block(0x10000200, b'\x22' * 256)
    flat = tool.uf2_flat(u)
    check(len(flat) == 4096 and flat[:256] == b'\x11' * 256 and flat[256:512] == b'\xff' * 256
          and flat[512:768] == b'\x22' * 256 and flat[768:] == b'\xff' * (4096 - 768),
          'UF2 flattened: gaps 0xFF, padded to a sector')
    try:
        tool.uf2_flat(block(0x10000000, b'\0' * 256, 0xE48BFF59)); check(False, 'RP2350 UF2 refused')
    except ValueError:
        check(True, 'RP2350 UF2 refused')

    real = pathlib.Path(os.environ.get('FIRMWARE_UF2', ''))
    if real.is_file():
        flat = tool.uf2_flat(real.read_bytes())
        check(len(flat) <= (FLASH - len(flat)) & ~0xFFFF, 'the real firmware.uf2 (%d bytes) can be staged' % len(flat))

    print('%d failed' % fails)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
