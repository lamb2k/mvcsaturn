/* Loader: the BIOS reads 0.BIN to 0x06004000 and runs it (lane platform). Boot display, clock change, 4 MB cart bring-up and GFS file loads are AvP saturn/rt/boot.c
   (our own code), cut down to the MvC files: LW.BIN to low RAM, CART.BIN (program ROM image) to the cart, RT.BIN (runtime and hot code) to 0x06014000. */
#ifndef SAT_LW_BASE
#define SAT_LW_BASE 0x00250000u   /* low RAM code base: the jump table window 0x200000..SAT_LW_BASE-1 holds OPX.BIN (build.py --lw-base) */
#endif
#include "cdl.h"          /* our own disc reader in place of SEGA_GFS.H, LIBCD, LIBSGL and SEGA_SYS */
#include "gfx/sat_vdp2_cfg.h"
#define LOADER_DIAG ((volatile unsigned long *)0x06013fe0u)
#define ENTRY 0x06014000u
extern unsigned char _bstart, _bend;
/* ---- boot display (hardware bring-up, hwboot lane 2026-11-10) ----
   The BIOS leaves its SEGA logo up until the runtime's first picture, and a failure here used to spin with the logo still showing. From the first
   instruction of this file the screen is ours: VDP2's back screen in per-line mode shows one band per boot step (a white 2-line tick moves inside
   the current band while a file is read), the bottom stripes hold a 16 bit value (white = 1, black = 0, most significant bit on top), and a
   failure turns the current band red (exception: magenta) and flashes the whole screen with the code. The runtime reaches this through
   DIAG_API (stage, fatal, done) until its own first picture. No scroll screen, sprite or SGL is used; VDP2 registers are write-only, so none is saved. */
