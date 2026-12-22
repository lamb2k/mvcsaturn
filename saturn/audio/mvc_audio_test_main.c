/* Standalone proof image for mvc_audio.c (lane sound). Adapted from the AvP Saturn port's saturn/audio/standalone_main.c (owner's code) and from this repo's saturn/rt/boot.c
 * (the loader's four disc calls over Sega's GFS, the same ones the game's loader uses). Replays a script of the game's own sound commands (game frame, class, id, pan; recorded from
 * MAME's 0x618000 writes) through the mailbox hook, one block per entry as the 68000 writes it, plus a match begin (the four fighters) at its own frame. The match's clips and any
 * clip that is not resident are read from the disc (SNDnn.BIN) by mvc_audio_service in this loop, like the loader's idle loop would. Time is the SH-2 free running timer: one
 * game frame is 1/59.637 s, and frames that passed while a disc read was blocking are run one after the other (the game's catch-up). script.inc is made by mvc_audio_test.py
 * and kept out of git. */
#include "mvc_audio.h"
#include "SEGA_GFS.H"
extern unsigned char __bss_start[], __bss_end[];
typedef struct Row { unsigned long frame, kind, a, b, c, d; } Row;
static const Row script[] = {
#include "script.inc"
};
#define ROWS (sizeof script / sizeof script[0])
#define TVMD (*(volatile unsigned short *)0x25F80000UL)
#define FRTH (*(volatile unsigned char *)0xFFFFFE12UL)
#define FRTL (*(volatile unsigned char *)0xFFFFFE13UL)
#define TCR (*(volatile unsigned char *)0xFFFFFE16UL)
#define TAB_ADDR 0x06060000UL
#define BOUNCE_ADDR 0x06070000UL
#define TICKS_PER_FRAME 3751UL          /* phi/128 = 223.7 kHz (phi 28.636 MHz) / 59.637 Hz */
volatile unsigned long audio_done, audio_frame_now, audio_init_ok, audio_tab_bytes, audio_service_calls, audio_service_busy, audio_rows_sent, audio_lost_frames_max;
volatile unsigned long audio_match_ready_frame, audio_gfs_status, audio_tab_status;
typedef struct Event { unsigned long on_frame, off_frame, slot, word0, sa_low, tl, pan, fns; } Event;
#define EVENTS 1024
volatile Event audio_events[EVENTS];
volatile unsigned long audio_event_count;
volatile unsigned long audio_cd_status_frames[16], audio_cd_fad_first, audio_cd_fad_last, audio_cd_track, audio_cd_level_l, audio_cd_level_r;
volatile unsigned long audio_cd_gaps, audio_cd_gap_frames, audio_cd_max_gap_frames;
#define SLOT(n, r) (*(volatile unsigned short *)(0x25B00000UL + 0x20UL * (n) + (r)))
#define CD_CR1 (*(volatile unsigned short *)0x25890018UL)
#define CD_CR2 (*(volatile unsigned short *)0x2589001CUL)
#define CD_CR3 (*(volatile unsigned short *)0x25890020UL)
#define CD_CR4 (*(volatile unsigned short *)0x25890024UL)
#define KEY_ON 0x0800u
static signed short open_event[16];
static unsigned char gfs_work[GFS_WORK_SIZE(1)];
static GfsDirTbl dir;
#define NAMES 64
static GfsDirName names[NAMES];
static GfsHn ld_h;
static Sint32 ld_ss;
/* the loader's four calls, as saturn/rt/boot.c */
static long ld_open(const char *name)
{
    Sint32 id, n, last;
#ifdef NO_GFS_RESET      /* the runtime's loader (saturn/rt/boot.c): GFS_Init once, no GFS_Reset after a close */
    static int inited;
    if (!inited) { GFS_DIRTBL_TYPE(&dir) = GFS_DIR_NAME; GFS_DIRTBL_DIRNAME(&dir) = names; GFS_DIRTBL_NDIR(&dir) = NAMES; if (GFS_Init(1, gfs_work, &dir) < 0) return -1; inited = 1; }
#else
    GFS_DIRTBL_TYPE(&dir) = GFS_DIR_NAME; GFS_DIRTBL_DIRNAME(&dir) = names; GFS_DIRTBL_NDIR(&dir) = NAMES;
    if (GFS_Init(1, gfs_work, &dir) < 0) return -1;
#endif
    id = GFS_NameToId((Sint8 *)name);
    if (id < 0) return -2;
    ld_h = GFS_Open(id);
    if (!ld_h) return -3;
    GFS_GetFileSize(ld_h, &ld_ss, &n, &last);
    GFS_SetTmode(ld_h, GFS_TMODE_CPU);
    return (long)(n - 1) * ld_ss + last;
}
static long ld_read(void *dest, long sectors) { return (long)GFS_Fread(ld_h, sectors, dest, ld_ss * sectors); }
static long ld_seek(long sector) { return ld_h ? (long)GFS_Seek(ld_h, (Sint32)sector, GFS_SEEK_SET) : -1; }
#ifdef NO_GFS_RESET
static void ld_close(void) { if (ld_h) GFS_Close(ld_h); ld_h = 0; }
#else
static void ld_close(void) { if (ld_h) GFS_Close(ld_h); ld_h = 0; GFS_Reset(); }
#endif
static const MvcAudioDisc ops = { ld_open, ld_read, ld_seek, ld_close, 0 };

