/* The Pico side of the prototype. MEM() is the RAM mirror: ts2068_peek of HOME RAM. */
#include <math.h>
#define M(a) ts2068_peek((a)&0xffff)
#define M16(a) (M(a)|M((a)+1)<<8)
#define WIN (V==3&&!(FE&2)?0x3f40:0x3b40)
#define BUF (WIN+2)
#define DB 0x3e00
extern libspectrum_byte *prof_home(void);
static uint8_t *H; static int V,FE; static int LAT[4]={15,40,60,20};
static int bn_; static unsigned bpos; static u64 ready; static int pend; 
static u64 stat_calls[64],stat_bail,stat_expr;
static void em(int b){ if(bpos>WIN+0x5d){fprintf(stderr,"window overflow\n");exit(3);} H[bpos++]=b; }
static void ld16(int a,int v){ em(0x21);em(v);em(v>>8);em(0x22);em(a);em(a>>8);}
static void ld8(int a,int v){ em(0x3e);em(v);em(0x32);em(a);em(a>>8);}
static void ldhl(int v){em(0x21);em(v);em(v>>8);}
static void ldde(int v){em(0x11);em(v);em(v>>8);}
static void ldbc(int v){em(0x01);em(v);em(v>>8);}
static void jp(int v){em(0xc3);em(v);em(v>>8);}
static double fpget(int a){ int e=M(a),b1=M(a+1),b2=M(a+2),b3=M(a+3),b4=M(a+4);
  if(!e){int v=b2|b3<<8;return b1==0xff?v-65536.0:v;}
  uint32_t m=((uint32_t)(b1|0x80)<<24)|b2<<16|b3<<8|b4; double d=ldexp(m,e-160); return b1&0x80?-d:d;}
static int flt;
static int fpput(double d,uint8_t*o){ if(d==0){memset(o,0,5);return 1;}
  if(!flt&&d==floor(d)&&fabs(d)<=65535){int v=(int)fabs(d);int s=d<0;if(s)v=65536-v;o[0]=0;o[1]=s?255:0;o[2]=v;o[3]=v>>8;o[4]=0;return 1;}
  int e;double f=frexp(fabs(d),&e);double m=floor(f*4294967296.0+.5);if(m>=4294967296.0){m/=2;e++;}
  if(e>127)return 0; if(e<-127){memset(o,0,5);return 1;}
  uint32_t u=(uint32_t)m;o[0]=e+128;o[1]=(u>>24&0x7f)|(d<0?0x80:0);o[2]=u>>16;o[3]=u>>8;o[4]=u;return 1;}
static double rnd32(double d){uint8_t o[5];if(!fpput(d,o))return INFINITY; if(d==0||(d==floor(d)&&fabs(d)<=65535))return d;int e;double f=frexp(d,&e);return ldexp(rint(f*4294967296.0),e-32);}
static void put5(int a,double d){uint8_t o[5];fpput(d,o);ld16(a,o[0]|o[1]<<8);ld16(a+2,o[2]|o[3]<<8);ld8(a+4,o[4]);}
/* one calculator op */
static int calc(int op,double a,double b,double*r){ double x;
  switch(op){case 1:x=a+b;break;case 2:x=a*b;break;case 3:if(b==0)return 0;x=a/b;break;
  case 4:x=exp(a);break;case 5:if(a<=0)return 0;x=log(a);break;case 6:x=cos(a);break;case 7:x=sin(a);break;case 8:x=tan(a);break;
  case 9:x=atan(a);break;case 10:if(fabs(a)>1)return 0;x=asin(a);break;case 11:if(fabs(a)>1)return 0;x=acos(a);break;
  case 12:if(a<0)return 0;x=sqrt(a);break;case 13:if(a==0){if(b<0)return 0;x=b==0;break;}if(a<0)return 0;x=pow(a,b);break;case 14:x=floor(a);break;default:return 0;}
  x=rnd32(x); if(!isfinite(x))return 0; *r=x;return 1;}
