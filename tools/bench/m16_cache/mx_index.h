/* Single-reader benchmark for the M16 map and team art directory.
   The caller owns the object, the open handle and the media generation.
   Always open normally. On miss read the ordinary header, then remember.
   Keep the normal seek and payload checks. Never save a bounce pointer. */
#ifndef M16_MX_INDEX_H
#define M16_MX_INDEX_H

#define MX_ENTRIES 52u
#define MX_BYTES (344u * 2048u)

struct mx_index {
    unsigned int generation;
    unsigned short entry[MX_ENTRIES][2];
};

static unsigned int mx_be16(const unsigned char *p)
{
    return ((unsigned int)p[0] << 8) | p[1];
}

static int mx_file(const char *name, long bytes)
{
    const char *id = "MX79.BIN";
    if (!name || bytes != (long)MX_BYTES) return 0;
    while (*id) {
        if (*name++ != *id++) return 0;
    }
    return !*name;
}

static int mx_valid(unsigned int first, unsigned int count)
{
    return first >= 2u && first < MX_BYTES / 2048u &&
           count && count <= MX_BYTES / 2048u - first;
}

/* Generation zero disables reuse. Reset before a media change, remount,
   failed read or seek. The generation must never alias a previous mount. */
static void mx_reset(struct mx_index *m)
{
    m->generation = 0;
}

static int mx_remember(struct mx_index *m, unsigned int generation,
                       const char *name, long bytes,
                       const unsigned char *header, long got)
{
    unsigned int i, end = 2;
    mx_reset(m);
    if (!generation || !mx_file(name, bytes) || !header || got != 2048 ||
        mx_be16(header) != 0x4d56u || mx_be16(header + 2) != 0x424fu ||
        mx_be16(header + 4) != MX_ENTRIES) return 0;
    for (i = 0; i < MX_ENTRIES; ++i) {
        unsigned int first = mx_be16(header + 8 + 4*i);
        unsigned int count = mx_be16(header + 10 + 4*i);
        /* Empty entries are unavailable. Their offsets may precede end. */
        if (count) {
            if (first != end || !mx_valid(first, count)) return 0;
            end += count;
        }
        m->entry[i][0] = (unsigned short)first;
        m->entry[i][1] = (unsigned short)count;
    }
    if (end != MX_BYTES / 2048u) return 0;
    m->generation = generation;
    return 1;
}

/* Return zero for the ordinary path. Only a hit publishes first_sector. */
static unsigned int mx_lookup(const struct mx_index *m, unsigned int generation,
                              const char *name, long bytes, unsigned int key,
                              unsigned int *first_sector)
{
    unsigned int first, count;
    if (!generation || generation != m->generation || key >= MX_ENTRIES ||
        !mx_file(name, bytes)) return 0;
    first = m->entry[key][0];
    count = m->entry[key][1];
    if (!mx_valid(first, count)) return 0;
    *first_sector = first;
    return count * 2048u;
}
#endif
