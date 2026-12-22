/* HOME-02 training logic. Contract in home_training.h, limits in NOTES.md. */
#include "home_training.h"

_Static_assert(MVC_TRAINING_SLOT_HEADER_BYTES +
                   MVC_TRAINING_SAMPLE_LIMIT * MVC_TRAINING_SAMPLE_BYTES <=
                   MVC_TRAINING_SLOT_BYTES,
               "recording exceeds its slot");
_Static_assert(sizeof(mvc_training) <= 2176u, "training state budget");
_Static_assert(sizeof(mvc_training_delivery) <= 12u, "delivery state budget");

/* ---- big-endian bytes ---- */

static void put16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v >> 8);
    p[1] = (uint8_t)(v & 0xffu);
}

static uint16_t get16(const uint8_t *p)
{
    return (uint16_t)(((uint32_t)p[0] << 8) | p[1]);
}

static void put32(uint8_t *p, uint32_t v)
{
    put16(p, (uint16_t)(v >> 16));
    put16(p + 2, (uint16_t)(v & 0xffffu));
}

static uint32_t get32(const uint8_t *p)
{
    return ((uint32_t)get16(p) << 16) | get16(p + 2);
}

static uint8_t *add8(uint8_t *p, uint8_t v)
{
    *p = v;
    return p + 1;
}

static uint8_t *add16(uint8_t *p, uint16_t v)
{
    put16(p, v);
    return p + 2;
}

static uint8_t *add32(uint8_t *p, uint32_t v)
{
    put32(p, v);
    return p + 4;
}

static int same_bytes(const uint8_t *a, const uint8_t *b, size_t size)
{
    size_t i;
    for (i = 0; i < size; i++) {
        if (a[i] != b[i]) return 0;
    }
    return 1;
}

static uint32_t crc32_bytes(const uint8_t *p, size_t size)
{
    uint32_t crc = 0xffffffffu;
    size_t i;
    unsigned bit;
    for (i = 0; i < size; i++) {
        crc ^= p[i];
        for (bit = 0; bit < 8u; bit++) {
            crc = (crc & 1u) ? (crc >> 1) ^ 0xedb88320u : crc >> 1;
        }
    }
    return crc ^ 0xffffffffu;
}

/* ---- setup identity ---- */

/* Canonical bytes, so padding can never take part in a comparison. */
static void encode_setup(const mvc_training_setup *s, uint8_t bytes[MVC_TRAINING_SETUP_BYTES])
{
    uint8_t *p = bytes;
    unsigned i, j;
    p = add32(p, s->content_id);
    p = add32(p, s->settings_id);
    p = add32(p, s->seed);
    for (i = 0; i < 2u; i++) {
        for (j = 0; j < 2u; j++) {
            p = add32(p, (uint32_t)s->position[i][j][0]);
            p = add32(p, (uint32_t)s->position[i][j][1]);
            p = add16(p, s->fighter[i][j]);
            p = add16(p, s->form[i][j]);
            p = add16(p, s->health[i][j]);
            p = add8(p, (uint8_t)(s->facing[i][j] < 0 ? 0xffu : 1u));
        }
        p = add32(p, (uint32_t)s->camera[i]);
        p = add32(p, s->bindings_id[i]);
        p = add16(p, s->profile_version[i]);
        p = add16(p, s->meter[i]);
        p = add16(p, s->partner[i]);
        p = add16(p, s->partner_uses[i]);
        p = add8(p, s->profile_kind[i]);
        p = add8(p, s->point[i]);
    }
    p = add16(p, s->stage);
    p = add16(p, s->timer);
    (void)add8(p, s->speed);
}

static mvc_training_status check_setup(const mvc_training_setup *s)
{
    unsigned i, j;
    for (i = 0; i < 2u; i++) {
        if (s->profile_kind[i] != MVC_TRAINING_PROFILE_CLASSIC) {
            return MVC_TRAINING_ERR_UNSUPPORTED;
        }
        if (s->profile_version[i] == 0u || s->point[i] > 1u) return MVC_TRAINING_ERR_ARGUMENT;
        for (j = 0; j < 2u; j++) {
            if (s->facing[i][j] != 1 && s->facing[i][j] != -1) return MVC_TRAINING_ERR_ARGUMENT;
        }
    }
    return MVC_TRAINING_OK;
}

