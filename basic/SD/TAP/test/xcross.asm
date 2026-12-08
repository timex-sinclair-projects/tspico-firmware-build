; The direct crossing on hardware: the machine code of xcross.bas, which holds
; it as DATA and POKEs it in at 60000 (tools/xcross-hw.py data writes the DATA
; lines from this file; src/test/xcross_hw_hosttest.py checks they agree).
;
;   USR 60000  LAT   how late the card follows an F4h write: 256 trials, each
;                    one switching chunks 0-1 to the EXROM and back, twice
;                    (once watching each probe byte of xcross.asm's WAITROM).
;                    One byte a switch at RAW: which read first gave the new
;                    ROM.
;                      0..4   the 1st..5th LD r,(HL) after the OUT, 7 T apart
;                             (the first is sampled about 7 T after the OUT)
;                      5..254 the (n-5)th turn of a 37 T loop after those,
;                             whose first read is about 170 T after the OUT
;                      255    never, in about 9,400 T
;                    Interrupts are off for a trial and on between trials.
;   USR 60003  SNAP  FRAMES (3 bytes) to (PTR), PTR += 3
;   USR 60006  CHK   BC = the sum of the display file's 6144 bytes

        DEVICE  NOSLOT64K

HSR             EQU $F4
DEC             EQU $FF
FRAMES          EQU $5C78
XP0             EQU $128E
XP0_HOME        EQU $FC
XP0_EXROM       EQU $04
XP1             EQU $2C8C
XP1_HOME        EQU $E9
XP1_EXROM       EQU $C3

RAW             EQU 61200       ; 4 x 256: E0 H0 E1 H1 a trial
SNAPS           EQU 62300

        MACRO   WAITROM v0, v1
1:      ld      a,(XP0)
        cp      v0
        jr      nz,1B
2:      ld      a,(XP1)
        cp      v1
        jr      nz,2B
        ENDM

; Switch (toex: 1 to the EXROM, 0 to HOME), watch `probe` for `want`.
        MACRO   MEASURE probe, want, toex
        ld      hl,probe
        in      a,(HSR)
        IF toex
        or      $03
        ELSE
        and     $FC
        ENDIF
        out     (HSR),a
        ld      a,(hl)
        ld      b,(hl)
        ld      c,(hl)
        ld      d,(hl)
        ld      e,(hl)
        cp      want
        ld      a,0
        jr      z,.done
        ld      a,b
        cp      want
        ld      a,1
        jr      z,.done
        ld      a,c
        cp      want
        ld      a,2
        jr      z,.done
        ld      a,d
        cp      want
        ld      a,3
        jr      z,.done
        ld      a,e
        cp      want
        ld      a,4
        jr      z,.done
        ld      b,5
.loop:  ld      a,(hl)
        cp      want
        jr      z,.got
        inc     b
        jr      nz,.loop
        dec     b
.got:   ld      a,b
.done:  ld      (ix+0),a
        inc     ix
        ENDM

        ORG     60000

        jp      LAT
        jp      SNAP
        jp      CHK

PTR:    dw      SNAPS
TRIAL:  db      0
SAVEFF: db      0

LAT:    ld      ix,RAW
        xor     a
        ld      (TRIAL),a
LTRIAL: ld      a,(TRIAL)       ; a different wait each trial, so the trials
        ld      b,a             ; don't keep step with anything on the card
        inc     b
LDLY:   djnz    LDLY
        di
        in      a,(DEC)
        ld      (SAVEFF),a
        or      $80
        out     (DEC),a
E0:     MEASURE XP0, XP0_EXROM, 1
        WAITROM XP0_EXROM, XP1_EXROM
H0:     MEASURE XP0, XP0_HOME, 0
        WAITROM XP0_HOME, XP1_HOME
E1:     MEASURE XP1, XP1_EXROM, 1
        WAITROM XP0_EXROM, XP1_EXROM
H1:     MEASURE XP1, XP1_HOME, 0
        WAITROM XP0_HOME, XP1_HOME
        ld      a,(SAVEFF)
        out     (DEC),a
        ei
        ld      hl,TRIAL
        inc     (hl)
        jp      nz,LTRIAL
        ld      bc,0
        ret

SNAP:   di
        ld      de,(PTR)
        ld      hl,FRAMES
        ld      bc,3
        ldir
        ld      (PTR),de
        ei
        ret                     ; BC = 0

CHK:    ld      hl,$4000
        ld      bc,$1800
        ld      de,0
.sum:   ld      a,(hl)
        add     a,e
        ld      e,a
        jr      nc,.nc
        inc     d
.nc:    inc     hl
        dec     bc
        ld      a,b
        or      c
        jr      nz,.sum
        ld      b,d
        ld      c,e
        ret
END_:
        SAVEBIN "xcross.bin", 60000, END_-60000
