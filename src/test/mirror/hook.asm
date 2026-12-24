; hook: a patch for a copy of HOME ROM 2.5 in the card's memory, for the test
; of the v3 card's RAM mirror (issue #528) under BASIC. mirror.py applies it;
; the ROM file isn't changed. It takes the frame interrupt, and the place of
; CIRCLE, so programs under test must not use that.
;
; 50 or 60 times a second it reads the status port:
;   01h   a key (0Eh) goes into LAST_K, if the last one has been taken
;   02h   CHECK, with the running program's registers on its own stack
; then does the ROM's interrupt.
;
;   sjasmplus hook.asm   ->   hook.bin, for 2679h

        DEVICE NOSLOT64K
        INCLUDE "check.inc"

LAST_K  equ 5C08h
FLAGS   equ 5C3Bh
        org 2679h               ; CIRCLE

hook:   push af                 ; what 0038h does first
        push hl
        in a,(PSTAT)
        cp 1
        jr z,key
        cp 2
        jr z,chk
rom:    ld hl,(5C78h)           ; FRAMES: the instruction the patch at 0038h hides
        jp 003Dh

key:    ld hl,FLAGS
        bit 5,(hl)
        jr nz,rom               ; the last key is still there
        in a,(PDATA)
        ld (LAST_K),a
        set 5,(hl)
        xor a
        out (PSTAT),a           ; taken
        jr rom

chk:    push de
        CHECK
        pop de
        jr rom

        ASSERT $ <= 26DBh       ; DRAW
        SAVEBIN "hook.bin", hook, $ - hook
