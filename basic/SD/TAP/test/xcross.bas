#! zmakebas -n xcross -a 10
# The direct crossing on hardware (src/rom/fdd/xcross.asm; any board, card in,
# 32-column mode). It POKEs xcross.asm's code in at 60000, then:
#   - USR 60000 measures how late the card follows an F4h write: 1,024
#     switches of chunks 0-1, one byte each at 61200 (which read first gave
#     the new ROM);
#   - SAVE "tpi:path" 30 times and SAVE "tpi:info" 10 times. Every character
#     the module prints is one crossing from the EXROM to HOME. After each,
#     USR 60006 sums the screen (compared with the first: tpi:path's must not
#     differ; tpi:info's do, it shows the Pico's free RAM) and USR 60003 notes
#     FRAMES at 62300 on, to set against the Pico's clock in the telemetry.
# The last SAVE writes 61000-62499 as xcres.tap; tools/xcross-hw.py report
# reads it. Header at 61000: +0 PEEK 25088 (245 with the direct crossing, 221
# before it), +1 tpi:path screens that differed, +2 tpi:info's, +3 and +5 the
# first screen sums, +7 and +8 the counts, +9 A5h when done, +10 VIDMOD.
#
# The DATA lines from 9000 are xcross.asm assembled: python3 tools/xcross-hw.py
# data rewrites them. Don't edit them by hand.
   10 CLEAR 59999: LET h=61000: BORDER 7: PAPER 7: INK 0: CLS
   20 PRINT "XCROSS: the direct crossing"'"Loading the code..."
   30 RESTORE 9000: READ n: FOR i=0 TO n-1: READ a: POKE 60000+i,a: NEXT i
   40 FOR i=h TO h+19: POKE i,0: NEXT i
   50 POKE h,PEEK 25088: POKE h+10,PEEK 23746
   60 PRINT "ROM byte ";PEEK 25088;" (245: the new ROM)"
   70 PRINT "Measuring the bank switch...": RANDOMIZE USR 60000
   80 LET np=30: LET ni=10: POKE h+7,np: POKE h+8,ni
   90 RANDOMIZE USR 60003
  100 LET m=0: FOR k=1 TO np: POKE 23692,255: CLS : SAVE "tpi:path": LET c=USR 60006: RANDOMIZE USR 60003
  110 IF k=1 THEN LET c0=c: POKE h+3,c-256*INT (c/256): POKE h+4,INT (c/256)
  120 IF c<>c0 THEN LET m=m+1
  130 NEXT k: POKE h+1,m
  200 LET m=0: FOR k=1 TO ni: POKE 23692,255: CLS : SAVE "tpi:info": LET c=USR 60006: RANDOMIZE USR 60003
  210 IF k=1 THEN LET c0=c: POKE h+5,c-256*INT (c/256): POKE h+6,INT (c/256)
  220 IF c<>c0 THEN LET m=m+1
  230 NEXT k: POKE h+2,m
  300 POKE h+9,165: POKE 23692,255: CLS : SAVE "xcres"CODE 61000,1500
  310 CLS : PRINT AT 8,0; PAPER 4; INK 0;"        XCROSS DONE             "''"path: ";PEEK (h+1);" of ";np;" screens differ"'"info: ";PEEK (h+2);" of ";ni;" screens differ"''"The results are in xcres.tap."
  320 STOP
 9000 DATA 414
 9010 DATA 195,109,234,195,211,235,195,230,235,92,243,0,0,221,33,16
 9020 DATA 239,175,50,107,234,58,107,234,71,4,16,254,243,219,255,50
 9030 DATA 108,234,246,128,211,255,33,142,18,219,244,246,3,211,244,126
 9040 DATA 70,78,86,94,254,4,62,0,40,40,120,254,4,62,1,40
 9050 DATA 33,121,254,4,62,2,40,26,122,254,4,62,3,40,19,123
 9060 DATA 254,4,62,4,40,12,6,5,126,254,4,40,4,4,32,248
 9070 DATA 5,120,221,119,0,221,35,58,142,18,254,4,32,249,58,140
 9080 DATA 44,254,195,32,249,33,142,18,219,244,230,252,211,244,126,70
 9090 DATA 78,86,94,254,252,62,0,40,40,120,254,252,62,1,40,33
 9100 DATA 121,254,252,62,2,40,26,122,254,252,62,3,40,19,123,254
 9110 DATA 252,62,4,40,12,6,5,126,254,252,40,4,4,32,248,5
 9120 DATA 120,221,119,0,221,35,58,142,18,254,252,32,249,58,140,44
 9130 DATA 254,233,32,249,33,140,44,219,244,246,3,211,244,126,70,78
 9140 DATA 86,94,254,195,62,0,40,40,120,254,195,62,1,40,33,121
 9150 DATA 254,195,62,2,40,26,122,254,195,62,3,40,19,123,254,195
 9160 DATA 62,4,40,12,6,5,126,254,195,40,4,4,32,248,5,120
 9170 DATA 221,119,0,221,35,58,142,18,254,4,32,249,58,140,44,254
 9180 DATA 195,32,249,33,140,44,219,244,230,252,211,244,126,70,78,86
 9190 DATA 94,254,233,62,0,40,40,120,254,233,62,1,40,33,121,254
 9200 DATA 233,62,2,40,26,122,254,233,62,3,40,19,123,254,233,62
 9210 DATA 4,40,12,6,5,126,254,233,40,4,4,32,248,5,120,221
 9220 DATA 119,0,221,35,58,142,18,254,252,32,249,58,140,44,254,233
 9230 DATA 32,249,58,108,234,211,255,251,33,107,234,52,194,117,234,1
 9240 DATA 0,0,201,243,237,91,105,234,33,120,92,1,3,0,237,176
 9250 DATA 237,83,105,234,251,201,33,0,64,1,0,24,17,0,0,126
 9260 DATA 131,95,48,1,20,35,11,120,177,32,244,66,75,201
