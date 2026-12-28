/* Only the builder can attest the MVC928 startup slot order. */
#if defined(OVL_CLASSIC_SPLIT)
#if OVL_CLASSIC_SPLIT != 1 || OVL_NSLOT != 13 || defined(SAT_RGNALLOC) || defined(OVL_NHOT)
#error "Classic split needs the checked fixed 13-slot layout"
#endif
#elif OVL_NSLOT != 12
#error "Classic title requires 12 original slots or the checked split"
#endif
