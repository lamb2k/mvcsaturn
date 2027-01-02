/* See mvc_audio.h and docs/notes/AUDIO.md, docs/notes/lanes/87-sound.md. Adapted from the AvP Saturn port, saturn/audio/sat_audio.c (owner's code): SCSP slot register setup, the CD input send on
 * slots 16/17 with the cache-invalidate rule, the 0x618000 mailbox hook, the CD block commands and the SMPC sound start.
 * Changed for MvC (lane sound): (slot, id) lookup in the MVA2 tables, up to 3 clips per command each with a start delay and its own pitch word and TL, a free slot first then the
 * lowest priority/oldest voice is stolen (voice > special > hit > UI), pan from the byte at word offset 0xe, no pan sweeps; the match's clips are read from the disc into SCSP RAM
 * (resident set by expected plays per byte of the four fighters' files and SND00), a clip that is not resident is read on demand into a ring cache and the command waits for it
 * (late), or is dropped when it would start more than STALE_FRAMES late (missing). The SH-2 drives the SCSP; its 68000 only spins on one instruction.
 * Lane sound 2026-11-20: the driver runs on both SH-2s. The master half (mailbox, voices) never touches the disc or the CD block; the slave half (match plan, disc reads, CD audio) is the only
 * code that does. The two share the block `snd_sh`, which both read and write only through its cache-through alias (S), so neither CPU's cache can hold a stale word of it. */
#include "mvc_audio.h"
#ifndef MVC_STR_GIVE
#define MVC_STR_GIVE 0
#endif

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned long u32;
typedef signed short s16;

#define SCSP_RAM_BYTES 0x80000UL
#ifdef MVC_AUDIO_TEST_DEMAND
static u16 test_ram[SCSP_RAM_BYTES / 2];
#define SCSP_RAM test_ram
#else
#define SCSP_RAM ((volatile u16 *)0x25A00000UL)
#endif
#ifdef MVC_AUDIO_TEST_DEMAND
static u16 test_slots[32][16];
#define SLOT(n, r) test_slots[(n)][(r) / 2]
#else
#define SLOT(n, r) (*(volatile u16 *)(0x25B00000UL + 0x20UL * (n) + (r)))
#endif
#define SCSP_MIXER (*(volatile u16 *)0x25B00400UL)
#define KEY_EXECUTE 0x1000u
#define KEY_ON 0x0800u
#define PCM8 0x0010u
#define LOOP_NORMAL 0x0020u
#define CD_HIRQ (*(volatile u16 *)0x25890008UL)
#define CD_CR1 (*(volatile u16 *)0x25890018UL)
#define CD_CR2 (*(volatile u16 *)0x2589001CUL)
#define CD_CR3 (*(volatile u16 *)0x25890020UL)
#define CD_CR4 (*(volatile u16 *)0x25890024UL)
#define HIRQ_CMOK 0x0001u
#define CD_STATUS_PLAY 3u
#define SMPC_COM (*(volatile u8 *)0x2010001FUL)
#define SMPC_SF (*(volatile u8 *)0x20100063UL)
#define SMPC_SNDON 0x06u
#define SMPC_SNDOFF 0x07u
#define RES_BASE 0x20UL                   /* clips from here; the 68000 spin code sits below */
#define TAB_OFF 0x78000UL                 /* the sound table (SNDTAB.BIN, 29 KB) lives in the top 32 KB of SCSP RAM: no cart pages, no main RAM (lane sound, coordinator 2026-11-20) */
#define TAB_BYTES 0x8000UL
#define CACHE_BYTES0 0x8000UL             /* ring for clips read on demand, below the table: at least this much (lane sound3: the ring takes all the room the match plan leaves, see match_plan) */
#define CACHE_BASE0 (TAB_OFF - CACHE_BYTES0)
#ifndef MVC_PLAN_MAX_KB
#define MVC_PLAN_MAX_KB 120UL              /* lane sound3: the match plan (shared file included) reads at most this much before and in the fight start hold; clips below the density cut come on demand. Reading in the fight costs the slave's pictures (2 sectors a step block it about 60 percent of 4 vblanks) */
#endif
#ifdef SAT_SOUND
extern unsigned char sat_snd_plan8;         /* rt.c: the plan cap in units of 8 KB, a run time byte for lab arms (poke an exact byte) */
#define PLAN_MAX_BYTES ((unsigned long)sat_snd_plan8 * 8192UL)
#else
#define PLAN_MAX_BYTES (MVC_PLAN_MAX_KB * 1024UL)
#endif
#ifndef MVC_UI_BYTES
#define MVC_UI_BYTES 0UL                  /* the menu sounds (class 0 ids 30-39) at the head of SND00: always resident, on top of the plan's own bytes */
#endif
#define MVC_PLAN_UI (MVC_NK_BYTES ? 0UL + MVC_NK_BYTES : MVC_UI_BYTES)       /* with MVC_NK_BYTES the sounds at the heads of the files (density 0xfffe and up) are outside the budget, to the byte: no other clip leaves a plan */
#define BOOT_BYTES (98304UL + (MVC_NK_BYTES ? 0UL : MVC_UI_BYTES))                /* the plan before any fighter is known */
#define SLACK_BYTES 4096UL                /* a sector read can run past the end of its region by up to 2 KB: the plan leaves room */
#define SFX_SLOTS 16                      /* slots 0..15; 16 and 17 are the CD input */
#define HANDSHAKE_ADDR 0x61801fUL
#define PAN_CENTRE 0x10u
#define PENDING_MAX 8
#ifndef MVC_LOOP_FADE
#define MVC_LOOP_FADE 0
#endif
#define MAX_PLAYS 16
#ifndef MVC_MUS07
#define MVC_MUS07 0                       /* 1: control ff 07 stops the music */
#endif
#define NK_CLIP 607u                      /* clips from here on belong to the fighter sounds added on 22 Dec */
#ifndef MVC_NK_BYTES
#define MVC_NK_BYTES 0UL                  /* the fighter sounds added on 22 Dec: bytes a match's load may be longer; density 0xfffe and up (the menu sounds) is then outside the budget */
#endif
#define MAX_CLIPS (MVC_NK_BYTES ? 648 : 640)
#define MAX_PLAN 5
#define MAX_REQ 8
#define CACHE_SLOTS 24
#define STALE_FRAMES 90u                  /* a sound that would start more than this late is dropped (and counted) */
#define STEP_SECTORS 10u                  /* match load: sectors per service call outside a fight (16 KB) */
#define STEP_FIGHT 2u                     /* in a fight (4 KB): a disc request of the master waits for at most one of these */
#define CD_FRAMES_PER_SECOND 75u
#define FRAMES_PER_SECOND 60u
#define FIGHT_STEP_GAP 4u                 /* in a fight at most one disc step in this many vblanks: the slave's pictures keep their time */
#define RESUME_DELAY 6u                   /* frames after the last disc operation before the music is resumed (reads come in clusters) */
#define MB_CLASS 0
#define MB_ID 1
#define MB_PAN 7                          /* word offset 0xe / 2 */
#define NOCLIP 0xffffu
#define MUS_STOP 0x105u
#define MUS_STOP_ALL 0x100u
#ifdef MVC_NO_CD_RESUME
#define MVC_CD_RESUME_OFF 1
#else
#define MVC_CD_RESUME_OFF 0
#endif

typedef struct Seg { u8 clip[2], tl, delay, pitch[2]; } Seg;
#if MVC_AUDIO_COMPACT
typedef struct Key { u8 slot, id, prio, nseg, off[2]; } Key;
#else
typedef struct Key { u8 slot, id, prio, nseg; Seg seg[3]; u8 pad[2]; } Key;                              /* 24 bytes */
#endif
#if MVC_AUDIO_COMPACT == 2
typedef struct Clip { u8 file, offset[3], samples[2], loop_start[2], density[2]; } Clip;
#define TABLE_MAGIC 0x4d564134UL
#define packed_samples(p,pos,i) be16(((const Clip *)((p)+(pos)))[i].samples)
#else
#define TABLE_MAGIC 0x4d564133UL
#define packed_samples(p,pos,i) be16((p)+(pos)+16*(i)+2)
typedef struct Clip { u8 file[2], samples[2], offset[4], loop_start[2], flags[2], density[2], rate[2]; } Clip;   /* 16 bytes */
#endif
typedef struct File { char name[8]; u8 first[2], count[2], bytes[4]; } File;                               /* 16 bytes */
typedef struct Music { u8 id, intro_track, loop_track, flags, intro_cd_frames[2], pad[10]; } Music;        /* 16 bytes */
typedef struct Channel { u32 frames_left, age; u8 prio, busy, looping; } Channel;
typedef struct Play { u32 due, born; u16 clip, pitch; u8 tl, prio, pan, used; } Play;
typedef struct Plan { u16 file, first, count, taken, marked; u32 prefix, region, pos; } Plan;
typedef struct CacheEnt { u16 clip; u32 addr, size; } CacheEnt;

/* The block both CPUs use. Every access goes through S (the cache-through alias). Single writer for each field except req, which the master fills and the slave empties. */
typedef struct Shared {
    u32 match_seq, match_done;            /* master posts, slave answers with the same number when its plan is made and loaded */
    u32 match_loading;                    /* slave: clips of the match still to read */
    u32 tab_base, tab_ready;              /* slave: the table is in SCSP RAM at tab_base and can be read */
    u8 roster[4];
    u32 mus_w, mus_r;                     /* music command ring: master writes mus[mus_w], slave reads mus[mus_r] */
    u16 mus[8];
    u16 req[MAX_REQ];                     /* clips the master wants read now (NOCLIP free) */
    u32 clip_addr[MAX_CLIPS];             /* slave: SCSP byte address of a clip whose bytes are in SCSP RAM, 0 = not there */
    u16 clip_busy[MAX_CLIPS];             /* master: frame (mod 65536) until which a started voice may still read the clip */
    u8 clip_planned[MAX_CLIPS];           /* slave: in the match plan and still being loaded: wait, do not read it again */
} Shared;
Shared snd_sh __attribute__((section(".data")));
#ifdef MVC_AUDIO_TEST_DEMAND
#define S (&snd_sh)
#define U(x) (x)
#else
#define S ((volatile Shared *)((u32)&snd_sh | 0x20000000UL))
#define U(x) (*(volatile u32 *)((u32)&(x) | 0x20000000UL))
#endif
/* Lane sound3: what the slave polls lives in HIGH RAM (the block above is in the cart: 38 to 41 percent of the slave's instructions were cart reads of it, lane sound2 88). All three words are in .bss, single writer, read by the other CPU through the cache-through alias.
   mvc_audio_vb: real vblanks seen (master, in the interrupt); this is the driver's clock. mvc_audio_hot_i / _g: bumped by the master when it queues work for the slave (the interrupt: music command, clip request; the game: new fighters), so the slave
   needs to look only when the sum changes. mvc_audio_more: the slave's own flag, 1 while it has work of its own that goes on without a master event (table, match load, a request, music): then once a vblank. With 0 and no event the slave never calls the service. */
volatile u32 mvc_audio_vb, mvc_audio_hot_i, mvc_audio_hot_g;
u32 mvc_audio_more;                                              /* .bss (high RAM), set to 1 by mvc_audio_init */
volatile u32 mvc_audio_old;                                      /* A/B knob (poke non-zero): the lane sound2 behaviour of the match load: no reuse of the boot plan's first file, steps only when the slave's loads are all done (sat_gfx.c) */
#define VB U(mvc_audio_vb)

