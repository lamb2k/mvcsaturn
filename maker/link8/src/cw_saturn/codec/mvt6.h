/* SPDX-License-Identifier: MIT
 * mvt6.h (lane fastcodec, 2026-11-17): reader and tile decoder for the character art file MXnn.BIN in the MVT6 format (full size, lossless), docs/notes/RUNTIME.md section 47.
 * Writer and reference reader: tools/gfx/mvt6_build.py. Same content and file framing as MVT5 la (mvt5.h), other tile coding: 16 row symbols per tile (class of both half rows, context = the row before),
 * a dictionary hit is one symbol, a raw half row is four byte pairs coded with K clusters of (class of the byte above, left nibble), every code table is stored ready to use in the file head (no table build at load),
 * longer codes than the first level window go through second level tables. Original code. No libc, no malloc. Big endian SH-2 or any host (-DMVT6_HOST reads big endian fields byte wise). One caller at a time per Mvt6.
 * File: head (header, dictionary, segments, length bytes, group bases, decode tables) padded to 2,048 bytes, then the bit stream; the head sits in contiguous memory (the cart pool), the stream pages may be anywhere
 * (mvt6_set_pages gives the page map). Bits are packed least significant first.
 * Table layouts (header word at 56, byte 3): 0 = as written by mvt6_build.py (decoder mvt6_sh2.S), 1 = SH2ZAM vlc-2 tables made from a layout 0 file by tools/gfx/mvt6_vlc2.py (decoder mvt6_v2.S, or rows_v2 in mvt6.c),
 * built with -DMVT6_VLC2; a build opens only its own layout. Layout 1: field 4 * len, escape 64 + 4 * xb, groups after the first level of the same table, pair blocks after the map and reached by a signed 16 bit
 * distance from the middle of the map; the class table and map pointers of Mvt6 are those middles. See docs/notes/RUNTIME.md section 62. */
#ifndef MVT6_H
#define MVT6_H
#include <stdint.h>

#ifdef MVT6_VLC2
#define MVT6_RAM_BYTES 2176u     /* lane vlc2 (layout 1): dictionary copy (1 KB) and segment list (12 B each, at most 96); the second level index is gone */
#else
#define MVT6_RAM_BYTES 2304u     /* the caller's block: dictionary copy (1 KB), segment list (12 B each, at most 96 segments), pointer table (68 B) */
#endif

typedef struct {
    const uint8_t *rowt;           /*   0 row symbol tables, 16 x (S, N arrays of 1 << WR bytes), context = the previous row symbol (S = symbol * 4) */
    const uint8_t *dictt;          /*   4 dictionary index table (S, N arrays of 1 << WD bytes) */
    const uint8_t *pairt;          /*   8 pair table blocks (S, N arrays of 1 << W1 bytes, then the second level pool), found through map */
    const uint8_t *acl;            /*  12 class of the byte above, times 16, indexed by the byte */
    const uint8_t *map;            /*  16 byte offset of the cluster block from pairt, u16 per (class * 16 + left nibble) */
    const uint32_t *l2;            /*  20 second level pool addresses (RAM copy): [16] = the dictionary table's pool (0 to 15: no second level) */
    const uint8_t *dict;           /*  24 dictionary, RAM copy (u32 per entry, indexed by 4 x symbol) */
    const uint8_t *head;           /*  28 file image base (contiguous head) */
    const uint8_t *lens;           /*  32 length bytes (one per index) */
    const uint8_t *grp;            /*  36 group bases (u32 per 16 indexes) */
    const uint8_t *segs;           /*  40 segment list, RAM copy: u32 lo, count, first index (12 B each) */
    uint32_t nseg;                 /*  44 */
    uint32_t bits_off;             /*  48 */
    uint32_t head_pages;           /*  52 */
    const uint16_t *pg;            /*  56 cart page number of file page (head_pages + i) */
    const uint8_t *cart;           /*  60 address of cart page 0 (0x02400000 on the console) */
    uint32_t lo, hi;               /*  64, 68 first code and one past the last code of the file */
    uint32_t wr, wd, w1;           /*  72 first level window masks (2^W - 1) of the row, dictionary and pair tables */
    uint32_t t_hit, t_blank, t_absent, t_cross;   /* 84 counters (free to read) */
    uint32_t id, nidx, file_bytes, k;   /* 100 */
} Mvt6;
#define MVT6_O_ROWT 0u
#define MVT6_O_DICTT 4u
#define MVT6_O_PAIRT 8u
#define MVT6_O_ACL 12u
#define MVT6_O_MAP 16u
#define MVT6_O_L2 20u
#define MVT6_O_DICT 24u
#define MVT6_O_WR 72u
#define MVT6_O_WD 76u
#define MVT6_O_W1 80u

/* 0 on success, -1 if the image is not an MVT6 file or does not fit. im = the head (contiguous), ram = MVT6_RAM_BYTES bytes (4 byte aligned). Cost: one copy of the dictionary and the segment list (about 8,900 cycles, MODELLED). */
int mvt6_open(Mvt6 *m, const uint8_t *im, uint8_t *ram);
void mvt6_set_pages(Mvt6 *m, const uint16_t *pg, const uint8_t *cart, uint32_t head_pages);
/* decode tile `code` into dst (128 bytes, 4 byte aligned). 1 = decoded, 0 = blank tile of the file, -1 = the file does not hold the code (try the next file) */
int mvt6_tile(Mvt6 *m, uint32_t code, uint8_t *dst);
#endif
