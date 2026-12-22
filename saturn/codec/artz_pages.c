/* SPDX-License-Identifier: MIT
 * artz_pages.c (lane artz, 2026-11-16): the CZnn.BIN reader and the 16 page cache. See artz.h and docs/notes/ARTZ.md. Original code. */
#include "artz.h"

#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__ && !defined(ARTZ_HOST)
#define BE32(p) (*(const artz32 *)(p))
#else
#define BE32(p) (((artz32)((const artz8 *)(p))[0] << 24) | ((artz32)((const artz8 *)(p))[1] << 16) | ((artz32)((const artz8 *)(p))[2] << 8) | ((const artz8 *)(p))[3])
#endif

int artz_open(ArtzFile *f, const artz8 *im)
{
    if (im[0] != 'M' || im[1] != 'V' || im[2] != 'Z' || im[3] != '2') return -1;
    f->file = im; f->id = BE32(im + 4); f->nseg = BE32(im + 8); f->nidx = BE32(im + 12); f->npages = BE32(im + 16);
    f->dict = im + BE32(im + 20); f->segs = im + BE32(im + 24); f->pdir = im + BE32(im + 28); f->idx = im + BE32(im + 32); f->data = im + BE32(im + 36);
    return 0;
}

int artz_locate(const ArtzFile *f, artz32 code, artz32 *page, artz32 *off)
{
    artz32 i;
    for (i = 0; i < f->nseg; i++) {
        const artz8 *s = f->segs + 12 * i; artz32 lo = BE32(s);
        if (code >= lo && code - lo < BE32(s + 4)) {
            artz32 v = BE32(f->idx + 4 * (BE32(s + 8) + code - lo));
            if (v == 0xFFFFFFFFul) return 0;
            *page = v >> 12; *off = v & 0xFFF; return 1;
        }
    }
    return 0;
}

void artz_cache_init(ArtzCache *c, artz8 *mem, ArtzWork *w)
{
    artz32 i;
    c->mem = mem; c->work = w; c->tick = 0; c->hits = c->misses = c->inflated_bytes = c->direct = c->errors = 0;
    for (i = 0; i < ARTZ_NSLOT; i++) { c->tf[i] = 0; c->tp[i] = 0; c->age[i] = 0; }
}

void artz_cache_drop(ArtzCache *c, const ArtzFile *f)
{
    artz32 i;
    for (i = 0; i < ARTZ_NSLOT; i++) if (c->tf[i] == f) c->tf[i] = 0;
}

const artz8 *artz_page(ArtzCache *c, const ArtzFile *f, artz32 n)
{
    artz32 i, victim = 0, o; artz8 *slot; long got;
    if (n >= f->npages) return 0;
    o = BE32(f->pdir + 4 * n);
    if (o >> 31) { c->direct++; return f->data + (o & 0x7FFFFFFFul); }
    for (i = 0; i < ARTZ_NSLOT; i++) if (c->tf[i] == f && c->tp[i] == n) { c->age[i] = ++c->tick; c->hits++; return c->mem + ARTZ_PAGE * i; }
    for (i = 0; i < ARTZ_NSLOT; i++) { if (c->tf[i] == 0) { victim = i; break; } if (c->age[i] < c->age[victim]) victim = i; }
    slot = c->mem + ARTZ_PAGE * victim;
    c->tf[victim] = 0;
    got = artz_inflate(f->data + o, slot, ARTZ_PAGE, c->work);
    if (got != (long)ARTZ_PAGE) { c->errors++; return 0; }
    c->tf[victim] = f; c->tp[victim] = n; c->age[victim] = ++c->tick; c->misses++; c->inflated_bytes += ARTZ_PAGE;
    return slot;
}

const artz8 *artz_tile_blob(ArtzCache *c, const ArtzFile *f, artz32 code)
{
    artz32 pg, off; const artz8 *p;
    if (!artz_locate(f, code, &pg, &off)) return 0;
    p = artz_page(c, f, pg);
    return p ? p + off : 0;
}
