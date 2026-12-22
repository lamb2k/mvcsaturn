/* HOST MVC2250. Pass a ready MVC2248 snd-6183.bin after validating its
 * table, slot addresses and PCM against the ISO. No game data in source.
 * Use the actual planner and slave service with the original bounce size.
 * Keep VB still so the host never accesses the console's CD registers. */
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
#define MVC_AUDIO_COMPACT 2
#define MVC_AUDIO_STREAM
#define MVC_AUDIO_NW
#define SAT_SOUND
#include "mvc_audio.c"

u8 sat_snd_plan8 = 15;
static u8 captured[64 + 640*7], sound[SCSP_RAM_BYTES], buffer[MVC_AUDIO_BOUNCE];
static const u8 team[4] = {18,24,20,14};
static unsigned reads, offset, limit, fail_read;

static long begin_file(const char *name)
{
    unsigned i;
    char expected[16];
    for (i = 0; i < nplan; i++) {
        file_name(expected,plan[i].file);
        if (!strcmp(expected,name)) {
            offset = 0;
            limit = plan[i].prefix;
            return (long)limit;
        }
    }
    assert(0);
    return -1;
}

static long read_file(void *dest, long sectors)
{
    unsigned bytes = (unsigned)sectors*2048u;
    assert(bytes && bytes <= sizeof buffer && offset < limit);
    if (bytes > limit-offset) bytes = limit-offset;
    ++reads;
    if (fail_read) return -1;
    memcpy(dest,sound + plan[plan_cur].region + offset,bytes);
    offset += bytes;
    return (long)bytes;
}
static long seek_file(long sector) { offset = (unsigned)sector*2048u; return 0; }
static void close_file(void) {}
static const MvcAudioDisc disc = {begin_file,read_file,seek_file,close_file,0,0,0,0};

static void finish(void)
{
    unsigned guard = 80;
    while (!mvc_audio_match_ready()) {
        assert(guard--);
        mvc_audio_service(&disc,MVC_SVC_DISC|MVC_SVC_IDLE);
    }
    assert(my_seq == S->match_done && plan_cur == nplan);
}

static void check_map(void)
{
    unsigned i,j,count = 0;
    assert(nplan == 5 && mvc_audio_stats.match_planned_bytes == 121366);
    for (i = 0; i < nplan; i++) {
        Plan *p = &plan[i];
        for (j = 0; j < p->taken; j++) {
            u32 c = be16(order_table+2*(p->first+j));
            assert(!S->clip_planned[c] && S->clip_addr[c] == be32(captured+64+4*c));
            memset(play,0,sizeof play);
            memset(channel,0,sizeof channel);
            SLOT(0,0) = 0;
            play[0].used = 1;
            play[0].clip = (u16)c;
            play[0].pitch = 28764;
            play[0].pan = PAN_CENTRE;
            run_plays();
            assert(!play[0].used && !req_pending() && channel[0].busy);
            assert((SLOT(0,0) & KEY_ON) && SLOT(0,6)==be16(cp(c)->samples));
            assert(((SLOT(0,0) & 7u) << 16 | SLOT(0,2)) == S->clip_addr[c]);
            channel_end(0);
            ++count;
        }
        for (j = p->region; j < p->region+p->prefix; j+=2)
            assert(test_ram[j/2] == be16(sound+j));
    }
    assert(count == 27);
}

