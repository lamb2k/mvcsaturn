/* Bench only, Trial 4 synchronous demand reader. See README for calling convention. */
#ifdef PAIR_HOST
#include <stdint.h>
typedef uint32_t W;
#else
#include "mvc_audio.h"
typedef unsigned long W;
#endif
typedef unsigned short H;
typedef unsigned char B;
typedef struct { H clip; W addr,size; } Slot;
typedef struct { B file,off[3],size[2],rest[4]; } Entry;
typedef struct { W seq,done,loading,tab,ready; B roster[4]; W mw,mr; H mus[8],req[8]; W addr[648]; H busy[648]; B planned[648]; } Share;
typedef char checksizeof[sizeof(Share)==4600 && sizeof(Slot)==12 && sizeof(Entry)==10?1:-1];
extern W cache_next,cache_base,cache_bytes,bounce_bytes,clip_count;
extern B *bounce;
extern const Entry *clip_table;
extern Slot cache_ent[];
extern void scsp_copy(W,const B*,W);
#ifdef PAIR_HOST
static volatile Share shared;
#define S (&shared)
extern W policy;
#else
extern volatile const W policy;
#define S ((volatile Share*)0x22497d58UL)
#endif
/* After opening the primary file, look only at the next pending request.
 * Leave both queue entries to the original code. The primary always takes
 * its usual completion path. The second can be cancelled during the read. */
static W at(const Entry *e) { return ((W)e->off[0]<<16) | ((W)e->off[1]<<8) | e->off[2]; }
static W bytes(const Entry *e) { return ((W)e->size[0]<<8) | e->size[1]; }

static int pending(W c, W k, W pos, W other, W seq) {
    return S->ready && !S->loading && S->seq==seq && S->done==seq &&
           S->req[pos]==c && S->req[other]==k && !S->addr[k] && !S->planned[k];
}

W together(const MvcAudioDisc *d, W c, W dest, const W *stack) {
    W pos=stack[3], other, k, seq, i, slot=24;
    W left, right, m, n, low, high, sectors, next, addr, need;
    const Entry *a, *b;
    /* pos, samples, byte offset and resume count are the caller's original locals. */
    if (stack[10] || pos>=7 || c>=clip_count) return 0;
    for (other=pos+1; other<8 && S->req[other]==65535; other++) {}
    if (other==8) return 0;
    k=S->req[other];
    if (k>=clip_count || k==c) return 0;
    a=clip_table+c;
    b=clip_table+k;
    if (a->file!=b->file) return 0;
    left=at(a); right=at(b);
    m=bytes(a); n=bytes(b);
    if (!m || !n || stack[5]!=m || stack[6]!=left) return 0;
    if (left<right) {
        if (left+((m+1)&~1UL)!=right) return 0;
        low=left; high=right+n;
    } else {
        if (right+((n+1)&~1UL)!=left) return 0;
        low=right; high=left+m;
    }
    low &= ~2047UL;
    sectors=(high-low+2047)>>11;
    if (sectors>10 || (sectors<<11)>bounce_bytes) return 0;

    /* Never wrap the ring, evict a slot, or reuse a partially loaded clip. */
    next=cache_next;
    need=(n+1)&~1UL;
    addr=cache_base+next;
    if (next>cache_bytes || need>cache_bytes-next || dest+((m+1)&~1UL)!=addr) return 0;
    for (i=0; i<24; i++) {
        const Slot *p=cache_ent+i;
        if (!p->size) {
            if (slot==24) slot=i;
        } else if (p->clip==k || (p->addr<addr+need && p->addr+p->size>addr)) {
            return 0;
        }
    }
    seq=S->seq;
    if (slot==24 || !pending(c,k,pos,other,seq) || !policy) return 0;
    if (d->seek(low>>11)<0) return 0;
    mvc_audio_stats.reads++;
    if (d->read(bounce,sectors)<(long)(high-low)) return 0;
    scsp_copy(dest,bounce+(left-low),m);
    if (!pending(c,k,pos,other,seq)) return sectors;
    scsp_copy(addr,bounce+(right-low),n);
    if (pending(c,k,pos,other,seq)) {
        cache_ent[slot].clip=k;
        cache_ent[slot].addr=addr;
        cache_ent[slot].size=need;
        cache_next=next+need;
#ifdef _MSC_VER
        _ReadWriteBarrier();
#else
        __asm__ volatile("":::"memory");
#endif
        S->addr[k]=addr;
        mvc_audio_stats.cache_loads++;
    }
    return sectors;
}
