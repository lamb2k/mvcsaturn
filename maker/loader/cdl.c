/* cdl.c: see cdl.h. Written from public descriptions only (COMMANDS.txt); no code of Sega's libraries was read or used.
   How it works: the drive plays a range of sectors into partition 0 of the CD block's buffer; each step takes what has arrived. All waiting is counted
   in the drive's own beat (flag SCDQ, every 6.7 to 16.7 ms), so it needs no timer. If the drive stands still before all sectors are there
   (audio code sent a command in between, or a read error), the read starts again at the first missing sector. */
#include "cdl.h"
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
#ifdef CDL_HOST
extern u16 sim_rd(u32), sim_data(void); extern void sim_wr(u32, u16);
#define RD(r) sim_rd(r)
#define WR(r, v) sim_wr(r, (u16)(v))
#define DATA() sim_data()
#define IRQ_OFF(s) ((void)(s))
#define IRQ_ON(s) ((void)(s))
#else
#define RD(r) (*(volatile u16 *)(0x25890000u + (r)))
#define WR(r, v) (*(volatile u16 *)(0x25890000u + (r)) = (u16)(v))
#define DATA() RD(0)
#define IRQ_OFF(s) __asm__ volatile ("stc sr,%0\n\tmov %0,r0\n\tor #0xf0,r0\n\tldc r0,sr" : "=r"(s) : : "r0")
#define IRQ_ON(s) __asm__ volatile ("ldc %0,sr" : : "r"(s))
#endif
#ifndef CDL_BUG
#define CDL_BUG 0       /* 1 to 13: one fault each (13: 1 and 12 together), for the failing controls */
#endif
#define HIRQ 0x08u
#define CR1 0x18u
#define CR2 0x1cu
#define CR3 0x20u
#define CR4 0x24u
enum { CMOK = 1, DRDY = 2, CSCT = 4, ESEL = 0x40, EHST = 0x80, EFLS = 0x200, SCDQ = 0x400 };
enum { S_BUSY, S_PAUSE, S_STANDBY, S_PLAY, S_SEEK, S_SCAN, S_OPEN, S_NODISC, S_RETRY, S_ERROR, S_FATAL };
#define FAD0 (CDL_BUG == 11 ? 0u : 150u)     /* frame address of logical sector 0 */
#define SPIN 400000u         /* reads of HIRQ: far longer than any answer takes */
#define BEAT_MAX 960u        /* beats without a new sector before a new try (6 to 16 s); the third time is an error: at most 48 s and the pauses between */
#define STAND (3u << (q.soft < 6 ? q.soft : 6))      /* beats the drive may stand still before a new try: 3, 6, 12 ... 192 (1 to 3 s), so a drive that is slow to leave PAUSE or spins up gets its time */
#define TRIES 30             /* a new try after a disturbance counts 1, after a read error 6, after a long silence 11 */
#define PER_BEAT 14u         /* commands in one beat: at most 28 in any 6.7 ms; a cautious limit, still to be measured on a console */
#define NAMES 192
typedef struct { char n[12]; u32 fad, size; } Entry;
static Entry dir[NAMES];
static u16 ndir;
static u16 R[4];             /* answer of the last command */
static u16 beats, ncmd, seen; /* beats counted, commands since the last one, beats step() has looked at */
static struct { u32 fad, size, secs, pos; u8 open; } f;
static struct { u32 fad, left; u16 *dest; u16 still, idle, spin; u8 on, tries, soft; u32 dead; long err; int why; } q;     /* the request: next sector wanted, sectors left */
static struct { u32 next, end; u8 on; } p;       /* what the drive was told to read: next sector to come out of the buffer, first one not read */
unsigned short cdl_ahead;
void (*cdl_tick)(void);

