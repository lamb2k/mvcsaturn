/* Optional Classic experiment. Only the slave owns this state. While the
 * transfer runs, req stays 1 so audio has no disc grant. disc_tick must
 * also yield. The master cannot reuse the slot until ovl_done. */
static u32 mvc_ovl_pending;
static volatile u8 mvc_ovl_async = 1;

static int mvc_ovl_can_start(u32 g, u32 dst, u32 cap, u32 nb, u32 sector,
                             long length, u32 mode, u32 stage)
{
    /* Last fixed RAM slot. Logical capacity excludes sector padding, as
     * in overlay_layout.fixed_region. Low RAM code starts at 0x259000. */
    return mvc_ovl_async && mode == 8 && stage == 8 && g == 10 &&
           dst == 0x24e8e0u && cap == 40544 && nb == 38948 &&
           dst + 20*2048 <= 0x259000u && sector >= 2 && length > 0 &&
           sector <= (u32)length / 2048 && (u32)length / 2048 - sector >= 20;
}

/* One GFS call per service opportunity. Zero keeps the one handle open.
 * The caller closes it exactly once on either terminal result. */
static long mvc_ovl_step(void *dest, long sectors)
{
    long status;
    if (!mvc_ovl_pending) {
        if (snd_nwbegin(dest, sectors) < 0) return -1;
        mvc_ovl_pending = 1;
        return 0;
    }
    status = snd_nwpoll();
    if (!status) return 0;
    if (status < 0) snd_nwstop();
    mvc_ovl_pending = 0;
    return status;
}