static int same_setup(const mvc_training_setup *a, const mvc_training_setup *b)
{
    uint8_t left[MVC_TRAINING_SETUP_BYTES];
    uint8_t right[MVC_TRAINING_SETUP_BYTES];
    encode_setup(a, left);
    encode_setup(b, right);
    return same_bytes(left, right, sizeof left);
}

/* ---- slot ---- */

static void set_slot_header(mvc_training *t, uint16_t count)
{
    t->slot[0] = (uint8_t)MVC_TRAINING_SLOT_SCHEMA;
    t->slot[1] = (uint8_t)(1u - t->player);
    put16(t->slot + 2, count);
}

static size_t sample_offset(uint16_t index)
{
    return MVC_TRAINING_SLOT_HEADER_BYTES + (size_t)index * MVC_TRAINING_SAMPLE_BYTES;
}

static mvc_training_sample read_sample(const uint8_t *slot, uint16_t index)
{
    const uint8_t *p = slot + sample_offset(index);
    mvc_training_sample sample;
    sample.held = get16(p);
    sample.edge = get16(p + 2);
    return sample;
}

static int valid_sample(mvc_training_sample sample)
{
    return (((uint32_t)sample.held | sample.edge) & ~(uint32_t)MVC_TRAINING_INPUT_MASK) == 0u;
}

uint16_t mvc_training_count(const mvc_training *t)
{
    uint16_t count;
    if (t == NULL || t->mode == MVC_TRAINING_MODE_OFF) return 0u;
    count = get16(t->slot + 2);
    return (uint16_t)(count <= MVC_TRAINING_SAMPLE_LIMIT ? count : 0u);
}

mvc_training_status mvc_training_get_sample(const mvc_training *t, uint16_t index,
                                            mvc_training_sample *sample)
{
    if (t == NULL || sample == NULL || index >= mvc_training_count(t)) {
        return MVC_TRAINING_ERR_ARGUMENT;
    }
    *sample = read_sample(t->slot, index);
    return MVC_TRAINING_OK;
}

/* ---- session ---- */

static void new_token(mvc_training *t)
{
    t->token++;
    if (t->token == 0u) t->token = 1u; /* zero never identifies a request */
}

/* Unbinds any delivery guard, dropping its held sample. */
static void new_epoch(mvc_training *t)
{
    t->epoch++;
    if (t->epoch == 0u) t->epoch = 1u; /* zero marks an unbound guard */
}

static void request_restore(mvc_training *t, uint8_t next_mode, uint8_t reason)
{
    new_token(t);
    /* Automatic restores, and retries of them, resume the interrupted update. */
    if (reason != MVC_TRAINING_REASON_LOOP && reason != MVC_TRAINING_REASON_SLOT_FULL) {
        new_epoch(t);
    }
    t->next_mode = next_mode;
    t->reason = reason;
    t->mode = MVC_TRAINING_MODE_RESTORING;
}

