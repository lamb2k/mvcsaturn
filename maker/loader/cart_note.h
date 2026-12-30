/* cart_note.h: the cartridge test read a word back wrongly: say so in words for 5 seconds, then the start goes on. Drawn on the loading picture's layer
   (4 bits a dot, palette 0); boot_label_show() afterwards clears the names and loads the palette again. Letters: our own, 5 by 7 dots. */
static void cart_note(void)
{
    static const char abc[] = "ABCDEGHIKMNOPRSTUWY.0125";
    static const unsigned char dots[][7] = {
        {14,17,17,31,17,17,17}, {30,17,17,30,17,17,30}, {14,17,16,16,16,17,14}, {30,17,17,17,17,17,30}, {31,16,16,30,16,16,31}, {14,17,16,23,17,17,14},
        {17,17,17,31,17,17,17}, {14,4,4,4,4,4,14}, {17,18,20,24,20,18,17}, {17,27,21,21,17,17,17}, {17,25,21,19,17,17,17}, {14,17,17,17,17,17,14},
        {30,17,17,30,16,16,16}, {30,17,17,30,20,18,17}, {15,16,16,14,1,1,30}, {31,4,4,4,4,4,4}, {17,17,17,17,17,17,14}, {17,17,17,21,21,27,17}, {17,17,10,4,4,4,4},
        {0,0,0,0,0,12,12}, {14,17,19,21,25,17,14}, {4,12,4,4,4,4,14}, {14,17,1,2,4,8,31}, {31,16,30,1,1,17,14} };
    static const struct { unsigned char row; const char *s; } line[] = {
        { 10, "THE CARTRIDGE TEST READ A WRONG WORD." }, { 12, "THE GAME STARTS NOW." }, { 14, "IT CAN SHOW ERRORS OR STOP." },
        { 16, "CHECK THAT THE CARTRIDGE SITS RIGHT." }, { 19, "CODE 2101" } };
    volatile unsigned short *cells = (volatile unsigned short *)0x25e00000u, *names = (volatile unsigned short *)0x25e1e000u;
    unsigned i, y, k, c;
    diag_takeover();
    boot_label_show();                                  /* layer on, names cleared */
    V2R(0x20) = 0;
    for (i = 0; i < 11; i++) for (k = 14; k < 17; k++) names[13 * 64 + k + i] = 0;      /* without the loading picture */
    *(volatile unsigned short *)0x25f0001eu = 0x7fff;   /* colour 15: white */
    for (i = 0; abc[i]; i++) for (y = 0; y < 8; y++) {
        unsigned long v = 0;
        if (y < 7) for (k = 0; k < 5; k++) if (dots[i][y] >> (4 - k) & 1) v |= 0xf0000000u >> (4 * k + 4);
        cells[(160 + i) * 16 + 2 * y] = (unsigned short)(v >> 16); cells[(160 + i) * 16 + 2 * y + 1] = (unsigned short)v;
    }
    for (i = 0; i < sizeof line / sizeof *line; i++) for (k = 0; (c = (unsigned char)line[i].s[k]); k++) {
        for (y = 0; abc[y] && (unsigned char)abc[y] != c; y++) ;
        names[line[i].row * 64 + 4 + k] = abc[y] ? 160 + y : 0;
    }
    V2R(0x20) = 8;
    diag_wait(300);
    boot_label_show();
}
