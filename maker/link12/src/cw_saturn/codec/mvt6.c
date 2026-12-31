/* SPDX-License-Identifier: MIT
 * mvt6.c (lane fastcodec, 2026-11-17): MVT6 tile decoder, C reference (see mvt6.h and docs/notes/RUNTIME.md section 47). On the SH-2 build mvt6_tile calls the assembly mvt6_rows when it is linked in (weak symbol; -DMVT6_NOASM forces the C code),
 * on a host it runs rows_c. Original code. */
#include "mvt6.h"
#ifdef MVT6_VLC2
#include <sh2zam/vlc2_experimental.h>   /* lane vlc2 (RUNTIME 62): SH2ZAM vlc-2 per symbol decode step (third_party/SH2ZAM, read only); the table layout is mvt6_vlc2.py's layout 1 */
#endif
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;

#if defined(__sh__) && !defined(MVT6_HOST)
#define BE32(p) (*(const u32 *)(p))
#define BE16(p) (*(const u16 *)(p))
#define RD16(p) ((u32)__builtin_bswap16(*(const u16 *)(p)))
static const u32 p32[33] = { 0, 0x80000000ul, 0x40000000ul, 0x20000000ul, 0x10000000ul, 0x8000000ul, 0x4000000ul, 0x2000000ul, 0x1000000ul, 0x800000ul, 0x400000ul, 0x200000ul, 0x100000ul, 0x80000ul, 0x40000ul, 0x20000ul,
    0x10000ul, 0x8000ul, 0x4000ul, 0x2000ul, 0x1000ul, 0x800ul, 0x400ul, 0x200ul, 0x100ul, 0x80ul, 0x40ul, 0x20ul, 0x10ul, 8ul, 4ul, 2ul, 1ul };
static const u32 p2[17] = { 1ul, 2ul, 4ul, 8ul, 0x10ul, 0x20ul, 0x40ul, 0x80ul, 0x100ul, 0x200ul, 0x400ul, 0x800ul, 0x1000ul, 0x2000ul, 0x4000ul, 0x8000ul, 0x10000ul };
#define SHR1(x, n) ((u32)(((unsigned long long)(x) * p32[n]) >> 32))   /* n >= 1: the SH-2 has no variable shift, the high word of a multiply is one */
#define SHL16(b, n) ((u32)(b) * p2[n])                                  /* n <= 16 */
#define ST32(dst, q, v) (((u32 *)(dst))[q] = (v))
#define LD32(dst, q) (((u32 *)(dst))[q])
#else
#define BE32(p) (((u32)((const u8 *)(p))[0] << 24) | ((u32)((const u8 *)(p))[1] << 16) | ((u32)((const u8 *)(p))[2] << 8) | ((const u8 *)(p))[3])
#define BE16(p) ((u16)(((u32)((const u8 *)(p))[0] << 8) | ((const u8 *)(p))[1]))
#define RD16(p) ((u32)(((const u8 *)(p))[0] | ((u32)((const u8 *)(p))[1] << 8)))
static const u32 p2[17] = { 1ul, 2ul, 4ul, 8ul, 0x10ul, 0x20ul, 0x40ul, 0x80ul, 0x100ul, 0x200ul, 0x400ul, 0x800ul, 0x1000ul, 0x2000ul, 0x4000ul, 0x8000ul, 0x10000ul };
#define SHR1(x, n) ((x) >> (n))
#define SHL16(b, n) ((u32)(b) << (n))
#define ST32(dst, q, v) { u32 v_ = (v); (dst)[4 * (q)] = (u8)(v_ >> 24); (dst)[4 * (q) + 1] = (u8)(v_ >> 16); (dst)[4 * (q) + 2] = (u8)(v_ >> 8); (dst)[4 * (q) + 3] = (u8)v_; }
#define LD32(dst, q) (((u32)(dst)[4 * (q)] << 24) | ((u32)(dst)[4 * (q) + 1] << 16) | ((u32)(dst)[4 * (q) + 2] << 8) | (dst)[4 * (q) + 3])
#endif
/* the tables in the file are big endian 16 bit entries: read them as such on any host */
#if defined(__sh__) && !defined(MVT6_HOST)
#define T16(p) (*(const u16 *)(p))
#else
#define T16(p) BE16(p)
#endif


