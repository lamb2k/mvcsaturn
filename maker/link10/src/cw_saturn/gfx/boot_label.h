/* NBG3 boot text, using the same name table layout as rd_init.
   Characters 128..138 sit above the diagnostic font. Palette 0 is unused by
   the readout. Before gameplay takes over, return its 16 entries to zero. */
#ifndef MVC_BOOT_LABEL_H
#define MVC_BOOT_LABEL_H
static void boot_label_draw(const unsigned char *texture, unsigned column)
{
    volatile unsigned short *cells = (volatile unsigned short *)0x25e00000u;
    volatile unsigned short *names = (volatile unsigned short *)0x25e1e000u;
    volatile unsigned short *colours = (volatile unsigned short *)0x25f00000u;
    unsigned tile, y, half, i;
    for (i = 0; i < 16; i++) {
        unsigned pos = 352 + i * 2;
        colours[i] = ((texture[pos] << 8) | texture[pos + 1]) & 0x7fff;
    }
    for (tile = 0; tile < 11; tile++) {
        for (y = 0; y < 8; y++) {
            for (half = 0; half < 2; half++) {
                unsigned pos = y * 44 + tile * 4 + half * 2;
                cells[(128 + tile) * 16 + y * 2 + half] =
                    (texture[pos] << 8) | texture[pos + 1];
            }
        }
        names[13 * 64 + column + tile] = 128 + tile;
    }
}
#endif