#define V2R(o) (*(volatile unsigned short *)(0x25f80000u + (o)))
#define DIAG_TAB ((volatile unsigned short *)0x25e7fe00u)   /* last 512 bytes of VDP2 VRAM: back screen table, one colour per line */
#define DIAG_API ((volatile unsigned long *)0x06013fa0u)    /* 0 stage(colour or 0), 1 fatal(code, detail), 2 done(restore), 3 active, 4 reinit (after the runtime's VRAM clear) */
#define DIAG_LINES 224
#define DIAG_BANDS 22
#define DIAG_CODE_TOP 150
#define C_BLACK 0x0000u
#define C_GREY 0x4631u
#define C_RED 0x001fu
#define C_GREEN 0x03e0u
#define C_BLUE 0x7c00u
#define C_YELLOW 0x03ffu
#define C_CYAN 0x7fe0u
#define C_MAGENTA 0x7c1fu
#define C_WHITE 0x7fffu
static unsigned short diag_col[DIAG_BANDS + 1];
static int diag_active, diag_seq, diag_cur, diag_ticks, diag_mark;
static unsigned diag_info_value;
static void diag_fill(int a, int b, unsigned short c) { for (; a < b && a < DIAG_LINES; a++) DIAG_TAB[a] = c; }
static void diag_band(int k, unsigned short c) { if (k < DIAG_BANDS) diag_fill(1 + 6 * k, 6 + 6 * k, c); }
static void diag_code(unsigned v)
{
    int i;
    diag_info_value = v;
    for (i = 0; i < 16; i++) {
        diag_fill(DIAG_CODE_TOP + 4 * i, DIAG_CODE_TOP + 4 * i + 3, ((v >> (15 - i)) & 1) ? C_WHITE : C_BLACK);
        diag_fill(DIAG_CODE_TOP + 4 * i + 3, DIAG_CODE_TOP + 4 * i + 4, C_GREY);
    }
}
static void diag_render(unsigned code)
{
    int k;
    diag_fill(0, DIAG_LINES, C_GREY);
    for (k = 0; k < diag_seq && k < DIAG_BANDS; k++) diag_band(k, diag_col[k]);
    diag_code(code);
}
static void diag_wait(int frames)
{
    while (frames-- > 0) { while (V2R(0x04) & 8) ; while (!(V2R(0x04) & 8)) ; }
}
static void diag_stage_k(unsigned long colour, unsigned long unused)
{
    unsigned short c = (unsigned short)colour;
    (void)unused;
    if (!diag_active) return;
    if (!c) c = (diag_seq & 1) ? C_BLUE : C_GREEN;
    diag_cur = diag_seq;
    if (diag_seq < DIAG_BANDS) diag_col[diag_seq] = c;
    diag_band(diag_seq, c);
    diag_seq++;
    diag_ticks = 0; diag_mark = -1;
}
static void diag_tick(void)
{
    int top, k = diag_cur;
    if (!diag_active || k >= DIAG_BANDS) return;
    top = 1 + 6 * k;
    if (diag_mark >= 0) diag_fill(top + diag_mark, top + diag_mark + 2, diag_col[k]);
    diag_mark = 2 * (diag_ticks++ & 1);
    diag_fill(top + diag_mark, top + diag_mark + 2, C_WHITE);
}
static void diag_info(unsigned v) { if (diag_active) diag_code(v); }
static unsigned short diag_tvmd = 0x8000;   /* 320 wide until clock_352 */
static void diag_takeover(void)
{
    V2R(0x20) = 0;                        /* BGON: no scroll screen */
    V2R(0xf0) = 0; V2R(0xf2) = 0; V2R(0xf4) = 0; V2R(0xf6) = 0;   /* PRISA-D: sprite priority 0 hides the logo's VDP1 sprites */
    V2R(0xec) = 0;                        /* CCCTL */
    V2R(0x10) = 0xffff; V2R(0x12) = 0xffff; V2R(0x14) = 0xffff; V2R(0x16) = 0xffff;   /* VRAM cycle patterns: no layer reads VRAM, so none can show (the runtime's init leaves its own) */
    V2R(0x18) = 0xffff; V2R(0x1a) = 0xffff; V2R(0x1c) = 0xffff; V2R(0x1e) = 0xffff;
    V2R(0x00) = diag_tvmd;                /* TVMD: display on, 320 x 224 (352 x 224 after the clock change) */
    V2R(0xac) = 0x8003;                   /* BKTAU: per-line back screen, table at VRAM 0x7fe00 */
    V2R(0xae) = 0xff00;                   /* BKTAL */
}
#ifdef SAT_BOOT_LABEL
#include "gfx/boot_label.h"
static const unsigned char boot_texture[] = {
#include "loading_texture.inc"
};
static void boot_label_show(void)
{
    volatile unsigned short *names = (volatile unsigned short *)0x25e1e000u;
    volatile unsigned short *cells = (volatile unsigned short *)0x25e00000u;
    unsigned i;
    V2R(0x20) = 0;
    V2R(0x0e) = SAT_V2_RAMCTL;
    V2R(0x10) = SAT_CYC_A0L; V2R(0x12) = SAT_CYC_A0U;
    V2R(0x14) = SAT_CYC_A1L; V2R(0x16) = SAT_CYC_A1U;
    V2R(0x18) = SAT_CYC_B0L; V2R(0x1a) = SAT_CYC_B0U;
    V2R(0x1c) = SAT_CYC_B1L; V2R(0x1e) = SAT_CYC_B1U;
    V2R(0x2a) = SAT_V2_CHCTLB; V2R(0x36) = SAT_V2_PNC3;
    V2R(0x3a) = SAT_V2_PLSZ; V2R(0x3c) = 0;
    V2R(0x4c) = SAT_V2_MPAB3; V2R(0x4e) = SAT_V2_MPCD3;
    V2R(0x94) = 0; V2R(0x96) = 0;  /* NBG3 scroll origin */
    V2R(0xd2) = 0; V2R(0xe4) = 0; /* NBG3 window / colour RAM offset */
    V2R(0xfa) = 0x0700;
    for (i = 0; i < 16; i++) cells[i] = 0;
    for (i = 0; i < 64 * 64; i++) names[i] = 0;
    boot_label_draw(boot_texture, diag_tvmd == 0x8000 ? 14 : 16);
    V2R(0xac) = 3; V2R(0xae) = 0xffff;
    *(volatile unsigned short *)0x25e7fffeu = 0;
    V2R(0x20) = 8;
}
#endif
static void diag_init(void)
{
    diag_takeover();
    diag_fill(0, DIAG_LINES, C_GREY);
#ifdef SAT_BOOT_LABEL
    boot_label_show();
#endif
    diag_active = 1;
    DIAG_API[0] = (unsigned long)diag_stage_k;
    DIAG_API[3] = 1;
}
static void diag_slave_k(unsigned long which, unsigned long b)   /* marks between the bands and the stripes: 1 the slave runs (yellow block), 2 the master woke it (white block), 3.. one line each, first vblank only: 3 entered, 4 after sat_gfx_vblank, 5 held-path test, 6 wake sent, 7 layers done, 8 f_e0e done, 9 handler end */
{
    static const unsigned short col[11] = { 0, 0, 0, C_RED, C_GREEN, C_BLUE, C_CYAN, C_MAGENTA, C_YELLOW, C_WHITE, C_RED };
    (void)b;
    if (!diag_active) return;
    if (which == 1) diag_fill(134, 138, C_YELLOW);
    else if (which == 2) diag_fill(138, 142, C_WHITE);
    else if (which >= 3 && which < 10) diag_fill(140 + (int)which, 141 + (int)which, col[which]);
    else if (which == 10) diag_fill(132, 134, col[10]);
    else if (which == 11) diag_fill(128, 130, C_CYAN);
    else if (which == 12) diag_fill(126, 128, C_MAGENTA);
    else if (which == 13) diag_fill(124, 126, C_WHITE);
    else if (which == 14) diag_fill(122, 124, C_GREEN);
    else if (which == 15) diag_fill(120, 122, C_RED);
    else if (which == 16) diag_fill(118, 120, C_YELLOW);
    else if (which == 17) diag_fill(116, 118, C_CYAN);
    else if (which == 18) diag_fill(114, 116, C_MAGENTA);
}
static void diag_reinit_k(unsigned long a, unsigned long b)   /* the runtime's graphics init cleared VRAM and the registers: take the screen back, bands and stripes as they were */
{
    (void)a; (void)b;
    if (!diag_active) return;
    diag_takeover();
    diag_render(diag_info_value);
#ifdef SAT_BOOT_LABEL
    boot_label_show();
#endif
}
static void diag_fail(unsigned code, unsigned short colour, unsigned extra)
{
    LOADER_DIAG[0] = 0x4156504c; LOADER_DIAG[1] = code; LOADER_DIAG[2] = extra;
    if (!diag_active) for (;;) __asm__ volatile ("nop");
    __asm__ volatile ("ldc %0,sr" : : "r"(0xf0));
#ifdef SAT_BOOT_LABEL
    diag_takeover();  /* the original fatal stripes own the screen */
#endif
    if (diag_cur < DIAG_BANDS) diag_col[diag_cur] = colour;
    for (;;) {
        diag_render(code); diag_fill(136, 146, colour); diag_wait(240);
        if (extra) { diag_render(extra & 0xffffu); diag_fill(136, 146, C_YELLOW); diag_wait(240); }
    }
}
static void diag_fatal_k(unsigned long code, unsigned long detail)   /* the runtime's sat_fatal, before its first picture */
{
    diag_fail((unsigned)((code & 0xff) << 8 | (detail & 0xff)), code >= 0xf0 ? C_MAGENTA : C_RED, (unsigned)detail & 0xffffu);
}
static void diag_done_k(unsigned long restore, unsigned long b)   /* the boot display ends; restore != 0: after the runtime's graphics init, put back the two registers this file changed that it set (TVMD, back screen table); the rest it rewrites every frame */
{
    (void)b;
    if (restore) {   /* what sat_gfx_init set and diag_takeover changed (values from sat_gfx_init; BACKCOL 0x7fffe) */
        V2R(0x00) = 0x8101; V2R(0xac) = 3; V2R(0xae) = 0xffff;
        V2R(0x10) = SAT_CYC_A0L; V2R(0x12) = SAT_CYC_A0U; V2R(0x14) = SAT_CYC_A1L; V2R(0x16) = SAT_CYC_A1U;   /* the access cycles of saturn/gfx/sat_vdp2_cfg.h */
        V2R(0x18) = SAT_CYC_B0L; V2R(0x1a) = SAT_CYC_B0U; V2R(0x1c) = SAT_CYC_B1L; V2R(0x1e) = SAT_CYC_B1U;
    }
    diag_active = 0; DIAG_API[3] = 0;
}
static void diag_exc_c(unsigned long pc, unsigned long vec) { diag_fail(0xfe00u | (unsigned)vec, C_MAGENTA, (unsigned)pc & 0xffffu); }
__asm__(".text\n.align 2\n"
        ".global _diag_exc4\n_diag_exc4: mov.l @r15,r4\n bra 9f\n mov #4,r5\n"
        ".global _diag_exc6\n_diag_exc6: mov.l @r15,r4\n bra 9f\n mov #6,r5\n"
        ".global _diag_exc9\n_diag_exc9: mov.l @r15,r4\n bra 9f\n mov #9,r5\n"
        ".global _diag_exc10\n_diag_exc10: mov.l @r15,r4\n mov #10,r5\n"
        "9: mov.l 1f,r0\n jmp @r0\n nop\n.align 2\n1: .long _diag_exc_tramp\n");
