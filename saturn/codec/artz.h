/* SPDX-License-Identifier: MIT
 * artz.h (lane artz, 2026-11-16): per page deflate for the character art files (CZnn.BIN, format v2, docs/notes/ARTZ.md section 3) and a 16 page cache in high RAM.
 * New files only: nothing in saturn/rt or saturn/gfx includes this yet. The art loader that wants it calls the functions at the bottom (section 5 of ARTZ.md has the call sequence).
 * Plain C, no libc, no malloc. Big endian SH-2 or any host (the host build, -DARTZ_HOST, reads the big endian fields byte wise; same source text is what the PC test checks).
 * Runs on either CPU; meant for the slave SH-2 (nothing here touches the master's state, no interrupts, no atomics: one caller at a time per ArtzCache). */
#ifndef ARTZ_H
#define ARTZ_H
#include <stdint.h>

#define ARTZ_PAGE   4096u
#define ARTZ_NSLOT  16u            /* pages in the cache: 64 KB of high RAM */
#define ARTZ_LB     10u            /* literal/length fast table bits */
#define ARTZ_DB     8u             /* distance fast table bits */

typedef uint8_t artz8; typedef uint16_t artz16; typedef uint32_t artz32;

/* work area of one inflate: 3,696 bytes, 4 byte aligned, any RAM (not the cart). Contents are scratch between calls. */
typedef struct {
    artz16 ltab[1u << ARTZ_LB], dtab[1u << ARTZ_DB];
    artz16 lcnt[16], lsym[288], dcnt[16], dsym[32];
    artz8 lens[320];
} ArtzWork;

/* Raw deflate (RFC 1951) stream at src (EVEN address; up to 4 bytes beyond its last byte are read) into dst, at most cap bytes.
   Returns the number of bytes written, or -1 on a malformed stream or overrun. Never writes beyond dst + cap. */
long artz_inflate(const artz8 *src, artz8 *dst, artz32 cap, ArtzWork *w);

/* One opened art file. The file image (head and compressed pages) is already in memory, for example in the cart; nothing is copied. */
typedef struct {
    const artz8 *file;            /* image base (even address) */
    artz32 id, nseg, nidx, npages;
    const artz8 *dict;            /* hrd half row dictionary: 4096 big endian u32 (copy it to the character's RAM table block) */
    const artz8 *segs;            /* nseg x (lo, count, first index entry), big endian u32 */
    const artz8 *pdir;            /* npages + 1 big endian u32: offset into data, bit 31 = stored (not deflated) */
    const artz8 *idx;             /* nidx big endian u32: 0xFFFFFFFF blank, else (page << 12) | offset of the hrd blob in the raw page */
    const artz8 *data;
} ArtzFile;

/* 0 on success, -1 when the image is not an MVZ2 file */
int artz_open(ArtzFile *f, const artz8 *image);
/* locate tile `code`: 1 and (*page, *off) when the file holds it, 0 when blank or not in the file */
int artz_locate(const ArtzFile *f, artz32 code, artz32 *page, artz32 *off);

typedef struct {
    artz8 *mem;                   /* ARTZ_NSLOT * ARTZ_PAGE bytes, 4 byte aligned, in high RAM */
    ArtzWork *work;
    const ArtzFile *tf[ARTZ_NSLOT]; artz32 tp[ARTZ_NSLOT], age[ARTZ_NSLOT], tick;
    artz32 hits, misses, inflated_bytes, direct, errors;   /* statistics, free to read and clear */
} ArtzCache;

void artz_cache_init(ArtzCache *c, artz8 *mem, ArtzWork *w);
/* forget every slot of file f (call before its pages in the cart are given back) */
void artz_cache_drop(ArtzCache *c, const ArtzFile *f);
/* The raw 4 KB page n of f. A stored page is returned in place (no copy, no slot); a deflated page is inflated into the least recently used slot on a miss.
   The pointer stays valid until ARTZ_NSLOT further distinct pages have been asked for. NULL on a bad page or stream. */
const artz8 *artz_page(ArtzCache *c, const ArtzFile *f, artz32 n);
/* the hrd blob of tile `code` (pass it to hrd_dec with the character's dictionary), or NULL when blank or absent */
const artz8 *artz_tile_blob(ArtzCache *c, const ArtzFile *f, artz32 code);

/* ---- tile granular alternative (MVT2, tools/gfx/artz_thuff.py; measured in docs/notes/ARTZ.md section 4): one static Huffman code set per character, every hrd blob bit packed on its own and
   decoded alone, so there is no page, no cache and no per page header. 8 contexts that follow the hrd blob structure (header plane A, plane B, dictionary hit high and low byte, the four bytes of a raw half);
   8 fast tables of 1,024 u16 = 16 KB of RAM per character. dst must be 4 byte aligned and have room for the blob (at most 136 bytes + 4). */
#define ARTZ_NCTX 8u
typedef struct {
    artz16 tab[ARTZ_NCTX][1u << ARTZ_LB];
    const artz8 *stream, *dict, *segs, *idx; artz32 id, nseg, nidx;
} ArtzTH;
/* open an MVT2 image: build the fast tables (once per character, about 190,000 cycles modelled), keep the bit stream pointer (even address). 0 or -1. */
int artz_th_open(ArtzTH *t, const artz8 *image);
/* the index word of tile `code` (bit offset << 8 | blob length), 0xFFFFFFFF when the file does not hold it (blank or absent) */
artz32 artz_th_entry(const ArtzTH *t, artz32 code);
/* decode the blob of one tile: entry = the index word (bit offset << 8 | blob length). Returns the blob length in bytes, or -1. */
int artz_th_blob(const ArtzTH *t, artz32 entry, artz8 *dst);
#endif
