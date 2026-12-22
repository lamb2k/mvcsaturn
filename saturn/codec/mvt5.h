/* SPDX-License-Identifier: MIT
 * mvt5.h (lane fullart, 2026-11-16; table layout and fast decoder by lane artfit-dec, 2026-11-17): reader and tile decoder for the character art file MXnn.BIN in the MVT5 "la" format (full size, lossless),
 * docs/notes/ART75.md section 5 and docs/notes/RUNTIME.md sections 34 and 35. Writer and reference reader: tools/gfx/art75_build.py (build(), read()); this file is the SH-2 side.
 * Original code; the fast table fill and the shifts without a variable shift instruction are the methods of artz_inflate.c (same repo).
 * Plain C (mvt5.c, the reference and the fallback) plus SH-2 assembly (mvt5_sh2.S, the same result, faster). No libc, no malloc. Big endian SH-2 or any host (-DMVT5_HOST reads big
 * endian fields byte wise). One caller at a time per Mvt5 (runs on the slave).
 *
 * File: head (header, dictionary, segments, length bytes, group bases, Huffman tables, block table) padded to 2,048 bytes, then the bit stream. The head sits in contiguous memory (the cart pool);
 * the stream pages may be anywhere: mvt5_set_pages gives the page map. Tiles never need the block table (full size: no shrunk blocks, every tile is at its CPS code).
 * Tile coding: 8 byte header (planes A, B), per half row of 32: payload or not; dictionary hit (u16 byte offset into the 256 entry dictionary) or 8 nibbles, each coded with the table
 * chosen by the nibble to its left and the nibble of the half row two before (the row above): 256 tables. Bits are packed least significant first.
 *
 * Decode tables (built by mvt5_open_begin / mvt5_open_step into the caller's block, MVT5_TAB_BYTES, 4 byte aligned; the code aligns inside it to 256):
 *   nibble fast tables  271 x 16 B   4 bit window, one byte per entry, one cache line per context; address T0 + 272 * l + 16 * a with T0 = table base + 2304 and l, a = the left and above nibbles as -8..7;
 *                                    entry = 16 * s + 4 * (len - 1) (s = the nibble as -8..7), 1 = longer than 4 bits
 *   nibble slow records 271 x 32 B   canonical limits for the codes of 5 to 12 bits (used for about 8 percent of the nibbles)
 *   byte tables         4 contexts   window = longest code of the context (10 bits for the two header planes, 3 and 7 for the dictionary offset), entry = sym << 8 | 4 * (len - 1)
 *   copies in RAM       dictionary (1 KB), segment list (12 B a segment), the per character table of next context pointers (256 B)
 * Shared constant tables (F, V, TE, TO, bit reverse, highest bit) are in mvt5_sh2.S, about 3.7 KB, with the code.
 * The Mvt5 struct is read by mvt5_sh2.S at fixed offsets (the MVT5_O_* constants below, checked by test_mvt5.c). */
#ifndef MVT5_H
#define MVT5_H
#include <stdint.h>

#define MVT5_BYTE_COST 20u        /* open_step budget units of one byte table (about 29,000 cycles MODELLED; a nibble table is 1 unit, about 1,400 cycles) */
#define MVT5_TAB_FIXED 18670u      /* bytes of the tables apart from the 12 per segment copy (lane artfit: the loader sizes each file's block as MVT5_TAB_FIXED + 12 * nseg + 512) */
#define MVT5_TAB_BYTES 32768u      /* caller's block; the tables use 18,700 to 19,700 bytes for the 15 files (18,670 plus 12 per segment of the file), see docs/notes/RUNTIME.md 35.1 */

typedef struct { uint8_t off[4]; uint8_t sl[8]; uint16_t lim[9]; uint8_t pad[2]; } Mvt5Slow;   /* byte fields first: the SH-2 byte displacement reaches 15 */   /* 32 B: symbol list offsets by code length 5 to 12 (nibbles), symbols sorted by (length, value) (nibbles), limits of the 4 to 12 bit codes (12 bit window, left aligned) */

