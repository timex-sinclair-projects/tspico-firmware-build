;==============================================================================
; screen.asm -- HOME 0500h-09E6h: everything that puts characters on the
; screen. PRINT-OUT and its control codes, the character plotter, the
; attribute writer, the scroll logic, CLS, and the three routines that know
; how the display file is laid out (CL-SCROLL, CL-LINE, CL-ADDR).
;
; This is Timex's code, which is Sinclair's with a few changes, as it stands
; in ROM 2.0, 2.4 and 2.5: the three images are the same here, and differ from
; the genuine 2068 HOME in one word (PRINT_OUT's first CALL, which the TS-Pico
; points at its character router). build-rom.py assembles this file and dies
; unless it is the image's 0500h-09E6h byte for byte, so the standard ROMs
; cannot change by it. It is here to be varied: docs/64-column-proposal.md.
;
; The block is one run of 1,255 bytes that the rest of the ROM enters at the
; nineteen addresses asserted at the end: HOME's own calls, the channel
; records and the command table, the addresses the EXROM loads to call HOME
; with, Timex's function table in the EXROM (1EDCh-1FC5h), and the TS-Pico's
; router and token expander (0A09h-0A81h). One of the nineteen is not a
; routine: 0619h is a RET the EXROM returns to HOME through.
;
; Positions. B is the line, 24 for the top row counting down; C is the
; column, 33 for the left edge counting down, so C = 1 means "the row is
; full; wrap before the next character". HL is the position's address in the
; display file, or in the printer buffer. PO_FETCH loads the three for
; whichever of the upper screen, the lower screen and the printer is in use
; (FLAGS bit 1: the printer; TV_FLAG bit 0: the lower screen), and PO_STORE
; puts them back.
;
; Lines marked SHAPE know that the screen is 32 columns by 24 rows, that a
; character is 8 bytes one above the other 256 apart, or where the
; attributes are. They are what a 64- or 80-column variant changes.
;
; The names are those of the Spectrum ROM disassembly, with _ for -, where
; the code is the Spectrum's.
;==============================================================================

        DEVICE  NOSLOT64K

BLOCK           EQU $0500
BLOCK_SIZE      EQU $09E7-BLOCK

; The screen's width. COL64 (sjasmplus -DCOL64) builds the block for the
; TS-Pico 64 image: 64 columns in the 2068's 512-pixel mode, even columns in
; the first display file (4000h) and odd ones in the second (6000h), and no
; attributes. Without it this is the standard ROM's block, byte for byte.
        IFDEF   COL64
COLS            EQU 64
        ELSE
COLS            EQU 32
        ENDIF
LEFT            EQU COLS+1         ; C at the left edge

; SCROLL_BY -- how many lines the 64-column screen moves up when printing
; reaches its foot. 1 is a line at a time, as the standard block always does,
; and what the image is built with. A scroll takes about as long whatever the
; distance, so 2 halves the time a listing spends scrolling; the price is that
; the text jumps two lines, and that every other line is printed with a blank
; line under it. On a 2068 that was faster than the standard ROM and not liked.
; 1 to 7; set here, or with sjasmplus -DSCROLL_BY=n.
        IFDEF   COL64
        IFNDEF  SCROLL_BY
SCROLL_BY       EQU 1
        ENDIF
        ASSERT  SCROLL_BY >= 1 && SCROLL_BY <= 7
        ENDIF

; Fill up to a pinned address with FFh; an error if the code has passed it.
        MACRO   PADTO addr
        ASSERT  $ <= addr
        IF      $ < addr
        DS      addr-$,$FF
        ENDIF
        ENDM

; System variables. IY = 5C3Ah (ERR_NR) throughout; (iy+n) is 5C3Ah + n.

TVDATA          EQU $5C0E          ; a control code and its first parameter
CHARS           EQU $5C36          ; the font, less 256
FLAGS           EQU $5C3B
TV_FLAG         EQU $5C3C
LIST_SP         EQU $5C3F          ; where an automatic listing returns to
BORDCR          EQU $5C48          ; the lower screen's attribute
CURCHL          EQU $5C51          ; the current channel's record
DF_SZ           EQU $5C6B          ; rows in the lower screen
UDG             EQU $5C7B
COORDS          EQU $5C7D          ; the last point plotted
PR_CC           EQU $5C80          ; the printer buffer's position
ECHO_E          EQU $5C82          ; the end of the edit line's echo
DF_CC           EQU $5C84          ; the print position's address, upper screen
DFCCL           EQU $5C86          ; the same, lower screen
S_POSN          EQU $5C88          ; the upper screen's position: C, B
SPOSNL          EQU $5C8A          ; the same, lower screen
SCR_CT          EQU $5C8C          ; scrolls left before "scroll?"
ATTR_P          EQU $5C8D          ; the permanent colours, and their mask
ATTR_T          EQU $5C8F          ; the temporary colours, and their mask
P_FLAG          EQU $5C91          ; OVER, INVERSE, INK 9, PAPER 9
MEMBOT          EQU $5C92          ; a block graphic is built here

; HOME outside the block
TKN_TABLE       EQU $0098          ; the token table
PO_ROUTE        EQU $0A09          ; the TS-Pico's character router
COPY_BUFF       EQU $0A23          ; print the ZX Printer's buffer (in the EXROM)
KEY_INPUT       EQU $0C0E          ; channel K's input routine
WAIT_KEY        EQU $11CF          ; wait for a key
CHAN_OPEN       EQU $1230          ; open the channel of stream A
REPORT_B        EQU $1F29          ; Integer out of range
CO_TEMP_5       EQU $23BB          ; INK to OVER, with their parameter

        ORG     BLOCK

; ------------------------------------------------------------------------------
; PRINT_OUT -- the output routine of channels K, S and P. A = the code.
; 20h and above print; 06h-17h go through the table; the rest print as '?'.
; Timex: 0Ch prints as the keyword DELETE while FLAGS bit 4 is clear.
; ------------------------------------------------------------------------------
PRINT_OUT:
        call    PO_ROUTE                ; the TS-Pico's router (genuine: CALL PO_FETCH)
        cp      $20
        jp      nc,PO_ABLE
        cp      $0C                     ; 0Ch: DELETE, as a keyword?
        jr      nz,PO_CTRL
        bit     4,(iy+$01)              ; FLAGS
        jp      z,PO_ABLE
