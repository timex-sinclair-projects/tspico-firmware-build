"""Every program under every variant: times against the stock ROM, then any
result or screen that differs. Run build.sh first. README.md has the variants."""
import subprocess,os,re,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); R=HERE+'/../..'; os.chdir(HERE+'/build'); open('none','w').close()
B='bm1 bm2 bm3 bm4 bm5 bm7 bm8 big7 sieve plotsin gfx text string ball mandel sqr rnd'.split()
C={'stock':{},'z80':dict(FE='64'),'v2':dict(V='2'),'v2+z80':dict(V='2',FE='64'),'v3calc':dict(V='3',FE='2'),'v3search':dict(V='3',FE='5'),'v3expr':dict(V='3',FE='15'),'v3all':dict(V='3',FE='63'),'v3all slow':dict(V='3',FE='63',LAT='150,400,600,200')}
from concurrent.futures import ThreadPoolExecutor
def run(bc):
    b,c=bc; o=subprocess.run(['./prof',R+'/src/rom/TSPICO-25.ROM','b/%s.bin'%b,HERE+'/traps.txt','none','90000'],env=dict(os.environ,DUMP='1',**C[c]),capture_output=True,text=True)
    t=re.search(r'TOTAL (\d+)',o.stdout); v=re.search(r'VARS.*',o.stdout); s=re.search(r'SCREEN (\w+)',o.stdout); return (b,c),(int(t[1]) if t and 'TIMEOUT' not in o.stdout else 0,v and v[0],s and s[1],o.stderr[:80],(re.search(r'PICO.*',o.stdout) or [''])[0])
with ThreadPoolExecutor(8) as e: r=dict(e.map(run,[(b,c) for b in B for c in C]))
print('%-8s %7s '%('','stock s')+' '.join('%9s'%c for c in list(C)[1:]))
for b in B:
    t0=r[b,'stock'][0]; print('%-8s %7.2f '%(b,t0/3528000)+' '.join('%8.2fx'%(t0/r[b,c][0]) if r[b,c][0] else '     FAIL' for c in list(C)[1:]))
for b in B:
    for c in list(C)[1:]:
        x=r[b,c]; y=r[b,'stock']
        if x[1]!=y[1]: print('VARS',b,c,y[1],'|',x[1])
        if x[2]!=y[2]: print('SCREEN differs',b,c)
        if x[3]: print('ERR',b,c,x[3])
for b in B: print(b,r[b,'v3all'][4])