static const Key *key_table;
static const Clip *clip_table;
static const File *file_table;
static const u8 *order_table, *char_map;
static const Music *music_table;
static u32 key_count, clip_count, file_count, music_count;
static u8 bound_m, bound_s;                  /* each CPU binds the table pointers itself (they are plain statics, the same values from either) */
static u8 *bounce; static u32 bounce_bytes;
/* master only */
static Channel channel[SFX_SLOTS];
static Play play[MAX_PLAYS];
static u32 age_clock;
static u8 mailbox[16];
static u8 pending[PENDING_MAX][16];
static volatile u32 pend_w, pend_r;
/* slave only */
static Plan plan[MAX_PLAN];
static u8 nplan, plan_cur, load_open;
static u32 match_t0, cache_next, my_seq, last_frame, last_disc_frame, gap_run, last_step_frame;
static CacheEnt cache_ent[CACHE_SLOTS];
static u32 cache_base = CACHE_BASE0, cache_bytes = CACHE_BYTES0;
static u8 cache_rr;
static u8 cd_want, cd_level_now = 0xff;
static u32 cd_cur_fad, last_music, idle_frames, cd_cmd_frame;
static u8 cd_track, cd_rep, cd_next, cd_next_rep, cd_resumed, cd_audio, music_want, cd_status_now, busy_now;
static u16 cd_cmd[4];
static u32 fade_level = 0xffffUL;
volatile MvcAudioStats mvc_audio_stats;
volatile u32 mvc_audio_status;
volatile u32 mvc_audio_policy = 1;
volatile unsigned char mvc_audio_music_block;   /* set by the runtime every frame: 1 while the VS card is up and during a fight (the match's loads and the fight): no CD music then (lane sound3: with music playing every slave file read had to pause it, kw fight start hold 177 frames against 27 with none) */
#ifdef MVC_AUDIO_DLOG_N
/* lane music (102, diagnostic image): every disc session of the slave (the loader's open ... close, the driver's own steps): vblank at begin (bit 31: CD music was playing and got paused), vblank at end. 8 bytes a session. Read by tools/ymir (symbol mvc_audio_dlog). */
volatile u32 mvc_audio_dlog[MVC_AUDIO_DLOG_N][2] __attribute__((section(".lwbss")));     /* low RAM: Ymir reads it (the cart is not readable by the harness) */
volatile u32 mvc_audio_dlog_n __attribute__((section(".lwbss")));
volatile u32 mvc_audio_gmode __attribute__((section(".lwbss")));   /* game mode (word 0xff4105), set by the runtime each frame: only sessions of the fight start hold and the fight (8 and up) are logged */
static u32 dlog_open_i = 0xffffffffu;
volatile u32 mvc_audio_glog[MVC_AUDIO_DLOG_N / 4][2] __attribute__((section(".lwbss")));     /* every gap of the CD music that ended: vblank when the music played again, gap frames (as counted by slave_frame) */
volatile u32 mvc_audio_glog_n __attribute__((section(".lwbss")));
#endif
volatile unsigned char mvc_audio_nomusic;      /* lab byte (poke 1): every music command is dropped, as policy bit 0 clear (policy is a u32, a one byte poke cannot clear its low bit) */
#if MVC_AUDIO_LOG_N
volatile MvcAudioLog mvc_audio_log[MVC_AUDIO_LOG_N] __attribute__((section(".data")));
#endif
volatile u32 mvc_audio_log_count;
volatile u32 mvc_audio_gframe;                 /* the game's own frame counter (word 0xff448a), written by the runtime before mvc_audio_frame: only the diagnostic log reads it */
#if MVC_AUDIO_LOG_N
volatile u32 mvc_audio_cmd[MVC_AUDIO_LOG_N] __attribute__((section(".data")));   /* every command the game sent: game frame << 16 | class << 8 | id */
volatile u32 mvc_audio_cmd_count;
#endif

static u32 be32(const u8 *p) { return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3]; }
static u32 be16(const u8 *p) { return ((u32)p[0] << 8) | p[1]; }
#if MVC_AUDIO_COMPACT == 2
#define clip_file(c) ((c)->file)
#define clip_flags(c) ((c)->loop_start[0] >> 7)
#define clip_loop(c) (be16((c)->loop_start) & 0x7fffu)
static u32 clip_offset(const Clip *c) { return ((u32)c->offset[0] << 16) | be16(c->offset+1); }
#else
#define clip_file(c) be16((c)->file)
#define clip_flags(c) be16((c)->flags)
#define clip_loop(c) be16((c)->loop_start)
#define clip_offset(c) be32((c)->offset)
#endif
static const Clip *cp(u32 c) { return &clip_table[c]; }
#if MVC_AUDIO_COMPACT
/* Validate the selected format before publishing tab_ready. */
static int compact_ok(const u8 *p, u32 bytes)
{
    u32 i, nk, nc, pos, pcm, pin, size;
    if (bytes < 32 || bytes > TAB_BYTES || be32(p) != TABLE_MAGIC) return 0;
    nk = be16(p+4); nc = be16(p+6); pin = be16(p+18); pcm = be16(p+24);
    pos = 32 + nk * sizeof(Key);
    if (pos > bytes || pin >= nc || nc > MAX_CLIPS || be16(p+12) != nc) return 0;
    for (i = 0; i < nk; i++) {
        const Key *k = (const Key *)(p+32) + i;
        u32 j;
        if (!k->nseg || k->nseg > 3 || be16(k->off) != pos) return 0;
        for (j = 0; j < k->nseg; j++, pos += sizeof(Seg))
            if (pos + sizeof(Seg) > bytes || be16(p+pos) >= nc) return 0;
    }
    if (pos != be16(p+16) || pcm >= bytes ||
        pcm != pos + (sizeof(Clip)+2)*nc + 16*(be16(p+8)+be16(p+10)) + 64) return 0;
#if MVC_AUDIO_COMPACT == 2
    for (i = 0; i < nc; i++) {
        const Clip *c = (const Clip *)(p+pos) + i;
        u32 samples = be16(c->samples), off = clip_offset(c);
        if (c->file >= be16(p+10) || !samples || (off & 1) ||
            clip_loop(c) >= samples ||
            off + samples > be32(p+pos+sizeof(Clip)*nc+16*c->file+12)) return 0;
    }
#endif
    size = packed_samples(p,pos,pin);
    if (!size) return 0;
    pcm += (size+1)&~1UL;
    if (be16(p+26)) {
        u32 second = be16(p+26)-1;
        if (second >= nc || second == pin) return 0;
        size = packed_samples(p,pos,second);
        if (!size) return 0;
        pcm += (size+1)&~1UL;
    }
    return pcm == bytes;
}
#endif
static int tab_bind(void)                    /* 1 when the table is readable and bound for this CPU */
{
    const u8 *p = (const u8 *)S->tab_base;
    if (!S->tab_ready) return 0;
    key_count = be16(p + 4); clip_count = be16(p + 6); music_count = be16(p + 8); file_count = be16(p + 10);
    key_table = (const Key *)(p + 32);
#if MVC_AUDIO_COMPACT
    clip_table = (const Clip *)(p + be16(p+16));
#else
    clip_table = (const Clip *)(key_table + key_count);
#endif
    file_table = (const File *)(clip_table + clip_count);
    order_table = (const u8 *)(file_table + file_count);
    char_map = order_table + 2UL * be16(p + 12);
    music_table = (const Music *)(char_map + 64);
    return 1;
}
#ifndef MVC_BUSY_FIX
#define MVC_BUSY_FIX 0                     /* 1: the cure of the stuck sound reading (23 Dec) */
#endif
#if MVC_BUSY_FIX
#define BUSY_MAX 2048u                      /* fields: longer than any sound (1,436) */
/* The end lies 1..BUSY_MAX fields ahead. (s16)(end - now) > 0 took a clip that was read and never started (end 0) for a playing one from vblank 0x8000 to 0xffff: its place in the ring was refused for the rest of the fight, and the music's file closed on every call. */
static int clip_playing(u32 c) { return (u16)(S->clip_busy[c] - (u16)VB - 1u) < BUSY_MAX; }
#else
static int clip_playing(u32 c) { return (s16)(S->clip_busy[c] - (u16)VB) > 0; }
#endif

/* ======================================================================== slave: CD audio (as AvP, with the MvC track table) */
static void cd_command(unsigned cr1, unsigned cr2, unsigned cr3, unsigned cr4)
{
    cd_cmd[0] = (u16)cr1; cd_cmd[1] = (u16)cr2; cd_cmd[2] = (u16)cr3; cd_cmd[3] = (u16)cr4;
    cd_want = 1;
}
/* Play Disc as AvP sends it (track and index in CR2, end track and index 99 in CR4, CR3 high byte the repeat count 0x0f = for ever) */
static void cd_play_track(unsigned track, int repeat)
{
    cd_command(0x1000u, track << 8 | 1u, repeat ? 0x0f00u : 0u, track << 8 | 99u);
    cd_audio = 1; cd_resumed = 0; cd_cmd_frame = VB;
}
/* After a data read the position of the audio is the one the slave last saw while the music played: start at that FAD (bit 7 of the CR1 low byte: the start is a frame address), run to the end of the track once;
   when the range ends the track that follows (or the loop track again, from its start, repeating) starts fresh. Looping a resumed range would loop from the resume point. */
static void cd_resume_play(void)
{
    cd_command(0x1080u | ((cd_cur_fad >> 16) & 0x7fu), cd_cur_fad & 0xffffu, 0u, (unsigned)cd_track << 8 | 99u);
    cd_audio = 1; cd_resumed = 1; cd_cmd_frame = VB;
}
static void cd_pause_cmd(void) { cd_command(0x11ffu, 0xffffu, 0, 0); }
static void cd_service(void)
{
    if (!cd_want || !(CD_HIRQ & HIRQ_CMOK)) return;   /* never wait: a busy CD block gets the command next call */
    CD_HIRQ = (u16)~HIRQ_CMOK;
    CD_CR1 = cd_cmd[0]; CD_CR2 = cd_cmd[1]; CD_CR3 = cd_cmd[2]; CD_CR4 = cd_cmd[3];
    cd_want = 0;
    mvc_audio_stats.cd_sent++; mvc_audio_stats.cd_last_sent = cd_cmd[0];
}
static void cd_level(unsigned level)
{
    if (level == cd_level_now) return;
    cd_level_now = (u8)level;
    SLOT(16, 0x16) = (u16)(level << 5 | 0x1fu);       /* the CD's left input, hard left */
    SLOT(17, 0x16) = (u16)(level << 5 | 0x0fu);       /* right input, hard right */
}
/* A music command: remember what is wanted. The drive is started later, by slave_frame, when the slave has had no disc work for a few frames (the one head is shared with every data read). */
#ifdef MVC_AUDIO_STREAM
volatile u32 mvc_audio_sstat[32] __attribute__((section(".lwbss")));   /* low RAM: the harness reads it. 0 state, 1 starts, 2 steps, 3 sectors, 4 opens, 5 loops, 6 underrun events, 7 underrun calls, 8 min margin (signed, samples), 9 refills later than 8 vblanks, 10 CA last, 11 CA units seen, 12 wtot, 13 rpos by clock, 14 spare, 15 prefill vblanks, 16 stops, 17 header errors, 18 open failures, 19 longest wait for a refill (vblanks), 20 last read result, 21 key ons, 22 id, 23 spare */
static int str_known(unsigned id);
#ifndef MVC_STR_JINGLE
#define MVC_STR_JINGLE 0                   /* 1: two short pieces come as a stream too: 03 (HERE COMES A NEW CHALLENGER, in a fight) and 05 (the win quote). Their files MUS03.BIN and MUS05.BIN end in a loop of silence */
#endif
#if MVC_STR_JINGLE
#define JINGLE(id) ((id) == 3u || (id) == 5u)
#if MVC_STR_JINGLE >= 4      /* str_id holds only what str_known took: 0, 3, 5 or 9 and more */
#define JINGLES (str_id < 9u)            /* where str_id is not 0 */
#define JINGLES0 ((u8)(str_id - 1u) < 8u)
#else
#define JINGLES JINGLE(str_id)
#define JINGLES0 JINGLE(str_id)
#endif
volatile u8 mvc_audio_pri;                 /* slave: 1 while such a piece is asked for and not yet heard: the slave's own loads may let it go first (with a time limit of their own) */
#else
#define JINGLE(id) 0
#define JINGLES 0
#define JINGLES0 0
#endif
static u8 str_id, str_on;
static void str_stop(void);
#endif
static int music_start(unsigned id)
{
    u32 i;
#ifdef MVC_AUDIO_STREAM
    mvc_audio_sstat[26 + (mvc_audio_sstat[25]++ & 3u)] = id | ((u32)mvc_audio_music_block << 8) | (str_known(id) << 12);     /* diagnostic: the last four music commands that reached the slave: id, music block, known */
    if (mvc_audio_music_block == 2u || (JINGLE(id) && !mvc_audio_music_block)) {                 /* in a fight (lane music2): the stage music is streamed, nothing else plays */
        if (!mvc_audio_nomusic && str_known(id)) { if (str_on || str_id) str_stop(); str_id = (u8)id; mvc_audio_stats.music_started++; }
        else mvc_audio_stats.music_dropped++;
        return 1;
    }
#endif
    if (mvc_audio_nomusic || mvc_audio_music_block || !(mvc_audio_policy & 1u)) { mvc_audio_stats.music_dropped++; return 1; }
    for (i = 0; i < music_count; i++) {
        const Music *m = &music_table[i];
        if (m->id != id) continue;
        last_music = id; music_want = 1; cd_resumed = 0; cd_cur_fad = 0;
        if (m->intro_track) { cd_track = m->intro_track; cd_rep = 0; cd_next = m->loop_track; cd_next_rep = (m->flags & 1) != 0; }
        else { cd_track = m->loop_track; cd_rep = (m->flags & 1) != 0; cd_next = 0; cd_next_rep = 0; }
        cd_audio = 0; idle_frames = 0;
        mvc_audio_stats.music_started++;
        return 1;
    }
    return 0;
}
static void music_stop(void)
{
    music_want = 0; last_music = 0;
#ifdef MVC_AUDIO_STREAM
    str_stop();
#endif
    if (cd_audio) { cd_pause_cmd(); cd_audio = 0; }
}
/* Before any data read of the slave (this driver's own and the others'): the music is paused, and the pause is confirmed (status PAUSE) before the read opens its file. Bounded wait, counted. */
void mvc_audio_disc_begin(void)
{
    u32 n;
    busy_now = 1; idle_frames = 0;
#ifdef MVC_AUDIO_DLOG_N
    if (dlog_open_i == 0xffffffffu && mvc_audio_gmode >= 8u && mvc_audio_dlog_n < MVC_AUDIO_DLOG_N) { dlog_open_i = mvc_audio_dlog_n++; mvc_audio_dlog[dlog_open_i][0] = VB | (cd_audio ? 0x80000000UL : 0); mvc_audio_dlog[dlog_open_i][1] = 0; }
#endif
    if (!cd_audio) return;
    cd_pause_cmd(); cd_audio = 0; mvc_audio_stats.cd_pauses++;
    for (n = 0; n < 20000UL; n++) {
        cd_service();
        if (!cd_want && n > 50) {
            unsigned st = (CD_CR1 >> 8) & 0xfu;
            cd_status_now = (u8)st;
            if (st != CD_STATUS_PLAY) break;               /* the head left the audio (PAUSE, or SEEK on the way to the pause position; GFS's own command takes it from there) */
        }
    }
    if (n >= 20000UL) mvc_audio_stats.cd_pause_timeouts++;
}
void mvc_audio_disc_end(void)
{
    busy_now = 1; idle_frames = 0; last_disc_frame = VB;
#ifdef MVC_AUDIO_DLOG_N
    if (dlog_open_i != 0xffffffffu) { mvc_audio_dlog[dlog_open_i][1] = VB; dlog_open_i = 0xffffffffu; }
#endif
}