/* fit2 lane (2026-11-17): table check at open, the bug classes SH2ZAM's review found (vlc-1): a length field N that is not 4 * (len - 1) with len 1 to 16 would index the multiplier table past its 16 entries (the shift becomes
   garbage), an escape group outside the file head or a row symbol that is not a multiple of 4 below 64 would read or jump somewhere else. The tables come off the disc, so a corrupt sector is the case. The check reads the first
   level arrays of every table the decoder can reach (16 row tables, the dictionary table, every cluster block named by the map) and the pool groups they escape to; about 6 KB of reads. 0 = safe to decode with. */
#ifdef MVT6_VLC2
/* vlc-2 layout (params byte 3 = 1): first level S, F arrays of 2^w bytes, F = 4 * len (len 1..15) or 64 + 4 * xb (w + xb <= 15) with S = g and the group of 2^xb two byte entries (symbol, 4 * len) at byte 4 * g of the table, after the first level
   and inside the head; row tables have no escape and S = 4 * row symbol (a multiple of 4 below 64). The same rules SH2ZAM's sh2z_vlc2_check states (the library function is not linked, 256 bytes of constants are all of it that the build takes). */
#define NOK(f) (!((f) & 3u) && (f) >= 4u && (f) <= 60u)
#ifdef MVT6_PAIR
#define PAIR_L 0u
#define LAYOUT 2u
#else
#define PAIR_L 1u
#define LAYOUT 1u
#endif
static int chk_table(const u8 *t, u32 w, const u8 *end, int row)
{
    u32 i;
    if (t + (2u << w) > end) return -1;
    for (i = 0; i < (1u << w); i++) {
#ifdef MVT6_PAIR      /* layout 2: the pairs flag, symbol side by side */
        u32 f = t[2u * i], s = t[2u * i + 1u];
#else
        u32 s = t[i], f = t[(1u << w) + i];
#endif
        if (row) { if (!NOK(f) || (s & 3u) || s > 60u) return -1; continue; }
        if (f < 64u) { if (!NOK(f)) return -1; }
        else {
            u32 xb = (f - 64u) >> 2, j; const u8 *p = t + 4u * s;
            if ((f & 3u) || xb < 1u || w + xb > 15u || p < t + (2u << w) || p + (2u << xb) > end) return -1;
            for (j = 0; j < (1u << xb); j++) if (!NOK(p[2u * j + PAIR_L])) return -1;
        }
    }
    return 0;
}
static int chk_all(const u8 *im, u32 tab, u32 head_end, u32 wr, u32 wd, u32 w1, u32 k)
{
    u32 i, nb = 0, seen[64]; const u8 *end = im + head_end;
    const u8 *rowt = im + tab + BE32(im + 64), *dictt = im + tab + BE32(im + 68), *pairt = im + tab + BE32(im + 72), *acl = im + tab + BE32(im + 76), *map = im + tab + BE32(im + 80);
    if (rowt < im || rowt + 16u * (2u << wr) > end || dictt < im || pairt < im || acl + 256 > end || map + 512 > end) return -1;
    for (i = 0; i < 16; i++) if (chk_table(rowt + i * (2u << wr), wr, end, 1)) return -1;
    if (chk_table(dictt, wd, end, 0)) return -1;
    for (i = 0; i < 256; i++) if ((int)(signed char)acl[i] > 112) return -1;
    for (i = 0; i < 256; i++) {
        u32 o = T16(map + 2u * i), j; const u8 *blk = map + 256 + (int)(short)o;      /* layout 1: the signed distance from the middle of the map */
        for (j = 0; j < nb && seen[j] != o; j++) ;
        if (j < nb) continue;
        if (nb >= 64u || nb >= k) return -1;     /* more distinct blocks than the file's K */
        seen[nb++] = o;
        if (blk < pairt || chk_table(blk, w1, end, 0)) return -1;
    }
    return 0;
}
#else
#define NOK(n) (!((n) & 0x80u) && !((n) & 3u) && (n) <= 60u)
static int chk_table(const u8 *t, u32 w, const u8 *pool, const u8 *end, int row)
{
    u32 i;
    for (i = 0; i < (1u << w); i++) {
        u32 s = t[i], n = t[(1u << w) + i];
        if (row) { if (!NOK(n) || (s & 3u) || s > 60u) return -1; continue; }
        if (!(n & 0x80u)) { if (!NOK(n)) return -1; }
        else {
            u32 xb = (n >> 4) & 7u, g = ((n & 15u) << 8) | s, j; const u8 *p = pool + 2u * g;
            if (!pool || p < pool || p + (2u << xb) > end) return -1;
            for (j = 0; j < (1u << xb); j++) { u32 e = T16(p + 2u * j) & 255u; if (!NOK(e)) return -1; }
        }
    }
    return 0;
}
static int chk_all(const u8 *im, u32 tab, u32 head_end, u32 wr, u32 wd, u32 w1, u32 k)
{
    u32 i, nb = 0, seen[64]; const u8 *end = im + head_end;
    const u8 *rowt = im + tab + BE32(im + 64), *dictt = im + tab + BE32(im + 68), *pairt = im + tab + BE32(im + 72), *acl = im + tab + BE32(im + 76), *map = im + tab + BE32(im + 80);
    const u8 *dpool = im + tab + BE32(im + tab + BE32(im + 84) + 64);
    if (rowt < im || (u32)(rowt - im) + 16u * (2u << wr) > head_end || dictt + (2u << wd) > end || pairt > end) return -1;
    for (i = 0; i < 16; i++) if (chk_table(rowt + i * (2u << wr), wr, 0, end, 1)) return -1;
    if (chk_table(dictt, wd, dpool, end, 0)) return -1;
    for (i = 0; i < 256; i++) if ((int)(signed char)acl[i] > 112) return -1;
    for (i = 0; i < 256; i++) {
        u32 o = T16(map + 2u * i), j; const u8 *b = pairt + o;
        if (b + (2u << w1) > end) return -1;
        for (j = 0; j < nb && seen[j] != o; j++) ;
        if (j < nb) continue;
        if (nb >= 64u || nb >= k) return -1;     /* more distinct blocks than the file's K */
        seen[nb++] = o;
        if (chk_table(b, w1, b + (2u << w1), end, 0)) return -1;
    }
    return 0;
}

