"""Reads what census.py saved.

    census_report.py RUN.json              every use of the changed ROM bytes
    census_report.py STOCK.json FAST.json  tapes that ended differently

A difference is only a suspect. A faster ROM gets further in the same time,
and answers random keys at other moments. Run those tapes with more seeds, and
the stock ROM for longer."""
import collections, json, re, sys
from census import WORK
CHANGED = [(0x18, 0x1A, 'chars'), (0x20, 0x22, 'chars'), (0x962, 0x965, 'scroll'), (0x16D6, 0x16D8, 'search'),
           (0x285D, 0x285E, 'tables'), (0x2AE8, 0x2AE9, 'tables'), (0x2CE8, 0x2CEA, 'search'), (0x3468, 0x346A, 'imul'),
           (0x34C6, 0x34EC, 'fmul'), (0x36A2, 0x36A3, 'power'), (0x3768, 0x376A, 'room'), (0x377F, 0x3781, 'room'),
           (0x3C65, 0x3C67, 'sqr')]
name = {e['sha1'][:12]: e['folder'] + '/' + e['name'] for e in json.load(open(WORK + '/plan.json'))}
runs = [json.load(open(p)) for p in sys.argv[1:]]


def ending(o):
    m = re.search(r'resets=(\d+).*reports=(.*)', o)
    return (m[1] != '0', set(m[2].strip(',').split(','))) if m else None


if len(runs) == 2:
    for t in runs[0]:
        a, b = ending(runs[0][t]), ending(runs[1][t])
        if a != b:
            print(name[t], t, a, b)
else:
    into, read = collections.defaultdict(list), collections.defaultdict(list)
    for t, o in runs[0].items():
        for w in map(str.split, o.split('\n')):
            if not w or w[0] not in 'HD':
                continue
            a = int(w[1], 16)
            for lo, hi, g in CHANGED:
                # R: an interrupt routine going back. 658C: the system's own bank switch.
                if w[0] == 'H' and lo <= a <= hi and w[2] != 'R' and w[3] != '658C':
                    into[g, w[1], 'entry' if a == lo else 'INSIDE'].append(name[t] + ' from ' + w[3])
                if w[0] == 'D' and a <= hi and int(w[2], 16) >= lo:
                    read[g].append('%s %s-%s by %s' % (name[t], *w[1:]))
    for k, v in sorted(into.items()):
        print('goes to', *k, len(v), v[:6])
    for k, v in sorted(read.items()):
        print('reads', k, len(v), *v, sep='\n   ')
