/* Synthetic cache and disc. Build this translation unit alone. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef _MSC_VER
#include <intrin.h>
#endif
#ifdef NDEBUG
#error Build with assertions enabled
#endif
typedef struct { long(*seek)(long);long(*read)(void*,long); } MvcAudioDisc;
static struct {unsigned reads,cache_loads;} mvc_audio_stats;

#define PAIR_HOST 1
#include "sound_pair.c"

W cache_next,cache_base,cache_bytes,bounce_bytes,clip_count;
B buf[20480],ram[70000],data[80000],*bounce=buf;
Entry meta[648]; const Entry*clip_table=meta;
Slot cache_ent[24];W policy=1;
W primary,secondary,scenario,part,beg,end,left,right,m,n,seekpos,copies;
long sk(long p){seekpos=2048*p;return scenario==10?-1:0;}
long rd(void *p,long sectors){
    assert(seekpos==beg && (W)sectors==part);
    memcpy(p,data+beg,2048*sectors);
    if(scenario==12)S->req[3]=65535;
    if(scenario==13)S->seq++;
    if(scenario==14)S->req[0]=34;
    return scenario==11?end-beg-1:scenario==15?end-beg:2048*sectors;
}
void scsp_copy(W addr,const B*src,W len){
    assert(S->addr[secondary]==0 && S->addr[primary]==0);
    assert(addr+len+1<sizeof ram);
    assert((!copies && addr==800 && len==m) || (copies==1 && addr==800+((m+1)&~1UL) && len==n));
    memcpy(ram+addr,src,len);
    if(scenario==25 && copies)S->req[3]=65535;
    copies++;
}
void make(W i,W o,W z){
    Entry *e=meta+i;e->file=3;
    e->off[0]=(B)(o>>16);e->off[1]=(B)(o>>8);e->off[2]=(B)o;
    e->size[0]=(B)(z>>8);e->size[1]=(B)z;
}
void run(H c,H k,W x,W y,W h,W z){
    W i,st[12]={0},result,cur;
    MvcAudioDisc disc={sk,rd};
    primary=c;secondary=k;m=h;n=z;left=x;right=y;
    beg=(x<y?x:y)&~2047UL;
    end=x<y?y+z:x+h;part=(end-beg+2047)/2048;
    memset((void*)&shared,0,sizeof shared);memset(cache_ent,0,sizeof cache_ent);
    memset(ram,0xcd,sizeof ram);memset(buf,0,sizeof buf);
    for(i=0;i<8;i++)S->req[i]=65535;
    S->ready=1;S->req[0]=c;S->req[3]=k;S->req[4]=19;cache_base=800;cur=cache_next=(h+1)&~1UL;
    cache_bytes=60000;clip_count=647;bounce_bytes=20480;
    cache_ent[0].clip=c;cache_ent[0].addr=800;cache_ent[0].size=cur;
    st[5]=h;st[6]=x;make(c,x,h);make(k,y,z);
    policy=1;
    switch(scenario){
        case 1:policy=0;break;
        case 2:st[10]=1;break;
        case 3:S->req[1]=0;break;
        case 4:S->planned[k]=1;break;
        case 5:cache_bytes=cur+z-1;break;
        case 6:for(i=1;i<24;i++){cache_ent[i].addr=50000+4*i;cache_ent[i].size=2;}break;
        case 7:cache_ent[3].addr=800+cur;cache_ent[3].size=2;break;
        case 8:meta[k].file=4;break;
        case 9:bounce_bytes=2048*part-1;break;
        case 16:cache_bytes=cur+((z+1)&~1UL);break;
        case 17:make(k,y+1,z);break;
        case 18:S->loading=1;break;
        case 19:clip_count=k;break;
        case 20:S->addr[k]=100;break;
        case 21:cache_ent[2].clip=k;cache_ent[2].addr=50000;cache_ent[2].size=2;break;
        case 22:st[3]=8;break;
        case 23:S->req[3]=65535;S->req[4]=65535;break;
        case 24:S->done++;break;
        case 25:break;
        case 26:S->req[3]=c;break;
        case 27:st[5]++;break;
        case 28:st[6]++;break;
        case 29:S->ready=0;break;
        case 30:S->req[0]=65535;break;
        case 31:cache_next++;cur++;break;
        case 32:st[3]=7;S->req[7]=c;break;
        case 33:make(k,y,0);break;
        case 34:S->req[3]=65535;S->req[4]=65535;S->req[7]=k;break;
        case 35:S->req[3]=65535;S->req[4]=65535;S->req[1]=k;break;
    }
    copies=0;
    seekpos=~0u;
    mvc_audio_stats.reads=mvc_audio_stats.cache_loads=0;
    result=together(&disc,c,800,st);
    if(scenario==0||scenario==15||scenario==16||scenario==34||scenario==35){
        assert(result==part && copies==2 && S->addr[k]==800+cur && cache_next==cur+((z+1)&~1UL));
        assert(memcmp(ram+800+cur,data+y,z)==0);
    }else{
        assert(cache_next==cur && S->addr[k]==(scenario==20?100:0));
        if(scenario>=12 && scenario<=14)assert(copies==1 && result==part);
        else if(scenario==25)assert(copies==2 && result==part);
        else assert(!result && !copies);
    }
    assert(mvc_audio_stats.cache_loads==(result && scenario!=25 && (scenario<12 || scenario>14)));
    assert(mvc_audio_stats.reads==(result!=0 || scenario==11));
    assert((seekpos==beg)==(result!=0 || scenario==10 || scenario==11));
    if(result && mvc_audio_stats.cache_loads) {
        assert(cache_ent[1].clip==k && cache_ent[1].addr==800+cur);
        assert(cache_ent[1].size==((z+1)&~1UL));
    }
    if(result)assert(memcmp(ram+800,data+x,h)==0);
}
int main(void){
    W i;
    for(i=0;i<sizeof data;i++)data[i]=(i*13+i/127)&255;
    for(scenario=0;scenario<=35;scenario++){
        run(123,41,16098,10240,5885,5857);
        run(616,618,51176,47692,3884,3483);
        run(207,608,39250,45378,6128,3597);
        run(175,622,32566,37466,4900,7412);
    }
    puts("144 cases passed");
    return 0;
}