#endif

#define OFF_ROW 64u
int mvt6_open(Mvt6 *m, const u8 *im, u8 *ram)
{
    u32 dict_off, seg_off, nseg, nd, k, i, last, tab, wv; u8 *p = ram; u32 *l2;
    if (im[0] != 'M' || im[1] != 'V' || im[2] != 'T' || im[3] != '6') return -1;
    dict_off = BE32(im + 16); seg_off = BE32(im + 20); nseg = BE32(im + 8); nd = BE32(im + 48); k = BE32(im + 52); wv = BE32(im + 56); tab = BE32(im + 32);
#ifdef MVT6_VLC2
    if ((wv >> 24) != LAYOUT) return -1;      /* table layout 1 (vlc-2) only: mvt6_vlc2.py; an MVT6 layout 0 file has 0 here */
    wv &= 0xffffffu;
#else
    if (wv >> 24) return -1;
#endif
#if defined(__sh__) && !defined(MVT6_HOST) && (!defined(MVT6_NOASM) || defined(MVT6_VLC2))
    if (wv != 0x00060506u) return -1;     /* the decoders are built for W1 = 6, WR = 5, WD = 6 (mvt6_sh2.S .set lines; the vlc-2 call sites below) */
#endif
    if (!nseg || nseg > 96u || nd > 256u || !k || k > 64u) return -1;
    m->head = im; m->id = BE32(im + 4); m->nseg = nseg; m->nidx = BE32(im + 12); m->bits_off = BE32(im + 36); m->file_bytes = BE32(im + 40); m->k = k;
    m->lens = im + BE32(im + 24); m->grp = im + BE32(im + 28);
    m->t_hit = m->t_blank = m->t_absent = m->t_cross = 0; m->pg = 0; m->cart = 0; m->head_pages = (m->bits_off + 4095u) / 4096u;
    m->wr = p2[(wv >> 8) & 255u] - 1u; m->wd = p2[(wv >> 16) & 255u] - 1u; m->w1 = p2[wv & 255u] - 1u;
    m->rowt = im + tab + BE32(im + 64); m->dictt = im + tab + BE32(im + 68);
#ifndef MVT6_LOW
    m->pairt = im + tab + BE32(im + 72);
#endif
    m->acl = im + tab + BE32(im + 76); m->map = im + tab + BE32(im + 80);
#ifdef MVT6_VLC2
    m->acl += 128; m->map += 256;
#ifdef MVT6_LOW
#ifdef MVT6_WORDS
    m->pairt = (const u8 *)((u32)m->map | 0x20000000u);      /* past the cache: a look costs one short access (a long costs 50.7 clocks at 15 waits) and not, in four cases of ten, a whole line of 205 (speed lane, 30 December 2026) */
#else
    m->pairt = m->map;                    /* the pair blocks are counted from the map in the file, wherever a copy of the map stands */
#endif
#endif
            /* layout 1: the class table and the map are read through pointers to their middle (signed byte and word loads index them without a sign fix, the caller trick of SH2ZAM VLC2.md) */
#endif
    m->lo = BE32(im + 88); m->hi = BE32(im + 92); (void)last;
    m->dict = p; for (i = 0; i < nd * 4u; i++) p[i] = im[dict_off + i]; p += 1024u;
    m->segs = p; for (i = 0; i < nseg * 12u; i++) p[i] = im[seg_off + i]; p += nseg * 12u;
    p = (u8 *)(((u32)(uintptr_t)p + 3u) & ~3u);
#ifdef MVT6_VLC2
    (void)l2; m->l2 = 0;                  /* layout 1: a group is reached from its table, no second level index */
#else
    l2 = (u32 *)p; m->l2 = l2; for (i = 0; i < 17u; i++) l2[i] = (u32)(uintptr_t)(im + tab + BE32(im + tab + BE32(im + 84) + 4 * i)); p += 4u * 17u;
#endif
    if (p > ram + MVT6_RAM_BYTES) return -1;
    if (chk_all(im, tab, BE32(im + 36), (wv >> 8) & 255u, (wv >> 16) & 255u, wv & 255u, k)) return -1;
    return 0;
}

