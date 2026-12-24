#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "machine.h"
#include "z80_glue.h"
#include "z80_core.h"
typedef uint64_t u64;
static uint8_t home[65536],ex[65536],bas[65536];
static u64 excl[65536]; static int on,done; static u64 t0,t1,last; static unsigned lastpc;
static short idof[65536]; 
static struct{char n[24];unsigned a;u64 calls,incl;int depth;u64 min,max;} R[256]; static int nr;
#define NS 24
static struct{char n[40];int cost[256];int inset[256];int depth;int64_t save;} C[NS]; static int nc;
static struct{int id;unsigned sp;u64 t;unsigned mask;} st[512]; static int ns;
static u64 now(void){return (u64)ts2068_frame_count()*TS2068_TSTATES_PER_FRAME+tstates;}
void prof_out(unsigned p,unsigned b){ if((p&0xff)==123){ if(b==1){on=1;t0=now();} if(b==2&&on){on=0;t1=now();done=1;} } }
static void pico_step(unsigned);
void prof_step(unsigned pc,unsigned sp){ pico_step(pc);
  if(!on&&!ns){lastpc=0x10000;return;}
  u64 n=now();
  if(lastpc<65536&&on)excl[lastpc]+=n-last; last=n;lastpc=pc;
  while(ns&&sp>st[ns-1].sp){ ns--; int i=st[ns].id; u64 d=n-st[ns].t;
    if(--R[i].depth==0){R[i].incl+=d;} R[i].calls++; if(d>R[i].max)R[i].max=d; if(!R[i].min||d<R[i].min)R[i].min=d;
    for(int c=0;c<nc;c++) if(st[ns].mask>>c&1){ C[c].depth--; C[c].save+=(int64_t)d-C[c].cost[i]; } }
  if(on&&idof[pc]>=0&&ns<510){ int i=idof[pc]; 
    if(pc==0x3a||pc==0x38||1){ st[ns].id=i;st[ns].sp=sp;st[ns].t=n;st[ns].mask=0;
    for(int c=0;c<nc;c++) if(C[c].inset[i]&&!C[c].depth){C[c].depth++;st[ns].mask|=1u<<c;}
    R[i].depth++;ns++; } }
}
void prof_read(unsigned a){}
#include "pico.c"
static int live;
static uint8_t tsp(uint8_t op,uint8_t v,void*c){ if(live&&V==2)return v2io(op,v); return op==2?0xff:op==1?1:0xff; }
static unsigned w(unsigned a){return ts2068_peek(a)|ts2068_peek(a+1)<<8;}
static void pw(unsigned a,unsigned v){ts2068_poke(a,v);ts2068_poke(a+1,v>>8);}
static void keys(int r1,int b1,int r2,int b2){uint8_t k[8];memset(k,255,8);if(r1>=0)k[r1]&=~(1<<b1);if(r2>=0)k[r2]&=~(1<<b2);ts2068_set_keyboard(k);}
static void frames(int n){while(n--)ts2068_run_frame();}
int main(int c,char**v){ /* prof rom prog.bin traps.txt scen.txt maxframes */
  FILE*f=fopen(v[1],"rb");size_t n=fread(home,1,16384,f);size_t en=fread(ex,1,16384,f);fclose(f);
  f=fopen(v[2],"rb");int bn=fread(bas,1,60000,f);fclose(f);
  memset(idof,-1,sizeof idof);char b[256],nm[64];unsigned a;
  f=fopen(v[3],"r");while(fgets(b,256,f))if(sscanf(b,"%x %23s",&a,nm)==2){R[nr].a=a;strcpy(R[nr].n,nm);idof[a]=nr++;}fclose(f);
  f=fopen(v[4],"r");while(f&&fgets(b,256,f)){char*p=strtok(b," \n");if(!p||*p=='#')continue;strcpy(C[nc].n,p);while((p=strtok(0," \n"))){char*q=strchr(p,'=');*q=0;for(int i=0;i<nr;i++)if(!strcmp(R[i].n,p)){C[nc].inset[i]=1;C[nc].cost[i]=atoi(q+1);goto k;}fprintf(stderr,"? %s\n",p);k:;}nc++;}
  H=home;V=atoi(getenv("V")?:"0");FE=atoi(getenv("FE")?:"0");{char*q=getenv("LAT");if(q)sscanf(q,"%d,%d,%d,%d",LAT,LAT+1,LAT+2,LAT+3);} patch();
  ts2068_config_t cfg={home,ex,en,tsp,0,0}; if(ts2068_init(&cfg)){puts("init");return 1;}
  H=prof_home();frames(400);live=1;
  unsigned vars=w(0x5c4b),stk=w(0x5c65);
  if(vars<0x6000){printf("boot failed VARS=%x\n",vars);return 1;}
  for(int i=stk;i>=(int)vars;i--)ts2068_poke(i+bn,ts2068_peek(i));
  for(int i=0;i<bn;i++)ts2068_poke(vars+i,bas[i]);
  static const unsigned pt[]={0x5c4b,0x5c59,0x5c5b,0x5c5d,0x5c61,0x5c63,0x5c65,0x5c55,0x5c57,0x5c53};
  for(int i=0;i<9;i++)if(w(pt[i])>=vars)pw(pt[i],w(pt[i])+bn);
  if(getenv("PROGAT"))printf("PROG=%x VARS=%x STKEND=%x RAMTOP=%x SP=%x\n",w(0x5c53),w(0x5c4b),w(0x5c65),w(0x5cb2),({ts2068_state_t s;ts2068_get_state(&s);s.sp;}));
  keys(2,3,-1,-1);frames(5);keys(-1,0,-1,0);frames(10);keys(6,0,-1,-1);frames(5);keys(-1,0,-1,0);
  int mf=atoi(v[5]);while(!done&&mf--)frames(1);
  if(getenv("SHOT")){ /* text from screen by charset match */
    for(int y=0;y<24;y++){for(int x=0;x<32;x++){uint8_t g[8];int ch;for(int r=0;r<8;r++)g[r]=ts2068_peek(0x4000|(y&24)<<8|r<<8|(y&7)<<5|x);for(ch=32;ch<128;ch++)if(!memcmp(g,home+0x3c00+ch*8,8))break;putchar(ch<128?ch:'?');}putchar('\n');}}
  if(!done){printf("TIMEOUT err=%d ppc=%u\n",ts2068_peek(0x5c3a),w(0x5c45));}
  double T=(double)(t1-t0);printf("TOTAL %.0f T %.3f s\n",T,T/3528000);
  if(done){double keep=0;frames(90);}
  if(getenv("DUMP")){{unsigned h=0;for(int i=0x4000;i<0x5b00;i++)h=h*31+M(i);printf("SCREEN %08x\n",h);}printf("VARS");for(int p=w(0x5c4b);M(p)!=0x80;p=nextvar(p)){int v=M(p);if((v>>5)==3||(v>>5)==7)printf(" %c=%.10g",(v&31)+96,fpget(p+1));if((v>>5)==4){int n=M16(p+1)-3;double q=0;for(int i=0;i*5<n;i++)q+=fpget(p+6+5*i);printf(" %c()=%.10g",(v&31)+96,q);}}printf("\n");}
  if(V){printf("PICO");for(int i=0;i<64;i++)if(stat_calls[i])printf(" %d:%llu",i,stat_calls[i]);printf(" bail %llu/%llu waited %.1f%%\n",stat_bail,stat_expr,100*waited/T);}
  if(!done)return 2;
  for(int i=0;i<nr;i++)if(R[i].calls)printf("R %-12s calls %8llu incl %5.1f%% avg %8.0f min %6llu max %8llu\n",R[i].n,R[i].calls,100*R[i].incl/T,(double)R[i].incl/R[i].calls,R[i].min,R[i].max);
  for(int i=0;i<nc;i++)printf("S %-28s x%.2f\n",C[i].n,T/(T-C[i].save));
  if(c>6){f=fopen(v[6],"w");for(int i=0;i<65536;i++)if(excl[i])fprintf(f,"%x %llu\n",i,excl[i]);fclose(f);}
}