int main(int argc, char **argv)
{
    FILE *fp;
    const u8 *tab = sound+TAB_OFF;
    u32 i;
    assert(argc == 2);
    fp = fopen(argv[1],"rb");
    assert(fp && fread(captured,1,sizeof captured,fp)==sizeof captured);
    assert(fread(sound,1,sizeof sound,fp)==sizeof sound);
    assert(fgetc(fp)==EOF && !ferror(fp));
    fclose(fp);
    assert(be32(captured)==2 && be32(captured+4)==2 && !be32(captured+8));
    assert(!memcmp(team,captured+20,4) && compact_ok(tab,30626));
    clip_count = be16(tab+6);
    file_count = be16(tab+10);
    key_table = (const Key *)(tab+32);
    clip_table = (const Clip *)(tab+be16(tab+16));
    file_table = (const File *)(clip_table+clip_count);
    order_table = (const u8 *)(file_table+file_count);
    char_map = order_table + 2*clip_count;
    S->tab_base = 0x25a78000;
    bound_s = 1;
    S->tab_ready = 1;
    bounce = buffer;
    bounce_bytes = sizeof buffer;
    S->match_done = my_seq = S->match_seq = mvc_audio_hot_g = 1;
    for (i = 0; i < MAX_REQ; i++) S->req[i] = NOCLIP;
    mvc_audio_match_begin(team);
    finish();
    check_map();
    for (i = 3; i <= 4; i++) {
        u32 before = mvc_audio_stats.match_bytes, calls = reads;
        u32 kept = mvc_audio_stats.match_kept;
        mvc_audio_match_begin(team);
        assert(!mvc_audio_match_ready() && S->match_seq==i && mvc_audio_hot_g==i);
        mvc_audio_service(&disc,0);
#if MVC_AUDIO_REUSE_MATCH
        assert(mvc_audio_match_ready() && S->match_done==i && reads==calls);
        assert(mvc_audio_stats.match_bytes==before && mvc_audio_stats.match_kept-kept==121366);
#else
        assert(!mvc_audio_match_ready() && S->match_loading);
        finish();
        assert(reads>calls && mvc_audio_stats.match_bytes-before==68118);
        assert(mvc_audio_stats.match_kept-kept==53248);
#endif
        check_map();
        printf("sequence %lu reads %lu bytes %lu\n",i,reads-calls,mvc_audio_stats.match_bytes-before);
    }
#if MVC_AUDIO_REUSE_MATCH
    {
        u8 changed[4] = {18,24,20,14};
        u32 j,k,c,next;
        mvc_audio_match_begin(team);
        next = S->match_seq;
        assert(can_keep_match(team,next));
#define REJECT(type, slot, value) do { type saved = (slot); (slot) = (value); \
            assert(!can_keep_match(team,next)); (slot) = saved; } while (0)
        for (j = 0; j < 4; ++j) {
            changed[j] ^= 2;
            assert(!can_keep_match(changed,next));
            changed[j] ^= 2;
        }
        REJECT(u32, S->tab_ready,0);
        REJECT(u32, S->tab_base,1);
        REJECT(u32, S->match_done,2);
        REJECT(u32, S->match_seq,next+1);
        REJECT(u32, S->match_loading,1);
        REJECT(u8, load_open,1);
        REJECT(u16, S->req[7],0);
        REJECT(u8, plan_cur,0);
        REJECT(u8, sat_snd_plan8,14);
        REJECT(u32, mvc_audio_old,1);
        for (j=0; j<nplan; ++j) {
            REJECT(u32, plan[j].pos,0);
            for (k=0; k<plan[j].taken; ++k) {
                c = be16(order_table+2*(plan[j].first+k));
                REJECT(u32, S->clip_addr[c],0);
                REJECT(u32, S->clip_addr[c],cache_base);
                REJECT(u8, S->clip_planned[c],1);
            }
        }
        cache_ent[0].clip = (u16)c;
        cache_ent[0].addr = cache_base;
        REJECT(u32, cache_ent[0].size,2);
        REJECT(u32, cache_base,RES_BASE);
        REJECT(u32, plan[1].region,RES_BASE);
        REJECT(u16, plan[1].taken,0);
        assert(can_keep_match(team,next));
        c = be16(order_table+2*plan[1].first);
        S->clip_addr[c] = 0;
        fail_read = 1;
        finish();
        assert(!S->clip_addr[c]);
        fail_read = 0;
        mvc_audio_match_begin(team);
        mvc_audio_service(&disc,0);
        assert(S->match_loading && !mvc_audio_match_ready());
        finish();
        check_map();
        changed[0] = 20;
        mvc_audio_match_begin(changed);
        mvc_audio_service(&disc,0);
        assert(S->match_loading && !mvc_audio_match_ready());
    }
#endif
    puts("PASS match sound");
    return 0;
}
