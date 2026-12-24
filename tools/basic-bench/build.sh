#!/usr/bin/env bash
# Builds build/prof and the benchmark programs. Needs a checkout of esp32-2068
# (its TS2068 machine and Fuse's Z80 core): $ESP32_2068, or beside this repo.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../.." && pwd)
emu=${ESP32_2068:-$HOME/Documents/github/esp32-2068}
rm -rf "$here/build"; mkdir -p "$here/build"; cd "$here/build"
cp -r "$emu/z80" "$emu/machine" "$emu/compat" .
python3 - <<'P'
def sub(p, pairs):
    s = open(p).read()
    for a, b in pairs:
        assert s.count(a) >= 1, (p, a)
        s = s.replace(a, b, 1)
    open(p, 'w').write(s)
# Hooks: every instruction, every OUT, every write to the ROM area
sub('z80/z80_ops.c', [
    ('#include "z80_macros.h"', '#include "z80_macros.h"\nextern void prof_step(unsigned pc,unsigned sp);'),
    ('    contend_read( PC, 4 );\n', '    prof_step( PC, SP );\n    contend_read( PC, 4 );\n')])
sub('machine/ts2068.c', [
    ('writeport( libspectrum_word port, libspectrum_byte b )\n{',
     'writeport( libspectrum_word port, libspectrum_byte b )\n{\n  extern void prof_out(unsigned,unsigned); prof_out(port,b);'),
    ('  libspectrum_byte *chunk = write_map[ address >> 13 ];\n\n  if( ts2068_contended',
     '  libspectrum_byte *chunk = write_map[ address >> 13 ];\n  extern void prof_rom(unsigned,unsigned); if(!chunk&&!(scld_hsr&3))prof_rom(address,b);\n\n  if( ts2068_contended'),
    ('static libspectrum_byte home_rom[ 0x4000 ];',
     'static libspectrum_byte home_rom[ 0x4000 ];\nlibspectrum_byte *prof_home(void){return home_rom;}'),
    ('  return read_map[ address >> 13 ][ address & 0x1fff ];\n}\n\nvoid\nwritebyte',
     '  extern void prof_read(unsigned); prof_read(address);\n  return read_map[ address >> 13 ][ address & 0x1fff ];\n}\n\nvoid\nwritebyte'),
    ('/* ---- contention', 'int prof_hsr(void){return scld_hsr;}\n/* ---- contention')])
P
for t in prof census; do cc -O2 -w -DHAVE_ENOUGH_MEMORY -Icompat -I. -Iz80 -Imachine -I"$here" -o $t "$here/$t.c" \
   machine/ts2068.c machine/event.c machine/szx.c machine/picovideo.c machine/picovideo_font.c \
   machine/sound/*.c z80/z80.c z80/z80_ops.c z80/z80_core_fuse.c -lm -lz; done
cc -O2 -w -o zmakebas "$repo/tools/zmakebas/zmakebas.c" -lm
mkdir b; cd b; python3 "$here/programs.py"
for f in *.bas; do
    ../zmakebas -o "${f%.bas}.tap" "$f"
    python3 -c "
import sys; b=open(sys.argv[1]+'.tap','rb').read(); n=b[21]|b[22]<<8
open(sys.argv[1]+'.bin','wb').write(b[24:24+n-2])" "${f%.bas}"
done