/* ======================================================================== master: SCSP voices */
static unsigned scsp_pan(unsigned pan)
{
    if (pan < PAN_CENTRE) { pan = PAN_CENTRE - pan; return 0x10u | (pan > 15 ? 15 : pan); }
    pan -= PAN_CENTRE;
    return pan > 15 ? 15 : pan;
}
static void channel_end(int n)
{
    SLOT(n, 0) = (u16)((SLOT(n, 0) & ~KEY_ON) | KEY_EXECUTE);
    channel[n].prio = 0; channel[n].busy = 0; channel[n].frames_left = 0;
}
static u32 pitch_hz(u32 word)                 /* SCSP pitch word (OCT signed 4 bits, FNS 10 bits) to Hz */
{
    int oct = (int)((word >> 11) & 0xfu);
    u32 hz = 44100UL * (1024UL + (word & 0x3ffu)) / 1024UL;
    if (oct >= 8) oct -= 16;
    return oct >= 0 ? hz << oct : hz >> -oct;
}
/* A free slot first; else the lowest priority below or equal to the new one, oldest among them. Returns -1 when every slot outranks the request. */
static int take_slot(unsigned prio)
{
    int n, best = -1;
    for (n = 0; n < SFX_SLOTS; n++) if (!channel[n].busy) return n;
    for (n = 0; n < SFX_SLOTS; n++) {
        if (channel[n].prio > prio) continue;
        if (best < 0 || channel[n].prio < channel[best].prio || (channel[n].prio == channel[best].prio && channel[n].age < channel[best].age)) best = n;
    }
    return best;
}
/* A looping clip is a note: the arcade's sound program lowers its volume step by step and then ends it (measured in MAME, one entry a command); the loop alone sounds for ever. The table's TL byte of such a sound is the number of its
   entry (1 and up): fields, TL - 49, share of 65536 lost a field. The entries stand in the unused bytes 8..15 of the music entries: the table keeps its size. This driver needs that table and the table this driver. */
#if MVC_LOOP_FADE
#define FADE_MAX 205u                                /* the longest note; the clip's memory is kept that long */
#define FADE(i) ((const u8 *)music_table + 4u * (i))   /* i & 3 is 2 or 3 */
__attribute__((noinline, section(".text.step_demand"))) static int voice_fade(int n, Channel *c)      /* 1: the note is over */
{
    const u8 *e = FADE((u32)c->looping); u32 t = FADE_MAX - c->frames_left--, a = e[1], v = t * *(const u16 *)(e + 2);
    v = v > 0xfbffu ? 0x400u : 0xffffu - v;
    for (; v < 0x100000u; v += v) a += 16u;              /* 6 dB are 16 steps of TL; the entry's TL byte is 49 lower than the sound's */
    SLOT(n, 0x0c) = (u8)(a - (v >> 16));
    return t + 1u >= *e;
}
#endif
static void start_voice(const Play *p)
{
    const Clip *c = &clip_table[p->clip];
    u32 samples = be16(c->samples), addr = S->clip_addr[p->clip], frames, hz = pitch_hz(p->pitch), flags = clip_flags(c);
    int loop = (flags & 1) != 0, n = take_slot(p->prio);
    if (n < 0) return;
    if (hz < 1000UL) hz = 1000UL;
    frames = samples * FRAMES_PER_SECOND / hz + 2;
#if MVC_LOOP_FADE
    if (loop) { loop = p->tl; frames = FADE_MAX; }
#endif
    if (channel[n].busy) { mvc_audio_stats.sfx_stolen++; channel_end(n); }
    channel[n].busy = 1; channel[n].prio = p->prio; channel[n].frames_left = frames; channel[n].looping = (u8)loop; channel[n].age = ++age_clock;
    S->clip_busy[p->clip] = (u16)(VB + frames + 2);
#if MVC_AUDIO_LOG_N
    if (mvc_audio_log_count < MVC_AUDIO_LOG_N) { volatile MvcAudioLog *e = &mvc_audio_log[mvc_audio_log_count++]; e->frame = VB; e->due = p->born; e->clip = p->clip; e->slot = (u16)n; e->tl = p->tl; e->pitch = p->pitch; e->pan = p->pan; e->addr = addr; }
#else
    mvc_audio_log_count++;
#endif
    SLOT(n, 0x00) = (u16)(PCM8 | (loop ? LOOP_NORMAL : 0) | (addr >> 16));
    SLOT(n, 0x02) = (u16)addr;
    SLOT(n, 0x04) = (u16)clip_loop(c);
    SLOT(n, 0x06) = (u16)(samples > 0xffffUL ? 0xffffUL : samples);
    SLOT(n, 0x08) = 0x001fu | 1u << 5;                 /* attack at once, then hold */
    SLOT(n, 0x0a) = 0x001fu;                           /* release at once */
    SLOT(n, 0x0c) = p->tl;
    SLOT(n, 0x0e) = 0;
    SLOT(n, 0x10) = (u16)p->pitch;                     /* OCT and FNS of the clip's rate */
    SLOT(n, 0x12) = 0;
    SLOT(n, 0x14) = 0;
    SLOT(n, 0x16) = (u16)(7u << 13 | scsp_pan(p->pan) << 8);
    SLOT(n, 0x00) = (u16)(SLOT(n, 0x00) | KEY_ON | KEY_EXECUTE);
}
#define PLANNED_PATIENCE 6u                         /* frames a started sound waits for the match load to bring its clip before it is asked for on its own (lane sound3) */
#if MVC_BUSY_FIX
#define GIVEN_UP 0xffffffffUL
__attribute__((noinline, section(".text.request")))
#endif
static void request(u16 clip, u32 waited)           /* master: ask the slave for a clip that is not in SCSP RAM */
{
    int i, freei = -1;
#if MVC_BUSY_FIX
    /* The sound was given up: take its request back. Left in the list the clip was read all the same and never started, and as long as the ring had no place for it the music did not get the drive.
       (If the slave is just reading it, it ends its read and clears the entry itself; a request put there meanwhile is made again in the next field.) */
    if (waited == GIVEN_UP) { for (i = 0; i < MAX_REQ; i++) if (S->req[i] == clip) S->req[i] = NOCLIP; return; }
#endif
    if (S->clip_planned[clip] && (mvc_audio_old || waited < PLANNED_PATIENCE)) return;                 /* the match load will bring it */
    for (i = 0; i < MAX_REQ; i++) { if (S->req[i] == clip) return; if (S->req[i] == NOCLIP && freei < 0) freei = i; }
    if (freei < 0) { mvc_audio_stats.queue_full++; return; }
    S->req[freei] = clip;
    U(mvc_audio_hot_i) = U(mvc_audio_hot_i) + 1u;                 /* tell the slave (it does not poll the block) */
}

/* ======================================================================== slave: clip residency, match plan, disc steps */
static int req_pending(void) { int i; for (i = 0; i < MAX_REQ; i++) if (S->req[i] != NOCLIP) return 1; return 0; }
static void file_name(char *out, u32 f)
{
    const File *fe = &file_table[f];
    int i, n = 0;
    for (i = 0; i < 8 && fe->name[i] != ' ' && fe->name[i]; i++) out[n++] = fe->name[i];
    out[n++] = '.'; out[n++] = 'B'; out[n++] = 'I'; out[n++] = 'N'; out[n] = 0;
}
#ifdef MVC_STR_COMMIT
volatile u32 mvc_str_commit __attribute__((section(".keep_lw.on"))) = MVC_STR_COMMIT + (MVC_STR_GIVE == 2 ? 2 : 0);      /* run time switch (A/B arms poke it); read past the cache */
#endif
static void scsp_copy(u32 addr, const u8 *src, u32 bytes)
{
    u32 i = 0;
#if defined(MVC_STR_COMMIT) && (defined(__BIG_ENDIAN__) || defined(__BIG_ENDIAN) || defined(MVC_TEST_BE))
    if (U(mvc_str_commit) && !((addr | (u32)src) & 3u)) {      /* about half the time of the byte form */
        volatile u16 *t = &SCSP_RAM[addr >> 1]; const u32 *s = (const u32 *)src;
        for (; i + 4u <= bytes; i += 4u) { u32 w = *s++; *t++ = (u16)(w >> 16); *t++ = (u16)w; }
    }
#endif
    for (; i < bytes; i += 2) SCSP_RAM[(addr + i) >> 1] = (u16)(src[i] << 8 | (i + 1 < bytes ? src[i + 1] : 0));
}
static int ent_overlaps(const CacheEnt *e, u32 a, u32 b) { return e->size && e->addr < a + b && e->addr + e->size > a; }
#if MVC_CLIP_NW      /* room beside the driver's service */
__attribute__((section(".text.step_demand")))
#endif
static void cache_forget(u32 clip)
{
    u32 i;
    for (i = 0; i < CACHE_SLOTS; i++) if (cache_ent[i].size && cache_ent[i].clip == clip) cache_ent[i].size = 0;
    S->clip_addr[clip] = 0;
}
/* ring cache: -1 when a clip in the way may still be playing */
static long cache_alloc(u32 clip, u32 size)
{
    u32 start, end, i, a, b;
    int slot = -1;
#if defined(MVC_CACHE_SKIP_BUSY) && MVC_CACHE_SKIP_BUSY
    int wrapped = 0;
    /* Samples come from a 16-bit count. Require a whole SCSP word. */
    if (size - 1u >= (cache_bytes & ~1UL)) goto wait;
    b = size = (size + 1) & ~1UL;
    start = cache_next;
    /* Endpoints increase strictly on each pass. A busy range excludes all
       candidate starts up to its end. Wrap once and stop at the old cursor. */
    for (;;) {
        if (start > cache_bytes - size) {
            if (wrapped) goto wait;
            wrapped = 1;
            start = 0;
        }
        if (wrapped && start >= cache_next) goto wait;
        a = cache_base + start;
        for (i = 0; i < CACHE_SLOTS; i++) {
            const CacheEnt *e = &cache_ent[i];
            if (ent_overlaps(e, a, b) && clip_playing(e->clip)) {
                start = e->addr + e->size - cache_base;
                break;
            }
        }
        if (i == CACHE_SLOTS) break;
    }
    end = start + size;
#else
    size = (size + 1) & ~1UL;
    start = cache_next;
    if (start + size > cache_bytes) start = 0;
    end = start + size; a = cache_base + start; b = size;
    for (i = 0; i < CACHE_SLOTS; i++)
        if (ent_overlaps(&cache_ent[i], a, b) && clip_playing(cache_ent[i].clip)) { mvc_audio_stats.cache_wait++; return -1; }
#endif
    for (i = 0; i < CACHE_SLOTS; i++)
        if (ent_overlaps(&cache_ent[i], a, b)) { S->clip_addr[cache_ent[i].clip] = 0; cache_ent[i].size = 0; }
    for (i = 0; i < CACHE_SLOTS; i++) if (!cache_ent[i].size) { slot = (int)i; break; }
    if (slot < 0) {                                    /* all entries used by tiny clips: reuse the next in turn unless still playing */
#if defined(MVC_CACHE_SKIP_BUSY) && MVC_CACHE_SKIP_BUSY
        i = cache_rr;
        do {
            slot = (int)i;
            if (++i == CACHE_SLOTS) i = 0;
            if (!clip_playing(cache_ent[slot].clip)) break;
            if (i == cache_rr) goto wait;
        } while (1);
        cache_rr = (u8)i;
#else
        slot = cache_rr; if (++cache_rr >= CACHE_SLOTS) cache_rr = 0;
        if (clip_playing(cache_ent[slot].clip)) { mvc_audio_stats.cache_wait++; return -1; }
#endif
        S->clip_addr[cache_ent[slot].clip] = 0;
    }
    cache_ent[slot].clip = (u16)clip; cache_ent[slot].addr = a; cache_ent[slot].size = size;
    cache_next = end;
    return (long)a;
#if defined(MVC_CACHE_SKIP_BUSY) && MVC_CACHE_SKIP_BUSY
wait:
    mvc_audio_stats.cache_wait++;
    return -1;
#endif
}
/* The table comes from the disc file SNDTAB.BIN into the top of SCSP RAM, read in pieces through the slave's bounce buffer (one disc step, at boot). */
static u8 tab_tries;
static int tab_load(const MvcAudioDisc *d)
{
    long n, got, left, off = 0;
    if (tab_tries >= 3u) return 0;                 /* a table that cannot be read is not asked for again: the game stays silent and the disc is left alone */
    tab_tries++;
    n = d->open("SNDTAB.BIN");                   /* the loader's open returns the bytes of the file */
    if (n < 0) return 0;
    left = (n + 2047) / 2048;
    if ((unsigned long)n > TAB_BYTES) { d->close(); return 0; }
    while (left > 0) {
        long piece = left > (long)(bounce_bytes / 2048u) ? (long)(bounce_bytes / 2048u) : left;
        got = d->read(bounce, piece);
        if (got < (n - off < piece * 2048 ? n - off : piece * 2048)) { d->close(); return 0; }   /* the last sector of the file is a partial one */
        scsp_copy(TAB_OFF + (u32)off, bounce, (u32)(piece * 2048));
        off += piece * 2048; left -= piece;
    }
    d->close();
#if MVC_AUDIO_COMPACT
    if (!compact_ok((const u8 *)(0x25A00000UL + TAB_OFF), (u32)n)) return 0;
#endif
    S->tab_base = 0x25A00000UL + TAB_OFF; S->tab_ready = 1;
    return 1;
}
static u8 begun;                     /* the music was paused for this service call */
#define BEGIN() do { if (!begun) { mvc_audio_disc_begin(); begun = 1; } } while (0)
static int preempted(const MvcAudioDisc *d)
{
    if (d->preempt && d->preempt()) { mvc_audio_stats.preempts++; return 1; }
    return 0;
}
/* one clip on demand: open, read in pieces of the bounce size into SCSP RAM, close. A disc request of the master between two pieces abandons the clip (it stays requested). Returns 1 when the disc was used. */
#ifdef MVC_DEMAND_RESUME
volatile u32 mvc_dem_resume __attribute__((section(".keep_lw.on"))) = MVC_DEMAND_RESUME;      /* run time switch (A/B arms poke it); read past the cache */
static u32 dem_k, dem_addr; static u16 dem_c;      /* sectors of clip dem_c that are already in SCSP RAM at dem_addr; dem_k 0: none */
/* The first request slot of the half read clip; its ring entry must still be there. Else 0 and the part is forgotten. */
#if MVC_CLIP_NW
static __attribute__((section(".clip_nw"), noinline)) int dem_first(void)
#else
static __attribute__((section(".text.step_demand"))) int dem_first(void)
#endif
{
    u32 i, e;
    if (!dem_k) return 0;
    for (e = 0; e < CACHE_SLOTS; e++) if (cache_ent[e].size && cache_ent[e].clip == dem_c && cache_ent[e].addr == dem_addr) break;
    if (e < CACHE_SLOTS) {
        for (i = 0; i < MAX_REQ; i++) if (S->req[i] == dem_c && !S->clip_addr[dem_c]) return (int)i;
        cache_forget(dem_c);
    }
    dem_k = 0;
    return 0;
}
#endif
#if MVC_CLIP_NW      /* lane speed, own switch, off by default: in a fight a clip is read as the music is, the slave goes on drawing while the drive looks for it. One read of at most the bounce buffer is on its way (cn_n sectors behind the dem_k that are in sound RAM, clip dem_c at dem_addr); a later call finds it whole and copies it. No other file is opened meanwhile: the driver only polls, and everybody else comes through mvc_audio_release, which lets the read finish */
#if MVC_BOUNCE_OWN
u8 cn_n; static u8 cn_wait, cn_end;
#else
static u8 cn_n, cn_wait, cn_end;
#endif
          /* sectors on their way, 0 none; this call is in a fight: do not wait; the last piece */