PO_CTRL:
        cp      $06                     ; 06h-17h: a control code
        jr      c,PO_QUEST
        cp      $18
        jr      nc,PO_QUEST
        ld      hl,CTLCHRTAB-6          ; the table, less the first code
        ld      e,a
        ld      d,$00
        add     hl,de
        ld      e,(hl)
        add     hl,de
        push    hl
        jp      PO_FETCH                ; indirect jump, the position fetched on the way

; One byte a control code from 06h: the distance from the byte to its routine,
; which is entered with the position fetched (PO_FETCH is the return).
CTLCHRTAB:
        db      PO_COMMA-$              ; 06h comma
        db      PO_QUEST-$              ; 07h EDIT
        db      PO_BACK-$               ; 08h cursor left
        db      PO_RIGHT-$              ; 09h cursor right
        db      PO_QUEST-$              ; 0Ah cursor down
        db      PO_QUEST-$              ; 0Bh cursor up
        db      PO_QUEST-$              ; 0Ch DELETE
        db      PO_ENTER-$              ; 0Dh ENTER
        db      PO_QUEST-$              ; 0Eh number
        db      PO_QUEST-$              ; 0Fh unused
        db      PO_1_OPER-$             ; 10h INK
        db      PO_1_OPER-$             ; 11h PAPER
        db      PO_1_OPER-$             ; 12h FLASH
        db      PO_1_OPER-$             ; 13h BRIGHT
        db      PO_1_OPER-$             ; 14h INVERSE
        db      PO_1_OPER-$             ; 15h OVER
        db      PO_2_OPER-$             ; 16h AT
        db      PO_2_OPER-$             ; 17h TAB

; Cursor left.
        IFDEF   COL64
PO_BACK:
        jp      PO_BACK_X               ; it is longer than its place here
; In the space left:
; LEFT_M2 -- A = the last column's number: 63, or 31 for the printer, whose
; buffer is 32 columns whatever the screen is.
LEFT_M2:
        ld      a,COLS-1
        bit     1,(iy+$01)              ; FLAGS
        ret     z
        ld      a,$1F
        ret
; PO_FILL's loop: D spaces.
PO_SPACE:
        ld      a,$20
        call    PO_SAVE
        dec     d
        jr      nz,PO_SPACE
        ret
        PADTO   $0554
        ELSE
PO_BACK:
        inc     c                       ; one to the left
        ld      a,$22                   ; SHAPE: was that the left edge (C = 33)?
        cp      c
        jr      nz,PO_BACK_3
        bit     1,(iy+$01)              ; FLAGS
        jr      nz,PO_BACK_2
        inc     b                       ; the line above
        ld      c,$02                   ; SHAPE: its last column
        ld      a,$19                   ; SHAPE: above the top row?
        cp      b
        jr      nz,PO_BACK_3
        dec     b                       ; yes: stay on the top row
PO_BACK_2:
        ld      c,$21                   ; SHAPE: the left edge
PO_BACK_3:
        jp      CL_SET
        ENDIF

; Cursor right: a space printed with OVER 1.
PO_RIGHT:
        ld      a,(P_FLAG)
        push    af
        ld      (iy+$57),$01            ; P_FLAG: OVER 1
        ld      a,$20
        call    PO_ABLE
        pop     af
        ld      (P_FLAG),a
        ret

; ENTER: the start of the next line.
PO_ENTER:
        bit     1,(iy+$01)              ; FLAGS
        jp      nz,COPY_BUFF            ; the printer: send the buffer
        ld      c,LEFT                  ; SHAPE: the left edge
        call    PO_SCR                  ; scroll if this is the foot
        dec     b                       ; the next line
        jp      CL_SET

; Comma: to the next column that is a multiple of 16.
PO_COMMA:
        call    PO_FETCH
        IFDEF   COL64
        ld      a,$11                   ; 16 on from the column, less what is over:
        sub     c                       ; (col + 16) AND 30h is (17 - C) AND 30h
        and     $30                     ; column 0, 16, 32 or 48, whichever is next
        ELSE
        ld      a,c
        dec     a
        dec     a
        and     $10                     ; SHAPE: column 0 or 16, whichever is next
        ENDIF
        jr      PO_FILL

; A code with nothing to print: '?'.
PO_QUEST:
        ld      a,$3F
        jr      PO_ABLE

; Control codes with parameters. The channel's output address is changed so
; that the next one or two characters come here, not to PRINT_OUT:
;   PO_2_OPER  AT, TAB: the code to TVDATA, the next character to PO_TV_2
;   PO_TV_2    the first parameter to TVDATA+1, the next character to PO_CONT
;   PO_1_OPER  INK to OVER: the code to TVDATA, the next character to PO_CONT
;   PO_CONT    the last parameter: PRINT_OUT back in the channel, then act.
PO_TV_2:
        ld      de,PO_CONT
        ld      (TVDATA+1),a            ; the first parameter
        jr      PO_CHANGE
PO_2_OPER:
        ld      de,PO_TV_2
        jr      PO_TV_1
PO_1_OPER:
        ld      de,PO_CONT
PO_TV_1:
        ld      (TVDATA),a              ; the control code
PO_CHANGE:
        ld      hl,(CURCHL)             ; the current channel's output routine = DE
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ret

; The last parameter of a control code, in A.
PO_CONT:
        ld      de,PRINT_OUT
        call    PO_CHANGE
        ld      hl,(TVDATA)             ; L = the code, H = the first parameter
        ld      d,a                     ; D = the last
        ld      a,l
        cp      $16
        jp      c,CO_TEMP_5             ; INK to OVER
        jr      nz,PO_TAB               ; TAB
        ld      b,h                     ; AT: B = the row
        ld      c,d                     ; C = the column

