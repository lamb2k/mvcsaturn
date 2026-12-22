/* every table of a layout 1 file through SH2ZAM's own sh2z_vlc2_check (independent of the check in mvt6.c): usage chk_lib MX.BIN ... */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "sh2zam/vlc2_experimental.h"
static uint32_t b32(const unsigned char *p){return (uint32_t)p[0]<<24|p[1]<<16|p[2]<<8|p[3];}
static int cmpu(const void*a,const void*b){uint32_t x=*(const uint32_t*)a,y=*(const uint32_t*)b;return x<y?-1:x>y;}
int main(int argc,char**argv){ int bad=0; unsigned nt=0,maxl=0;
 for(int a=1;a<argc;a++){ FILE*f=fopen(argv[a],"rb"); fseek(f,0,SEEK_END); long n=ftell(f); rewind(f); unsigned char*b=malloc(n); fread(b,1,n,f); fclose(f);
  uint32_t tab=b32(b+32), tb=b32(b+60), params=b32(b+56); const unsigned char*T=b+tab; uint32_t ro=b32(b+64),dn=b32(b+68),po=b32(b+72),ac=b32(b+76),mp=b32(b+80);
  unsigned w1=params&255,wr=(params>>8)&255,wd=(params>>16)&255; if((params>>24)!=1){printf("%s: not layout 1\n",argv[a]);bad++;continue;}
  for(int i=0;i<16;i++){unsigned l=sh2z_vlc2_check(T+ro+i*64,64,wr); nt++; if(!l){bad++;printf("%s row %d refused\n",argv[a],i);} else if(l>maxl)maxl=l;}
  {unsigned l=sh2z_vlc2_check(T+dn,ac-dn,wd); nt++; if(!l){bad++;printf("%s dict refused\n",argv[a]);} else if(l>maxl)maxl=l;}
  uint32_t offs[256]; int no=0; for(int i=0;i<256;i++){int16_t d=(int16_t)((T[mp+2*i]<<8)|T[mp+2*i+1]); uint32_t o=mp+256+d; int k; for(k=0;k<no&&offs[k]!=o;k++); if(k==no) offs[no++]=o;}
  qsort(offs,no,4,cmpu);
  for(int i=0;i<no;i++){uint32_t end=i+1<no?offs[i+1]:tb; unsigned l=sh2z_vlc2_check(T+offs[i],end-offs[i],w1); nt++; if(!l){bad++;printf("%s pair block %d refused\n",argv[a],i);} else if(l>maxl)maxl=l;}
  free(b);}
 printf("tables checked %u, refused %d, longest code %u\n",nt,bad,maxl); return bad!=0; }