/* expressions */
static int cp,bail,seedw,nv;
static int ch(void){int c;while((c=M(cp))<=0x20&&c!=13)cp++;return c;}
static int al(int c){return (c|32)>='a'&&(c|32)<='z';} static int an(int c){return al(c)||(c>='0'&&c<='9');}
static int nextvar(int p){int c=M(p);switch(c>>5){case 3:return p+6;case 5:p++;while(!(M(p)&0x80))p++;return p+6;case 7:return p+19;default:return p+3+M16(p+1);}}
/* find numeric var at cp; returns address of its value-1, cp moved; arr: is array */
static int findvar(int*arr,int*first){ int c=M(cp),p; char n[64];int l=0; int q=cp;
  for(;;){int k=M(q);if(k==' '){q++;continue;}if(!an(k))break;if(l<63)n[l++]=k|32;q++;}
  int t=M(q); if(t=='$'){return -1;} *arr=t=='('&&l==1;
  for(p=M16(0x5c4b);M(p)!=0x80;p=nextvar(p)){ int v=M(p); nv++;
    if(*arr){if(v==(0x80|(n[0]&31))){cp=q;return p;}continue;}
    if(l==1){if((v&0x7f)==(0x60|(n[0]&31))){cp=q;return p;}continue;}
    if((v>>5)==5&&(v&31)==(n[0]&31)){int i;for(i=1;i<l;i++){int k=M(p+i);if((k&0x7f)!=n[i]||((k>>7)!=(i==l-1)))break;}if(i==l){cp=q;return p+l-1;}}}
  return -1;}
static double expr(int prio);
static double prim(void){ int c=ch(),arr,f;double x,r; if(bail)return 0;
  if((c>='0'&&c<='9')||c=='.'||c==0xc4){while(M(cp)!=0x0e)cp++;x=fpget(cp+1);cp+=6;return x;}
  if(c=='('){cp++;x=expr(0);if(ch()!=')')bail=1;cp++;return x;}
  if(c=='+'){cp++;return prim();}
  if(c=='-'){cp++;return -expr(9);}
  if(c==0xc3){cp++;return expr(4)==0;}
  if(al(c)){int p=findvar(&arr,&f);if(p<0||(M(0x5c0c)&&0)){bail=1;return 0;}
    if(!arr)return fpget(p+1);
    int nd=M(p+3),i;long ix=0;cp++;for(i=0;i<nd;i++){int s=(int)expr(0);int d=M16(p+4+2*i);if(bail||s<1||s>d){bail=1;return 0;}ix=ix*d+s-1;if(ch()!=(i==nd-1?')':',')){bail=1;return 0;}cp++;}
    return fpget(p+4+2*nd+5*ix);}
  if(c==0xa7){cp++;return rnd32(3.14159265358979);}
  if(c==0xa5){cp++;int s=seedw>=0?seedw:M16(0x5c76);long k=((long)(s+1)*75)%65537-1;seedw=k;return k/65536.0;}
  if(c>=0xb2&&c<=0xbe){cp++;x=prim();if(bail)return 0;
    static const int m[]={7,6,8,10,11,9,5,4,14,12};
    if(c<=0xbb){if(!calc(m[c-0xb2],x,0,&r))bail=1;return r;}
    if(c==0xbc)return (x>0)-(x<0); if(c==0xbd)return fabs(x);
    int a=(int)x;if(a<0x4000||a>65535){bail=1;return 0;}return M(a);}
  bail=1;return 0;}
static double expr(int prio){ double a=prim(),b,r; for(;;){ if(bail)return 0; int c=ch(),p,op=0;
    switch(c){case '^':p=10;break;case '*':case '/':p=8;break;case '+':case '-':p=6;break;case '=':case '<':case '>':case 0xc7:case 0xc8:case 0xc9:p=5;break;case 0xc6:p=3;break;case 0xc5:p=2;break;default:return a;}
    if(p<=prio)return a; cp++; b=expr(p); if(bail)return 0; r=0;
    switch(c){case '^':if(!calc(13,a,b,&r))bail=1;break;case '*':if(!calc(2,a,b,&r))bail=1;break;case '/':if(!calc(3,a,b,&r))bail=1;break;
     case '+':if(!calc(1,a,b,&r))bail=1;break;case '-':if(!calc(1,a,-b,&r))bail=1;break;case '=':r=a==b;break;case '<':r=a<b;break;case '>':r=a>b;break;
     case 0xc7:r=a<=b;break;case 0xc8:r=a>=b;break;case 0xc9:r=a!=b;break;case 0xc6:r=b!=0?a:0;break;case 0xc5:r=b!=0?1:a;break;}
    a=r;}}