extern void diag_exc4(void), diag_exc6(void), diag_exc9(void), diag_exc10(void);
void diag_exc_tramp(unsigned long pc, unsigned long vec) { diag_exc_c(pc, vec); }
static void halt(unsigned long s, unsigned long d)
{
    diag_fail((unsigned)s, C_RED, (unsigned)d & 0xffffu);
}
#define LOAD_CHUNK 128
static void clock_352(void)
{
    void (*chgsysck)(unsigned long) = *(void (**)(unsigned long))0x06000320u;
    unsigned o;
    chgsysck(1);
    /* SGL's slInitSystem writes every VDP2 register (all zero but the ones it uses); the runtime sets only what it uses and relies on the rest being zero, which the
       clock change's reset gives on the console only if it really resets them: write the zeros (not TVMD, the read-only status registers, or EXTEN/VRSIZE kept at 0). */
    V2R(0x02) = 0; V2R(0x06) = 0;
    for (o = 0x0e; o < 0x120; o += 2) V2R(o) = 0;
    /* lane stagebg: the zeros above are wrong for the four coordinate increment registers of NBG0 and NBG1 (ZMXIN0 0x78, ZMYIN0 0x7c, ZMXIN1 0x88, ZMYIN1 0x8c): 1.0 is integer part 1, fraction 0 (SGL and AvP's
       kit layout both write it). With 0 the layer steps 0 pixels per dot and draws its first cell everywhere (Ymir: flat colour for NBG0 and NBG1, RUNTIME 65); Yaba treats 0 as 1.0, so no earlier run showed it. */
    V2R(0x78) = 1; V2R(0x7c) = 1; V2R(0x88) = 1; V2R(0x8c) = 1;
    diag_tvmd = 0x8101;                                 /* SGL's TVMD for 352 x 224 NTSC */
    diag_reinit_k(0, 0);                                /* the chips were reset: the display again, 352 wide */
    diag_info(0x4001u);                                 /* 4001: the BIOS clock change returned */
}
static void spin(unsigned long n) { while (n--) __asm__ volatile ("nop"); }