; AT: B = the row, C = the column, as given. Timex's function table lists this
; address.
PO_AT:
        IFDEF   COL64
        call    LEFT_M2                 ; 63 - the column (the printer: 31)
        ELSE
        ld      a,$1F                   ; SHAPE: 31 - the column
        ENDIF
        sub     c
        jr      c,PO_AT_ERR             ; past the right edge
        add     a,$02                   ; SHAPE: C = 33 - the column
        ld      c,a
        bit     1,(iy+$01)              ; FLAGS
        jr      nz,PO_AT_SET
        ld      a,$16                   ; SHAPE: 22 - the row
        sub     b
PO_AT_ERR:
        jp      c,REPORT_B              ; below the 22 rows a program may use
        inc     a                       ; B = 24 - the row
        ld      b,a
        inc     b
        bit     0,(iy+$02)              ; TV_FLAG
        jp      nz,PO_SCR               ; the lower screen: let it grow
        cp      (iy+$31)                ; DF_SZ: inside the lower screen?
        jp      c,REPORT_5              ; Out of screen
PO_AT_SET:
        jp      CL_SET

; TAB: spaces to column (parameter mod 32). PO_FILL: A = the column.
PO_TAB:
        ld      a,h                     ; the first parameter: the column's low byte
PO_FILL:
        call    PO_FETCH
        add     a,c
        dec     a
        IFDEF   COL64
        ld      e,a
        call    LEFT_M2
        and     e                       ; spaces to go, mod 64 (the printer: mod 32)
        ret     z
        ld      d,a
        set     0,(iy+$01)              ; FLAGS: no leading space
        jp      PO_SPACE
        PADTO   $05F0
        ELSE
        and     $1F                     ; SHAPE: spaces to go, mod 32
        ret     z
        ld      d,a
        set     0,(iy+$01)              ; FLAGS: no leading space
PO_SPACE:
        ld      a,$20
        call    PO_SAVE
        dec     d
        jr      nz,PO_SPACE
        ret
        ENDIF

; ------------------------------------------------------------------------------
; PO_ABLE -- print the character in A and keep the new position.
; PO_STORE -- B, C, HL to the variables of the screen or printer in use.
; PO_FETCH -- and back. The TS-Pico's router jumps to PO_FETCH, or to
; PO_FETCH_T with its own test of FLAGS bit 1 still in the flags.
; ------------------------------------------------------------------------------
PO_ABLE:
        call    PO_ANY
PO_STORE:
        bit     1,(iy+$01)              ; FLAGS
        jr      nz,PO_ST_PR
        bit     0,(iy+$02)              ; TV_FLAG
        jr      nz,PO_ST_E
        ld      (S_POSN),bc             ; the upper screen
        ld      (DF_CC),hl
        ret
PO_ST_E:
        ld      (SPOSNL),bc             ; the lower screen
        ld      (ECHO_E),bc
        ld      (DFCCL),hl
        ret
PO_ST_PR:
        ld      (iy+$45),c              ; P_POSN: the printer: the column only
        ld      (PR_CC),hl
EXROM_RET:                              ; the EXROM comes back to HOME through
        ret                             ; this RET (EXROM 17C7h: LD HL,0619h)
PO_FETCH:
        bit     1,(iy+$01)              ; FLAGS: the printer?
PO_FETCH_T:
        jr      nz,PO_F_PR
        ld      bc,(S_POSN)
        ld      hl,(DF_CC)
        bit     0,(iy+$02)              ; TV_FLAG: the lower screen?
        ret     z
        ld      bc,(SPOSNL)
        ld      hl,(DFCCL)
        ret
PO_F_PR:
        ld      c,(iy+$45)              ; P_POSN
        ld      hl,(PR_CC)
        ret

; ------------------------------------------------------------------------------
; PO_ANY -- one printable code, 20h-FFh (and 0Ch). Timex's part first: its six
; extra keywords have the codes 7Bh-7Fh, and 0Ch for DELETE. 7Ch (STICK) and
; 7Eh (FREE) always print as keywords; 7Bh, 7Dh, 7Fh (ON ERR, SOUND, RESET)
; do while FLAGS bit 4 is clear, and as { } and the copyright sign otherwise.
; ------------------------------------------------------------------------------
PO_ANY:
        cp      $0C
        jr      nz,PO_ANY_1
        ld      a,$7A                   ; DELETE's place among the keywords
        jr      PO_T
PO_ANY_1:
        cp      $7C                     ; STICK
        jr      z,PO_T
        cp      $7E                     ; FREE
        jr      z,PO_T
        cp      $7B                     ; ON ERR to RESET?
        jr      c,PO_ANY_2
        cp      $80
        jr      nc,PO_ANY_2
        bit     4,(iy+$01)              ; FLAGS: keywords while bit 4 is clear
        jr      z,PO_T

; Sinclair's PO-ANY: a character, a block graphic, a UDG or a token.
PO_ANY_2:
        cp      $80
        jr      c,PO_CHAR
        cp      $90                     ; 90h and above
        jr      nc,PO_T_UDG
        ld      b,a                     ; 80h-8Fh: a block graphic
        call    PO_GR_1
        call    PO_FETCH                ; the position
        ld      de,MEMBOT               ; the 8 bytes built
        jr      PR_ALL

; A block graphic's 8 bytes at MEMBOT: bits 0-1 of B are the top half's right
; and left quarters, bits 2-3 the bottom half's. PO_GR_2 does one half.
PO_GR_1:
        ld      hl,MEMBOT
        call    PO_GR_2
PO_GR_2:
        rr      b
        sbc     a,a
        and     $0F
        ld      c,a
        rr      b
        sbc     a,a
        and     $F0
        or      c
        ld      c,$04
PO_GR_3:
        ld      (hl),a
        inc     hl
        dec     c
        jr      nz,PO_GR_3
        ret

; 90h and above: a UDG (90h-A4h) or a token (A5h-FFh).
PO_T_UDG:
        sub     $A5                     ; a token?
        jr      nc,PO_T
        add     a,$15                   ; a UDG: its index, 0-20
        push    bc
        ld      bc,(UDG)
        jr      PO_CHAR_2
