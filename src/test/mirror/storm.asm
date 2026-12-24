; storm: a HOME ROM that writes the 2068's RAM as hard as a Z80 can, for the
; test of the v3 card's RAM mirror (issue #528). mirror.py, on the Pico, serves
; it, says when to start, and compares.
;
; It waits for status 01h, reads a count of rounds (0Eh), runs them, sends
; OUT (0Fh),55h and does CHECK. The rounds go through all of RAM:
;
;   fill    every byte from 4000h up by PUSH, 128 in a row: a write every 5 or
;           6 T-states on average, the fastest there is
;   copy    LDIR and LDDR between regions, overlapping ones too
;   modify  INC (HL), SET n,(HL), EX (SP),HL, LD (nn),HL
;   bank    writes to one address on both sides of a bank switch, as close as
;           OUT (C),r allows: only those to HOME may reach the mirror
;
;   sjasmplus storm.asm   ->   storm.bin

        DEVICE NOSLOT64K
        INCLUDE "check.inc"
        org 0

        di
        xor a
        out (0F4h),a
        out (0FFh),a
        ld hl,4000h             ; every byte written once, as a boot does
        ld de,4001h
        ld bc,0BFFFh
        ld (hl),0
        ldir
        ld ix,0A5C3h            ; the pattern, changed as it is used

wait:   in a,(PSTAT)
        cp 1
        jr nz,wait
        in a,(PDATA)
        ld iyl,a                ; rounds
        xor a
        out (PSTAT),a           ; taken

round:  ld a,iyl
        and 7
        out (0FEh),a            ; the border shows it running

; ---- fill: 192 pages, 128 PUSHes each
        ld sp,0                 ; the first PUSH writes FFFFh
        ld a,192
        ex af,af'
fill:   ld bc,2F6Bh             ; the next pattern
        add ix,bc
        ld b,ixh
        ld c,ixl
        ld d,c
        ld e,b
        ld h,b
        ld l,e
        DUP 32
        push bc
        push de
        push hl
        push ix
        EDUP
        ex af,af'
        dec a
        jp z,copy
        ex af,af'
        jp fill

; ---- copy
copy:   ld hl,0C000h
        ld de,4000h
        ld bc,1B00h             ; onto the screen, where the SCLD stops the clock
        ldir
        ld hl,8000h
        ld de,8001h             ; overlapping: a run of one value
        ld bc,0400h
        ldir
        ld hl,9FFFh
        ld de,0FFFFh
        ld bc,2000h
        lddr

; ---- modify: 7000h-77FFh
        ld hl,7000h
modif:   inc (hl)
        set 3,(hl)
        inc hl
        ld (hl),l
        dec (hl)
        ld sp,hl
        inc hl
        ex (sp),hl
        ex (sp),hl
        ld (7800h),hl
        ld (7801h),hl
        ld a,h
        cp 78h
        jp c,modif

; ---- bank: chunk 6 (C000h-DFFFh) mapped to the dock and back, then to the EXROM
        ld bc,00F4h             ; C: the bank register
        ld de,4055h             ; D: chunk 6 to the bank; E: what HOME gets
        ld hl,0C100h
bank:   ld (hl),e               ; HOME
        out (c),d
        ld (hl),0AAh            ; the dock's: not HOME
        out (c),b
        inc l
        ld (hl),e               ; HOME
        out (c),d
        inc (hl)                ; the dock's
        out (c),b
        inc e
        inc l
        jp nz,bank
        ld a,80h
        out (0FFh),a            ; the bank is the EXROM now
        inc h
bank2:  ld (hl),e
        out (c),d
        ld (hl),0AAh            ; to the EXROM: nowhere
        out (c),b
        inc e
        inc l
        jp nz,bank2
        xor a
        out (0FFh),a

        dec iyl
        jp nz,round
        ld a,55h
        out (PSTAT),a           ; the storm is over
        CHECK
        jp wait

        ASSERT $ < 4000h
        SAVEBIN "storm.bin", 0, $
