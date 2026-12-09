#!/usr/bin/env python3
"""Install a UF2 on a TS-Pico 2.x (RP2040) over its USB serial port, with no
BOOTSEL: the same steps the web updater takes on Windows (and with ?via=serial)
(web-updater/serialinstall.js), runnable from a shell for testing.

    python3 tools/serial-install.py firmware.uf2 [--port /dev/cu.usbmodem1101]

The Pico must be running MicroPython (any TS-Pico firmware, or none: a bare
REPL works too). Everything on its flash filesystem is erased, as the BOOTSEL
path's wipe does; put main.py and the rest back afterwards (the web updater's
files step, or tools/pico-serial.py put). Switch the 2068 off first.

How it works: web-updater/selfinstall.py goes into the raw REPL, takes the
image 4K at a time into the top of flash, reads it back, and the host checks
the SHA-256. Then a RAM-resident copier writes it over flash offset 0, erases
the filesystem and resets. After the reboot the host checks flash 0..n against
the same hash.

Needs pyserial (pip install pyserial).
"""

import argparse, hashlib, pathlib, struct, sys, time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    sys.exit('needs pyserial: pip install pyserial')

ROOT = pathlib.Path(__file__).resolve().parent.parent
SELFINSTALL = ROOT / 'web-updater' / 'selfinstall.py'
FAMILY_RP2040 = 0xE48BFF56
XIP = 0x10000000
SECTOR = 4096
PICO_VID = 0x2E8A


def uf2_flat(data):
    """The UF2's payload as one image from flash offset 0, 0xFF in any gap,
    padded to a whole sector."""
    if len(data) % 512:
        raise ValueError('not a UF2 (size)')
    blocks = []
    for o in range(0, len(data), 512):
        m0, m1, flags, addr, size, _n, _tot, fam = struct.unpack_from('<8I', data, o)
        if m0 != 0x0A324655 or m1 != 0x9E5D5157:
            raise ValueError('not a UF2 (magic at %d)' % o)
        if flags & 1:                       # "not main flash"
            continue
        if flags & 0x2000 and fam != FAMILY_RP2040:
            raise ValueError('not an RP2040 UF2 (family %08x)' % fam)
        blocks.append((addr, data[o + 32:o + 32 + size]))
    lo = min(a for a, _ in blocks)
    if lo != XIP:
        raise ValueError('image does not start at the start of flash (%08x)' % lo)
    hi = max(a + len(b) for a, b in blocks)
    n = (hi - XIP + SECTOR - 1) // SECTOR * SECTOR
    img = bytearray(b'\xff' * n)
    for a, b in blocks:
        img[a - XIP:a - XIP + len(b)] = b
    return bytes(img)


def find_port():
    ports = [p.device for p in list_ports.comports() if p.vid == PICO_VID]
    if len(ports) != 1:
        raise SystemExit('found %d Pico ports %s: pass --port' % (len(ports), ports))
    return ports[0]


class Raw:
    def __init__(self, port):
        self.s = serial.Serial(port, 115200, timeout=0.2)

    def read_until(self, end, seconds=10):
        buf = b''
        t = time.monotonic() + seconds
        while not buf.endswith(end):
            if time.monotonic() > t:
                raise TimeoutError('waiting for %r, got %r' % (end, buf[-200:]))
            buf += self.s.read(1)
        return buf

    def enter(self):
        for _ in range(3):
            self.s.write(b'\x03')
            time.sleep(0.1)
        self.s.reset_input_buffer()
        self.s.write(b'\r\x01')
        self.read_until(b'raw REPL; CTRL-B to exit\r\n>')

    def start(self, code):
        self.s.write(code.encode() if isinstance(code, str) else code)
        self.s.write(b'\x04')
        ok = self.s.read(2)
        while len(ok) < 2:
            ok += self.s.read(2 - len(ok))
        if ok != b'OK':
            raise RuntimeError('raw REPL said %r' % ok)

    def finish(self, seconds=10):
        out = self.read_until(b'\x04', seconds)[:-1]
        err = self.read_until(b'\x04', seconds)[:-1]
        self.read_until(b'>', seconds)
        if err:
            raise RuntimeError(err.decode(errors='replace'))
        return out.decode(errors='replace')

    def exec(self, code, seconds=10):
        self.start(code)
        return self.finish(seconds)

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass


def present(port):
    return any(p.device == port for p in list_ports.comports())


def wait_gone(port, seconds):
    """The copier runs with interrupts off, but the RP2040's USB hardware keeps
    NAKing the host, so the port stays listed (and opens) for the whole copy,
    10-20 s. Only the watchdog reset at its end takes it away."""
    t = time.monotonic() + seconds
    while time.monotonic() < t:
        if not present(port):
            return True
        time.sleep(0.2)
    return False


def wait_port(port, seconds):
    t = time.monotonic() + seconds
    while time.monotonic() < t:
        try:
            return Raw(port)
        except (serial.SerialException, OSError):
            time.sleep(0.5)
    raise SystemExit('the Pico did not come back on %s' % port)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('uf2')
    ap.add_argument('--port')
    ap.add_argument('--yes', action='store_true', help="don't ask before erasing")
    a = ap.parse_args()

    img = uf2_flat(pathlib.Path(a.uf2).read_bytes())
    want = hashlib.sha256(img).hexdigest()
    n = len(img)
    port = a.port or find_port()
    print('image: %d bytes (%d sectors), sha256 %s' % (n, n // SECTOR, want[:16]))
    if not a.yes and input('Erase the Pico on %s and install it? [y/N] ' % port).lower() != 'y':
        return 1

    src = SELFINSTALL.read_text()
    r = Raw(port)
    r.enter()
    r.exec(src)
    print(r.exec('si_info()').strip())

    t0 = time.monotonic()
    r.start('si_recv(%d)' % n)
    r.read_until(b'R', 20)
    for i in range(n // SECTOR):
        r.s.write(img[i * SECTOR:(i + 1) * SECTOR])
        r.read_until(b'K', 20)
        print('\rstaged %3d%%' % ((i + 1) * 100 // (n // SECTOR)), end='', flush=True)
    out = r.finish(20)
    got = out.split('S ')[-1].strip()
    print('\nstaged in %.1f s, read back %s' % (time.monotonic() - t0, got[:16]))
    if got != want:
        raise SystemExit('staged image does not match: not installing (nothing at offset 0 changed)')

    print('copying into place and resetting (the port drops)...')
    t1 = time.monotonic()
    r.start('si_go(%d)' % n)
    r.close()
    if not wait_gone(port, 90):
        raise SystemExit('the Pico never reset (port still there after 90 s): unplug it, '
                         'hold BOOTSEL, plug it in and install the UF2 by hand')
    print('reset after %.1f s' % (time.monotonic() - t1))
    r = wait_port(port, 30)
    print('back after %.1f s' % (time.monotonic() - t1))
    time.sleep(1.5)                       # _boot.py formats the empty filesystem
    r.enter()
    r.exec(src)
    got = r.exec('si_sum(%d)' % n, 30).split('S ')[-1].strip()
    print(r.exec("import os\nprint(os.uname().version)").strip())
    r.close()
    if got != want:
        raise SystemExit('flash 0..%d does not match the image: %s' % (n, got))
    print('installed and verified (sha256 %s)' % want[:16])
    return 0


if __name__ == '__main__':
    sys.exit(main())
