/*
 * rammirror: core 1's side of the mirror of the 2068's RAM. See rammirror.h.
 */
#if U8251_ON_PICO
#include "pico.h"           // __not_in_flash_func: core 1 runs this from RAM
#endif
#include "rammirror.h"

void RM_FN(rm_init)(rm_t *r, volatile uint32_t *mem, volatile uint32_t *io, volatile uint32_t *stamp) {
    r->mem = mem;
    r->io = io;
    r->stamp = stamp;
    for (uint32_t i = 0; i < RM_MEM_N; i++) {
        mem[i] = RM_EMPTY;
    }
    for (uint32_t i = 0; i < RM_IO_N; i++) {
        io[i] = 0;
        stamp[i] = 0;
    }
    r->mem_tail = r->io_tail = 0;
}

// Whether the OUT at the io ring's head is next: it has its stamp, and every
// write before it has been taken. always_inline: gcc left it out of line, in
// flash (check-core1-ram.py).
static inline __attribute__((always_inline)) int out_due(const rm_t *r) {
    uint32_t at = r->stamp[r->io_tail & (RM_IO_N - 1)];
    return at && !(((at - (uint32_t)(uintptr_t)r->mem) / 4 - r->mem_tail) & (RM_MEM_N - 1));
}

int RM_FN(rm_next_mem)(rm_t *r, uint32_t *word) {
    volatile uint32_t *m = &r->mem[r->mem_tail & (RM_MEM_N - 1)];
    // The write first, then the OUTs: if a write is here, every OUT before it
    // already has its stamp. The other way round an OUT and the write after it
    // could both arrive between the two looks, and the write go first.
    uint32_t w = *m;
    if (w == RM_EMPTY || out_due(r)) {
        return 0;
    }
    *m = RM_EMPTY;
    r->mem_tail++;
    *word = w;
    return 1;
}

int RM_FN(rm_next)(rm_t *r, uint32_t *word) {
    if (rm_next_mem(r, word)) {
        return RM_MEM;
    }
    if (!out_due(r)) {
        return RM_NONE;     // nothing, or an OUT whose earlier writes haven't landed
    }
    uint32_t i = r->io_tail++ & (RM_IO_N - 1);
    *word = r->io[i];
    r->stamp[i] = 0;
    return RM_IO;
}