PO_T:
        call    PO_TOKENS               ; prints through RST 10h
        jp      PO_FETCH                ; so fetch the position again

; A character from the font. PO_CHAR_2: BC = the font's base, A = the index.
; FLAGS bit 0 is left set after a space, so that a token next has no leading
; space. Out: DE = the 8 bytes, HL = the position.
PO_CHAR:
        push    bc
        ld      bc,(CHARS)
PO_CHAR_2:
        ex      de,hl
        ld      hl,FLAGS
        res     0,(hl)
        cp      $20                     ; a space?
        jr      nz,PO_CHAR_3
        set     0,(hl)
PO_CHAR_3:
        ld      h,$00                   ; DE = base + 8 * A
        ld      l,a
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,bc
        pop     bc
        ex      de,hl

; ------------------------------------------------------------------------------
; PR_ALL -- the plotter. DE = the 8 bytes of the character, B, C, HL the
; position. Wraps first if the row is full (C = 1), scrolls if that or a
; newline left the position at the foot (PO_SCR), then writes the 8 bytes with
; OVER and INVERSE applied, sets the attribute, and steps the position.
; For the printer the bytes go to the buffer, 32 apart.
; ------------------------------------------------------------------------------
PR_ALL:
        ld      a,c                     ; SHAPE: C = 1: the row is full
        dec     a
        ld      a,LEFT                  ; SHAPE: the left edge
        jr      nz,PR_ALL_1
        dec     b                       ; the next line
        ld      c,a
        bit     1,(iy+$01)              ; FLAGS
        jr      z,PR_ALL_1
        push    de
        call    COPY_BUFF               ; the printer: send the buffer first
        pop     de
        IFDEF   COL64
        ld      a,$21                   ; the printer's left edge
        ld      c,a
        ELSE
        ld      a,c
        ENDIF
PR_ALL_1:
        cp      c                       ; at the left edge?
        push    de
        call    z,PO_SCR                ; then scroll if this is the foot
        pop     de
        push    bc
        push    hl
        ld      a,(P_FLAG)              ; OVER 1: B = FFh keeps what is there
        ld      b,$FF
        rra
        jr      c,PR_ALL_2
        inc     b
PR_ALL_2:
        rra                             ; INVERSE 1: C = FFh
        rra
        sbc     a,a
        ld      c,a
        ld      a,$08                   ; SHAPE: 8 bytes
        and     a
        bit     1,(iy+$01)              ; FLAGS
        jr      z,PR_ALL_3
        set     1,(iy+$30)              ; FLAGS2: the printer: its buffer is in use
        scf
PR_ALL_3:
        ex      de,hl
PR_ALL_4:
        ex      af,af'                  ; A' = the count; carry' = the printer
        ld      a,(de)
        and     b
        xor     (hl)
        xor     c
        ld      (de),a
        ex      af,af'
        jr      c,PR_ALL_6
        inc     d                       ; SHAPE: the screen: the next pixel line, 256 on
PR_ALL_5:
        inc     hl
        dec     a
        jr      nz,PR_ALL_4
        IFDEF   COL64
        pop     hl
        pop     bc
        dec     c                       ; one column on
        ld      a,h
        cp      $5B                     ; the printer's buffer: the next byte
        jr      z,PR_ALL_7
        xor     $20                     ; the screen: the other display file,
        ld      h,a
        and     $20
        ret     nz
PR_ALL_7:
        inc     hl                      ; and after the second file, the next byte
        ret
        PADTO   $0710

; PO_ATTR -- mode 6 has no attributes. PLOT's end and Timex's table come here.
PO_ATTR:
        ret
PR_ALL_6:
        ex      af,af'
        ld      a,$20                   ; the printer: the buffer's next line, 32 on
        add     a,e
        ld      e,a
        ex      af,af'
        jr      PR_ALL_5

; Cursor left, moved here from PO_BACK: it is longer with the printer's edge
; looked up.
PO_BACK_X:
        inc     c                       ; one to the left
        call    LEFT_M2
        add     a,$03                   ; was that the left edge (C = 65, or 33)?
        cp      c
        jr      nz,PO_BACK_3
        bit     1,(iy+$01)              ; FLAGS
        jr      nz,PO_BACK_2
        inc     b                       ; the line above
        ld      c,$02                   ; its last column
        ld      a,$19                   ; above the top row?
        cp      b
        jr      nz,PO_BACK_3
        dec     b                       ; yes: stay on the top row
PO_BACK_2:
        call    LEFT_M2
        add     a,$02
        ld      c,a                     ; the left edge
PO_BACK_3:
        jp      CL_SET
        PADTO   $073F
        ELSE
        ex      de,hl
        dec     h                       ; back to the last byte written
        bit     1,(iy+$01)              ; FLAGS
        call    z,PO_ATTR               ; the screen: its attribute
        pop     hl
        pop     bc
        dec     c                       ; one column on
        inc     hl
        ret
PR_ALL_6:
        ex      af,af'
        ld      a,$20                   ; SHAPE: the printer: the buffer's next line, 32 on
        add     a,e
        ld      e,a
        ex      af,af'
        jr      PR_ALL_5

; ------------------------------------------------------------------------------
; PO_ATTR -- the attribute of the character whose last byte is at HL, from
; ATTR_T and its mask, with INK 9 and PAPER 9 (P_FLAG bits 4 and 6). PLOT's
; end jumps here too.
; ------------------------------------------------------------------------------
PO_ATTR:
        ld      a,h                     ; SHAPE: 40h-57h to 58h-5Ah
        rrca
        rrca
        rrca
        and     $03
        or      $58
        ld      h,a
        ld      de,(ATTR_T)             ; E = the colours, D = their mask
        ld      a,(hl)
        xor     e
        and     d
        xor     e
        bit     6,(iy+$57)              ; P_FLAG: PAPER 9?
        jr      z,PO_ATTR_1
        and     $C7                     ; black paper, or white if the ink is dark
        bit     2,a
        jr      nz,PO_ATTR_1
        xor     $38
