/* MvC Saturn sound driver (lane sound, 2026-11-17; two CPU split 2026-11-20): the game's sound mailbox (68000 writes to 0x618000..0x61801f) to SCSP clips and CD audio. No Z80, no 68000 program.
 * Adapted from the AvP Saturn port's saturn/audio/sat_audio.h and sat_audio.c (owner's own code; the header line names the source), changed for MvC: the key is (slot, id),
 * a command starts up to 3 clips with a start delay, the clips of a match are loaded from the disc at match start and anything else on demand, pan is the single byte at
 * word offset 0xe, 'ff 05' stops music. Pack format MVA2: tools/audio/soundpack.py (tables SNDTAB.BIN, clips in SNDnn.BIN files on the disc).
 *
 * Two CPUs (docs/notes/lanes/87-sound.md). AvP runs all of its sound on its one busy CPU because it loads only at stage boundaries. MvC reads the disc in the middle of a fight and the slave is
 * the only CPU that talks to the CD block, so the driver is split along that line and the two halves share one small block that both read and write only through the cache-through alias:
 *   MASTER (game task and the real vblank handler; no disc, no CD block, nothing freed or remapped in the interrupt):
 *       mvc_audio_io_write8   game context, every byte write to 0x618000..0x619fff; queues one block when 0x61801f = 0 is written
 *       mvc_audio_frame       real vblank: dispatch the queued blocks, start SCSP voices, end finished ones, ask the slave for clips and for music
 *   SLAVE (between pictures, never in the interrupt; the only user of GFS and of the CD block):
 *       mvc_audio_service     one bounded step: music commands and the CD state machine, the match plan, one disc read for the match load or a clip on demand
 *       mvc_audio_disc_begin / mvc_audio_disc_end   around every other disc operation of the slave: CD audio is paused before a data read and resumed after
 *       mvc_audio_release     the loader closes the file a match load holds open (it reopens and seeks on the next step)
 *   BOTH: mvc_audio_init once at boot (master, before the slave starts).
 * Counters in mvc_audio_stats; every command that cannot play on time (clip not resident: late; too late: missing; no key: unknown) is counted, never silent. */
#ifndef MVC_AUDIO_H
#define MVC_AUDIO_H

#define MVC_AUDIO_BOUNCE 20480UL           /* 10 sectors: the slave's own disc bounce buffer (sp_bounce) is shared; a clip is read in pieces of this size */

typedef struct MvcAudioDisc {              /* the loader's calls (the table at 0x06013fc0 in saturn/rt/boot.c) */
    long (*open)(const char *name);        /* bytes in the file, negative on failure */
    long (*read)(void *dest, long sectors);/* bytes read (2048 per sector) */
    long (*seek)(long sector);             /* absolute sector of the open file, 0 ok */
    void (*close)(void);
    int (*preempt)(void);                  /* 1 when the master waits for a disc request: a sound step must not start (may be 0) */
#ifdef MVC_AUDIO_NW
    long (*nwbegin)(void *dest, long sectors);   /* lane music2 (104): a read the slave does not wait for (loader entries [4] to [6], -DSAT_LD_NW): begin, poll (1 done, 0 busy, < 0 error), stop */
    long (*nwpoll)(void);
    void (*nwstop)(void);
#endif
} MvcAudioDisc;

#define MVC_SVC_DISC 1u                    /* mvc_audio_service flags: the caller allows a disc read now (no other file open, nothing pending) */
#define MVC_SVC_IDLE 4u                    /* the slave has no load of its own to finish (stage pack, characters): clip reads may start; the table read at boot needs only DISC */
#define MVC_SVC_SLAVEIDLE 8u               /* the call comes from the slave's idle loop (between pictures), not from inside a picture: the music stream refills only then (lane music2, 104) */
#define MVC_SVC_FIGHT 2u                   /* small steps (2 sectors) so that a disc request of the master waits at most one of them */

int mvc_audio_init(const void *tab, void *bounce, unsigned long bounce_bytes);   /* 1 ok. SMPC sound on, SCSP cleared, tables bound */
void mvc_audio_io_write8(unsigned long addr, unsigned long value);
void mvc_audio_frame(void);
void mvc_audio_match_begin(const unsigned char roster[4]);   /* master side: posts the four fighters, the slave plans and loads */
int mvc_audio_match_ready(void);           /* 1 when every planned clip is in SCSP RAM */
int mvc_audio_service(const MvcAudioDisc *d, unsigned flags);
void mvc_audio_disc_begin(void);
void mvc_audio_disc_end(void);
void mvc_audio_release(const MvcAudioDisc *d);
void mvc_audio_resume_music(void);
extern volatile unsigned long mvc_audio_vb, mvc_audio_hot_i, mvc_audio_hot_g;   /* high RAM words the slave polls instead of the cart block (lane sound3): the driver's frame clock, and counters the master bumps when it queues work for the slave */
extern unsigned long mvc_audio_more;
extern volatile unsigned long mvc_audio_old;   /* A/B knob: non-zero = the lane sound2 match load (see mvc_audio.c) */       /* slave only: 1 while it has work that goes on without a master event (then one service call a vblank) */
extern volatile unsigned long mvc_audio_policy;   /* bit 0: CD music plays (0: music commands are dropped and counted) */

typedef struct MvcAudioStats {
    unsigned long commands, sfx_ok, sfx_late, sfx_missing, sfx_stolen, sfx_unknown, music_started, controls, frames, cd_sent, cd_status, last_command;
    unsigned long late_frames_sum, late_frames_max, reads, bytes_read, cache_wait, queue_full, match_clips, match_bytes, match_load_frames, match_planned_bytes, cache_loads, cd_resumes;
    unsigned long cd_pauses, cd_pause_timeouts, music_dropped, preempts, steps, w16, play_frames, gap_frames, gaps, gap_max;
    unsigned long match_kept, miss_planned, miss_unplanned, miss_last, dem_nodisc, dem_noidle, dem_gap, dem_pre;   /* lane sound3: bytes of the shared file kept from the plan before (summed over plans); missing sounds whose clip was still in the plan / not in it; the last missing clip id */
    unsigned long cd_hirq, cd_cr1, cd_cr2, cd_cr3, cd_cr4, cd_last_sent, cd_hist[8];    /* the CD block registers as the slave last read them, the last command sent, the CR1 of the last 8 frames */
} MvcAudioStats;
extern volatile MvcAudioStats mvc_audio_stats;
#ifndef MVC_AUDIO_LOG_N
#define MVC_AUDIO_LOG_N 0
#endif
typedef struct MvcAudioLog { unsigned long frame, due, addr; unsigned short clip, slot, pitch; unsigned char tl, pan; } MvcAudioLog;   /* one per voice started (diagnostic build: -DMVC_AUDIO_LOG_N=1024) */
#if MVC_AUDIO_LOG_N
extern volatile MvcAudioLog mvc_audio_log[MVC_AUDIO_LOG_N];
#endif
extern volatile unsigned long mvc_audio_log_count, mvc_audio_gframe;
extern volatile unsigned char mvc_audio_music_block;
#if MVC_AUDIO_LOG_N
extern volatile unsigned long mvc_audio_cmd[MVC_AUDIO_LOG_N], mvc_audio_cmd_count;
#endif
extern volatile unsigned long mvc_audio_status;
#endif
