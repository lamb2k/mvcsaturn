#ifndef MVC_ROMD_SECTORS_H
#define MVC_ROMD_SECTORS_H

/* Slave-only metadata for the static Classic fight arena. One tag per
 * complete 2 KiB sector. Hits do not advance the insertion cursor.
 * The caller must invalidate before any pack write or change of media. */
#define MVC_SECTOR_COUNT 28u
#define MVC_SECTOR_BYTES (MVC_SECTOR_COUNT * 2048u)
#define MVC_SECTOR_TAIL (24u * 128u + 512u)
#define MVC_SECTOR_MIN (MVC_SECTOR_BYTES + MVC_SECTOR_TAIL + 2048u)

typedef struct {
    unsigned short tags[MVC_SECTOR_COUNT];
    unsigned used, next;
} MvcSectors;

static inline void mvc_sectors_clear(MvcSectors *s)
{
    s->used = s->next = 0;
}

static inline int mvc_sector_allowed(unsigned capacity, unsigned top,
                                     unsigned sec, unsigned offset, unsigned bytes)
{
    return top && !(top & 63u) && top <= capacity &&
           capacity - top >= MVC_SECTOR_MIN && sec < 3u * 1024u &&
           sec % 3u != 2u && bytes == 1024u && (offset == 0 || offset == 1024u);
}

static inline unsigned mvc_sector_index(const MvcSectors *s, unsigned sec)
{
    unsigned i;
    for (i = 0; i < s->used; ++i)
        if (s->tags[i] == sec) return i;
    return MVC_SECTOR_COUNT;
}

/* Invalidate before the reader may partially overwrite a slot. Even
 * the forced-read control uses this protocol for a resident sector. */
static inline unsigned mvc_sector_begin(MvcSectors *s, unsigned index)
{
    unsigned slot = index == MVC_SECTOR_COUNT ? s->next : index;
    s->tags[slot] = 0xffffu;
    return slot;
}

static inline void mvc_sector_commit(MvcSectors *s, unsigned index, unsigned sec)
{
    if (index == MVC_SECTOR_COUNT) {
        index = s->next;
        s->next = (index + 1u == MVC_SECTOR_COUNT) ? 0 : index + 1u;
        if (s->used < MVC_SECTOR_COUNT) ++s->used;
    }
    s->tags[index] = (unsigned short)sec;
}
#endif