static unsigned long cd_gap_open;
static void watch_chips(unsigned long f)
{
    int n;
    unsigned status = (CD_CR1 >> 8) & 0xfu;
    audio_cd_status_frames[status]++;
    if (status == 3 || status == 4) {
        unsigned long fad = ((unsigned long)(CD_CR3 & 0xff) << 16) | CD_CR4;
        if (!audio_cd_fad_first) { audio_cd_fad_first = fad; audio_cd_track = CD_CR2; }
        audio_cd_fad_last = fad;
        if (cd_gap_open) { audio_cd_gaps++; audio_cd_gap_frames += cd_gap_open; if (cd_gap_open > audio_cd_max_gap_frames) audio_cd_max_gap_frames = cd_gap_open; cd_gap_open = 0; }
    } else if (audio_cd_fad_first) cd_gap_open++;
    audio_cd_level_l = SLOT(16, 0x16); audio_cd_level_r = SLOT(17, 0x16);
    for (n = 0; n < 16; n++) {
        int on = (SLOT(n, 0) & KEY_ON) != 0;
        int i = open_event[n] - 1;
        if (on && i < 0 && audio_event_count < EVENTS) {
            volatile Event *e = &audio_events[audio_event_count++];
            e->on_frame = f; e->off_frame = 0; e->slot = (unsigned long)n; e->word0 = SLOT(n, 0); e->sa_low = SLOT(n, 2);
            e->tl = SLOT(n, 0x0c); e->pan = SLOT(n, 0x16); e->fns = SLOT(n, 0x10);
            open_event[n] = (signed short)audio_event_count;
        } else if (!on && i >= 0) {
            audio_events[i].off_frame = f;
            open_event[n] = 0;
        }
    }
}
/* One block as the 68000's sender writes it (bytes to the odd addresses, class at 0x618001, id at 0x618003, pan at 0x61800f), then the handshake write. */
static void send_block(const Row *r)
{
    int i;
    for (i = 0; i < 15; i++) mvc_audio_io_write8(0x618001UL + 2UL * (unsigned long)i, 0);   /* not 0x61801f: that is the handshake */
    mvc_audio_io_write8(0x618001UL, r->a);
    mvc_audio_io_write8(0x618003UL, r->b);
    mvc_audio_io_write8(0x61800fUL, r->c);
    mvc_audio_io_write8(0x61801fUL, 0);
}
static unsigned long last_frt, acc;
static unsigned long frames_elapsed(void)
{
    unsigned long cur = ((unsigned long)FRTH << 8); cur |= FRTL;
    acc += (cur - last_frt) & 0xffffUL; last_frt = cur;
    return acc / TICKS_PER_FRAME;
}
static long load_tab(void)
{
    long bytes = ld_open("SNDTAB.BIN"), got;
    if (bytes < 0) return bytes;
    got = ld_read((void *)TAB_ADDR, (bytes + 2047) / 2048);
    ld_close();
    audio_tab_bytes = (unsigned long)bytes;
    return got < bytes ? -9 : 0;
}
void start(void) __attribute__((section(".text.start")));
void start(void)
{
    unsigned long gf = 0, row = 0;
    unsigned char *z;
    for (z = __bss_start; z < __bss_end; z++) *z = 0;
    TCR = 2; /* tick every 128 clocks */
    TVMD = 0x8000;
    audio_tab_status = (unsigned long)load_tab();
    if (audio_tab_status == 0) audio_init_ok = (unsigned long)mvc_audio_init((const void *)TAB_ADDR, (void *)BOUNCE_ADDR, MVC_AUDIO_BOUNCE);
    last_frt = ((unsigned long)FRTH << 8); last_frt |= FRTL;
    for (;;) {
        unsigned long now = frames_elapsed();
        if (now > gf + audio_lost_frames_max) audio_lost_frames_max = now - gf;
        while (gf < now) {
            while (row < ROWS && script[row].frame <= gf) {
                const Row *r = &script[row++];
                if (r->kind == 0) send_block(r);
                else { unsigned char ro[4]; ro[0] = (unsigned char)r->a; ro[1] = (unsigned char)r->b; ro[2] = (unsigned char)r->c; ro[3] = (unsigned char)r->d; mvc_audio_match_begin(ro); }
                audio_rows_sent = row;
            }
            audio_frame_now = gf;
            mvc_audio_frame();
            if (mvc_audio_match_ready() && !audio_match_ready_frame && row > 0) audio_match_ready_frame = gf + 1;
            watch_chips(gf);
            if (row >= ROWS && gf > script[ROWS - 1].frame + 360) audio_done = 1;
            gf++;
        }
        audio_service_calls++;
        if (mvc_audio_service(&ops, MVC_SVC_DISC | MVC_SVC_IDLE)) audio_service_busy++;
    }
}
