#ifndef MVC_GRAN_READ_H
#define MVC_GRAN_READ_H

/* The master serializes arena appends. Padding may land only in the unused
   suffix before any possible tail tables or fill slots. Near that boundary
   finish the last sector through the slave's existing rom_tl buffer. */
static inline unsigned mvc_gran_direct(unsigned bytes, unsigned room)
{
    unsigned pad = (0u - bytes) & 2047u;
    return bytes <= room && pad <= room - bytes ? bytes + pad : bytes & ~2047u;
}

static inline int mvc_gran_read(volatile unsigned char *dst, unsigned bytes,
                                 unsigned room, unsigned char *tail, long *error)
{
    long rd;
    unsigned i, direct = mvc_gran_direct(bytes, room);
    unsigned remaining = direct < bytes ? bytes - direct : 0u;
    while (direct) {
        unsigned n = direct / 2048u;
        if (n > 16u) n = 16u;
        rd = d_read((void *)dst, (long)n);
        if (rd < (long)(n * 2048u)) { *error = rd; return 0; }
        dst += n * 2048u;
        direct -= n * 2048u;
    }
    if (remaining) {
        rd = d_read(tail, 1);
        if (rd < 2048L) { *error = rd; return 0; }
        for (i = 0; i < remaining; ++i) dst[i] = tail[i];
    }
    return 1;
}
#endif