#include "ee_check.h"
#include "slow_note.h"
static unsigned long boot_size[8];
static long ld_size, ld_total;                          /* of the last load(): the size the directory gives, the bytes really read */
static void load(const char *name, void *dest, unsigned long code)
{
    long size = cdl_open(name), left, got;
    unsigned char *d = (unsigned char *)dest;
    if (size < 0) halt(code | (size == CDL_NOFILE ? 1 : 2), (unsigned long)size);
    ld_size = size; ld_total = 0;
    cdl_ahead = 0xffff;                                  /* one long read of the whole file */
    for (left = (size + 2047) / 2048; left > 0; ) {
        long c = left > LOAD_CHUNK ? LOAD_CHUNK : left;
        long want = size - ld_total; if (want > 2048 * c) want = 2048 * c;
        got = cdl_read(d, c);
        if (got != want) { cdl_close(); halt(code | 3, (unsigned long)got); }      /* also a read that came back too short */
        slow_ok();
        d += 2048 * c; left -= c; ld_total += got;
        diag_tick();
    }
    cdl_close();
    cdl_ahead = 0;
    LOADER_DIAG[3] = code; boot_size[code >> 8] = (unsigned long)ld_total;
}
/* Loader services for the runtime (lane gfx 2): the loader stays resident below ENTRY, so the runtime's slave can read a disc file in pieces (VDP2 packs, STAGES.md) with the same GFS
   calls the boot uses. Table at 0x06013fc0: [0] open(name) -> bytes, or a negative code; [1] read(dest, sectors) -> bytes read; [2] close(). One file at a time, CPU transfer mode
   (polled: no CD interrupt is used). GFS_Init runs once, in the boot on the master (lane hwmodel2): GFS_Init writes the SCU interrupt mask register (0x25fe00a0 = all masked but the CD block), which is one register shared by both SH-2s, so an open that called it from the runtime's slave masked the master's vblank interrupt (RUNTIME 58). The boot no longer resets GFS and ld_open/ld_close do not init or reset it (-DSAT_LD_LEGACY: the old behaviour, a test switch). */
