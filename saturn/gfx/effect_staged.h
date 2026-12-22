#ifndef MVC_EFFECT_STAGED_H
#define MVC_EFFECT_STAGED_H
#include <cd/sat_lzdec.h>

/* ST00 experiment. Only for the verified 81-sector image produced by
 * effect_reads.py. As with the boot decoder the caller must guarantee
 * trusted DEFLATE bytes. Validate descriptors before consuming a stream.
 * Zero-initialize once per transfer. No backup/index writes until done. */
enum {
    MVC_FX_RUN_BYTES = 104 * 4096,
    MVC_FX_PACKED = 81 * 2048,
    MVC_FX_RAW = 360064,
    MVC_FX_PRELOAD = 57856
};
typedef struct {
    LzCtx z;
    unsigned input, output, step, group;
} MvcFxStaged;

/* One independent stream. Return 0 for more, 1 on completion, -1 on
 * rejection. Discard the entire reservation after any rejection. */
static inline int mvc_fx_staged_step(MvcFxStaged *s, lz8 *run, lz8 *preload)
{
    static const lz8 end_step[] = {12,26,43,60,76,92,106,118,120};
    unsigned limit, n, size, offset, remaining, last;
    lz8 *src, *dst;
    if (s->group >= 9 || s->step >= end_step[s->group] ||
        s->output >= MVC_FX_RAW + MVC_FX_PRELOAD) return -1;
    limit = s->group == 8 ? MVC_FX_PACKED : (s->group+1)*20480;
    if (s->input < s->group*20480 || s->input > limit-4 || (s->input & 3))
        return -1;
    offset = MVC_FX_RUN_BYTES - MVC_FX_PACKED + s->input;
    src = run + offset;
    n = ((unsigned)src[0]<<8) | src[1];
    size = ((unsigned)src[2]<<8) | src[3];
    if (!n || n > 4096 || size < 8 || (size & 3) ||
        size > limit - s->input - 4) return -1;
    if (s->output < MVC_FX_RAW) {
        if (s->output + n > offset || s->output+n > MVC_FX_RAW) return -1;
        dst = run + s->output;
    } else {
        if (s->output+n > MVC_FX_RAW + MVC_FX_PRELOAD) return -1;
        dst = preload + (s->output - MVC_FX_RAW);
    }
    remaining = limit - s->input - 4 - size;
    last = s->step+1 == end_step[s->group];
    if ((last && remaining >= 2048) || (!last && remaining < 12) ||
        ((s->step == 119) != (s->output+n == MVC_FX_RAW+MVC_FX_PRELOAD)))
        return -1;
    if (lz_inflate(&s->z,src+4,dst,dst+n) != (long)n) return -1;
    s->output += n;
    s->step++;
    if (last) { s->group++; s->input = limit; }
    else s->input += 4 + size;
    return s->step == 120;
}
#endif