static void doorbell(int id,int hl){ int de; double r; stat_calls[id]++; bpos=BUF; int lat=LAT[0];
  if(id==20){ int p=M16(0x5c53),q=p,n=0;while((M(p)<<8|M(p+1))<hl){q=p;p+=4+M16(p+2);n++;}
    lat=LAT[3]+n/20; ldbc(hl);ldde(q);ldhl(p);em((M(p)<<8|M(p+1))==hl?0xaf:0xb4);em(0xc9); }
  else if(id==21){ stat_expr++;cp=M16(0x5c5d);bail=0;seedw=-1;nv=0;int se=M16(0x5c65); r=0; if(!(M(0x5c3b)&0x80)||M(0x5c0c))bail=1; else r=expr(0);
    lat=LAT[2]+nv/10; { int k=ch(); if(k=='$')bail=1; }
    if(bail){stat_bail++;em(0xdf);em(6);em(0);em(0xc5);jp(0x2858);}
    else{put5(se,r);ld16(0x5c65,se+5);if(seedw>=0)ld16(0x5c76,seedw);em(0xfd);em(0xcb);em(1);em(0xf6);ld16(0x5c5d,cp);em(0x3e);em(M(cp));em(0xc9);} }
  else if(id==22){ int arr,f;cp=M16(0x5c5d);ch();int c=M(cp),p=-1;nv=0; if((M(0x5c3b)&0x80)&&al(c)&&!M(0x5c0c))p=findvar(&arr,&f); lat=LAT[3]+nv/10;
    if(p<0||arr){em(0xfd);em(0xcb);em(1);em(0xf6);em(0xdf);em(0xcd);em(0x4b);em(0x30);jp(0x2c78);}
    else{ch();int n=M(cp);ld16(0x5c5d,cp);em(0xfd);em(0xcb);em(1);em(0xf6);int C=0x60|(c&31);if(p&&0)C=0;ldbc((0xc0|0)<<8|C);ldhl(p);em(0x3e);em(n);em(0xa7);em(0xcb);em(0x70);em(0xc9);} }
  else if(id==23){ int v=M16(0x5c4d); if((M(0x5c71)&2)||!(M(v)&0x80)){em(0xfd);em(0xcb);em(0x37);em(0x4e);em(0xc2);em(0x91);em(0x1b);jp(0x1d5c);}
    else{double x=rnd32(fpget(v+1)+fpget(v+11)),lim=fpget(v+6),st=fpget(v+11);put5(v+1,x);ld16(0x5c68,v+1);
      if(!(st>=0?x>lim:x<lim)){ld16(0x5c42,M16(v+16));ld8(0x5c44,M(v+18));}em(0xc9);}lat=LAT[2]; }
  else if(id==24){ int se=M16(0x5c65)-5;char t[24];double x=fpget(se);snprintf(t,24,"%.8g",x);char*q=t;if(strchr(t,'e'))fprintf(stderr,"E format\n");
    ld16(0x5c65,se);int n=strlen(q);ldbc(n);int at=bpos+1;ldde(0);jp(0x21db);H[at]=bpos;H[at+1]=bpos>>8;for(;*q;q++)em(*q);lat=LAT[2]; }
  else { double a=fpget(hl),b=fpget(hl+5);
    if(!calc(id,a,b,&r)){fprintf(stderr,"calc err op %d %g %g\n",id,a,b);r=0;}
    if(getenv("LOG"))fprintf(stderr,"op%d %.11g %.11g -> %.11g\n",id,a,b,r);
    flt=id!=14&&!(id<=2&&!M(hl)&&!M(hl+5)); put5(hl,r);flt=0;ldhl(hl);em(0xc9);lat=LAT[id<=3||id==14?0:1]; }
  ready=now()+lat;pend=1; }
