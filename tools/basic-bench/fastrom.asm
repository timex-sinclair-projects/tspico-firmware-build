; fastrom: ROM 2.5 with faster routines, for timing only (docs/basic-acceleration-
; proposal.md, "Tighter Z80 routines"). Entry points and results stay those of
; the ROM. The new code sits in the character set (3E00h up), so letters print
; wrong: HOME has no room for it, and finding some is a separate question.
; fast.py builds it with the groups in SET, one bit each, and times them.

        DEVICE NOSLOT64K
        IFNDEF SET
        DEFINE SET 511
        ENDIF
        org 0
        INCBIN "h25.bin", 0, 4000h

CH_ADD  equ 5C5Dh
STKEND  equ 5C65h
RAMTOP  equ 5CB2h
ADDR = 3E00h

; New code goes through NEW/ENDNEW, which count its bytes.
        MACRO NEW
        org ADDR
        ENDM
        MACRO ENDNEW
ADDR = $
        ASSERT $ <= 4000h
        ENDM

; 1: RST 18h and RST 20h, a character of the program: no nested calls for the
; usual one (21h and up). Below that, on to the ROM's own code at 001Ch.
; Leave this one out: XMAS and XLIST in the archive decode their text by
; PEEKing the ROM's bytes 0001h-0063h.
        IF SET & 1
        org 18h
        jp get
        org 20h
        jp next
        NEW
get:    ld hl,(CH_ADD)
        ld a,(hl)
        cp 21h
        ret nc
        jp 1Ch
next:   ld hl,(CH_ADD)
        inc hl
        ld (CH_ADD),hl
        ld a,(hl)
        cp 21h
        ret nc
        jp 1Ch
        ENDNEW
        ENDIF

; 2: the expression scanner's two table searches. A letter or digit is in no
; entry of the first; what usually ends an expression is in none of the second.
        IF SET & 2
        org 285Ch
        call first
        org 2AE7h
        call oper
        NEW