typedef struct {
    const uint16_t *bt[4];         /*   0 byte tables (the assembly reads the first six fields: keep them within the first 60 bytes) */
    uint32_t bmask[4];             /*  16 their window masks */
    const uint8_t *dict;           /*  32 dictionary, RAM copy (u32 per entry, indexed by byte offset) */
    const uint32_t *lp;            /*  36 per character next context pointers, centered (entry for the table byte e at lp + e) */
    uint32_t nsbias;               /*  40 slow record of a table at np = 2 * np + nsbias (mod 2^32) */
    uint32_t nd;                   /*  44 dictionary entries */
    const uint8_t *head;           /*  48 file image base (contiguous head, at least bits_off bytes) */
    const uint8_t *lens;           /*  52 length bytes (one per index) */
    const uint8_t *grp;            /*  56 group bases (u32 per 16 indexes) */
    const uint8_t *segs;           /*  60 segment list, RAM copy: u32 lo, count, first index (12 B each) */
    uint32_t nseg;                 /*  64 */
    uint32_t bits_off;             /*  68 */
    uint32_t head_pages;           /*  72 */
    const uint16_t *pg;            /*  76 cart page number of file page (head_pages + i), as the loader recorded it */
    const uint8_t *cart;           /*  80 address of cart page 0 (0x02400000 on the console; a host buffer in the test) */
    uint32_t lo, hi;               /*  84, 88 first code and one past the last code of the file */
    uint8_t *nl1;                  /*  92 nibble fast tables */
    Mvt5Slow *nslow;               /*  96 nibble slow records */
    uint32_t t_hit, t_blank, t_absent, t_cross;   /* 100 counters (free to read) */
    uint32_t id, nidx, file_bytes; /* 116 */
    uint32_t next, tab_off;        /* 128 mvt5_open_step: next decode table to build (0 to 3 byte contexts, 4 to 259 nibble contexts); file offset of the Huffman tables */
    uint8_t *tab;                  /* 136 the caller's block */
    uint32_t tab_bytes;            /* 140 size of the caller's block; 0 = MVT5_TAB_BYTES. The loader sets it before mvt5_open_begin (lane artfit); a file whose tables do not fit is refused */
} Mvt5;
#define MVT5_O_BT 0u
#define MVT5_O_BMASK 16u
#define MVT5_O_DICT 32u
#define MVT5_O_LP 36u
#define MVT5_O_NSBIAS 40u

/* 0 on success, -1 if the image is not an MVT5 la file or a table is malformed. Builds the decode tables in tab (MVT5_TAB_BYTES). Cost: see docs/notes/RUNTIME.md 35.1 (MODELLED). */
int mvt5_open(Mvt5 *m, const uint8_t *head, uint8_t *tab);
/* the same in steps, so the slave can spread the table build over several frames: begin reads the header, lays out the tables and copies the dictionary and the segment list (the tables are not usable yet),
   each step builds tables while its budget n lasts (4 byte contexts first, each MVT5_BYTE_COST units, then 256 nibble contexts, 1 unit each; always at least one table per call). Modelled cost: about 1,400 cycles a unit (MODELLED, docs/notes/RUNTIME.md 35.1). step returns 1 when all are built, 0 when more are left, -1 on a malformed table. */
int mvt5_open_begin(Mvt5 *m, const uint8_t *head, uint8_t *tab);
int mvt5_open_step(Mvt5 *m, uint32_t n);
void mvt5_set_pages(Mvt5 *m, const uint16_t *pg, const uint8_t *cart, uint32_t head_pages);
/* decode tile `code` into dst (128 bytes, 4 byte aligned). 1 = decoded, 0 = blank tile of the file, -1 = the file does not hold the code (try the next file) */
int mvt5_tile(Mvt5 *m, uint32_t code, uint8_t *dst);
#endif
