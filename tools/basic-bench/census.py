"""Runs every archive tape in census and keeps what each one printed.

    python3 tools/basic-bench/census.py OUT.json [SEED [FRAMES [FAST.rom]]]

Needs build.sh, and the tapes and plan.json tools/sd-archive makes
($TSPICO_ARCHIVE_WORK). The ROMs are the stock 2068's ($TS2068_ROMS): the
faster routines change only bytes that ROM 2.5 has from it."""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.environ.get('TSPICO_ARCHIVE_WORK', os.path.expanduser('~/tspico-archive-work'))
ROMS = os.environ.get('TS2068_ROMS', os.path.expanduser('~/Documents/github/tspico-firmware-build/ROMs'))
ENV = dict(os.environ, EDITOR_AT='0A82', PEEK_AT='386E')


def run(tape, seed, frames, *fast):
    try:
        return subprocess.run([HERE + '/build/census', ROMS + '/GENUINE-2068-home.bin', ROMS + '/GENUINE-2068-exrom.bin',
                               '%s/taps/%s.tap' % (WORK, tape), str(frames), str(seed), *fast],
                              capture_output=True, text=True, env=ENV, timeout=60).stdout
    except subprocess.TimeoutExpired:
        return 'TIMEOUT\n'


if __name__ == '__main__':
    out, seed, frames, *fast = sys.argv[1:] + ['1', '3600'][len(sys.argv) - 2:]
    tapes = sorted({e['sha1'][:12] for e in json.load(open(WORK + '/plan.json'))})
    with ThreadPoolExecutor(10) as ex:
        r = dict(zip(tapes, ex.map(lambda t: run(t, seed, frames, *fast), tapes)))
    json.dump(r, open(out, 'w'))
    print(len(r), 'tapes', sum(o.startswith('RUN') for o in r.values()), 'ran')
