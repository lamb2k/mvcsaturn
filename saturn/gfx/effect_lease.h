#ifndef MVC_EFFECT_LEASE_H
#define MVC_EFFECT_LEASE_H
/* Experimental ST00. Slave-only, after pack and team admission.
 * Include after pool_run/pool_release. Owners 1 and 2..11 belong to
 * stage and fighter data. No live caller until contention is measured.
 * Slots are pool indices, never physical page numbers. */
enum {
    MVC_ST00_RESIDENT = 104, /* 360064 SER1 + 62208 backup + 2148 index */
    MVC_ST00_SETUP = 20,     /* 57856 preload + 20356 cache and queue */
    MVC_ST00_IO = 10,        /* two 10-sector buffers */
    MVC_ST00_KEEP = 31,      /* observed spare, no future load guarantee */
    MVC_ST00_DATA_OWNER = 12, MVC_ST00_IO_OWNER = 13
};
typedef struct {
    int resident, setup, io;
    unsigned held;
} MvcSt00Lease;

static inline int mvc_st00_reserve(MvcSt00Lease *lease)
{
    int resident, setup, io;
    if (lease->held || pool_free_pages() < MVC_ST00_RESIDENT +
        MVC_ST00_SETUP + MVC_ST00_IO + MVC_ST00_KEEP) return 0;
    for (unsigned i = 0; i < pool_n; ++i)
        if (pool_own[i] >= MVC_ST00_DATA_OWNER) return 0;
    resident = pool_run(MVC_ST00_RESIDENT, MVC_ST00_DATA_OWNER);
    if (resident < 0) return 0;
    setup = pool_run(MVC_ST00_SETUP, MVC_ST00_DATA_OWNER);
    if (setup < 0) goto fail;
    io = pool_run(MVC_ST00_IO, MVC_ST00_IO_OWNER);
    if (io < 0) goto fail;
    lease->resident = resident;
    lease->setup = setup;
    lease->io = io;
    lease->held = 1;
    return 1;
fail:
    pool_release(MVC_ST00_DATA_OWNER);
    return 0;
}

/* The producer must be stopped before retiring data. IO can be freed as
 * soon as the file is closed and the decoder has consumed both buffers. */
static inline int mvc_st00_release(MvcSt00Lease *lease, unsigned io_busy,
                                    unsigned data_busy)
{
    if (!lease->held || io_busy) return 0;
    if (lease->io >= 0) {
        pool_release(MVC_ST00_IO_OWNER);
        lease->io = -1;
    }
    if (data_busy) return 0;
    pool_release(MVC_ST00_DATA_OWNER);
    lease->held = 0;
    return 1;
}
#endif
