#ifndef MVC_EFFECT_TRANSFER_H
#define MVC_EFFECT_TRANSFER_H
#include <stdint.h>
#include <sh2zam/copy128_experimental.h>
#if defined(MVC_FX_ROWS) && MVC_FX_ROWS
#include <sh2zam/rows128_experimental.h>
#endif

#if defined(MVC_FX_ST00) && MVC_FX_ST00
/* Experimental ST00 only. Native B0 then B1, followed by 452 fixed
 * preloads, 122 spare B1 slots and 128 A0 slots. Requires A0 T7 for
 * NBG2 and an exact pack match. Keep the top 512 bytes for back screen. */
#if defined(MVC_FX_WARM) && MVC_FX_WARM
/* Alternate SER1 order with only the 352 opening patterns fixed. */
enum { MVC_FX_STATIC = 974, MVC_FX_SLOTS = 1324,
       MVC_FX_DYNAMIC = 2801, MVC_FX_CODES = 1420 };
#else
enum { MVC_FX_STATIC = 1074, MVC_FX_SLOTS = 1324,
       MVC_FX_DYNAMIC = 2701, MVC_FX_CODES = 1420 };
#endif

static inline unsigned mvc_fx_character(unsigned slot)
{
    if (slot < 597) return (0x4d580u >> 5) + 4u * slot;
    if (slot < 1196) return (0x6d280u >> 5) + 4u * (slot - 597);
    return (0x18000u >> 5) + 4u * (slot - 1196);
}
#else
/* Experimental ST05 layout. Use only after matching the pack and enabling
 * the stage bank cycles with NBG3 disabled. The first 884 patterns live
 * in B1, the final 24 in A0 followed by 56 borrowed A0 slots.
 * Numbers returned here are VDP2 character numbers, not byte offsets. */
enum { MVC_FX_STATIC = 908, MVC_FX_SLOTS = 964,
#if defined(MVC_FX_ROWS) && MVC_FX_ROWS
       MVC_FX_DYNAMIC = 2400,
#else
       MVC_FX_DYNAMIC = 2168,
#endif
       MVC_FX_CODES = 880 }; /* 2304..2319 and 3920..4783 */

static inline unsigned mvc_fx_character(unsigned slot)
{
    return slot < 884 ? 0x3000u + 4u * slot : 0xe10u + 4u * (slot - 884);
}

#endif

/* Source is a raw SER1 pattern index. For a static restore, use the
 * native slot plus the high bit. The backup index maps native slots to
 * preserved 128-byte patterns. 0xffff denotes unavailable. A null index
 * is valid only for a complete backup in native slot order. */
typedef struct {
    uint16_t slot, source;
} MvcFxCopy;

typedef struct {
    const uint32_t *patterns, *backup;
    const uint16_t *backup_index;
    unsigned pattern_count, backup_count;
#if defined(MVC_FX_ROWS) && MVC_FX_ROWS
    /* IDs below packed_count use rows. patterns points to the raw suffix.
     * Validate at load time and keep all storage immutable until unload. */
    const uint32_t *dictionary;
    const uint16_t *indices;
    unsigned packed_count;
#endif
} MvcFxPool;

#if defined(MVC_FX_ROWS) && MVC_FX_ROWS
static inline int mvc_fx_rows_valid(const MvcFxPool *pool, unsigned rows)
{
    if (!pool || !pool->dictionary || !pool->indices || !pool->patterns ||
        !pool->packed_count || pool->packed_count >= pool->pattern_count ||
        pool->pattern_count > MVC_FX_DYNAMIC) return 0;
    for (unsigned i = 0; i < pool->packed_count; ++i)
        if (!sh2z_rows128_valid(pool->indices + 16*i, rows)) return 0;
    return 1;
}
#endif

static inline unsigned mvc_fx_backup(const MvcFxPool *pool, unsigned slot)
{
    if (!pool->backup || slot >= MVC_FX_STATIC) return MVC_FX_STATIC;
    if (pool->backup_index) return pool->backup_index[slot];
    return pool->backup_count == MVC_FX_STATIC ? slot : MVC_FX_STATIC;
}

/* The caller owns all storage for the duration of this transaction.
 * locked has one byte per slot. Nonzero protects displayed, queued and
 * retained data. Temporary marks are cleared even on rejection. Check
 * name queue space before calling. Publish names only on success.
 * Validate SER1 bounds, identity, CRC and source alignment at load time.
 * This preflight checks the plan, not the available bus time. */
static inline int mvc_fx_transfer(volatile uint32_t *vram, const MvcFxPool *pool,
                                  uint8_t *locked, const MvcFxCopy *plan,
                                  unsigned count, unsigned budget)
{
    unsigned i;
    if (count > budget || count > MVC_FX_SLOTS ||
        pool->pattern_count > MVC_FX_DYNAMIC || pool->backup_count > MVC_FX_STATIC)
        return 0;
    for (i = 0; i < count; ++i) {
        unsigned slot = plan[i].slot, src = plan[i].source;
        if (slot >= MVC_FX_SLOTS || locked[slot]) break;
        if (src & 0x8000u) {
            if (slot >= MVC_FX_STATIC || src != (0x8000u | slot) ||
                mvc_fx_backup(pool, slot) >= pool->backup_count) break;
        } else if (!pool->patterns || src >= pool->pattern_count) break;
        locked[slot] = 1;
    }
    if (i != count) {
        while (i) locked[plan[--i].slot] = 0;
        return 0;
    }
    for (i = 0; i < count; ++i) {
        unsigned slot = plan[i].slot, src = plan[i].source;
#if defined(MVC_FX_ROWS) && MVC_FX_ROWS
        volatile uint32_t *dst = vram + 8u * mvc_fx_character(slot);
        if (src & 0x8000u)
            sh2z_copy128(dst, pool->backup + 32u * mvc_fx_backup(pool, slot));
        else if (src < pool->packed_count)
            sh2z_rows128_copy(dst, pool->dictionary, pool->indices + 16u * src);
        else sh2z_copy128(dst, pool->patterns + 32u * (src - pool->packed_count));
#else
        const uint32_t *bytes = (src & 0x8000u)
            ? pool->backup + 32u * mvc_fx_backup(pool, slot)
            : pool->patterns + 32u * src;
        sh2z_copy128(vram + 8u * mvc_fx_character(slot), bytes);
#endif
        locked[slot] = 0;
    }
    return 1;
}
#endif