void mvt6_set_pages(Mvt6 *m, const u16 *pg, const u8 *cart, u32 head_pages) { m->pg = pg; m->cart = cart; m->head_pages = head_pages; }

static void copy_bytes(const Mvt6 *m, u32 fo, u32 n, u8 *d)
{
    while (n) {
        u32 fp = fo >> 12, in = fo & 4095u, c = 4096u - in; const u8 *s;
        if (c > n) c = n;
        if (fp < m->head_pages) s = m->head + fo; else if (m->pg) s = m->cart + 4096u * m->pg[fp - m->head_pages] + in; else s = 0;
        while (c--) { *d++ = s ? *s++ : 0; n--; fo++; }
    }
}

#ifdef MVT6_VLC2
/* lane vlc2 (RUNTIME 62): the tile decoder on SH2ZAM's vlc-2 step. The reader stays in registers; the table is chosen per symbol (row: the previous row symbol, dictionary, pair: the class of the byte above and the nibble to the left).
   Same symbols and the same bits as rows_c / mvt6_rows. sp may be odd (sh2z_vlc2_begin reads the first three bytes then). Host: the portable C definition of the step (same results). */
static const u8 zero16[16] __attribute__((aligned(4)));
#if defined(__sh__) && !defined(MVT6_HOST)
#define LDS16(b, i) ((b)[i])
#define PUT32(p, v) (*(u32 *)(p) = (v))
#else
#define LDS16(b, i) ((short)BE16((const u8 *)(b) + 2 * (i)))
#define PUT32(p, v) { u32 v_ = (v); (p)[0] = (u8)(v_ >> 24); (p)[1] = (u8)(v_ >> 16); (p)[2] = (u8)(v_ >> 8); (p)[3] = (u8)v_; }
#endif
#ifndef MVT6_UNROLL
#define MVT6_UNROLL 1
#endif
#if defined(MVT6_PAIR) && !defined(MVT6_V2ASM)
#error "layout 2 (MVT6_PAIR) is read by mvt6_v2.S only: the C step of the library reads layout 1"
#endif
static void rows_v2(const Mvt6 *m, const u8 *sp, u8 *dst)
{
    sh2z_vlc2_reader_t r; const u8 *const rowt = m->rowt, *const dictt = m->dictt, *const dict = m->dict; const signed char *const km = (const signed char *)m->acl; const short *const mm = (const short *)m->map;
    u8 *d = dst; const u8 *ab = zero16; u32 S = 0, row;
    sh2z_vlc2_begin(&r, sp, 0);
    for (row = 0; row < 16; row++) {
        u32 kinds, side;
        S = sh2z_vlc2_decode(&r, rowt + 16u * S, 5);
        kinds = S;                                      /* S = 4 * (right class * 4 + left class), see mvt6_vlc2.py: the low two bits of S >> 2 are the left half */
        for (side = 0; side < 2; side++) {
            kinds >>= 2;
            if ((kinds & 3u) == 0) { PUT32(d, 0u); }
            else if ((kinds & 3u) == 1) { PUT32(d, BE32(ab)); }
            else if ((kinds & 3u) == 2) { u32 e = sh2z_vlc2_decode(&r, dictt, 6); PUT32(d, BE32(dict + 4u * e)); }      /* (BE32 evaluates its argument four times on a host) */
            else {
                u32 lv = side ? (d[-1] & 15u) : 0, j;
                const signed char *a = (const signed char *)ab;
#if MVT6_UNROLL
                _Pragma("GCC unroll 4")
#endif
                for (j = 0; j < 4; j++) {
                    u32 s = sh2z_vlc2_decode(&r, (const u8 *)mm + LDS16(mm, km[a[j]] | (int)lv), 6);
                    d[j] = (u8)s; lv = s & 15u;
                }
            }
            d += 4; ab += 4;
        }
        ab = d - 8;
    }
}
#endif

