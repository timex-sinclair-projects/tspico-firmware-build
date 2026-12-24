/*
 * rammirror: core 1's side of the mirror of the 2068's RAM (issue #528,
 * docs/basic-acceleration-proposal.md).
 *
 * mem_write (PIO1) reports every Z80 memory write and io_snoop every OUT.
 * Core 1 used to take both straight from the state machines' FIFOs, OUTs
 * first: good enough for the dock, but a mirror must lose nothing, and must
 * know which writes came before a bank switch and which after it. So with the
 * mirror on, DMA empties both FIFOs into rings:
 *
 *   mem    address << 8 | data for each memory write, in order; at most FFFFFFh,
 *          so RM_EMPTY marks a slot nothing has arrived in
 *   io     port << 8 | data for each OUT
 *   stamp  for each OUT, where the mem DMA had got to when it arrived. The Z80
 *          can't write memory within a microsecond of an OUT on either side,
 *          so the stamp is the OUT's exact place among the writes. 0: not
 *          arrived yet (it is written after its io word)
 *
 * rm_next merges the two back into the order the Z80 made them.
 *
 * Plain C, so the same file runs on core 1 and in a host test
 * (src/test/rammirror_hosttest.py, through ctypes).
 */
#ifndef RAMMIRROR_H
#define RAMMIRROR_H

#include <stdint.h>

#ifndef RM_FN
#ifdef __not_in_flash_func
#define RM_FN(f) __not_in_flash_func(f)   // core 1 never runs from flash
#else
#define RM_FN(f) f
#endif
#endif

#define RM_MEM_BITS 10                    // 1024 writes: 1.6 ms of nothing but PUSHes
#define RM_MEM_N (1u << RM_MEM_BITS)
#define RM_IO_BITS 6                      // 64 OUTs
#define RM_IO_N (1u << RM_IO_BITS)
#define RM_EMPTY 0xffffffffu

enum { RM_NONE, RM_MEM, RM_IO };          // what rm_next found

typedef struct {
    volatile uint32_t *mem, *io, *stamp;  // the rings, written by DMA
    uint32_t mem_tail, io_tail;           // next slot to read, free-running
} rm_t;

// Both rings empty, both readers at the start (the DMA must start there too).
void rm_init(rm_t *r, volatile uint32_t *mem, volatile uint32_t *io, volatile uint32_t *stamp);

// The next thing the Z80 did: RM_MEM with a memory write's word, RM_IO with an
// OUT's, or RM_NONE.
int rm_next(rm_t *r, uint32_t *word);

// The same, but only a memory write: 1 and its word, or 0 if an OUT is next or
// nothing is there.
int rm_next_mem(rm_t *r, uint32_t *word);

// Whether a write to addr lands in the 2068's own RAM: 4000h up, in a chunk
// that neither the bank registers (hsr) nor a Megabank bank (owned) has taken
// over. A chunk set in HSR belongs to the EXROM or the dock, whichever port
// FFh says.
static inline __attribute__((always_inline)) int rm_is_ram(uint32_t addr, uint32_t hsr, uint32_t owned) {
    return addr >= 0x4000 && !(((hsr | owned) >> (addr >> 13)) & 1);
}

#endif
