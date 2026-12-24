; The RAM check shared by the two test ROMs. The Pico's half is mirror.py.
;
; CHECK: interrupts off, no stack and no memory writes, so RAM stands still.
; For each 256-byte page from 4000h up it sends a 16-bit sum, low byte first,
; with OUT (0Eh). The sum turns left one bit and adds each byte: any single
; wrong byte changes it. Then it waits on the status port (each OUT makes it
; 00h; the Pico sets 80h with its answer queued) and reads the answer:
; 00h ends the check, anything else is a page to send whole, 256 OUTs.
; Destroys AF, DE, HL. T-states: 48K x 66, 0.9 s.

PDATA   equ 0Eh
PSTAT   equ 0Fh

        MACRO CHECK
        ld de,4000h
.page:  ld hl,0
.byte:  ld a,(de)
        add hl,hl
        jr nc,.low
        inc l                   ; bit 15 round to bit 0 (clear after the shift)
.low:   add a,l
        ld l,a
        jr nc,.sum
        inc h
.sum:   inc e
        jr nz,.byte
        ld a,l
        out (PDATA),a
        ld a,h
        out (PDATA),a
        inc d
        jr nz,.page
.ask:   in a,(PSTAT)
        cp 80h
        jr nz,.ask
        in a,(PDATA)
        or a
        jr z,.done
        ld h,a
        ld l,0
.send:  ld a,(hl)
        out (PDATA),a
        inc l
        jr nz,.send
        jr .ask
.done:  out (PSTAT),a           ; 00h: the check is over, and the status is 00h again
        ENDM
