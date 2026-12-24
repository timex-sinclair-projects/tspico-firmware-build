/* census: loads a tape in the TS2068 emulator, runs it, presses keys, and
   lists every address of the HOME ROM the program's own code goes to, and the
   ROM bytes it reads. See census.py.
   census home.rom exrom.rom tape.tap frames seed [fast.rom] */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "machine.h"
#include "z80.h"
#include "z80_glue.h"
extern uint8_t *prof_home(void);
extern int prof_hsr(void);
static uint8_t home[65536], ex[65536], fast[65536], tape[1 << 20], chars[1024];
static long tlen, tpos; static int wraps, loads, files, nofile;
static struct { unsigned n, from, pre; char kind; uint8_t op; } hit[0x4000];
static uint8_t rd[0x4000]; static unsigned rdpc[0x4000];
static unsigned pc0 = 0, op0; static int inwin, isfast, live, cmd, resets, editor, peekpc;
static unsigned reports[64]; static int nrep; static unsigned edsp;
static unsigned codestart, progs; static int forced;
#define W0 0x3E00
#define W1 0x4000
void prof_out(unsigned p, unsigned b) {}
void prof_rom(unsigned a, unsigned b) {}
static unsigned pw(unsigned a) { return ts2068_peek(a) | ts2068_peek(a + 1) << 8; }
static unsigned w16(uint8_t *p) { return p[0] | p[1] << 8; }

/* The tape routine, here for the EXROM's and for copies of it in RAM */
static void load(unsigned pc) {
  unsigned want = z80.af.b.h, len = z80.de.w, ix = z80.ix.w; int ok = 0, verify = !(z80.af.b.l & 1);
  loads++;
  if (tpos + 2 >= tlen) { tpos = 0; wraps++; }
  if (tlen > 2) {
    unsigned n = w16(tape + tpos); uint8_t *b = tape + tpos + 2; tpos += 2 + n;
    if (n >= 2 && b[0] == want) {
      unsigned m = n - 2 < len ? n - 2 : len;
      if (!verify) for (unsigned i = 0; i < m; i++) ts2068_poke(ix + i, b[1 + i]);
      ok = n - 2 == len; z80.ix.w = ix + m; z80.de.w = len - m;
      if (want == 0 && n == 19) { files++; if (b[1] == 3) codestart = w16(b + 14); if (b[1] == 0) progs++; }
    }
  }
  z80.af.b.h = 0; z80.af.b.l = ok ? 0x41 : 0;
  if (ts2068_peek(pc + 6) == 0xFE || ts2068_peek(pc + 6) == 0xD3) pc++;
  if (ts2068_peek(pc + 7) == 0x21 && ts2068_peek(pc + 10) == 0xE5) z80.pc.w = pw(pc + 8);
  else { z80.pc.w = pw(z80.sp.w); z80.sp.w += 2; }
}

void prof_step(unsigned pc, unsigned sp) {
  int hsr = prof_hsr(), homerom = pc < 0x4000 && !(hsr >> (pc >> 13) & 1);
  if (isfast) {
    /* The new code sits over the character set: show it only to itself and to
       the calculator (3300h up), which reads the literals after an RST 28h. */
    int in = homerom && pc >= 0x3300;
    if (in != inwin) { inwin = in; memcpy(prof_home() + W0, in ? fast + W0 : home + W0, W1 - W0); }
  }
  uint8_t op = ts2068_peek(pc);
  if (live) {
    if (homerom && pc0 >= 0x4000) {
      int ret = op0 == 0xC9 || (op0 & 0xC7) == 0xC0 || op0 == 0xED, rst = (op0 & 0xC7) == 0xC7;
      if (!(pc == 0x38 && op0 != 0xFF)) {
        char k = ret ? 'R' : rst ? 'T' : (op0 == 0xCD || (op0 & 0xC7) == 0xC4) ? 'C' : 'J';
        if (!hit[pc].n || (hit[pc].kind == 'R' && k != 'R')) { hit[pc].from = pc0; hit[pc].kind = k; hit[pc].op = op0; }
        hit[pc].n++;
      }
    }
    if (homerom && pc == 0) resets++;
    if (cmd && sp > edsp) cmd = 0;
    if (homerom && pc == editor && !(ts2068_peek(0x5C71) & 0x20)) {
      cmd = 1; edsp = sp;
      if (nrep < 64) reports[nrep++] = ts2068_peek(0x5C3A) << 16 | pw(0x5C45);
    }
    if (op == 0x14 && ts2068_peek(pc + 1) == 0x08 && ts2068_peek(pc + 2) == 0x15 && ts2068_peek(pc + 3) == 0xF3) {
      load(pc); op0 = 0; pc0 = 0; return;
    }
  }
  pc0 = pc; op0 = op;
}
/* Every data read (not an opcode) comes here with its address */
void prof_read(unsigned a) {
  if (!live || a >= 0x4000 || (prof_hsr() >> (a >> 13) & 1)) return;
  if (pc0 >= 0x4000 || pc0 == peekpc) { if (!rd[a]) rdpc[a] = pc0; rd[a] = 1; }
}

