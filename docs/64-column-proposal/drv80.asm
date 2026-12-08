; An 80-column text back-end for PicoVideo's mode 5, as a sketch on the print
; vector: character codes at 4000h (80 a row), attributes 1920 bytes on.
; Run in ZEsarUX at the level of memory (the emulator does not draw mode 5).
        DEVICE  NOSLOT64K
S_POSN          EQU $5C88
DF_SZ           EQU $5C6B
LIST_SP         EQU $5C3F
ATTR_P          EQU $5C8D
ATTR_T          EQU $5C8F
TPMODE          EQU $5DDB
ROMOUT          EQU $061A
PICOPR          EQU $0A12
PO_TOKENS       EQU $0745
CHAN_OPEN       EQU $1230
TEXT            EQU $4000
ATTRS           EQU TEXT+1920
COLS            EQU 80

        ORG     $F500
        jp      OUT80
        jp      CLS80
OUT80:  bit     1,(iy+1)
        jr      nz,TOROM
        bit     0,(iy+2)
        jr      z,UPPER
TOROM:  ld      c,a
        ld      a,(TPMODE)
        rrca
        ld      a,c
        jp      nc,ROMOUT
        jp      PICOPR
UPPER:  pop     hl
        ld      b,a
        ld      a,(S_POSN)
        or      a
        call    nz,RESYNC
        ld      hl,PEND
        ld      a,(hl)
        or      a
        jr      z,NORMAL
        dec     (hl)
        jr      z,LASTP
        ld      a,b
        ld      (P1),a
        ret
LASTP:  ld      a,(CTL)
        cp      22
        jr      z,DO_AT
        cp      23
        ret     nz
        ld      a,(P1)
DO_TAB: cp      COLS
        jr      c,1F
        sub     COLS
1:      ld      c,a
        ld      hl,COL
        cp      (hl)
        jr      nc,2F
        push    bc
        call    NEWLINE
        pop     bc
2:      ld      a,c
        ld      (COL),a
        ret
DO_AT:  ld      a,b
        cp      COLS
        ret     nc
        ld      a,(P1)
        cp      22
        ret     nc
        ld      c,a
        ld      a,24
        sub     c
        ld      (S_POSN+1),a
        ld      a,b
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
        ld      a,(COL)         ; any other code is a cell: the board has the glyph
        cp      COLS
        call    nc,NEWLINE
        call    CHKFULL
        ld      a,(S_POSN+1)
        ld      c,a
        ld      a,24
        sub     c
        ld      c,a
        ld      a,(COL)
        call    CELL
        ld      (hl),b
        ld      de,1920
        add     hl,de
        ld      a,(ATTR_T)
        ld      (hl),a
        ld      hl,COL
        inc     (hl)
        ret
NEWLINE:call    CHKFULL
        xor     a
        ld      (COL),a
        ld      hl,S_POSN+1
        dec     (hl)
        ret
CHKFULL:ld      a,(S_POSN+1)
        ld      c,a
        ld      a,(DF_SZ)
        cp      c
        ret     c
        bit     4,(iy+2)
        jr      z,SCROLL
        ld      e,(iy+$2D)
        dec     e
        jr      z,SCROLL
        xor     a
        call    CHAN_OPEN
        ld      sp,(LIST_SP)
        res     4,(iy+2)
        ret
SCROLL: push    bc
        ld      a,(DF_SZ)
        ld      c,a
        inc     a
        ld      (S_POSN+1),a
        ld      a,23
        sub     c
        ld      c,a             ; the rows that move
        xor     a
        call    CELL            ; HL = TEXT + 80 * rows
        ld      de,-TEXT
        add     hl,de
        push    hl
        ld      b,h
        ld      c,l
        ld      hl,TEXT+COLS
        ld      de,TEXT
        call    UP
        ld      a,' '
        call    ROW
        pop     bc
        ld      hl,ATTRS+COLS
        ld      de,ATTRS
        call    UP
        ld      a,(ATTR_P)
        call    ROW
        pop     bc
        ret
UP:     ld      a,b
        or      c
        ret     z
        ldir
        ret
ROW:    ld      b,COLS          ; DE = the last row after the move
3:      ld      (de),a
        inc     de
        djnz    3B
        ret
; HL = the cell of row C, column A
CELL:   ld      l,c
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      d,h
        ld      e,l
        add     hl,hl
        add     hl,hl
        add     hl,de
        ld      e,a
        ld      d,TEXT/256
        add     hl,de
        ret
COMMA:  ld      a,(COL)
        or      15
        inc     a
        jp      DO_TAB
CONTROL:ld      (CTL),a
        cp      22
        ld      a,1
        jr      c,4F
        inc     a
4:      ld      (PEND),a
        ret
TOKEN:  sub     $A5
        jp      PO_TOKENS
RESYNC: push    bc
        call    FILL
        pop     bc
        ret
CLS80:  call    FILL
        ld      a,24
        ld      (S_POSN+1),a
        ret
FILL:   ld      hl,TEXT
        ld      a,' '
        call    5F
        ld      a,(ATTR_P)
5:      ld      bc,1920
6:      ld      (hl),a
        inc     hl
        dec     bc
        ld      e,a
        ld      a,b
        or      c
        ld      a,e
        jr      nz,6B
        xor     a
        ld      (S_POSN),a
        ld      (COL),a
        ld      (PEND),a
        ret
PEND:   db      0
CTL:    db      0
P1:     db      0
COL:    db      0
END80:
        DISPLAY "driver: ", /D, END80-$F500, " bytes"
        SAVEBIN "drv80.bin",$F500,END80-$F500
