/* HOST regression fixture for the MvC producer and pinned SatV2Gate.
 * The 3 + 1780 shape is synthetic. Check both the wait and the early
 * color write. Removing the wait alone cannot fix the latter. */
#include <assert.h>
#include <stdio.h>
#include "sat_vdp2.h"

#ifdef NDEBUG
#error This fixture requires assertions
#endif

static SatV2Gate gate;
static SatV2Latch latch;
static uint16_t colors[2048], regs[SAT_V2L_N];
static unsigned spins, show;

static void master(SatV2Gate *g)
{
    ++spins;
    if (show) sat_v2g_apply(g, show);
}

static void run(unsigned publish, unsigned can_show)
{
    unsigned i;
    for (i = 0; i < 2048; ++i) colors[i] = 0;
    sat_v2l_init(&latch, regs);
    sat_v2g_init(&gate, &latch, colors, NULL, 1);
    sat_v2g_publish(&gate, 1);
    sat_v2g_apply(&gate, 1);
    spins = 0;
    show = can_show ? 2u : 0u;
    for (i = 0; i < 3; ++i) sat_v2g_cram(&gate, i, 0x8001);
    if (publish) sat_v2g_publish(&gate, 2);
    for (i = 0; i < 1780; ++i) sat_v2g_cram(&gate, i, 0xffff);
    assert(spins == (can_show ? 1u : (publish ? SAT_V2G_WAIT - 1u : 0u)));
    assert(gate.cq_direct == 1);
    assert(colors[0] == 0xffff && colors[1779] == 0);
    assert(gate.applied == (can_show ? 2u : 1u));
    printf("publish %u displayable %u waits %u early drains %u\n",
           publish, can_show, spins, (unsigned)gate.cq_direct);
    sat_v2g_publish(&gate, gate.applied + 1);
    sat_v2g_apply(&gate, gate.applied + 1);
    for (i = 0; i < 1780; ++i) assert(colors[i] == 0xffff);
    assert(gate.cq_head == gate.cq_tail);
}

int main(void)
{
    sat_v2g_wait_hook = master;
    run(1, 1);
    run(1, 0);
    run(0, 0);
    return 0;
}