first:  ld a,c
        sub 30h                 ; 0-9 : ; < = > ? @ A-Z [ \ ] ^ _ ` a-z
        cp 4Bh
        jp nc,136Bh
        and a                   ; no carry: not found
        ret
oper:   ld a,c
        cp 0CAh                 ; LINE, THEN, TO, STEP and the commands
        ret nc
        cp ':'
        ret z
        cp ','
        ret z
        cp ';'
        ret z
        cp '*'
        jp nc,136Bh
        and a                   ; ENTER, a quote, a closing bracket
        ret
        ENDNEW
        ENDIF

; 4: room for five bytes, tested before every number put on the calculator
; stack, and the copy. RAMTOP two pages or more above STKEND needs no sum.
        IF SET & 4
        org 3768h
        jp room
        org 377Fh
        jp move
        NEW
room:   ld bc,(STKEND)
        ld c,a                  ; the ROM's keeps A
        ld a,(RAMTOP+1)
        sub b
        jr c,.full
        cp 2
        jr c,.full
        ld a,c
        ld bc,5
        scf                     ; as the ROM's returns
        ret
.full:  ld a,c
        push de
        push hl
        ld bc,5
        jp 376Dh                ; 376Ah is under the jump at 3768h
move:   ld bc,(STKEND)
        ld c,a                  ; the ROM's keeps A
        ld a,(RAMTOP+1)
        sub b
        jr c,.full
        cp 2
        jr c,.full
        ld a,c
        ld bc,5
        scf
.copy:  DUP 5
        ldi
        EDUP
        ret
.full:  call room.full
        jr .copy
        ENDNEW
        ENDIF

; 8: the floating-point multiply's loop, a byte of the multiplier at a time.
; The multiplier's bits leave C as the product's enter it, and a zero byte is
; one move. The same 40 bits as the ROM's 33 passes through all 64.
        IF SET & 8
        org 34C6h
        exx
        push hl                 ; the exponents
        ld hl,0
        exx
        ld hl,0
        push bc
        ld a,b
        call mbyte
        pop bc
        ld a,c
        call mbyte
        exx
        ld a,c
        exx
        call mbyte
        exx
        ld a,b
        exx
        call mbyte
        ld a,c                  ; the next 8 bits, for rounding
        exx
        ld b,a
        ex de,hl
        exx
        ex de,hl
        jr 34F3h
        ASSERT $ <= 34F3h
        NEW
mbyte:  and a
        jr z,.zero
        ld c,a
        ld b,8
        rr c
.bit:   jr nc,.none
        add hl,de
        exx
        adc hl,de
        rr h
        rr l
        exx
        rr h
        rr l
        rr c
        djnz .bit
        ret
.none:  exx
        rr h
        rr l
        exx
        rr h
        rr l
        rr c
        djnz .bit
        ret
.zero:  ld c,l
        ld l,h
        exx
        ld a,l
        ld l,h
        ld h,0
        exx
        ld h,a
        ret
        ENDNEW
        ENDIF

; 16: the whole-number multiply: 8 passes when HL is under 256.
        IF SET & 16
        org 3468h
        jp mult
        NEW
mult:   push bc
        ld a,h
        and a
        jr nz,.full
        ld a,l
        ld bc,0800h
        ld h,c
        ld l,c
        jp 3470h
.full:  ld b,10h
        ld c,l
        ld hl,0
        jp 3470h
        ENDNEW
        ENDIF

; 32: finding a line, and stepping over a variable.
        IF SET & 32
        org 16D6h
        jp findl
        org 2CE8h
        jp skipv
        NEW
findl:  ld b,h                  ; BC the line wanted
        ld c,l
        ld hl,(5C53h)           ; PROG
        ld d,h
        ld e,l
.line:  ld a,(hl)               ; its number, high byte first
        cp b
        jr nc,.near
.skip:  inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        add hl,de
        pop de
        dec de
        dec de
        dec de
        dec de                  ; DE the line before
        jr .line
.near:  ret nz
        inc hl
        ld a,(hl)
        dec hl
        cp c
        ret nc                  ; there, or past it
        jr .skip
skipv:  ld a,(hl)               ; HL a variable, not the one: on to the next
        and 0E0h
        cp 60h                  ; a number, one letter
        jr nz,.other
        ld de,6
        add hl,de
        jp 2CBEh
.other: cp 0E0h                 ; a FOR variable
        jr nz,.rom
        ld de,19
        add hl,de
        jp 2CBEh
.rom:   push bc
        call 1720h
        ex de,hl
        pop bc
        jp 2CBEh
        ENDNEW
        ENDIF

; 64: scrolling, LDI for LDIR. BC is a multiple of 32.
        IF SET & 64
        org 0962h
        call copy
        nop
        NEW
copy:   ld b,0
.row:   DUP 32
        ldi
        EDUP
        jp pe,.row
        ret
        ENDNEW
        ENDIF

; 128: x^n for a whole n from 2 to 8 is n-1 multiplications, not EXP (n LN x).
; (A negative x now has an answer; the ROM says A Invalid argument.)
        IF SET & 128
        org 3696h + 2*6
        dw power
        NEW
power:  push de                 ; HL x, DE n
        ld a,(de)
        inc de
        ex de,hl
        or (hl)
        inc hl
        ld c,(hl)
        inc hl
        or (hl)
        ex de,hl
        pop de
        jp nz,3C6Ch             ; not a whole number under 256
        ld a,c
        sub 2
        cp 7
        jp nc,3C6Ch
        inc a
        ld b,a
        ld (STKEND),de          ; n dropped
        rst 28h
        db 0C0h,38h             ; x to mem-0
.mul:   push bc
        rst 28h
        db 0E0h,04h,38h
        pop bc
        djnz .mul
        ret
        ENDNEW
        ENDIF

; 256: SQR by Newton's method, from half the exponent: y = (y + x/y) / 2,
; four times, where the ROM takes x^.5.
        IF SET & 256
        org 3C65h
        jp root
        NEW
root:   rst 28h
        db 3Dh,0C0h,38h         ; as floating point; to mem-0
        ld a,(hl)
        and a
        ret z
        inc hl
        bit 7,(hl)
        dec hl
        jr nz,.neg
        add a,80h
        sra a
        adc a,0                 ; half, rounded up: within 41 % of the root
        add a,80h
        ld (hl),a
        ld b,4
.again: push bc
        rst 28h
        db 31h,0E0h,01h,05h,0Fh,38h
        dec (hl)
        pop bc
        djnz .again
        ret
.neg:   rst 8
        db 9                    ; A Invalid argument
        ENDNEW
        ENDIF

        DISPLAY "new code: ", /D, ADDR - 3E00h, " bytes"
        SAVEBIN "fast.bin", 0, 4000h
