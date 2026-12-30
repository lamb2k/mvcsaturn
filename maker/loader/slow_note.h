/* slow_note.h: a sign of life while the drive keeps us waiting. After about 10 seconds without a finished read the screen shows the number 2102 (white and black stripes, no red);
   when data comes again, the loading picture returns. Time is counted in the drive's own beats (cdl_beats, 13.3 to 16.7 ms each while it stands or seeks), looked at while cdl waits (cdl_tick). The game must not inherit the call: slow_end() before it is entered. */
#ifndef SLOW_BEATS
#define SLOW_BEATS 700u
#endif
static unsigned short slow_from; static unsigned char slow_on;
static void slow_tick(void)
{
    if (slow_on || (unsigned short)(cdl_beats() - slow_from) < SLOW_BEATS) return;
    slow_on = 1; diag_takeover(); diag_render(0x2102u);
}
static void slow_ok(void)                               /* a read is done */
{
    slow_from = cdl_beats();
    if (!slow_on) return;
    slow_on = 0;
#ifdef SAT_BOOT_LABEL
    boot_label_show();
#endif
}
static void slow_end(void) { slow_ok(); cdl_tick = 0; }