static u16 cn_skip, cn_len; static u32 cn_dst;      /* bytes to pass over in the bounce buffer, bytes wanted, their place in sound RAM */
#define CN_MARK 0x9d3ac671u
#define CN_LAST (*(volatile u32 *)((u32)(bounce + ((cn_skip + cn_len - 4u) & ~3u)) | 0x20000000u))      /* the last whole long wanted, past the cache */
static __attribute__((section(".clip_nw"), noinline)) void cn_got(const MvcAudioDisc *d, long r)
{
    u32 c = dem_c;
    int i;
    if (r <= 0) d->nwstop();
#ifndef CN_BAD_MARK
    else if (CN_LAST == CN_MARK) r = -1;      /* whole, says the library, but its last long never came */
#endif
    d->close(); mvc_audio_disc_end();
    dem_k += cn_n; cn_n = 0;
#ifndef CN_BAD_OWNER      /* without it, a failing control: the place may belong to another clip by now */
    i = dem_first();
    if (!dem_k) return;      /* the request or the place is gone: dem_first gave it back */
#else
    for (i = 0; i < MAX_REQ - 1 && S->req[i] != c; i++) ;
#endif
    if (r > 0) {
        scsp_copy(cn_dst, bounce + cn_skip, cn_len);
        if (!cn_end) return;      /* the next call reads on */
        S->clip_addr[c] = dem_addr;
        mvc_audio_stats.bytes_read += dem_k * 2048u; mvc_audio_stats.cache_loads++;
    } else cache_forget(c);      /* as after a short read */
    S->req[i] = NOCLIP; dem_k = 0;
}
#endif
static int step_demand(const MvcAudioDisc *d)
{
    int i = 0;
#ifdef MVC_DEMAND_RESUME
    i = dem_first();
#endif
    for (; i < MAX_REQ; i++) {
        u32 c = S->req[i], f, off, samples, s0, s1, n, k, piece, bsec = bounce_bytes / 2048u;
        long addr;
        char name[16];
#if defined(MVC_DEMAND_RESUME) && defined(MVC_RESUME_IDENTITY) && MVC_RESUME_IDENTITY
        /* The master can cancel or replace a request between dem_first()
           and this snapshot. Never lend its partial read to another clip. */
        if (dem_k && c != dem_c) {
            cache_forget(dem_c);
            dem_k = 0;
        }
#endif
        if (c == NOCLIP) continue;
        if (S->clip_addr[c]) { S->req[i] = NOCLIP; continue; }
        f = clip_file(cp(c)); off = clip_offset(cp(c)); samples = be16(cp(c)->samples);
        s0 = off / 2048u; s1 = (off + samples - 1) / 2048u; n = s1 - s0 + 1;
        k = 0;
#ifdef MVC_DEMAND_RESUME
        if (dem_k) { k = dem_k; addr = (long)dem_addr; dem_k = 0; }      /* go on after the last piece */
        else
#endif
        addr = cache_alloc(c, samples);
        if (addr < 0) return 0;                           /* try again next call */
        file_name(name, f);
        BEGIN();
        if (d->open(name) < 0) { cache_forget(c); S->req[i] = NOCLIP; return 1; }
        if (d->seek((long)(s0 + k)) < 0) { d->close(); cache_forget(c); S->req[i] = NOCLIP; return 1; }
#ifdef MVC_DEMAND_RESUME
        u32 k0 = k;
#else
        enum { k0 = 0 };
#endif
        for (; k < n; k += piece) {
            u32 p0 = (s0 + k) * 2048u, lo, hi;
            long got;
            piece = n - k < bsec ? n - k : bsec;
            if (k != k0 && preempted(d)) {      /* at least one piece a call */
                d->close();
#ifdef MVC_DEMAND_RESUME
                if (U(mvc_dem_resume)) { dem_c = (u16)c; dem_addr = (u32)addr; dem_k = k; return 1; }
#endif
                cache_forget(c); return 1;
            }
#if MVC_CLIP_NW
            mvc_audio_stats.reads++;
            lo = p0 > off ? p0 : off; hi = p0 + piece * 2048u < off + samples ? p0 + piece * 2048u : off + samples;
            if (cn_wait) {
                cn_n = (u8)piece; cn_end = k + piece == n; cn_skip = (u16)(lo - p0); cn_len = (u16)(hi - lo); cn_dst = (u32)addr + (lo - off);
                dem_c = (u16)c; dem_addr = (u32)addr; dem_k = k;
                CN_LAST = CN_MARK;
                if (d->nwbegin(bounce, (long)piece) < 0 || d->nwpoll() < 0) cn_got(d, -1);      /* the library starts the drive with the first poll; a read that is whole at once is found by the next call */
                return 1;
            }
            got = d->read(bounce, (long)piece);
#else
            got = d->read(bounce, (long)piece);
            mvc_audio_stats.reads++;
            lo = p0 > off ? p0 : off; hi = p0 + piece * 2048u < off + samples ? p0 + piece * 2048u : off + samples;
#endif
            /* GFS returns file bytes, so a valid last sector can be short.
               Require the entire clip slice, including any leading sector offset. */
            if (got < (long)(hi - p0)) {
                d->close();
                cache_forget(c);
                S->req[i] = NOCLIP;
                return 1;
            }
            scsp_copy((u32)addr + (lo - off), bounce + (lo - p0), hi - lo);
        }
        d->close();
        S->req[i] = NOCLIP;
        S->clip_addr[c] = (u32)addr;
        mvc_audio_stats.bytes_read += n * 2048u; mvc_audio_stats.cache_loads++;
        return 1;
    }
    return 0;
}
#if MVC_CLIP_NW
static __attribute__((section(".clip_nw"), noinline)) int cn_poll(const MvcAudioDisc *d, u32 n)      /* n polls at most; more than one: the file must be closed after them */
{
    u32 k = n; long r;
    busy_now = 1;
    while (!(r = d->nwpoll()) && --k) ;
    if (!r && n == 1u) return 0;
    cn_got(d, r);
    return 1;
}
static __attribute__((section(".clip_nw"), noinline)) int cn_step(const MvcAudioDisc *d, unsigned flags)      /* -1: nothing more in this call */
{
    int used;
    if ((flags & (MVC_SVC_FIGHT | MVC_SVC_SLAVEIDLE)) == MVC_SVC_FIGHT) return -1;      /* begun between two pictures only, as the music's reads */
    cn_wait = (flags & MVC_SVC_FIGHT) != 0;
    used = step_demand(d);
    cn_wait = 0;
    if (cn_n) { mvc_audio_stats.steps++; return -1; }
    return used;
}
#endif
static void mark_loaded(Plan *p)
{
    while (p->marked < p->taken) {
        u32 c = be16(order_table + 2 * (p->first + p->marked));
        u32 end = clip_offset(cp(c)) + ((be16(cp(c)->samples) + 1u) & ~1u);
        if (end > p->pos) break;
        S->clip_addr[c] = p->region + clip_offset(cp(c)); S->clip_planned[c] = 0; p->marked++;
    }
}
#if MVC_CLIP_NW      /* makes the room the new calls take beside the driver's other code */
__attribute__((section(".clip_nw")))
#endif
static void plan_unmark(Plan *p)        /* a file that could not be read: its clips come on demand */
{
    while (p->marked < p->taken) { S->clip_planned[be16(order_table + 2 * (p->first + p->marked))] = 0; p->marked++; }
}
static void match_finished(void)
{
    S->match_loading = 0; mvc_audio_stats.match_load_frames = VB - match_t0; S->match_done = my_seq;
}
static int step_match(const MvcAudioDisc *d, u32 step_cap)
{
    Plan *p;
    u32 left, secs, bytes;
    char name[16];
    long got;
    while (plan_cur < nplan && plan[plan_cur].pos >= plan[plan_cur].prefix) plan_cur++;
    if (plan_cur >= nplan) { match_finished(); return 0; }
    p = &plan[plan_cur];
    BEGIN();
    if (!load_open) {
        file_name(name, p->file);
        if (d->open(name) < 0) { p->pos = p->prefix; plan_unmark(p); return 1; }          /* missing file: its clips stay unloaded and come on demand */
        if (p->pos && d->seek((long)(p->pos / 2048u)) < 0) { d->close(); p->pos = p->prefix; plan_unmark(p); return 1; }
        load_open = 1;
    }
    left = p->prefix - p->pos;
    secs = (left + 2047u) / 2048u;
    if (secs > step_cap) secs = step_cap;
    if (secs > bounce_bytes / 2048u) secs = bounce_bytes / 2048u;
    got = d->read(bounce, (long)secs);
    mvc_audio_stats.reads++;
    bytes = secs * 2048u;
    if (bytes > left) bytes = left;
    if (got < (long)bytes) { d->close(); load_open = 0; p->pos = p->prefix; plan_unmark(p); return 1; }
    scsp_copy(p->region + p->pos, bounce, bytes);
    p->pos += bytes;
    mvc_audio_stats.bytes_read += bytes; mvc_audio_stats.match_bytes += bytes;
    mark_loaded(p);
    if (p->pos >= p->prefix) { d->close(); load_open = 0; plan_cur++; }
    return 1;
}
#ifdef MVC_AUDIO_STREAM
/* ======================================================================== slave: streamed fight music (lane music2, 104)
 * The fight music is a data file per track (MUSxx.BIN, tools/audio/music_stream.py): signed 8 bit mono PCM at 16 kHz (the rate is in the header, with the SCSP pitch word), one SCSP slot plays it in a ring of
 * 61,440 samples (60 KB, the last 64 KB below the table) that the slave refills in idle time. No CD audio, so no pause of the music for a data read and no restart of the track. The ring is refilled when 16 KB
 * or more are free, in steps of 2 sectors in a fight (10 outside), only between pictures (flag MVC_SVC_SLAVEIDLE), after the clip steps and the match load. The reader position is the vblank clock from the key on
 * (60 a second assumed, drift below 0.1 percent), logged beside the SCSP call address (CA, slot monitor) in mvc_audio_sstat. A track is the intro and the loop: at the end of the loop the file is read again from
 * the loop start (sector aligned by the converter). The music starts after the fight start hold (flag FIGHT) and stops at the stop command or when the game leaves the fight. */
