/* Telemetry and stop screen (lane speed). Code, font and data sit in high RAM 0x0600e000 to 0x06012fff, between the loader's data and EE.BIN. The bytes come in CART.BIN (TELE_SRC, the first pages of
   the graphics pool, zero there before) and are copied once at start, before anything uses the pool; the pages are zero again after that. All hooks are addresses in rt.o and sat_gfx.o: the resident code does not grow.
   The text screen, its font and the freeze watch are AvP's (saturn/rt/boot.c, saturn/rt/kernel.c, same owner). */
#include "rt/sat_rt.h"
#include "gfx/gfx_dbg.h"
#define UNC(x) (*(volatile __typeof__(x) *)((u32)&(x) | 0x20000000u))
#define FN __attribute__((noinline))
#define TELE_SRC 0x224d3000u
#ifndef TELE_WORDS
#define TELE_WORDS 0xc00       /* 12 KB; 0x1400 = the whole 20 KB, for discs with the art lane's or HOME's parts (BLOCK-20K.txt) */
#endif
#define TELE_LEN (4u * TELE_WORDS)
#define STR2(x) #x
#define STR1(x) STR2(x)
#ifndef TELE_WATCH
#define TELE_WATCH 1              /* 0: the crash screen alone; the counters stay */
#endif
#ifndef TELE_CART
#define TELE_CART 0               /* 1: the cart test at start, test discs only */
#endif
#ifndef TELE_LINE
#define TELE_LINE 0               /* else the line (from the top of the picture) where the speed line stands */
#endif
#ifndef TELE_LIM
#define TELE_LIM 600u             /* 10 s */
#endif
#ifndef TELE_DISC_LIM
#define TELE_DISC_LIM 1800u      /* 30 s without an answer from the disc side */
#endif
#define V2R(o) R16(0x25F80000u + (o))
#define VBL() (R16(0x25F80004u) & 8u)
typedef struct { u32 t; u16 len, upd, what; u8 cause, stage, f[4]; u32 lost, mx; } Slow;      /* t: seconds since start; len: seconds; upd: updates in them; what: code group or data piece */
typedef struct {
    volatile u32 magic; volatile u8 on, stop, cpu, pad0;       /* 00: fixed place, HOME writes `on` at 0x2600e004 */
    volatile u32 fields, secs;                                 /* 08 */
    volatile u16 ld[8]; volatile u32 ld_n;                     /* 10, 20: the last eight answers of the disc side the game waited for */
    u32 w_edge, w_lost, w_kind[2], w_vb, w_what, w_still;      /* 24: masked wait: vblank edges seen, fields lost, per cause */
    u32 w_max, m_max, p_max;                                   /* 40: the longest standstills so far: one wait, the game, the picture */
    u32 m_still, p_still, sig_m, sig_p, sig_d;
    volatile u16 dd[8]; volatile u32 dd_n;                     /* the same for program data */
    volatile u32 r_open;                                       /* fields the request now open has waited */
} Tele;
Tele tele __attribute__((section(".tele.a"))) = { 0x54454c45u, 0 };
extern u16 sat_ovl_res[];
extern volatile u32 sat_ovl_req, sat_ovl_g;
extern SatGfxDbg sat_gfxdbg;
extern void sat_v1_end(void *, volatile u8 *);
extern void sat_pad_tick(void), sat_gfx_unstick(void), rd_init(void);
#define RAMU ((volatile u8 *)((u32)RAMB | 0x20000000u))
#define RW(o) R16((u32)RAMU + (o))
static const u8 font[59 * 7] = {
#include "boot_font.inc"
};
/* ---- AvP's text screen: NBG0, cells at A0, names at B0 + 0x40000, per-line back screen ---- */
#define T_MAP ((volatile u16 *)0x25e40000u)
#define T_CEL ((volatile u32 *)0x25e00000u)
static FN int t_at(int row, int col, const char *s)
{
    volatile u16 *m = T_MAP + row * 64 + col;
    for (; *s && col < 44; s++, col++) { u32 c = (u8)*s; *m++ = (u16)(c >= 32 && c <= 90 ? c - 32 : 0); }
    return col;
}
static FN int t_hex(int row, int col, u32 v, int n)
{
    char b[9]; int i;
    for (i = n - 1; i >= 0; i--, v >>= 4) b[i] = "0123456789ABCDEF"[v & 15];
    b[n] = 0;
    return t_at(row, col, b);
}
static FN int t_dec(int row, int col, u32 v)
{
    char b[8]; int i = 7;
    b[7] = 0; if (v > 999999u) v = 999999u;
    do { u32 q = 0, r = v; while (r >= 10000u) { r -= 10000u; q += 1000u; } while (r >= 10u) { r -= 10u; q++; } b[--i] = (char)('0' + r); v = q; } while (v);
    return t_at(row, col, b + i);
}
static FN void text_init(u16 bg)
{
    int g, r, j;
    V2R(0x20) = 0;
    for (g = 0xf0; g <= 0xf6; g += 2) V2R(g) = 0;
    V2R(0xec) = 0;
    for (g = 0x10; g <= 0x1e; g += 2) V2R(g) = 0xffff;
    V2R(0x00) = 0x8101;                   /* 352 x 224, display on */
    for (r = 0; r < 256; r++) ((volatile u16 *)0x25e7fe00u)[r] = (u16)(bg | 0x8000u);
    V2R(0xac) = 0x8003; V2R(0xae) = 0xff00;
    V2R(0x0e) = 0x0300; V2R(0x10) = 0x4fff; V2R(0x18) = 0x0fff;
    V2R(0x28) = 0; V2R(0x2a) = 0; V2R(0x30) = 0x8000; V2R(0x3a) = 0; V2R(0x3c) = 0; V2R(0x40) = 0x2020; V2R(0x42) = 0x2020;
    for (r = 0x70; r <= 0x7e; r += 2) V2R(r) = 0;
    V2R(0x78) = 1; V2R(0x7c) = 1; V2R(0x22) = 0; V2R(0x98) = 0; V2R(0x9a) = 0;
    V2R(0xc0) = 0; V2R(0xd0) = 0; V2R(0xe4) = 0; V2R(0xe8) = 0; V2R(0x110) = 0; V2R(0xf8) = 7; V2R(0xfa) = 0;
    ((volatile u16 *)0x25f00000u)[1] = 0xffff;
    for (r = 0; r < 64 * 32; r++) T_MAP[r] = 0;
    for (g = 0; g < 59; g++)
        for (r = 0; r < 8; r++) {
            u32 bits = r < 7 ? font[g * 7 + r] : 0, w = 0;
            for (j = 0; j < 8; j++) if (bits & (0x80u >> j)) w |= 1u << (28 - 4 * j);
            T_CEL[g * 8 + r] = w;
        }
    V2R(0x20) = 1;
}
static const char names[23][8] = { "ID 0", "WARMACH", "CAP AM", "HULK", "WOLVER", "GAMBIT", "VENOM", "SPIDER", "ID 16", "RYU", "CAP COM", "CHUN LI", "JIN", "ZANGIEF", "STRIDER", "MORRIGN", "MEGAMAN", "BOSS", "VENOM 2", "HULK 2", "WARMCH2", "CHUN 2", "MORRIG2" };
static FN int t_who(int row, int col, u32 id) { if (id < 46u && !(id & 1u)) return t_at(row, col, names[id >> 1]); return t_dec(row, t_at(row, col, "ID "), id); }
static const char *what(u32 c)      /* only what is known: the numbers below say more */
{
    if (c == 0xe7) return "NO ROOM FOR A CODE GROUP.";
    if (c == 0xe8) return "THE GAME WAITED TOO LONG FOR THE DISC.";
    if (c == 0xe9 || c == 0xeb) return "A PIECE OF THE GAME DID NOT LOAD.";
    if (c == 0xec) return "NO ROOM FOR GAME DATA.";
    if (c == 0xdb) return "THE GAME STOOD STILL FOR TOO LONG.";
    if (c == 0xdc) return "THE PICTURE STOOD STILL FOR TOO LONG.";
    if (c >= 0xf0 && c < 0x100) return "PROCESSOR ERROR.";
    return "INTERNAL ERROR.";
}
#if TELE_LINE
static int t_slow(int row, int rows);
#endif
static FN void t_lists(void)
{
    u32 i, n; int c;
    t_at(13, 2, "LAST CODE"); t_at(14, 2, "LAST DATA");
    for (n = UNC(tele.ld_n), i = 0, c = 13; i < 8u && i < n; i++) c = t_hex(13, c, UNC(tele.ld[(n - 1u - i) & 7u]), 2) + 1;
    for (n = UNC(tele.dd_n), i = 0, c = 13; i < 6u && i < n; i++) c = t_hex(14, c, UNC(tele.dd[(n - 1u - i) & 7u]), 4) + 1;
    t_at(16, 2, "CODE SLOTS");
    for (i = 0, c = 2; i < 12u; i++) { u32 g = UNC(sat_ovl_res[i]); c = (g == 0xffffu ? t_at(17, c, "--") : t_hex(17, c, g, 2)) + 1; }
#if TELE_LINE
    t_at(22, 2, "SLOWEST STRETCHES"); t_slow(23, 4);
#endif
}
static __attribute__((noreturn)) FN void hang(void) { for (;;) __asm__ volatile ("nop"); }
#define SMPC(o) R8(0x20100000u + (o))
static FN void field(void) { u32 k = 0; while (VBL() && ++k < 400000u) ; k = 0; while (!VBL() && ++k < 400000u) ; }
/* Does the other processor still run? The slave is handed one more picture and has 60 fields to finish anything; the master answers for itself when it finds `stop`. */
extern volatile u32 sat_late_n;
static FN u32 alive(u32 slave)
{
    u32 n, d = UNC(sat_dbg.gfx_done), s = UNC(sat_gfxdbg.disc_sectors), q = UNC(sat_ovl_req), h;
    if (!slave) { h = UNC(sat_dbg.gfx_handed) + 1u; UNC(sat_dbg.gfx_handed) = h; UNC(sat_late_n) = h; R16(0x21000000u) = 0xffff; }
    for (n = 0; n < 60u; n++) {
        field();
        if (!slave) sat_gfx_unstick();      /* a picture may wait for the master to write its queue */
        if (slave) { if (UNC(tele.pad0)) return 1; } else if (UNC(sat_dbg.gfx_done) != d || UNC(sat_gfxdbg.disc_sectors) != s || UNC(sat_ovl_req) != q) return 1;
    }
    return 0;
}
/* the drive's own answer to Get Status, or 0xffff when there is none */
#define CDR(o) R16(0x25890000u + (o))
static FN u32 drive(void)
{
    u32 n;
    for (n = 0; !(CDR(8) & 1u) && n < 200000u; n++) ;
    CDR(8) = 0xfffe; CDR(0x18) = 0; CDR(0x1c) = 0; CDR(0x20) = 0; CDR(0x24) = 0;
    for (n = 0; !(CDR(8) & 1u); n++) if (n > 400000u) return 0xffffu;
    n = CDR(0x18); (void)CDR(0x1c); (void)CDR(0x20); (void)CDR(0x24);
    return n >> 8;
}
static FN void t_disc(u32 req, u32 g, u32 open, u32 runs, u32 slave)
{
    static const char st[11][10] = { "BUSY", "IDLE", "STOPPED", "READING", "SEEKING", "SCANNING", "LID OPEN", "NO DISC", "RETRYING", "ERROR", "FAILED" };
    u32 d = drive(), q = 0; int c = t_at(19, 2, "DISC DRIVE ");
    if (d == 0xffffu) t_at(19, c, "DOES NOT REPLY"); else { c = t_at(19, c, (d & 15u) < 11u && (d & 0x80u) == 0 ? st[d & 15u] : "UNKNOWN"); t_hex(19, c + 2, d, 2); }
    if (req == 1u) { while (open >= 60u) { open -= 60u; q++; } c = t_hex(20, t_at(20, 2, "REQUEST "), g, 4); t_at(20, t_dec(20, t_at(20, c, " OPEN FOR "), q), " SECONDS"); }
    else t_at(20, 2, "NO REQUEST OPEN");
    t_at(21, 2, slave ? (runs ? "MASTER RUNS" : "MASTER DOES NOT ANSWER") : (runs ? "SLAVE RUNS" : "SLAVE DOES NOT ANSWER"));
}
#if TELE_CART
/* ---- the cart test: the 692 pages of the graphics pool, empty at this moment, get their own address, then its complement, written past the cache and read back through it as the game reads; then zero again. The program's
   part of the cart is in use and is not tested. ---- */
