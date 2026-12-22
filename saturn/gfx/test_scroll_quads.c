/* Host differential test. Generate scroll_fixture.h from sat_gfx.c and
 * sat_bgcells.h with tools/stages/check_scroll_quads.py. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "scroll_fixture.h"

static u8 table[16384];
static void put16(u8 *p, u32 v) { p[0] = (u8)(v >> 8); p[1] = (u8)v; }
static void check(const SpLayer *l,u32 rr,u32 cc,u32 ent)
{
    u32 miss = 0, expected = 0, saved[8];
    SatGfxDbg old = sat_gfxdbg;
    count = 0;
    bg_cell_write(l,2,rr,cc,ent,&expected);
    assert(count == 4);
    memcpy(saved, output, sizeof saved);
    SatGfxDbg ref = sat_gfxdbg;
    u32 log[1024];
    memcpy(log,sat_gfx_smx,sizeof log);
    sat_gfxdbg = old;
    memset(sat_gfx_smx + old.smx_n,0,(1024-old.smx_n)*sizeof(u32));
    count = 0;
    mvc_scroll_quads(l,rr,cc,ent,&miss);
    assert(count == 4 && miss == expected && !memcmp(saved,output,sizeof saved));
    assert(!memcmp(&ref,&sat_gfxdbg,sizeof ref) && !memcmp(log,sat_gfx_smx,sizeof log));
}
int main(int argc,char **argv)
{
    SpLayer l = {0};
    l.s3 = 1; l.cs = 32;
    for(u32 j=0;j<4;j++) {
        l.plane[j]=0x8000+j*16384;
        l.pbase[j]=0x20000+j*32768;
        l.pbytes[j]=128*128;
    }
    for(u32 j=0;j<32;j++) l.cram[j]=(u8)(j==7?255:j+1);
    sp_pk=table;
    for(u32 fmt=0;fmt<2;fmt++) {
        l.fmt=(u8)fmt;l.lo=1;l.hi=fmt?511:256;l.nc=256;
        for(u32 j=0;j<256;j++){
            u8 *p=table+j*(8+fmt*2);
            if(fmt){put16(p,1+j*2);p+=2;}
            for(u32 q=0;q<4;q++)put16(p+2*q,(j&(1u<<q))?65535:((q<<14)|(j*3+q)));
        }
        for(u32 j=0;j<65536;j++)
            check(&l,(j>>6)&63,j&63,((j%520)<<16)|((j*37)&127));
    }
    if(argc==2){
        FILE *f=fopen(argv[1],"rb");
        assert(f && fread(table,1,12772,f)==12772);
        fclose(f);
        memset(&sat_gfxdbg,0,sizeof sat_gfxdbg);
        memset(sat_gfx_smx,0,sizeof sat_gfx_smx);
        l.ct=10152;l.nc=262;l.lo=b16(table+l.ct);l.hi=b16(table+12762);
        memcpy(l.cram,table+456,32);
        for(u32 j=0;j<262;j++)for(u32 k=0;k<128;k++)
            check(&l,j&63,(j>>2)&63,(b16(table+l.ct+10*j)<<16)|k);
        for(u32 j=0;j<65536;j++)check(&l,j&63,(j>>6)&63,(j<<16)|(j&127));
    }
    puts("Scroll 3 names, addresses, missing counts and ordered logs match");
}