mvc_training_status mvc_training_init(mvc_training *t)
{
    static const mvc_training_setup empty = {0};
    size_t i;
    if (t == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    t->setup = empty;
    t->token = 0u;
    t->cursor = 0u;
    t->mode = MVC_TRAINING_MODE_OFF;
    t->next_mode = MVC_TRAINING_MODE_OFF;
    t->reason = MVC_TRAINING_REASON_NONE;
    t->player = 0u;
    t->epoch = 0u;
    for (i = 0; i < MVC_TRAINING_SLOT_BYTES; i++) t->slot[i] = 0u;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_configure(mvc_training *t, const mvc_training_setup *setup,
                                           uint8_t player)
{
    mvc_training_status status;
    if (t == NULL || setup == NULL || player > 1u) return MVC_TRAINING_ERR_ARGUMENT;
    status = check_setup(setup);
    if (status != MVC_TRAINING_OK) return status;
    if (t->mode != MVC_TRAINING_MODE_OFF && t->player == player && same_setup(&t->setup, setup)) {
        return MVC_TRAINING_OK;
    }
    t->setup = *setup;
    t->player = player;
    t->cursor = 0u;
    set_slot_header(t, 0u);
    request_restore(t, MVC_TRAINING_MODE_LIVE, MVC_TRAINING_REASON_CONFIGURE);
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_end(mvc_training *t)
{
    if (t == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    /* Token is kept, so a late completion cannot match a later session. */
    set_slot_header(t, 0u);
    t->cursor = 0u;
    t->mode = MVC_TRAINING_MODE_OFF;
    t->next_mode = MVC_TRAINING_MODE_OFF;
    t->reason = MVC_TRAINING_REASON_NONE;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_control_opponent(mvc_training *t)
{
    if (t == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode != MVC_TRAINING_MODE_LIVE) return MVC_TRAINING_ERR_STATE;
    t->mode = MVC_TRAINING_MODE_OPPONENT;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_record(mvc_training *t)
{
    if (t == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode != MVC_TRAINING_MODE_OPPONENT) return MVC_TRAINING_ERR_STATE;
    /* The old take is erased only when the restore succeeds. */
    request_restore(t, MVC_TRAINING_MODE_RECORD, MVC_TRAINING_REASON_RECORD);
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_stop(mvc_training *t)
{
    if (t == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode == MVC_TRAINING_MODE_OFF) return MVC_TRAINING_ERR_STATE;
    if (t->mode == MVC_TRAINING_MODE_RESTORING && t->next_mode == MVC_TRAINING_MODE_LIVE) {
        if (t->reason == MVC_TRAINING_REASON_SLOT_FULL) new_epoch(t);
        return MVC_TRAINING_OK; /* the outstanding restore already ends in LIVE */
    }
    request_restore(t, MVC_TRAINING_MODE_LIVE, MVC_TRAINING_REASON_STOP);
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_play(mvc_training *t, uint8_t loop)
{
    if (t == NULL || loop > 1u) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode != MVC_TRAINING_MODE_LIVE) return MVC_TRAINING_ERR_STATE;
    if (mvc_training_count(t) == 0u) return MVC_TRAINING_ERR_EMPTY;
    request_restore(t, (uint8_t)(loop ? MVC_TRAINING_MODE_LOOP : MVC_TRAINING_MODE_ONCE),
                    MVC_TRAINING_REASON_PLAY);
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_get_intent(const mvc_training *t, mvc_training_intent *intent)
{
    if (t == NULL || intent == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    intent->kind = MVC_TRAINING_INTENT_NONE;
    intent->reason = MVC_TRAINING_REASON_NONE;
    intent->token = 0u;
    intent->setup = NULL;
    if (t->mode == MVC_TRAINING_MODE_RESTORING) {
        intent->kind = MVC_TRAINING_INTENT_RESTORE_SETUP;
        intent->reason = t->reason;
        intent->token = t->token;
        intent->setup = &t->setup;
    }
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_restore_complete(mvc_training *t, uint32_t token,
                                                  uint8_t success)
{
    if (t == NULL || success > 1u) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode != MVC_TRAINING_MODE_RESTORING || token != t->token) {
        return MVC_TRAINING_ERR_STALE;
    }
    if (!success) {
        t->mode = MVC_TRAINING_MODE_BLOCKED;
        return MVC_TRAINING_OK;
    }
    t->cursor = 0u;
    if (t->next_mode == MVC_TRAINING_MODE_RECORD) set_slot_header(t, 0u);
    t->mode = t->next_mode;
    t->reason = MVC_TRAINING_REASON_NONE;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_retry_restore(mvc_training *t)
{
    if (t == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode != MVC_TRAINING_MODE_BLOCKED) return MVC_TRAINING_ERR_STATE;
    request_restore(t, t->next_mode, t->reason);
    return MVC_TRAINING_OK;
}

static void clear_output(mvc_training_output *out)
{
    unsigned i;
    out->deliver = 0u;
    out->events = 0u;
    out->sample_index = (uint16_t)MVC_TRAINING_NO_INDEX;
    for (i = 0; i < 2u; i++) {
        out->player[i].held = 0u;
        out->player[i].edge = 0u;
    }
}

mvc_training_status mvc_training_consume(mvc_training *t, mvc_training_sample live,
                                         uint8_t game_consumed, mvc_training_output *out)
{
    unsigned own, other;
    uint16_t count;
    if (t == NULL || out == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    clear_output(out);
    if (game_consumed > 1u) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode == MVC_TRAINING_MODE_OFF) return MVC_TRAINING_ERR_STATE;
    if (t->mode == MVC_TRAINING_MODE_RESTORING || t->mode == MVC_TRAINING_MODE_BLOCKED) {
        return MVC_TRAINING_WAIT;
    }
    if (!game_consumed) return MVC_TRAINING_OK;
    if (!valid_sample(live)) return MVC_TRAINING_ERR_INPUT;

    own = t->player;
    other = 1u - own;
    count = mvc_training_count(t);

    /* Boundary work happens before the next sample, after the game has
       finished the update that used the previous one. */
    if (t->mode == MVC_TRAINING_MODE_RECORD && count == MVC_TRAINING_SAMPLE_LIMIT) {
        request_restore(t, MVC_TRAINING_MODE_LIVE, MVC_TRAINING_REASON_SLOT_FULL);
        return MVC_TRAINING_WAIT;
    }
    if (t->mode == MVC_TRAINING_MODE_LOOP && t->cursor >= count) {
        request_restore(t, MVC_TRAINING_MODE_LOOP, MVC_TRAINING_REASON_LOOP);
        return MVC_TRAINING_WAIT;
    }

    switch (t->mode) {
    case MVC_TRAINING_MODE_OPPONENT:
        out->player[other] = live;
        break;
    case MVC_TRAINING_MODE_RECORD: {
        uint8_t *p = t->slot + sample_offset(count);
        put16(p, live.held);
        put16(p + 2, live.edge);
        set_slot_header(t, (uint16_t)(count + 1u));
        out->player[other] = live;
        out->sample_index = count;
        if (count + 1u == MVC_TRAINING_SAMPLE_LIMIT) out->events = MVC_TRAINING_EVENT_SLOT_FULL;
        break;
    }
    case MVC_TRAINING_MODE_ONCE:
    case MVC_TRAINING_MODE_LOOP:
        if (t->cursor >= count) return MVC_TRAINING_ERR_STATE; /* damaged state only */
        out->player[own] = live;
        out->player[other] = read_sample(t->slot, t->cursor);
        out->sample_index = t->cursor;
        t->cursor++;
        if (t->mode == MVC_TRAINING_MODE_ONCE && t->cursor == count) {
            t->mode = MVC_TRAINING_MODE_LIVE;
            t->cursor = 0u;
            out->events = MVC_TRAINING_EVENT_PLAYBACK_ENDED;
        }
        break;
    default: /* LIVE */
        out->player[own] = live;
        break;
    }
    out->deliver = 1u;
    return MVC_TRAINING_OK;
}

/* ---- exactly-once delivery ---- */

static int restore_outstanding(const mvc_training *t)
{
    return t->mode == MVC_TRAINING_MODE_RESTORING || t->mode == MVC_TRAINING_MODE_BLOCKED;
}

mvc_training_status mvc_training_delivery_begin(mvc_training_delivery *d, const mvc_training *t,
                                                uint32_t next_consumption)
{
    if (d == NULL || t == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode == MVC_TRAINING_MODE_OFF) return MVC_TRAINING_ERR_STATE;
    if (restore_outstanding(t)) return MVC_TRAINING_WAIT;
    if (d->epoch == t->epoch) return MVC_TRAINING_ERR_STATE;
    d->next = next_consumption;
    d->live.held = 0u;
    d->live.edge = 0u;
    d->epoch = t->epoch;
    d->pending = 0u;
    d->delivered = 0u;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_deliver(mvc_training *t, mvc_training_delivery *d,
                                         uint32_t consumption, mvc_training_sample live,
                                         uint8_t game_consumed, mvc_training_output *out)
{
    mvc_training_status status;
    uint32_t behind;
    if (out == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    clear_output(out);
    if (t == NULL || d == NULL || game_consumed > 1u) return MVC_TRAINING_ERR_ARGUMENT;
    if (!game_consumed || t->mode == MVC_TRAINING_MODE_OFF) {
        return mvc_training_consume(t, live, game_consumed, out);
    }
    if (d->epoch != t->epoch) {
        return restore_outstanding(t) ? MVC_TRAINING_WAIT : MVC_TRAINING_ERR_STALE;
    }

    behind = d->next - consumption; /* modular, so the serial may wrap */
    if (behind >= 0x80000000u) return MVC_TRAINING_ERR_SEQUENCE;
    if (behind > 1u || (behind == 1u && !d->delivered)) return MVC_TRAINING_ERR_STALE;
    if (behind == 1u) {
        status = mvc_training_consume(t, live, 0u, out);
        if (status == MVC_TRAINING_OK) out->events = MVC_TRAINING_EVENT_REPEAT;
        return status;
    }

    if (d->pending) live = d->live;
    status = mvc_training_consume(t, live, 1u, out);
    if (status == MVC_TRAINING_WAIT) {
        d->live = live;
        d->pending = 1u;
    } else if (status == MVC_TRAINING_OK) {
        d->next++;
        d->pending = 0u;
        d->delivered = 1u;
    }
    return status;
}

/* ---- export and import ---- */

static const uint8_t codec_magic[4] = {0x4du, 0x56u, 0x54u, 0x52u}; /* MVTR */

mvc_training_status mvc_training_export(const mvc_training *t, uint8_t *bytes,
                                        size_t capacity, size_t *written)
{
    size_t used, total, i;
    uint16_t count;
    uint8_t *p;
    if (written == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    *written = 0u;
    if (t == NULL || bytes == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode != MVC_TRAINING_MODE_LIVE) return MVC_TRAINING_ERR_STATE;
    count = mvc_training_count(t);
    if (count == 0u) return MVC_TRAINING_ERR_EMPTY;
    used = sample_offset(count);
    total = MVC_TRAINING_CODEC_HEADER_BYTES + MVC_TRAINING_SETUP_BYTES + used + 4u;
    if (capacity < total) return MVC_TRAINING_ERR_BUFFER;

    p = bytes;
    for (i = 0; i < sizeof codec_magic; i++) p = add8(p, codec_magic[i]);
    p = add16(p, (uint16_t)MVC_TRAINING_CODEC_VERSION);
    p = add16(p, (uint16_t)MVC_TRAINING_SETUP_BYTES);
    p = add8(p, t->player);
    p = add8(p, 0u);
    p = add16(p, 0u);
    encode_setup(&t->setup, p);
    p += MVC_TRAINING_SETUP_BYTES;
    for (i = 0; i < used; i++) p[i] = t->slot[i];
    put32(p + used, crc32_bytes(bytes, total - 4u));
    *written = total;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_import(mvc_training *t, const uint8_t *bytes, size_t size)
{
    uint8_t expected[MVC_TRAINING_SETUP_BYTES];
    const uint8_t *slot;
    const size_t prefix = MVC_TRAINING_CODEC_HEADER_BYTES + MVC_TRAINING_SETUP_BYTES;
    size_t used, i;
    uint16_t count, index;
    if (t == NULL || bytes == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (t->mode != MVC_TRAINING_MODE_LIVE) return MVC_TRAINING_ERR_STATE;
    if (size < MVC_TRAINING_CODEC_HEADER_BYTES || size > MVC_TRAINING_CODEC_MAX_BYTES ||
        !same_bytes(bytes, codec_magic, sizeof codec_magic)) {
        return MVC_TRAINING_ERR_CORRUPT;
    }
    if (get16(bytes + 4) != MVC_TRAINING_CODEC_VERSION) return MVC_TRAINING_ERR_UNSUPPORTED;
    if (size < prefix + MVC_TRAINING_SLOT_HEADER_BYTES + 4u ||
        get32(bytes + size - 4u) != crc32_bytes(bytes, size - 4u)) {
        return MVC_TRAINING_ERR_CORRUPT;
    }
    if (get16(bytes + 6) != MVC_TRAINING_SETUP_BYTES || bytes[8] > 1u || bytes[9] != 0u ||
        get16(bytes + 10) != 0u) {
        return MVC_TRAINING_ERR_CORRUPT;
    }
    slot = bytes + prefix;
    count = get16(slot + 2);
    if (slot[0] != MVC_TRAINING_SLOT_SCHEMA || slot[1] != 1u - bytes[8] || count == 0u ||
        count > MVC_TRAINING_SAMPLE_LIMIT || size != prefix + sample_offset(count) + 4u) {
        return MVC_TRAINING_ERR_CORRUPT;
    }
    for (index = 0u; index < count; index++) {
        if (!valid_sample(read_sample(slot, index))) return MVC_TRAINING_ERR_CORRUPT;
    }
    encode_setup(&t->setup, expected);
    if (bytes[8] != t->player ||
        !same_bytes(bytes + MVC_TRAINING_CODEC_HEADER_BYTES, expected, sizeof expected)) {
        return MVC_TRAINING_ERR_INCOMPATIBLE;
    }
    used = sample_offset(count);
    for (i = 0; i < used; i++) t->slot[i] = slot[i];
    t->cursor = 0u;
    return MVC_TRAINING_OK;
}

/* ---- replay trace ---- */

mvc_training_status mvc_training_trace_init(mvc_training_trace *trace, uint32_t *storage,
                                            uint16_t capacity)
{
    if (trace == NULL || storage == NULL || capacity == 0u || capacity == MVC_TRAINING_NO_INDEX) {
        return MVC_TRAINING_ERR_ARGUMENT;
    }
    trace->hash = storage;
    trace->capacity = capacity;
    trace->count = 0u;
    trace->cursor = 0u;
    trace->divergence = (uint16_t)MVC_TRAINING_NO_INDEX;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_trace_reference(mvc_training_trace *trace, uint32_t hash)
{
    if (trace == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (trace->count >= trace->capacity) return MVC_TRAINING_ERR_BUFFER;
    trace->hash[trace->count] = hash;
    trace->count++;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_trace_begin(mvc_training_trace *trace)
{
    if (trace == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (trace->count == 0u) return MVC_TRAINING_ERR_EMPTY;
    trace->cursor = 0u;
    trace->divergence = (uint16_t)MVC_TRAINING_NO_INDEX;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_trace_compare(mvc_training_trace *trace, uint32_t hash)
{
    if (trace == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (trace->divergence != MVC_TRAINING_NO_INDEX) return MVC_TRAINING_ERR_DIVERGED;
    if (trace->cursor >= trace->count || trace->hash[trace->cursor] != hash) {
        trace->divergence = trace->cursor;
        return MVC_TRAINING_ERR_DIVERGED;
    }
    trace->cursor++;
    return MVC_TRAINING_OK;
}

mvc_training_status mvc_training_trace_finish(mvc_training_trace *trace)
{
    if (trace == NULL) return MVC_TRAINING_ERR_ARGUMENT;
    if (trace->count == 0u) return MVC_TRAINING_ERR_EMPTY;
    if (trace->divergence == MVC_TRAINING_NO_INDEX && trace->cursor != trace->count) {
        trace->divergence = trace->cursor; /* the pass ended early */
    }
    return trace->divergence == MVC_TRAINING_NO_INDEX ? MVC_TRAINING_OK
                                                     : MVC_TRAINING_ERR_DIVERGED;
}