#define POOL_A 0x024d3000u
#define POOL_W ((0x02787000u - POOL_A) / 4u)
static struct { u32 id, asr, bad, addr, want, got, left; } ct;
volatile u32 tele_ctl __attribute__((section(".tele.b"))) = 0x43544c30u;      /* "CTL0"; 1 one wrong word, 2 one mirrored page: patched on a copy of the disc for the controls */
static FN void c_fill(u32 x, u32 on) { volatile u32 *w = (volatile u32 *)(POOL_A | 0x20000000u); u32 i, a = POOL_A; for (i = 0; i < POOL_W; i++, a += 4u) w[i] = on ? a ^ x : 0; }
static FN void c_read(u32 x, u32 on)
{
    const volatile u32 *r = (const volatile u32 *)POOL_A; u32 i, a = POOL_A, v, t;
    R8(0xfffffe92) = 0x11;
    for (i = 0; i < POOL_W; i++, a += 4u) { t = on ? a ^ x : 0; v = r[i]; if (v != t) { if (!on) ct.left++; else if (!ct.bad++) { ct.addr = a; ct.want = t; ct.got = v; } } }
    R8(0xfffffe92) = 0x11;
}
static FN int t_cart(int row)
{
    int c = t_hex(row, t_at(row, 2, "CART "), ct.id, 2); c = t_hex(row, c + 1, ct.asr, 8);
    if (ct.bad | ct.left) return t_hex(row, t_at(row, c, " BAD AT "), ct.addr, 8);
    return t_at(row, c, " OK, PROGRAM NOT TESTED");
}
static FN u32 button(void)      /* the first pad, read without the game's own reader: 0 none, 1 idle, 2 pressed */
{
    u32 n, a, d;
    for (n = 0; (SMPC(0x63) & 1u) && n < 400000u; n++) ;
    SMPC(0x01) = 0; SMPC(0x03) = 8; SMPC(0x05) = 0xf0; SMPC(0x63) = 1; SMPC(0x1f) = 0x10;
    for (n = 0; (SMPC(0x63) & 1u) && n < 400000u; n++) ;
    a = SMPC(0x21); d = SMPC(0x25) & (SMPC(0x27) | 7u); SMPC(0x01) = 0x40;
    return (a & 15u) != 1u ? 0 : d == 0xffu ? 1 : 2;
}
static FN void cart_test(void)
{
    u32 sr, n, idle = 0; volatile u32 *w = (volatile u32 *)(POOL_A | 0x20000000u);
    __asm__ volatile ("stc sr,%0" : "=r"(sr)); __asm__ volatile ("ldc %0,sr" : : "r"(sr | 0xf0u));
    ct.id = R8(0x24ffffffu); ct.asr = R32(0x25fe00b0u);
    c_fill(0, 1);
    if (tele_ctl == 1u) w[0x12345] ^= 0x00010000u;
    if (tele_ctl == 2u) for (n = 0; n < 1024u; n++) w[400u * 1024u + n] = w[300u * 1024u + n];
    c_read(0, 1); c_fill(0xffffffffu, 1); c_read(0xffffffffu, 1); c_fill(0, 0); c_read(0, 0);
    if (ct.bad | ct.left) {
        text_init(0x000bu);
        t_at(2, 2, "CART TEST: A FAULT"); t_at(4, 2, "THE GRAPHICS PART OF THE CART DOES"); t_at(5, 2, "NOT KEEP ITS DATA.");
        t_at(7, t_hex(7, t_at(7, 2, "CART "), ct.id, 2) + 1, "TIMING "); t_hex(7, 17, ct.asr, 8);
        t_at(9, t_dec(9, 2, ct.bad), " WORDS WRONG"); t_at(10, t_dec(10, 2, ct.left), " WORDS NOT EMPTY AFTERWARDS");
        t_hex(12, t_at(12, 2, "FIRST AT "), ct.addr, 8); t_hex(13, t_at(13, 2, "WANTED   "), ct.want, 8); t_hex(14, t_at(14, 2, "READ     "), ct.got, 8);
        n = ct.want == ct.addr ? ct.got : ~ct.got;
        t_at(16, 2, ct.bad >= 256u && !(n & 3u) && n >= 0x02400000u && n < 0x02800000u ? "ANOTHER PLACE ANSWERS: MIRROR OR SWAP" : "WRONG BITS");
        t_at(18, 2, "THE PROGRAM PART IS NOT TESTED."); t_at(22, 2, "PLEASE TAKE A PHOTO."); t_at(23, 2, "THEN PRESS A BUTTON TO PLAY.");
        for (n = 0; n < 3600u; n++) { u32 k, b; field(); for (k = 0; k < 4000u; k++) __asm__ volatile ("nop"); b = button(); if (b == 1u) idle = 1; if (b == 2u && idle) break; }      /* or after a minute */
        t_at(25, 2, "THE GAME STARTS.");
    }
    __asm__ volatile ("ldc %0,sr" : : "r"(sr));
}
#endif
__attribute__((noreturn)) void tele_fatal(u32 code, u32 detail, u32 pc)
{
    u32 slave = R32(0xffffffe0u) & 0x8000u, n, mode = RAMU[0x4105], req, g, open, runs; int c;
    __asm__ volatile ("ldc %0,sr" : : "r"(0xf0));
    if (UNC(tele.stop)) { UNC(tele.pad0) = 1; hang(); }      /* the other processor draws it */
    UNC(tele.stop) = 1; UNC(tele.cpu) = (u8)!!slave;
    UNC(sat_dbg.fatal_detail) = detail; UNC(sat_dbg.fatal) = code;
    req = UNC(sat_ovl_req); g = UNC(sat_ovl_g); open = UNC(tele.r_open); runs = alive(slave);
    if (!slave) { for (n = 0; (SMPC(0x63) & 1u) && n < 400000u; n++) ; SMPC(0x63) = 1; SMPC(0x1f) = 3; }      /* SSHOFF: the slave draws no more */
    field(); field(); field();
    R16(0x25D00004u) = 0;            /* VDP1 starts no plot by itself */
    text_init(code >= 0xf0u && code < 0x100u ? 0x2c0bu : 0x000bu);
    t_at(2, 2, "MVC SATURN STOPPED"); t_at(4, 2, what(code));
    c = t_hex(6, t_at(6, 2, "ERROR "), code, 4); c = t_hex(6, t_at(6, c, "  DETAIL "), detail, 8); t_at(6, c, slave ? "  SLAVE" : "  MASTER");
    c = t_hex(7, t_at(7, 2, "AT "), pc, 8);
    c = t_dec(8, t_at(8, 2, "MODE "), mode); c = t_dec(8, t_at(8, c, "  STAGE "), RAMU[0x4113]); t_dec(8, t_at(8, c, "  SECONDS "), UNC(tele.secs));
    c = t_who(10, 2, RW(0x40b0u)) + 1; c = t_who(10, t_at(10, c, "AND "), RW(0x40b2u)) + 1;
    c = t_who(11, t_at(11, 2, "VS "), RW(0x40b4u)) + 1; t_who(11, t_at(11, c, "AND "), RW(0x40b6u));
#if TELE_CART
    t_cart(18);
#endif
    t_lists(); t_disc(req, g, open, runs, slave);
    t_at(TELE_LINE ? 27 : 25, 2, "PLEASE TAKE A PHOTO OF THIS SCREEN.");
    hang();
}
/* ---- hooks ---- */
#define IS_DATA(g) ((g) >= 0x100u)      /* 240 code groups; everything above is program data */
static FN void ld_note(u32 g)
{
    if (IS_DATA(g)) { u32 n = tele.dd_n; tele.dd[n & 7u] = (u16)g; tele.dd_n = n + 1u; }
    else { u32 n = tele.ld_n; tele.ld[n & 7u] = (u16)g; tele.ld_n = n + 1u; }
}
/* in place of sat_gfx_unstick in the waits with interrupts masked, about once a millisecond */
void tele_wait(void)
{
    u32 v = VBL(), g = UNC(sat_ovl_g);
    if (UNC(tele.stop)) { UNC(tele.pad0) = 1; hang(); }
    if (g != tele.w_what || !tele.w_edge) { if (g != tele.w_what) { ld_note(g); tele.w_still = 0; tele.r_open = 0; } tele.w_what = g; }
    if (v && !tele.w_vb) {
        tele.w_edge++; tele.w_kind[IS_DATA(g)]++;
        tele.r_open++;
        if (++tele.w_still > tele.w_max) tele.w_max = tele.w_still;
        if (TELE_WATCH && tele.w_still > TELE_DISC_LIM) tele_fatal(0xe8, g, 0);
    }
    tele.w_vb = v;
    sat_gfx_unstick();
}
static FN void watch(void)
{
    u32 m = sat_dbg.idle_passes + sat_dbg.task_runs, p = UNC(sat_dbg.gfx_done), d = UNC(sat_gfxdbg.disc_sectors) + UNC(sat_ovl_req) + UNC(sat_ovl_g);
    u32 lim = UNC(sat_ovl_req) == 1u ? TELE_DISC_LIM : TELE_LIM;      /* a disc request is open */
    if (d != tele.sig_d || tele.w_edge) { tele.sig_d = d; tele.m_still = tele.p_still = 0; }
    if (m != tele.sig_m) { tele.sig_m = m; tele.m_still = 0; } else if (++tele.m_still > tele.m_max) tele.m_max = tele.m_still;
    if (p != tele.sig_p) { tele.sig_p = p; tele.p_still = 0; } else if (++tele.p_still > tele.p_max) tele.p_max = tele.p_still;
    if (TELE_WATCH && tele.m_still > lim) tele_fatal(0xdb, sat_dbg.gtick, 0);
    if (TELE_WATCH && tele.p_still > lim) tele_fatal(0xdc, (UNC(sat_dbg.gfx_handed) << 16) | (p & 0xffffu), 0);
}
#if TELE_LINE
/* ---- the ten slowest stretches, always recorded: seconds in a row of a fight with fewer than TELE_SLOW updates; the ten that lost most are kept ---- */
#define TELE_SLOW 50u
static Slow slow[10], cur; static u32 slow_n, cur_on;
static struct { u32 n, g0, p0, m0, hold, maxh, g_last, loss[2], what[2]; } w;
static volatile struct { u32 seq; u16 upd, pic, hold, miss, what, cause; } ln;       /* the line's numbers: master writes, slave reads uncached */
static FN void slow_end(void)
{
    u32 i, k = 0;
    if (!cur_on) return;
    cur_on = 0;
    if (slow_n < 10u) k = slow_n++; else { for (i = 1; i < 10u; i++) if (slow[i].lost < slow[k].lost) k = i; if (slow[k].lost >= cur.lost) return; }
    slow[k] = cur;
}
static FN void second(void)      /* a window of 60 fields is over */
{
    u32 upd = sat_dbg.gtick - w.g0, m = UNC(sat_gfxdbg.nmiss_total), miss = m - w.m0, p = UNC(sat_gfxdbg.v1_shown), k = w.loss[1] > w.loss[0], i;
    u32 cause = w.loss[k] >= 3u ? k + 1u : miss ? 3u : 0;      /* 1 code group, 2 program data, 3 art, 0 none of them */
    if (RAMB[0x4105] == 8u && upd < TELE_SLOW) {
        u32 lost = 60u - upd;
        if (!cur_on) { cur_on = 1; cur.t = tele.secs; cur.len = 0; cur.upd = 0; cur.lost = 0; cur.what = 0; cur.cause = 0; cur.stage = RAMB[0x4113]; for (i = 0; i < 4u; i++) cur.f[i] = RAMB[0x40b1 + 2 * i]; cur.mx = 0; }
        cur.len++; cur.upd += (u16)upd; cur.lost += lost;
        if (lost > cur.mx) { cur.mx = lost; cur.cause = (u8)cause; cur.what = (u16)w.what[k]; }      /* the cause of its worst second */
    } else slow_end();
    UNC(ln.upd) = (u16)upd; UNC(ln.pic) = (u16)(p - w.p0); UNC(ln.hold) = (u16)w.maxh; UNC(ln.miss) = (u16)miss; UNC(ln.what) = (u16)w.what[k]; UNC(ln.cause) = (u16)cause; UNC(ln.seq) = UNC(ln.seq) + 1u;
    w.n = 0; w.g0 = sat_dbg.gtick; w.p0 = p; w.m0 = m; w.maxh = 0; w.loss[0] = w.loss[1] = 0;
}
static FN void count(u32 n)
{
    static u8 was;
    u8 on = UNC(tele.on);
    if (on != was) { if (on && !was) { second(); } was = on; }      /* the line's numbers start again */
    if (sat_dbg.gtick != w.g_last) { w.g_last = sat_dbg.gtick; w.hold = 0; } else { w.hold += n; if (w.hold > w.maxh) w.maxh = w.hold; }
    if (tele.w_kind[0] | tele.w_kind[1]) { u32 k; for (k = 0; k < 2u; k++) if (tele.w_kind[k]) { w.loss[k] += tele.w_kind[k]; w.what[k] = k ? tele.dd[(tele.dd_n - 1u) & 7u] : tele.ld[(tele.ld_n - 1u) & 7u]; tele.w_kind[k] = 0; } }
    w.n += n; if (w.n >= 60u) second();
}
/* ---- the speed line: two sprites of 160 x 8 (16 colours, CRAM bank 95, unused by every pack) behind all others. Their picture stands at the end of the command table in use (places 975 and up, of 1,000); a list
   that long gets no line. Slave only: the last plot has ended when a list is closed. ---- */