PO_ATTR_1:
        bit     4,(iy+$57)              ; P_FLAG: INK 9?
        jr      z,PO_ATTR_2
        and     $F8                     ; black ink, or white if the paper is dark
        bit     5,a
        jr      nz,PO_ATTR_2
        xor     $07
PO_ATTR_2:
        ld      (hl),a
        ret
        ENDIF

; ------------------------------------------------------------------------------
; PO_MSG -- message A of the table at DE (entries end in a byte with bit 7
; set; the table starts with one such byte).
; PO_TOKENS -- keyword A of the token table: the code less A5h, or one of
; Timex's 7Ah-7Fh as it is. Spaces before and after by the usual rules.
; Each character goes out through RST 10h (PO_SAVE), so through whatever the
; current channel's output routine is.
; ------------------------------------------------------------------------------
PO_MSG:
        push    hl                      ; a zero where PO_TOKENS has the token number
        ld      h,$00
        ex      (sp),hl
        jr      PO_TABLE
PO_TOKENS:
        ld      de,TKN_TABLE
        cp      $5B                     ; one of Timex's six?
        jr      c,PO_TOK_1
        sub     $1F                     ; they follow COPY in the table
PO_TOK_1:
        push    af
PO_TABLE:
        call    PO_SEARCH               ; DE = its text
        jr      c,PO_EACH
        ld      a,$20                   ; a leading space
        bit     0,(iy+$01)              ; FLAGS: unless something asked for none
        call    z,PO_SAVE
PO_EACH:
        ld      a,(de)                  ; a character, less its end marker
        and     $7F
        call    PO_SAVE
        ld      a,(de)
        inc     de
        add     a,a                     ; the last one?
        jr      nc,PO_EACH
        pop     de                      ; D = the token number
        cp      $48                     ; it ended in '$'
        jr      z,PO_TR_SP
        cp      $82                     ; or in a letter?
        ret     c
PO_TR_SP:
        ld      a,d                     ; RND, INKEY$ and PI take no space
        cp      $03
        ret     c
        ld      a,$20                   ; a trailing space
PO_SAVE:
        push    de
        exx
        rst     $10
        exx
        pop     de
        ret

; DE = entry A of the table at DE. Carry if A < 20h or the entry does not
; start with a letter: no leading space.
PO_SEARCH:
        push    af
        ex      de,hl
        inc     a
PO_STEP:
        bit     7,(hl)
        inc     hl
        jr      z,PO_STEP
        dec     a
        jr      nz,PO_STEP
        ex      de,hl
        pop     af
        cp      $20
        ret     c
        ld      a,(de)
        sub     $41
        ret

; ------------------------------------------------------------------------------
; PO_SCR -- called before a character is put at the start of a line, and by
; PO_ENTER and AT: B = the line. Scrolls if the line is the first of the lower
; screen, asking "scroll?" when SCR_CT runs out; ends an automatic listing
; there (TV_FLAG bit 4) once BREG says the current line has been shown.
; Returns through CL_SET. Does nothing for the printer.
; ------------------------------------------------------------------------------
PO_SCR:
        bit     1,(iy+$01)              ; FLAGS
        ret     nz                      ; the printer never scrolls
        ld      de,CL_SET               ; return through CL_SET
        push    de
        ld      a,b
        bit     0,(iy+$02)              ; TV_FLAG
        jp      nz,PO_SCR_4             ; the lower screen
        cp      (iy+$31)                ; DF_SZ: the first line of the lower screen?
        jr      c,REPORT_5              ; inside it: Out of screen
        ret     nz                      ; above it: nothing to do
        bit     4,(iy+$02)              ; TV_FLAG: an automatic listing?
        jr      z,PO_SCR_2
        ld      e,(iy+$2D)              ; BREG: has the current line been shown?
        dec     e
        jr      z,PO_SCR_3              ; not yet: scroll
        ld      a,$00                   ; yes: the listing ends here
        call    CHAN_OPEN
        ld      sp,(LIST_SP)
        res     4,(iy+$02)              ; TV_FLAG
        ret
REPORT_5:
        rst     $08
        db      $04                     ; 5 Out of screen
PO_SCR_2:
        IFDEF   COL64