#define STR_LIMIT (TAB_OFF - 0x10000UL)
#define STR_RING 0xF000UL
#define STR_SLOT 18
#ifndef STR_STEPF
#define STR_STEPF STEP_FIGHT                 /* sectors a stream step reads in a fight */
#endif
#ifndef STR_GAP
#define STR_GAP 2u
#endif
#define STR_PRE 24576UL                      /* samples in the ring before the key on (1.5 s at 16 kHz) */
#define STR_MARGIN 8192UL                    /* samples kept between the writer and the (estimated) reader: the CA unit and the clock drift */
#ifndef STR_REFILL
#define STR_REFILL 16384UL                   /* free samples that start a refill (a file closed by another load costs an open and a seek: a larger value means fewer of them) */
#endif
#ifndef STR_TL
#define STR_TL 12u                           /* total level of the music slot (0.375 dB a step): 4.5 dB under the clips */
#endif
#ifdef MVC_AUDIO_TEST_DEMAND
static volatile u16 test_mslc;
#define SCSP_MSLC test_mslc
#else
#define SCSP_MSLC (*(volatile u16 *)0x25B00408UL)
#endif
static u8 str_open;                       /* the stream's file is open (str_id and str_on are declared above music_start) */
static u32 str_pitch, str_ls, str_end, str_rate, str_fpos, str_wtot, str_vb0, str_t0, str_last_step, str_ur_last, str_need_vb, str_ca_units;
static u32 str_spare __attribute__((used));      /* the place of the old str_ca_last: the data behind it stays where it was */
static int str_known(unsigned id) { return (id >= 0x09u && id <= 0x2eu) || JINGLE(id); }     /* the stage tracks of the game (the h1 stage 0 fight asks for 0x12, k01 stage 1 for 0x1c): every looping track has a file MUSxx.BIN; a missing file is counted and the music stays off */
static void str_stop(void)
{
    if (str_on || str_id) mvc_audio_sstat[16]++;
    if (str_on == 2) SLOT(STR_SLOT, 0) = (u16)((SLOT(STR_SLOT, 0) & ~KEY_ON) | KEY_EXECUTE);
    str_on = 0; str_id = 0; mvc_audio_sstat[0] = 0;
}
#ifdef MVC_AUDIO_NW
#if MVC_BOUNCE_OWN      /* the graphics look at it before they unpack into the bounce buffer (sat_gfx.c, bounce_get) */
#if MVC_CLIP_NW
#define str_pend str_pend_clip
#endif
u8 str_pend;
#else
static u8 str_pend;
#endif
                              /* a read of str_pend_n bytes into the bounce buffer is on its way (the slave does not wait for it) */
static u32 str_pend_n, str_pend_secs, str_pend_space;
static u32 str_pend_vb;
#endif
#if defined(MVC_STR_COMMIT) && defined(MVC_AUDIO_NW)
static void str_commit(const MvcAudioDisc *d, u32 n, u32 secs, u32 space);
static __attribute__((noinline, section(".text.str_commit"))) void str_got(const MvcAudioDisc *d)      /* a whole refill is in the bounce buffer: count it, into the ring */
{
    u32 g = VB - str_pend_vb;
    if (g > mvc_audio_sstat[24]) mvc_audio_sstat[24] = g;
    mvc_audio_stats.reads++; mvc_audio_sstat[3] += str_pend_secs; mvc_audio_sstat[2]++;
    str_commit(d, str_pend_n, str_pend_secs, str_pend_space);
}
#endif
#if MVC_STR_GIVE
/* A request of the game goes first: the music's read on its way is cut and the sectors that are in are kept (lane speed, 28 Dec).
   The arrival mark: the last long of each sector's place in the bounce buffer, written before the read starts. The CPU moves a sector from front to back, so a mark that is gone means a whole sector;
   music that equals the mark only makes the count smaller. Not cut: a tune that has not started, a ring with less than STR_GIVE_MIN samples ahead of the reader, a read with fewer than STR_GIVE_LEFT
   sectors to come. str_give decides, counts and stops; the wait in str_release goes on as before: after a stop GFS calls the read complete, and str_got keeps the sectors counted here and no others.
   What did not come is read again later. Switch: bit 1 of mvc_str_commit (3 on, 1 off). */
#define STR_MARK (-127L)      /* a small constant: no literal */
#define STR_GIVE_MIN 28672      /* a refill starts at 32,768 */
#define STR_GIVE_LEFT 3
#define STR_GIVE_QUICK 12u      /* fields; the slowest drive modelled (267 ms a seek) needs 18 or more: there a cut costs the ring more than it can win back */
#define GIVE_K static __attribute__((noinline, optimize("Os"), section(".blk_k")))      /* high RAM, speed's block: about 200 bytes are there */
GIVE_K long str_begin(const MvcAudioDisc *d, u32 secs)
{
    volatile long *m = (volatile long *)(bounce + 2048u * secs - 4u), v = 0; u32 i = secs;
#ifndef STR_GIVE_NOGUARD      /* failing control: cut again and again */
    if (str_pend_secs >= STR_STEPF && str_last_step - str_pend_vb <= STR_GIVE_QUICK)      /* the read before came whole and quickly (its begin to its commit). Else no marks: this one looks as if all of it were in, and is not cut */
#endif
        v = STR_MARK;
    do { *m = v; m -= 512; } while (--i);
    return d->nwbegin(bounce, (long)secs);
}
/* The lead comes from the status block as str_track left it at the driver's last call (0 state, 11 ring units, 12 written, 13 reader by the clock): some fields old when the slave has been drawing. */
GIVE_K void str_give(const MvcAudioDisc *d)
{
    volatile u32 *t = mvc_audio_sstat; volatile long *m = (volatile long *)(bounce + 2044u); long w, u; u32 n = 0, k = str_pend_secs;
    if (!(U(mvc_str_commit) & 2u) || t[0] != 2u) return;
    w = (long)t[12] - STR_GIVE_MIN; u = (long)t[11];
    if (w < (long)t[13] || w < (u - (u >> 4)) << 12) return;      /* both reader clocks, as str_step */
    for (;; m += 512, n++) { if (n + STR_GIVE_LEFT > k) return; if (*m == STR_MARK) break; }
#ifdef STR_GIVE_BAD      /* failing control: a sector that is not there */
    n++;
#endif
    str_pend_secs = n; str_pend_n = n * 2048u;
    d->nwstop();
}
#endif
static int str_release(const MvcAudioDisc *d)
{
    int done = 0;
#ifdef MVC_AUDIO_NW
    if (str_pend) {                           /* another load wants the one handle: let the read on its way finish (a few frames at most; NwStop followed by the close was blamed for a fatal 0xeb in a production run: a guess; HOST shows a double open, lane-speed/d1), drop its data, then close */
        u32 n; long r = 0;
#if MVC_STR_GIVE
        str_give(d);
#endif
        for (n = 0; n < 4000000UL && (r = d->nwpoll()) == 0; n++) ;
        if (r <= 0) d->nwstop();
        str_pend = 0;
#ifdef MVC_STR_COMMIT
        /* The read is complete and still the next block of the track that plays (str_on is cleared by every stop, and a new track opens its own file): keep it.
           Dropping it made each later request of the master start the same ten sectors again, until the ring ran dry. The close below also covers a failed seek. */
        if (U(mvc_str_commit) && r > 0 && str_on && str_open) str_got(d);
        else
#endif
        {
        mvc_audio_sstat[23]++;
        done = r == 1 && str_open;
        }
    }
#endif
    if (str_open) { d->close(); str_open = 0; }
    return done;
}
#if MVC_STR_PLACE
__attribute__((noinline, section(".text.mvc_audio_service")))      /* beside its caller: a section of its own would go to high RAM and move data */
#endif
static u32 str_rpos(void)                          /* the reader's position in samples since the key on, by the vblank clock */
{
#if MVC_STR_PLACE      /* lane speed, own switch, off by default. The count of the fields falls behind the sound: the console may run at 50 Hz, and fields are missed while the master stands (states of o2 at 60 Hz: up to 35,000 samples in 26 s). The chip's own place (it is there or up to 4,095 samples further) as soon as it is ahead, for everybody who asks: the refill, the tune's turn before a file or a clip */
    u32 r = VB - str_vb0, f;
    if (r < 3u) str_ca_units = 0;      /* just switched on: the chip can still show the old tune's place, and the next place, 0, would count as a whole turn. In three fields the reader is not past the first block (4,096 samples) */
    r = r * str_rate / FRAMES_PER_SECOND; f = (str_ca_units - (str_ca_units >> 4)) << 12;
    return f > r ? f : r;
#else
    return (VB - str_vb0) * str_rate / FRAMES_PER_SECOND;
#endif
}
static void str_track(void)
{
    u32 r, m, ca;
    if (str_on != 2) return;
#if !MVC_STR_PLACE
    r = str_rpos();
#endif
    SCSP_MSLC = (u16)(STR_SLOT << 11);
    ca = (SCSP_MSLC >> 7) & 0xfu;
    if (ca != 15u) str_ca_units += (ca - str_ca_units) & 0xfu;      /* the units' low four bits are the last place seen: 16 a turn of the ring */
#if MVC_STR_PLACE
    r = str_rpos();
#endif
    mvc_audio_sstat[10] = ca; mvc_audio_sstat[11] = str_ca_units; mvc_audio_sstat[13] = r; mvc_audio_sstat[12] = str_wtot;
    m = str_wtot - r;
    if ((long)m < (long)mvc_audio_sstat[8]) mvc_audio_sstat[8] = m;
    if ((long)m <= 0) { if (!str_ur_last) mvc_audio_sstat[6]++; str_ur_last = 1; mvc_audio_sstat[7]++; } else str_ur_last = 0;
}
static void str_key_on(void)
{
    u32 a = STR_LIMIT;       /* SCSP RAM address of the ring */
    SLOT(STR_SLOT, 0x00) = (u16)(PCM8 | LOOP_NORMAL | (a >> 16));
    SLOT(STR_SLOT, 0x02) = (u16)a;
    SLOT(STR_SLOT, 0x04) = 0;
    SLOT(STR_SLOT, 0x06) = (u16)STR_RING;
    SLOT(STR_SLOT, 0x08) = 0x001fu | 1u << 5;
    SLOT(STR_SLOT, 0x0a) = 0x001fu;
    SLOT(STR_SLOT, 0x0c) = STR_TL;
    SLOT(STR_SLOT, 0x0e) = 0;
    SLOT(STR_SLOT, 0x10) = (u16)str_pitch;
    SLOT(STR_SLOT, 0x12) = 0;
    SLOT(STR_SLOT, 0x14) = 0;
    SLOT(STR_SLOT, 0x16) = (u16)(7u << 13);
    str_vb0 = VB; str_ca_units = 0; str_ur_last = 0;
    SLOT(STR_SLOT, 0x00) = (u16)(SLOT(STR_SLOT, 0x00) | KEY_ON | KEY_EXECUTE);
    str_on = 2; mvc_audio_sstat[21]++; mvc_audio_sstat[15] = VB - str_t0; mvc_audio_sstat[0] = 2;
}
static void str_name(char *n, u32 id)
{
    n[0] = 'M'; n[1] = 'U'; n[2] = 'S'; n[3] = "0123456789ABCDEF"[(id >> 4) & 15u]; n[4] = "0123456789ABCDEF"[id & 15u]; n[5] = '.'; n[6] = 'B'; n[7] = 'I'; n[8] = 'N'; n[9] = 0;
}
static void str_commit(const MvcAudioDisc *d, u32 n, u32 secs, u32 space)       /* n bytes of the stream are in the bounce buffer: into the ring, advance */
{
    u32 wc, first;
    wc = str_wtot % STR_RING;
    first = STR_RING - wc; if (first > n) first = n;
    scsp_copy(STR_LIMIT + wc, bounce, first);
    if (n > first) scsp_copy(STR_LIMIT, bounce + first, n - first);
    str_wtot += n; str_fpos += n;
    if (str_fpos >= str_end) { str_fpos = str_ls; mvc_audio_sstat[5]++; if (d->seek((long)(1u + str_ls / 2048u)) < 0) { d->close(); str_open = 0; } }
    str_last_step = VB;
    if (str_on == 1) { if (str_wtot >= STR_PRE) str_key_on(); }
    else if (space < secs * 2048u + STR_REFILL) {                       /* this refill is done: how long from the need to here */
        u32 g = VB - str_need_vb;
        if (g > mvc_audio_sstat[19]) mvc_audio_sstat[19] = g;
        if (g > 8u) mvc_audio_sstat[9]++;
        str_need_vb = 0;
    }
#if MVC_STR_JINGLE >= 4                    /* 03 and 05: the voice has no loop bit and ends at what is loaded so far; every read moves the end on. If the loads take the drive, the tune ends early and nothing old from the ring is heard (m7e: half a second of the stage music) */
    if (JINGLES) { SLOT(STR_SLOT, 0x06) = (u16)str_wtot; SLOT(STR_SLOT, 0x00) = (u16)(SLOT(STR_SLOT, 0x00) & ~(KEY_EXECUTE | LOOP_NORMAL)); }
#endif
}
/* one disc step of the stream: returns 1 when the disc was used */
/* Called solely from a synchronous one-sector ROMD fill after a positive
   release and successful seek. No callbacks to service, mutation of the
   bounce buffer, or other file owners between release and this call.
   Zero means ineligible, use original synchronous read. Negative is fatal. */
