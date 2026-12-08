; The 64-column output routine, second sketch: reached from HOME's character
; router (0A09h) through a print vector, so it sees every printed character
; with HOME paged and IY = 5C3Ah. Run in ZEsarUX (exp5.py); not on a 2068.
        DEVICE  NOSLOT64K
CHARS           EQU $5C36
UDG             EQU $5C7B
S_POSN          EQU $5C88       ; +0 the ROM's column (the driver keeps 0 here), +1 its line (24 - row)
DF_SZ           EQU $5C6B
LIST_SP         EQU $5C3F
TPMODE          EQU $5DDB
ROMOUT          EQU $061A       ; HOME: the stock PRINT-OUT, after the router
PICOPR          EQU $0A12       ; HOME: the router's printer-to-the-Pico half
PO_TOKENS       EQU $0745       ; HOME: print token A (code less A5h) through the current channel
CHAN_OPEN       EQU $1230

        ORG     $F500
        jp      OUT64
        jp      CLS64
OUT64:  bit     1,(iy+1)        ; for the printer?
        jr      nz,TOROM
        bit     0,(iy+2)        ; for the lower screen?
        jr      z,UPPER
TOROM:  ld      c,a             ; what the router did before the vector
        ld      a,(TPMODE)
        rrca
        ld      a,c
        jp      nc,ROMOUT
        jp      PICOPR
UPPER:  pop     hl              ; not back into PRINT-OUT (0503h): to its caller
        ld      b,a
        ld      a,(S_POSN)
        or      a
        call    nz,RESYNC       ; the ROM set the position (CLS): clear the second file too
        ld      hl,PEND
        ld      a,(hl)
        or      a
        jr      z,NORMAL
        dec     (hl)            ; a control code's parameter
        jr      z,LASTP
        ld      a,b
        ld      (P1),a          ; the first of two
        ret
LASTP:  ld      a,(CTL)
        cp      22
        jr      z,DO_AT
        cp      23
        ret     nz              ; INK .. OVER: no colours in this mode
        ld      a,(P1)          ; TAB n
DO_TAB: and     63
        ld      c,a
        ld      hl,COL
        cp      (hl)            ; already past it: the next line
        jr      nc,1F
        push    bc
        call    NEWLINE
        pop     bc
1:      ld      a,c
        ld      (COL),a
        ret
DO_AT:  ld      a,(P1)
        cp      22
        ret     nc
        ld      c,a
        ld      a,24
        sub     c
        ld      (S_POSN+1),a
        ld      a,b
        and     63
        ld      (COL),a
        ret
NORMAL: ld      a,b
        cp      13
        jp      z,NEWLINE
        cp      6
        jp      z,COMMA
        cp      16
        ret     c
        cp      24
        jp      c,CONTROL
        cp      32
        ret     c
        cp      $A5
        jp      nc,TOKEN
        cp      $90
        jr      nc,UDGCH
        cp      $80
        jr      c,ASCII
        ld      a,'?'           ; block graphics: not in the sketch
ASCII:  ld      hl,(CHARS)      ; the font less 256
        jr      GLYPH
UDGCH:  sub     $90
        ld      hl,(UDG)
GLYPH:  push    af
        push    hl
        ld      a,(COL)
        cp      64
        call    nc,NEWLINE      ; the line was full: wrap now
        call    CHKFULL         ; and scroll if that left the foot of the screen
        pop     hl
        pop     af
        ex      de,hl           ; DE = the base
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,de
        ex      de,hl           ; DE = the glyph
        ld      a,(S_POSN+1)
        ld      c,a
        ld      a,24
        sub     c
        ld      c,a             ; C = the row
        ld      a,(COL)
        rra                     ; the byte column; carry: the second file
        ld      b,$40
        jr      nc,2F
        ld      b,$60
2:      and     31
        call    CELL            ; HL = the cell's top byte
        ld      b,8
3:      ld      a,(de)
        ld      (hl),a
        inc     de
        inc     h
        djnz    3B
        ld      hl,COL
        inc     (hl)
        ret
NEWLINE:
        call    CHKFULL         ; a newline at the foot: scroll first
        xor     a
        ld      (COL),a
        ld      hl,S_POSN+1
        dec     (hl)
        ret
CHKFULL:ld      a,(S_POSN+1)
        ld      c,a
        ld      a,(DF_SZ)
        cp      c
        ret     c               ; still above the lower screen
        bit     4,(iy+2)        ; an automatic listing stops here, as HOME 07A7h does
        jr      z,SCROLL
        ld      e,(iy+$2D)      ; unless the current line is still to come
        dec     e
        jr      z,SCROLL
        xor     a
        call    CHAN_OPEN
        ld      sp,(LIST_SP)
        res     4,(iy+2)
        ret
SCROLL: ld      a,(DF_SZ)
        ld      c,a
        inc     a
        ld      (S_POSN+1),a    ; the position: the last row of the upper screen
        ld      a,24
        sub     c
        ld      (NROWS),a
        ld      b,$40
        call    SCR1
        ld      b,$60
SCR1:   ld      c,1             ; row 1 to row 0, and so on
4:      push    bc
        xor     a
        call    CELL            ; HL = this row
        push    hl
        dec     c
        xor     a
        call    CELL
        ex      de,hl           ; DE = the row above
        pop     hl
        ld      a,8
5:      push    hl
        push    de
        ld      bc,32
        ldir
        pop     de
        pop     hl
        inc     h
        inc     d
        dec     a
        jr      nz,5B
        pop     bc
        inc     c
        ld      a,(NROWS)
        cp      c
        jr      nz,4B
        dec     c               ; the last row: clear it
        xor     a
        call    CELL
        ld      c,8
6:      push    hl
        ld      b,32
7:      ld      (hl),0
        inc     l
        djnz    7B
        pop     hl
        inc     h
        dec     c
        jr      nz,6B
        ret
; HL = the address of row C, byte column A, in the file whose high byte is B.
CELL:   ld      l,a
        ld      a,c
        and     $18
        or      b
        ld      h,a
        ld      a,c
        rrca
        rrca
        rrca
        and     $E0
        or      l
        ld      l,a
        ret
COMMA:  ld      a,(COL)         ; the next of four zones of 16
        or      15
        inc     a
        jp      DO_TAB
CONTROL:ld      (CTL),a
        cp      22
        ld      a,1
        jr      c,8F            ; INK .. OVER: one parameter
        inc     a               ; AT, TAB: two
8:      ld      (PEND),a
        ret
TOKEN:  sub     $A5
        jp      PO_TOKENS       ; which prints through this routine again
; The ROM's CLS cleared the first file and set S_POSN; do the second file.
RESYNC: push    bc
        ld      hl,$6000
        call    CLR
        pop     bc
        ret
; Clear both files and home the position (the mode command).
CLS64:  ld      hl,$4000
        call    CLR
        ld      hl,$6000
        call    CLR
        ld      a,24
        ld      (S_POSN+1),a
        ret
CLR:    ld      bc,$1800
9:      ld      (hl),0
        inc     hl
        dec     bc
        ld      a,b
        or      c
        jr      nz,9B
        ld      (S_POSN),a      ; the driver's mark: the position is its own
        ld      (COL),a
        ld      (PEND),a
        ret
PEND:   db      0
CTL:    db      0
P1:     db      0
COL:    db      0
NROWS:  db      22
END64:
        DISPLAY "driver: ", /D, END64-$F500, " bytes"
        SAVEBIN "drv64.bin",$F500,END64-$F500
