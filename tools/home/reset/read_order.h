/* Host comparison only. Never pass a marked copy to the game or codec.
   Use matched controls on both ports. A live defender can change how
   often the opponent reads input, so this is not a gameplay restriction. */
#ifndef MVC_READ_ORDER_H
#define MVC_READ_ORDER_H
#include "../c/home_training.h"

typedef struct {
    uint16_t next;
    uint8_t side;
    uint8_t order;
} mvc_read_order;

/* One sentinel bit followed by up to five point/reserve slot bits per
   delivery. Zero is unobserved, one means a complete interval with no
   fighter load. Bind on load even if an IRQ lands before the store. */
static inline int mvc_read_append(mvc_read_order *r, unsigned actor)
{
    if (!r || r->side > 1 || !r->order || r->order >= 32 ||
        (actor != 0xff3000u + 1024u*r->side &&
         actor != 0xff3800u + 1024u*r->side)) {
        if (r) r->order = 0;
        return 0;
    }
    r->order = (uint8_t)(2u*r->order + ((actor >> 11) & 1u));
    return 1;
}

/* Mark a disjoint host copy, or compare a second trace against it.
   Return 1 for a match, 0 for drift and -1 for an invalid trace. */
static inline int mvc_read_close(mvc_read_order *r, uint8_t *copy, size_t bytes,
    unsigned index, unsigned compare)
{
    unsigned count, saved;
    uint8_t *edge;
    int matched;
    if (!r || !copy || bytes != MVC_TRAINING_SLOT_BYTES || r->side > 1 ||
        copy[0] != MVC_TRAINING_SLOT_SCHEMA || copy[1] != r->side ||
        !r->order || r->order > 63 || compare > 1) goto invalid;
    count = ((unsigned)copy[2] << 8) | copy[3];
    if (count > MVC_TRAINING_SAMPLE_LIMIT || index != r->next || index >= count)
        goto invalid;
    edge = copy + MVC_TRAINING_SLOT_HEADER_BYTES +
                    MVC_TRAINING_SAMPLE_BYTES*index + 2;
    saved = *edge >> 2;
    if ((!compare && saved) || (compare && !saved)) goto invalid;
    matched = !compare || saved == r->order;
    if (!compare) *edge |= (uint8_t)(r->order << 2);
    r->next++;
    r->order = 1;
    return matched;
invalid:
    if (r) r->order = 0;
    return -1;
}

static inline int mvc_read_finished(const mvc_read_order *r, unsigned count)
{
    return r && r->side <= 1 && count && count <= MVC_TRAINING_SAMPLE_LIMIT &&
        r->next == count && r->order == 1;
}
#endif
