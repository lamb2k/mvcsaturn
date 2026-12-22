/* Graphics debug block (lane gfx): read over the emulator's MCP bridge by tools/gfx/run_yaba.py, never by the game. */
#ifndef GFX_DBG_H
#define GFX_DBG_H
typedef struct {
    unsigned int draws, abandoned, uploads, refused, refused_cmds, cmds_last, cmds_max, ticks_last, ticks_max, flagged, art_tiles, nmiss;
    unsigned int miss[16];
    unsigned int scroll_pack, scroll_missing, names_written;
    unsigned int v1_started, v1_shown, v1_waits, v1_cef_asked, v1_cef_forced, v1_replots, v2_retries, v2_skips, edsr_or, edsr_last, edsr_slave, yaba_shim, scene, scene_loaded, scene_draws;
    unsigned int pack_loads, pack_fail, pack_open, pack_id, pack_bytes, nmiss_total, nsm, sm[16], nbig;
    unsigned int disc_sectors, chr_loaded, chr_refused, chr_fail, pool_pages, store_pages, ev_n, chr_alt, smx_n, inf_ticks, copy_ticks, inf_bytes, disc_suspends, disc_resumes;   /* lane gfx 3: disc sectors read, character files loaded or refused, cart pool, event log length (sat_gfx_ev) */
    unsigned int dec_n, dec_ticks, dec_tile_max, dec_frame_n_max, dec_frame_ticks_max, art_miss_chars, mx_tab_pages, hud_shifted, hud_checked;   /* lane fullart: MVT5 tiles decoded, FRT ticks spent (FRT/8, flat emulator model), worst tile, worst draw; HUD pull-in counters */
    unsigned int bg_pics, bg_miss, bg_miss_pics, bg_cells, bg_chunks, bg_drained, bg_allbits, bg_probes;   /* lane bakebg (SAT_BGCHECK builds): pictures checked, visible cells the tracked compare left different from the map without a mark, pictures with such a cell, cells compared, chunks, granules taken, layer passes forced, probes */
    unsigned int cad_mode, cad_to30, cad_to60, cad_miss60, cad_miss30, cad_hands60, cad_hands30, cad_gated, cad_shown[5], pf_pass, pf_tiles, pf_stop, pf_skip, pf_ticks;   /* lane cadence: controller state and counters (60 or steady 30, switches, missed hand-offs, hand-offs per mode), frame changes held back, pictures shown for 1, 2, 3, 4, 5 or more vblanks, decode ahead passes, tiles, stops, skips, FRT ticks */
    unsigned int late_waits, late_to, probe_n, probe_pal, probe_pal_words, probe_reg, probe_reg_words, probe_first, probe_last;   /* probe_*: -DSAT_PAL_PROBE diagnostic, indexes 121 to 127 (after the bakebg and cadence counters) */   /* lane screens 2: draws that found the handler still running when they needed the palette and registers (index 93), waits that gave up (index 94, 0 expected) */
    unsigned int bg_net_pics, bg_net_fix, bg_net_unm;   /* lane bgsafe: pictures the rolling full compare ran on, cells it had to fix (0 = the marks missed nothing), fixes whose granule had no mark (SAT_BGCHECK builds) */
    unsigned int chk_cmd, chk_cmd_bad, chk_pal, chk_pal_bad;   /* lane slavecost (SAT_SLAVECHECK builds): VDP1 commands read back and compared with the four words a plain write would have left, CRAM entries read back and compared with the conversion of the raw CPS word; the _bad ones must stay 0 */
    unsigned int spk_pass, spk_tiles, spk_stop, spk_skip, spk_ticks, spk_keys, spk_entries, spk_resets, spk_norom, spk_held;   /* lane spikes (-DSAT_SPK=1 builds): script decode ahead passes, tiles decoded, passes stopped by the cap or the next vblank, passes skipped, FRT ticks, keys looked up, animation entries walked, walks started, entries in a piece that was not resident, first touches that found a held slot (-DSAT_TC_HOLDSTAT) */
    unsigned int vs_nq_max, vs_nq_direct;   /* lane vsync: most name writes queued, name writes that found the queue full */
    unsigned int vs_n, vs_diff, vs_ahead, vs_behind, vs_cq_max, vs_cq_direct, vs_reg, vs_shown, vs_gated;   /* lane vsync: V-blanks checked, V-blanks at which the applied VDP2 record is not the shown VDP1 picture's (ahead, behind), most colour writes queued, direct writes, last record and shown serial, gate on */
    unsigned int rs_skip_objs, rs_skip_cmds, rs_evicted;   /* unused since lane spk2 (RUNSKIP deleted, kept for the layout); was lane route60 (-DSAT_RUNSKIP): objects and commands left in the table, runs refused because a slot was given to another tile */
    unsigned int chk_skip_cmds, chk_skip_bad;   /* unused since lane spk2 (RUNSKIP deleted, kept for the layout); was lane route60 (-DSAT_RUNSKIP -DSAT_SLAVECHECK): commands of groups the skip would have left, compared with the plain four words before they are written, and how many differed */
    unsigned int pal_full, pal_groups, pal_chk, pal_chk_bad, pal_chk_words;   /* lane tick6 (RUNTIME 71, -DSAT_PALDIRTY): hand-offs that copied the whole palette page, groups copied for a mark, and in -DSAT_PALCHECK builds the hand-offs compared, the ones with a difference and the words that differed (before the plain copy) */
    unsigned int fx_obj, fx_walks, fx_entries, fx_full;   /* unused since lane spk2 (SPK_FX deleted, kept for the layout); was lane effects (-DSAT_SPK_FX=1): effect objects taken from the snapshots, walks started, animation entries walked, objects dropped because every walk slot was busy */
} SatGfxDbg;
extern SatGfxDbg sat_gfxdbg;
#endif