#if !(defined(__sh__) && !defined(MVT6_HOST) && !defined(MVT6_NOASM)) && !defined(MVT6_VLC2)     /* the C reference rows_c is left out of the console build: the assembly is the decoder (a few hundred bytes of high RAM) */
#define NEED { if (nb <= 16) { bb |= SHL16(RD16(sp), nb); sp += 2; nb += 16; } }
/* one symbol: t = the S array (2^W bytes) followed by the N array, pool = the second level pool for a code longer than the window; S = symbol, N = 4 * (len - 1), or N & 0x80: xb = (N >> 4) & 7, offset = S + 256 * (N & 15) in u16 entries
   of the pool, entry = sym << 8 | N */
#define SYM(t, wm, wb, pool, out) { u32 s_, n_, l_; NEED; s_ = ((const u8 *)(t))[bb & (wm)]; n_ = ((const u8 *)(t))[(wm) + 1u + (bb & (wm))];     if (n_ & 0x80u) { u32 e_ = T16((const u16 *)(pool) + (s_ | ((n_ & 15u) << 8)) + ((bb >> (wb)) & (p2[(n_ >> 4) & 7u] - 1u))); s_ = e_ >> 8; n_ = e_ & 255u; }     l_ = (n_ >> 2) + 1u; bb = SHR1(bb, l_); nb -= l_; (out) = s_; }

