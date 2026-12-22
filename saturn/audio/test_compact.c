/* HOST. Pass the original table and its compact_table.py output. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef NDEBUG
#error Assertions required
#endif
#ifdef _MSC_VER
#define __attribute__(x)
#endif
#define MVC_AUDIO_TEST_DEMAND
#ifndef MVC_AUDIO_COMPACT
#define MVC_AUDIO_COMPACT 1
#endif
#include "mvc_audio.c"

static u8 data[TAB_BYTES], old[TAB_BYTES];
static unsigned load(const char *path, u8 *out)
{
    FILE *f = fopen(path, "rb");
    unsigned n;
    assert(f);
    n = (unsigned)fread(out, 1, TAB_BYTES, f);
    assert(fgetc(f) == EOF && !ferror(f));
    fclose(f);
    return n;
}
int main(int argc, char **argv)
{
    u32 i, j, n, m, pcm, pin;
    u8 mb[16] = {0}, roster[4] = {255,255,255,255};
    assert(argc == 3);
    m = load(argv[1], old);
    n = load(argv[2], data);
    assert(compact_ok(data,n) && !compact_ok(old,m));
    for (i = 0; i < n; i++) assert(!compact_ok(data,i));
    data[36] ^= 1;
    assert(!compact_ok(data,n));
    data[36] ^= 1;
    key_count = be16(data+4);
    clip_count = be16(data+6);
    key_table = (const Key *)(data+32);
    clip_table = (const Clip *)(data+be16(data+16));
    file_table = (const File *)(clip_table+clip_count);
    order_table = (const u8 *)(file_table+be16(data+10));
    char_map = order_table+2*clip_count;
    pin = be16(data+18); pcm = be16(data+24);
    assert(key_count == be16(old+4));
#if MVC_AUDIO_COMPACT == 2
    assert(sizeof(Clip) == 10);
    assert(m-32-24*key_count-16*clip_count == pcm-be16(data+16)-10*clip_count);
    assert(!memcmp(old+32+24*key_count+16*clip_count, file_table,
                   pcm-be16(data+16)-10*clip_count));
    for (i = 0; i < clip_count; i++) {
        const u8 *row = old+32+24*key_count+16*i;
        assert(clip_file(cp(i)) == be16(row));
        assert(be16(cp(i)->samples) == be16(row+2));
        assert(clip_offset(cp(i)) == be32(row+4));
        assert(clip_loop(cp(i)) == be16(row+8));
        assert(clip_flags(cp(i)) == be16(row+10));
        assert(be16(cp(i)->density) == be16(row+12));
    }
    {
        u8 *row = data+be16(data+16);
        u8 saved[10];
        memcpy(saved, row, 10);
        row[0] = 255;
        assert(!compact_ok(data, n));
        memcpy(row, saved, 10);
        row[3] |= 1;
        assert(!compact_ok(data, n));
        memcpy(row, saved, 10);
        memset(row+4, 0, 2);
        assert(!compact_ok(data, n));
        memcpy(row, saved, 10);
        memcpy(row+6, row+4, 2);
        assert(!compact_ok(data, n));
        memcpy(row, saved, 10);
        row[1] = 255;
        assert(!compact_ok(data, n));
        memcpy(row, saved, 10);
        assert(compact_ok(data, n));
    }
#else
    assert(m-32-24*key_count == pcm-be16(data+16));
    assert(!memcmp(old+32+24*key_count,clip_table,pcm-be16(data+16)));
#endif
    for (i = 0; i < key_count; i++) {
        const u8 *row = old+32+24*i;
        const Key *k = find_key(row[0],row[1]);
        assert(k && !memcmp(row,k,4));
        assert(!memcmp(row+4,data+be16(k->off),6*k->nseg));
        if (row[0] == 0 && row[1] && row[1] < 0x3a) continue;
        memset(play,0,sizeof(play));
        mb[0]=row[0]; mb[1]=row[1]; mb[7]=42;
        VB=100;
        dispatch(mb);
        for (j=0; j<k->nseg; j++) {
            const u8 *seg=row+4+j*6;
            assert(play[j].used && play[j].clip==be16(seg));
            assert(play[j].tl==seg[2] && play[j].due==100+seg[3]);
            assert(play[j].pitch==be16(seg+4) && play[j].prio==row[2] && play[j].pan==42);
        }
        assert(!play[j].used);
    }
    for (i=0; i<65; i++) {
        match_plan(roster);
        assert(S->clip_addr[pin]==TAB_OFF+pcm);
        if (be16(data+26))
            assert(S->clip_addr[be16(data+26)-1] == TAB_OFF+pcm+((be16(cp(pin)->samples)+1)&~1UL));
        assert(cache_base+cache_bytes<=TAB_OFF);
        /* A resident clip must reach the SCSP without a disc request,
           including when the same clip also belongs to the load plan. */
        for (j = 0; j < 2; j++) {
            u32 index, addr;
            const u8 *row;
            if (j && !be16(data+26)) break;
            index = j ? be16(data+26)-1 : pin;
            addr = S->clip_addr[index];
            row = old+32+24*key_count+16*index;
            memset(channel,0,sizeof(channel));
            memset(play,0,sizeof(play));
            play[0].used = 1;
            play[0].clip = (u16)index;
            play[0].due = VB;
            play[0].pitch = 28764;
            play[0].pan = PAN_CENTRE;
            run_plays();
            assert(!play[0].used && !req_pending());
            assert(channel[0].busy && (SLOT(0,0) & KEY_ON));
            assert(((SLOT(0,0) & 7u) << 16 | SLOT(0,2)) == addr);
            assert(SLOT(0,4) == be16(row+8) && SLOT(0,6) == be16(row+2));
            assert(!!(SLOT(0,0) & LOOP_NORMAL) == !!(be16(row+10) & 1));
            assert(addr + SLOT(0,6) <= TAB_OFF+n);
        }
        roster[0]=(u8)i;
    }
    puts("PASS compact command parity, truncations and plan resets");
    return 0;
}