__asm__(".section .text.mvc_audio_fill,\"ax\"\n\t.space 8\n\t.previous");      /* 8 bytes shorter without str_ca_last: the game's functions stand behind it in low RAM and stay */
long mvc_audio_fill(const MvcAudioDisc *d, void *rom_tl)
{
    u32 units, ca, ahead, n;
    long r;
    if (str_on != 2 || str_pend_n != 20480 || str_pend_secs != 10 ||
        str_end <= str_fpos || str_end-str_fpos <= 20480 ||
        S->match_loading || S->match_seq != my_seq ||
        S->mus_r != S->mus_w || mvc_audio_music_block != 2) return 0;
#ifdef MVC_AUDIO_TEST_DEMAND
    ca = test_mslc;
#else
    SCSP_MSLC = (u16)(STR_SLOT << 11);
    ca = (SCSP_MSLC >> 7) & 15;
#endif
    if (ca == 15) return 0;
    units = str_ca_units + ((ca - str_ca_units) & 15);
    ahead = str_wtot - ((units - (units >> 4)) << 12);
    if (ahead < STR_MARGIN + 4096 || ahead > STR_RING - STR_MARGIN - 20480) return 0;
    if (d->nwbegin(rom_tl, 1) < 0) return -1;
    /* Always commit the independent completed music block even if a
       subsequent ROMD poll fails. Changing tracks during this call is
       impossible. The master can enqueue work for the next service. */
    mvc_audio_stats.reads++; mvc_audio_sstat[2]++;
    mvc_audio_sstat[3]+=10; mvc_audio_sstat[23]--; mvc_audio_sstat[30]++;
    str_commit(d, 20480, 10, str_pend_space);
    for (n=0;n<4000000UL;n++) {
        r=d->nwpoll();
        if (r>0) return 2048;
        if (r<0) break;
    }
    d->nwstop();
    return -1;
}
static int str_step(const MvcAudioDisc *d, unsigned flags)
{
    u32 space = 0, secs, left, n, cap, rpos = 0;
    long got;
    char name[16];
#if defined(MVC_STREAM_HANDOFF) && MVC_STREAM_HANDOFF
    /* A stop can leave the old file and a pending refill on the single
       handle. Poll once per idle call and discard superseded samples. */
    if (!str_on && str_open) {
        if (!(flags & MVC_SVC_SLAVEIDLE) || !(flags & MVC_SVC_IDLE)) return 0;
#ifdef MVC_AUDIO_NW
        if (str_pend) {
            long status = d->nwpoll();
            if (!status) return 0;
            if (status < 0) { d->nwstop(); mvc_audio_sstat[18]++; }
            str_pend = 0;
            mvc_audio_sstat[23]++;
        }
#endif
        d->close();
        str_open = 0;
        return 1;
    }
#endif
    if (!str_on && !str_id) return 0;
    if (!(flags & MVC_SVC_SLAVEIDLE) || !(flags & MVC_SVC_IDLE)) return 0;
    if (!str_on && !(flags & MVC_SVC_FIGHT) && !JINGLES) return 0;                 /* the stream starts after the fight start hold */
#ifdef MVC_AUDIO_NW
    if (str_pend) {                                                     /* a refill is on its way: one poll a call (the sectors that arrived are moved) */
        long r = d->nwpoll();
        if (r == 0) return 0;
        str_pend = 0;
        if (r < 0) { d->nwstop(); d->close(); str_open = 0; mvc_audio_sstat[18]++; str_stop(); return 1; }
#ifdef MVC_STR_COMMIT
        str_got(d);
#else
        mvc_audio_stats.reads++; mvc_audio_sstat[3] += str_pend_secs; mvc_audio_sstat[2]++;
        { u32 g = VB - str_pend_vb; if (g > mvc_audio_sstat[24]) mvc_audio_sstat[24] = g; }
        str_commit(d, str_pend_n, str_pend_secs, str_pend_space);
#endif
        return 1;
    }
#endif
    if ((flags & MVC_SVC_FIGHT) && VB - str_last_step < STR_GAP) return 0;
    if (str_on) {                                                       /* space for a read: the reader's position less the margin */
        if (str_on == 2) {
            u32 lim;
#if MVC_STR_PLACE
            rpos = str_rpos();
#else
            u32 floor = (str_ca_units - (str_ca_units >> 4)) << 12;
            rpos = str_rpos();
            if (floor >= rpos + STR_MARGIN) rpos = floor;
#endif
            lim = (rpos > STR_MARGIN ? rpos - STR_MARGIN : 0) + STR_RING;
            space = lim > str_wtot ? lim - str_wtot : 0;
#if MVC_STR_JINGLE >= 4
            if (space < STR_REFILL || (JINGLES && str_wtot >= str_ls)) { str_need_vb = 0; return 0; }
#else
            if (space < STR_REFILL) { str_need_vb = 0; return 0; }
#endif
        } else space = STR_PRE > str_wtot ? STR_PRE - str_wtot : 0;
        if (!str_need_vb) str_need_vb = VB;
    }
    if (preempted(d)) return 0;
    BEGIN();
    if (!str_on) {                                                      /* open, header, start */
        const u8 *h = bounce;
        u32 id = str_id;
        str_name(name, id);
        got = d->open(name);
        if (got < 0) { mvc_audio_sstat[18]++; str_id = 0; mvc_audio_disc_end(); return 1; }
        mvc_audio_sstat[4]++;
#if defined(MVC_STREAM_LEAD) && MVC_STREAM_LEAD
        /* Experimental fight startup. Read two payload sectors with the
           header so the remaining initial fill fits one ten-sector read.
           A partial transfer must never leave the next read past sector 1. */
        secs = (flags & MVC_SVC_FIGHT) && id == 0x2du && d->seek &&
               bounce_bytes >= MVC_AUDIO_BOUNCE && got >= (long)(STR_PRE + 2048) ? 3 : 1;
        got = d->read(bounce, (long)secs);
#else
        got = d->read(bounce, 1);
#endif
        mvc_audio_stats.reads++;
        if (got < 2048 || be32(h) != 0x4d555331UL) { mvc_audio_sstat[17]++; d->close(); str_id = 0; mvc_audio_disc_end(); return 1; }
        str_rate = be32(h + 4); str_pitch = be32(h + 8); str_ls = be32(h + 16); str_end = be32(h + 20);
#if defined(MVC_STREAM_LEAD) && MVC_STREAM_LEAD
        if (secs == 3 && (got != 6144 || str_end < STR_PRE)) {
            if (d->seek(1) < 0) { mvc_audio_sstat[18]++; d->close(); str_id = 0; mvc_audio_disc_end(); return 1; }
            secs = 1;
        }
#endif
        str_fpos = 0; str_wtot = 0; str_open = 1; str_on = 1; str_t0 = VB; str_last_step = VB; str_need_vb = 0; str_ur_last = 0;
        mvc_audio_sstat[1]++; mvc_audio_sstat[22] = id; mvc_audio_sstat[8] = 0x7fffffffUL; mvc_audio_sstat[0] = 1;
        mvc_audio_disc_end();
#if defined(MVC_STREAM_LEAD) && MVC_STREAM_LEAD
        if (secs == 3) {
            u8 *saved = bounce;
            bounce = saved + 2048;
            str_commit(d, 4096, 2, STR_PRE);
            bounce = saved;
            mvc_audio_sstat[3] += 2;
            mvc_audio_sstat[2]++;
        }
#endif
        return 1;
    }
    if (!str_open) {                                                    /* the file was closed for another load: open again and go to where the stream is */
        str_name(name, str_id);
        if (d->open(name) < 0 || d->seek((long)(1u + str_fpos / 2048u)) < 0) { mvc_audio_sstat[18]++; d->close(); str_stop(); mvc_audio_disc_end(); return 1; }
        mvc_audio_sstat[4]++; str_open = 1;
    }
    cap = (flags & MVC_SVC_FIGHT) ? STR_STEPF : STEP_SECTORS;
    left = str_end - str_fpos;
    secs = (left + 2047u) / 2048u;
    if (secs > cap) secs = cap;
    if (secs > bounce_bytes / 2048u) secs = bounce_bytes / 2048u;
    while (secs > 1u && secs * 2048u > space) secs--;
    n = secs * 2048u; if (n > left) n = left;
#ifdef MVC_AUDIO_NW
    if (d->nwbegin) {                                                   /* lane music2: start the read and go on drawing; str_commit runs when a poll finds it done */
#if MVC_STR_GIVE
        got = str_begin(d, secs);
#else
        got = d->nwbegin(bounce, (long)secs);
#endif
        if (got < 0) { d->close(); str_open = 0; mvc_audio_sstat[18]++; str_stop(); mvc_audio_disc_end(); return 1; }
        str_pend = 1; str_pend_n = n; str_pend_secs = secs; str_pend_space = space; str_pend_vb = VB; str_last_step = VB;
        mvc_audio_disc_end();
        return 0;
    }
#endif
    got = d->read(bounce, (long)secs);
    mvc_audio_stats.reads++; mvc_audio_sstat[3] += secs; mvc_audio_sstat[2]++; mvc_audio_sstat[20] = (u32)got;
    if (got < (long)n) { d->close(); str_open = 0; str_stop(); mvc_audio_disc_end(); return 1; }
    str_commit(d, n, secs, space);
    mvc_audio_disc_end();
    return 1;
}
#endif
#if MVC_SEL_MUSIC     /* lane speed, off by default: sel_mus_snd.h answers the call first */
__attribute__((noinline, section(".text.mvc_audio_release"))) int mvc_audio_release0(const MvcAudioDisc *d)
#else
int mvc_audio_release(const MvcAudioDisc *d)
#endif
{
#if MVC_CLIP_NW
    if (cn_n) cn_poll(d, 4000000UL);
#endif
    if (load_open) { d->close(); load_open = 0; }
#ifdef MVC_AUDIO_STREAM
    return str_release(d);
#else
    return 0;
#endif
}
int mvc_audio_match_ready(void) { return S->match_done == S->match_seq && !S->match_loading; }

