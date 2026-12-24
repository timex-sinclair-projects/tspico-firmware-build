"""Calls each entry point the faster routines replace, in the stock ROM and in
the faster one, with random registers and memory, and lists what they leave
different: registers, flags, or memory outside the free part of the stack.

    python3 tools/basic-bench/contract.py STOCK.rom FAST.rom [TRIALS]"""
import collections, os, random, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../src/test'))
from z80core import Z80
MULT = 0
stock, fast = (open(p, 'rb').read()[:0x4000] for p in sys.argv[1:3])
MULT = stock[0x3696 + 8] | stock[0x3697 + 8] << 8
ENTRIES = {'GET_CHAR 0018': 0x18, 'NEXT_CHAR 0020': 0x20, 'LINE_ADDR 16D6': 0x16D6, 'HL=HL*DE 3468': 0x3468,
           'TEST_5 3768': 0x3768, 'MOVE_FP 377F': 0x377F, 'multiply %04X' % MULT: MULT, 'SQR 3C65': 0x3C65,
           'SCROLL 0939': 0x0939}
STOP, SP, STACK = 0xFFF0, 0xF000, 0xEE00


def number(r):
    k = r.randrange(6)
    if k == 0:
        v = r.choice([0, 1, 2, 10, 255, 256, 65535, r.randrange(65536)])
        return bytes([0, 0, v & 255, v >> 8, 0])
    if k == 1 :
        v = r.randrange(1, 65536)                 # negative integer
        return bytes([0, 255, -v & 255, (-v >> 8) & 255, 0])
    return bytes([r.randrange(100, 160), r.randrange(256), r.randrange(256), r.randrange(256), r.choice([0, r.randrange(256)])])


def setup(r, name):
    m = bytearray(65536)
    def w(a, v): m[a] = v & 255; m[a + 1] = v >> 8 & 255
    for a in range(0x4000, 0x5B00): m[a] = r.randrange(256)
    p = 0x6856; w(0x5C53, p); n = 0
    for _ in range(r.randrange(0, 12)):
        n += r.randrange(1, 900); t = bytes(r.randrange(32, 256) for _ in range(r.randrange(1, 30))) + b'\r'
        m[p:p + 4] = bytes([n >> 8, n & 255, len(t) & 255, 0]); m[p + 4:p + 4 + len(t)] = t; p += 4 + len(t)
    w(0x5C4B, p); m[p] = 0x80; w(0x5C5D, 0x6856 + r.randrange(200)); st = 0x9000
    if r.randrange(3) == 0:                                   # every kind of character
        for a in range(0x6856, 0x6A00): m[a] = r.randrange(0, 0x30)
    reg = {k: r.randrange(65536) for k in ('af', 'bc', 'de', 'hl', 'bc_', 'de_', 'hl_')}
    ramtop = r.choice([0xE000, 0xE000, 0x9000 + r.randrange(0, 0x300)])
    if name[:3] in ('SQR', 'mul'):
        ramtop = 0xE000
        m[st:st + 5] = number(r); st += 5
        if name[0] == 'm': m[st:st + 5] = number(r); reg['hl'], reg['de'] = st - 5, st; st += 5
        else: reg['hl'], reg['de'] = st - 5, st
        if name[0] == 'm': st -= 5
    if name[:3] == 'MOV': reg['hl'], reg['de'] = 0x7000 + r.randrange(1000), st
    if name[:4] == 'LINE': reg['hl'] = r.randrange(0, 12000)
    if name[:3] == 'HL=' and r.randrange(2): reg['hl'], reg['de'] = r.randrange(300), r.randrange(300)
    w(0x5C65, st); w(0x5CB2, ramtop); w(0x5C68, 0x5C92); w(0x5C63, 0x9000); w(0x5C3D, SP - 40)
    return m, reg


def call(rom, m, reg, entry):
    m = bytearray(m); m[:0x4000] = rom; low = [SP]
    def wr(a, v):
        if a >= 0x4000: m[a] = v
    c = Z80(lambda a: m[a], wr, lambda p: 0xFF, lambda p, v: None)
    c.pc = entry; c.iy = 0x5C3A; c.sp = SP - 2; m[SP - 2] = STOP & 255; m[SP - 1] = STOP >> 8
    c.a, c.f = reg['af'] >> 8, reg['af'] & 255
    c.set_rp(0, reg['bc']); c.set_rp(1, reg['de']); c.set_rp(2, reg['hl']); c.alt = [0, reg['bc_'], reg['de_'], reg['hl_']]
    end = None
    for _ in range(60000):
        if c.pc == STOP: end = 'returns'; break
        if c.pc == 8: end = 'error %d' % m[m[c.sp] | m[c.sp + 1] << 8]; break
        c.step(); low[0] = min(low[0], c.sp)
    m[STACK:SP] = bytes(SP - STACK)
    return end, dict(A=c.a, F=c.f & 0xD7, carry=c.f & 1, zero=c.f >> 6 & 1, BC=c.get_rp(0), DE=c.get_rp(1), HL=c.get_rp(2),
                     **{"BC'": c.alt[1], "DE'": c.alt[2], "HL'": c.alt[3]}), m, SP - low[0]


def test(job):
    name, trials = job
    r = random.Random(name); d = collections.Counter(); ex = {}; deep = [0, 0]
    for i in range(trials):
        m, reg = setup(r, name); a, b = call(stock, m, reg, ENTRIES[name]), call(fast, m, reg, ENTRIES[name])
        deep = [max(deep[0], a[3]), max(deep[1], b[3])]
        bad = []
        if a[0] != b[0]: bad.append('%s, not %s' % (b[0], a[0]))
        elif a[0] == 'returns':
            bad += [k for k in a[1] if a[1][k] != b[1][k]]
            mem = [x for x in range(0x4000, 65536) if a[2][x] != b[2][x]]
            if mem:
                in_result = [x for x in mem if 0x9000 <= x < 0x9005]
                if in_result: bad.append('result')
                if any(0x5C92 <= x < 0x5CB0 for x in mem): bad.append('calculator memory')
                if any(0x9005 <= x < 0x9200 for x in mem): bad.append('above STKEND')
                if any(not (0x9000 <= x < 0x9200 or 0x5C92 <= x < 0x5CB0) for x in mem): bad.append('memory %04X' % [x for x in mem if not (0x9000 <= x < 0x9200 or 0x5C92 <= x < 0x5CB0)][0])
        for k in bad: d[k] += 1; ex.setdefault(k, (a[1].get(k), b[1].get(k), {x: '%X' % v for x, v in reg.items()}))
    return name, trials, d, ex, deep


if __name__ == '__main__':
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
    jobs = [(k, n // 20 if k[:2] in ('SQ', 'SC') else n // 4 if k[0] == 'm' else n) for k in ENTRIES]
    with ProcessPoolExecutor(5) as ex:
        for name, t, d, e, deep in ex.map(test, jobs):
            print('%-15s %5d calls, stack %d -> %d:' % (name, t, *deep), 'the same' if not d else dict(d))
            for k, v in list(e.items())[:5]: print('      ', k, v)