static int beat(void)
{
    if (!(RD(HIRQ) & SCDQ)) return 0;
    WR(HIRQ, ~SCDQ); beats++; ncmd = 0;
    return 1;
}
static int flag(u16 m)       /* wait for one of the flags; 0 = it came */
{
    u32 n;
    for (n = 0; n < SPIN; n++) if (RD(HIRQ) & m) return 0;
    return CDL_DEAD;
}
/* One command. `end`: its end flag, cleared before and awaited after (0: none). 0 = done, 1 = the block asks to wait, negative = refused or dead. */
static int cmd(u16 a, u16 b, u16 c, u16 d, u16 end, u16 clear)
{
    u32 n, sr = 0; int r;
    if (CDL_BUG != 10) for (n = 0; ncmd >= PER_BEAT && n < SPIN; n++) beat();
    ncmd++;
    if (CDL_BUG != 9 && flag(CMOK)) return CDL_DEAD;
    IRQ_OFF(sr);
    WR(HIRQ, ~(CMOK | end | clear));
    WR(CR1, a); WR(CR2, b); WR(CR3, c); WR(CR4, d);
    r = flag(CMOK);
    R[0] = RD(CR1); R[1] = RD(CR2); R[2] = RD(CR3); R[3] = RD(CR4);
    IRQ_ON(sr);
    if (r) return r;
    if (R[0] >> 8 == 0xff) return CDL_DRIVE;
    if (R[0] & 0x8000u) { if (end) flag(end); return 1; }
    return end ? flag(end) : 0;
}
static int cmdw(u16 a, u16 b, u16 c, u16 d, u16 end, u16 clear)      /* the same, asked again for up to 60 beats when the block says wait or refuses */
{
    u16 t = beats; int r; u32 n;
    while (((r = cmd(a, b, c, d, end, clear)) == 1 || r == CDL_DRIVE) && (u16)(beats - t) < 60u) { for (n = 0; !beat() && ++n < SPIN;) ; if (n >= SPIN) return CDL_DEAD; }
    return r == 1 ? CDL_DRIVE : r;
}
static u32 at;               /* where the drive's head is, read with the state */
static int state(void)       /* drive state from the periodic answer; only right after a beat, when the registers stand still. -1 = not readable now */
{
    u16 s;
    if (!(RD(HIRQ) & CMOK)) return -1;      /* a command is on its way (audio code) */
    s = RD(CR1) >> 8; at = (u32)(RD(CR3) & 0xff) << 16; (void)RD(CR2); at |= RD(CR4);
    return s == 0xff || (s & 0xa0) != 0x20 ? -1 : s & 15;
}
static int gone(int s) { return CDL_BUG != 7 && (s == S_OPEN || s == S_NODISC || s == S_FATAL); }
static void quiet(void)      /* the drive stops, so that no sector of the old read can come later; play() empties the buffer */
{
    u16 t; u32 n; int s;
    if (!p.on) return;
    p.on = 0;
    cmdw(0x11ff, 0xffff, 0, 0, 0, 0);                              /* pause */
    if (CDL_BUG != 1 && CDL_BUG != 13)
        for (t = beats, n = 0; (u16)(beats - t) < 180u && n < SPIN; n++)
            if (beat()) { n = 0; s = state(); if (s == S_PAUSE || s == S_STANDBY || s == S_ERROR || gone(s)) break; }
}
static int play(u32 fad, u32 n)
{
    int r = CDL_BUG == 2 ? 0 : cmdw(0x4800, 0, 0, 0, ESEL, 0);     /* empty partition 0: audio's pause just after a read can leave one more sector */
    if (!r) r = cmdw((u16)(0x1080u | fad >> 16), (u16)fad, (u16)(0x80u | n >> 16), (u16)n, 0, CSCT);
    if (!r) { p.on = 1; p.next = fad; p.end = fad + n; }
    return r;
}
static int go(void)          /* the drive reads what the request needs */
{
    u32 n = q.left + cdl_ahead, max = f.fad + f.secs - q.fad;
    if (p.on && p.next == q.fad && p.end > q.fad) return 0;        /* it is on it already */
    quiet();
    if (f.secs && n > max) n = max;
    return play(q.fad, n);
}
static int again(int weight)
{
    if ((q.tries += weight) > TRIES) return q.why ? q.why : CDL_READERR;
    p.on = 1; quiet();
    q.still = q.idle = 0;
    return go();
}
static int take(u32 n)       /* n sectors from the buffer to the request's place; 0 done, 1 not now, negative error */
{
    u32 k, c = n * 1024u, m = c * 2; u16 *d = q.dest, w; int r = cmd(0x6300, 0, 0, (u16)n, 0, DRDY | EHST);
    if (r) return r < 0 && r != CDL_DEAD ? 1 : r;
    if (CDL_BUG != 14 && f.open && q.fad + n == f.fad + f.secs && (f.size & 2047u)) m -= 2048u - (f.size & 2047u);      /* nothing is stored behind the last byte of the file */
    if (!(r = flag(DRDY))) {
        for (k = 0; k < m / 2; k++) d[k] = DATA();
        for (; k < c; k++) { w = DATA(); if (k == m / 2 && (m & 1)) *(u8 *)&d[k] = *(u8 *)&w; }
    }
    if (CDL_BUG != 8 && (cmd(0x0600, 0, 0, 0, 0, 0) < 0 || flag(EHST))) return CDL_DEAD;      /* EHST was cleared at the start: some sources set it with the last word, some with this command */
    if (r) return r;
    if (CDL_BUG != 8 && ((u32)(R[0] & 0xff) << 16 | R[1]) != c) return CDL_COUNT;      /* the block's own count of the words moved */
    q.dest = d + c; q.left -= n; q.fad += n; p.next += n; q.still = q.idle = 0; q.tries = q.soft = 0; q.why = 0;
    if (p.next == p.end) p.on = 0;                                 /* all of it is here: the drive stops by itself */
    return 0;
}
static int step(void)        /* 1 all there, 0 on its way, negative error */
{
    int s, r, b;
    if (!q.left) return 1;
    beat(); b = beats != seen; seen = beats;
    if (b) q.dead = 0; else if (++q.dead > SPIN) return CDL_DEAD;
    else if (!(q.dead & 1023u) && (RD(HIRQ) & CMOK)) { (void)RD(CR1); (void)RD(CR2); (void)RD(CR3); (void)RD(CR4); }      /* audio code sends without reading the answer; until it is read there may be no new beat */
    if (b && ++q.still > BEAT_MAX) return (r = again(11)) < 0 ? r : 0;             /* counts on every way through this function, also while the block only says wait or its state cannot be read */
    if ((RD(HIRQ) & CSCT) || q.idle >= STAND || q.spin) {
        WR(HIRQ, ~CSCT); q.spin = 0;
        if ((r = cmd(0x5100, 0, 0, 0, 0, 0)) < 0) return r;
        if (!r && R[3]) {
            u32 n = R[3] < q.left ? R[3] : q.left;
            r = cmd(0x5400, (u16)(n - 1), 0, 0, 0, 0);             /* the address of the last one: an old sector anywhere before it would shift it */
            if (r < 0 && r != CDL_DEAD) r = 1;
            if (!r) r = (CDL_BUG < 12 || CDL_BUG == 14) && ((u32)(R[0] & 0xff) << 16 | R[1]) != q.fad + n - 1 ? CDL_ADDRESS : take(n);
            if (r == CDL_ADDRESS || r == CDL_COUNT) { q.why = r; return (r = again(1)) < 0 ? r : 0; }
            if (r < 0) return r;
            if (r) q.spin = 1;                                     /* the block was not ready: look again without a new flag */
            if (!q.left) return 1;
            if (!r && !p.on) return go();
            return 0;
        }
        if (q.idle >= STAND) { int w = q.soft < 6 ? 1 : 4; q.soft++; return CDL_BUG == 5 ? 0 : (r = again(w)) < 0 ? r : 0; }
    }
    if (!b || (s = state()) < 0) return 0;
    if (gone(s)) return CDL_DRIVE;
    if (s == S_ERROR && CDL_BUG != 6) return (r = again(6)) < 0 ? r : 0;
    if (s == S_PAUSE || s == S_STANDBY) q.idle++;                  /* it stands, and sectors are missing */
    else if (s == S_PLAY) {
        if (at + 8 < q.fad || at > p.end + 8) q.idle++; else q.idle = 0;      /* it plays something else */
    } else q.idle = 0;
    return 0;
}
static int begin(void *dest, u32 fad, u32 n)
{
    int r;
    q.dest = (u16 *)dest; q.fad = fad; q.left = n; q.still = q.idle = 0; q.tries = q.soft = 0; q.why = 0; q.dead = 0; q.err = 0; q.spin = p.on; q.on = 1; seen = beats;
    if (!n) return 0;
    if ((r = go()) < 0) q.err = r;
    return r;
}
static int finish(void)      /* the waiting form */
{
    int r;
    while (!(r = q.err ? (int)q.err : step())) if (cdl_tick) cdl_tick();
    q.on = 0;
    if (r < 0) quiet();
    return r;
}
long cdl_nwbegin(void *dest, long n)
{
    u32 left = f.secs - f.pos;
    if (!f.open) return CDL_NOTOPEN;
    if (q.on) return CDL_BUSY;
    if (n < 0) return CDL_FORMAT;
    if ((u32)n > left) n = (long)left;
    return begin(dest, f.fad + f.pos, (u32)n);
}
long cdl_nwpoll(void)
{
    int r;
    if (!f.open) return CDL_NOTOPEN;
    if (!q.on) return 1;
    if (q.err) return q.err;
    r = step();
    f.pos = q.fad - f.fad;
    if (r > 0) q.on = 0;
    if (r < 0) q.err = r;
    return r;
}
unsigned short cdl_beats(void) { return beats; }     /* for a waiting display */
void cdl_nwstop(void) { q.on = 0; q.err = 0; quiet(); }
long cdl_read(void *dest, long n)
{
    u32 from = f.pos, e; int r;
    if ((r = (int)cdl_nwbegin(dest, n)) == CDL_NOTOPEN || r == CDL_BUSY || r == CDL_FORMAT) return r;
    r = finish();
    if (r < 0) return r;
    f.pos = q.fad - f.fad;
    e = f.pos * 2048u; if (e > f.size) e = f.size;
    return (long)(from * 2048u < e ? e - from * 2048u : 0);
}
long cdl_seek(long s)
{
    if (!f.open) return CDL_NOTOPEN;
    if (q.on && !q.err) return CDL_BUSY;
    if (s < 0 || (u32)s > f.secs) return CDL_FORMAT;
    q.on = 0; q.err = 0; f.pos = (u32)s;
    return s;
}
long cdl_open(const char *name)
{
    u16 i; int k;
    if (f.open && CDL_BUG != 4) return CDL_INUSE;
    for (i = 0; i < ndir; i++) {
        for (k = 0; k < 12 && dir[i].n[k] == name[k] && name[k]; k++) ;
        if (k == 12 ? !name[12] : dir[i].n[k] == name[k]) break;
    }
    if (i == ndir) return CDL_NOFILE;
    f.fad = dir[i].fad; f.size = dir[i].size; f.secs = (f.size + 2047u) >> 11; f.pos = 0; f.open = 1;
    return (long)f.size;
}
void cdl_close(void)
{
    if (CDL_BUG == 3 && q.on) { q.on = 0; return; }
    q.on = 0; q.err = 0; quiet(); f.open = 0;
}
static u32 be32(const u8 *b) { return (u32)b[0] << 24 | (u32)b[1] << 16 | (u32)b[2] << 8 | b[3]; }
long cdl_init(void *sec)
{
    const u8 *b = (const u8 *)sec;
    u32 lba, end, o; int r, k;
    ndir = 0; f.open = 0; f.secs = 0; q.on = 0; p.on = 0; ncmd = 0;
    WR(HIRQ, ~EFLS); if ((r = cmdw(0x7500, 0, 0, 0, 0, 0)) < 0) return r;       /* stop a file read of the start program */
    flag(EFLS);                                                                /* awaited, but without it the start goes on: nothing below needs that file */
    if ((r = cmdw(0x0400, 0, 0, 0x040f, 0, 0)) < 0) return r;                  /* drive settings: standard */
    if ((r = cmdw(0x0600, 0, 0, 0, 0, 0)) < 0) return r;                       /* end a transfer */
    if ((r = cmdw(0x48fc, 0, 0, 0, ESEL, 0)) < 0) return r;                    /* buffer and filters to their start state */
    if ((r = cmdw(0x6000, 0, 0, 0, ESEL, 0)) < 0) return r;                    /* 2048 bytes a sector */
    if ((r = cmdw(0x3000, 0, 0, 0, ESEL, 0)) < 0) return r;                    /* drive to filter 0, which feeds partition 0 */
    /* ISO 9660 (ECMA-119): sector 16 is the volume descriptor, the root directory's record stands at byte 156 */
    begin(sec, FAD0 + 16u, 1); if ((r = finish()) < 0) return r;
    if (b[0] != 1 || b[1] != 'C' || b[2] != 'D' || b[3] != '0' || b[4] != '0' || b[5] != '1') return CDL_FORMAT;
    lba = FAD0 + be32(b + 156 + 6); end = lba + (be32(b + 156 + 14) + 2047u) / 2048u;
    for (; lba < end; lba++) {
#if CDL_DIR_AHEAD        /* the folder's sectors lie side by side: one read command for all of them */
        cdl_ahead = (unsigned short)(end - lba - 1);
#endif
        begin(sec, lba, 1); if ((r = finish()) < 0) return r;
        for (o = 0; o < 2048u && b[o]; o += b[o]) {
            const u8 *e = b + o; Entry *d = dir + ndir;
            if (o + b[o] > 2048u || b[o] < 34u) return CDL_FORMAT;
            if (e[25] & 0x82u) continue;                                       /* a folder, or a file in several parts */
            for (k = 0; k < e[32] && e[33 + k] != ';' && k < 12; k++) d->n[k] = (char)e[33 + k];
            if (k < e[32] && e[33 + k] != ';') continue;                       /* longer than 8.3 */
            if (ndir >= NAMES) return CDL_FORMAT;
            if (k < 12) d->n[k] = 0;
            d->fad = FAD0 + be32(e + 6); d->size = be32(e + 14); ndir++;
        }
    }
#if CDL_DIR_AHEAD
    cdl_ahead = 0;
#endif
    return 0;
}