#define L_TEX 0x7ae0u
#define L_W 160u
#define L_BANK 94u      /* HOME has 95 */
extern u32 cmd_memo[2][512];
static char txt[56]; static u8 dirty[2];
static char *p_s(char *p, const char *q) { while (*q) *p++ = *q++; return p; }
static FN char *p_n(char *p, u32 v) { u32 h = 0, t = 0; if (v > 999u) v = 999u; while (v >= 100u) { v -= 100u; h++; } while (v >= 10u) { v -= 10u; t++; } if (h) *p++ = (char)('0' + h); if (h | t) *p++ = (char)('0' + t); *p++ = (char)('0' + v); return p; }
static FN void l_text(void)
{
    static const char c[4][6] = { " -", " CODE", " DATA", " ART" }; char *p = txt; u32 a = UNC(ln.cause) & 3u, g = UNC(ln.what); int i;
    p = p_n(p_s(p, "UPD "), UNC(ln.upd)); p = p_n(p_s(p, " PIC "), UNC(ln.pic)); p = p_n(p_s(p, " HOLD "), UNC(ln.hold)); p = p_n(p_s(p, " MISS "), UNC(ln.miss)); p = p_s(p_s(p, " WAIT"), c[a]);
    if (a == 1u || a == 2u) { *p++ = ' '; for (i = a == 1u ? 4 : 12; i >= 0; i -= 4) *p++ = "0123456789ABCDEF"[g >> i & 15u]; }
    *p = 0;
}
static FN void l_draw(volatile u8 *t)      /* glyphs 5 wide, 6 apart: 53 places over the two halves; pen 1 on pen 3 */
{
    u32 y, x, h;
    for (y = 0; y < 8u; y++) for (h = 0; h < 2u; h++) for (x = 0; x < L_W; x += 8u) {
        u32 v = 0, j;
        for (j = 0; j < 8u; j++) {
            u32 q = h * L_W + x + j, c = 0, b = 0; while (q >= 6u) { q -= 6u; c++; }
            if (y < 7u && c < 53u) { u32 k, e = 0; for (k = 0; k <= c; k++) if (!txt[k]) e = 1; if (!e && q < 5u) b = font[((u8)txt[c] - 32u) * 7u + y] & (0x80u >> q); }
            v = v << 4 | (b ? 1u : 3u);
        }
        *(volatile u32 *)(t + (y * L_W + x) / 2u + h * 0x8000u) = v;
    }
}
void tele_v1_end(void *v, volatile u8 *cmd)
{
    static u32 seen; u32 a = (u32)cmd & 0x7fffu, tb = ((u32)cmd >> 15) & 1u, k = (a - 0x40u) / 32u - 1u, i;
    if (k > 970u) dirty[0] = dirty[1] = 1;
    else if (UNC(tele.on)) {
        volatile u16 *cr = (volatile u16 *)0x25f00000u + L_BANK * 16u; u32 q = UNC(ln.seq);
        if (q != seen) { seen = q; l_text(); dirty[0] = dirty[1] = 1; }
        if (dirty[0] | dirty[1]) { l_draw((volatile u8 *)0x25c00000u + L_TEX); dirty[0] = dirty[1] = 0; }
        cr[1] = 0x7fff; cr[3] = 0;
        for (i = 0; i < 2u; i++, cmd += 32, k++) {
            *(volatile u32 *)(cmd + 0) = 0;
            *(volatile u32 *)(cmd + 4) = (0x0880u << 16) | 0xe000u | (L_BANK << 4);
            *(volatile u32 *)(cmd + 8) = ((L_TEX + 0x8000u * i) >> 3) << 16 | (L_W / 8u) << 8 | 8u;
            *(volatile u32 *)(cmd + 12) = (16u + L_W * i) << 16 | TELE_LINE;
            if (k < 512u) cmd_memo[tb][k] = 0xffffffffu;
        }
        if (k < 512u) cmd_memo[tb][k] = 0xffffffffu;      /* the end code stands there now */
    }
    sat_v1_end(v, cmd);
}
#endif
/* in place of sat_pad_tick: every real vblank */
void tele_vblank(void)
{
    static u32 sec;
    if (UNC(tele.stop)) { UNC(tele.pad0) = 1; hang(); }
    sat_pad_tick();
    if (UNC(sat_ovl_req) == 1u) tele.r_open++; else tele.r_open = 0;
    watch();
    { u32 n = 1; if (tele.w_edge) { n = tele.w_edge; tele.w_lost += n - 1u; tele.w_edge = 0; } tele.w_still = 0; tele.w_vb = 1; tele.fields += n;
#if TELE_LINE
      count(n);
#endif
      sec += n; while (sec >= 60u) { sec -= 60u; tele.secs++; } }
}
#if TELE_LINE
/* worst first: "T123 L12 U34 CODE 0A1 S3 HULK CHUN LI" */
static int t_slow(int row, int rows)
{
    static const char c[4][5] = { "-", "CODE", "DATA", "ART" }; u32 used = 0, i, b; int x;
    if (cur_on) slow_end();
    while (rows--) {
        for (b = 99u, i = 0; i < slow_n; i++) if (!(used >> i & 1u) && (b == 99u || slow[i].lost > slow[b].lost)) b = i;
        if (b == 99u) break;
        used |= 1u << b;
        x = t_dec(row, t_at(row, 2, "AT "), slow[b].t); x = t_dec(row, t_at(row, x, "S FOR "), slow[b].len); x = t_dec(row, t_at(row, x, "S LOST "), slow[b].lost); x = t_at(row, x + 1, c[slow[b].cause & 3u]);
        if (slow[b].cause == 1u || slow[b].cause == 2u) x = t_hex(row, x + 1, slow[b].what, slow[b].cause == 1u ? 2 : 4);
        t_dec(row, t_at(row, x, " STAGE "), slow[b].stage); row++;
    }
    return row;
}
#endif
/* in place of rd_init, reached over the stub; the borrowed pool pages are zero again, as without this */
void tele_start(void)
{
    volatile u32 *s = (volatile u32 *)TELE_SRC; u32 n;
    for (n = 0; n < TELE_LEN / 4u; n++) s[n] = 0;
#if TELE_CART
    cart_test();
#endif
    rd_init();
}
/* the stub: 36 bytes in the cart, the last free ones behind .cart2. Both sides uncached; nothing has touched the block before, so no cache line is stale. */
__asm__(".section .tele_stub,\"ax\"\n.align 2\n.global _tele_boot\n_tele_boot:\n"
        "\tmov.l 2f,r1\n\tmov.l 3f,r2\n\tmov.w 5f,r3\n1:\tmov.l @r1+,r0\n\tmov.l r0,@r2\n\tdt r3\n\tbf/s 1b\n\tadd #4,r2\n\tmov.l 4f,r0\n\tjmp @r0\n\tnop\n"
        "5:\t.word " STR1(TELE_COPY) "\n.align 2\n2:\t.long 0x224d3000\n3:\t.long 0x2600e000\n4:\t.long _tele_start\n.text\n");
typedef char len_ok[TELE_LEN == 0x3000u || TELE_LEN == 0x5000u ? 1 : -1];