static void match_plan(const u8 roster[4])               /* slave */
{
    u32 head[MAX_PLAN], used = 0, budget = CACHE_BASE0 - RES_BASE - SLACK_BYTES, base = RES_BASE, i, p;
    u8 open[MAX_PLAN];
    u32 keep = 0;
    /* lane sound3: the shared file (SND00) sits at RES_BASE in every plan. What the finished boot plan, or an earlier match, already put there stays: the new plan starts reading that file after it. Only clips of file 0 whose bytes are at RES_BASE + offset count (a clip in the ring cache is not). */
    if (!mvc_audio_old && nplan && plan[0].file == 0)
        for (i = 0; i < clip_count; i++)
            if (S->clip_addr[i] && clip_file(cp(i)) == 0 && S->clip_addr[i] == RES_BASE + clip_offset(cp(i))) {
                u32 end = clip_offset(cp(i)) + ((be16(cp(i)->samples) + 1u) & ~1u);
                if (end <= plan[0].prefix && end > keep) keep = end;     /* inside the old plan's own file 0 region (a ring clip never is) */
            }
#if defined(MVC_AUDIO_KEEP_SHARED) && MVC_AUDIO_KEEP_SHARED
    const u32 resident_end = keep;
#endif
    keep &= ~2047UL;
    nplan = 0; plan_cur = 0; load_open = 0;
    for (i = 0; i < clip_count; i++) { S->clip_addr[i] = 0; S->clip_planned[i] = 0; S->clip_busy[i] = MVC_BUSY_FIX ? (u16)VB : 0; }
    for (i = 0; i < CACHE_SLOTS; i++) cache_ent[i].size = 0;
    for (i = 0; i < MAX_REQ; i++) S->req[i] = NOCLIP;
    cache_next = 0; cache_rr = 0;
    plan[nplan].file = 0; nplan++;
    for (i = 0; i < 4; i++) {      /* lane sound3: the two point fighters (roster 0 and 2) first, the partners after: the match load runs in file order and the partners are heard last */
        u32 r = mvc_audio_old ? i : (i == 1 ? 2u : i == 2 ? 1u : i);
        u32 f = roster[r] < 64 ? char_map[roster[r]] : 255, k, dup = 0;
        if (f == 255 || f == 0) continue;
        for (k = 0; k < nplan; k++) if (plan[k].file == f) dup = 1;
        if (!dup && nplan < MAX_PLAN) { plan[nplan].file = (u16)f; nplan++; }
    }
    if (!mvc_audio_old && budget > PLAN_MAX_BYTES + MVC_PLAN_UI) budget = PLAN_MAX_BYTES + MVC_PLAN_UI;
    if (nplan == 1) budget = BOOT_BYTES;                   /* no fighters yet (boot, title): only the most played shared clips, the menu and system sounds */
    for (p = 0; p < nplan; p++) {
        const File *fe = &file_table[plan[p].file];
        plan[p].first = (u16)be16(fe->first); plan[p].count = (u16)be16(fe->count); plan[p].taken = 0; plan[p].marked = 0; plan[p].prefix = 0; plan[p].pos = 0;
        head[p] = 0; open[p] = 1;
    }
    for (;;) {
        int best = -1; u32 bd = 0, sz, c;
        for (p = 0; p < nplan; p++) {
            u32 dn;
            if (!open[p] || head[p] >= plan[p].count) continue;
            c = be16(order_table + 2 * (plan[p].first + head[p]));
            dn = be16(cp(c)->density);
            if (best < 0 || dn > bd) { best = (int)p; bd = dn; }
        }
        if (best < 0) break;
        c = be16(order_table + 2 * (plan[best].first + head[best]));
        sz = (be16(cp(c)->samples) + 1u) & ~1u;
        if (used + sz > budget && (!MVC_NK_BYTES || bd < 0xfffeu)) { open[best] = 0; continue; }
        if (!MVC_NK_BYTES || bd < 0xfffeu) used += sz;
        head[best]++; plan[best].taken = (u16)head[best];
        plan[best].prefix = clip_offset(cp(c)) + sz;
    }
#if defined(MVC_AUDIO_KEEP_SHARED) && MVC_AUDIO_KEEP_SHARED
    /* Trial only. Preserve whole clips already verified in the common file
       before assigning fighter regions. Never grow the disc read budget.
       Only a continuing read must resume at a sector boundary. */
    if (nplan > 1 && resident_end >= plan[0].prefix) {
        u32 extra = 0, limit = TAB_OFF;
#ifdef MVC_AUDIO_STREAM
        limit = STR_LIMIT;
#endif
        while (plan[0].taken < plan[0].count) {
            u32 c = be16(order_table + 2 * (plan[0].first + plan[0].taken));
            u32 off = clip_offset(cp(c)), size = (be16(cp(c)->samples) + 1u) & ~1u;
            if (!size || off != plan[0].prefix || size > resident_end - off) break;
            if (RES_BASE + used + extra + size + SLACK_BYTES + 511u + 65536u > limit) break;
            extra += size;
            plan[0].prefix += size;
            plan[0].taken++;
        }
        keep = plan[0].prefix;  /* fully resident even if the last sector is partial */
    }
#endif
    for (p = 0; p < nplan; p++) {
        u32 h;
        plan[p].region = base;
        for (h = 0; h < plan[p].taken; h++) S->clip_planned[be16(order_table + 2 * (plan[p].first + h))] = 1;
        base += (plan[p].prefix + 1u) & ~1u;
        mvc_audio_stats.match_clips += plan[p].taken;
    }
    if (keep && plan[0].file == 0) {                       /* sector aligned unless this completes the file prefix */
        plan[0].pos = keep < plan[0].prefix ? keep : plan[0].prefix;
        mark_loaded(&plan[0]);
        mvc_audio_stats.match_kept += plan[0].pos;
    }
    mvc_audio_stats.match_planned_bytes = base - RES_BASE;
    if (!mvc_audio_old) {                                  /* lane sound3: the ring for clips on demand starts after the plan (4 KB slack for a sector that runs past) and runs to the table */
        u32 cb = (base + SLACK_BYTES + 0x1ffUL) & ~0x1ffUL;
#ifdef MVC_AUDIO_STREAM
        cache_base = cb; cache_bytes = STR_LIMIT - cb;     /* lane music2 (104): the last 64 KB below the table are the music ring */
#else
        cache_base = cb; cache_bytes = TAB_OFF - cb;
#endif
    } else { cache_base = CACHE_BASE0; cache_bytes = CACHE_BYTES0; }
#if MVC_AUDIO_COMPACT
    /* Keep normal plans intact. A planned copy may replace this identical PCM. */
    {
        const u8 *t = (const u8 *)key_table - 32;
        u32 pin = be16(t+18), second = be16(t+26);
        u32 addr = TAB_OFF + be16(t+24);
        S->clip_addr[pin] = addr;
        if (second) S->clip_addr[second-1] = addr + ((be16(cp(pin)->samples)+1)&~1UL);
    }
#endif
    match_t0 = VB; S->match_loading = 1;
}

/* once a real vblank (frames > 1 when the slave was busy): the CD half of the old per-frame work */
static void slave_frame(u32 frames)
{
    unsigned st = (CD_CR1 >> 8) & 0xfu;
    cd_status_now = (u8)st;
    mvc_audio_stats.cd_hirq = CD_HIRQ; mvc_audio_stats.cd_cr1 = CD_CR1; mvc_audio_stats.cd_cr2 = CD_CR2; mvc_audio_stats.cd_cr3 = CD_CR3; mvc_audio_stats.cd_cr4 = CD_CR4;
    mvc_audio_stats.cd_hist[mvc_audio_stats.frames & 7u] = CD_CR1;
    cd_level(fade_level >> 13);
#ifdef MVC_AUDIO_STREAM
    if ((str_on || str_id) && mvc_audio_music_block != 2u && !(JINGLES && !mvc_audio_music_block)) str_stop();
#endif
    if (mvc_audio_music_block && (music_want || cd_audio)) music_stop();       /* the VS card and the fight start: the drive belongs to the loads */
    if (busy_now) { idle_frames = 0; busy_now = 0; } else idle_frames += frames;
    if (music_want) {                                                  /* measurement: music wanted, music playing or not (frames) */
        if (cd_audio && st == CD_STATUS_PLAY) {
#ifdef MVC_AUDIO_DLOG_N
            if (gap_run && mvc_audio_gmode >= 8u && mvc_audio_glog_n < MVC_AUDIO_DLOG_N / 4) { mvc_audio_glog[mvc_audio_glog_n][0] = VB; mvc_audio_glog[mvc_audio_glog_n][1] = gap_run; mvc_audio_glog_n++; }
#endif
            mvc_audio_stats.play_frames += frames; gap_run = 0; }
        else {
            mvc_audio_stats.gap_frames += frames;
            if (!gap_run) mvc_audio_stats.gaps++;
            gap_run += frames; if (gap_run > mvc_audio_stats.gap_max) mvc_audio_stats.gap_max = gap_run;
        }
    }
    if (cd_audio && !cd_want && st == CD_STATUS_PLAY) {                /* remember where the music is (the frame address in CR3 low byte and CR4) */
        cd_cur_fad = ((u32)(CD_CR3 & 0xffu) << 16) | CD_CR4;
    } else if (cd_audio && !cd_want && st == 1u && VB - cd_cmd_frame > 8u) {   /* the range ended (a track that does not repeat, or the resumed rest of one) */
        cd_audio = 0;
        if (cd_resumed && cd_rep) { cd_resumed = 0; cd_play_track(cd_track, 1); }
        else if (cd_next) { cd_track = cd_next; cd_rep = cd_next_rep; cd_next = 0; cd_play_track(cd_track, cd_rep); }
        else music_want = 0;                                          /* a one shot finished */
    }
    if (music_want && !cd_audio && !cd_want && !MVC_CD_RESUME_OFF) {   /* the drive is free for the music after a few quiet frames */
        if (cd_cur_fad == 0 && idle_frames >= 2u) cd_play_track(cd_track, cd_rep);
        else if (cd_cur_fad != 0 && idle_frames >= RESUME_DELAY) {
            if (mvc_audio_policy & 4u) cd_resume_play();        /* policy bit 2: continue at the frame address the music had (unproven: on Yaba the seek did not finish) */
            else cd_play_track(cd_track, cd_rep);               /* default, as AvP: the track again from its start */
            mvc_audio_stats.cd_resumes++;
        }
    }
}
#if MVC_CLIP_NW
#ifndef CN_LOW
#define CN_LOW 24576      /* samples between the writer and the reader (1.5 s): with less the tune is filled before the next waiting clip. Ten clips in a row, each 0.2 s and a game request behind it, emptied the ring */
#endif
/* a clip waits: does the tune go first all the same? Its read is on its way, or its ring is low */
static __attribute__((section(".text.step_demand"), noinline)) int cn_tune(unsigned flags)
{
    return flags & MVC_SVC_FIGHT && str_on == 2 && (str_pend || (long)(mvc_audio_sstat[12] - mvc_audio_sstat[13]) < CN_LOW);      /* str_track wrote both words in this call */
}
/* nothing was begun for the tune: the clip's turn. Not between two pictures: neither */
static __attribute__((section(".text.step_demand"), noinline)) int cn_next(unsigned flags) { return !str_pend && flags & MVC_SVC_SLAVEIDLE && req_pending(); }
#endif
#if MVC_TUNE_LOW && !MVC_CLIP_NW
/* lane speed, own switch, off by default: a clip waits; in a fight the tune goes first all the same when its refill is on its way or less than TL_LOW is left in its ring. Without it a row of clips keeps the
   refill out until the ring is dry (ca1, slow drive). Only with MVC_STR_PLACE: the count of the fields says 360,000 samples when the ring is empty. The rule of cn_tune / cn_next (MVC_CLIP_NW) */