; 64 columns: SCR_CT counts lines, and a scroll moves SCROLL_BY of them. Ask
; when the count was 1 to SCROLL_BY: not that many may go unasked. (0 is 255
; more lines, as it is to the standard code's DEC.)
        ld      hl,SCR_CT
        ld      a,(hl)
        sub     SCROLL_BY
        ld      (hl),a
        add     a,SCROLL_BY-1           ; what it was, less 1
        cp      SCROLL_BY
        jr      nc,PO_SCR_3
        ld      a,$19-SCROLL_BY         ; 24 - the line: a screenful more, less the
                                        ; lines of this scroll beyond its first
        ELSE
        dec     (iy+$52)                ; SCR_CT: scrolls left before asking
        jr      nz,PO_SCR_3
        ld      a,$18                   ; SHAPE: 24 - the line: as many again
        ENDIF
        sub     b
        ld      (SCR_CT),a
        ld      hl,(ATTR_T)
        push    hl
        ld      a,(P_FLAG)
        push    af
        ld      a,$FD                   ; the lower screen
        call    CHAN_OPEN
        xor     a
        ld      de,SCROLL_MSG           ; message 0, "scroll?"
        call    PO_MSG
        set     5,(iy+$02)              ; TV_FLAG: the lower screen is to be cleared
        ld      hl,FLAGS
        set     3,(hl)                  ; L mode
        res     5,(hl)
        exx
        call    WAIT_KEY
        exx
        cp      $20                     ; SPACE,
        jr      z,REPORT_D
        cp      $E2                     ; STOP,
        jr      z,REPORT_D
        or      $20                     ; N or n: BREAK
        cp      $6E
        jr      z,REPORT_D
        ld      a,$FE                   ; the upper screen again
        call    CHAN_OPEN
        pop     af
        ld      (P_FLAG),a
        pop     hl
        ld      (ATTR_T),hl
PO_SCR_3:
        IFDEF   COL64
; 64 columns: everything below the top SCROLL_BY lines moves up by that many,
; and printing goes on at the first of the lines that freed.
        ld      bc,(($18-SCROLL_BY)<<8)|SCROLL_BY
        call    CL_SCR_N
        ld      a,(iy+$31)              ; DF_SZ
        add     a,SCROLL_BY
        cp      $19                     ; an upper screen shorter than the scroll:
        jr      c,PO_SCR_3B             ; its top line
        ld      a,$18
PO_SCR_3B:
        ld      b,a
        ld      c,LEFT
        ret                             ; no attributes to put back
        PADTO   $0833
        ELSE
        call    CL_SC_ALL
        ld      b,(iy+$31)              ; DF_SZ: the line the scroll freed
        inc     b
        ld      c,LEFT                  ; SHAPE: the left edge
        push    bc
        call    CL_ADDR
        ld      a,h                     ; SHAPE: its attributes
        rrca
        rrca
        rrca
        and     $03
        or      $58
        ld      h,a
        ld      de,$5AE0                ; SHAPE: the bottom row's
        ld      a,(de)
        ld      c,(hl)
        ld      b,$20                   ; SHAPE: 32 of them
        ex      de,hl
PO_SCR_3A:
        ld      (de),a                  ; exchange the two rows' attributes
        ld      (hl),c
        inc     de
        inc     hl
        djnz    PO_SCR_3A
        pop     bc
        ret
        ENDIF
SCROLL_MSG:
        db      $80, "scroll", '?'+$80  ; message 0
REPORT_D:
        rst     $08
        db      $0C                     ; D BREAK - CONT repeats

; The lower screen: it grows upward a line at a time, scrolling the upper
; screen under it when the upper screen's print line is reached.
PO_SCR_4:
        cp      $02                     ; no room at all?
        jr      c,REPORT_5
        add     a,(iy+$31)              ; the line plus DF_SZ
        sub     $19                     ; SHAPE: less 25
        ret     nc                      ; it fits
        neg                             ; the lines to grow by
        push    bc
        ld      b,a
        ld      hl,(ATTR_T)
        push    hl
        ld      hl,(P_FLAG)
        push    hl
        call    TEMPS
        ld      a,b
PO_SCR_4A:
        push    af                      ; one line more
        ld      hl,DF_SZ
        ld      b,(hl)
        ld      a,b
        inc     a
        ld      (hl),a
        ld      hl,S_POSN+1             ; has it reached the upper screen's print line?
        cp      (hl)
        jr      c,PO_SCR_4B
        inc     (hl)                    ; yes: that line moves up too,
        IFDEF   COL64
        ld      b,$17                   ; and all the display that can: see CL_SCROLL
        ELSE
        ld      b,$18                   ; SHAPE: and the whole display scrolls
        ENDIF
PO_SCR_4B:
        call    CL_SCROLL
        pop     af
        dec     a
        jr      nz,PO_SCR_4A
        pop     hl
        ld      (iy+$57),l              ; P_FLAG back
        pop     hl
        ld      (ATTR_T),hl
        ld      bc,(S_POSN)             ; the upper screen's position: its address moved
        res     0,(iy+$02)              ; TV_FLAG
        call    CL_SET
        set     0,(iy+$02)              ; TV_FLAG
        pop     bc
        ret

; ------------------------------------------------------------------------------
; TEMPS -- the permanent colours and P_FLAG bits to the temporary ones; for
; the lower screen, the border's colours and no OVER or INVERSE.
; ------------------------------------------------------------------------------
TEMPS:
        xor     a
        ld      hl,(ATTR_P)             ; the permanent colours and mask
        bit     0,(iy+$02)              ; TV_FLAG
        jr      z,TEMPS_1
        ld      h,a                     ; the lower screen: no mask,
        ld      l,(iy+$0E)              ; BORDCR: the border's colours
TEMPS_1:
        ld      (ATTR_T),hl
        ld      hl,P_FLAG
        jr      nz,TEMPS_2              ; the lower screen: the temporary bits clear
        ld      a,(hl)
        rrca                            ; the permanent bits to the temporary places
TEMPS_2:
        xor     (hl)
        and     $55                     ; the temporary bits only
        xor     (hl)
        ld      (hl),a
        ret

; ------------------------------------------------------------------------------
; CLS -- the command: the whole display, then the lower screen back to two
; lines.
; CLS_LOWER -- clear the lower screen and make it two lines; channel K's
; routines back in its record (CL_CHAN).
; CL_ALL -- clear all 24 lines, channel S's output routine back in its
; record, the position to the top left.
; ------------------------------------------------------------------------------
CLS:
        call    CL_ALL
CLS_LOWER:
        ld      hl,TV_FLAG
        res     5,(hl)                  ; nothing waiting to be cleared
        set     0,(hl)                  ; the lower screen
        call    TEMPS
        ld      b,(iy+$31)              ; DF_SZ: all its lines
        call    CL_LINE
        IFNDEF  COL64           ; 64 columns: no attributes
        ld      hl,$5AC0                ; SHAPE: the attributes below row 21
        ld      a,(ATTR_P)              ; extra lines take the upper screen's colours
        dec     b
        jr      CLS_3
CLS_1:
        ld      c,$20                   ; SHAPE: 32 a row
CLS_2:
        dec     hl
        ld      (hl),a
        dec     c
        jr      nz,CLS_2
CLS_3:
        djnz    CLS_1
        ENDIF
        ld      (iy+$31),$02            ; DF_SZ: two lines
CL_CHAN:
        ld      a,$FD                   ; channel K
        call    CHAN_OPEN
        ld      hl,(CURCHL)
        ld      de,PRINT_OUT            ; its output routine
        and     a
CL_CHAN_A:
        ld      (hl),e
        inc     hl
        ld      (hl),d
        inc     hl
        ld      de,KEY_INPUT            ; and its input
        ccf
        jr      c,CL_CHAN_A
        ld      bc,$1700+LEFT               ; SHAPE: the lower screen's first line, the left edge
        jr      CL_SET
        IFDEF   COL64
; CL_SET for the printer: its buffer is 32 columns, a byte a column, whatever
; the screen is.
CL_SET_P:
        ld      hl,$5B00
        ld      a,$21
        sub     c
        jr      CL_SET_3
        PADTO   $08EA
        ENDIF
CL_ALL:
        ld      hl,$0000                ; no last point
        ld      (COORDS),hl
        res     0,(iy+$30)              ; FLAGS2: the screen is clear
        call    CL_CHAN
        ld      a,$FE                   ; channel S
        call    CHAN_OPEN
        call    TEMPS
        ld      b,$18                   ; SHAPE: all 24 lines
        call    CL_LINE
        ld      hl,(CURCHL)
        ld      de,PRINT_OUT            ; its output routine
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      (iy+$52),$01            ; SCR_CT: ask "scroll?" after one more
        ld      bc,$1800+LEFT               ; SHAPE: the top line, the left edge

; ------------------------------------------------------------------------------
; CL_SET -- B, C = a position: work out its address and store all three
; (PO_STORE). For the lower screen B counts from the lower screen's top.
; ------------------------------------------------------------------------------
        IFDEF   COL64
CL_SET:
        bit     1,(iy+$01)              ; FLAGS
        jr      nz,CL_SET_P             ; the printer
        ld      a,b                     ; the line
        bit     0,(iy+$02)              ; TV_FLAG
        jr      z,CL_SET_1
        add     a,(iy+$31)              ; DF_SZ: the lower screen: from its own top
        sub     $18
CL_SET_1:
        push    bc
        ld      b,a
        call    CL_ADDR
        pop     bc
CL_SET_2:
        ld      a,LEFT                  ; 65 - C: the column, 0 to 63
        sub     c
        rra                             ; a byte holds two columns (the carry was clear)
        jr      nc,CL_SET_3
        set     5,h                     ; an odd column: the second display file
CL_SET_3:
        add     a,l                     ; a row starts at a multiple of 32
        ld      l,a
        jp      PO_STORE                ; store B, C, HL
        ELSE
CL_SET:
        ld      hl,$5B00                ; the printer's buffer
        bit     1,(iy+$01)              ; FLAGS
        jr      nz,CL_SET_2
        ld      a,b                     ; the line
        bit     0,(iy+$02)              ; TV_FLAG
        jr      z,CL_SET_1
        add     a,(iy+$31)              ; DF_SZ: the lower screen: from its own top
        sub     $18                     ; SHAPE: less 24
CL_SET_1:
        push    bc
        ld      b,a
        call    CL_ADDR
        pop     bc
CL_SET_2:
        ld      a,$21                   ; SHAPE: 33 - C: the column
        sub     c
        ld      e,a
        ld      d,$00
        add     hl,de
        jp      PO_STORE                ; store B, C, HL
        ENDIF

; ------------------------------------------------------------------------------
; CL_SC_ALL -- scroll 23 lines up by one. CL_SCROLL -- the lowest B lines.
; The display file is three blocks of 8 rows; within a block a row's 8 pixel
; lines are 256 bytes apart and rows are 32 apart, so each of the 8 pixel
; lines is moved a block at a time. The attributes follow, and the bottom
; line is cleared (CL_LINE with B = 1).
; ------------------------------------------------------------------------------
        IFDEF   COL64
; 64 columns: two display files and no attributes. A pixel line of one file
; is three runs of 256 bytes, one for each block of 8 rows, so moving the
; screen up is, for each of the 8 pixel lines of each file, one walk along
; those three runs with a "from" and a "to" pointer (CL_FILE). The bytes go by
; LDI, 16 T-states each where LDIR takes 21.
CL_SC_ALL:
        ld      b,$17                   ; 23 lines
        jr      CL_SCROLL

; CL_FILE -- one pixel line of one file. HL = from, DE = to: the same pixel
; line of a row above, so a multiple of 32 bytes behind. Moves up to the end
; of the file's third block. Each pass moves as far as the first of the two
; pointers to reach the end of its 256 bytes, which then steps to the next
; block's (LDI has carried it into the next pixel line; 7 more to H or D).
CL_FILE:
        ld      a,l                     ; 256 - the greater of L and E:
        cp      e                       ; the bytes to that end
        jr      nc,CL_FILE_1
        ld      a,e
CL_FILE_1:
        neg
        ld      c,a
        ld      b,$00
CL_RUN:
        DUP     16
        ldi
        EDUP
        jp      pe,CL_RUN               ; BC is a multiple of 32
        ld      a,l
        or      a
        ld      a,$07
        jr      nz,CL_FILE_2
        add     a,h                     ; "from" ended a block
        ld      h,a
        cpl
        and     $18                     ; 58h up, or 78h up: the third one
        jr      nz,CL_FILE
        ret
CL_FILE_2:
        add     a,d                     ; "to" ended a block
        ld      d,a
        jr      CL_FILE
        PADTO   $097F

; CL_LINE -- clear the lowest B lines, in both files. Out: C = 65.
CL_LINE:
        push    bc
CL_LINE_1:
        push    bc
        call    CL_ADDR
        ld      a,$08                   ; 8 pixel lines
CL_LINE_2:
        call    CL_ZERO                 ; the first file's 32 bytes
        set     5,h
        call    CL_ZERO                 ; the second file's
        res     5,h
        inc     h
        dec     a
        jr      nz,CL_LINE_2
        pop     bc
        djnz    CL_LINE_1               ; the next line down
        pop     bc
        ld      c,LEFT
        ret
; 32 zeros at HL; HL and A kept.
CL_ZERO:
        push    hl
        ld      d,h
        ld      e,l
        inc     e
        ld      (hl),$00
        ld      bc,$001F
        ldir
        pop     hl
        ret

; CL_SCROLL -- the lowest B lines up by one; CL_SCR_N -- up by C. B + C must
; not pass 24: the line above the top one has an address all the same, and
; here it is in RAM (58E0h up and 78E0h up: the variables and the program),
; where the standard code's is in the ROM. So PO_SCR_4A, which asks the
; standard code for 24 lines when the lower screen grows up to the print
; line, asks this one for 23.
CL_SCROLL:
        ld      c,$01
CL_SCR_N:
        push    bc
        call    CL_ADDR                 ; line B: from
        push    hl
        ld      a,b
        add     a,c
        ld      b,a
        call    CL_ADDR                 ; C lines above it: to
        ex      de,hl
        pop     hl
CL_SCR_0:
        push    hl
        push    de
        call    CL_FILE                 ; this pixel line of the first file
        pop     de
        pop     hl
        push    hl
        push    de
        set     5,h
        set     5,d
        call    CL_FILE                 ; and of the second
        pop     de
        pop     hl
        inc     h                       ; the next pixel line
        inc     d
        ld      a,h
        and     $07
        jr      nz,CL_SCR_0
        pop     bc
        ld      b,c                     ; clear the C lines at the foot
        jr      CL_LINE
        PADTO   $09D6
        ELSE
CL_SC_ALL:
        ld      b,$17                   ; SHAPE: 23 lines
CL_SCROLL:
        call    CL_ADDR
        ld      c,$08                   ; SHAPE: 8 pixel lines
CL_SCR_1:
        push    bc
        push    hl
        ld      a,b
        and     $07                     ; at the top of a block of 8 rows?
        ld      a,b
        jr      nz,CL_SCR_3
CL_SCR_2:
        ex      de,hl
        ld      hl,$F8E0                ; SHAPE: to the last row of the block above, 0720h back
        add     hl,de
        ex      de,hl
        ld      bc,$0020                ; SHAPE: one row, 32 bytes
        dec     a
        ldir
CL_SCR_3:
        ex      de,hl
        ld      hl,$FFE0                ; SHAPE: each other row to the one above, 32 back
        add     hl,de
        ex      de,hl
        ld      b,a
        and     $07                     ; the rows left in this block
        rrca                            ; SHAPE: times 32
        rrca
        rrca
        ld      c,a
        ld      a,b
        ld      b,$00
        ldir
        ld      b,$07                   ; SHAPE: on to the next block
        add     hl,bc
        and     $F8                     ; more blocks?
        jr      nz,CL_SCR_2
        pop     hl
        inc     h                       ; SHAPE: the next pixel line
        pop     bc
        dec     c
        jr      nz,CL_SCR_1
        call    CL_ATTR                 ; the attributes: up one row
        ld      hl,$FFE0                ; SHAPE: 32 back
        add     hl,de
        ex      de,hl
        ldir
        ld      b,$01                   ; clear the bottom line

; CL_LINE -- clear the lowest B lines, and set their attributes (ATTR_P, or
; BORDCR for the lower screen). Out: C = 33.
CL_LINE:
        push    bc
        call    CL_ADDR
        ld      c,$08                   ; SHAPE: 8 pixel lines
CL_LINE_1:
        push    bc
        push    hl
        ld      a,b
CL_LINE_2:
        and     $07                     ; the rows in this block
        rrca                            ; SHAPE: times 32 (0 means 256: a whole block)
        rrca
        rrca
        ld      c,a
        ld      a,b
        ld      b,$00
        dec     c
        ld      d,h
        ld      e,l
        ld      (hl),$00                ; a zero, spread along the rows
        inc     de
        ldir
        ld      de,$0701                ; SHAPE: on to the next block
        add     hl,de
        dec     a                       ; more blocks?
        and     $F8
        ld      b,a
        jr      nz,CL_LINE_2
        pop     hl
        inc     h                       ; SHAPE: the next pixel line
        pop     bc
        dec     c
        jr      nz,CL_LINE_1
        call    CL_ATTR                 ; the attributes
        ld      h,d
        ld      l,e
        inc     de
        ld      a,(ATTR_P)              ; the upper screen's colours
        bit     0,(iy+$02)              ; TV_FLAG
        jr      z,CL_LINE_3
        ld      a,(BORDCR)              ; the lower screen's
CL_LINE_3:
        ld      (hl),a
        dec     bc
        ldir
        pop     bc
        ld      c,$21                   ; SHAPE: the left edge
        ret

; CL_ATTR -- HL = where the 8 pixel lines left it (8 * 256 past the first);
; B = the lines, C = 0. Out: DE = the attribute address, BC = 32 * the lines.
CL_ATTR:
        ld      a,h                     ; SHAPE: the attribute address for this block's first row
        rrca
        rrca
        rrca
        dec     a
        or      $50
        ld      h,a
        ex      de,hl
        ld      h,c                     ; SHAPE: BC = 32 * the lines
        ld      l,b
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      b,h
        ld      c,l
        ret
        ENDIF

; CL_ADDR -- HL = the display file address of the start of line B.
CL_ADDR:
        ld      a,$18                   ; SHAPE: 24 - B: the row
        sub     b
        ld      d,a
        rrca                            ; SHAPE: (row mod 8) * 32
        rrca
        rrca
        and     $E0
        ld      l,a
        ld      a,d
        and     $18                     ; SHAPE: the block of 8 rows, at 4000h
        or      $40
        ld      h,a
        ret

BLOCK_END:
        ASSERT  BLOCK_END == BLOCK+BLOCK_SIZE

; Where the rest of HOME, the EXROM's tables and the TS-Pico's own code come
; in. A variant may change what is inside; these stay where they are.
        ASSERT  PRINT_OUT == $0500
        ASSERT  PO_BACK == $053A
        ASSERT  PO_RIGHT == $0554
        ASSERT  PO_ENTER == $0566
        ASSERT  PO_AT == $05B2
        ASSERT  EXROM_RET == $0619
        ASSERT  PO_FETCH == $061A
        ASSERT  PO_FETCH_T == $061E
        ASSERT  PO_GR_1 == $066D
        ASSERT  PO_ATTR == $0710
        ASSERT  PO_MSG == $073F
        ASSERT  PO_TOKENS == $0745
        ASSERT  TEMPS == $0888
        ASSERT  CLS == $08A6
        ASSERT  CLS_LOWER == $08A9
        ASSERT  CL_ALL == $08EA
        ASSERT  CL_SET == $0914
        ASSERT  CL_SC_ALL == $0939
        ASSERT  CL_LINE == $097F

        SAVEBIN "screen.bin", BLOCK, BLOCK_SIZE