static int dblo;
void prof_rom(unsigned a,unsigned b){ if(a<DB||a>=DB+64||V!=3)return; if(!(a&1))dblo=b;else doorbell((a-DB)>>1,dblo|b<<8);}
static u64 waited;
static void pico_step(unsigned pc){ if(V==3&&pc==WIN){ H[WIN+1]=(pend&&now()>=ready)?0:0xfe; if(H[WIN+1]==0)pend=0;else waited+=12; } }
/* v2: the same ops over ports 0Eh/0Fh */
static uint8_t pq[16];static int pn,po;static uint8_t pr[8];static u64 pready;
static uint8_t v2io(uint8_t op,uint8_t v){
  if(op==0){ if(pn==0&&(v==0||v>14))return 0; pq[pn++]=v; int need=(pq[0]<=3||pq[0]==13)?11:6;
    if(pn==need){ double x[2]={0,0},r=0;for(int k=0;k<(need-1)/5;k++){uint8_t*o=pq+1+5*k;if(!o[0]){x[k]=o[1]==0xff?(o[2]|o[3]<<8)-65536.0:(o[2]|o[3]<<8);}else{uint32_t m=((uint32_t)(o[1]|0x80)<<24)|o[2]<<16|o[3]<<8|o[4];x[k]=ldexp(m,o[0]-160);if(o[1]&0x80)x[k]=-x[k];}}
      calc(pq[0],x[0],x[1],&r);flt=!(pq[0]<=2&&!pq[1]&&!pq[6]);fpput(r,pr);flt=0;po=0;pready=now()+LAT[pq[0]<=3?0:1];stat_calls[pq[0]]++;pn=0; } return 0; }
  if(op==1)return po<5?pr[po++]:0; if(op==2)return now()>=pready?0xff:0; return 0; }
static void P(int a,const char*hex){for(;*hex;hex+=2){unsigned b;while(*hex==' ')hex++;sscanf(hex,"%2x",&b);H[a++]=b;}}
static void door(int a,int id,int jr){H[a]=0x22;H[a+1]=DB+2*id;H[a+2]=(DB+2*id)>>8;H[a+3]=0xc3;H[a+4]=WIN;H[a+5]=WIN>>8;}
static void patch(void){ static const int ent[]={0,0,0x3489,0x356e,0x3adf,0x3b2e,0x3bc5,0x3bd0,0x3bf5,0x3bfd,0x3c4e,0x3c5e,0x3c65,0x3c6c,0x3aca}; int i;
  /* Plain Z80: a tighter FIND_L and variable skip, in some of the character set (test only) */
  if(FE&64){ P(0x16d6,"c3803f"); P(0x3f80,"444d2a535c545d 7eb8300b e52323 5e23562319d118f1 200623 7e2bb938ed c9");
    P(0x2ce8,"c3a03f"); P(0x3fa0,"7ee6e0fe602007 11060019c3be2c fea0200c 23cb7e28fb 11060019c3be2c c5cd2017ebc1c3be2c"); }
  if(V==3){ P(WIN,"18fe");
    if(FE&1)door(0x16d6,20,0);
    if(FE&2){door(0x33fd,1,0);for(i=2;i<=14;i++)door(ent[i],i,0);}
    if(FE&4)door(0x2c70,22,0);
    if(FE&8){P(0x2854,"c3343b");H[0x3b34]=0x22;H[0x3b35]=DB+42;H[0x3b36]=(DB+42)>>8;H[0x3b37]=0x18;H[0x3b38]=7;}
    if(FE&16)door(0x1d55,23,0);
    if(FE&32)door(0x31a1,24,0); }
  if(V==2){ /* entry: LD A,op / JP com */
    for(i=2;i<=13;i++){H[ent[i]]=0x3e;H[ent[i]+1]=i;H[ent[i]+2]=0xc3;int c=(i<=3||i==13)?0x3b34:0x3b3c; H[ent[i]+3]=c;H[ent[i]+4]=c>>8;}
    P(0x3b34,"0e0ed30e180e"); P(0x3b3c,"0e0ed30e1810"); for(i=0;i<10;i++)P(0x3b48+2*i,"eda3");
    P(0x3b5c,"db0fa728fb 21fbff19 eda2eda2eda2eda2eda2 21fbff19 c9"); }
}