#define LOADER_API ((volatile unsigned long *)0x06013fc0u)
/* The cart test of AvP and our kit (sat_cart_soak.c): four blocks of 64 KB, one bit pattern each, written past the cache and read back through it, as the game reads the cart.
   Nothing is loaded there yet. Returns 1 if a word came back wrong. */
#define SOAK_WORDS 0x4000u
static int cart_soak(void)
{
    volatile unsigned long *w = (volatile unsigned long *)0x22700000u, *r = (volatile unsigned long *)0x02700000u;
    unsigned long bad = 0, x = 0;
    unsigned b, i;
    for (b = 0; b < 4; b++, w += SOAK_WORDS, r += SOAK_WORDS, x += 0x55555555u) {
        for (i = 0; i < SOAK_WORDS; i++) w[i] = (i * 0x9e3779b9u) ^ x;
        for (i = 0; i < SOAK_WORDS; i++) bad |= r[i] ^ ((i * 0x9e3779b9u) ^ x);
    }
    *(volatile unsigned char *)0xfffffe92 |= 0x10;      /* cache purge, so no line of this test outlives it */
    return bad != 0;
}
#include "boot_sums.h"
#ifdef SAT_BOOT_LABEL
#include "cart_note.h"
#endif
#if MVC_READ_AHEAD      /* off by default. Without it every read is a play command of its own and the drive starts again for each one. On: a read of MVC_READ_AHEAD sectors or more lets the drive read on to the end of the file, at most AHEAD_MOST sectors (the CD block holds 200); the reads that follow take theirs from its buffer */
#define AHEAD_MOST 180
static unsigned char ahead_no;
static long ahead_open(const char *name)
{
    long r = cdl_open(name);
#if MVC_AHEAD_NO_PARTS      /* OVL.BIN's parts are single: nobody takes the sectors read on */
    if (r >= 0) ahead_no = name[0] == 'O';
#endif
    return r;
}
static long ahead_read(void *dest, long n)
{
    long r;
    cdl_ahead = n >= MVC_READ_AHEAD && n < AHEAD_MOST && !ahead_no ? AHEAD_MOST - n : 0;
    r = cdl_read(dest, n);
    cdl_ahead = 0;      /* reads that do not wait ask for their own sectors only */
    return r;
}
#endif
#if MVC_CART_PARTS      /* off by default: most of CART.BIN is one repeated value. Only the other parts are read, the Saturn writes the rest; boot_check's sum over the whole memory stays */
#include "cart_parts.h"
static const struct { unsigned short at, n; unsigned long v; } cart_part[CART_NPARTS] = { CART_LIST };
static void load_cart(void)
{
    unsigned k;
    long size = cdl_open("CART.BIN");
    if (size < 0) halt(0x200 | (size == CDL_NOFILE ? 1 : 2), (unsigned long)size);
    if (size != CART_SECS * 2048l) { cdl_close(); halt(0x204, (unsigned long)size >> 11); }
    for (k = 0; k < CART_NPARTS; k++) {
        long at = cart_part[k].at, left = cart_part[k].n & 0x7fff;
        unsigned char *d = (unsigned char *)0x02400000u + 2048 * at;
        if (cart_part[k].n & 0x8000) {
            const unsigned long v = cart_part[k].v;
            volatile unsigned long *w = (volatile unsigned long *)d, *e = w + 512 * left;
            while (w < e) {
                do { w[0] = v; w[1] = v; w[2] = v; w[3] = v; w[4] = v; w[5] = v; w[6] = v; w[7] = v; w += 8; } while ((unsigned long)w & 0x3ffffu && w < e);
                diag_tick();      /* every 256 KB, as after a read */
            }
            continue;
        }
        if (cdl_seek(at) != at) { cdl_close(); halt(0x203, (unsigned long)at); }
        while (left > 0) {
            long c = left > LOAD_CHUNK ? LOAD_CHUNK : left, got;
            cdl_ahead = left - c;                       /* one read of the whole part, not beyond it */
            got = cdl_read(d, c);
            if (got != 2048 * c) { cdl_close(); halt(0x203, (unsigned long)got); }
            slow_ok();
            d += 2048 * c; left -= c;
            diag_tick();
        }
    }
    cdl_close();
    cdl_ahead = 0;
    boot_size[2] = CART_SECS * 2048ul; LOADER_DIAG[3] = 0x200;
}
#endif
int main(void)
{
    unsigned char *c;
    volatile unsigned long *cart = (volatile unsigned long *)0x22700000u;   /* the cache-through alias: a cached read could not tell a missing cart */
    volatile unsigned char *cart_id = (volatile unsigned char *)0x24ffffffu;
    unsigned id = 0;
    int k;
    volatile unsigned long **vt = (volatile unsigned long **)0x06000000u;
    for (c = &_bstart; c < &_bend; c++) *c = 0;
    diag_init();                                        /* grey screen: the BIOS ran 0.BIN */
    vt[4] = (volatile unsigned long *)diag_exc4; vt[6] = (volatile unsigned long *)diag_exc6;
    vt[9] = (volatile unsigned long *)diag_exc9; vt[10] = (volatile unsigned long *)diag_exc10;
    DIAG_API[1] = (unsigned long)diag_fatal_k; DIAG_API[2] = (unsigned long)diag_done_k; DIAG_API[4] = (unsigned long)diag_reinit_k; DIAG_API[5] = (unsigned long)diag_slave_k;
    diag_stage_k(0, 0);                                 /* band 1: the loader runs */
    clock_352();                                        /* first: it resets the chips and, in Ymir, the cart RAM, so nothing is loaded yet */
    diag_stage_k(0, 0);
    /* The 4 MB cart (ST-TECH-47: ASR0, AREF, then a WORD write of 1 to 0x257efffe); the BIOS timing, as AvP's default build does first. */
    /* a SAROO runs its RAM cart on its own timing, set during the clock change: leave it alone (as AvP does) */
    if (*(volatile unsigned long *)0x25fe00b0 != 0x38803880u) {
    *(volatile unsigned long *)0x25fe00b0 = 0x1ff01ff0; *(volatile unsigned long *)0x25fe00b4 = 0x1ff01ff0; *(volatile unsigned long *)0x25fe00b8 = 0x0000001f;
    }
    *(volatile unsigned short *)0x257efffe = 1;
    spin(300000);
    for (k = 0; k < 4; k++) {
        id = *cart_id;
        cart[0] = 0x12345678; cart[1] = 0xedcba987;
        if (cart[0] == 0x12345678 && cart[1] == 0xedcba987) break;
        spin(300000);
        *(volatile unsigned short *)0x257efffe = 1;
    }
    diag_info(0x1000u | id);                            /* the cart's ID byte: 5c is a 4 MB RAM cart */
    if (cart[0] != 0x12345678 || cart[1] != 0xedcba987) diag_fail(id == 0x5c ? 0xe0f0u : 0xe0f2u, C_RED, id);
    /* The result stays in one word for a debugger (5ac00400 good, 5ac00401 bad). A bad word shows code 2101 for 4 seconds, for a photo; then the start goes on. */
    k = cart_soak();
#ifdef SAT_BOOT_SOAK_FAIL
    k = 1;      /* the failing control */
#endif
    LOADER_DIAG[0] = 0x5ac00400u | (unsigned long)k;
    if (k) {
#ifdef SAT_BOOT_LABEL
        cart_note();
#else
        diag_takeover(); diag_render(0x2101u); diag_wait(240);
#endif
    }
    diag_stage_k(0, 0);
    *(volatile unsigned long *)0x25fe00a0 = 0xffffffffu;  /* SCU: no interrupt while loading; the runtime sets its own mask */
    *(volatile unsigned long *)0x06000348u = 0xfffff7ffu; /* the BIOS's own copy of that mask, as M7's loader leaves it: bit 11 open (level 0 DMA end). Only BIOS calls read it */
    cdl_tick = slow_tick;
    { long r = cdl_init((void *)ENTRY); if (r < 0) halt(0xe001, (unsigned long)r); } slow_ok();      /* RT.BIN's place serves as the sector buffer */
    diag_stage_k(0, 0);
    load("RT.BIN", (void *)ENTRY, 0x400);
    diag_stage_k(0, 0);
    load("EE.BIN", (void *)0x06013000u, 0x500);   /* 128 byte EEPROM image the runtime starts from */
    { unsigned e = ee_check(ld_size, ld_total, (const volatile unsigned long *)0x26013000u); if (e) halt(0x504, e); }
    diag_stage_k(0, 0);
    load("OPX.BIN", (void *)0x00200000u, 0x600);   /* opcode view bytes of the jump tables */
    diag_stage_k(0, 0);
    load("LW.BIN", (void *)SAT_LW_BASE, 0x100);
    diag_stage_k(0, 0);
#if MVC_CART_DIRT      /* test only: a cartridge starts with any contents */
    { volatile unsigned long *w = (volatile unsigned long *)0x02400000u; unsigned long x = 0x6d2b79f5u; for (; w < (volatile unsigned long *)0x02800000u; w++) { x = x * 0x9e3779b1u + 0x7f4a7c15u; *w = x; } }
#endif
#if MVC_CART_PARTS
    load_cart();
#else
    load("CART.BIN", (void *)0x02400000u, 0x200);
#endif
    boot_check();                                       /* what the game will use is what the disc holds */
    slow_end();
#if MVC_READ_AHEAD
    LOADER_API[0] = (unsigned long)ahead_open; LOADER_API[1] = (unsigned long)ahead_read; LOADER_API[2] = (unsigned long)cdl_close; LOADER_API[3] = (unsigned long)cdl_seek;
#else
    LOADER_API[0] = (unsigned long)cdl_open; LOADER_API[1] = (unsigned long)cdl_read; LOADER_API[2] = (unsigned long)cdl_close; LOADER_API[3] = (unsigned long)cdl_seek;
#endif
    LOADER_API[4] = (unsigned long)cdl_nwbegin; LOADER_API[5] = (unsigned long)cdl_nwpoll; LOADER_API[6] = (unsigned long)cdl_nwstop;
    diag_stage_k(0, 0);                                 /* the runtime is entered next */
    *(volatile unsigned char *)0xfffffe92 = 0x10;       /* cache purge and on */
    *(volatile unsigned char *)0xfffffe92 = 0x01;
    ((void (*)(void))ENTRY)();
    return 0;
}
