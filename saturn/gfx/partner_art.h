#ifndef MVC_PARTNER_ART_H
#define MVC_PARTNER_ART_H
/* Stages 10 and 11 have no sprite files. Region 32 is the original
   diagnostic slot. An optional second region keeps its own identity. */
#define REG_PARTNER 32u
#if MVC_PARTNER_ART == 3
#define MVC_PARTNER_FILE 54u
#define MVC_PARTNER_PICK 0x24u
#elif MVC_PARTNER_ART == 2
#define MVC_PARTNER_FILE 53u
#define MVC_PARTNER_PICK 0x48u
#else
#define MVC_PARTNER_FILE 52u
#define MVC_PARTNER_PICK 0x20u
#endif
static inline unsigned mvc_partner_wanted(unsigned mode, unsigned card,
                                           unsigned p1, unsigned p2)
{
    return (mode == 8 || (mode == 4 && card)) &&
           (p1 == MVC_PARTNER_PICK || p2 == MVC_PARTNER_PICK);
}

#if MVC_PARTNER_SECOND
#if MVC_PARTNER_ART != 2
#error "The second slot requires the MX53 control"
#endif
#define REG_SECOND 33u
#if MVC_PARTNER_SECOND == 4
#define MVC_SECOND_FILE 58u
#define MVC_SECOND_PICK 0x4cu
#elif MVC_PARTNER_SECOND == 3
#define MVC_SECOND_FILE 57u
#define MVC_SECOND_PICK 0x3cu
#elif MVC_PARTNER_SECOND == 2
#define MVC_SECOND_FILE 56u
#define MVC_SECOND_PICK 0x04u
#elif MVC_PARTNER_SECOND == 1
#define MVC_SECOND_FILE 52u
#define MVC_SECOND_PICK 0x20u
#else
#error "Unknown second partner selection"
#endif

static inline unsigned mvc_second_wanted(unsigned mode, unsigned card,
                                         unsigned p1, unsigned p2)
{
    return (mode == 8 || (mode == 4 && card)) &&
           (p1 == MVC_SECOND_PICK || p2 == MVC_SECOND_PICK);
}

/* Only skip a blank for the configured pack, never for the other pick. */
static inline int mvc_second_shadow(unsigned reg, unsigned key)
{
#if MVC_PARTNER_SECOND == 4
    /* MVC2180. No conflicting blanks across the 50 Classic packs. */
    (void)reg; (void)key;
    return 0;
#elif MVC_PARTNER_SECOND == 3
    return reg == 23u && (key == 0x1fc05u || key - 0x1fc27u < 3u);  /* MX41 */
#elif MVC_PARTNER_SECOND == 2
    return reg == 45u && key == 0x1c4e9u;  /* MX70 quote */
#else
    return (reg == 23u && key - 0x2f986u < 3u) ||
           (reg == 26u && key - 0x2f9d8u < 2u);
#endif
}
#endif

/* Skip only known blank entries overlapping the selected assist. */
static inline int mvc_partner_shadow(unsigned reg, unsigned key)
{
#if MVC_PARTNER_ART == 3
    /* MX41 stage and MX71 quote. One-byte fillers already fall through. */
    return (reg == 23u && key - 0x1fa33u < 3u) ||
           (reg == 46u && key == 0x1c532u);
#elif MVC_PARTNER_ART == 2
    if (reg == 22u) return key == 0xf21a || key == 0xf21f || key == 0xf22a;
    if (reg != 23u || key < 0xf298 || key > 0xf31a) return 0;
    switch (key) {
    case 0xf298: case 0xf299: case 0xf29a: case 0xf2a0: case 0xf2aa:
    case 0xf2ae: case 0xf2af: case 0xf2be: case 0xf2bf: case 0xf2c6:
    case 0xf2cc: case 0xf2cd: case 0xf302: case 0xf30a: case 0xf30d:
    case 0xf30e: case 0xf30f: case 0xf319: case 0xf31a: return 1;
    default: return 0;
    }
#else
    return reg == 23u && key - 0x2f986u < 3u;
#endif
}
#endif
