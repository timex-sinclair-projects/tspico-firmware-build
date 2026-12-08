;==============================================================================
; xcross.asm -- the direct crossing: the EXROM's calls into HOME, and the frame
; interrupt with the EXROM paged, without Timex's bank call.
;
; Timex's CALL_BANK (65D0h) is general: a 19-byte frame, the caller's
; parameters copied down and back, SAVE_STATUS (17 port reads), BANK_ENABLE,
; RESTORE_STATUS; about 4,000 T-states a call with no board and 8,400 with
; one. The EXROM's own calls into HOME, one for every character the module
; prints, need none of it: HOME goes in chunks 0-1 (F4h bits 0-1 clear), the
; routine runs, the EXROM comes back (the bits set). The frame interrupt with
; the EXROM paged is the same crossing for HOME's keyboard scan, and Timex's
; handler paid for it 60 times a second.
;
; build-rom.py --megabank assembles this file twice (RB = 0 and 97C0h, as
; bankapi.asm) over RAM 6200h-6306h in the block the boot copies from EXROM
; 1000h: Timex's function dispatcher (6200h-62ADh), which neither ROM calls,
; and its interrupt handler (62AEh-6306h), which X_INT replaces. It points
; the EXROM's bank-call dispatcher (0F99h) at X_CALL and the EXROM's
; interrupt entry (0038h) at X_INT, and lists the words that differ in the
; relocation table at EXROM 1D00h for the 64-column copy. The NMI handler
; (6307h) and everything above it stay where they are.
;
; The switch. The TS-Pico serves both ROMs and follows a write to F4h some
; time after it, with nothing to bound it (rchan.asm, FX_ENTRY). This code
; runs from RAM, so its own fetches don't care, but the routine it calls and
; the interrupt vector (0038h) do. So after each OUT (F4h) it reads one byte
; in each chunk that differs between the two ROMs until both read as the ROM
; it asked for (WAITROM), with interrupts off from the OUT to the last read
; and back as they were (LD A,I read twice, as bankapi.asm).
;
; FFh bit 7 follows the rule the bank code keeps: clear when no chunk is left
; off HOME (ZX48 mode needs it clear at rest), set before the EXROM comes
; back.
;==============================================================================

        DEVICE  NOSLOT64K

        IFNDEF  RB
RB      EQU     0
        ENDIF

HSR             EQU $F4            ; bit n set: chunk n to DOCK/EXROM
DEC             EQU $FF            ; bit 7: EXROM, not DOCK

FRAMES          EQU $5C78
KEYBOARD        EQU $02E1          ; HOME: the keyboard scan

; One byte in each ROM chunk that tells the two ROMs apart (build-rom.py
; checks all four in the image it builds).
XP0             EQU $128E          ; chunk 0: the switch loop's displacement
XP0_HOME        EQU $FC
XP0_EXROM       EQU $04
XP1             EQU $2C8C          ; chunk 1: HOME's JP (HL), the EXROM's JP
XP1_HOME        EQU $E9
XP1_EXROM       EQU $C3

GET_STATUS      EQU RB+$6405
BANK_ENABLE     EQU RB+$6499
SAVE_STATUS     EQU RB+$651E
RESTORE_STATUS  EQU RB+$654A
CALL_BANK       EQU RB+$65D0

        ; Wait until chunks 0 and 1 both read as the ROM asked for.
        MACRO   WAITROM v0, v1
1:      ld      a,(XP0)
        cp      v0
        jr      nz,1B
2:      ld      a,(XP1)
        cp      v1
        jr      nz,2B
        ENDM

        ; The interrupt state: P/V = IFF2 on the stack, interrupts off.
        MACRO   DI_SAVE
        ld      a,i
        jp      pe,1F
        ld      a,i                ; an interrupt taken during LD A,I reads 0
1:      di
        push    af
        ENDM

        MACRO   EI_RESTORE
        pop     af
        jp      po,1F
        ei
1:
        ENDM

        ORG     RB+$6200

