"""Times the tighter Z80 routines of fastrom.asm, each group alone and all
together, against ROM 2.5, and prints any program whose variables end up
different. Run build.sh first. Needs sjasmplus. About a minute."""
import os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
ROM = HERE + '/../../src/rom/TSPICO-25.ROM'
STOCK = os.environ.get('TS2068_ROMS', os.path.expanduser('~/Documents/github/tspico-firmware-build/ROMs')) + '/GENUINE-2068-home.bin'
os.chdir(HERE + '/build')
open('none', 'w').close()
rom = open(ROM, 'rb').read()
open('h25.bin', 'wb').write(rom[:0x4000])
# 'python3 fast.py bm1 sieve' runs only those programs.
B = sys.argv[1:] or 'check bm1 bm2 bm3 bm4 bm5 bm7 bm8 big7 sieve plotsin gfx text string ball mandel sqr rnd'.split()
SETS = {'chars': 1, 'tables': 2, 'room': 4, 'fmul': 8, 'imul': 16, 'search': 32,
        'scroll': 64, 'power': 128, 'sqr': 256, 'ALL': 511, 'all-pwr,sqr': 127, 'safe': 126}


def build(item):
    name, bits = item
    r = subprocess.run(['sjasmplus', '--nologo', '--msg=war', '-Wno-fileorg', '-DSET=%d' % bits,
                        '--raw=/dev/null', '../fastrom.asm'], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr + r.stdout)
    size = re.search(r'new code: (\d+)', r.stderr + r.stdout)
    os.replace('fast.bin', 'fast-%d.bin' % bits)
    open('fast-%d.rom' % bits, 'wb').write(open('fast-%d.bin' % bits, 'rb').read() + rom[0x4000:])
    if os.path.exists(STOCK):                              # the same changes to the stock ROM, for census.py
        old, new, o = rom, open('fast-%d.bin' % bits, 'rb').read(), bytearray(open(STOCK, 'rb').read()[:0x4000])
        for i in range(0x4000):
            if old[i] != new[i]:
                assert o[i] == old[i]
                o[i] = new[i]
        open('stockfast-%d.bin' % bits, 'wb').write(o)
    return int(size[1]) if size else 0


def run(job, frames=90000):
    b, path = job
    o = subprocess.run(['./prof', path, 'b/%s.bin' % b, '../traps.txt', 'none', str(frames)],
                       env=dict(os.environ, DUMP='1'), capture_output=True, text=True).stdout
    t = re.search(r'TOTAL (\d+)', o)
    v = re.search(r'VARS.*', o)
    return job, (0 if 'TIMEOUT' in o or not t else int(t[1]), v[0] if v else '')


sizes = {n: build((n, b)) for n, b in SETS.items()}      # one at a time: they share fast.bin
paths = {'stock': ROM, **{n: 'fast-%d.rom' % b for n, b in SETS.items()}}
with ThreadPoolExecutor(8) as ex:
    r = dict(ex.map(run, [(b, ROM) for b in B]))
    # The rest get a little longer than the stock ROM took, so a hang ends soon.
    todo = [(b, p) for b in B for p in list(paths.values())[1:]]
    r.update(ex.map(run, todo, [int(r[b, ROM][0] / 58688 * 1.1) + 60 for b, _ in todo]))
print('%-8s %8s ' % ('', 'stock s') + ' '.join('%11s' % n for n in SETS))
print('%-8s %8s ' % ('bytes', '') + ' '.join('%11d' % sizes[n] for n in SETS))
for b in B:
    t = r[b, ROM][0]
    print('%-8s %8.2f ' % (b, t / 3528000) + ' '.join(
        '%10.2fx' % (t / r[b, paths[n]][0]) if r[b, paths[n]][0] else '       FAIL' for n in SETS))
for b in B:
    for n in SETS:
        if r[b, paths[n]][1] != r[b, ROM][1]:
            print('VARS', b, n, '\n   stock', r[b, ROM][1], '\n   here ', r[b, paths[n]][1])
