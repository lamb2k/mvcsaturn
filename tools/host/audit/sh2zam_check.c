#include <stdio.h>
#include <stdlib.h>
#include "sh2zam/m68k.h"
static uint32_t be32(const unsigned char*p){return (uint32_t)p[0]<<24|p[1]<<16|p[2]<<8|p[3];}
int main(void){
  FILE*f=fopen("../audit/md/cases.bin","rb"),*g=fopen("../audit/md/ref.bin","rb"); unsigned char rec[112],ref[96];
  long bad[2][4]={{0}},n[4]={0}; long ex=0; int k=0;
  while(fread(rec,1,112,f)==112&&fread(ref,1,96,g)==96){
    int op=k/100000; k++; uint32_t d0=be32(rec+14),d1=be32(rec+18); uint16_t src=(uint16_t)d1;
    uint32_t rd=be32(ref+2); uint32_t rc=((ref[0]<<8)|ref[1])&0x1f; uint32_t ccin=((rec[12]<<8)|rec[13])&0x1f;
    for(int impl=0;impl<2;impl++){
      uint32_t dn=d0,fl;
      if(impl==0) fl = op==0?sh2z_m68k_divu_w(&dn,src):op==1?sh2z_m68k_divs_w(&dn,src):op==2?sh2z_m68k_mulu_w(&dn,src):sh2z_m68k_muls_w(&dn,src);
      else fl = op==0?sh2z_m68k_ref_divu_w(&dn,src):op==1?sh2z_m68k_ref_divs_w(&dn,src):op==2?sh2z_m68k_ref_mulu_w(&dn,src):sh2z_m68k_ref_muls_w(&dn,src);
      /* MAME's CCR keeps X; compare N Z V C only */
      uint32_t want=rc&0xf; uint32_t got=fl&0xf;
      if(dn!=rd||want!=got){ bad[impl][op]++; if(ex++<6) printf("op%d impl%d d0=%08x src=%04x: lib dn=%08x fl=%x | MAME dn=%08x nzvc=%x (ccr in %x)\n",op,impl,d0,src,dn,got,rd,want,ccin); }
    }
    n[op]++;
  }
  const char*nm[4]={"divu","divs","mulu","muls"};
  for(int o=0;o<4;o++) printf("%s: %ld cases, mismatches fast path %ld, ref path %ld\n",nm[o],n[o],bad[0][o],bad[1][o]);
  return 0;}