;------------------------------------------------------------------------------
; X_CALL -- CALL_BANK's fast path. The EXROM's dispatcher (0F99h) comes here
; instead of to CALL_BANK, with CALL_BANK's stack: the return, the result
; count, the parameter count, the bank word (chunk byte low, bank high), the
; routine.
;
; Fast when: both counts are 0; the bank is FFh (HOME); and the chunks the
; call asks to be HOME that aren't are exactly chunks 0 and 1 (a clear bit in
; the chunk byte asks for that chunk: FFFCh is chunks 0-1, FF00h all eight).
; So FFFCh is fast whatever chunks 2-7 hold (a board page in the mover's
; window stays mapped, as Timex's call left it), and FF00h when chunks 2-7
; are HOME already. The caller is EXROM code, so bits 0-1 set mean the EXROM.
; Anything else goes to CALL_BANK with the stack and registers as they came.
;
; Fast: F4h bits 0-1 clear, FFh bit 7 clear if that leaves F4h = 0, the
; routine, FFh bit 7 set, F4h bits 0-1 set. Nothing goes on the bank stack
; (BANK_SP, 65CEh), so an error raised in HOME leaves nothing to unwind and
; finds HOME paged. A, F, BC, DE, HL and the alternate set pass both ways;
; the interrupt state is the routine's. IX is the routine's address on the
; way in, as CALL_BANK leaves it, and is not kept (the callers PUSH IX /
; POP IX around the call).
;------------------------------------------------------------------------------
X_CALL: push    af
        push    hl
        ld      hl,6
        add     hl,sp              ; the result count
        ld      a,(hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        inc     hl
        or      (hl)
        jr      nz,.slow           ; results or parameters to move
        inc     hl
        inc     hl
        ld      a,(hl)
        inc     a
        jr      nz,.slow           ; not HOME
        dec     hl                 ; the chunk byte
        in      a,(HSR)
        or      (hl)
        xor     (hl)               ; the chunks asked for that are off HOME
        xor     $03
        jr      nz,.slow           ; not chunks 0 and 1, both
        DI_SAVE
        in      a,(HSR)
        and     $FC
        out     (HSR),a            ; HOME in chunks 0-1, the rest as they are
        jr      nz,1F
        in      a,(DEC)
        and     $7F
        out     (DEC),a            ; no chunk left off HOME: FFh bit 7 clear
1:      WAITROM XP0_HOME, XP1_HOME
        EI_RESTORE
        pop     hl
        pop     af
        pop     ix                 ; the return
        inc     sp
        inc     sp
        inc     sp
        inc     sp
        inc     sp
        inc     sp                 ; the counts and the bank word
        ex      (sp),ix            ; IX = the routine, the return in its place
        call    .jp
        push    af
        DI_SAVE
        in      a,(DEC)
        or      $80
        out     (DEC),a
        in      a,(HSR)
        or      $03
        out     (HSR),a            ; the EXROM back
        WAITROM XP0_EXROM, XP1_EXROM
        EI_RESTORE
        pop     af
        ret
.jp:    jp      (ix)
.slow:  pop     hl
        pop     af
        jp      CALL_BANK

;------------------------------------------------------------------------------
; X_INT -- the frame interrupt with the EXROM paged (EXROM 0038h comes here).
; With the EXROM in chunks 0-1 and chunk 2 HOME (the system variables), HOME
; goes in chunks 0-1 for X_TICK and the EXROM comes back; FFh is left alone
; (interrupts are off throughout). Any other map takes Timex's way, as its
; handler did: a frame, SAVE_STATUS, HOME in chunks 0-2 through BANK_ENABLE,
; X_TICK, RESTORE_STATUS.
;------------------------------------------------------------------------------
X_INT:  push    af
        push    hl
        in      a,(HSR)
        ld      h,a
        and     $07
        cp      $03
        jr      nz,.slow
        ld      a,h
        and     $FC
        out     (HSR),a
        WAITROM XP0_HOME, XP1_HOME
        call    X_TICK
        in      a,(HSR)
        or      $03
        out     (HSR),a
        WAITROM XP0_EXROM, XP1_EXROM
.out:   pop     hl
        pop     af
        ei
        ret
.slow:  push    ix
        ld      hl,-19
        add     hl,sp
        ld      sp,hl              ; the frame: FFh, F4h, the board's 16
        push    hl                 ; registers and its select
        pop     ix
        call    SAVE_STATUS
        push    bc
        ld      b,$FF
        call    GET_STATUS         ; C = the chunks HOME has
        ld      a,c
        and     $F8
        ld      c,a
        call    BANK_ENABLE        ; and chunks 0-2
        pop     bc
        call    X_TICK
        ld      ix,0
        add     ix,sp
        call    RESTORE_STATUS     ; leaves IX at the frame's last byte
        inc     ix
        ld      sp,ix
        pop     ix
        jr      .out

;------------------------------------------------------------------------------
; X_TICK -- what HOME's own interrupt routine (0038h) does: FRAMES + 1 (three
; bytes) and the keyboard scan. HOME must be in chunks 0-2. HL is not kept.
;------------------------------------------------------------------------------
X_TICK: push    bc
        push    de
        ld      hl,(FRAMES)
        inc     hl
        ld      (FRAMES),hl
        ld      a,h
        or      l
        jr      nz,1F
        inc     (iy+$40)
1:      call    KEYBOARD
        pop     de
        pop     bc
        ret

        ASSERT  $ <= RB+$6307      ; the NMI handler
X_END:
        IF $ < RB+$6307
        DS      RB+$6307-$, $FF
        ENDIF

        SAVEBIN "xcross.bin", RB+$6200, $107