static uint32_t rs; static unsigned rnd(unsigned n) { rs ^= rs << 13; rs ^= rs >> 17; rs ^= rs << 5; return rs % n; }
static void frames(int n) { while (n--) ts2068_run_frame(); }
static void key(int r1, int b1, int r2, int b2, int down, int up) {
  uint8_t k[8]; memset(k, 255, 8); if (r1 >= 0) k[r1] &= ~(1 << b1); if (r2 >= 0) k[r2] &= ~(1 << b2);
  ts2068_set_keyboard(k); frames(down); memset(k, 255, 8); ts2068_set_keyboard(k); frames(up);
}
int main(int c, char **v) {
  FILE *f = fopen(v[1], "rb"); fread(home, 1, 0x4000, f); fclose(f);
  f = fopen(v[2], "rb"); size_t en = fread(ex, 1, 0x4000, f); fclose(f);
  f = fopen(v[3], "rb"); tlen = fread(tape, 1, sizeof tape, f); fclose(f);
  int max = atoi(v[4]); rs = atoi(v[5]) * 2654435761u + 1;
  editor = strtol(getenv("EDITOR_AT"), 0, 16); peekpc = strtol(getenv("PEEK_AT"), 0, 16);
  uint8_t rom[0x4000]; memcpy(rom, home, 0x4000);
  if (c > 6) { f = fopen(v[6], "rb"); fread(fast, 1, 0x4000, f); fclose(f); isfast = 1; memcpy(rom, fast, W0); }
  ts2068_config_t cfg = { rom, ex, en, 0, 0, 0 }; if (ts2068_init(&cfg)) return 1;
  frames(300);
  live = 1;
  int hasprog = 0;
  for (long p = 0; p + 2 < tlen; p += 2 + w16(tape + p)) if (w16(tape + p) == 19 && !tape[p + 2] && !tape[p + 3]) hasprog = 1;
  key(6, 3, -1, -1, 4, 8);                               /* LOAD */
  key(7, 1, 5, 0, 4, 8); key(7, 1, 5, 0, 4, 8);          /* "" */
  if (!hasprog) { key(0, 0, 7, 1, 4, 8); key(5, 2, -1, -1, 4, 8); } /* CODE */
  key(6, 0, -1, -1, 4, 8);
  int runs = 0; uint32_t end = ts2068_frame_count() + max;
  while (ts2068_frame_count() < end && wraps < 3) {
    if (cmd) {
      frames(10); if (runs++ > 8) break;
      if (!hasprog && codestart >= 0x4000 && !forced) { /* only machine code: call it */
        ts2068_state_t s; ts2068_get_state(&s); forced = 1; cmd = 0;
        if (codestart >= 0x5B00) { z80.sp.w -= 2; ts2068_poke(z80.sp.w, 0x14); ts2068_poke(z80.sp.w + 1, 0); z80.bc.w = codestart; z80.pc.w = codestart; pc0 = 0; }
        continue;
      }
      for (int i = 0; i < 6; i++) key(0, 0, 4, 0, 4, 6);     /* DELETE */
      key(2, 3, -1, -1, 4, 8); key(6, 0, -1, -1, 4, 8); continue; /* RUN */
    }
    int q = rnd(10), r, b;
    if (ts2068_peek(0x5C71) & 0x20) {                      /* INPUT: a short number, or letters */
      for (int i = rnd(3); i >= 0; i--) { if (q < 7) r = 3 + rnd(2), b = rnd(5); else r = 1 + rnd(2), b = rnd(5); key(r, b, -1, -1, 4, 8); }
      key(6, 0, -1, -1, 4, 20); continue;
    }
    if (q < 2) r = 6, b = 0; else if (q < 5) r = 3 + rnd(2), b = rnd(5); else if (q == 5) r = 5, b = 4; else r = rnd(8), b = rnd(5);
    if ((r == 0 && b == 0) || (r == 7 && b < 2)) continue; /* no shifts, no BREAK */
    key(r, b, -1, -1, 5, 12 + rnd(20));
    if (q == 9) { ts2068_set_joystick(0, 1 << rnd(4) | (rnd(2) << 7)); frames(10); ts2068_set_joystick(0, 0); }
  }
  if (getenv("SHOT")) { /* the screen, for looking at */
    static uint8_t px[640 * 240], rgb[240]; ts2068_render(px, rgb); f = fopen(getenv("SHOT"), "wb"); fprintf(f, "P6 640 240 255\n");
    for (int i = 0; i < 640 * 240; i++) { int k = px[i], w = k & 8 ? 255 : 205; fputc(k & 2 ? w : 0, f); fputc(k & 4 ? w : 0, f); fputc(k & 1 ? w : 0, f); } fclose(f); }
  printf("RUN prog=%d files=%d loads=%d wraps=%d resets=%d forced=%d frames=%u reports=", hasprog, files, loads, wraps, resets, forced, ts2068_frame_count());
  for (int i = 0; i < nrep; i++) printf("%d:%d,", (reports[i] >> 16) + 1 & 255, reports[i] & 0xffff); printf("\n");
  for (int i = 0; i < 0x4000; i++) if (hit[i].n) printf("H %04X %c %04X %02X %u\n", i, hit[i].kind, hit[i].from, hit[i].op, hit[i].n);
  for (int i = 0; i < 0x3D00; i++) if (rd[i]) { int j = i; while (j < 0x3CFF && rd[j + 1]) j++; printf("D %04X %04X %04X\n", i, j, rdpc[i]); i = j; }
}