static void rows_c(Mvt6 *m, const u8 *sp, u32 sh, u8 *dst)
{
    u32 bb, nb, r, p = 0, w1b = 0, wrb = 0, wdb = 0, wv;
    bb = RD16(sp); sp += 2; nb = 16;
    if (sh) { bb >>= 8; nb -= 8; }
    wv = m->w1 + 1u; while (wv > 1u) { wv >>= 1; w1b++; }
    wv = m->wr + 1u; while (wv > 1u) { wv >>= 1; wrb++; }
    wv = m->wd + 1u; while (wv > 1u) { wv >>= 1; wdb++; }
    for (r = 0; r < 16; r++) {
        u32 R, side;
        SYM((const u8 *)m->rowt + 2u * (m->wr + 1u) * p, m->wr, wrb, 0, R)
        R >>= 2; p = R;
        for (side = 0; side < 2; side++) {
            u32 c = (R >> (2 - 2 * side)) & 3u, q = 2 * r + side;
            if (c == 0) { ST32(dst, q, 0u); }
            else if (c == 1) { ST32(dst, q, LD32(dst, q - 2)); }
            else if (c == 2) { u32 s; SYM(m->dictt, m->wd, wdb, m->l2[16], s) ST32(dst, q, BE32(m->dict + 4u * s)); }
            else {
                u32 lv = side ? (LD32(dst, q - 1) & 15u) : 0, j;
                for (j = 0; j < 4; j++) {
                    u32 ab = q >= 2 ? dst[4 * (q - 2) + j] : 0, s; const u8 *blk;
                    blk = (const u8 *)m->pairt + T16(m->map + 2u * ((u32)((int)(signed char)m->acl[ab ^ 128u] + 128) + lv));
                    SYM(blk, m->w1, w1b, blk + 2u * (m->w1 + 1u), s)
                    dst[4 * q + j] = (u8)s; lv = s & 15u;
                }
            }
        }
    }
}
#endif

#ifdef MVT6_VLC2
#ifdef MVT6_V2ASM
extern void mvt6_rows_v2(Mvt6 *m, const u8 *sp, u8 *dst);      /* mvt6_v2.S: the same on the vlc-2 step in assembly */
#define ROWS(m, sp, sh, dst) mvt6_rows_v2(m, (sp) + (sh), dst)
#else
#define ROWS(m, sp, sh, dst) rows_v2(m, (sp) + (sh), dst)
#endif
#elif defined(__sh__) && !defined(MVT6_HOST) && !defined(MVT6_NOASM)
extern void mvt6_rows(Mvt6 *m, const u8 *sp, u32 sh, u8 *dst);
#define ROWS(m, sp, sh, dst) mvt6_rows(m, sp, sh, dst)
#else
#define ROWS(m, sp, sh, dst) rows_c(m, sp, sh, dst)
#endif

int mvt6_tile(Mvt6 *m, u32 code, u8 *dst)
{
    long lo = 0, hi = (long)m->nseg - 1; u32 slot = 0xffffffffu, off, ln, i, fo;
    const u8 *sp; u8 buf[272] __attribute__((aligned(4)));
    if (code < m->lo || code >= m->hi) { m->t_absent++; return -1; }
    while (lo <= hi) {
        long mid = (lo + hi) >> 1; const u8 *s = m->segs + 12 * mid; u32 slo = BE32(s);
        if (code < slo) hi = mid - 1;
        else if (code - slo >= BE32(s + 4)) lo = mid + 1;
        else { slot = BE32(s + 8) + (code - slo); break; }
    }
    if (slot == 0xffffffffu) { m->t_absent++; return -1; }
    ln = m->lens[slot];
    if (!ln) { m->t_blank++; return 0; }
    if (ln == 1u) { m->t_absent++; return -1; }       /* lane fit2: a bridging filler slot (the writer joins segments to stay under 96): the file does not hold this code, the next file is asked */
    off = BE32(m->grp + 4u * (slot >> 4));
    for (i = slot & ~15u; i < slot; i++) off += m->lens[i];
    fo = m->bits_off + off;
    if ((fo & 4095u) + ln + 4u > 4096u && (fo >> 12) + 1u >= m->head_pages) {
        copy_bytes(m, fo & ~1u, ln + 6u, buf); sp = buf; m->t_cross++;
    } else if ((fo >> 12) < m->head_pages) sp = m->head + (fo & ~1u);
    else sp = m->cart + 4096u * m->pg[(fo >> 12) - m->head_pages] + ((fo & 4095u) & ~1u);
    ROWS(m, sp, fo & 1u, dst);
    m->t_hit++;
    return 1;
}