#ifndef TL_LOW
#define TL_LOW 64      /* samples / 256: 64 = 16,384 = 1.0 s, 96 = 1.5 s, at most 127. One byte of the code (mov #n), so it can be changed in the finished file */
#endif
static __attribute__((section(".text.step_demand"), noinline)) int tl_turn(unsigned flags)      /* the tune's turn? */
{
    long lim;
    if (!req_pending()) return 1;
    __asm__("mov %1,%0\n\tshll8 %0" : "=r"(lim) : "i"(TL_LOW));
    return flags & MVC_SVC_FIGHT && str_on == 2 && (str_pend || (long)(mvc_audio_sstat[12] - mvc_audio_sstat[13]) < lim);      /* str_track wrote both words in this call */
}
static __attribute__((section(".text.step_demand"), noinline)) int tl_clip(unsigned flags) { return !str_pend && flags & MVC_SVC_SLAVEIDLE && req_pending(); }      /* nothing was begun for the tune: the clip's turn. Not between two pictures: neither */
#endif
static int service_body(const MvcAudioDisc *d, unsigned flags)
{
    u32 f = VB;
    int used;
    if (!S->tab_ready) { if (!(flags & MVC_SVC_DISC) || preempted(d)) return 0; if (tab_load(d)) { mvc_audio_stats.steps++; busy_now = 1; return 1; } mvc_audio_status |= 0x400u; return 0; }
    if (!bound_s) bound_s = (u8)tab_bind();
    if (f != last_frame) { u32 df = f - last_frame; last_frame = f; slave_frame(df > 4u ? 4u : df); }
    while (S->mus_r != S->mus_w) {                                     /* music commands from the master */
        u32 r = S->mus_r; unsigned cmd = S->mus[r & 7u];
        S->mus_r = r + 1u;
        if (cmd == MUS_STOP || cmd == MUS_STOP_ALL) music_stop();
        else if (cmd < 0x100u) { if (!music_start(cmd)) mvc_audio_stats.sfx_unknown++; }
    }
    if (S->match_seq != my_seq) {                                      /* new fighters: plan the resident set */
        if (load_open) { d->close(); load_open = 0; }
        my_seq = S->match_seq;
        {   u8 ro[4]; int i; for (i = 0; i < 4; i++) ro[i] = S->roster[i];
            match_plan(ro); }
    }
    cd_service();
#ifdef MVC_AUDIO_STREAM
    str_track();
#endif
#if MVC_AUDIO_LOG_N
#define DEM(x) do { if (req_pending()) mvc_audio_stats.x++; } while (0)       /* diagnostic: why a waiting sound's clip was not read this pass */
#else
#define DEM(x) ((void)0)
#endif
    if (!(flags & MVC_SVC_DISC)) { busy_now = 1; DEM(dem_nodisc); return 0; }          /* another file is open or the master waits: the drive is not free for the music */
#if MVC_CLIP_NW
    if (cn_n) return cn_poll(d, 1);
#endif
#if MVC_CLIP_NW
    if (!S->match_loading && (!req_pending() || cn_tune(flags))) {
        used = str_step(d, flags);
        if (used || !cn_next(flags)) return used;
    }
    if (0) {
#elif MVC_TUNE_LOW
    if (!S->match_loading && tl_turn(flags)) {
        used = str_step(d, flags);
        if (used || !tl_clip(flags)) return used;
    }
    if (0) {
#else
    if (!S->match_loading && !req_pending()) {
#endif
#ifdef MVC_AUDIO_STREAM
        return str_step(d, flags);
#else
        return 0;
#endif
    }
#ifdef MVC_AUDIO_STREAM
#if defined(MVC_AUDIO_NW) && defined(MVC_AUDIO_YIELD_REFILL) && MVC_AUDIO_YIELD_REFILL
    /* A clip arrived while the current track owned the bounce buffer.
       Poll once on idle calls and let drawing resume between polls.
       Leave the clip queued until a later call, even on completion.
       Stopped tracks and match transitions keep their release paths. */
    if (!S->match_loading && str_on && str_pend) return str_step(d, flags);
#endif
    str_release(d);                                                                      /* GFS has one handle: the stream's file goes before a clip or the match load opens one */
#endif
    busy_now = 1;
    if (!(flags & MVC_SVC_IDLE)) { DEM(dem_noidle); return 0; }                            /* the slave's own loads come first */
    if ((flags & MVC_SVC_FIGHT) && VB - last_step_frame < FIGHT_STEP_GAP) { DEM(dem_gap); return 0; }
    if (preempted(d)) { DEM(dem_pre); return 0; }
    begun = 0;
    if (!mvc_audio_old && req_pending()) {                                      /* lane sound3: a sound that is waiting goes before the match load. GFS has one handle: the match load's open file is closed first (its next step opens and seeks again) */
        if (load_open) { d->close(); load_open = 0; }
#if MVC_CLIP_NW
        if ((used = cn_step(d, flags)) < 0) return 0;
#else
        used = step_demand(d);
#endif
    }
    else used = 0;
    if (!used) used = S->match_loading ? step_match(d, (flags & MVC_SVC_FIGHT) ? STEP_FIGHT : STEP_SECTORS) : step_demand(d);
    if (used) { mvc_audio_stats.steps++; mvc_audio_disc_end(); last_step_frame = VB; }
    return used;
}
/* The slave's one call (once a vblank when mvc_audio_more, or when the master posted work; sat_gfx.c snd_poll decides). mvc_audio_more says whether the next vblank needs a call without a master event. */
#if MVC_SEL_MUSIC     /* lane speed, off by default: sel_mus_snd.h answers the call first */
__attribute__((noinline, section(".text.mvc_audio_service"))) int mvc_audio_service0(const MvcAudioDisc *d, unsigned flags)
#else
int mvc_audio_service(const MvcAudioDisc *d, unsigned flags)
#endif
{
    int used = service_body(d, flags);
#if MVC_STR_JINGLE
#if MVC_STR_JINGLE >= 4
    mvc_audio_pri = JINGLES0 && (str_on != 2 || str_wtot < str_ls);     /* art's loader limits how long the wish counts */
#else
    mvc_audio_pri = JINGLES0 && str_on != 2;
#endif
#endif
    mvc_audio_more = !S->tab_ready ? tab_tries < 3u : (S->match_loading || req_pending() || music_want || cd_audio || cd_want || S->mus_r != S->mus_w
#ifdef MVC_AUDIO_STREAM
        || str_on || str_id
#if MVC_CLIP_NW
        || cn_n      /* also when nobody wants the clip any more: the file is open */
#endif
#if defined(MVC_STREAM_HANDOFF) && MVC_STREAM_HANDOFF
        || str_open  /* keep servicing a stopped stream until its handle is released */
#endif
#endif
        );
    return used;
}
void mvc_audio_resume_music(void)
{
    cd_want = 0; cd_audio = 0; cd_cur_fad = 0;
    cd_level_now = 0xff;                               /* forget the level written: the SCSP slot registers may have been cleared */
    cd_level(fade_level >> 13);
}

/* ======================================================================== master: commands */
static const Key *find_key(unsigned slot, unsigned id)
{
    u32 lo = 0, hi = key_count;
    unsigned want = slot << 8 | id;
    while (lo < hi) {
        u32 mid = (lo + hi) / 2;
        unsigned v = (unsigned)(key_table[mid].slot << 8 | key_table[mid].id);
        if (v == want) return &key_table[mid];
        if (v < want) lo = mid + 1; else hi = mid;
    }
    return 0;
}
static void add_play(const Key *k, const Seg *s, unsigned pan)
{
    int i;
    for (i = 0; i < MAX_PLAYS; i++) if (!play[i].used) break;
    if (i == MAX_PLAYS) { mvc_audio_stats.queue_full++; return; }
    play[i].used = 1; play[i].clip = (u16)be16(s->clip); play[i].tl = s->tl; play[i].pitch = (u16)be16(s->pitch); play[i].prio = k->prio; play[i].pan = (u8)pan;
    play[i].born = mvc_audio_gframe; play[i].due = VB + s->delay;
}
#if MVC_NK_BYTES
/* the clip is not in sound RAM: ask for it, or give up. A new clip more than 30 fields late whose sound is over in the arcade by now (samples a field from the pitch word) is not started at the wrong moment; the older clips keep their limit */
#if MVC_CLIP_NW
#define WAIT_AT ".clip_hi"      /* makes the room in .text.step_demand */
#else
#define WAIT_AT ".text.step_demand"
#endif
__attribute__((noinline, section(WAIT_AT))) static void wait_clip(Play *p)
{
    u32 w = VB - p->due, c = p->clip;
    if (w > STALE_FRAMES || (c >= NK_CLIP && w > 30u && w * (735u * (1024u + (p->pitch & 1023u)) >> (26u - (p->pitch >> 11 & 15u))) >= be16(clip_table[c].samples))) {
        mvc_audio_stats.sfx_missing++;
        if (S->clip_planned[c]) mvc_audio_stats.miss_planned++; else mvc_audio_stats.miss_unplanned++;
        mvc_audio_stats.miss_last = c; p->used = 0;
#if MVC_BUSY_FIX
        w = GIVEN_UP;
    }
    request((u16)c, w);
#else
    } else request(p->clip, w);
#endif
}
#endif
static void run_plays(void)
{
    int i;
    u32 now = VB;
    for (i = 0; i < MAX_PLAYS; i++) {
        Play *p = &play[i];
        u32 late;
        if (!p->used || p->due > now) continue;
#if MVC_NK_BYTES
        if (!S->clip_addr[p->clip]) { wait_clip(p); continue; }
#else
        if (!S->clip_addr[p->clip]) {
            if (now - p->due > STALE_FRAMES) { mvc_audio_stats.sfx_missing++; if (S->clip_planned[p->clip]) mvc_audio_stats.miss_planned++; else mvc_audio_stats.miss_unplanned++; mvc_audio_stats.miss_last = p->clip; p->used = 0; continue; }
            request(p->clip, now - p->due);
            continue;
        }
#endif
        late = now - p->due;
        if (late > 1u) { mvc_audio_stats.sfx_late++; mvc_audio_stats.late_frames_sum += late; if (late > mvc_audio_stats.late_frames_max) mvc_audio_stats.late_frames_max = late; }
        else mvc_audio_stats.sfx_ok++;
        start_voice(p); p->used = 0;
    }
}
static void mus_post(unsigned cmd)
{
    u32 w = S->mus_w;
    if (w - S->mus_r >= 8u) { mvc_audio_stats.queue_full++; return; }
    S->mus[w & 7u] = (u16)cmd;
    S->mus_w = w + 1u;
    U(mvc_audio_hot_i) = U(mvc_audio_hot_i) + 1u;
}
static void dispatch(const u8 *mb)
{
    unsigned cls = mb[MB_CLASS], id = mb[MB_ID], slot;
    const Key *k;
    int j;
    mvc_audio_stats.commands++;
    mvc_audio_stats.last_command = cls << 8 | id;
#if MVC_AUDIO_LOG_N
    if (mvc_audio_cmd_count < MVC_AUDIO_LOG_N) mvc_audio_cmd[mvc_audio_cmd_count++] = (mvc_audio_gframe & 0xffffu) << 16 | cls << 8 | id;
#endif
    if (cls == 0xff) {                                 /* control: 05 = stop music; 00 = stop all; the rest (volume, tempo, pan mirror) do not apply to CD music */
        mvc_audio_stats.controls++;
        if (id == 5 || (MVC_MUS07 && id == 7)) mus_post(MUS_STOP);      /* 07, at the end of a round, silences the music within 4 fields and leaves the effects alone (MAME) */
        else if (id == 0) { int n; for (n = 0; n < SFX_SLOTS; n++) if (channel[n].busy) channel_end(n); mus_post(MUS_STOP_ALL); }
        return;
    }
    if (cls == 0 && id >= 1 && id < (MVC_UI_BYTES ? 0x30u : 0x3au)) { mus_post(id); return; }
    if (cls > 8) { mvc_audio_stats.sfx_unknown++; return; }
    slot = cls ? ((cls - 1) & 3) + 1 : 0;
    k = find_key(slot, id);
    if (!k) { mvc_audio_stats.sfx_unknown++; return; }
#if MVC_AUDIO_COMPACT
    {
        const Seg *seg = (const Seg *)((const u8 *)key_table - 32 + be16(k->off));
        for (j = 0; j < k->nseg; j++) add_play(k, &seg[j], mb[MB_PAN]);
    }
#else
    for (j = 0; j < k->nseg && j < 3; j++) add_play(k, &k->seg[j], mb[MB_PAN]);
#endif
}

void mvc_audio_io_write8(unsigned long addr, unsigned long value)
{
    if (addr < 0x618001UL || addr > HANDSHAKE_ADDR || !(addr & 1u)) return;
    if (addr == HANDSHAKE_ADDR) {
        u32 w = pend_w;
        if (value == 0) {
            if (w - pend_r < PENDING_MAX) {
                int i;
                for (i = 0; i < 16; i++) pending[w % PENDING_MAX][i] = mailbox[i];
                pend_w = w + 1u;
            }
        }
        return;
    }
    mailbox[(addr - 0x618001UL) >> 1] = (u8)value;
}

void mvc_audio_frame(void)
{
    int n;
    VB = VB + 1u;
    mvc_audio_stats.frames++;
    if (!bound_m) {
        if (!tab_bind()) { while (pend_r != pend_w) { pend_r = pend_r + 1u; mvc_audio_stats.music_dropped++; } return; }   /* before the table is in: the game's commands are dropped (counted) */
        bound_m = 1;
    }
    while (pend_r != pend_w) { u32 r = pend_r; dispatch(pending[r % PENDING_MAX]); pend_r = r + 1u; }
    run_plays();
    for (n = 0; n < SFX_SLOTS; n++) {
        Channel *c = &channel[n];
#if MVC_LOOP_FADE
        if (c->busy && (c->looping ? voice_fade(n, c) : --c->frames_left == 0)) channel_end(n);
#else
        if (c->busy && !c->looping && --c->frames_left == 0) channel_end(n);
#endif
    }
}
void mvc_audio_match_begin(const u8 roster[4])
{
    int i;
    for (i = 0; i < 4; i++) S->roster[i] = roster[i];
    S->match_seq = S->match_seq + 1u;
    U(mvc_audio_hot_g) = U(mvc_audio_hot_g) + 1u;                 /* after match_seq: a slave that sees the new count sees the new fighters */
}

/* ======================================================================== boot */
static void smpc(unsigned command)
{
    int wait;
    for (wait = 0; wait < 400000 && (SMPC_SF & 1); wait++) ;   /* idle first: a command written while the BIOS polls is lost */
    if (wait >= 400000) mvc_audio_status |= 0x200u;
    if (*(volatile u8 *)0x20100061UL & 0x20) {                 /* a peripheral INTBACK still queued: break it */
        *(volatile u8 *)0x20100001UL = 0x40u; SMPC_SF = 1; SMPC_COM = 0x10u;
        for (wait = 0; wait < 400000 && (SMPC_SF & 1); wait++) ;
    }
    SMPC_SF = 1;
    SMPC_COM = (u8)command;
    for (wait = 0; wait < 400000 && (SMPC_SF & 1); wait++) ;
    if (wait >= 400000) mvc_audio_status |= 0x200u;
}
int mvc_audio_init(const void *table, void *scratch, unsigned long scratch_bytes)
{
    u32 i;
    int n;
    if (scratch_bytes < MVC_AUDIO_BOUNCE) return 0;
    bounce = scratch; bounce_bytes = scratch_bytes;
    if (table) {                                           /* the standalone test: the table is already in memory and stays there */
        const u8 *p = table;
#if MVC_AUDIO_COMPACT
        return 0;  /* Resident PCM requires the disc loader's SCSP placement. */
#else
        if (p[0] != 'M' || p[1] != 'V' || p[2] != 'A' || p[3] != '2') return 0;
#endif
        S->tab_base = (u32)table; S->tab_ready = 1;
    } else { S->tab_ready = 0; }                           /* the runtime: the slave reads SNDTAB.BIN into SCSP RAM at its first disc step */
    mvc_audio_status = 0; mvc_audio_more = 1;
    for (n = 0; n < 3; n++) {
        mvc_audio_status = (mvc_audio_status & 0xff00u) | (u32)(n + 1);
        smpc(SMPC_SNDOFF);
        SCSP_RAM[0] = 0x0007u; SCSP_RAM[1] = 0xfffcu;      /* 68000 reset: stack */
        SCSP_RAM[2] = 0x0000u; SCSP_RAM[3] = 0x0010u;      /* pc */
        SCSP_RAM[8] = 0x60feu;                             /* bra.s to itself */
        smpc(SMPC_SNDON);
        SCSP_MIXER = 0x0200u | 0xfu;                       /* 512 KB RAM, master volume full */
        if (SCSP_RAM[8] == 0x60feu && !(mvc_audio_status & 0x200u)) { mvc_audio_status |= 0x100u; break; }
    }
    for (n = 0; n < 32; n++) for (i = 0; i < 0x18; i += 2) SLOT(n, i) = 0;
    SLOT(0, 0) = KEY_EXECUTE;
    cd_level_now = 0xff;                                   /* the loop above cleared slots 16/17 register 0x16, the CD input send: rewrite it */
    for (i = 0; i < MAX_REQ; i++) S->req[i] = NOCLIP;
    cd_level(fade_level >> 13);
    return 1;
}
#if MVC_SEL_MUSIC
#include "sel_mus_snd.h"
#endif
