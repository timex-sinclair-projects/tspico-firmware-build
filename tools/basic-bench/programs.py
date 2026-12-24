"""Writes the benchmark programs (*.bas) into the current folder. OUT 123,1 and
OUT 123,2 start and stop the clock. bm1-bm8 are the PCW benchmarks (bm8 with
100 loops); big7 is bm7 after 300 REM lines and 41 variables."""
def w(n,lines): open(n+'.bas','w').write('\n'.join('%d %s'%x for x in lines)+'\n')
def seq(ls,s=10,st=10): return [(s+i*st,l) for i,l in enumerate(ls)]
w('bm1',seq(['OUT 123,1','FOR k=1 TO 1000','NEXT k','OUT 123,2']))
w('bm2',[(10,'OUT 123,1'),(20,'LET k=0'),(30,'LET k=k+1'),(40,'IF k<1000 THEN GO TO 30'),(50,'OUT 123,2')])
w('bm3',[(10,'OUT 123,1'),(20,'LET k=0'),(30,'LET k=k+1'),(40,'LET a=k/k*k+k-k'),(50,'IF k<1000 THEN GO TO 30'),(60,'OUT 123,2')])
w('bm4',[(10,'OUT 123,1'),(20,'LET k=0'),(30,'LET k=k+1'),(40,'LET a=k/2*3+4-5'),(50,'IF k<1000 THEN GO TO 30'),(60,'OUT 123,2')])
w('bm5',[(10,'OUT 123,1'),(20,'LET k=0'),(30,'LET k=k+1'),(40,'LET a=k/2*3+4-5'),(45,'GO SUB 700'),(50,'IF k<1000 THEN GO TO 30'),(60,'OUT 123,2'),(70,'STOP'),(700,'RETURN')])
bm7=[(10,'OUT 123,1'),(20,'LET k=0'),(25,'DIM m(5)'),(30,'LET k=k+1'),(40,'LET a=k/2*3+4-5'),(45,'GO SUB 700'),(46,'FOR l=1 TO 5'),(47,'LET m(l)=a'),(48,'NEXT l'),(50,'IF k<1000 THEN GO TO 30'),(60,'OUT 123,2'),(70,'STOP'),(700,'RETURN')]
w('bm7',bm7)
w('bm8',[(10,'OUT 123,1'),(20,'LET k=0'),(30,'LET k=k+1'),(40,'LET a=k^2'),(45,'LET b=LN k'),(46,'LET c=SIN k'),(50,'IF k<100 THEN GO TO 30'),(60,'OUT 123,2')])
# bm7 late in a 300-line program with 40 variables
big=[(1,'LET q=0')]+[(2+i,'LET v%s%s=%d'%(chr(97+i//10),chr(97+i%10),i)) for i in range(40)]
big+=[(100+i,'REM a line of an ordinary program, about this long') for i in range(300)]
w('big7',big+[(n+1000,t.replace('700','1700').replace('TO 30','TO 1030')) for n,t in bm7])
w('sieve',seq(["OUT 123,1","LET n=500: DIM f(n)","LET c=0","FOR i=2 TO n","IF f(i)=1 THEN GO TO 100","LET c=c+1","IF i*i>n THEN GO TO 100","FOR j=i*i TO n STEP i: LET f(j)=1: NEXT j","REM","NEXT i","OUT 123,2","PRINT c"]))
w('plotsin',seq(["OUT 123,1","FOR x=0 TO 255","PLOT x,88+80*SIN (x/128*PI)","NEXT x","OUT 123,2"]))
w('gfx',seq(["OUT 123,1","FOR r=5 TO 80 STEP 15: CIRCLE 128,88,r: NEXT r","FOR x=0 TO 255 STEP 8: PLOT 128,88: DRAW x-128,87: NEXT x","OUT 123,2"]))
w('text',seq(["OUT 123,1","FOR i=1 TO 150","POKE 23692,255: PRINT \"Line \";i;\" squared is \";i*i","NEXT i","OUT 123,2"]))
w('string',seq(["OUT 123,1","LET a$=\"\"","FOR i=1 TO 200: LET a$=a$+CHR$ (65+i-26*INT (i/26)): NEXT i","LET n=0: FOR i=1 TO LEN a$: IF a$(i)=\"E\" THEN LET n=n+1","NEXT i","FOR i=1 TO 50: LET b$=STR$ i: LET z=VAL b$: NEXT i","OUT 123,2"]))
w('ball',seq(["LET x=10: LET y=10: LET dx=1: LET dy=1","OUT 123,1","FOR i=1 TO 300","PRINT AT y,x;\" \"","LET x=x+dx: LET y=y+dy","IF x<1 OR x>30 THEN LET dx=-dx: BEEP .001,10","IF y<1 OR y>20 THEN LET dy=-dy","PRINT AT y,x; INK 2;\"O\"","IF INKEY$=\"q\" THEN STOP","NEXT i","OUT 123,2"]))
w('mandel',seq(["OUT 123,1","FOR y=0 TO 5: FOR x=0 TO 15","LET cr=x/6-2: LET ci=y/4-1.2: LET a=0: LET b=0: LET n=0","LET t=a*a-b*b+cr: LET b=2*a*b+ci: LET a=t: LET n=n+1","IF a*a+b*b<4 AND n<20 THEN GO TO 40","PRINT AT y,x;CHR$ (32+n);","NEXT x: NEXT y","OUT 123,2"]))
w('sqr',seq(["OUT 123,1","FOR i=1 TO 200: LET a=SQR i: NEXT i","OUT 123,2"]))
w('rnd',seq(["OUT 123,1","FOR i=1 TO 300: LET a=INT (RND*6)+1: NEXT i","OUT 123,2"]))
# Not a benchmark: many kinds of expression, for comparing results. e and f are the
# largest errors of SQR of a square and of SQR squared, g of a cube, all relative.
w('check',seq(["OUT 123,1","RANDOMIZE 7: LET s=0: LET t=1: LET e=0: LET f=0: LET g=0","DEF FN a(x)=x*3+1: DEF FN b$(x)=STR$ x+\"!\"",
 "FOR i=1 TO 60: LET x=RND*10-5: LET y=RND/1000+i: LET s=s+x*y-x/y: LET t=t*(1+x*y/500)","LET r=ABS (SQR (i*i)-i)/i: IF r>e THEN LET e=r",
 "LET z=y*1e8/i^3: LET r=ABS (SQR z*SQR z-z)/z: IF r>f THEN LET f=r","LET r=ABS (y^3-y*y*y)/y: IF r>g THEN LET g=r","NEXT i",
 "DIM m(3,4): FOR i=1 TO 3: FOR j=1 TO 4: LET m(i,j)=i*1000-j*j: NEXT j: NEXT i","LET u=m(3,4)+m(1,2)*-2+FN a(m(2,1))+LEN FN b$(12.5)+(3>2)*7+(3<>3 OR 5)+(4 AND 2<=2)",
 "LET v=300*200+65535*2+70000*0+0*5+-3*-4+1e20*1e-19+2^10+2^.5+9^0+8^1+2^-2+1.5^4","LET a$=\"abcdef\": LET w=CODE a$(3 TO )+LEN a$( TO 2)+VAL \"2*(3+4)\"+(a$>\"abc\")+(\"a\"+\"b\"=a$( TO 2))",
 "LET q=INT -2.5+SGN -9+ABS -7+PEEK 23755+BIN 101+PI+EXP 1+ATN 1+COS 1+TAN 1","LET k=SQR 0+SQR 1e-30+SQR 1e30+SQR .25+SQR 2","OUT 123,2"]))
